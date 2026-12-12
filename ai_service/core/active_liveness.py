import hashlib
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

import cv2
import numpy as np
import onnxruntime as ort


@dataclass
class Observation:
    face: object = None
    eyes_open: bool = False
    message: str = ''
    eye_position: object = None
    eye_opening: tuple = ()
    guide: object = None


class BlinkObserver:
    MIN_FACE = 100
    def __init__(self, segmenter):
        self.segmenter = segmenter
        model = Path(__file__).resolve().parents[1] / 'models' / 'face_mesh_192.onnx'
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.mesh = ort.InferenceSession(str(model), sess_options=options, providers=['CPUExecutionProvider'])
        self.mesh_input = self.mesh.get_inputs()[0].name

    @staticmethod
    def eye_ratio(points, corners, lids):
        width = np.linalg.norm(points[corners[0]] - points[corners[1]])
        if width < 8:
            return 0.0
        return float(np.mean([np.linalg.norm(points[top] - points[bottom]) for top, bottom in lids]) / width)

    def mesh_points(self, frame):
        h, w = frame.shape[:2]
        scale = min(2.0, 640.0 / max(h, w))
        small = frame if abs(scale - 1.0) <= .01 else cv2.resize(frame, (round(w * scale), round(h * scale)))
        faces = self.segmenter.detect_face(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), min_face=self.MIN_FACE)
        if len(faces) != 1:
            return None
        x, y, fw, fh = [int(v) for v in faces[0]]
        size = 1.35 * max(fw, fh)
        left, top = x + (fw - size) / 2, y + (fh - size) / 2
        factor = 192 / size
        crop = cv2.warpAffine(small, np.float32([[factor, 0, -left * factor], [0, factor, -top * factor]]),
                              (192, 192), borderMode=cv2.BORDER_REPLICATE)
        blob = np.transpose(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0, (2, 0, 1))[None, ...]
        mesh, score = self.mesh.run(['landmarks', 'score'], {self.mesh_input: blob})
        if not np.isfinite(score).all() or score.item() < 0 or not np.isfinite(mesh).all():
            return None
        return (mesh.reshape(468, 3)[:, :2] / factor + np.float32([left, top])) / scale

    def observe(self, frame):
        h, w = frame.shape[:2]
        scale = min(2.0, 640.0 / max(h, w))
        if abs(scale - 1.0) > .01:
            frame = cv2.resize(frame, (round(w * scale), round(h * scale)))
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.segmenter.detect_face(gray, min_face=self.MIN_FACE)
        if len(faces) != 1:
            return Observation(message='Chỉ một người nhìn thẳng vào camera, thấy đủ hai mắt.')
        x, y, fw, fh = [int(v) for v in faces[0]]
        sh, sw = gray.shape
        face_box = {'x': x / sw, 'y': y / sh, 'w': fw / sw, 'h': fh / sh}
        if min(fw, fh) < 110:
            return Observation(message='Lại gần một chút để thấy rõ hai mắt; không cần dí sát camera.',
                               guide={'face': face_box, 'span': None})
        size = 1.35 * max(fw, fh)
        left, top = x + (fw - size) / 2, y + (fh - size) / 2
        factor = 192 / size
        crop_transform = np.float32([[factor, 0, -left * factor], [0, factor, -top * factor]])
        crop = cv2.warpAffine(frame, crop_transform, (192, 192), borderMode=cv2.BORDER_REPLICATE)
        image_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(image_rgb, (2, 0, 1))[None, ...]
        mesh, score = self.mesh.run(['landmarks', 'score'], {self.mesh_input: blob})
        if not np.isfinite(score).all() or score.item() < 0:
            return Observation(message='Căn khuôn mặt vào giữa camera.')
        points = mesh.reshape(468, 3)[:, :2].copy()
        if not np.isfinite(points).all():
            return Observation(message='Căn khuôn mặt vào giữa camera.')
        opening = (self.eye_ratio(points, (33, 133), ((160, 144), (158, 153))),
                   self.eye_ratio(points, (263, 362), ((387, 373), (385, 380))))
        if min(opening) <= 0:
            return Observation(message='Nhìn thẳng vào camera để thấy rõ cả hai mắt.')
        points = points / factor + np.float32([left, top])
        eye_center = (points[33] + points[133]) / 2
        height, width = gray.shape
        if not np.all((points[[33, 133, 263, 362, 4]] >= 0) & (points[[33, 133, 263, 362, 4]] < [width, height])):
            return Observation(message='Căn khuôn mặt vào giữa camera.')
        alignment = cv2.getAffineTransform(points[[33, 263, 4]], np.float32([[34, 58], [126, 58], [80, 96]]))
        face = cv2.warpAffine(gray, alignment, (160, 160), borderMode=cv2.BORDER_REPLICATE)
        position = {'x': float(eye_center[0] / width), 'y': float(eye_center[1] / height)}
        guide = {'face': face_box, 'span': float(np.linalg.norm(points[33] - points[263]) / width),
                 'left': {'x': float(points[33][0] / width), 'y': float(points[33][1] / height)},
                 'right': {'x': float(points[263][0] / width), 'y': float(points[263][1] / height)}}
        return Observation(face, min(opening) >= .18, eye_position=position, eye_opening=opening, guide=guide)


