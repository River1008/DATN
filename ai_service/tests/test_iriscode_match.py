import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import config, iriscode, model_registry
from core.hybrid_extractor import HybridIrisFeatureExtractor


def strip(seed):
    rng = np.random.default_rng(seed)
    base = rng.normal(128, 40, (64, 512))
    return np.clip(base, 0, 255).astype(np.uint8)


def packed(seed, shift=0):
    img = np.roll(strip(seed), shift, axis=1)
    return iriscode.pack(*iriscode.encode(img, np.full((64, 512), 255, np.uint8)))


class IrisCodeMatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t = dict(config.DEFAULT_THRESHOLDS, decision='iriscode', hamming_max=0.3734)
        cls.ex = HybridIrisFeatureExtractor(weights_path=None, thresholds=t)

    def test_pack_roundtrip(self):
        code, valid = iriscode.encode(strip(1), None)
        out = iriscode.unpack(iriscode.pack(code, valid))
        self.assertTrue((out[0] == code).all() and (out[1] == valid).all())
        self.assertEqual(iriscode.pack(code, valid).size, iriscode.PACKED_LEN)

    def test_same_eye_matches_even_when_rotated(self):
        ok, score, info = self.ex.match({'iriscode': packed(1, 6)}, {'iriscode': packed(1)})
        self.assertTrue(ok, info)
        self.assertGreater(score, 0.9)
        self.assertEqual(info['method'], 'iriscode_hamming')

    def test_different_eye_rejected(self):
        ok, _, info = self.ex.match({'iriscode': packed(1)}, {'iriscode': packed(2)})
        self.assertFalse(ok)
        self.assertAlmostEqual(info['hamming'], 0.5, delta=0.05)

    def test_template_without_iriscode_never_authorizes(self):
        f = {'iriscode': packed(1), 'cnn': np.ones(8)}
        ok, score, info = self.ex.match(f, {'cnn': np.ones(8)})
        self.assertFalse(ok)
        self.assertEqual(score, 0.0)
        self.assertTrue(info['needs_reenroll'])

    def test_corrupt_template_rejected(self):
        ok, _, _ = self.ex.match({'iriscode': packed(1)}, {'iriscode': np.arange(10)})
        self.assertFalse(ok)

    def test_threshold_is_loaded_from_manifest_keys(self):
        self.assertIn('hamming_max', config.DEFAULT_THRESHOLDS)


if __name__ == '__main__':
    unittest.main()
