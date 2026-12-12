import argparse
import json
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.active_liveness import BlinkObserver
from core.face_id import FaceRecognizer, MODELS
from core.segmentation import IrisSegmenter

PEOPLE, PER_PERSON, WEIGHTS = 600, 4, 'facenet_vggface2-281cebca8662.pt'


def scores(group):
    vectors = np.array([v for person in group for v in person])
    owner = np.array([i for i, person in enumerate(group) for _ in person])
    sim = vectors @ vectors.T
    upper = np.triu(np.ones(sim.shape, bool), 1)
    same = owner[:, None] == owner[None, :]
    return sim[upper & same], sim[upper & ~same]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--lfw', default='C:/DATN/datasets/lfw/raw/lfw')
    args = ap.parse_args()
    info = MODELS / 'face_model.json'
    if not info.is_file():
        info.write_text(json.dumps({'weights': WEIGHTS, 'threshold': 1.0}), encoding='utf-8')
    face = FaceRecognizer(BlinkObserver(IrisSegmenter()))
    folders = sorted(p for p in Path(args.lfw).iterdir() if p.is_dir() and len(list(p.glob('*.jpg'))) >= 2)
    random.Random(7).shuffle(folders)
    people, failed, spent, count = [], 0, 0.0, 0
    for folder in folders[:PEOPLE]:
        vectors = []
        for path in sorted(folder.glob('*.jpg'))[:PER_PERSON]:
            image = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
            t0 = time.time()
            vector = face.embed(image)
            spent += time.time() - t0
            count += 1
            if vector is None:
                failed += 1
            else:
                vectors.append(vector)
        if len(vectors) >= 2:
            people.append(vectors)
    half = len(people) // 2
    genuine_a, impostor_a = scores(people[:half])
    genuine_b, impostor_b = scores(people[half:])
    threshold = round(float(np.quantile(impostor_a, 0.999)), 4)
    report = {'weights': WEIGHTS, 'source': 'timesler/facenet-pytorch v2.2.9 (VGGFace2)', 'threshold': threshold,
              'threshold_rule': 'FAR 0,1% trên nửa A của LFW',
              'test': {'people': len(people) - half, 'genuine_pairs': int(genuine_b.size),
                       'impostor_pairs': int(impostor_b.size),
                       'far': round(float((impostor_b >= threshold).mean()), 5),
                       'frr': round(float((genuine_b < threshold).mean()), 5)},
              'images': count, 'face_not_found': failed, 'ms_per_image': round(1000 * spent / count, 1)}
    info.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
