import base64
import json
import secrets
import threading
import time

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import JSONResponse

from core import config, iriscode
from core.closeup import close_eye
from core.face_id import FaceRecognizer, best_similarity

FACE_TICKET_TTL = 60.0
MIN_IRIS_FRAMES = 2


class _Live:

    def __init__(self, namespace):
        self._namespace = namespace

    def __getattr__(self, name):
        return self._namespace[name]


def build_router(namespace):
    main = _Live(namespace)
    router = APIRouter()
    tickets, lock = {}, threading.Lock()
    state = {}

    def recognizer():
        with lock:
            if 'face' not in state:
                state['face'] = FaceRecognizer(main.blink_observer)
            return state['face']

    def decode(contents):
        if not contents or len(contents) > 8 * 1024 * 1024:
            return None
        return cv2.imdecode(np.frombuffer(contents, np.uint8), cv2.IMREAD_COLOR)

    def templates_of(user_id):
        claimed = (user_id or '').strip().upper()
        if not (claimed.startswith('EMP') and claimed[3:].isdigit()):
            return claimed, []
        return claimed, [t for uid, t in main.load_db().items() if uid.split('_T', 1)[0] == claimed]

    def deny(code, message, **extra):
        return JSONResponse({'match': False, 'user_id': None, 'confidence': 0.0, 'door_status': 'LOCKED',
                             'status_code': code, 'message': message, 'model_version': config.MODEL_VERSION, **extra})

    @router.post('/api/face/verify')
    def face_verify(file: UploadFile = File(...), liveness_proof: str = Form(''), user_id: str = Form('')):
        contents = file.file.read()
        ok, burst = main.liveness.take(liveness_proof, contents) if liveness_proof else (False, [])
        if not ok:
            return deny('LIVENESS_REQUIRED', 'Thiếu hoặc hết hạn bước nhắm–mở mắt. Bấm quét lại.')
        claimed, templates = templates_of(user_id)
        stored = [t.get('face') for t in templates if t.get('face') is not None]
        if not stored:
            return deny('FACE_NOT_ENROLLED', 'Mã nhân viên này chưa đăng ký khuôn mặt. Liên hệ quản trị để đăng ký lại.')
        face = recognizer()
        scores = []
        for raw in [contents] + list(burst):
            image = decode(raw)
            probe = None if image is None else face.embed(image)
            if probe is not None:
                scores.append(best_similarity(probe, stored))
        if not scores:
            return deny('NO_FACE', 'Không thấy rõ khuôn mặt. Nhìn thẳng vào camera và quét lại.')
        score = float(np.mean(scores))
        if score < face.threshold:
            return deny('FACE_MISMATCH', 'CHẶN TRUY CẬP: Khuôn mặt không khớp với mã nhân viên đã nhập.',
                        face_score=round(score, 4), face_threshold=face.threshold)
        ticket = secrets.token_urlsafe(32)
        with lock:
            now = time.monotonic()
            for key in [k for k, v in tickets.items() if now - v['at'] > FACE_TICKET_TTL]:
                del tickets[key]
            tickets[ticket] = {'user': claimed, 'at': now, 'score': score}
        return JSONResponse({'success': True, 'face_ticket': ticket, 'face_score': round(score, 4),
                             'face_threshold': face.threshold,
                             'message': 'Đúng khuôn mặt. Đưa camera hồng ngoại sát một mắt.'})

    @router.post('/api/iris/inspect')
    def iris_inspect(file: UploadFile = File(...)):
        image = decode(file.file.read())
        if image is None:
            return {'ready': False, 'message': 'Không đọc được khung hình.'}
        with main.DETECTION_LOCK:
            found, reason = close_eye(main.segmenter, image)
        return {'ready': found is not None, 'message': reason or 'Đúng khoảng cách, giữ yên.'}

    @router.post('/api/iris/verify')
    def iris_verify(f1: UploadFile = File(...), f2: UploadFile = File(None), f3: UploadFile = File(None),
                    f4: UploadFile = File(None), f5: UploadFile = File(None), f6: UploadFile = File(None),
                    face_ticket: str = Form(''), user_id: str = Form(''), method: str = Form('')):
        started = time.time()
        claimed, templates = templates_of(user_id)
        with lock:
            ticket = tickets.pop(face_ticket, None)
        if not ticket or ticket['user'] != claimed or time.monotonic() - ticket['at'] > FACE_TICKET_TTL:
            return deny('FACE_REQUIRED', 'Chưa qua bước khuôn mặt hoặc đã quá hạn. Quét lại từ đầu.')
        matcher = main.matcher_for('iriscode')
        rules = main.THRESHOLDS if matcher is main.extractor else matcher.thresholds
        threshold = main.active_threshold(rules)
        scores, votes, best, legacy, seg_ms, feat_ms = [], 0, None, False, 0.0, 0.0
        for upload in [f for f in (f1, f2, f3, f4, f5, f6) if f is not None]:
            image = decode(upload.file.read())
            if image is None:
                continue
            t0 = time.time()
            with main.DETECTION_LOCK:
                found, _ = close_eye(main.segmenter, image)
            seg_ms += (time.time() - t0) * 1000
            if found is None:
                continue
            crop, pupil_hd, iris_hd = found
            t1 = time.time()
            strip, features, mask_info = main.extract_eye_features(crop, pupil_hd, iris_hd, for_probe=True)
            feat_ms += (time.time() - t1) * 1000
            results = [matcher.match(features, stored) for stored in templates]
            if not results:
                continue
            legacy = legacy or any(r[2].get('needs_reenroll') for r in results)
            top = max(results, key=lambda r: r[1])
            scores.append(round(float(top[1]), 4))
            votes += 1 if any(r[0] for r in results) else 0
            if best is None or top[1] > best[0]:
                best = (float(top[1]), crop, pupil_hd, iris_hd, strip, features, mask_info, top[2])
        if len(scores) < MIN_IRIS_FRAMES:
            return deny('EYE_NOT_CLEAR', 'Không đọc được mống mắt. Đưa camera sát mắt, giữ yên và quét lại.')
        score = float(np.mean(scores))
        accepted = score >= threshold and votes >= (len(scores) + 1) // 2 and not legacy

        _, crop, pupil_hd, iris_hd, strip, features, mask_info, detail = best
        jpg = lambda img: 'data:image/jpeg;base64,' + base64.b64encode(
            cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1]).decode('ascii')
        cnn = np.asarray(features['cnn'], dtype=float)
        latency = round((time.time() - started) * 1000, 2)
        pipeline = {
            'resolution': 'cận hồng ngoại', 'latency_ms': latency, 'model_version': config.MODEL_VERSION, 'mode': '1:1',
            'segmentation': {'pupil': list(pupil_hd), 'iris': list(iris_hd), 'time_ms': round(seg_ms, 1),
                             'crop_img': jpg(crop),
                             'hough_img': main.annotate_segmentation(crop, pupil_hd, iris_hd),
                             'iris_valid_fraction': round(float(mask_info.get('valid_fraction', 0.0)), 3)},
            'normalization': {'size': f'{strip.shape[1]}x{strip.shape[0]}', 'strip_img': jpg(strip)},
            'extraction': {'backbone': main.EMBEDDING_LABEL, 'vector_len': main.EMBEDDING_DIM,
                           'time_ms': round(feat_ms, 1), 'spectrum': main.embedding_spectrum(cnn),
                           'vector_sample': [round(float(v), 4) for v in cnn[:128]]},
            'matching': {'best_score': round(score, 4), 'threshold': threshold,
                         'decision': rules.get('decision', 'fused'), 'method': detail.get('method'),
                         'cnn_score': detail.get('cnn_score', 0.0), 'frames': len(scores), 'frame_scores': scores,
                         'face_score': round(ticket['score'], 4), 'face_threshold': recognizer().threshold},
            'liveness': {'is_valid': True, 'spoof_type': 'GENUINE',
                         'reason': 'Mặt thật (nhắm–mở mắt) rồi mống mắt chụp cận hồng ngoại'},
        }
        common = {'mode': '1:1', 'threshold': threshold, 'model_version': config.MODEL_VERSION,
                  'latency_ms': latency, 'pipeline_details': pipeline}
        if accepted:
            return JSONResponse({**common, 'match': True, 'status_code': 'REGISTERED_MATCH', 'user_id': claimed,
                                 'confidence': round(min(99.8, score * 100), 1), 'door_status': 'UNLOCKED',
                                 'message': f'Truy cập hợp lệ (mặt + mống mắt). Cửa mở cho nhân viên ID: {claimed}'})
        return JSONResponse({**common, 'match': False, 'status_code': 'UNKNOWN_PERSON', 'user_id': None,
                             'confidence': 0.0, 'door_status': 'LOCKED',
                             'message': 'CHẶN TRUY CẬP: Mống mắt không khớp với mã nhân viên đã nhập.'})

    @router.post('/api/face/enroll')
    def face_enroll(file: UploadFile = File(...)):
        image = decode(file.file.read())
        vector = None if image is None else recognizer().embed(image)
        if vector is None:
            return JSONResponse({'success': False, 'message': 'Cần đúng MỘT khuôn mặt rõ, đủ gần, nhìn thẳng.'})
        return {'success': True, 'face_vector': [round(float(v), 6) for v in vector]}

    @router.post('/api/iris/enroll')
    def iris_enroll(file: UploadFile = File(...), same: str = Form(''), other: str = Form('')):
        image = decode(file.file.read())
        if image is None:
            return JSONResponse({'success': False, 'message': 'Không đọc được khung hình.'})
        with main.DETECTION_LOCK:
            found, reason = close_eye(main.segmenter, image)
        if found is None:
            return JSONResponse({'success': False, 'message': reason})
        crop, pupil_hd, iris_hd = found
        _, features, mask_info = main.extract_eye_features(crop, pupil_hd, iris_hd)
        sharpness = float(cv2.Laplacian(crop, cv2.CV_64F).var())
        code = np.asarray(features['iriscode'], dtype=np.uint8)

        def closest(stored):
            try:
                distances = [iriscode.hamming_packed(code, np.asarray(v, dtype=np.uint8)) for v in json.loads(stored or '[]')]
            except (ValueError, TypeError):
                return None
            distances = [d for d in distances if d is not None]
            return round(1.0 - min(distances), 4) if distances else None

        return {'success': True, 'same_eye': closest(same), 'other_eye': closest(other),
                'match_min': round(main.active_threshold(main.matcher_for('iriscode').thresholds), 4), 'quality_score': round(min(98.5, max(18.0, 16.0 + sharpness / 15.0)), 2),
                'iris_valid_fraction': round(float(mask_info.get('valid_fraction', 0.0)), 3),
                **main.template_payload(features)}

    return router
