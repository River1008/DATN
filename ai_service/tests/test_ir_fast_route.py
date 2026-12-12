import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import cv2
import numpy as np
from fastapi import UploadFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import ir_pad


def texture(seed):
    rng = np.random.default_rng(seed)
    base = cv2.GaussianBlur(rng.integers(0, 255, (240, 320), dtype=np.uint8), (0, 0), 6)
    return cv2.normalize(base, None, 40, 200, cv2.NORM_MINMAX)


def jpeg(gray, noise_seed=None):
    g = gray.copy()
    if noise_seed is not None:
        g = np.clip(g.astype(np.int16) + np.random.default_rng(noise_seed).integers(-3, 4, g.shape), 0, 255).astype(np.uint8)
    return cv2.imencode('.jpg', np.dstack([g, g, g]))[1].tobytes()


def open_profile():
    bounds = {k: [-1e9, 1e9] for k in ir_pad.FEATURES}
    return {'bounds': bounds, 'counts': {'bona_fide': 99, 'attacks': {'phone_screen': 99}}}


class IrFastRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        spec = importlib.util.spec_from_file_location('isolated_iris_api_ir', ROOT / 'main.py')
        cls.api = importlib.util.module_from_spec(spec)
        replacements = {'core.hybrid_extractor': SimpleNamespace(HybridIrisFeatureExtractor=Mock),
                        'gemini_helper': SimpleNamespace(GeminiSecurityAssistant=Mock)}
        with patch.dict(sys.modules, replacements), patch.dict(os.environ, {
                'IRIS_BIOMETRIC_FILE': str(Path(cls.temp.name) / 'never-written.json')}):
            spec.loader.exec_module(cls.api)
        cls.route = next(r for r in cls.api.app.routes if r.path == '/api/liveness/ir')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def call(self, frames):
        ups = [UploadFile(file=io.BytesIO(b), filename='f.jpg') for b in frames]
        resp = self.route.endpoint(f1=ups[0], f2=ups[1], f3=ups[2])
        return json.loads(resp.body) if hasattr(resp, 'body') else resp, getattr(resp, 'status_code', 200)

    def frames(self, same=True):
        base = texture(1)
        return [jpeg(base if same else texture(10 + i), noise_seed=i) for i in range(3)]

    def patches(self, profile=None, eyes=True, optical=True):
        eye = ((32, 32, 8), (32, 32, 20), np.full((64, 64), 90, np.uint8), (32, 32, 8), (32, 32, 20))
        stack = [patch.object(ir_pad, 'load', return_value=profile),
                 patch.object(self.api.segmenter, 'detect_face', return_value=[(60, 40, 160, 160)]),
                 patch.object(self.api.segmenter, 'segment_all', return_value=[eye] if eyes else []),
                 patch.object(self.api.ai_assistant, 'local_optical_liveness_check',
                              return_value={'is_valid': optical, 'reason': 'x', 'spoof_type': 'SCREEN_REPLAY'})]
        return stack

    def run_with(self, frames, **kw):
        stack = self.patches(**kw)
        for p in stack:
            p.start()
        try:
            return self.call(frames)
        finally:
            for p in stack:
                p.stop()

    def test_uncalibrated_never_issues_proof(self):
        for profile in (None, {'bounds': {}, 'counts': {'bona_fide': 99, 'attacks': {'a': 99}}},
                        {'bounds': {'mean': [0, 255]}, 'counts': {'bona_fide': 3, 'attacks': {'a': 99}}}):
            data, _ = self.run_with(self.frames(), profile=profile)
            self.assertFalse(data['fast'])
            self.assertEqual(data['reason'], 'uncalibrated')
            self.assertNotIn('proof', data)

    def test_all_layers_pass_issues_single_use_proof_for_last_frame(self):
        frames = self.frames()
        data, _ = self.run_with(frames, profile=open_profile())
        self.assertTrue(data['fast'], data)
        ok, earlier = self.api.liveness.take(data['proof'], frames[-1])
        self.assertTrue(ok)
        self.assertEqual(len(earlier), 2)
        self.assertFalse(self.api.liveness.take(data['proof'], frames[-1])[0])

    def test_proof_is_bound_to_the_last_frame(self):
        frames = self.frames()
        data, _ = self.run_with(frames, profile=open_profile())
        self.assertFalse(self.api.liveness.take(data['proof'], frames[0])[0])

    def test_colour_frames_cannot_use_fast_path(self):
        colour = [cv2.imencode('.jpg', np.random.default_rng(i).integers(30, 220, (240, 320, 3), dtype=np.uint8))[1].tobytes()
                  for i in range(3)]
        data, _ = self.run_with(colour, profile=open_profile())
        self.assertEqual((data['fast'], data['reason']), (False, 'not_nir'))

    def test_spoof_verdict_blocks_fast_path(self):
        profile = open_profile()
        profile['bounds']['mean'] = [250, 255]
        data, _ = self.run_with(self.frames(), profile=profile)
        self.assertEqual((data['fast'], data['reason']), (False, 'ir_pad_spoof'))

    def test_different_faces_between_frames_block_fast_path(self):
        data, _ = self.run_with(self.frames(same=False), profile=open_profile())
        self.assertEqual((data['fast'], data['reason']), (False, 'face_changed'))

    def test_missing_eye_or_failed_optical_blocks_fast_path(self):
        self.assertEqual(self.run_with(self.frames(), profile=open_profile(), eyes=False)[0]['reason'], 'no_eye')
        data, _ = self.run_with(self.frames(), profile=open_profile(), optical=False)
        self.assertEqual((data['fast'], data['reason']), (False, 'optical'))

    def test_duplicate_frames_rejected(self):
        one = self.frames()[0]
        data, status = self.run_with([one, one, one], profile=open_profile())
        self.assertEqual(status, 400)
        self.assertFalse(data['fast'])


if __name__ == '__main__':
    unittest.main()
