import json
import os
import sys
import tempfile
import unittest
import unittest.mock

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import config, model_registry
from core.hybrid_extractor import HybridIrisFeatureExtractor, component_scores


def textured_strip(seed):
    rng = np.random.default_rng(seed)
    base = cv2.resize(rng.integers(40, 220, (16, 128)).astype(np.uint8), (config.NORM_WIDTH, config.NORM_HEIGHT),
                      interpolation=cv2.INTER_CUBIC)
    return cv2.GaussianBlur(base, (3, 3), 0)


class HybridExtractorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = model_registry.baseline_manifest()
        cls.ex = HybridIrisFeatureExtractor(
            weights_path=None, thresholds=config.load_thresholds('__khong_co__', manifest=cls.baseline))
        cls.strip_a = textured_strip(1)
        cls.strip_b = textured_strip(2)
        cls.eye = cv2.cvtColor(cv2.resize(textured_strip(3), (256, 256)), cv2.COLOR_GRAY2BGR)

    def test_vector_dimensions_match_config(self):
        f = self.ex.extract_features(self.strip_a, eye_crop=self.eye)
        self.assertEqual(f['cnn'].shape, (self.baseline['embedding']['dim'],))
        self.assertEqual(f['periocular'].shape, (config.PERIOCULAR_DIM,))
        self.assertEqual(f['gabor'].shape, (config.GABOR_DIM,))
        self.assertEqual(config.GABOR_DIM, 64, 'Gabor = 4 thang x 8 hướng x 2 thống kê')
        for v in (f['cnn'], f['periocular'], f['gabor']):
            self.assertTrue(np.isfinite(v).all())
            self.assertAlmostEqual(float(np.linalg.norm(v)), 1.0, places=4)

    def test_same_strip_matches_and_different_strip_scores_lower(self):
        f1 = self.ex.extract_features(self.strip_a, eye_crop=self.eye)
        f2 = self.ex.extract_features(self.strip_a.copy(), eye_crop=self.eye.copy())
        f3 = self.ex.extract_features(self.strip_b, eye_crop=cv2.flip(self.eye, 1))
        same_ok, same_score, scores = self.ex.match(f1, f2)
        _, diff_score, _ = self.ex.match(f1, f3)
        self.assertTrue(same_ok)
        self.assertGreater(same_score, 0.99)
        self.assertLess(diff_score, same_score)
        for key in ('cnn_score', 'gabor_score', 'weighted_hybrid', 'periocular_cent'):
            self.assertIn(key, scores)

    def test_rotation_compensation_recovers_shifted_strip(self):
        gallery = self.ex.extract_features(self.strip_a)
        shifted = np.roll(self.strip_a, -8, axis=1)
        plain = self.ex.extract_features(shifted)
        rotated = self.ex.extract_features(shifted, rotation_shifts=config.ROTATION_SHIFTS)
        self.assertGreater(component_scores(rotated, gallery)['cnn_raw'],
                           component_scores(plain, gallery)['cnn_raw'])
        self.assertGreater(component_scores(rotated, gallery)['cnn_raw'], 0.99)

    def test_mask_fills_occluded_pixels(self):
        mask = np.full(self.strip_a.shape, 255, np.uint8)
        mask[:, :100] = 0
        filled = self.ex.apply_mask(self.strip_a, mask)
        self.assertEqual(len(np.unique(filled[:, :100])), 1)
        np.testing.assert_array_equal(filled[:, 100:], self.strip_a[:, 100:])

    def test_legacy_flat_vectors_still_match(self):
        f = self.ex.extract_features(self.strip_a, eye_crop=self.eye)
        legacy = np.concatenate([f['periocular'], f['cnn']])
        with unittest.mock.patch.object(config, 'CNN_DIM', self.baseline['embedding']['dim']):
            ok, score, _ = self.ex.match(f, legacy)
        self.assertTrue(ok)
        self.assertGreater(score, 0.99)

    def test_cnn_only_template_never_authorizes(self):
        f = self.ex.extract_features(self.strip_a, eye_crop=self.eye)
        legacy = {'cnn': f['cnn']}
        ok, score, scores = self.ex.match(f, legacy)
        self.assertFalse(ok, 'Ngay cả ảnh giống hệt cũng không được mở bằng mẫu chỉ có CNN')
        self.assertGreater(score, 0.99)
        self.assertTrue(scores['needs_reenroll'])

    def test_thresholds_loaded_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'thresholds.json')
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump({'fused': 1.01, 'source': 'test'}, fh)
            strict = HybridIrisFeatureExtractor(weights_path=None, thresholds=config.load_thresholds(
                path, manifest=model_registry.baseline_manifest()))
        f = self.ex.extract_features(self.strip_a, eye_crop=self.eye)
        ok, _, _ = strict.match(f, f)
        self.assertFalse(ok, 'Ngưỡng > 1 thì không cặp nào được chấp nhận')
        self.assertEqual(config.load_thresholds('__khong_co__', manifest=model_registry.baseline_manifest())['fused'], config.DEFAULT_THRESHOLDS['fused'])


if __name__ == '__main__':
    unittest.main()
