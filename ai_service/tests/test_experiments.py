import csv
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.noise_mask import annulus_mask

SUBJECTS = 8
IMAGES = 3


def draw_eye(subject, k):
    rng = np.random.default_rng(1000 + subject)
    texture = cv2.resize(rng.integers(50, 130, (24, 24)).astype(np.uint8), (280, 280))
    noise = np.random.default_rng(subject * 10 + k).normal(0, 4, (280, 320))
    img = np.full((280, 320), 205, np.float64)
    cx, cy = 160 + k * 2, 140 - k
    iris = annulus_mask(img.shape, (cx, cy, 0), (cx, cy, 80)) > 0
    patch_tex = np.zeros_like(img)
    patch_tex[:, 20:300] = texture
    img[iris] = patch_tex[iris]
    cv2.circle(img, (cx, cy), 25 + k, 12, -1)
    img = np.clip(img + noise, 0, 255).astype(np.uint8)
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR), (cx, cy, 25 + k, cx, cy, 80)


class ExperimentSmokeTest(unittest.TestCase):
    def test_full_experiment_pipeline_runs(self):
        from experiments import evaluate, feature_analysis, finetune, segmentation_eval, select_threshold
        with tempfile.TemporaryDirectory() as tmp:
            data = os.path.join(tmp, 'data')
            labels = []
            for s in range(SUBJECTS):
                os.makedirs(os.path.join(data, f'{s:03d}', 'L'))
                for k in range(IMAGES):
                    img, circles = draw_eye(s, k)
                    rel = f'{s:03d}/L/{k}.png'
                    cv2.imwrite(os.path.join(data, rel), img)
                    labels.append((rel,) + circles)
            label_file = os.path.join(tmp, 'labels.csv')
            with open(label_file, 'w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['image', 'pupil_x', 'pupil_y', 'pupil_r', 'iris_x', 'iris_y', 'iris_r'])
                w.writerows(labels)
            out = os.path.join(tmp, 'out')
            with patch.object(sys, 'argv', ['evaluate', '--data', data, '--out', out, '--weights', 'none', '--unet', 'none']):
                evaluate.main()
            for name in ('features.pkl', 'results.csv', 'report.md', 'summary.json', 'roc.png', 'det.png',
                         'ablation_eer.png', 'iris_pupil_ratio.png', 'distribution_A4_fused.png'):
                self.assertTrue(os.path.isfile(os.path.join(out, name)), name)
            with open(os.path.join(out, 'report.md'), encoding='utf-8') as f:
                report = f.read()
            for key in ('B1_iriscode', 'A1_cnn_iris', 'A2_periocular', 'A3_gabor', 'A4_fused', 'A8_fused_w55'):
                self.assertIn(key, report)

            thresholds = os.path.join(tmp, 'thresholds.json')
            with patch.object(sys, 'argv', ['select', '--features', os.path.join(out, 'features.pkl'),
                                            '--criterion', 'eer', '--write']), \
                    patch('core.config.THRESHOLD_FILE', thresholds):
                select_threshold.main()
            self.assertTrue(os.path.isfile(thresholds))
            import json
            with open(thresholds, encoding='utf-8') as f:
                chosen = json.load(f)
            self.assertIn(chosen['decision'], ('fused', 'iris_only'))
            self.assertEqual(chosen['binding'], {'segmentation_sha256': None, 'embedding_arch': 'mobilenet_v2',
                                                 'embedding_sha256': None})
            self.assertTrue(os.path.isfile(os.path.join(out, 'threshold_report.md')))

            with patch.object(sys, 'argv', ['fa', '--features', os.path.join(out, 'features.pkl'), '--identities', '4']):
                feature_analysis.main()
            self.assertTrue(os.path.isfile(os.path.join(out, 'feature_analysis.md')))

            seg_out = os.path.join(tmp, 'seg')
            with patch.object(sys, 'argv', ['seg', '--images', data, '--labels', label_file, '--out', seg_out]):
                segmentation_eval.main()
            self.assertTrue(os.path.isfile(os.path.join(seg_out, 'segmentation_report.md')))

            ft_out = os.path.join(tmp, 'ft')
            weights = os.path.join(tmp, 'ft.pt')
            with patch.object(sys, 'argv', ['ft', '--features', os.path.join(out, 'features.pkl'), '--out', ft_out,
                                            '--epochs', '1', '--ids-per-batch', '2', '--images-per-id', '2',
                                            '--arch', 'mobilenet_v2', '--val-fraction', '0.25',
                                            '--test-fraction', '0.25', '--save', weights]):
                finetune.main()
            self.assertTrue(os.path.isfile(weights))
            self.assertTrue(os.path.isfile(os.path.join(ft_out, 'holdout_subjects.txt')))


if __name__ == '__main__':
    unittest.main()
