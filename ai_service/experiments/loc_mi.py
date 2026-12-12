import itertools
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import config, iriscode
from core.noise_mask import eye_noise_mask
from core.scoring import component_scores
from experiments import cham_mat
from experiments.pipeline import ExperimentPipeline


def sides(strip, half_deg, depth):
    w = strip.shape[1]
    half = int(round(w * half_deg / 360))
    cols = np.r_[np.arange(-half, half), np.arange(w // 2 - half, w // 2 + half)] % w
    return strip[:int(round(strip.shape[0] * depth)), cols]


def main():
    pipe = ExperimentPipeline()
    frames = []
    original = pipe.norm_clahe.normalize

    captured = []

    def record(image, p, i):
        strip = original(image, p, i)
        noise, _ = eye_noise_mask(image, p, i, {})
        captured.append((strip, pipe.norm_raw.normalize(image, p, i), pipe.norm_clahe.normalize_mask(noise, p, i)))
        return strip

    pipe.norm_clahe.normalize = record
    cham_mat.ExperimentPipeline = lambda: pipe
    runs = []
    real_scores = cham_mat.component_scores
    extract = pipe.extractor.extract_cnn_rotations

    def count(strip, mask, shifts):
        runs.append(None)
        return extract(strip, mask, shifts)

    pipe.extractor.extract_cnn_rotations = count
    import builtins
    log, real_print = [], builtins.print
    builtins.print = lambda *a, **k: log.append(' '.join(str(x) for x in a))
    try:
        cham_mat.main()
    finally:
        builtins.print = real_print
        pipe.extractor.extract_cnn_rotations = extract
        cham_mat.component_scores = real_scores
    names = []
    for line in log:
        if ': mong mat' in line:
            names += [line.split(':')[0]] * int(line.split('dung ')[1].split()[0])
    frames = [(n, *c) for n, c in zip(names, captured)]
    assert len(names) == len(captured) == len(runs)

    def cnn_features(strip, mask, half_deg, depth):
        filled = pipe.extractor.apply_mask(strip, mask)
        vectors = []
        for shift in config.ROTATION_SHIFTS:
            part = cv2.resize(sides(np.roll(filled, shift, axis=1), half_deg, depth), (512, 64),
                              interpolation=cv2.INTER_CUBIC)
            vectors.append(pipe.extractor._embed(part))
        return {'cnn': vectors[list(config.ROTATION_SHIFTS).index(0)], 'cnn_rotations': np.stack(vectors),
                'periocular': None, 'gabor': None}

    def code(raw, mask, half_deg, depth):
        keep = np.zeros_like(mask)
        w = mask.shape[1]
        half = int(round(w * half_deg / 360))
        cols = np.r_[np.arange(-half, half), np.arange(w // 2 - half, w // 2 + half)] % w
        rows = int(round(mask.shape[0] * depth))
        keep[:rows, cols] = mask[:rows, cols]
        return iriscode.encode(raw, keep)

    def table(title, features, compare):
        scores = {}
        for (a, fa), (b, fb) in itertools.permutations(features, 2):
            if a < b:
                scores.setdefault((a, b), []).append(compare(fa, fb))
        med = {k: float(np.median(v)) for k, v in scores.items()}
        same = [v for (a, b), v in med.items() if a[0] == b[0]]
        diff = [v for (a, b), v in med.items() if a[0] != b[0]]
        print(f'{title:28s} cung mat {min(same):.3f}-{max(same):.3f} (tb {np.mean(same):.3f})   '
              f'khac mat {min(diff):.3f}-{max(diff):.3f} (tb {np.mean(diff):.3f})   '
              f'{"TACH" if min(same) > max(diff) else "CHONG"}')

    def cnn_score(fa, fb):
        s = component_scores(fa, fb)
        return 0.6 * s['cnn_raw'] + 0.4 * s['cnn_cent']

    def code_score(fa, fb):
        return iriscode.similarity(fa, fb)

    for half_deg, depth in ((90, 1.0), (35, 0.6), (35, 1.0), (45, 0.6), (45, 1.0)):
        table(f'CNN cung ±{half_deg} sau {depth}',
              [(n, cnn_features(s, m, half_deg, depth)) for n, s, r, m in frames], cnn_score)
        table(f'IrisCode cung ±{half_deg} sau {depth}',
              [(n, code(r, m, half_deg, depth)) for n, s, r, m in frames], code_score)


if __name__ == '__main__':
    main()
