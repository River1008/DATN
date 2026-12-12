import argparse
import os
import sys

import cv2
import numpy as np

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

IRIS, SCLERA, LID = 3, 2, 5
SUBSETS = (('cfd_final_data', 'cfd_output_images', 'cfd_output_masks'),
           ('celeb_final_data', 'celeb_output_images', 'celeb_output_masks'))


def eye_crops(image, mask, scale=1.6, min_iris_px=150):
    if mask.shape != image.shape[:2]:
        mask = cv2.resize(mask, (image.shape[1], image.shape[0]), interpolation=cv2.INTER_NEAREST)
    n, labels, stats, cents = cv2.connectedComponentsWithStats((mask == IRIS).astype(np.uint8))
    comps = sorted(range(1, n), key=lambda i: -stats[i, cv2.CC_STAT_AREA])[:2]
    comps = [i for i in comps if stats[i, cv2.CC_STAT_AREA] >= min_iris_px]
    eye_region = np.isin(mask, (IRIS, SCLERA, LID)).astype(np.uint8)
    _, eye_labels = cv2.connectedComponents(eye_region)
    out = []
    for i in sorted(comps, key=lambda i: cents[i][0]):
        cx, cy = cents[i]
        region = eye_labels == eye_labels[labels == i][0]
        xs = np.where(region.any(axis=0))[0]
        width = (xs.max() - xs.min() + 1) if len(xs) else stats[i, cv2.CC_STAT_WIDTH] * 3
        half = int(round(width * scale / 2))
        x0, y0 = int(round(cx)) - half, int(round(cy)) - half
        pad = max(0, -x0, -y0, x0 + 2 * half - image.shape[1], y0 + 2 * half - image.shape[0])
        img_p = cv2.copyMakeBorder(image, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
        msk_p = cv2.copyMakeBorder(((labels == i) * 255).astype(np.uint8), pad, pad, pad, pad,
                                   cv2.BORDER_CONSTANT, value=0)
        sl = (slice(y0 + pad, y0 + pad + 2 * half), slice(x0 + pad, x0 + pad + 2 * half))
        out.append(('L' if not out else 'R', img_p[sl], msk_p[sl]))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--src', required=True, help='Thư mục periorbital_dataset đã giải nén')
    ap.add_argument('--out', required=True)
    ap.add_argument('--size', type=int, default=256, help='Cạnh ảnh mắt ghi ra (train_unet dùng 256)')
    args = ap.parse_args()
    for sub in ('images', 'masks'):
        os.makedirs(os.path.join(args.out, sub), exist_ok=True)
    written = skipped = 0
    for folder, img_dir, msk_dir in SUBSETS:
        img_root = os.path.join(args.src, folder, img_dir)
        if not os.path.isdir(img_root):
            print(f'Bỏ qua (không có): {img_root}')
            continue
        for name in sorted(os.listdir(img_root)):
            stem, ext = os.path.splitext(name)
            if ext.lower() not in ('.jpg', '.jpeg', '.png'):
                continue
            image = cv2.imread(os.path.join(img_root, name))
            mask = cv2.imread(os.path.join(args.src, folder, msk_dir, stem + '.png'), cv2.IMREAD_GRAYSCALE)
            if image is None or mask is None:
                skipped += 1
                continue
            crops = eye_crops(image, mask)
            if not crops:
                skipped += 1
                continue
            subject_dir = os.path.join(args.out, 'images', stem)
            os.makedirs(subject_dir, exist_ok=True)
            for side, crop, iris in crops:
                if crop.size == 0:
                    continue
                crop = cv2.resize(crop, (args.size, args.size), interpolation=cv2.INTER_AREA)
                iris = cv2.resize(iris, (args.size, args.size), interpolation=cv2.INTER_NEAREST)
                cv2.imwrite(os.path.join(subject_dir, f'{stem}_{side}.png'), crop)
                cv2.imwrite(os.path.join(args.out, 'masks', f'{stem}_{side}.png'), iris)
                written += 1
    print(f'Đã ghi {written} ảnh mắt; bỏ qua {skipped} ảnh gốc (thiếu mặt nạ hoặc không thấy mống mắt).')


if __name__ == '__main__':
    main()
