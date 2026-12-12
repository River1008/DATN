import argparse
import csv
import os
import random
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from experiments.dataset import IMAGE_EXT


def circle_from_points(p1, p2, p3):
    (x1, y1), (x2, y2), (x3, y3) = p1, p2, p3
    a = np.array([[x2 - x1, y2 - y1], [x3 - x1, y3 - y1]], dtype=float)
    b = 0.5 * np.array([x2 ** 2 - x1 ** 2 + y2 ** 2 - y1 ** 2, x3 ** 2 - x1 ** 2 + y3 ** 2 - y1 ** 2])
    cx, cy = np.linalg.solve(a, b)
    return cx, cy, float(np.hypot(x1 - cx, y1 - cy))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--images', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--count', type=int, default=100)
    ap.add_argument('--seed', type=int, default=7)
    args = ap.parse_args()
    paths = [os.path.relpath(os.path.join(b, f), args.images) for b, _, fs in os.walk(args.images)
             for f in fs if f.lower().endswith(IMAGE_EXT)]
    random.Random(args.seed).shuffle(paths)
    done = set()
    if os.path.isfile(args.out):
        with open(args.out, encoding='utf-8-sig') as f:
            done = {r['image'] for r in csv.DictReader(f)}
    new_file = not os.path.isfile(args.out)
    out = open(args.out, 'a', newline='', encoding='utf-8')
    writer = csv.writer(out)
    if new_file:
        writer.writerow(['image', 'pupil_x', 'pupil_y', 'pupil_r', 'iris_x', 'iris_y', 'iris_r'])
    points = []
    cv2.namedWindow('label')
    cv2.setMouseCallback('label', lambda e, x, y, *_: points.append((x, y)) if e == cv2.EVENT_LBUTTONDOWN else None)
    labelled = len(done)
    for rel in paths:
        if labelled >= args.count:
            break
        if rel in done:
            continue
        image = cv2.imread(os.path.join(args.images, rel))
        if image is None:
            continue
        points.clear()
        while True:
            view = image.copy()
            for p in points:
                cv2.circle(view, p, 2, (0, 0, 255), -1)
            if len(points) >= 3:
                cx, cy, r = circle_from_points(*points[:3])
                cv2.circle(view, (int(cx), int(cy)), int(r), (0, 255, 0), 1)
            if len(points) >= 6:
                cx, cy, r = circle_from_points(*points[3:6])
                cv2.circle(view, (int(cx), int(cy)), int(r), (255, 255, 0), 1)
            step = 'ĐỒNG TỬ' if len(points) < 3 else 'MỐNG MẮT'
            cv2.putText(view, f'{labelled + 1}/{args.count} {step}'.encode('ascii', 'ignore').decode(), (5, 15),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
            cv2.imshow('label', view)
            key = cv2.waitKey(30) & 0xFF
            if key == ord('q'):
                out.close()
                return
            if key == ord('r'):
                points.clear()
            if key == ord('s'):
                break
            if len(points) >= 6:
                p = circle_from_points(*points[:3])
                i = circle_from_points(*points[3:6])
                writer.writerow([rel, *[f'{v:.2f}' for v in p], *[f'{v:.2f}' for v in i]])
                out.flush()
                labelled += 1
                break
    out.close()


if __name__ == '__main__':
    main()
