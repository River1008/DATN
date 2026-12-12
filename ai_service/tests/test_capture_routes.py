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


class CaptureRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        spec = importlib.util.spec_from_file_location('isolated_iris_api', ROOT / 'main.py')
        cls.api = importlib.util.module_from_spec(spec)
        replacements = {
            'core.hybrid_extractor': SimpleNamespace(HybridIrisFeatureExtractor=Mock),
            'gemini_helper': SimpleNamespace(GeminiSecurityAssistant=Mock),
        }
        with patch.dict(sys.modules, replacements), patch.dict(os.environ, {
            'IRIS_BIOMETRIC_FILE': str(Path(cls.temp.name) / 'never-written.json')
        }):
            spec.loader.exec_module(cls.api)
        cls.frame = np.random.default_rng(19).integers(40, 210, (240, 320, 3), dtype=np.uint8)
        cls.encoded = cv2.imencode('.jpg', cls.frame)[1].tobytes()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def upload(self, data=None):
        return UploadFile(file=io.BytesIO(self.encoded if data is None else data), filename='camera.jpg')

    def test_both_verify_aliases_reject_invalid_legacy_proof(self):
        for path in ('/api/verify', '/api/verify_hybrid'):
            route = next(r for r in self.api.app.routes if r.path == path)
            for proof in ('forged-proof',):
                with self.subTest(path=path, proof=proof), patch.object(self.api.segmenter, 'segment_all') as detector:
                    result = json.loads(route.endpoint(file=self.upload(), liveness_proof=proof).body)
                    self.assertFalse(result['match'])
                    self.assertEqual(result['door_status'], 'LOCKED')
                    self.assertEqual(result['spoof_type'], 'LIVENESS_REQUIRED')
                    detector.assert_not_called()

    def test_verification_matches_only_with_camera_proof(self):
        crop = np.full((64, 64), 90, dtype=np.uint8)
        eye = ((32, 32, 8), (32, 32, 20), crop, (32, 32, 8), (32, 32, 20))
        for matched, database in ((True, {'EMP1': {}}), (False, {'EMP1': {}}), (False, {})):
            with self.subTest(matched=matched, empty_database=not database), \
                patch.object(self.api.liveness, 'take', return_value=(True, [])) as consume, \
                patch.object(self.api.blink_observer, 'observe', return_value=SimpleNamespace(face=True, eyes_open=True)), \
                patch.object(self.api.segmenter, 'detect_face', return_value=[(10, 10, 150, 150)]), \
                patch.object(self.api.segmenter, 'segment_all', return_value=[eye]), \
                patch.object(self.api.segmenter, 'compute_skin_ratio', return_value=.5), \
                patch.object(self.api.ai_assistant, 'local_optical_liveness_check', return_value={'is_valid': True}) as optical, \
                patch.object(self.api.ai_assistant, 'check_eye_liveness_and_quality') as remote_check, \
                patch.object(self.api.normalizer, 'normalize', return_value=crop), \
                patch.object(self.api.extractor, 'extract_features', return_value={'cnn': [0.5]}) as extract, \
                patch.object(self.api.extractor, 'match', return_value=(matched, .9 if matched else .4, {})), \
                patch.object(self.api, 'load_db', return_value=database):
                result = json.loads(self.api.verify_iris(file=self.upload(), liveness_proof='valid-proof').body)
                self.assertEqual(result['match'], matched)
                self.assertEqual(result['door_status'], 'UNLOCKED' if matched else 'LOCKED')
                self.assertEqual(result['status_code'], 'REGISTERED_MATCH' if matched else 'UNKNOWN_PERSON')
                if not matched:
                    self.assertIsNone(result['user_id'])
                    self.assertIn('CHẶN TRUY CẬP', result['message'])
                    self.assertEqual(result['confidence'], 0.0, 'Không hiển thị % khớp cho khách lạ')
                    self.assertNotIn('%', result['message'])
                consume.assert_called_once()
                optical.assert_called_once()
                remote_check.assert_not_called()
                extract.assert_called_once()

    def test_ir_gray_frame_is_not_called_a_robot_but_tinted_grey_object_still_is(self):
        crop = np.full((64, 64), 90, dtype=np.uint8)
        eye = ((32, 32, 8), (32, 32, 20), crop, (32, 32, 8), (32, 32, 20))
        noise = np.random.default_rng(5).integers(0, 40, (240, 320), dtype=np.uint8)
        ir = cv2.imencode('.jpg', np.dstack([noise + 80] * 3))[1].tobytes()
        tinted = np.dstack([noise + 80, noise + 82, noise + 84]).astype(np.uint8)
        colour = cv2.imencode('.jpg', tinted)[1].tobytes()
        outcomes = {}
        for name, data in (('ir', ir), ('colour', colour)):
            with patch.object(self.api.liveness, 'take', return_value=(True, [])),                  patch.object(self.api.blink_observer, 'observe', return_value=SimpleNamespace(face=True, eyes_open=True)),                  patch.object(self.api.segmenter, 'detect_face', return_value=[(10, 10, 150, 150)]),                  patch.object(self.api.segmenter, 'segment_all', return_value=[eye]),                  patch.object(self.api.segmenter, 'compute_skin_ratio', return_value=0.0),                  patch.object(self.api.ai_assistant, 'local_optical_liveness_check', return_value={'is_valid': True}),                  patch.object(self.api.normalizer, 'normalize', return_value=crop),                  patch.object(self.api.extractor, 'extract_features', return_value={'cnn': [0.5]}),                  patch.object(self.api.extractor, 'match', return_value=(False, .4, {})),                  patch.object(self.api, 'load_db', return_value={'EMP1': {}}):
                outcomes[name] = json.loads(self.api.verify_iris(file=self.upload(data), liveness_proof='p').body)
        self.assertNotEqual(outcomes['ir'].get('spoof_type'), 'SYNTHETIC_OBJECT')
        self.assertEqual(outcomes['colour'].get('spoof_type'), 'SYNTHETIC_OBJECT')

    def verify_with(self, database, match_side_effect, **form):
        crop = np.full((64, 64), 90, dtype=np.uint8)
        eye = ((32, 32, 8), (32, 32, 20), crop, (32, 32, 8), (32, 32, 20))
        with patch.object(self.api.liveness, 'take', return_value=(True, [])), \
             patch.object(self.api.blink_observer, 'observe', return_value=SimpleNamespace(face=True, eyes_open=True)), \
             patch.object(self.api.segmenter, 'detect_face', return_value=[(10, 10, 150, 150)]), \
             patch.object(self.api.segmenter, 'segment_all', return_value=[eye]), \
             patch.object(self.api.segmenter, 'compute_skin_ratio', return_value=.5), \
             patch.object(self.api.ai_assistant, 'local_optical_liveness_check', return_value={'is_valid': True}), \
             patch.object(self.api.normalizer, 'normalize', return_value=crop), \
             patch.object(self.api.extractor, 'extract_features', return_value={'cnn': [0.5]}), \
             patch.object(self.api.extractor, 'match', side_effect=match_side_effect) as match, \
             patch.object(self.api, 'load_db', return_value=database):
            response = self.api.verify_iris(file=self.upload(), liveness_proof='valid-proof', **form)
        return json.loads(response.body), match

    def test_one_to_one_compares_only_the_claimed_employee_templates(self):
        database = {'EMP1_T1': {'who': 1}, 'EMP1_T2': {'who': 1}, 'EMP2_T1': {'who': 2}}
        side = lambda probe, gallery: (gallery['who'] == 2, .95 if gallery['who'] == 2 else .4, {})
        result, match = self.verify_with(database, side, user_id='EMP1')
        self.assertFalse(result['match'])
        self.assertEqual(match.call_count, 2, 'chỉ 2 mẫu của EMP1 được so')
        self.assertEqual(result['mode'], '1:1')
        for field in ('threshold', 'model_version', 'latency_ms'):
            self.assertIn(field, result)
        self.assertIn('mã nhân viên', result['message'])

        result, _ = self.verify_with(database, lambda p, g: (g['who'] == 1, .9, {}), user_id='emp1')
        self.assertTrue(result['match'])
        self.assertEqual(result['user_id'], 'EMP1')

    def test_multi_frame_decision_uses_mean_and_majority(self):
        crop = np.full((64, 64), 90, dtype=np.uint8)
        eye = ((32, 32, 8), (32, 32, 20), crop, (32, 32, 8), (32, 32, 20))
        threshold = 0.6

        def run(final, extras):
            seq = iter(extras)
            burst = lambda raw, db: (lambda v: (v >= threshold, v))(next(seq))
            with patch.object(self.api.liveness, 'take', return_value=(True, [b'a', b'b'][:len(extras)])),                  patch.object(self.api.blink_observer, 'observe', return_value=SimpleNamespace(face=True, eyes_open=True)),                  patch.object(self.api.segmenter, 'detect_face', return_value=[(10, 10, 150, 150)]),                  patch.object(self.api.segmenter, 'segment_all', return_value=[eye]),                  patch.object(self.api.segmenter, 'compute_skin_ratio', return_value=.5),                  patch.object(self.api.ai_assistant, 'local_optical_liveness_check', return_value={'is_valid': True}),                  patch.object(self.api.normalizer, 'normalize', return_value=crop),                  patch.object(self.api.extractor, 'extract_features', return_value={'cnn': [0.5]}),                  patch.object(self.api.extractor, 'match', return_value=(final >= threshold, final, {})),                  patch.object(self.api, 'score_burst_frame', side_effect=burst),                  patch.object(self.api, 'active_threshold', return_value=threshold),                  patch.object(self.api, 'load_db', return_value={'EMP1_T1': {}}):
                return json.loads(self.api.verify_iris(file=self.upload(), liveness_proof='p', user_id='EMP1').body)

        ok = run(.7, [.65, .62])
        self.assertTrue(ok['match'])
        self.assertEqual(ok['pipeline_details']['matching']['frames'], 3)
        lucky = run(.9, [.4, .45])
        self.assertFalse(lucky['match'])
        self.assertTrue(run(.55, [.7, .72])['match'])
        self.assertTrue(run(.7, [])['match'])

    def test_calibration_method_scores_and_endpoint_requires_proof(self):
        from core import iriscode
        rng = np.random.default_rng(4)
        unit = lambda n: (lambda v: v / np.linalg.norm(v))(rng.normal(size=n))
        packed = iriscode.pack(*iriscode.encode(rng.integers(0, 256, (64, 512)).astype(np.uint8), None))
        probe = {'cnn': unit(self.api.EMBEDDING_DIM), 'periocular': unit(1280), 'gabor': unit(64), 'iriscode': packed}
        stored = {k: np.asarray(v, dtype=np.float32) for k, v in probe.items()}
        same = self.api.method_scores(probe, stored)
        self.assertAlmostEqual(same['iriscode'], 1.0, places=3)
        self.assertGreater(same['cnn'], .99)
        self.assertGreater(same['periocular'], .99)
        other = {'cnn': unit(self.api.EMBEDDING_DIM), 'periocular': unit(1280), 'gabor': unit(64),
                 'iriscode': iriscode.pack(*iriscode.encode(rng.integers(0, 256, (64, 512)).astype(np.uint8), None))}
        diff = self.api.method_scores(probe, {k: np.asarray(v, dtype=np.float32) for k, v in other.items()})
        self.assertLess(diff['iriscode'], .62)
        self.assertLess(diff['cnn'], .5)
        missing = self.api.method_scores(probe, {'cnn': stored['cnn']})
        self.assertIsNone(missing['iriscode'])
        self.assertIsNone(missing['periocular'])
        denied = self.api.calibration_scores(file=self.upload(), liveness_proof='forged')
        self.assertEqual(denied.status_code, 400)
        self.assertEqual(json.loads(denied.body)['status_code'], 'LIVENESS_REQUIRED')

    def test_one_to_one_unknown_or_malformed_code_never_matches(self):
        result, match = self.verify_with({'EMP1_T1': {}}, lambda p, g: (True, .99, {}), user_id='EMP7')
        self.assertEqual(result['status_code'], 'NOT_ENROLLED')
        self.assertFalse(result['match'])
        match.assert_not_called()
        response = self.api.verify_iris(file=self.upload(), liveness_proof='x', user_id="EMP1' OR 1=1")
        self.assertEqual(response.status_code, 400)

    def test_legacy_cnn_only_templates_lock_door_and_ask_reenroll(self):
        crop = np.full((64, 64), 90, dtype=np.uint8)
        eye = ((32, 32, 8), (32, 32, 20), crop, (32, 32, 8), (32, 32, 20))
        with patch.object(self.api.liveness, 'take', return_value=(True, [])), \
             patch.object(self.api.blink_observer, 'observe', return_value=SimpleNamespace(face=True, eyes_open=True)), \
             patch.object(self.api.segmenter, 'detect_face', return_value=[(10, 10, 150, 150)]), \
             patch.object(self.api.segmenter, 'segment_all', return_value=[eye]), \
             patch.object(self.api.segmenter, 'compute_skin_ratio', return_value=.5), \
             patch.object(self.api.ai_assistant, 'local_optical_liveness_check', return_value={'is_valid': True}), \
             patch.object(self.api.normalizer, 'normalize', return_value=crop), \
             patch.object(self.api.extractor, 'extract_features', return_value={'cnn': [0.5]}), \
             patch.object(self.api.extractor, 'match', return_value=(
                 False, .79, {'method': 'legacy_cnn_only_rejected', 'needs_reenroll': True})), \
             patch.object(self.api, 'load_db', return_value={'EMP8_T1': {'cnn': [0.5]}}):
            result = json.loads(self.api.verify_iris(file=self.upload(), liveness_proof='valid-proof').body)
        self.assertFalse(result['match'])
        self.assertEqual(result['door_status'], 'LOCKED')
        self.assertIsNone(result['user_id'])
        self.assertIn('đăng ký lại', result['message'])
        self.assertEqual(result['pipeline_details']['matching']['legacy_templates_rejected'], 1)

    def test_missing_proof_and_closed_eyes_never_reach_matching(self):
        for eyes_open in (True, False):
            with self.subTest(eyes_open=eyes_open), \
                 patch.object(self.api.blink_observer, 'observe', return_value=SimpleNamespace(face=True, eyes_open=eyes_open)), \
                 patch.object(self.api.extractor, 'match') as matcher:
                proof = 'invalid-proof' if eyes_open else ''
                result = json.loads(self.api.verify_iris(file=self.upload(), liveness_proof=proof).body)
                self.assertFalse(result['match'])
                self.assertEqual(result['door_status'], 'LOCKED')
                self.assertEqual(result.get('spoof_type') if eyes_open else result.get('status_code'),
                                 'LIVENESS_REQUIRED' if eyes_open else 'EYES_CLOSED')
                matcher.assert_not_called()

    def test_open_eyes_without_any_proof_never_reach_matching(self):
        with patch.object(self.api.blink_observer, 'observe', return_value=SimpleNamespace(face=True, eyes_open=True)), \
             patch.object(self.api.segmenter, 'segment_all') as detector, \
             patch.object(self.api.extractor, 'match') as matcher:
            result = json.loads(self.api.verify_iris(file=self.upload(), liveness_proof='').body)
        self.assertFalse(result['match'])
        self.assertEqual(result['door_status'], 'LOCKED')
        self.assertEqual(result['spoof_type'], 'LIVENESS_REQUIRED')
        detector.assert_not_called()
        matcher.assert_not_called()

    def test_template_payload_has_configured_dimensions(self):
        cfg = self.api.config
        features = {'cnn': np.zeros(cfg.CNN_DIM), 'periocular': np.zeros(cfg.PERIOCULAR_DIM),
                    'gabor': np.zeros(cfg.GABOR_DIM)}
        payload = self.api.template_payload(features)
        self.assertEqual(len(payload['gabor_vector']), 64)
        self.assertEqual(len(payload['cnn_vector']), cfg.CNN_DIM)
        self.assertEqual(len(payload['periocular_vector']), cfg.PERIOCULAR_DIM)

    def test_passive_endpoint_rejects_optical_attack_without_issuing_proof(self):
        session = self.api.start_liveness()
        eye = (None, None, self.frame, None, None, self.frame)
        face = cv2.cvtColor(self.frame[:160, :160], cv2.COLOR_BGR2GRAY)
        now = [self.api.liveness.clock()]
        opened = SimpleNamespace(face=face, eyes_open=True, eye_opening=(.25, .26))
        closed = SimpleNamespace(face=face, eyes_open=False, eye_opening=(.10, .11))
        with patch.object(self.api.blink_observer, 'observe', side_effect=[opened] * 4 + [closed] * 3 + [opened] * 3), \
             patch('core.active_liveness.blink_motion', return_value=True), \
             patch.object(self.api.liveness, 'clock', side_effect=lambda: now[0]), \
             patch.object(self.api.liveness, 'motion', return_value=True), \
             patch.object(self.api.liveness, 'timing', return_value=(.3, .4)), \
             patch.object(self.api.segmenter, 'detect_face', return_value=[(0, 0, 160, 160)]), \
             patch.object(self.api.segmenter, 'segment_all', return_value=[eye]), \
             patch.object(self.api.ai_assistant, 'local_optical_liveness_check', return_value={
                 'is_valid': False, 'reason': 'Screen detected', 'spoof_type': 'SCREEN_REPLAY'}):
            for _ in range(10):
                now[0] += .25
                result = self.api.liveness_frame(session_id=session['session_id'], file=self.upload())
        self.assertTrue(result['rejected'])
        self.assertNotIn('proof', result)
        self.assertNotIn(session['session_id'], self.api.liveness.sessions)
        self.assertFalse(self.api.liveness.proofs)

    def test_motion_sampling_does_not_run_expensive_iris_segmentation(self):
        session = self.api.start_liveness()
        face = cv2.cvtColor(self.frame[:160, :160], cv2.COLOR_BGR2GRAY)
        with patch.object(self.api.blink_observer, 'observe', return_value=SimpleNamespace(
                face=face, eyes_open=True, eye_opening=(.25, .26))), \
             patch.object(self.api.segmenter, 'segment_all') as segmentation:
            result = self.api.liveness_frame(session_id=session['session_id'], file=self.upload())
        self.assertFalse(result['done'])
        segmentation.assert_not_called()

    def test_static_photo_cannot_complete_actual_challenge_endpoint(self):
        session = self.api.start_liveness()
        now = [0.0]
        with patch.object(self.api.liveness, 'clock', side_effect=lambda: now[0]):
            self.api.liveness.sessions[session['session_id']]['created'] = 0.0
            for _ in range(25):
                now[0] += .25
                result = self.api.liveness_frame(session_id=session['session_id'], file=self.upload())
                self.assertFalse(result['done'])
                self.assertFalse(result['face_detected'])
                self.assertNotIn('proof', result)

    def test_verify_inspection_requires_one_face_with_both_eyes_open(self):
        segmenter = self.api.inspection_segmenter
        face = (10, 10, 150, 150)
        for faces, opening, ready in (
            ([], [.21, .23], False),
            ([face, (170, 10, 140, 140)], [.21, .23], False),
            ([face], [.21, .10], False),
            ([face], [.21, .23], True),
        ):
            points = np.zeros((468, 3), dtype=np.float32)
            for corners, lids, x in (((33, 133), ((160, 144), (158, 153)), 48),
                                     ((263, 362), ((387, 373), (385, 380)), 110)):
                points[list(corners), :2] = [(x, 65), (x + 30, 65)]
            points[4, :2] = (95, 110)
            with self.subTest(faces=faces, opening=opening), \
                 patch.object(segmenter, 'detect_face', return_value=faces), \
                 patch.object(self.api.blink_observer, 'mesh') as mesh:
                mesh.run.return_value = (points.reshape(1, 468, 3), np.array([[10]], dtype=np.float32))
                with patch.object(self.api.blink_observer, 'eye_ratio', side_effect=opening):
                    result = self.api.inspect_frame(file=self.upload(), mode='verify')
                self.assertEqual(result['capture_ready'], ready)
                if ready:
                    self.assertIsNotNone(result['eye_position'])

    def test_inspection_enrollment_accepts_eye_without_face(self):
        eye = (None, None, None, (160, 120, 10), (160, 120, 30))
        with patch.object(self.api.inspection_segmenter, 'enrollment_capture', return_value=([eye], 'ready')):
            self.api.inspection_segmenter.last_face_box = None
            result = self.api.inspect_frame(file=self.upload(), mode='enroll')
        self.assertTrue(result['capture_ready'])
        self.assertFalse(result['face_detected'])
        self.assertEqual(result['eye_position']['x'], .5)

    def test_enrollment_sample_returns_a_template_for_each_visible_eye(self):
        crop = np.full((64, 64), 120, np.uint8)
        left = ((32, 32, 8), (32, 32, 20), crop, (100, 120, 8), (100, 120, 20))
        right = ((32, 32, 8), (32, 32, 20), crop, (220, 120, 8), (220, 120, 20))
        features = {'cnn': np.ones(1280), 'periocular': np.ones(1280), 'gabor': np.ones(64)}
        with patch.object(self.api.segmenter, 'detect_face', return_value=[(60, 60, 200, 200)]),              patch.object(self.api.segmenter, 'segment_all', return_value=[left, right]) as segment,              patch.object(self.api.segmenter, '_enrollment_quality', side_effect=lambda image, eyes: (eyes, 'ok')),              patch.object(self.api, 'extract_eye_features', return_value=(None, features, {'valid_fraction': .8})):
            payload = json.loads(self.api.enroll_multi(file=self.upload(), emp_id='5', template_index=2).body)
        self.assertTrue(payload['success'])
        self.assertEqual(len(payload['eyes']), 2)
        self.assertEqual(segment.call_args.kwargs['face_box'], (60, 60, 200, 200),
                         'mẫu đăng ký phải cắt mắt theo khuôn mặt, giống lúc xác thực')

    def test_rejected_capture_cannot_write_enrollment(self):
        with patch.object(self.api.segmenter, 'enrollment_capture', return_value=([], 'unfocused')), \
             patch.object(self.api, 'save_db') as save:
            result = self.api.enroll_multi(file=self.upload(), emp_id='123', template_index=1)
        payload = json.loads(result.body)
        self.assertFalse(payload['success'])
        self.assertEqual(payload['status'], 'REJECTED')
        save.assert_not_called()

    def test_corrupt_inspection_frame_fails_closed(self):
        result = self.api.inspect_frame(file=self.upload(b'not-an-image'), mode='enroll')
        self.assertEqual(result.status_code, 400)
        self.assertFalse(json.loads(result.body)['eye_detected'])

    def test_empty_inspection_frame_fails_closed(self):
        result = self.api.inspect_frame(file=self.upload(b''), mode='enroll')
        self.assertEqual(result.status_code, 400)
        self.assertFalse(json.loads(result.body)['capture_ready'])


if __name__ == '__main__':
    unittest.main()
