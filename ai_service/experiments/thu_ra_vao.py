import builtins
import json
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import config, iriscode
from core.biometric_crypto import open_sealed
from core.noise_mask import eye_noise_mask
from experiments import cham_mat
from experiments.pipeline import ExperimentPipeline
from experiments.test_employees import features_of, images

DATA = Path(r'C:\DATN\datasets\cust_iris')


def main():
    pipe = ExperimentPipeline()
    db = json.loads(open_sealed((ROOT.parent / '.runtime' / 'iris_database.json').read_text(encoding='utf-8')))
    gallery = {}
    for key, value in db.items():
        gallery.setdefault(key.split('_')[0], []).append(value)

    def attempt(probe, code):
        results = [pipe.extractor.match(probe, t) for t in gallery[code]]
        best = max(results, key=lambda r: r[1])
        return any(r[0] for r in results), best[1]

    holdout = sorted((DATA / 'holdout_subjects.txt').read_text(encoding='utf-8').split())
    chosen = random.Random(7).sample(holdout, 13)
    people, strangers = chosen[:8], chosen[8:]
    codes = [f'EMP{100012 + i}' for i in range(8)]
    root = DATA / 'by_subject'

    def probes(subject):
        out = []
        for eye in ('E1', 'E2'):
            for path in images(root, subject, eye)[3:8]:
                feats = features_of(pipe, path, probe=True)
                if feats:
                    out.append(feats)
        return out

    genuine, impostor, per = [], [], {}
    for subject, own in zip(people, codes):
        for probe in probes(subject):
            for code in codes:
                ok, score = attempt(probe, code)
                (genuine if code == own else impostor).append((ok, score))
                if code == own:
                    per.setdefault(own, []).append(ok)
            for code in ('EMP100010', 'EMP100020'):
                impostor.append(attempt(probe, code))
    for subject in strangers:
        for probe in probes(subject):
            for code in codes + ['EMP100010', 'EMP100020']:
                impostor.append(attempt(probe, code))

    def report(title, rows, want):
        if rows:
            got = sum(ok for ok, _ in rows)
            scores = [s for _, s in rows]
            print(f'{title}: vào được {got}/{len(rows)} = {100 * got / len(rows):.1f}%  '
                  f'điểm {min(scores):.3f}-{max(scores):.3f}, trung bình {np.mean(scores):.3f}  ({want})')

    print('== Nhân viên thử, ảnh hồng ngoại chuẩn ==')
    report('Đúng người', genuine, 'càng cao càng tốt')
    report('Sai người', impostor, 'phải bằng 0')
    print('Đúng người theo từng mã:', {k[3:]: f'{sum(v)}/{len(v)}' for k, v in per.items()})

    cham_mat.RUNS.update({n: f'so_mat/{n}/*.png' for n in ('A4', 'A5', 'B3', 'B4')})
    captured = []
    original = pipe.norm_clahe.normalize

    def record(image, p, i):
        strip = original(image, p, i)
        noise, _ = eye_noise_mask(image, p, i, {})
        mask = pipe.norm_clahe.normalize_mask(noise, p, i)
        rot = pipe.extractor.extract_cnn_rotations(strip, mask, config.ROTATION_SHIFTS)
        code, valid = iriscode.encode(pipe.norm_raw.normalize(image, p, i), mask)
        captured.append({'cnn': rot[list(config.ROTATION_SHIFTS).index(0)], 'cnn_rotations': np.stack(rot),
                         'periocular': pipe.extractor.extract_periocular_features(image),
                         'gabor': pipe.extractor.extract_gabor_features(pipe.extractor.apply_mask(strip, mask)),
                         'iriscode': iriscode.pack(code, valid)})
        return strip

    pipe.norm_clahe.normalize = record
    cham_mat.ExperimentPipeline = lambda: pipe
    log, real_print = [], builtins.print
    builtins.print = lambda *a, **k: log.append(' '.join(str(x) for x in a))
    try:
        cham_mat.main()
    finally:
        builtins.print = real_print
        pipe.norm_clahe.normalize = original
    names = []
    for line in log:
        if ': mong mat' in line:
            names += [line.split(':')[0]] * int(line.split('dung ')[1].split()[0])
    assert len(names) == len(captured)
    runs = {}
    for name, feats in zip(names, captured):
        runs.setdefault(name, []).append(feats)
    gallery['NGUOI_DUNG'] = [f for n in ('A1', 'A2', 'A3') for f in runs[n]]
    print('\n== Mắt của bạn chụp cận (đăng ký A1-A3) ==')
    for name in ('A4', 'A5', 'B1', 'B2', 'B3'):
        results = [attempt(f, 'NGUOI_DUNG') for f in runs[name]]
        passed = sum(ok for ok, _ in results)
        kind = 'đúng mắt' if name[0] == 'A' else 'mắt kia '
        print(f'{name} {kind}: {passed}/{len(results)} khung được vào, điểm {max(s for _, s in results):.3f} '
              f'-> {"ĐƯỢC VÀO" if passed else "từ chối"}')
    imp = [attempt(f, 'NGUOI_DUNG') for s in strangers for f in probes(s)]
    report('Người lạ (CUST) khai là bạn', imp, 'phải bằng 0')


if __name__ == '__main__':
    main()
