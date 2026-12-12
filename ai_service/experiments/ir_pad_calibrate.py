import argparse
import json
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import ir_pad
from core.segmentation import IrisSegmenter

EXT = ('.jpg', '.jpeg', '.png')


def files(folder):
    if not os.path.isdir(folder):
        return []
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.lower().endswith(EXT)]


def feats(segmenter, path):
    image = cv2.imread(path)
    if image is None:
        return None
    faces = segmenter.detect_face(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
    box = tuple(faces[0]) if len(faces) >= 1 else None
    return ir_pad.extract(image, box)


def split(items):
    return items[0::2], items[1::2]


def build_bounds(rows, margin=.10, reject_cap=.05):
    bounds = {}
    for name in ir_pad.FEATURES:
        values = np.array([r[name] for r in rows])
        lo, hi = np.percentile(values, [2, 98])
        pad = (hi - lo) * margin
        lo, hi = float(lo - pad), float(hi + pad)
        out = float(np.mean((values < lo) | (values > hi)))
        if out <= reject_cap:
            bounds[name] = [lo, hi]
    return bounds


def verdicts(rows, bounds):
    profile = {'bounds': bounds, 'counts': {'bona_fide': 10 ** 6, 'attacks': {'x': 10 ** 6}}}
    return [ir_pad.decide(r, profile)[0] == 'live' for r in rows]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--write', action='store_true', help='ghi models/ir_pad.json')
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    segmenter = IrisSegmenter()

    bona = [r for r in (feats(segmenter, p) for p in files(os.path.join(args.data, 'bona_fide'))) if r]
    if len(bona) < 4:
        sys.exit('Cần ít nhất vài chục ảnh bona_fide (hiện có %d).' % len(bona))
    cal, test = split(bona)
    bounds = build_bounds(cal)
    bpcer = 1 - float(np.mean(verdicts(test, bounds))) if test else float('nan')

    attacks, counts = {}, {}
    attack_root = os.path.join(args.data, 'attack')
    for kind in sorted(os.listdir(attack_root)) if os.path.isdir(attack_root) else []:
        rows = [r for r in (feats(segmenter, p) for p in files(os.path.join(attack_root, kind))) if r]
        if not rows:
            continue
        _, held = split(rows)
        counts[kind] = len(rows)
        attacks[kind] = {'images': len(rows), 'test_images': len(held),
                         'APCER': float(np.mean(verdicts(held, bounds))) if held else None}

    summary = {'bona_fide': len(bona), 'bona_fide_test': len(test), 'BPCER': bpcer, 'features_used': sorted(bounds),
               'attacks': attacks}
    with open(os.path.join(args.out, 'ir_pad_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
    lines = ['# Chống giả mạo trên ảnh hồng ngoại (sàng lọc thống kê)', '',
             f"- Người thật: {len(bona)} ảnh ({len(test)} ảnh kiểm tra), BPCER = {100 * bpcer:.1f}%",
             f"- Đặc trưng dùng: {', '.join(sorted(bounds)) or '(không có)'}", '',
             '| Loại tấn công | Số ảnh | Ảnh kiểm tra | APCER |', '|---|---|---|---|']
    for kind, r in attacks.items():
        ap_txt = 'n/a' if r['APCER'] is None else f"{100 * r['APCER']:.1f}%"
        lines.append(f"| {kind} | {r['images']} | {r['test_images']} | {ap_txt} |")
    lines.append('\nGiới hạn: mẫu ít, một camera, vài người; đây là sàng lọc, không tuyên bố đạt PAD theo ISO/IEC 30107-3.')
    with open(os.path.join(args.out, 'ir_pad_report.md'), 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    if args.write:
        all_rows = bona
        profile = {'bounds': build_bounds(all_rows), 'counts': {'bona_fide': len(bona), 'attacks': counts},
                   'evaluation': {'BPCER': bpcer, 'APCER': {k: v['APCER'] for k, v in attacks.items()}}}
        with open(ir_pad.DEFAULT_PATH, 'w', encoding='utf-8') as fh:
            json.dump(profile, fh, ensure_ascii=False, indent=2)
        print('Đã ghi', ir_pad.DEFAULT_PATH, '| hiệu lực:', ir_pad.calibrated(profile))


if __name__ == '__main__':
    main()
