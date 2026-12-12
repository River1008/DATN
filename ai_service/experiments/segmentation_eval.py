import argparse
import csv
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import config
from core.noise_mask import annulus_mask
from core.segmentation import IrisSegmenter
from experiments.pipeline import to_eye_crop


def to_original(circle, transform):
    left, top, scale = transform
    x, y, r = circle
    return (x / scale - left, y / scale - top, r / scale)


def segment(segmenter, image):
    crop, transform = to_eye_crop(image if image.ndim == 3 else cv2.cvtColor(image, cv2.COLOR_GRAY2BGR))
    enhanced = segmenter.clahe.apply(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY))
    result = segmenter.segment_single_hd(enhanced, (0, 0, 256, 256))
    if result is None:
        return None
    return (to_original(result[0], transform), to_original(result[1], transform),
            segmenter.last_segment_info.get('iris_method'))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--images', required=True)
    ap.add_argument('--labels', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    with open(args.labels, encoding='utf-8-sig') as f:
        labels = list(csv.DictReader(f))
    segmenter = IrisSegmenter()
    rows, ratios, failed = [], [], 0
    for item in labels:
        image = cv2.imread(os.path.join(args.images, item['image']))
        gt_p = tuple(float(item[k]) for k in ('pupil_x', 'pupil_y', 'pupil_r'))
        gt_i = tuple(float(item[k]) for k in ('iris_x', 'iris_y', 'iris_r'))
        ratios.append(gt_i[2] / gt_p[2])
        res = segment(segmenter, image) if image is not None else None
        if res is None:
            failed += 1
            rows.append({'image': item['image'], 'segmented': 0})
            continue
        pr_p, pr_i, method = res
        shape = image.shape[:2]
        gt_mask = annulus_mask(shape, [int(round(v)) for v in gt_p], [int(round(v)) for v in gt_i]) > 0
        pr_mask = annulus_mask(shape, [int(round(v)) for v in pr_p], [int(round(v)) for v in pr_i]) > 0
        iou = float((gt_mask & pr_mask).sum()) / max(1, int((gt_mask | pr_mask).sum()))
        rows.append({
            'image': item['image'], 'segmented': 1, 'iris_method': method,
            'pupil_center_err': float(np.hypot(pr_p[0] - gt_p[0], pr_p[1] - gt_p[1])),
            'pupil_radius_err': abs(pr_p[2] - gt_p[2]), 'pupil_radius_err_pct': abs(pr_p[2] - gt_p[2]) / gt_p[2],
            'iris_center_err': float(np.hypot(pr_i[0] - gt_i[0], pr_i[1] - gt_i[1])),
            'iris_radius_err': abs(pr_i[2] - gt_i[2]), 'iris_radius_err_pct': abs(pr_i[2] - gt_i[2]) / gt_i[2],
            'iou': iou,
        })
    ok = [r for r in rows if r['segmented']]
    mean = lambda key: float(np.mean([r[key] for r in ok])) if ok else float('nan')
    ratios = np.array(ratios)
    summary = {
        'images': len(rows), 'failed': failed,
        'pupil_center_err_px': mean('pupil_center_err'), 'pupil_radius_err_px': mean('pupil_radius_err'),
        'pupil_radius_err_pct': mean('pupil_radius_err_pct'),
        'iris_center_err_px': mean('iris_center_err'), 'iris_radius_err_px': mean('iris_radius_err'),
        'iris_radius_err_pct': mean('iris_radius_err_pct'), 'iou_mean': mean('iou'),
        'correct_rate_iou_0.8': float(np.mean([r['iou'] >= 0.8 for r in ok])) if ok else 0.0,
        'gt_ratio_median': float(np.median(ratios)), 'gt_ratio_p05': float(np.percentile(ratios, 5)),
        'gt_ratio_p95': float(np.percentile(ratios, 95)), 'current_fallback_ratio': config.IRIS_PUPIL_RATIO,
    }
    by_method = {}
    for r in ok:
        by_method.setdefault(r['iris_method'], []).append(r['iou'])
    summary['iou_by_boundary_method'] = {k: {'n': len(v), 'iou_mean': float(np.mean(v))} for k, v in by_method.items()}

    with open(os.path.join(args.out, 'segmentation_results.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        keys = sorted({k for r in rows for k in r})
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)
    with open(os.path.join(args.out, 'segmentation_summary.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    report = [
        '# Đánh giá phân đoạn', '',
        f"- Ảnh có nhãn: {summary['images']}, không phân đoạn được: {summary['failed']}",
        '', '| Chỉ số | Đồng tử | Mống mắt |', '|---|---|---|',
        f"| Sai số tâm (px) | {summary['pupil_center_err_px']:.2f} | {summary['iris_center_err_px']:.2f} |",
        f"| Sai số bán kính (px) | {summary['pupil_radius_err_px']:.2f} | {summary['iris_radius_err_px']:.2f} |",
        f"| Sai số bán kính (%) | {100 * summary['pupil_radius_err_pct']:.1f}% | {100 * summary['iris_radius_err_pct']:.1f}% |",
        '', f"- IoU vành khăn mống mắt trung bình: {summary['iou_mean']:.3f}",
        f"- Tỷ lệ phân đoạn đúng (IoU ≥ 0,8): {100 * summary['correct_rate_iou_0.8']:.1f}%",
        '- IoU theo cách tìm biên ngoài: ' + ', '.join(
            f"{k}: {v['iou_mean']:.3f} (n={v['n']})" for k, v in summary['iou_by_boundary_method'].items()),
        '', '## Cơ sở cho tỷ lệ bán kính dự phòng', '',
        f"Tỷ lệ R_mống_mắt/R_đồng_tử theo nhãn: trung vị **{summary['gt_ratio_median']:.2f}**, "
        f"khoảng 5-95%: {summary['gt_ratio_p05']:.2f} - {summary['gt_ratio_p95']:.2f}. "
        f"Giá trị đang dùng: {config.IRIS_PUPIL_RATIO}. Nếu khác nhiều, cập nhật IRIS_PUPIL_RATIO trong core/config.py.",
    ]
    with open(os.path.join(args.out, 'segmentation_report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(report) + '\n')
    print('\n'.join(report))


if __name__ == '__main__':
    main()
