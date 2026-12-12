import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np
import torch
import torch.nn as nn
import torchvision.models as tvm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import config, model_registry as reg, unet
from core.hybrid_extractor import HybridIrisFeatureExtractor, cosine_pair
from core.noise_mask import eye_noise_mask


def resnet18_checkpoint(path):
    model = tvm.resnet18(weights=None)
    model.fc = nn.Identity()
    torch.save({'backbone': model.state_dict(), 'meta': {'arch': 'resnet18', 'loss': 'ce', 'val_EER': 0.05,
                                                         'test_EER_after': 0.06}}, path)
    return path


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.models = os.path.join(self.tmp.name, 'models')
        os.makedirs(self.models)
        self.patches = [patch.object(reg, 'MODELS_DIR', self.models),
                        patch.object(reg, 'MANIFEST_PATH', os.path.join(self.models, 'active_model.json'))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def manifest(self, weights='emb.pt', sha=None, dim=512):
        path = os.path.join(self.models, 'emb.pt')
        with open(path, 'wb') as f:
            f.write(b'trong-so')
        return {'model_version': 'test-v1',
                'segmentation': {'type': 'classical', 'weights': None},
                'embedding': {'arch': 'resnet18', 'weights': weights, 'source': 'finetuned', 'dim': dim,
                              'sha256': sha or reg.sha256_file(path)},
                'thresholds': {'decision': 'iris_only', 'cnn_only': 0.6, 'fused': 0.7, 'source': 'validation'}}

    def test_no_manifest_is_baseline(self):
        m = reg.load_active()
        self.assertEqual((m['source'], m['embedding']['arch'], m['embedding']['dim']), ('baseline', 'mobilenet_v2', 1280))

    def test_roundtrip_and_hash_check(self):
        reg.write_manifest(self.manifest())
        m = reg.load_active()
        self.assertEqual((m['source'], m['model_version'], m['embedding']['dim']), ('manifest', 'test-v1', 512))
        with open(os.path.join(self.models, 'emb.pt'), 'ab') as f:
            f.write(b'bi-thay')
        with self.assertRaises(reg.ManifestError):
            reg.load_active()

    def test_weights_outside_models_dir_rejected(self):
        reg.write_manifest(self.manifest(weights='../ngoai.pt'))
        with self.assertRaises(reg.ManifestError):
            reg.load_active(verify_hash=False)

    def test_wrong_dimension_rejected(self):
        reg.write_manifest(self.manifest(dim=1280))
        with self.assertRaises(reg.ManifestError):
            reg.load_active()

    def test_previous_manifest_kept_for_rollback(self):
        reg.write_manifest(self.manifest())
        reg.write_manifest(dict(self.manifest(), model_version='test-v2'))
        with open(os.path.join(self.models, 'active_model.prev.json'), encoding='utf-8') as f:
            self.assertEqual(json.load(f)['model_version'], 'test-v1')


class ThresholdBindingTests(unittest.TestCase):
    def test_thresholds_of_other_model_ignored_on_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'thresholds.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump({'fused': 0.5, 'binding': reg.binding_of(None, 'resnet18', 'abc')}, f)
            t = config.load_thresholds(path, manifest=reg.baseline_manifest())
            self.assertEqual(t['fused'], config.DEFAULT_THRESHOLDS['fused'])
            self.assertIn('chưa kích hoạt', t['source'])
            with open(path, 'w', encoding='utf-8') as f:
                json.dump({'fused': 0.5, 'binding': reg.binding_of(None, 'mobilenet_v2', None)}, f)
            self.assertEqual(config.load_thresholds(path, manifest=reg.baseline_manifest())['fused'], 0.5)

    def test_manifest_thresholds_win(self):
        m = {'source': 'manifest', 'thresholds': {'decision': 'iris_only', 'cnn_only': 0.61}}
        t = config.load_thresholds('__khong_co__', manifest=m)
        self.assertEqual((t['decision'], t['cnn_only']), ('iris_only', 0.61))


class MatchingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.ex = HybridIrisFeatureExtractor(weights_path=resnet18_checkpoint(os.path.join(cls.tmp.name, 'r18.pt')))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_dimension_mismatch_never_scores(self):
        self.assertEqual(cosine_pair(np.ones(1280), np.ones(512)), (0.0, 0.0))
        ok, score, s = self.ex.match({'cnn': np.ones(512), 'periocular': np.ones(1280)},
                                     {'cnn': np.ones(1280), 'periocular': np.ones(1280)})
        self.assertFalse(ok)
        self.assertEqual((score, s['method'], s['needs_reenroll']), (0.0, 'model_mismatch_rejected', True))

    def test_trained_backbone_dims_and_separate_periocular(self):
        self.assertEqual((self.ex.model.arch, self.ex.embedding_dim, self.ex.backbone_source), ('resnet18', 512, 'finetuned'))
        self.assertIsNot(self.ex.peri_model, self.ex.model)
        eye = np.random.default_rng(0).integers(0, 255, (256, 256), dtype=np.uint8)
        f = self.ex.extract_features(np.full((64, 512), 120, np.uint8), eye_crop=eye, rotation_shifts=(-8, 0, 8))
        self.assertEqual((f['cnn'].size, f['periocular'].size, len(f['cnn_rotations'])), (512, 1280, 3))
        np.testing.assert_allclose(f['cnn'], f['cnn_rotations'][1])

    def test_iris_only_rule(self):
        rng = np.random.default_rng(1)
        a = rng.normal(size=512)
        near, far = a + 0.05 * rng.normal(size=512), rng.normal(size=512)
        t = dict(config.DEFAULT_THRESHOLDS, decision='iris_only', cnn_only=0.8)
        with patch.object(self.ex, 'thresholds', t):
            ok, _, s = self.ex.match({'cnn': near}, {'cnn': a})
            self.assertTrue(ok)
            self.assertEqual(s['method'], 'iris_embedding_cosine')
            self.assertFalse(self.ex.match({'cnn': far}, {'cnn': a})[0])


def annulus(center=(128, 120), pupil=30, iris=80, size=256):
    m = np.zeros((size, size), np.uint8)
    cv2.circle(m, center, iris, 255, -1)
    cv2.circle(m, center, pupil, 0, -1)
    return m


class UNetThreeClassTests(unittest.TestCase):
    def test_three_class_output(self):
        model = unet.build_unet(base=4, classes=3).eval()
        with torch.no_grad():
            self.assertEqual(tuple(model(torch.zeros(1, 1, 256, 256)).shape), (1, 3, 256, 256))
        masks = unet.predict_masks(model, np.zeros((200, 300), np.uint8))
        self.assertEqual((masks['iris'].shape, masks['pupil'].shape), ((200, 300), (200, 300)))

    def test_labels_from_iris_and_pupil_boundary(self):
        iris = annulus()
        boundary = np.zeros_like(iris)
        cv2.circle(boundary, (128, 120), 30, 255, 1)
        labels = unet.labels_from_masks(iris, boundary)
        self.assertEqual(int(labels[120, 128]), 2)
        self.assertEqual(int(labels[120, 128 + 55]), 1)
        self.assertEqual(int(labels[5, 5]), 0)
        derived = unet.labels_from_masks(iris)
        self.assertEqual(int(derived[120, 128]), 2)

    def test_circle_fit_survives_eyelid_occlusion(self):
        iris = annulus()
        iris[:70] = 0
        iris[185:] = 0
        pupil = np.zeros_like(iris)
        cv2.circle(pupil, (128, 120), 30, 255, -1)
        (px, py, pr), (ix, iy, ir) = unet.circles_from_masks(iris, pupil)
        self.assertLessEqual(abs(pr - 30), 2)
        self.assertLessEqual(abs(ir - 80), 3)
        self.assertLessEqual(abs(ix - 128) + abs(iy - 120), 4)

    def test_noise_mask_from_unet(self):
        gray = np.full((256, 256), 120, np.uint8)
        visible = annulus()
        visible[:80] = 0
        mask, info = eye_noise_mask(gray, (128, 120, 30), (128, 120, 80), {'_unet_iris_mask': visible})
        self.assertEqual(info['mask_source'], 'unet')
        self.assertEqual(int(mask[60, 128]), 0)
        self.assertEqual(int(mask[170, 128]), 255)
        _, info2 = eye_noise_mask(gray, (128, 120, 30), (128, 120, 80), None)
        self.assertEqual(info2['mask_source'], 'heuristic')


class ActivateModelTests(unittest.TestCase):
    def test_activate_valid_bundle_and_refuse_foreign_thresholds(self):
        from experiments import activate_model
        with tempfile.TemporaryDirectory() as tmp:
            models = os.path.join(tmp, 'models')
            os.makedirs(models)
            weights = resnet18_checkpoint(os.path.join(tmp, 'r18.pt'))
            sha = reg.sha256_file(weights)
            thr = os.path.join(tmp, 'thr.json')
            with open(thr, 'w', encoding='utf-8') as f:
                json.dump({'decision': 'iris_only', 'cnn_only': 0.6, 'fused': 0.7, 'source': 'val',
                           'binding': reg.binding_of(None, 'resnet18', 'sai-ma-bam')}, f)
            argv = ['activate', '--embedding', weights, '--thresholds', thr, '--version', 'test-r18']
            with patch.object(reg, 'MODELS_DIR', models), \
                    patch.object(reg, 'MANIFEST_PATH', os.path.join(models, 'active_model.json')), \
                    patch.object(sys, 'argv', argv):
                with self.assertRaises(SystemExit):
                    activate_model.main()
                self.assertFalse(os.path.isfile(reg.MANIFEST_PATH))
                with open(thr, 'w', encoding='utf-8') as f:
                    json.dump({'decision': 'iris_only', 'cnn_only': 0.6, 'fused': 0.7, 'source': 'val',
                               'binding': reg.binding_of(None, 'resnet18', sha)}, f)
                activate_model.main()
                m = reg.load_active()
                self.assertEqual((m['model_version'], m['embedding']['arch'], m['embedding']['dim']), ('test-r18', 'resnet18', 512))
                self.assertTrue(os.path.isfile(m['embedding']['path']))
                self.assertEqual(m['thresholds']['decision'], 'iris_only')
                with patch.object(sys, 'argv', ['activate', '--baseline']):
                    activate_model.main()
                self.assertEqual(reg.load_active()['source'], 'baseline')


if __name__ == '__main__':
    unittest.main()
