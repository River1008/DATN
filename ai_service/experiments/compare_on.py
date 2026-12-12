import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments import finetune
from experiments.dataset import Sample, split_by_subject

with open(sys.argv[1], 'rb') as fh:
    data = pickle.load(fh)
samples = [Sample(p, l, s) for p, l, s in zip(data['ok_paths'], data['labels'], data['subjects'])]
_, _, test = split_by_subject(samples, (0.55, 0.15, 0.30), seed=7)
index = {p: k for k, p in enumerate(data['ok_paths'])}
records = [data['records'][index[s.path]] for s in test]
labels = np.array([s.identity for s in test])
finetune.DEVICE = finetune.pick_device('auto')
for weights in sys.argv[2:]:
    model, _ = finetune.build_backbone(weights, 'mobilenet_v3_large')
    model.to(finetune.DEVICE)
    result = finetune.eer_of(model, [r['strip'] for r in records], [r['strip_mask'] for r in records], labels)
    print(f"{Path(weights).name}: EER {100 * result['EER']:.2f}%  d' {result['d_prime']:.2f}  ({len(records)} ảnh)")
