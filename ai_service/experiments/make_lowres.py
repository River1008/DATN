import argparse
import pickle
import random
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.noise_mask import eye_noise_mask
from experiments.pipeline import ExperimentPipeline


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--features', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--diameter', type=float, nargs=2, default=(16, 30))
    ap.add_argument('--noise', type=float, default=3.0)
    ap.add_argument('--seed', type=int, default=7)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    noise = np.random.default_rng(args.seed)
    with open(args.features, 'rb') as fh:
        data = pickle.load(fh)
    pipe = ExperimentPipeline()
    keep = {'records': [], 'labels': [], 'subjects': [], 'ok_paths': []}
    for path, label, subject, record in zip(data['ok_paths'], data['labels'], data['subjects'], data['records']):
        image = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)
        diameter = 2 * record['iris'][2] / record['transform'][2]
        factor = rng.uniform(*args.diameter) / diameter
        small = cv2.resize(image, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)
        small = cv2.GaussianBlur(small, (0, 0), rng.uniform(0.3, 0.9))
        small = np.clip(small + noise.normal(0, args.noise, small.shape), 0, 255).astype(np.uint8)
        seg = pipe.segment(small)
        if seg is None:
            continue
        crop, pupil, iris = seg['crop_enhanced'], seg['pupil'], seg['iris']
        mask, _ = eye_noise_mask(crop, pupil, iris, seg['seg_info'])
        keep['records'].append({'strip': pipe.norm_clahe.normalize(crop, pupil, iris),
                                'strip_mask': pipe.norm_clahe.normalize_mask(mask, pupil, iris)})
        keep['labels'].append(label)
        keep['subjects'].append(subject)
        keep['ok_paths'].append(path)
    with open(args.out, 'wb') as fh:
        pickle.dump(keep, fh)
    print(f"{args.out}: {len(keep['records'])}/{len(data['ok_paths'])} ảnh phân đoạn được")


if __name__ == '__main__':
    main()
