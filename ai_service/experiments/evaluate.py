import argparse
import csv
import json
import os
import pickle
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import config
from experiments import dataset, metrics, scores

MAIN_METHODS = ('B1_iriscode', 'A1_cnn_iris', 'A1r_cnn_iris_rotation', 'A2_periocular', 'A3_gabor', 'A4_fused')


def extract_all(samples, cache_path, weights, reuse, arch=None, unet='default'):
    from experiments.pipeline import ExperimentPipeline
    pipe = ExperimentPipeline(weights, arch, unet)
    if reuse and os.path.isfile(cache_path):
        with open(cache_path, 'rb') as f:
            cached = pickle.load(f)
        if [s.path for s in samples] == cached['paths'] and cached.get('binding') == pipe.binding:
            print(f'Dùng lại đặc trưng đã lưu: {cache_path}')
            return cached
        print('Bỏ qua features.pkl cũ: khác danh sách ảnh hoặc khác mô hình.')
    records, labels, subjects, paths, failed = [], [], [], [], []
    start = time.time()
    for i, s in enumerate(samples, 1):
        image = cv2.imread(s.path, cv2.IMREAD_COLOR)
        rec = pipe.process(image) if image is not None else None
        if rec is None:
            failed.append(s.path)
        else:
            records.append(rec)
            labels.append(s.identity)
            subjects.append(s.subject)
            paths.append(s.path)
        if i % 25 == 0 or i == len(samples):
            print(f'  {i}/{len(samples)} ảnh, {len(failed)} không phân đoạn được, {time.time() - start:.0f}s')
    data = {'paths': [s.path for s in samples], 'ok_paths': paths, 'records': records, 'labels': labels,
            'subjects': subjects, 'failed': failed, 'backbone': pipe.extractor.backbone_source,
            'arch': pipe.extractor.model.arch, 'embedding_dim': pipe.extractor.embedding_dim,
            'segmentation': 'unet' if pipe.segmenter.unet is not None else 'classical',
            'binding': pipe.binding}
    with open(cache_path, 'wb') as f:
        pickle.dump(data, f)
    return data


def plot_curves(curves, out_dir):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from scipy.stats import norm

    fig, ax = plt.subplots(figsize=(6, 5))
    for name, (fpr, fnr, _) in curves.items():
        ax.plot(fpr, 1 - fnr, label=name)
    ax.set_xscale('log')
    ax.set_xlabel('FAR (tỷ lệ chấp nhận sai)')
    ax.set_ylabel('1 - FRR')
    ax.set_title('Đường ROC')
    ax.grid(alpha=.3)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'roc.png'), dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 5))
    clip = lambda v: np.clip(v, 1e-5, 1 - 1e-5)
    for name, (fpr, fnr, _) in curves.items():
        ax.plot(norm.ppf(clip(fpr)), norm.ppf(clip(fnr)), label=name)
    ticks = [0.001, 0.01, 0.05, 0.2, 0.5]
    ax.set_xticks(norm.ppf(ticks), [f'{t:g}' for t in ticks])
    ax.set_yticks(norm.ppf(ticks), [f'{t:g}' for t in ticks])
    ax.set_xlabel('FAR')
    ax.set_ylabel('FRR')
    ax.set_title('Đường DET')
    ax.grid(alpha=.3)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'det.png'), dpi=150)
    plt.close(fig)


def plot_distribution(name, genuine, impostor, threshold, out_dir):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 4))
    bins = np.linspace(min(genuine.min(), impostor.min()), max(genuine.max(), impostor.max()), 60)
    ax.hist(impostor, bins=bins, alpha=.6, density=True, label=f'Khác người ({len(impostor)} cặp)')
    ax.hist(genuine, bins=bins, alpha=.6, density=True, label=f'Cùng người ({len(genuine)} cặp)')
    ax.axvline(threshold, color='k', ls='--', lw=1, label=f'Ngưỡng EER = {threshold:.3f}')
    ax.set_xlabel('Điểm tương đồng')
    ax.set_title(name)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, f'distribution_{name}.png'), dpi=150)
    plt.close(fig)


