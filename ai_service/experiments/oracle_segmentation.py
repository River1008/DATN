import argparse
import os
import sys

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import unet
from experiments import evaluate
from experiments import pipeline as pl

STATS = {'oracle': 0, 'fallback': 0}


class _Cv2Proxy:
    current = None

    def __getattr__(self, name):
        return getattr(cv2, name)

    def imread(self, path, *a, **k):
        _Cv2Proxy.current = path
        return cv2.imread(path, *a, **k)


def install(mask_dir):
    original = pl.ExperimentPipeline.segment

    def segment(self, image):
        base = os.path.splitext(os.path.basename(_Cv2Proxy.current or ''))[0]
        mask = cv2.imread(os.path.join(mask_dir, base + '.png'), cv2.IMREAD_GRAYSCALE)
        if mask is not None:
            color = image if image.ndim == 3 else cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            crop_color, transform = pl.to_eye_crop(color)
            h, w = mask.shape
            side = max(h, w)
            top, left = (side - h) // 2, (side - w) // 2
            sq = cv2.copyMakeBorder(mask, top, side - h - top, left, side - w - left, cv2.BORDER_CONSTANT, value=0)
            mask_crop = cv2.resize(sq, crop_color.shape[:2][::-1], interpolation=cv2.INTER_NEAREST)
            circles = unet.circles_from_masks(mask_crop)
            if circles is not None:
                STATS['oracle'] += 1
                crop_enhanced = self.segmenter.clahe.apply(cv2.cvtColor(crop_color, cv2.COLOR_BGR2GRAY))
                info = {'iris_method': 'oracle_mask', 'pupil_method': 'oracle_mask'}
                return {'crop_enhanced': crop_enhanced, 'pupil': circles[0], 'iris': circles[1],
                        'transform': transform, 'iris_method': 'oracle_mask', 'seg_info': info}
        STATS['fallback'] += 1
        return original(self, image)

    pl.ExperimentPipeline.segment = segment
    evaluate.cv2 = _Cv2Proxy()


def main():
    argv = sys.argv[1:]
    split = argv.index('--') if '--' in argv else len(argv)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--masks', required=True, help='Thư mục mặt nạ chuẩn (cùng tên ảnh, đuôi .png)')
    args = ap.parse_args(argv[:split])
    install(args.masks)
    sys.argv = [evaluate.__file__] + argv[split + 1:]
    evaluate.main()
    print(f"Đường tròn từ mặt nạ chuẩn: {STATS['oracle']} ảnh; dùng phân vùng thường: {STATS['fallback']} ảnh")


if __name__ == '__main__':
    main()
