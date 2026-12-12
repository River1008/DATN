import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.segmentation import IrisSegmenter


class EnrollmentCaptureTests(unittest.TestCase):
    def setUp(self):
        self.segmenter = IrisSegmenter()
        self.frame = np.random.default_rng(7).integers(40, 210, (240, 320, 3), dtype=np.uint8)

    def eye(self, x=160, y=120, radius=30):
        return ((128, 128, 20), (128, 128, 65), np.zeros((256, 256), np.uint8),
                (x, y, 10), (x, y, radius), np.zeros((256, 256, 3), np.uint8))

    def test_close_eye_does_not_require_visible_face(self):
        with patch.object(self.segmenter, 'segment_all', return_value=[self.eye()]):
            eyes, _ = self.segmenter.enrollment_capture(self.frame)
        self.assertEqual(len(eyes), 1)
        self.assertIsNone(self.segmenter.last_face_box)

    def test_false_face_detection_does_not_block_close_eye_fallback(self):
        calls = []

        def segment(image, **kwargs):
            calls.append(kwargs)
            if kwargs.get('closeup'):
                self.segmenter.last_face_box = None
                return [self.eye()]
            self.segmenter.last_face_box = (10, 10, 30, 30)
            return []

        with patch.object(self.segmenter, 'segment_all', side_effect=segment):
            eyes, _ = self.segmenter.enrollment_capture(self.frame)
        self.assertEqual(len(eyes), 1)
        self.assertEqual(calls, [{}, {'closeup': True}])
        self.assertEqual(self.segmenter.last_face_box, (10, 10, 30, 30))

    def test_small_native_iris_rejected_even_with_upscaled_hd_crop(self):
        with patch.object(self.segmenter, 'segment_all', return_value=[self.eye(radius=5)]):
            eyes, message = self.segmenter.enrollment_capture(self.frame)
        self.assertFalse(eyes)
        self.assertIn('quá nhỏ', message)

    def test_clear_face_eye_is_kept_without_macro_redetection(self):
        self.segmenter.last_face_box = (10, 10, 200, 200)
        with patch.object(self.segmenter, 'segment_all', return_value=[self.eye()]) as detector:
            eyes, _ = self.segmenter.enrollment_capture(self.frame)
        self.assertEqual(len(eyes), 1)
        self.assertEqual(detector.call_count, 1)

    def test_unfocused_native_image_rejected(self):
        with patch.object(self.segmenter, 'segment_all', return_value=[self.eye()]):
            eyes, message = self.segmenter.enrollment_capture(np.full_like(self.frame, 100))
        self.assertFalse(eyes)
        self.assertIn('lùi nhẹ', message)

    def test_dark_native_image_rejected(self):
        with patch.object(self.segmenter, 'segment_all', return_value=[self.eye()]):
            eyes, message = self.segmenter.enrollment_capture(self.frame // 30)
        self.assertFalse(eyes)
        self.assertIn('ánh sáng', message)

    def test_iris_cut_off_at_frame_edge_rejected(self):
        with patch.object(self.segmenter, 'segment_all', return_value=[self.eye(x=5)]):
            eyes, message = self.segmenter.enrollment_capture(self.frame)
        self.assertFalse(eyes)
        self.assertIn('trọn vùng mắt', message)

    def test_real_close_eye_detector_runs_despite_spurious_face(self):
        frame = np.full((300, 400, 3), (80, 130, 185), np.uint8)
        cv2.ellipse(frame, (200, 150), (125, 70), 0, 0, 360, (220, 220, 220), -1)
        cv2.circle(frame, (200, 150), 52, (70, 105, 145), -1)
        cv2.circle(frame, (200, 150), 22, (5, 5, 5), -1)
        with patch.object(self.segmenter, 'detect_face', return_value=[(0, 0, 32, 32)]):
            eyes, message = self.segmenter.enrollment_capture(frame)
        self.assertTrue(eyes, message)
        self.assertTrue(any(abs(eye[4][0] - 200) < 40 for eye in eyes))

    def test_existing_sample_and_its_close_eye_crop_both_capture(self):
        sample = Path(__file__).resolve().parents[1] / 'test_results' / 'user_debug_boxes.jpg'
        frame = cv2.imread(str(sample))
        self.assertIsNotNone(frame)
        for image in (frame, frame[220:350, 265:400]):
            with self.subTest(shape=image.shape):
                eyes, message = self.segmenter.enrollment_capture(image)
                self.assertTrue(eyes, message)


if __name__ == '__main__':
    unittest.main()
