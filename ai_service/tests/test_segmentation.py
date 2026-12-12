import cv2
import numpy as np
from unittest.mock import patch
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.segmentation import IrisSegmenter


class EmptyEyeCascade:
    def empty(self):
        return False

    def detectMultiScale(self, *_args, **_kwargs):
        return np.empty((0, 4), dtype=np.int32)


class SmallFaceCascade:
    def empty(self):
        return False

    def detectMultiScale(self, image, *_args, **_kwargs):
        if image.shape[1] >= 150:
            return np.array([[45, 30, 75, 75]], dtype=np.int32)
        return np.empty((0, 4), dtype=np.int32)


class SegmentationTests(unittest.TestCase):
    def test_face_with_no_detected_eye_uses_two_bounded_eye_regions(self):
        segmenter = IrisSegmenter()
        with patch.object(segmenter, "detect_face", return_value=[(10, 10, 80, 80)]), \
             patch.object(segmenter, "eye_tree_cascade", EmptyEyeCascade()), \
             patch.object(segmenter, "eye_cascade", EmptyEyeCascade()):
            candidates = segmenter.detect_eye_candidates(np.full((100, 100, 3), 120, dtype=np.uint8))

        self.assertEqual(len(candidates), 2)
        self.assertTrue(all(offset[1] >= 10 and offset[1] + offset[3] <= 80 for *_, offset in candidates))
        self.assertEqual(segmenter.last_face_box, (10, 10, 80, 80))

    def test_face_detector_recovers_a_small_face_by_upscaling(self):
        segmenter = IrisSegmenter()
        with patch.object(segmenter, "face_cascade", SmallFaceCascade()), \
             patch.object(segmenter, "face_alt_cascade", EmptyEyeCascade()):
            faces = segmenter.detect_face(np.zeros((100, 100), dtype=np.uint8))

        self.assertEqual(len(faces), 1)
        self.assertEqual(tuple(faces[0]), (30, 20, 50, 50))

    def test_flat_covered_eye_crop_fails_open_pupil_check(self):
        segmenter = IrisSegmenter()
        covered_crop = np.full((256, 256), 140, dtype=np.uint8)

        self.assertFalse(segmenter.validate_eye_structure(covered_crop))

    def test_open_eyes_are_segmented_when_haar_misses_eye_boxes(self):
        segmenter = IrisSegmenter()
        frame = np.full((300, 320, 3), (80, 130, 185), dtype=np.uint8)
        for center in ((125, 135), (205, 135)):
            cv2.ellipse(frame, center, (38, 20), 0, 0, 360, (220, 220, 220), -1)
            cv2.circle(frame, center, 17, (70, 105, 145), -1)
            cv2.circle(frame, center, 7, (5, 5, 5), -1)

        with patch.object(segmenter, "eye_tree_cascade", EmptyEyeCascade()), \
             patch.object(segmenter, "eye_cascade", EmptyEyeCascade()):
            eyes = segmenter.segment_all(frame, face_box=(35, 20, 250, 260))

        self.assertEqual(len(eyes), 2)

    def test_captured_face_sample_segments_both_open_eyes(self):
        segmenter = IrisSegmenter()
        sample_path = Path(__file__).resolve().parents[1] / "test_results" / "user_debug_boxes.jpg"
        frame = cv2.imread(str(sample_path))
        self.assertIsNotNone(frame)

        eyes = segmenter.segment_all(frame, face_box=(108, 55, 495, 380))

        self.assertEqual(len(eyes), 2)

    def test_unet_circle_far_from_the_eye_centre_is_discarded_for_the_classic_path(self):
        segmenter = IrisSegmenter()
        segmenter.unet = object()
        eye = np.full((256, 256), 150, np.uint8)
        cv2.circle(eye, (128, 128), 26, 30, -1)
        cheek = ((125, 191, 12), (128, 188, 19))
        centred = ((128, 128, 26), (128, 128, 70))
        import core.unet as unet_module
        with patch.object(unet_module, 'predict_masks', return_value={'iris': None, 'pupil': None}):
            with patch.object(unet_module, 'circles_from_masks', return_value=cheek):
                result = segmenter.segment_single_hd(eye, (0, 0, 256, 256))
            self.assertIsNotNone(result)
            self.assertNotEqual(segmenter.last_segment_info.get('iris_method'), 'unet')
            self.assertLess(abs(result[0][0] - 128) + abs(result[0][1] - 128), 30)
        self.assertTrue(IrisSegmenter.center_plausible((128, 128, 26), 256, 256))
        self.assertFalse(IrisSegmenter.center_plausible(cheek[0], 256, 256))
        self.assertTrue(IrisSegmenter.center_plausible(centred[0], 256, 256))

    def test_nir_eye_with_corneal_glint_gets_a_tight_iris_circle(self):
        eye = np.full((256, 256), 140, np.uint8)
        cv2.circle(eye, (140, 124), 28, 45, -1)
        cv2.circle(eye, (140, 124), 3, 250, -1)
        eye = cv2.GaussianBlur(eye, (0, 0), 1.5)
        segmenter = IrisSegmenter()
        segmenter.nir_hint = True
        result = segmenter.segment_single_hd(eye, (0, 0, 256, 256))
        self.assertEqual(segmenter.last_segment_info.get('iris_method'), 'nir_glint')
        pupil, iris = result[0], result[1]
        self.assertLess(abs(iris[2] - 28), 5)
        self.assertLess(abs(iris[0] - 140) + abs(iris[1] - 124), 8)
        self.assertLess(pupil[2], iris[2])

    def test_nir_without_glint_falls_back_to_the_generic_segmenter(self):
        eye = np.full((256, 256), 140, np.uint8)
        cv2.circle(eye, (128, 128), 26, 40, -1)
        segmenter = IrisSegmenter()
        segmenter.nir_hint = True
        result = segmenter.segment_single_hd(eye, (0, 0, 256, 256))
        self.assertNotEqual(segmenter.last_segment_info.get('iris_method'), 'nir_glint')
