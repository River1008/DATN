import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.active_liveness import ActiveLiveness, BlinkObserver, Observation, blink_motion
from core.segmentation import IrisSegmenter


class Clock:
    value = 0.0

    def __call__(self):
        return self.value


class ActiveLivenessTests(unittest.TestCase):
    TIMING = (.3, .4)

    def setUp(self):
        self.clock = Clock()
        self.service = ActiveLiveness(clock=self.clock, motion=lambda a, b: True, timing=lambda: self.TIMING)
        self.token = self.service.start()['session_id']
        rng = np.random.default_rng(17)
        self.face = cv2.GaussianBlur(rng.integers(0, 256, (160, 160), dtype=np.uint8), (5, 5), 0)
        self.open = Observation(self.face, eyes_open=True, eye_opening=(.21, .23))
        self.closed = Observation(self.face, eye_opening=(.10, .11))

    def frame(self, observation, contents=b'camera-frame'):
        self.clock.value += .21
        return self.service.advance(self.token, observation, contents)

    def stage(self):
        return self.service.sessions[self.token]['stage']

    def calibrate(self):
        for _ in range(8):
            result = self.frame(self.open)
            if self.stage() == 'close':
                break
        self.assertFalse(result['done'])
        self.assertEqual(self.stage(), 'close')

    def finish(self):
        for _ in range(3):
            self.frame(self.closed)
        self.assertEqual(self.stage(), 'open')
        self.frame(self.open)
        self.frame(self.open)
        return self.frame(self.open, b'approved-final-frame')

    def test_responses_report_stage_for_audio_cues(self):
        stages = [self.frame(self.open)['stage'] for _ in range(4)]
        self.assertEqual(stages, ['calibrate', 'calibrate', 'calibrate', 'close'],
                         'giai đoạn chờ ngẫu nhiên báo là calibrate, không lộ lúc sắp bíp')
        self.assertEqual([self.frame(self.closed)['stage'] for _ in range(3)], ['close', 'close', 'open'])
        self.assertEqual(self.frame(self.open)['stage'], 'open')
        self.assertEqual(self.frame(self.open)['stage'], 'open')
        final = self.frame(self.open, b'approved-final-frame')
        self.assertTrue(final['done'])
        self.assertEqual(final['stage'], 'done')

    def test_closing_before_the_beep_is_a_timing_violation(self):
        self.frame(self.open)
        self.frame(self.open)
        self.assertEqual(self.stage(), 'wait')
        result = self.frame(self.closed)
        self.assertEqual(result['status_code'], 'CHALLENGE_TIMING')
        self.assertEqual(self.stage(), 'calibrate')

    def test_reopening_before_the_double_beep_is_a_timing_violation(self):
        self.calibrate()
        self.frame(self.closed)
        result = self.frame(self.open)
        self.assertEqual(result['status_code'], 'CHALLENGE_TIMING')
        self.assertNotIn('proof', result)

    def test_not_closing_soon_after_the_beep_is_a_timing_violation(self):
        self.calibrate()
        results = [self.frame(self.open) for _ in range(9)]
        self.assertTrue(any(r.get('status_code') == 'CHALLENGE_TIMING' for r in results))
        self.assertFalse(any('proof' in r for r in results))

    def test_not_reopening_soon_after_the_double_beep_is_a_timing_violation(self):
        self.calibrate()
        for _ in range(3):
            self.frame(self.closed)
        self.assertEqual(self.stage(), 'open')
        results = [self.frame(self.closed) for _ in range(9)]
        self.assertTrue(any(r.get('status_code') == 'CHALLENGE_TIMING' for r in results))

    def test_looping_blink_video_is_rejected_after_repeated_violations(self):
        clip = [self.open] * 3 + [self.closed] + [self.open] * 2
        results = []
        with self.assertRaises(ValueError):
            for _ in range(20):
                for observation in clip:
                    results.append(self.frame(observation))
        self.assertTrue(results[-1]['rejected'])
        self.assertFalse(any('proof' in r for r in results))

    def test_recorded_successful_attempt_fails_when_replayed_against_new_timing(self):
        recording = [self.open] * 4 + [self.closed] * 3 + [self.open] * 3
        self.TIMING = (1.2, 1.4)
        token = self.service.start()['session_id']
        results = []
        try:
            for observation in recording * 3:
                self.clock.value += .21
                results.append(self.service.advance(token, observation, b'replay'))
        except ValueError:
            pass
        self.assertFalse(any('proof' in r for r in results))

    def test_half_open_eyes_never_produce_proof(self):
        self.calibrate()
        for _ in range(3):
            self.frame(self.closed)
        half = Observation(self.face, eyes_open=True, eye_opening=(.18, .20))
        for _ in range(6):
            self.assertNotIn('proof', self.frame(half))
        self.assertIn('proof', self.frame(self.open))

    def test_static_open_photo_never_produces_proof(self):
        results = []
        try:
            for _ in range(80):
                results.append(self.frame(self.open))
        except ValueError:
            pass
        self.assertFalse(any('proof' in r for r in results))

    def test_missing_eyes_without_localized_motion_does_not_count_as_blink(self):
        self.service.motion = lambda a, b: False
        self.calibrate()
        for _ in range(5):
            self.assertNotIn('proof', self.frame(self.closed))
        self.assertNotEqual(self.service.sessions.get(self.token, {}).get('stage'), 'open')

    def test_reopen_without_a_completed_close_does_not_pass(self):
        self.calibrate()
        self.frame(self.closed)
        for _ in range(4):
            self.assertNotIn('proof', self.frame(self.open))

    def test_one_eye_closed_cannot_advance_to_reopen(self):
        self.calibrate()
        for _ in range(4):
            self.frame(Observation(self.face, eye_opening=(.10, .23)))
        self.assertNotEqual(self.service.sessions.get(self.token, {}).get('stage'), 'open')

    def test_proof_is_bound_to_exact_frame_and_single_use(self):
        self.calibrate()
        result = self.finish()
        self.assertTrue(result['done'])
        self.assertTrue(self.service.consume(result['proof'], b'approved-final-frame'))
        self.assertFalse(self.service.consume(result['proof'], b'approved-final-frame'))
        with self.assertRaises(ValueError):
            self.frame(self.open)

    def test_real_pixel_motion_and_eye_ratios_complete_a_single_blink(self):
        service = ActiveLiveness(clock=self.clock, timing=lambda: self.TIMING)
        token = service.start()['session_id']
        for _ in range(4):
            self.clock.value += .21
            result = service.advance(token, self.open, b'open')
        self.assertEqual(service.sessions[token]['stage'], 'close')

        closed_face = self.face.copy()
        for x in (12, 87):
            closed_face[36:88, x:x+61] = np.clip(
                closed_face[36:88, x:x+61].astype(int) - 18, 0, 255
            ).astype(np.uint8)
        closed = Observation(closed_face, eye_opening=(.16, .17))
        for _ in range(6):
            self.clock.value += .11
            result = service.advance(token, closed, b'closed')
        self.assertEqual(service.sessions[token]['stage'], 'open')

        for _ in range(4):
            self.clock.value += .11
            result = service.advance(token, self.open, b'final-live-frame')
        self.assertTrue(result['done'])
        self.assertTrue(service.consume(result['proof'], b'final-live-frame'))

    def test_different_image_cannot_use_a_valid_proof(self):
        self.calibrate()
        result = self.finish()
        self.assertFalse(self.service.consume(result['proof'], b'substituted-face-photo'))

    def test_unknown_and_expired_proofs_fail_closed(self):
        self.assertFalse(self.service.consume('made-up-proof', b'camera-frame'))
        self.calibrate()
        result = self.finish()
        self.clock.value += self.service.PROOF_TTL + .001
        self.assertFalse(self.service.consume(result['proof'], b'approved-final-frame'))

    def test_expired_session_requires_a_new_challenge(self):
        self.clock.value += self.service.TTL
        with self.assertRaises(ValueError):
            self.frame(self.open)

    def test_losing_face_resets_completed_blink(self):
        self.calibrate()
        self.frame(self.closed)
        self.frame(self.closed)
        self.frame(Observation(message='No face'))
        self.assertEqual(self.stage(), 'calibrate')
        self.assertNotIn('proof', self.frame(self.open))

    def test_swapping_person_resets_challenge(self):
        self.calibrate()
        other = np.random.default_rng(80).integers(0, 256, (160, 160), dtype=np.uint8)
        swapped = Observation(other, eye_opening=(.10, .11))
        self.assertNotIn('proof', self.frame(swapped))
        self.assertNotIn('proof', self.frame(swapped))
        self.assertEqual(self.stage(), 'calibrate')

    def test_single_noisy_frame_does_not_reset_challenge(self):
        self.calibrate()
        other = np.random.default_rng(81).integers(0, 256, (160, 160), dtype=np.uint8)
        self.frame(Observation(other, eye_opening=(.10, .11)))
        self.assertEqual(self.stage(), 'close')
        self.frame(self.closed)
        self.assertEqual(self.service.sessions[self.token]['lowcorr'], 0)

    def test_proof_carries_earlier_open_frames_of_same_session(self):
        self.calibrate()
        for _ in range(3):
            self.frame(self.closed)
        self.frame(self.open, b'open-1')
        self.frame(self.open, b'open-2')
        done = self.frame(self.open, b'final')
        self.assertTrue(done['done'])
        ok, frames = self.service.take(done['proof'], b'final')
        self.assertTrue(ok)
        self.assertEqual(frames, [b'open-1', b'open-2'])
        self.assertEqual(self.service.take(done['proof'], b'final'), (False, []), 'proof dùng một lần')

    def test_wrong_frame_gets_no_burst(self):
        self.calibrate()
        for _ in range(3):
            self.frame(self.closed)
        self.frame(self.open, b'open-1')
        self.frame(self.open, b'open-2')
        done = self.frame(self.open, b'final')
        self.assertEqual(self.service.take(done['proof'], b'other'), (False, []))

    def test_correlation_threshold_is_data_driven(self):
        self.assertAlmostEqual(self.service.CORRELATION, .58)
        self.assertGreaterEqual(self.service.CONTINUITY_FRAMES, 2)

    def test_random_two_blink_challenge_needs_both_blinks(self):
        self.service.sessions[self.token]['required'] = 2
        self.calibrate()
        self.assertNotIn('proof', self.finish())
        self.calibrate()
        self.assertTrue(self.finish()['done'])

    def test_flooded_frames_do_not_advance_challenge(self):
        self.service.advance(self.token, self.open, b'x')
        for _ in range(10):
            self.assertNotIn('proof', self.service.advance(self.token, self.open, b'x'))
        self.assertEqual(self.service.sessions[self.token]['frames'], 1)

    def test_actual_motion_rejects_identical_frame_and_rigidly_moved_print(self):
        self.assertFalse(blink_motion(self.face, self.face.copy()))
        for angle, dx, dy in ((0, 4, 3), (3, 0, 0), (-2, -2, 1)):
            transform = cv2.getRotationMatrix2D((80, 80), angle, 1.0)
            transform[:, 2] += (dx, dy)
            moved = cv2.warpAffine(self.face, transform, (160, 160), borderMode=cv2.BORDER_REFLECT)
            self.assertFalse(blink_motion(self.face, moved))

    def test_actual_motion_rejects_exposure_change(self):
        brighter = cv2.convertScaleAbs(self.face, alpha=1, beta=12)
        self.assertFalse(blink_motion(self.face, brighter))

    def test_actual_motion_accepts_change_localized_to_both_eyelids(self):
        closed = self.face.copy()
        for x in (12, 87):
            closed[36:88, x:x+61] = np.clip(closed[36:88, x:x+61].astype(int) - 18, 0, 255)
        self.assertTrue(blink_motion(self.face, closed))

    def test_camera_blink_observer_returns_two_eye_measurements(self):
        observer = BlinkObserver(IrisSegmenter())
        image = np.zeros((360, 640, 3), dtype=np.uint8)
        points = np.zeros((1, 468, 3), dtype=np.float32)
        points[0, 33, :2], points[0, 133, :2] = (55, 60), (85, 60)
        points[0, 263, :2], points[0, 362, :2] = (106, 60), (136, 60)
        points[0, 4, :2] = (95, 100)
        with patch.object(observer.segmenter, 'detect_face', return_value=[(100, 40, 240, 240)]), \
             patch.object(observer.mesh, 'run', return_value=(points, np.array([[10]], dtype=np.float32))), \
             patch.object(observer, 'eye_ratio', side_effect=(.24, .25)):
            observation = observer.observe(image)
        self.assertEqual(len(observation.eye_opening), 2)
        self.assertTrue(all(np.isfinite(observation.eye_opening)))
        self.assertTrue(observation.eyes_open)


if __name__ == '__main__':
    unittest.main()
