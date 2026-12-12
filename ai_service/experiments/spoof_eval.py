import argparse
import json
import os
import sys

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.segmentation import IrisSegmenter
from experiments.dataset import IMAGE_EXT


def files(folder):
    return [os.path.join(folder, f) for f in sorted(os.listdir(folder)) if f.lower().endswith(IMAGE_EXT)]


def judge(segmenter, checker, path):
    image = cv2.imread(path)
    if image is None:
        return False, 'UNREADABLE'
    faces = segmenter.detect_face(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
    face_box = tuple(faces[0]) if len(faces) == 1 else None
    eyes = segmenter.segment_all(image, face_box=face_box) if face_box is not None else []
    if not eyes:
        return False, 'NO_FACE_OR_EYE'
    eye = eyes[0]
    result = checker.local_optical_liveness_check(eye[5] if len(eye) > 5 else eye[2], full_frame=image, face_box=face_box)
    return bool(result.get('is_valid')), result.get('spoof_type', 'UNKNOWN')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    from gemini_helper import GeminiSecurityAssistant
    segmenter, checker = IrisSegmenter(), GeminiSecurityAssistant()

    bona = files(os.path.join(args.data, 'bona_fide'))
    bona_results = [judge(segmenter, checker, p) for p in bona]
    rejected = [r for r in bona_results if not r[0]]
    summary = {'bona_fide': len(bona), 'BPCER': len(rejected) / max(1, len(bona)),
               'bona_fide_reject_reasons': {}, 'attacks': {}}
    for _, reason in rejected:
        summary['bona_fide_reject_reasons'][reason] = summary['bona_fide_reject_reasons'].get(reason, 0) + 1
    attack_root = os.path.join(args.data, 'attack')
    for kind in sorted(os.listdir(attack_root)) if os.path.isdir(attack_root) else []:
        paths = files(os.path.join(attack_root, kind))
        results = [judge(segmenter, checker, p) for p in paths]
        reasons = {}
        for _, reason in results:
            reasons[reason] = reasons.get(reason, 0) + 1
        summary['attacks'][kind] = {'images': len(paths), 'APCER': sum(r[0] for r in results) / max(1, len(paths)),
                                    'detected_as': reasons}
    with open(os.path.join(args.out, 'spoof_summary.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    lines = ['# Đánh giá chống giả mạo (kiểm tra quang học, ảnh tĩnh)', '',
             f"- Người thật: {summary['bona_fide']} ảnh, BPCER = {100 * summary['BPCER']:.1f}%", '',
             '| Loại tấn công | Số ảnh | APCER | Bị phát hiện là |', '|---|---|---|---|']
    for kind, r in summary['attacks'].items():
        lines.append(f"| {kind} | {r['images']} | {100 * r['APCER']:.1f}% | "
                     + ', '.join(f'{k}: {v}' for k, v in r['detected_as'].items()) + ' |')
    if summary['attacks']:
        lines.append(f"\nAPCER lớn nhất (theo loại tấn công tệ nhất): "
                     f"{100 * max(r['APCER'] for r in summary['attacks'].values()):.1f}%")
    with open(os.path.join(args.out, 'spoof_report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