def blink_motion(reference, current):
    ref = reference.astype(np.float32)
    cur = current.astype(np.float32)
    mask = np.zeros((160, 160), np.uint8)
    mask[6:30, 14:146] = 255
    mask[99:149, 14:146] = 255
    try:
        _, warp = cv2.findTransformECC(ref, cur, np.eye(2, 3, dtype=np.float32),
                                      cv2.MOTION_AFFINE,
                                      (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 35, .001), mask, 3)
        aligned = cv2.warpAffine(cur, warp, (160, 160),
                                 flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                                 borderMode=cv2.BORDER_REFLECT)
    except cv2.error:
        return False
    stable = mask > 0
    aligned += np.median(ref[stable] - aligned[stable])
    delta = np.abs(ref - aligned)
    rest = float(np.mean(delta[stable]))
    left = float(np.mean(delta[36:88, 12:73]))
    right = float(np.mean(delta[36:88, 87:148]))
    return rest < 10.0 and min(left, right) > max(3.5, rest * 1.55 + .5)


_RANDOM = secrets.SystemRandom()


def random_timing():
    return _RANDOM.uniform(.6, 1.6), _RANDOM.uniform(.8, 2.0)


class ActiveLiveness:
    TTL = 35.0
    PROOF_TTL = 15.0
    REACT = 1.5
    MAX_VIOLATIONS = 2
    WAIT = 'Mở mắt, nhìn thẳng và giữ yên. Khi nghe “bíp” thì nhắm mắt.'
    HOLD_CLOSED = 'Nhắm nhẹ cả hai mắt, giữ nhắm đến khi nghe tiếng “bíp bíp” rồi mở mắt.'
    REOPEN = 'Mở mắt và nhìn thẳng vào camera.'
    CONTINUITY = (slice(100, 148), slice(18, 142))
    MIN_STD = 3
    CORRELATION = .58
    CONTINUITY_FRAMES = 2
    BURST = 2

    def __init__(self, clock=time.monotonic, motion=blink_motion, timing=random_timing):
        self.clock = clock
        self.motion = motion
        self.timing = timing
        self.sessions = {}
        self.proofs = {}
        self.lock = RLock()

    def _prune(self, now):
        self.sessions = {k: s for k, s in self.sessions.items() if now - s['created'] < self.TTL}
        self.proofs = {k: p for k, p in self.proofs.items() if now - p['created'] < self.PROOF_TTL}

    def start(self):
        with self.lock:
            now = self.clock()
            self._prune(now)
            if len(self.sessions) >= 128 or len(self.proofs) >= 128:
                raise ValueError('Đang có nhiều phiên camera. Hãy thử lại sau vài giây.')
            token = secrets.token_urlsafe(32)
            self.sessions[token] = dict(created=now, last=-1., reference=None,
                                        stage='calibrate', frames=0, since=now,
                                        opening=None, calibration=[],
                                        completed=0, required=1, violations=0)
            return {'session_id': token, 'done': False,
                    'message': 'Nhìn thẳng, mở cả hai mắt và giữ camera yên.'}

    def advance(self, token, observation, contents):
        with self.lock:
            before = (self.sessions.get(token) or {}).get('stage')
            result = self._advance(token, observation, contents)
            session = self.sessions.get(token)
            stage = session['stage'] if session else 'calibrate'
            after = session['stage'] if session else 'ended'
            if os.getenv('IRIS_LIVENESS_DEBUG', '1') != '0' and (before != after or result.get('status_code') or result.get('rejected')):
                try:
                    dbg = (session or {}).get('dbg') or {}
                    print(ascii(f"[LIVENESS] {before}->{after} code={result.get('status_code')} violations="
                                f"{(session or {}).get('violations')} {dbg} msg={result.get('message')}"), flush=True)
                except Exception:
                    pass
            result.setdefault('stage', 'done' if result.get('done') else
                              ('calibrate' if stage == 'wait' else stage))
            return result

    @staticmethod
    def _reset(s, now, **keep):
        s.update(reference=None, stage='calibrate', frames=0, since=now, calibration=[], lowcorr=0, **keep)

    def _violation(self, token, s, now, message):
        s['violations'] += 1
        if s['violations'] > self.MAX_VIOLATIONS:
            del self.sessions[token]
            return {'done': False, 'rejected': True, 'stage': 'calibrate', 'status_code': 'CHALLENGE_FAILED',
                    'message': 'Không làm đúng nhịp nhắm–mở mắt theo tiếng bíp. Cửa vẫn khóa; bấm quét lại.'}
        self._reset(s, now)
        return {'done': False, 'status_code': 'CHALLENGE_TIMING', 'message': message + ' Làm lại: mở mắt, chờ tiếng “bíp”.'}

    def _advance(self, token, observation, contents):
        with self.lock:
            now = self.clock()
            self._prune(now)
            s = self.sessions.get(token)
            if s is None:
                raise ValueError('Phiên kiểm tra đã hết hạn. Bấm quét lại và làm theo hướng dẫn nhắm–mở mắt.')
            if now - s['last'] < .10:
                return {'done': False, 'message': 'Giữ camera yên, làm theo hướng dẫn.'}
            s['last'] = now
            if observation.face is None:
                self._reset(s, now, completed=0)
                return {'done': False, 'message': observation.message}
            face = observation.face
            if s['stage'] == 'calibrate':
                if observation.eyes_open:
                    if s['frames'] == 0:
                        s['since'] = now
                    s['frames'] += 1
                    s['calibration'].append(observation.eye_opening)
                    s['calibration'] = s['calibration'][-3:]
                    if s['frames'] >= 2 and now - s['since'] >= .2:
                        wait, hold = self.timing()
                        opening = tuple(np.median(s['calibration'], axis=0))
                        s.update(reference=face.copy(), opening=opening, stage='wait', frames=0,
                                 since=now, cue_at=now + wait, hold=hold)
                else:
                    s['frames'] = 0
                    s['calibration'].clear()
                    return {'done': False, 'status_code': 'EYES_CLOSED',
                            'message': 'Phát hiện nhắm mắt. Vui lòng mở cả hai mắt để bắt đầu quét.'}
                return {'done': False, 'message': self.WAIT}
            ref = s['reference']
            a, b = ref[self.CONTINUITY], face[self.CONTINUITY]
            correlation = float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0, 0])
            s['dbg'] = {'corr': round(correlation, 3)}
            if (not np.isfinite(correlation) or correlation < self.CORRELATION
                    or np.std(a) < self.MIN_STD or np.std(b) < self.MIN_STD):
                s['lowcorr'] = s.get('lowcorr', 0) + 1
                if s['lowcorr'] < self.CONTINUITY_FRAMES:
                    return {'done': False, 'message': 'Giữ yên, nhìn thẳng vào camera.'}
                self._reset(s, now, completed=0)
                return {'done': False, 'message': 'Giữ nguyên một người và camera, nhìn thẳng để thử lại.'}
            s['lowcorr'] = 0
            opening = observation.eye_opening
            baseline = s['opening']
            paired = len(opening) == len(baseline) == 2
            closed = paired and all(current <= min(.22, initial * .82)
                                    for current, initial in zip(opening, baseline))
            reopened = observation.eyes_open and paired and all(
                current >= initial * .81 for current, initial in zip(opening, baseline))

            s['dbg'].update(opening=[round(float(v), 3) for v in opening],
                            baseline=[round(float(v), 3) for v in baseline],
                            closed=bool(closed), reopened=bool(reopened), eyes_open=bool(observation.eyes_open))
            if s['stage'] == 'wait':
                if closed:
                    return self._violation(token, s, now, 'Nhắm mắt trước tiếng “bíp”.')
                if now >= s['cue_at']:
                    s.update(stage='close', frames=0, since=now)
                    return {'done': False, 'message': self.HOLD_CLOSED}
                return {'done': False, 'message': self.WAIT}

            if s['stage'] == 'close':
                if closed and self.motion(ref, face):
                    if s['frames'] == 0:
                        s['closed_at'] = now
                    s['frames'] += 1
                    if s['frames'] >= 2 and now - s['closed_at'] >= s['hold']:
                        s.update(stage='open', frames=0, since=now, burst=[])
                        return {'done': False, 'message': self.REOPEN}
                elif s['frames'] == 0:
                    if now - s['since'] > self.REACT:
                        return self._violation(token, s, now, 'Chưa nhắm mắt sau tiếng “bíp”.')
                elif reopened:
                    return self._violation(token, s, now, 'Mở mắt trước tiếng “bíp bíp”.')
                return {'done': False, 'message': self.HOLD_CLOSED}

            if s['frames'] == 0 and not reopened and now - s['since'] > self.REACT:
                return self._violation(token, s, now, 'Chưa mở mắt sau tiếng “bíp bíp”.')
            fully_open = reopened and all(
                current >= initial * .90 for current, initial in zip(opening, baseline))
            if reopened:
                if s['frames'] == 0:
                    s['reopen_at'] = now
                s['frames'] += 1
                if fully_open:
                    s['burst'] = (s.get('burst') or []) + [contents]
                    s['burst'] = s['burst'][-(self.BURST + 1):]
                if s['frames'] >= 3 and fully_open and now - s.get('reopen_at', now) >= .3:
                    s['completed'] += 1
                    if s['completed'] >= s['required']:
                        proof = secrets.token_urlsafe(32)
                        self.proofs[proof] = {'created': now, 'digest': hashlib.sha256(contents).digest(),
                                              'frames': [f for f in (s.get('burst') or [])[:-1] if f != contents][-self.BURST:]}
                        del self.sessions[token]
                        return {'done': True, 'proof': proof, 'message': 'Đã kiểm tra nhắm–mở mắt. Đang đối chiếu mống mắt.'}
                    wait, hold = self.timing()
                    s.update(reference=face.copy(), stage='wait', frames=0, since=now,
                             cue_at=now + wait, hold=hold)
                    return {'done': False, 'message': 'Lần 2. ' + self.WAIT}
            return {'done': False, 'message': self.REOPEN}

    def issue_fast_proof(self, contents, earlier=()):
        with self.lock:
            now = self.clock()
            self._prune(now)
            proof = secrets.token_urlsafe(32)
            self.proofs[proof] = {'created': now, 'digest': hashlib.sha256(contents).digest(),
                                  'frames': [f for f in earlier if f != contents][-self.BURST:]}
            return proof

    def take(self, proof, contents):
        with self.lock:
            self._prune(self.clock())
            item = self.proofs.pop(proof, None)
            ok = bool(item and secrets.compare_digest(item['digest'], hashlib.sha256(contents).digest()))
            return ok, (list(item.get('frames') or []) if ok else [])

    def consume(self, proof, contents):
        return self.take(proof, contents)[0]


