import builtins
import itertools
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import iriscode
from core.noise_mask import eye_noise_mask
from experiments import cham_mat
from experiments.pipeline import ExperimentPipeline

THRESHOLD = 0.55
NEW = ('A4', 'A5', 'B3', 'B4')
cham_mat.RUNS.update({name: f'so_mat/{name}/*.png' for name in NEW})


def main():
    pipe = ExperimentPipeline()
    codes = []
    original = pipe.norm_clahe.normalize

    def record(image, p, i):
        noise, _ = eye_noise_mask(image, p, i, {})
        mask = pipe.norm_clahe.normalize_mask(noise, p, i)
        codes.append(iriscode.encode(pipe.norm_raw.normalize(image, p, i), mask))
        return original(image, p, i)

    pipe.norm_clahe.normalize = record
    cham_mat.ExperimentPipeline = lambda: pipe
    log, real_print = [], builtins.print
    builtins.print = lambda *a, **k: log.append(' '.join(str(x) for x in a))
    try:
        cham_mat.main()
    finally:
        builtins.print = real_print

    names = []
    for line in log:
        if ': mong mat' in line:
            print(line)
            names += [line.split(':')[0]] * int(line.split('dung ')[1].split()[0])
        elif 'khong tim thay' in line:
            print(line)
    assert len(names) == len(codes)

    scores = {}
    for (a, ca), (b, cb) in itertools.permutations(zip(names, codes), 2):
        if a < b and (a in NEW or b in NEW):
            scores.setdefault((a, b), []).append(iriscode.similarity(ca, cb))
    groups = {True: [], False: []}
    for (a, b), values in sorted(scores.items()):
        same, score = a[0] == b[0], float(np.median(values))
        groups[same].append(score)
        right = (score >= THRESHOLD) == same
        print(f'{a}-{b}  {"cung mat" if same else "khac mat"}  {score:.3f}  {"dung" if right else "SAI"}')
    for same, title in ((True, 'cung mat'), (False, 'khac mat')):
        v = groups[same]
        if v:
            wrong = sum((s >= THRESHOLD) != same for s in v)
            print(f'{title}: {len(v)} cap, {min(v):.3f}-{max(v):.3f}, sai {wrong}')


if __name__ == '__main__':
    main()
