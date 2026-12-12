import argparse
import json
import random
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import config, iriscode
from experiments.pipeline import ExperimentPipeline

OUT = Path(__file__).resolve().parents[1] / 'results' / 'test_employees'


def features_of(pipe, path, probe=False):
    image = cv2.imdecode(np.fromfile(str(path), np.uint8), cv2.IMREAD_COLOR)
    rec = pipe.process(image)
    if rec is None:
        return None
    code, valid = rec['iriscode']
    feats = {'cnn': rec['cnn'], 'periocular': rec['periocular'], 'gabor': rec['gabor'],
             'iriscode': iriscode.pack(code, valid),
             'quality': float(cv2.Laplacian(rec['strip'], cv2.CV_64F).var())}
    if probe:
        feats['cnn_rotations'] = rec['cnn_rotations']
    return feats


def images(root, subject, eye):
    return sorted(p for p in (root / subject / eye).iterdir() if p.suffix.lower() in ('.jpg', '.jpeg', '.png', '.bmp'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default=r'C:\DATN\datasets\cust_iris')
    ap.add_argument('--count', type=int, default=8, help='số nhân viên thử')
    ap.add_argument('--strangers', type=int, default=5, help='số người lạ')
    ap.add_argument('--seed', type=int, default=7)
    args = ap.parse_args()
    data = Path(args.data)
    root = data / 'by_subject'
    holdout = sorted((data / 'holdout_subjects.txt').read_text(encoding='utf-8').split())
    chosen = random.Random(args.seed).sample(holdout, args.count + args.strangers)
    people, strangers = chosen[:args.count], chosen[args.count:]
    pipe = ExperimentPipeline()

    enrolled, payload = {}, []
    for subject in people:
        templates = []
        for eye in ('E1', 'E2'):
            for path in images(root, subject, eye)[:3]:
                feats = features_of(pipe, path)
                if feats:
                    templates.append(feats)
        if len(templates) < 3:
            print('Bỏ qua', subject, '(không đủ ảnh phân đoạn được)')
            continue
        enrolled[subject] = templates
        payload.append({'code': subject, 'templates': [{
            'template_index': i, 'status': 'ACTIVE', 'model_version': config.MODEL_VERSION,
            'quality_score': round(min(98.5, max(18.0, 16.0 + t['quality'] / 15.0)), 2),
            'cnn_vector': np.asarray(t['cnn']).tolist(),
            'periocular_vector': np.asarray(t['periocular']).tolist(),
            'gabor_vector': np.asarray(t['gabor']).tolist(),
            'iriscode_vector': [int(v) for v in t['iriscode']],
        } for i, t in enumerate(templates, 1)]})

    rows = []
    for subject, genuine in [(s, True) for s in enrolled] + [(s, False) for s in strangers]:
        for eye in ('E1', 'E2'):
            files = images(root, subject, eye)
            probe = features_of(pipe, files[3], probe=True) if len(files) > 3 else None
            if probe is None:
                rows.append((subject, eye, genuine, '-', 0.0, 'không phân đoạn được'))
                continue
            best = (False, -1.0, '-')
            for person, templates in enrolled.items():
                for t in templates:
                    ok, score, _ = pipe.extractor.match(probe, t)
                    if score > best[1]:
                        best = (ok, score, person)
            ok, score, person = best
            if genuine:
                verdict = 'ĐÚNG' if ok and person == subject else ('NHẬN NHẦM' if ok else 'TỪ CHỐI SAI')
            else:
                verdict = 'NHẬN NHẦM' if ok else 'ĐÚNG'
            rows.append((subject, eye, genuine, person, score, verdict))

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'templates.json').write_text(json.dumps(payload), encoding='utf-8')
    lines = ['# Thử nhân viên giả lập (CUST-Iris, người ngoài tập huấn luyện)', '',
             '| Ảnh thử | Mắt | Loại | Gần nhất | Điểm | Kết quả |', '|---|---|---|---|---|---|']
    for s, e, g, p, sc, v in rows:
        lines.append(f"| {s} | {e} | {'đã đăng ký' if g else 'người lạ'} | {p} | {sc:.4f} | {v} |")
    for label, flag in (('Người đã đăng ký', True), ('Người lạ', False)):
        sub = [r for r in rows if r[2] == flag and r[3] != '-']
        lines.append(f"\n{label}: đúng {sum(r[5] == 'ĐÚNG' for r in sub)}/{len(sub)}")
    report = '\n'.join(lines)
    (OUT / 'report.md').write_text(report, encoding='utf-8')
    print(report)


if __name__ == '__main__':
    main()
