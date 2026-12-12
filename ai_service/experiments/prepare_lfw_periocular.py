import argparse
import os

import cv2
import numpy as np

BOX = (80, 140, 55, 195)


def crop(image, box=BOX):
    r0, r1, c0, c1 = box
    return image[r0:r1, c0:c1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--raw', required=True, help='Thư mục lfw/ (mỗi người một thư mục con)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--min-images', type=int, default=4)
    ap.add_argument('--max-images', type=int, default=20, help='Tối đa ảnh mỗi người (tránh vài người chiếm hết)')
    ap.add_argument('--montage', default=None, help='Ghi ảnh ghép 24 mẫu để kiểm tra hộp cắt')
    args = ap.parse_args()

    people, kept_images, skipped = 0, 0, 0
    samples = []
    for name in sorted(os.listdir(args.raw)):
        folder = os.path.join(args.raw, name)
        if not os.path.isdir(folder):
            continue
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith(('.jpg', '.jpeg', '.png')))
        if len(files) < args.min_images:
            skipped += 1
            continue
        out_dir = os.path.join(args.out, name)
        os.makedirs(out_dir, exist_ok=True)
        wrote = 0
        for f in files[:args.max_images]:
            img = cv2.imread(os.path.join(folder, f))
            if img is None or img.shape[:2] != (250, 250):
                continue
            part = crop(img)
            cv2.imwrite(os.path.join(out_dir, os.path.splitext(f)[0] + '.png'), part)
            wrote += 1
            if len(samples) < 24 and wrote == 1:
                samples.append(part)
        if wrote:
            people += 1
            kept_images += wrote
    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, 'MAPPING_LOG.txt'), 'w', encoding='utf-8') as log:
        log.write(f'raw={args.raw}\nmin_images={args.min_images} max_images={args.max_images}\nbox={BOX}\n'
                  f'people_kept={people}\nimages_kept={kept_images}\npeople_skipped_few_images={skipped}\n')
    print(f'Giữ {people} người, {kept_images} ảnh; bỏ {skipped} người có < {args.min_images} ảnh.')
    if args.montage and samples:
        rows = [np.hstack(samples[i:i + 4]) for i in range(0, len(samples) - len(samples) % 4, 4)]
        cv2.imwrite(args.montage, np.vstack(rows))
        print('Ảnh ghép:', args.montage)


if __name__ == '__main__':
    main()