def plot_bars(rows, out_dir):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 0.35 * len(rows) + 1))
    names = [r['config'] for r in rows]
    ax.barh(names, [100 * r['EER'] for r in rows])
    ax.invert_yaxis()
    ax.set_xlabel('EER (%) - càng thấp càng tốt')
    ax.set_title('Thực nghiệm đối chứng')
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'ablation_eer.png'), dpi=150)
    plt.close(fig)


def plot_ratio(records, out_dir):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    ratios = np.array([r['iris'][2] / max(1, r['pupil'][2]) for r in records])
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.hist(ratios, bins=40)
    ax.axvline(config.IRIS_PUPIL_RATIO, color='r', ls='--', label=f'Giá trị dự phòng hiện tại {config.IRIS_PUPIL_RATIO}')
    ax.axvline(np.median(ratios), color='k', ls=':', label=f'Trung vị đo được {np.median(ratios):.2f}')
    ax.set_xlabel('Bán kính mống mắt / bán kính đồng tử (kết quả phân đoạn tự động)')
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out_dir, 'iris_pupil_ratio.png'), dpi=150)
    plt.close(fig)
    return ratios


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data', required=True, help='Thư mục bộ dữ liệu')
    ap.add_argument('--layout', default='auto', choices=['auto', 'folder', 'ubiris'])
    ap.add_argument('--out', required=True)
    ap.add_argument('--name', default=None, help='Tên bộ dữ liệu hiển thị trong báo cáo')
    ap.add_argument('--max-identities', type=int, default=None)
    ap.add_argument('--max-per-identity', type=int, default=None)
    ap.add_argument('--weights', default='default',
                    help="'default' = embedding đang vận hành (active_model.json); 'none' = ImageNet; hoặc file .pt ứng viên")
    ap.add_argument('--unet', default='default',
                    help="'default' = phân vùng đang vận hành; 'none' = Hough/Daugman; hoặc file iris_unet.pt ứng viên")
    ap.add_argument('--arch', default=None, choices=['mobilenet_v2', 'resnet18', 'mobilenet_v3_large', 'mobilenet_v3_small'],
                    help='Backbone CNN khi --weights none (so sánh MobileNetV2 / ResNet18 / MobileNetV3)')
    ap.add_argument('--reuse', action='store_true', help='Dùng lại features.pkl nếu khớp danh sách ảnh')
    ap.add_argument('--subjects-file', default=None,
                    help='Chỉ đánh giá trên những người liệt kê trong file (ví dụ holdout_subjects.txt của finetune.py)')
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    loaded = dataset.load(args.data, args.layout)
    if args.subjects_file:
        with open(args.subjects_file, encoding='utf-8') as f:
            keep = {line.strip() for line in f if line.strip()}
        loaded = [s for s in loaded if s.subject in keep]
    samples = dataset.filter_samples(loaded, min_per_identity=2,
                                     max_per_identity=args.max_per_identity, max_identities=args.max_identities)
    print(f'{len(samples)} ảnh, {len({s.identity for s in samples})} danh tính (con mắt), '
          f'{len({s.subject for s in samples})} người')
    weights = None if args.weights == 'none' else args.weights
    data = extract_all(samples, os.path.join(args.out, 'features.pkl'), weights, args.reuse, args.arch, args.unet)
    records, labels = data['records'], np.array(data['labels'])
    if len(set(labels)) < 2:
        raise SystemExit('Cần ít nhất 2 danh tính phân đoạn được để đánh giá.')

    matrices, components = scores.build_score_matrices(records)
    rows, curves, summary = [], {}, {}
    for key, (label, matrix) in matrices.items():
        genuine, impostor = metrics.pair_scores(matrix, labels)
        result, curve = metrics.verification_metrics(genuine, impostor)
        result.update({'config': key, 'description': label, 'rank1': metrics.rank1(matrix, labels)})
        rows.append(result)
        if key in MAIN_METHODS:
            curves[key] = curve
            plot_distribution(key, genuine, impostor, result['EER_threshold'], args.out)
    thresholds = config.load_thresholds()
    system_rates = metrics.decision_rates(scores.system_decision(matrices['A4_fused'][1], components, thresholds), labels)

    plot_curves(curves, args.out)
    plot_bars(rows, args.out)
    ratios = plot_ratio(records, args.out)
    methods = {}
    for r in records:
        methods[r['iris_method']] = methods.get(r['iris_method'], 0) + 1
    timing = {k: float(np.mean([r['timing_ms'][k] for r in records])) for k in records[0]['timing_ms']}

    fields = ['config', 'description', 'EER', 'EER_threshold', 'AUC', 'd_prime', 'FRR@FAR=0.01', 'FRR@FAR=0.001',
              'threshold@FAR=0.01', 'threshold@FAR=0.001', 'rank1', 'genuine_mean', 'impostor_mean',
              'genuine_pairs', 'impostor_pairs']
    with open(os.path.join(args.out, 'results.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)

    total = len(data['paths'])
    summary = {
        'dataset': args.name or os.path.basename(os.path.normpath(args.data)),
        'images_total': total, 'images_segmented': len(records), 'failure_to_acquire': len(data['failed']) / total,
        'identities': int(len(set(labels))), 'subjects': int(len(set(data['subjects']))),
        'backbone': data['backbone'], 'iris_boundary_methods': methods,
        'iris_pupil_ratio_median': float(np.median(ratios)),
        'iris_pupil_ratio_p05_p95': [float(np.percentile(ratios, 5)), float(np.percentile(ratios, 95))],
        'mask_valid_fraction_mean': float(np.mean([r['mask_valid_fraction'] for r in records])),
        'timing_ms_mean': timing, 'system_rule_at_current_thresholds': {**system_rates, 'thresholds': thresholds},
        'results': rows,
    }
    with open(os.path.join(args.out, 'summary.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    write_report(summary, args.out)
    print(f'Xong. Xem {os.path.join(args.out, "report.md")}')


def write_report(s, out_dir):
    pct = lambda v: f'{100 * v:.2f}%'
    lines = [
        f"# Kết quả thực nghiệm - {s['dataset']}",
        '',
        f"- Ảnh: {s['images_total']} (phân đoạn được {s['images_segmented']}, "
        f"Failure to Acquire = {pct(s['failure_to_acquire'])})",
        f"- Danh tính (con mắt): {s['identities']}; người: {s['subjects']}",
        f"- Mạng CNN: {s['backbone']}",
        f"- Biên ngoài mống mắt tìm bằng: " + ', '.join(f'{k}: {v}' for k, v in s['iris_boundary_methods'].items()),
        f"- Tỷ lệ bán kính mống mắt/đồng tử: trung vị {s['iris_pupil_ratio_median']:.2f}, "
        f"khoảng 5-95%: {s['iris_pupil_ratio_p05_p95'][0]:.2f} - {s['iris_pupil_ratio_p05_p95'][1]:.2f} "
        f"(giá trị dự phòng đang dùng: {config.IRIS_PUPIL_RATIO})",
        f"- Tỷ lệ vùng mống mắt hợp lệ sau mặt nạ (trung bình): {pct(s['mask_valid_fraction_mean'])}",
        '- Thời gian trung bình mỗi ảnh (ms): ' + ', '.join(f'{k} {v:.1f}' for k, v in s['timing_ms_mean'].items()),
        '',
        '## Bảng thực nghiệm đối chứng',
        '',
        '| Cấu hình | Mô tả | EER | AUC | d\' | FRR@FAR=1% | FRR@FAR=0,1% | Rank-1 |',
        '|---|---|---|---|---|---|---|---|',
    ]
    for r in s['results']:
        lines.append(f"| {r['config']} | {r['description']} | {pct(r['EER'])} | {r['AUC']:.4f} | {r['d_prime']:.2f} | "
                     f"{pct(r['FRR@FAR=0.01'])} | {pct(r['FRR@FAR=0.001'])} | {pct(r['rank1'])} |")
    sr = s['system_rule_at_current_thresholds']
    lines += ['', '## Quy tắc quyết định hiện tại của hệ thống (3 điều kiện)', '',
              f"Ngưỡng: điểm kết hợp ≥ {sr['thresholds']['fused']}, periocular centered ≥ "
              f"{sr['thresholds']['periocular_centered']}, CNN raw ≥ {sr['thresholds']['cnn_raw_with_periocular']} "
              f"(nguồn: {sr['thresholds'].get('source')})",
              '', f"FAR = {pct(sr['FAR'])}, FRR = {pct(sr['FRR'])}", '',
              'Hình: roc.png, det.png, distribution_*.png, ablation_eer.png, iris_pupil_ratio.png']
    with open(os.path.join(out_dir, 'report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    main()