def passive_motion(reference, current):
    points = cv2.goodFeaturesToTrack(reference, 100, .025, 5)
    if points is None or len(points) < 20:
        return False
    moved, status, error = cv2.calcOpticalFlowPyrLK(reference, current, points, None)
    if moved is None or status is None or error is None:
        return False
    valid = (status.ravel() == 1) & (error.ravel() < 12)
    a, b = points.reshape(-1, 2)[valid], moved.reshape(-1, 2)[valid]
    if len(a) < 20 or not np.isfinite(b).all():
        return False
    back, ok, _ = cv2.calcOpticalFlowPyrLK(current, reference, b[:, None, :], None)
    if back is None or ok is None:
        return False
    valid = (ok.ravel() == 1) & (np.linalg.norm(back.reshape(-1, 2) - a, axis=1) < .5)
    a, b = a[valid], b[valid]
    if len(a) < 20:
        return False
    transform, _ = cv2.findHomography(a, b, cv2.RANSAC, 1.0)
    if transform is None:
        return False
    predicted = cv2.perspectiveTransform(a[None, :, :], transform)[0]
    residual = np.linalg.norm(b - predicted, axis=1)
    changed = (residual > .25) & (residual < 3.5)
    return bool(np.median(residual) < 1.8 and np.mean(changed) >= .05
                and np.count_nonzero(changed & (a[:, 0] < 80)) >= 1
                and np.count_nonzero(changed & (a[:, 0] >= 80)) >= 1)


