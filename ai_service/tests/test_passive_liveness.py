import sys
import unittest
from unittest.mock import patch
from pathlib import Path
import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.active_liveness import PassiveLiveness, Observation, passive_motion


class PassiveTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.face = cv2.GaussianBlur(np.random.default_rng(52).integers(
            0, 255, (160, 160), dtype=np.uint8), (5, 5), 0)

    def test_static_and_rigidly_moved_print_do_not_count_as_local_motion(self):
        self.assertFalse(passive_motion(self.face, self.face.copy()))
        shifted = cv2.warpAffine(self.face, np.float32([[1, 0, 2], [0, 1, 1]]), (160, 160))
        self.assertFalse(passive_motion(self.face, shifted))

    def test_local_motion_without_blink_never_authorizes(self):
        service = PassiveLiveness(clock=lambda: self.now, motion=lambda a, b: True)
        token = service.start()['session_id']
        for _ in range(20):
            self.now += .25
            result = service.advance(token, Observation(self.face, eyes_open=True, eye_opening=(.25, .26)),
                                     b'photo')
            self.assertFalse(result['done'])
            self.assertNotIn('proof', result)

    def test_no_motion_or_closed_eyes_never_produce_proof(self):
        for eyes_open in (True, False):
            service = PassiveLiveness(clock=lambda: self.now, motion=lambda a, b: False)
            token = service.start()['session_id']
            for _ in range(10):
                self.now += .25
                result = service.advance(token, Observation(self.face, eyes_open=eyes_open), b'photo')
                self.assertFalse(result['done'])
                self.assertNotIn('proof', result)

    def test_nonplanar_local_motion_is_observable(self):
        yy, xx = np.mgrid[:160, :160].astype(np.float32)
        dx = np.sin(yy / 20) * 1.6
        dy = np.cos(xx / 20) * 1.4
        moved = cv2.remap(self.face, xx + dx, yy + dy, cv2.INTER_LINEAR)
        self.assertTrue(passive_motion(self.face, moved))

    def test_natural_blink_preserves_sequence_and_passes_only_after_reopening(self):
        service = PassiveLiveness(clock=lambda: self.now, motion=lambda a, b: False)
        token = service.start()['session_id']
        opened = Observation(self.face, eyes_open=True, eye_opening=(.25, .26))
        lids = self.face.copy()
        for x in (12, 87):
            lids[36:88, x:x+61] = np.clip(lids[36:88, x:x+61].astype(int) - 18, 0, 255)
        closed = Observation(lids, eyes_open=False, eye_opening=(.10, .11))
        for observation in (opened, opened, closed, opened):
            self.now += .25
            result = service.advance(token, observation, b'final')
            if observation is closed:
                self.assertFalse(result['done'])
                self.assertIsNotNone(service.sessions[token]['reference'])
        self.assertTrue(result['done'])
        self.assertTrue(service.consume(result['proof'], b'final'))
        self.assertFalse(service.consume(result['proof'], b'final'))

    def test_closed_label_without_local_lid_motion_cannot_authorize(self):
        service = PassiveLiveness(clock=lambda: self.now, motion=lambda a, b: False)
        token = service.start()['session_id']
        for opening in ((.25, .26), (.25, .26), (.1, .1), (.25, .26)):
            self.now += .25
            with patch('core.active_liveness.blink_motion', return_value=False):
                result = service.advance(token, Observation(self.face, eyes_open=min(opening) > .18,
                                                            eye_opening=opening), b'photo')
            self.assertFalse(result['done'])


if __name__ == '__main__':
    unittest.main()
