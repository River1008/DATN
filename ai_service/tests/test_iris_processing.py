import os
import sys
import unittest

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import config, iriscode
from core.noise_mask import annulus_mask, build_noise_mask
from core.normalization import IrisNormalizer
from core.segmentation import IrisSegmenter


def synthetic_eye(pupil_r=22, iris_r=70, seed=0, eyelid=False, glint=False):
    rng = np.random.default_rng(seed)
    img = np.full((256, 256), 200, np.uint8)
    texture = cv2.resize(rng.integers(60, 120, (32, 32)).astype(np.uint8), (256, 256))
    iris = annulus_mask(img.shape, (128, 128, 0), (128, 128, iris_r)) > 0
    img[iris] = texture[iris]
    cv2.circle(img, (128, 128), pupil_r, 15, -1)
    if eyelid:
        img[:128 - iris_r + 25, :] = 170
    if glint:
        cv2.circle(img, (140, 120), 5, 255, -1)
    return img


class IrisProcessingTests(unittest.TestCase):
    def test_integro_differential_finds_outer_boundary(self):
        img = cv2.GaussianBlur(synthetic_eye(iris_r=70), (7, 7), 0)
        r = IrisSegmenter.integro_differential_radius(img, (128, 128), 22)
        self.assertIsNotNone(r)
        self.assertLessEqual(abs(r - 70), 4)

    def test_segmentation_reports_boundary_method(self):
        seg = IrisSegmenter(unet_model_path='')
        result = seg.segment_single_hd(synthetic_eye(), (0, 0, 256, 256))
        self.assertIsNotNone(result)
        self.assertIn(seg.last_segment_info['iris_method'], ('hough', 'integro_differential', 'ratio_fallback'))
        self.assertLessEqual(abs(result[0][2] - 22), 5)

    def test_noise_mask_removes_reflection_and_keeps_iris(self):
        img = synthetic_eye(glint=True)
        mask, info = build_noise_mask(img, (128, 128, 22), (128, 128, 70), use_eyelids=False)
        self.assertEqual(mask[120, 140], 0, 'điểm phản sáng bị loại')
        self.assertEqual(mask[128, 128], 0, 'đồng tử không thuộc vùng mống mắt')
        self.assertEqual(mask[5, 5], 0, 'ngoài mống mắt bị loại')
        self.assertGreater(info['valid_fraction'], 0.8)

    def test_noise_mask_removes_upper_eyelid(self):
        img = synthetic_eye(eyelid=True)
        mask, info = build_noise_mask(img, (128, 128, 22), (128, 128, 70))
        self.assertTrue(info['upper_eyelid'])
        self.assertEqual(int(mask[128 - 65, 128]), 0, 'phần bị mí che bị loại')
        self.assertEqual(int(mask[128 + 50, 128]), 255, 'phần dưới không bị che vẫn giữ')

    def test_normalized_mask_matches_strip(self):
        img = synthetic_eye()
        norm = IrisNormalizer()
        strip = norm.normalize(img, (128, 128, 22), (128, 128, 70))
        mask, _ = build_noise_mask(img, (128, 128, 22), (128, 128, 70))
        strip_mask = norm.normalize_mask(mask, (128, 128, 22), (128, 128, 70))
        self.assertEqual(strip.shape, (config.NORM_HEIGHT, config.NORM_WIDTH))
        self.assertEqual(strip_mask.shape, strip.shape)
        self.assertTrue(set(np.unique(strip_mask)) <= {0, 255})

    def test_iriscode_rotation_and_different_eyes(self):
        norm = IrisNormalizer(use_clahe=False)
        a = norm.normalize(synthetic_eye(seed=1), (128, 128, 22), (128, 128, 70))
        b = norm.normalize(synthetic_eye(seed=2), (128, 128, 22), (128, 128, 70))
        ta, tb = iriscode.encode(a), iriscode.encode(b)
        rotated = iriscode.encode(np.roll(a, 6, axis=1))
        self.assertGreater(iriscode.similarity(ta, rotated), 0.95, 'bù xoay khôi phục mẫu bị xoay')
        self.assertLess(iriscode.similarity(ta, rotated, shifts=(0,)), iriscode.similarity(ta, rotated))
        self.assertLess(iriscode.similarity(ta, tb), 0.75, 'hai mắt khác nhau gần như độc lập (HD ~ 0,5)')


if __name__ == '__main__':
    unittest.main()
