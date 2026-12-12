import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import ir_pad


def frame(mean, noise, seed=0):
    rng = np.random.default_rng(seed)
    return np.clip(rng.normal(mean, noise, (240, 240)), 0, 255).astype(np.uint8)


class IrPadTest(unittest.TestCase):
    def profile(self, n=40, attacks=None):
        rows = [ir_pad.extract(frame(110, 25, s)) for s in range(n)]
        bounds = {}
        for k in ir_pad.FEATURES:
            v = [r[k] for r in rows]
            bounds[k] = [min(v) - .2 * abs(max(v) - min(v)) - 1e-6, max(v) + .2 * abs(max(v) - min(v)) + 1e-6]
        return {'bounds': bounds, 'counts': {'bona_fide': n, 'attacks': attacks if attacks is not None else {'phone_screen': 25}}}

    def test_features_complete_and_gray_has_no_chroma(self):
        f = ir_pad.extract(frame(100, 20))
        self.assertEqual(set(f), set(ir_pad.FEATURES))
        self.assertEqual(f['chroma'], 0.0)

    def test_color_frame_has_chroma(self):
        bgr = np.dstack([frame(60, 5), frame(120, 5), frame(200, 5)])
        self.assertGreater(ir_pad.extract(bgr)['chroma'], 20)

    def test_uncalibrated_without_profile_or_samples(self):
        f = ir_pad.extract(frame(110, 25))
        self.assertEqual(ir_pad.decide(f, None)[0], 'uncalibrated')
        few = self.profile(n=5)
        self.assertEqual(ir_pad.decide(f, few)[0], 'uncalibrated')
        self.assertEqual(ir_pad.decide(f, self.profile(attacks={}))[0], 'uncalibrated')
        self.assertEqual(ir_pad.decide(f, self.profile(attacks={'x': 3}))[0], 'uncalibrated')

    def test_live_inside_and_spoof_outside(self):
        p = self.profile()
        self.assertEqual(ir_pad.decide(ir_pad.extract(frame(110, 25, 99)), p)[0], 'live')
        dark = ir_pad.decide(ir_pad.extract(frame(8, 2, 1)), p)
        self.assertEqual(dark[0], 'spoof')
        self.assertIn('mean', dark[1])

    def test_color_image_cannot_pass_as_ir(self):
        p = self.profile()
        bgr = np.dstack([frame(110, 25, 1), frame(150, 25, 2), frame(60, 25, 3)])
        self.assertEqual(ir_pad.decide(ir_pad.extract(bgr), p)[0], 'spoof')


if __name__ == '__main__':
    unittest.main()
