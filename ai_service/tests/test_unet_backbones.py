import os
import subprocess
import sys
import tempfile
import unittest

import cv2
import numpy as np
import torch
import torch.nn as nn
import torchvision.models as tvm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core import unet
from core.hybrid_extractor import build_backbone
from core.segmentation import IrisSegmenter


def annulus(size=256, center=(128, 120), pupil=30, iris=80):
    mask = np.zeros((size, size), np.uint8)
    cv2.circle(mask, center, iris, 255, -1)
    cv2.circle(mask, center, pupil, 0, -1)
    return mask


class UNetTests(unittest.TestCase):
    def test_forward_keeps_resolution(self):
        model = unet.build_unet(base=4).eval()
        with torch.no_grad():
            out = model(torch.zeros(2, 1, 256, 256))
        self.assertEqual(tuple(out.shape), (2, 1, 256, 256))

    def test_circles_from_ideal_mask(self):
        circles = unet.circles_from_mask(annulus())
        self.assertIsNotNone(circles)
        (px, py, pr), (ix, iy, ir) = circles
        self.assertLessEqual(abs(px - 128) + abs(py - 120), 2)
        self.assertLessEqual(abs(pr - 30), 2)
        self.assertLessEqual(abs(ir - 80), 2)

    def test_unreliable_masks_fall_back(self):
        self.assertIsNone(unet.circles_from_mask(np.zeros((256, 256), np.uint8)), 'mặt nạ rỗng')
        solid = np.zeros((256, 256), np.uint8)
        cv2.circle(solid, (128, 128), 80, 255, -1)
        self.assertIsNone(unet.circles_from_mask(solid), 'không có lỗ đồng tử')

    def test_iris_only_mask_finds_pupil_with_daugman(self):
        gray = np.full((256, 256), 200, np.uint8)
        cv2.circle(gray, (130, 124), 70, 110, -1)
        cv2.circle(gray, (134, 126), 26, 25, -1)
        cv2.circle(gray, (150, 108), 6, 255, -1)
        solid = np.zeros_like(gray)
        cv2.circle(solid, (130, 124), 70, 255, -1)
        cv2.rectangle(solid, (0, 0), (255, 64), 0, -1)
        circles = unet.circles_from_masks(solid, None, gray=gray)
        self.assertIsNotNone(circles)
        (px, py, pr), (ix, iy, ir) = circles
        self.assertLessEqual(abs(ix - 130) + abs(iy - 124), 4)
        self.assertLessEqual(abs(ir - 70), 4)
        self.assertLessEqual(abs(px - 134) + abs(py - 126), 4)
        self.assertLessEqual(abs(pr - 26), 3)
        flat = np.full_like(gray, 120)
        self.assertIsNone(unet.circles_from_masks(solid, None, gray=flat))

    def test_small_iris_does_not_crash(self):
        gray = np.full((64, 64), 200, np.uint8)
        cv2.circle(gray, (32, 32), 14, 110, -1)
        cv2.circle(gray, (32, 32), 5, 20, -1)
        for ir in range(5, 16):
            unet.pupil_inside_iris(gray, (32, 32, ir))
        for pr in range(3, 12):
            IrisSegmenter.integro_differential_radius(gray, (32, 32), pr)

    def test_prepare_periorbital_crops_each_eye(self):
        from experiments.prepare_periorbital import eye_crops
        image = np.full((200, 500, 3), 180, np.uint8)
        mask = np.zeros((200, 500), np.uint8)
        for cx in (120, 380):
            cv2.ellipse(mask, (cx, 100), (70, 30), 0, 0, 360, 2, -1)
            cv2.circle(mask, (cx, 100), 25, 3, -1)
        crops = eye_crops(image, mask)
        self.assertEqual([c[0] for c in crops], ['L', 'R'])
        for _, crop, iris in crops:
            self.assertEqual(crop.shape[0], crop.shape[1])
            self.assertEqual(crop.shape[:2], iris.shape)
            ys, xs = np.nonzero(iris)
            self.assertLessEqual(abs(xs.mean() - iris.shape[1] / 2) + abs(ys.mean() - iris.shape[0] / 2), 3)

    def test_dice_iou(self):
        a = annulus()
        self.assertEqual(unet.dice_iou(a, a), (1.0, 1.0))
        shifted = np.roll(a, 20, axis=1)
        dice, iou = unet.dice_iou(a, shifted)
        self.assertTrue(0 < iou < dice < 1)
        self.assertEqual(unet.dice_iou(np.zeros((4, 4)), np.zeros((4, 4))), (1.0, 1.0))

    def test_no_weights_means_classical_segmentation(self):
        self.assertEqual(unet.load_unet(os.path.join(tempfile.gettempdir(), 'khong_co.pt')), (None, None))

    def test_segmenter_uses_checkpoint_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'unet.pt')
            torch.save({'model': unet.build_unet(base=4).state_dict(), 'meta': {'base': 4}}, path)
            seg = IrisSegmenter(unet_model_path=path)
            self.assertIsNotNone(seg.unet)
            eye = np.full((256, 256), 170, np.uint8)
            cv2.circle(eye, (128, 128), 70, 90, -1)
            cv2.circle(eye, (128, 128), 25, 15, -1)
            seg.segment_single_hd(eye, (0, 0, 256, 256))
            self.assertIn(seg.last_segment_info.get('iris_method'), {'unet', 'hough', 'integro_differential', 'ratio_fallback'})

    def test_training_script_reports_dice_iou(self):
        with tempfile.TemporaryDirectory() as tmp:
            img_dir, mask_dir, out = (os.path.join(tmp, d) for d in ('img', 'mask', 'out'))
            os.makedirs(img_dir)
            os.makedirs(mask_dir)
            rng = np.random.default_rng(0)
            for k in range(12):
                c = (int(rng.integers(100, 156)), int(rng.integers(100, 156)))
                m = annulus(center=c, pupil=int(rng.integers(20, 35)), iris=int(rng.integers(60, 85)))
                img = np.where(m > 0, 90, 180).astype(np.uint8)
                cv2.imwrite(os.path.join(img_dir, f'S{k:02d}.png'), img)
                cv2.imwrite(os.path.join(mask_dir, f'S{k:02d}.png'), m)
            save = os.path.join(tmp, 'unet.pt')
            result = subprocess.run([sys.executable, os.path.join(ROOT, 'experiments', 'train_unet.py'), '--images', img_dir,
                                     '--masks', mask_dir, '--out', out, '--epochs', '1', '--base', '4',
                                     '--save', save], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            report = open(os.path.join(out, 'unet_report.md'), encoding='utf-8').read()
            self.assertIn('Dice', report)
            self.assertIn('IoU', report)
            model, meta = unet.load_unet(save)
            self.assertIsNotNone(model)
            self.assertEqual(meta['base'], 4)
            self.assertEqual((meta['classes'], meta['loss']), (3, 'cross_entropy+dice'))
            self.assertIsNotNone(meta['test_dice'])
            self.assertGreater(meta['test_images'], 0)
            self.assertIn('đồng tử', report)
            self.assertTrue(os.listdir(os.path.join(out, 'failure_cases')))


class BackboneTests(unittest.TestCase):
    def _roundtrip(self, arch, factory, head, dim):
        model = factory(weights=None)
        setattr(model, head, nn.Identity())
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, f'{arch}.pt')
            torch.save({'backbone': model.state_dict(), 'meta': {'arch': arch}}, path)
            loaded, source = build_backbone(path)
        self.assertEqual((loaded.arch, loaded.embedding_dim, source), (arch, dim, 'finetuned'))
        with torch.no_grad():
            self.assertEqual(loaded(torch.zeros(1, 3, 224, 224)).shape[1], dim)

    def test_resnet18_checkpoint(self):
        self._roundtrip('resnet18', tvm.resnet18, 'fc', 512)

    def test_mobilenet_v3_checkpoint(self):
        self._roundtrip('mobilenet_v3_large', tvm.mobilenet_v3_large, 'classifier', 960)

    def test_unknown_backbone_rejected(self):
        with self.assertRaises(ValueError):
            build_backbone(None, 'vgg16')


if __name__ == '__main__':
    unittest.main()
