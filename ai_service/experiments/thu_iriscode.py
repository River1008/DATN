import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments import thu_ra_vao
from experiments.pipeline import ExperimentPipeline
from experiments.test_employees import features_of

HAMMING_MAX = 0.3734


def main():
    pipe = ExperimentPipeline()
    base = dict(pipe.extractor.thresholds)
    rules = {'CNN': base, 'IrisCode': dict(base, decision='iriscode', hamming_max=HAMMING_MAX)}
    demo = ROOT / 'demo_data'
    people = json.loads((demo / 'people.json').read_text(encoding='utf-8'))['people']
    with np.load(demo / 'gallery.npz') as data:
        gallery = {p['no']: [{k: data[f"{p['no']}_{i}_{k}"] for k in ('cnn', 'periocular', 'gabor', 'iriscode')}
                             for i in range(p['templates'])] for p in people}
    probes = [(p['no'], features_of(pipe, demo / 'probes' / f"{p['no']:02d}_{eye}.jpg", probe=True))
              for p in people for eye in ('E1', 'E2')]
    for name, rule in rules.items():
        pipe.extractor.thresholds = rule
        genuine, impostor = [], []
        for own, probe in probes:
            for no, templates in gallery.items():
                results = [pipe.extractor.match(probe, t) for t in templates]
                row = (any(r[0] for r in results), max(r[1] for r in results))
                (genuine if no == own else impostor).append(row)
        limit = 1 - HAMMING_MAX if name == 'IrisCode' else base['cnn_only']
        print(f'{name} (ngưỡng điểm {limit:.4f}): đúng người {sum(o for o, _ in genuine)}/{len(genuine)}, '
              f'nhận nhầm {sum(o for o, _ in impostor)}/{len(impostor)}; điểm đúng người thấp nhất '
              f'{min(s for _, s in genuine):.3f}, trung bình {np.mean([s for _, s in genuine]):.3f}; '
              f'điểm sai người cao nhất {max(s for _, s in impostor):.3f}, trung bình {np.mean([s for _, s in impostor]):.3f}')

    print('\n--- Kịch bản thu_ra_vao.py chấm bằng IrisCode ---')
    pipe.extractor.thresholds = rules['IrisCode']
    thu_ra_vao.ExperimentPipeline = lambda: pipe
    thu_ra_vao.main()


if __name__ == '__main__':
    main()
