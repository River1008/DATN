import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gemini_helper
from core import ir_pad
from gemini_helper import GeminiSecurityAssistant, is_nir_frame


def gray_frame(seed=0, mean=110, noise=30):
    rng = np.random.default_rng(seed)
    g = np.clip(rng.normal(mean, noise, (240, 240)), 0, 255).astype(np.uint8)
    return np.dstack([g, g, g])


def color_frame(seed=0):
    rng = np.random.default_rng(seed)
    return np.clip(rng.normal(120, 30, (240, 240, 3)), 0, 255).astype(np.uint8)


class NirOpticalTests(unittest.TestCase):
    def setUp(self):
        self.assistant = GeminiSecurityAssistant()
        self.box = (40, 40, 160, 160)

    def test_is_nir_frame(self):
        self.assertTrue(is_nir_frame(gray_frame()))
        self.assertTrue(is_nir_frame(gray_frame()[..., 0]))
        self.assertFalse(is_nir_frame(color_frame()))
        self.assertFalse(is_nir_frame(None))

    def test_gray_ir_frame_is_not_called_monochrome_print(self):
        eye = gray_frame(1)[80:130, 60:140]
        result = self.assistant.local_optical_liveness_check(eye, full_frame=gray_frame(1), face_box=self.box)
        self.assertNotIn(result.get('spoof_type'), ('PRINT_MONOCHROME', 'SYNTHETIC_OBJECT'))

    def test_colour_frame_keeps_colour_checks(self):
        flat = np.full((240, 240, 3), (118, 120, 122), np.uint8)
        flat += np.random.default_rng(3).integers(0, 2, flat.shape, dtype=np.uint8)
        result = self.assistant.local_optical_liveness_check(flat[80:130, 60:140], full_frame=flat, face_box=self.box)
        self.assertFalse(result['is_valid'])
        self.assertIn(result['spoof_type'], ('PRINT_MONOCHROME', 'SYNTHETIC_OBJECT'))

    def test_calibrated_ir_pad_rejects_out_of_range_frame(self):
        rows = [ir_pad.extract(gray_frame(s), self.box) for s in range(40)]
        bounds = {}
        for k in ir_pad.FEATURES:
            v = [r[k] for r in rows]
            span = max(v) - min(v)
            bounds[k] = [min(v) - .2 * span - 1e-6, max(v) + .2 * span + 1e-6]
        profile = {'bounds': bounds, 'counts': {'bona_fide': 40, 'attacks': {'phone_screen': 25}}}
        dark = gray_frame(5, mean=6, noise=2)
        with patch.object(ir_pad, 'load', return_value=profile):
            result = self.assistant.local_optical_liveness_check(dark[80:130, 60:140], full_frame=dark, face_box=self.box)
        self.assertFalse(result['is_valid'])
        self.assertEqual(result['spoof_type'], 'IR_PAD')

    def test_uncalibrated_ir_is_reported_so_callers_keep_blink(self):
        with patch.object(ir_pad, 'load', return_value=None):
            result = self.assistant.local_optical_liveness_check(gray_frame(2)[80:130, 60:140], full_frame=gray_frame(2),
                                                                 face_box=self.box)
        if result.get('is_valid'):
            self.assertEqual(result['ir_pad'], 'uncalibrated')


if __name__ == '__main__':
    unittest.main()