class PassiveLiveness(ActiveLiveness):
    def __init__(self, clock=time.monotonic, motion=passive_motion):
        super().__init__(clock=clock, motion=motion)

    def start(self):
        result = super().start()
        result['message'] = 'Nhìn tự nhiên vào camera. Đang tự động kiểm tra người thật.'
        return result

    def advance(self, token, observation, contents):
        with self.lock:
            now = self.clock()
            self._prune(now)
            session = self.sessions.get(token)
            if session is None:
                raise ValueError('Phiên camera hết hạn. Vui lòng quét lại.')
            if now - session['last'] < .1:
                return {'done': False, 'message': 'Đang phân tích camera...'}
            session['last'] = now
            if observation.face is None:
                session.update(reference=None, frames=0, since=now, completed=0)
                return {'done': False, 'message': observation.message or 'Chưa thấy rõ khuôn mặt.'}
            face = observation.face
            if session['reference'] is None:
                if not observation.eyes_open:
                    return {'done': False, 'message': 'Phát hiện nhắm mắt. Vui lòng mở mắt để quét.'}
                session.update(reference=face.copy(), frames=1, since=now,
                               opening=observation.eye_opening, blink_seen=False)
                return {'done': False, 'message': 'Đang tự động kiểm tra người thật. Nhìn tự nhiên vào camera.'}
            ref = session['reference']
            similarity = float(cv2.matchTemplate(ref[100:148, 18:142], face[100:148, 18:142],
                                                cv2.TM_CCOEFF_NORMED)[0, 0])
            if not np.isfinite(similarity) or similarity < .72 or np.std(face) < 3:
                session.update(reference=None, frames=0, since=now, completed=0)
                return {'done': False, 'message': 'Khuôn mặt chưa ổn định. Nhìn thẳng vào camera.'}
            session['frames'] += 1
            baseline, opening = session.get('opening', ()), observation.eye_opening
            closed = len(baseline) == len(opening) == 2 and all(
                current < initial * .75 for current, initial in zip(opening, baseline))
            if closed and blink_motion(ref, face):
                session['blink_seen'] = True
            if not observation.eyes_open:
                return {'done': False, 'message': 'Phát hiện nhắm mắt. Đang chờ mắt mở lại để đối chiếu.'}
            if self.motion(ref, face):
                session['completed'] += 1
            reopened = session.get('blink_seen', False) and len(baseline) == len(opening) == 2 and all(
                current >= initial * .85 for current, initial in zip(opening, baseline))
            if session['frames'] >= 4 and reopened and now - session['since'] >= .6:
                proof = secrets.token_urlsafe(32)
                self.proofs[proof] = {'created': now, 'digest': hashlib.sha256(contents).digest()}
                del self.sessions[token]
                return {'done': True, 'proof': proof,
                        'message': 'Đã kiểm tra chuỗi camera. Đang đối chiếu mống mắt.'}
            return {'done': False, 'message': 'Chớp mắt một lần thật tự nhiên để xác nhận người thật.'}
