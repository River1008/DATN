import glob
import itertools
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.scoring import component_scores
from experiments.pipeline import ExperimentPipeline

RUNS = {'A1': 'best_frames/ir_can5/goc_*.png', 'A2': 'so_mat/A2/*.png', 'A3': 'so_mat/A3/*.png',
        'B1': 'so_mat/B1/*.png', 'B2': 'so_mat/B2/*.png'}
THRESHOLD = 0.4832


def pupil(gray):
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    best = None
    for level in range(20, 71, 5):
        mask = cv2.morphologyEx((blur < level).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            area = cv2.contourArea(c)
            (x, y), r = cv2.minEnclosingCircle(c)
            if not (600 < area < 60000) or area / (np.pi * r * r) < 0.75:
                continue
            disk = np.zeros(gray.shape, np.uint8)
            cv2.drawContours(disk, [c], -1, 1, -1)
            if (blur[disk > 0] > 200).any() and (best is None or area > best[3]):
                best = (x, y, np.sqrt(area / np.pi), area)
    return best[:3] if best else None


def iris_radius(pipe, gray, x, y, rp):
    half = int(5.5 * rp)
    pad = cv2.copyMakeBorder(gray, half, half, half, half, cv2.BORDER_REPLICATE)
    seg = pipe.segment(pad[int(y):int(y) + 2 * half, int(x):int(x) + 2 * half])
    return seg['iris'][2] / seg['transform'][2] if seg else None


def main():
    pipe = ExperimentPipeline()
    items = []
    for run, pattern in RUNS.items():
        candidates = []
        for path in sorted(glob.glob(str(ROOT / 'results' / pattern))):
            gray = cv2.imread(path, 0)
            found = pupil(gray)
            if not found:
                continue
            x, y, rp = found
            patch = gray[max(0, int(y - 2 * rp)):int(y + 2 * rp), max(0, int(x - 2 * rp)):int(x + 2 * rp)]
            sharp = cv2.Laplacian(cv2.GaussianBlur(patch, (3, 3), 0), cv2.CV_64F).var()
            candidates.append((rp >= 35, sharp, path, gray, x, y, rp))
        if not candidates:
            print(f'{run}: khong tim thay con nguoi')
            continue
        close = [c for c in candidates if c[0]] or candidates
        radii = [iris_radius(pipe, c[3], c[4], c[5], c[6]) for c in close[::3]]
        radii = [r for r in radii if r]
        ratio = float(np.median([r / c[6] for r, c in zip(radii, close[::3])])) if radii else 2.3
        used = sorted(close, key=lambda c: -c[1])[:3]
        for _, sharp, path, gray, x, y, rp in used:
            r = int(round(np.median(radii) if radii else ratio * rp))
            half = int(2.5 * r)
            pad = cv2.copyMakeBorder(gray, half, half, half, half, cv2.BORDER_REPLICATE)
            crop = pad[int(y):int(y) + 2 * half, int(x):int(x) + 2 * half]
            enhanced = pipe.segmenter.clahe.apply(cv2.resize(crop, (256, 256), interpolation=cv2.INTER_CUBIC))
            k = 256 / (2 * half)
            p, i = (128, 128, int(round(rp * k))), (128, 128, int(round(r * k)))
            strip = pipe.norm_clahe.normalize(enhanced, p, i)
            from core.noise_mask import eye_noise_mask
            noise, _ = eye_noise_mask(enhanced, p, i, {})
            smask = pipe.norm_clahe.normalize_mask(noise, p, i)
            rot = pipe.extractor.extract_cnn_rotations(strip, smask, __import__('core.config').config.ROTATION_SHIFTS)
            from core import config
            cnn = rot[list(config.ROTATION_SHIFTS).index(0)]
            items.append((run, {'cnn': cnn, 'cnn_rotations': np.stack(rot), 'periocular': None, 'gabor': None},
                          2 * r, strip))
        print(f'{run}: mong mat ~{2 * r} px, dung {len(used)} khung')

    best = {}
    for (a, fa, *_), (b, fb, *_) in itertools.permutations(items, 2):
        if a >= b:
            continue
        s = component_scores(fa, fb)
        best.setdefault((a, b), []).append(0.6 * s['cnn_raw'] + 0.4 * s['cnn_cent'])
    print('\ncap     nhom       diem')
    for (a, b), v in sorted(best.items()):
        kind = 'CUNG MAT' if a[0] == b[0] else 'KHAC MAT'
        print(f'{a}-{b}   {kind}   {np.median(v):.3f}')
    for kind, flag in (('cung mat A', lambda a, b: a[0] == b[0] == 'A'), ('cung mat B', lambda a, b: a[0] == b[0] == 'B'),
                       ('khac mat', lambda a, b: a[0] != b[0])):
        v = [np.median(s) for (a, b), s in best.items() if flag(a, b)]
        if v:
            print(f'{kind}: trung binh {np.mean(v):.3f}  ({min(v):.3f} - {max(v):.3f}), nguong {THRESHOLD}')
    sheet = []
    for run in RUNS:
        strips = [it[3] for it in items if it[0] == run]
        if strips:
            row = cv2.resize(strips[0], (1024, 128))
            cv2.putText(row, run, (6, 24), 0, 0.8, 255, 2)
            sheet += [row, np.full((6, 1024), 255, np.uint8)]
    cv2.imwrite(str(ROOT / 'results' / 'chan_doan' / 'so_mat_dai.png'), np.vstack(sheet))


if __name__ == '__main__':
    main()
