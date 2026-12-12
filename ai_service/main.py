from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import cv2
import numpy as np
import uvicorn
import sys
import os
import json
import time
import copy
import hashlib
from threading import Lock, RLock

for output_stream in (sys.stdout, sys.stderr):
    if hasattr(output_stream, "reconfigure"):
        output_stream.reconfigure(encoding="utf-8", errors="replace")

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from core.segmentation import IrisSegmenter
from core.normalization import IrisNormalizer
from core.hybrid_extractor import HybridIrisFeatureExtractor
from core.scoring import component_scores
from gemini_helper import GeminiSecurityAssistant
from core.active_liveness import ActiveLiveness, BlinkObserver
from core.noise_mask import eye_noise_mask
from core import config, model_registry, iriscode
import demo_test
import face_iris
from core import biometric_crypto

app = FastAPI(title="Hệ thống Nhận diện Mống mắt & AI Security API", version="2.0")

ALLOWED_ORIGINS = [o.strip() for o in os.getenv(
    'IRIS_ALLOWED_ORIGINS', 'http://127.0.0.1:3000,http://localhost:3000').split(',') if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def reject_foreign_origin_writes(request, call_next):
    origin = request.headers.get('origin')
    if request.method not in ('GET', 'HEAD', 'OPTIONS') and origin and origin not in ALLOWED_ORIGINS:
        from fastapi.responses import JSONResponse
        return JSONResponse({'detail': 'Nguồn yêu cầu không được phép.'}, status_code=403)
    return await call_next(request)

print("[AI_SERVICE] Dang khoi tao cac Module AI (OpenCV HD, MobileNetV2, Gabor, Gemini)...")
cv2.setNumThreads(1)
from core.ir_pad import is_nir_frame
segmenter = IrisSegmenter()
inspection_segmenter = IrisSegmenter()
DETECTION_LOCK = RLock()
INSPECTION_LOCK = Lock()
liveness = ActiveLiveness()
blink_observer = BlinkObserver(inspection_segmenter)
normalizer = IrisNormalizer()
normalizer_raw = IrisNormalizer(use_clahe=False)
ACTIVE_MODEL = model_registry.load_active(verify_hash=True)
extractor = HybridIrisFeatureExtractor(weights_path=ACTIVE_MODEL['embedding'].get('path'),
                                       arch=ACTIVE_MODEL['embedding']['arch'])
if isinstance(getattr(extractor, 'embedding_dim', None), int) and extractor.embedding_dim != int(ACTIVE_MODEL['embedding']['dim']):
    raise model_registry.ManifestError('Số chiều embedding nạp được khác manifest')
EMBEDDING_DIM = int(ACTIVE_MODEL['embedding']['dim'])
EMBEDDING_LABEL = f"{ACTIVE_MODEL['embedding']['arch']} ({ACTIVE_MODEL['embedding'].get('source', 'imagenet')})"
ai_assistant = GeminiSecurityAssistant()
THRESHOLDS = config.load_thresholds()


def active_threshold(rules=None):
    rules = THRESHOLDS if rules is None else rules
    if rules.get('decision') == 'iriscode':
        return round(1.0 - rules['hamming_max'], 4)
    return rules['cnn_only'] if rules.get('decision') == 'iris_only' else rules['fused']


def matcher_for(method):
    decision = {'cnn': 'iris_only', 'iriscode': 'iriscode'}.get(method)
    if decision is None:
        return extractor
    rules = dict(THRESHOLDS, decision=decision)
    if decision == 'iriscode' and 'hamming_max' not in rules:
        rules['hamming_max'] = ACTIVE_MODEL['thresholds']['selected_on']['iriscode_reference']['hamming_max']
    matcher = copy.copy(extractor)
    matcher.thresholds = rules
    return matcher


def probe_features(raw):
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return []
    with DETECTION_LOCK:
        faces = segmenter.detect_face(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
        face_box = tuple(faces[0]) if len(faces) == 1 else None
        eyes = segmenter.segment_all(image, face_box=face_box) if face_box is not None else []
        segmenter.last_face_box = face_box
    out = []
    for item in eyes:
        pupil_hd, iris_hd, crop_enhanced = item[:3]
        _, features, _ = extract_eye_features(crop_enhanced, pupil_hd, iris_hd, for_probe=True, seg_info=seg_info_of(item))
        out.append(features)
    return out


def score_burst_frame(raw, stored_db, matcher=None):
    try:
        best = None
        for features in probe_features(raw):
            for stored in stored_db.values():
                matched, score, _ = (matcher or extractor).match(features, stored)
                if best is None or score > best[1]:
                    best = (bool(matched), float(score))
        return best
    except Exception as exc:
        print(ascii(f'[BURST] bo qua khung phu: {exc}'), flush=True)
        return None


def method_scores(features, stored):
    s = component_scores(features, stored)
    hd = None
    if isinstance(stored, dict) and features.get('iriscode') is not None and stored.get('iriscode') is not None:
        hd = iriscode.hamming_packed(features['iriscode'], stored['iriscode'])
    return {
        'iriscode': None if hd is None else round(1.0 - hd, 4),
        'cnn': round(0.6 * s['cnn_raw'] + 0.4 * s['cnn_cent'], 4),
        'periocular': round(0.6 * s['peri_raw'] + 0.4 * s['peri_cent'], 4) if 'peri_raw' in s else None,
    }


def seg_info_of(eye):
    return eye[6] if len(eye) > 6 and isinstance(eye[6], dict) else {}


def extract_eye_features(crop_enhanced, pupil_hd, iris_hd, for_probe=False, seg_info=None):
    norm_img = normalizer.normalize(crop_enhanced, pupil_hd, iris_hd)
    noise_mask, mask_info = eye_noise_mask(crop_enhanced, pupil_hd, iris_hd, seg_info)
    strip_mask = normalizer.normalize_mask(noise_mask, pupil_hd, iris_hd)
    if strip_mask.shape != norm_img.shape[:2]:
        strip_mask = None
    features = extractor.extract_features(
        norm_img, eye_crop=crop_enhanced, include_gabor=True, mask=strip_mask,
        rotation_shifts=config.ROTATION_SHIFTS if for_probe else None)
    raw_strip = normalizer_raw.normalize(crop_enhanced, pupil_hd, iris_hd)
    code, valid = iriscode.encode(raw_strip, strip_mask)
    features['iriscode'] = iriscode.pack(code, valid)
    return norm_img, features, mask_info


def template_payload(features):
    def as_list(value):
        return value.tolist() if hasattr(value, 'tolist') else (list(value) if value is not None else [])
    cnn_vec = as_list(features.get('cnn'))
    return {
        'cnn_vector': cnn_vec,
        'periocular_vector': as_list(features.get('periocular')),
        'gabor_vector': as_list(features.get('gabor')),
        'iriscode_vector': [int(v) for v in as_list(features.get('iriscode'))],
        'embedding': cnn_vec,
        'vector_dims': {'cnn': EMBEDDING_DIM, 'periocular': config.PERIOCULAR_DIM, 'gabor': config.GABOR_DIM},
        'model_version': config.MODEL_VERSION,
    }

DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "iris_database.json")
_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALLATION_ID = hashlib.sha256(os.path.normcase(os.path.abspath(_project_root)).replace('\\', '/').encode('utf-8')).hexdigest()
_release_file = os.path.join(_project_root, 'release.json')
APP_RELEASE = 'development'
if os.path.isfile(_release_file):
    with open(_release_file, encoding='utf-8-sig') as _release_stream:
        APP_RELEASE = json.load(_release_stream)['version']
_local_config = os.path.join(_project_root, '.runtime', 'config.json')
_settings = {}
if os.path.isfile(_local_config):
    with open(_local_config, encoding='utf-8-sig') as _config_stream:
        _settings = json.load(_config_stream)
_biometric_file = os.getenv('IRIS_BIOMETRIC_FILE', _settings.get('BIOMETRIC_FILE'))
if _biometric_file:
    DB_FILE = os.path.join(_project_root, _biometric_file)
FACE_REQUIRED = str(os.getenv('IRIS_FACE_REQUIRED', _settings.get('FACE_REQUIRED', '0'))).lower() in ('1', 'true', 'yes')

def load_db():
    if os.path.exists(DB_FILE):
        try:
            with open(DB_FILE, "r", encoding="utf-8") as f:
                raw = f.read()
                data = json.loads(raw)
                if data:
                    data = json.loads(biometric_crypto.open_sealed(raw))
                result = {}
                for k, v in data.items():
                    if isinstance(v, dict):
                        result[k] = {
                            subk: np.array(subv, dtype=np.float32)
                            for subk, subv in v.items()
                        }
                    elif isinstance(v, list):
                        result[k] = np.array(v, dtype=np.float32)
                    else:
                        result[k] = v
                return result
        except Exception as e:
            print(f"Lỗi load_db: {e}")
            return {}
    return {}

def save_db(db):
    try:
        serializable = {}
        for k, v in db.items():
            if isinstance(v, dict):
                serializable[k] = {
                    subk: subv.tolist() if hasattr(subv, 'tolist') else subv
                    for subk, subv in v.items()
                }
            elif hasattr(v, 'tolist'):
                serializable[k] = v.tolist()
            elif isinstance(v, list):
                serializable[k] = v
            else:
                serializable[k] = v
        with open(DB_FILE, "w", encoding="utf-8") as f:
            f.write(biometric_crypto.seal(json.dumps(serializable)))
    except Exception as e:
        print(f"Lỗi save_db: {e}")

MOCK_DATABASE = load_db()

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "Iris Biometrics AI Service v2.0 (FastAPI)",
        "models_loaded": True,
        "model_version": config.MODEL_VERSION,
        "model_source": ACTIVE_MODEL.get('source'),
        "segmentation": "unet" if getattr(segmenter, 'unet', None) is not None else "classical (Hough + Daugman integro-differential)",
        "segmentation_classes": (getattr(segmenter, 'unet_meta', None) or {}).get('classes'),
        "segmentation_val_dice": (getattr(segmenter, 'unet_meta', None) or {}).get('val_dice'),
        "segmentation_test_dice": (getattr(segmenter, 'unet_meta', None) or {}).get('test_dice'),
        "embedding_backbone": getattr(getattr(extractor, 'model', None), 'arch', 'mobilenet_v2'),
        "embedding_weights": getattr(extractor, 'backbone_source', 'imagenet'),
        "embedding_dim": EMBEDDING_DIM,
        "periocular_backbone": "mobilenet_v2 imagenet (1280)",
        "decision": THRESHOLDS.get('decision', 'fused'),
        "threshold": active_threshold(),
        "threshold_source": THRESHOLDS.get('source'),
        "gemini_configured": bool(getattr(ai_assistant, 'client', None) or getattr(ai_assistant, 'model', None)),
        "release": APP_RELEASE,
        "installation_id": INSTALLATION_ID,
        "database_entries": len(load_db()),
        "timestamp": time.time()
    }

@app.post("/api/inspect")
def inspect_frame(file: UploadFile = File(...), mode: str = Form('verify')):
    contents = file.file.read()
    if not contents:
        return JSONResponse({'face_detected': False, 'eye_detected': False,
                             'capture_ready': False, 'message': 'Ảnh rỗng. Hãy chụp lại.'}, status_code=400)
    image = cv2.imdecode(np.frombuffer(contents, np.uint8), cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        return JSONResponse({"face_detected": False, "eye_detected": False, "message": "Ảnh không hợp lệ"}, status_code=400)

    if mode == 'enroll':
        with INSPECTION_LOCK:
            eyes, message = inspection_segmenter.enrollment_capture(image)
            face_seen = inspection_segmenter.last_face_box is not None
        eye_position = None
        if eyes:
            x, y, radius = eyes[0][4]
            eye_position = {'x': float(x / image.shape[1]), 'y': float(y / image.shape[0]),
                            'radius_x': float(radius / image.shape[1]),
                            'radius_y': float(radius / image.shape[0])}
        return {'face_detected': face_seen, 'eye_detected': bool(eyes),
                'capture_ready': bool(eyes), 'eye_position': eye_position, 'message': message}

    with INSPECTION_LOCK:
        observation = blink_observer.observe(image)
    return {
        "face_detected": observation.face is not None,
        "eye_detected": observation.eyes_open,
        "capture_ready": observation.eyes_open,
        "eye_position": observation.eye_position,
        "guide": observation.guide,
        "message": observation.message or ("Mở rõ cả hai mắt và nhìn thẳng vào camera."
                                            if not observation.eyes_open else "")
    }

@app.post('/api/liveness/start')
def start_liveness():
    try:
        return liveness.start()
    except ValueError as exc:
        return JSONResponse({'message': str(exc)}, status_code=429)


@app.post('/api/liveness/frame')
def liveness_frame(session_id: str = Form(...), file: UploadFile = File(...)):
    contents = file.file.read(8 * 1024 * 1024 + 1)
    if not contents or len(contents) > 8 * 1024 * 1024:
        return JSONResponse({'message': 'Khung hình rỗng hoặc quá lớn.'}, status_code=400)
    image = cv2.imdecode(np.frombuffer(contents, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        return JSONResponse({'message': 'Không đọc được khung hình camera.'}, status_code=400)
    try:
        with INSPECTION_LOCK:
            observation = blink_observer.observe(image)
        result = liveness.advance(session_id, observation, contents)
        if result.get('done'):
            with DETECTION_LOCK:
                faces = segmenter.detect_face(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
                face_box = tuple(faces[0]) if len(faces) == 1 else None
                eyes = segmenter.segment_all(image, face_box=face_box) if face_box is not None else []
            if not eyes:
                with liveness.lock:
                    liveness.proofs.pop(result['proof'], None)
                return {'done': False, 'rejected': True, 'face_detected': True,
                        'message': 'Chưa thấy rõ mống mắt. Nhìn thẳng và chờ camera lấy nét.'}
            eye = eyes[0]
            optical = ai_assistant.local_optical_liveness_check(
                eye[5] if len(eye) > 5 else eye[2], full_frame=image, face_box=face_box)
            if not optical.get('is_valid', False):
                with liveness.lock:
                    liveness.proofs.pop(result['proof'], None)
                return {'done': False, 'rejected': True, 'face_detected': True,
                        'message': optical.get('reason', 'Không đủ bằng chứng xác minh người thật.'),
                        'spoof_type': optical.get('spoof_type', 'LIVENESS_CHECK_ERROR')}
        result['face_detected'] = observation.face is not None
        return result
    except ValueError as exc:
        return JSONResponse({'message': str(exc)}, status_code=400)


def embedding_spectrum(vector, bins=64):
    arr = np.abs(np.asarray(vector, dtype=float).ravel())
    if arr.size == 0:
        return []
    groups = np.array([g.mean() for g in np.array_split(arr, min(bins, arr.size))])
    peak = float(groups.max()) or 1.0
    return [round(float(v) / peak, 3) for v in groups]


def annotate_segmentation(crop_gray, pupil_hd, iris_hd, scale=2):
    import base64
    big = cv2.resize(crop_gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    vis = cv2.cvtColor(big, cv2.COLOR_GRAY2BGR)
    px, py, pr = (int(v) * scale for v in pupil_hd)
    ix, iy, ir = (int(v) * scale for v in iris_hd)
    cv2.circle(vis, (px, py), pr, (0, 255, 0), 2)
    cv2.circle(vis, (ix, iy), ir, (255, 255, 0), 2)
    cv2.drawMarker(vis, (px, py), (0, 0, 255), cv2.MARKER_CROSS, 14 * scale // 2, 2)
    ok, buf = cv2.imencode('.jpg', vis, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return "data:image/jpeg;base64," + base64.b64encode(buf).decode('utf-8')


@app.post('/api/liveness/ir')
def liveness_ir(f1: UploadFile = File(...), f2: UploadFile = File(...), f3: UploadFile = File(...)):
    from core import ir_pad
    from gemini_helper import is_nir_frame
    profile = ir_pad.load()
    if not ir_pad.calibrated(profile):
        return {'fast': False, 'reason': 'uncalibrated'}
    raws = [u.file.read(4 * 1024 * 1024 + 1) for u in (f1, f2, f3)]
    if any(not r or len(r) > 4 * 1024 * 1024 for r in raws) or len(set(raws)) < 3:
        return JSONResponse({'fast': False, 'reason': 'bad_frames', 'message': 'Khung hình rỗng, quá lớn hoặc trùng nhau.'}, status_code=400)
    images = [cv2.imdecode(np.frombuffer(r, np.uint8), cv2.IMREAD_COLOR) for r in raws]
    if any(im is None for im in images):
        return JSONResponse({'fast': False, 'reason': 'bad_frames', 'message': 'Không đọc được khung hình camera.'}, status_code=400)
    if not all(is_nir_frame(im) for im in images):
        return {'fast': False, 'reason': 'not_nir'}
    crops = []
    face_box = None
    with DETECTION_LOCK:
        for im in images:
            faces = segmenter.detect_face(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))
            if len(faces) != 1:
                return {'fast': False, 'reason': 'no_single_face'}
            face_box = tuple(int(v) for v in faces[0])
            verdict, why = ir_pad.decide(ir_pad.extract(im, face_box), profile)
            if verdict != 'live':
                return {'fast': False, 'reason': 'ir_pad_' + verdict, 'message': why}
            x, y, w, h = face_box
            crops.append(cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)[max(0, y):y + h, max(0, x):x + w], (96, 96)))
        last = images[-1]
        for earlier in crops[:-1]:
            score = float(cv2.matchTemplate(earlier[40:80, 8:88], crops[-1][40:80, 8:88], cv2.TM_CCOEFF_NORMED)[0, 0])
            if not np.isfinite(score) or score < liveness.CORRELATION:
                return {'fast': False, 'reason': 'face_changed'}
        eyes = segmenter.segment_all(last, face_box=face_box)
    if not eyes:
        return {'fast': False, 'reason': 'no_eye'}
    eye = eyes[0]
    optical = ai_assistant.local_optical_liveness_check(eye[5] if len(eye) > 5 else eye[2], full_frame=last, face_box=face_box)
    if not optical.get('is_valid', False):
        return {'fast': False, 'reason': 'optical', 'message': optical.get('reason'), 'spoof_type': optical.get('spoof_type')}
    proof = liveness.issue_fast_proof(raws[-1], raws[:-1])
    return {'fast': True, 'done': True, 'proof': proof, 'message': 'Hồng ngoại: đã xác nhận người thật.'}


@app.post("/api/enroll")
def enroll_iris(user_id: str = Form(...), file: UploadFile = File(...)):
    contents = file.file.read()
    nparr = np.frombuffer(contents, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    if image is None:
        raise HTTPException(status_code=400, detail="Không thể đọc file ảnh")

    try:
        with DETECTION_LOCK:
            all_eyes, capture_message = segmenter.enrollment_capture(image)
        if not all_eyes:
            if segmenter.last_face_box is not None:
                detail = "Phát hiện khuôn mặt nhưng không bóc tách được mắt mở rõ. Hãy nhìn thẳng, mở mắt và chụp đủ sáng."
            else:
                detail = "Không tìm thấy khuôn mặt hoặc vùng mống mắt rõ. Hãy đứng gần camera hơn hoặc chụp cận mắt."
            raise HTTPException(status_code=400, detail=capture_message or detail)

        pupil_hd, iris_hd, crop_enhanced, orig_pupil, orig_iris = all_eyes[0][:5]
        _, features, _ = extract_eye_features(crop_enhanced, pupil_hd, iris_hd, seg_info=seg_info_of(all_eyes[0]))

        return JSONResponse({
            "status": "success",
            "user_id": user_id,
            "message": f"Trích xuất mẫu mống mắt thành công cho {user_id}",
            **template_payload(features)
        })
    except Exception as e:
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=500, detail=f"Lỗi đăng ký: {e}")

def enrollment_eyes(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    faces = segmenter.detect_face(gray)
    if len(faces) == 1:
        eyes, message = segmenter._enrollment_quality(image, segmenter.segment_all(image, face_box=tuple(faces[0])))
        if eyes:
            return eyes[:2], message
    eyes, message = segmenter.enrollment_capture(image)
    return eyes[:2], message


@app.post("/api/enroll_multi")
def enroll_multi(
    file: UploadFile = File(...),
    emp_id: str = Form("0"),
    template_index: int = Form(1)
):
    if not emp_id.isdigit() or int(emp_id) < 1 or template_index not in (1, 2, 3):
        raise HTTPException(status_code=400, detail="Mã nhân viên hoặc thứ tự mẫu không hợp lệ")

    contents = file.file.read()
    if not contents:
        return JSONResponse({
            "success": False,
            "status": "REJECTED",
            "message": "File ảnh rỗng",
            "quality_score": 0.0
        }, status_code=400)

    nparr = np.frombuffer(contents, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    if image is None:
        return JSONResponse({
            "success": False,
            "status": "REJECTED",
            "message": "Không thể giải mã file ảnh",
            "quality_score": 0.0
        }, status_code=400)

    if image.shape[0] < 64 or image.shape[1] < 64:
        return JSONResponse({
            "success": False,
            "status": "REJECTED",
            "message": "Ảnh quá nhỏ để kiểm tra khuôn mặt và mắt",
            "quality_score": 0.0
        }, status_code=400)

    try:
        with DETECTION_LOCK:
            all_eyes, capture_message = enrollment_eyes(image)
        if len(all_eyes) == 0:
            return JSONResponse({
                "success": False,
                "status": "REJECTED",
                "message": capture_message,
                "quality_score": 0.0
            })

        eye_templates = []
        for eye in all_eyes:
            pupil_hd, iris_hd, crop_enhanced = eye[:3]
            _, features, mask_info = extract_eye_features(crop_enhanced, pupil_hd, iris_hd, seg_info=seg_info_of(eye))
            lap_var = float(cv2.Laplacian(crop_enhanced, cv2.CV_64F).var())
            eye_templates.append({
                'quality_score': round(min(98.5, max(18.0, 16.0 + (lap_var / 15.0))), 2),
                'iris_valid_fraction': round(float(mask_info.get('valid_fraction', 0.0)), 3),
                **template_payload(features)})
        first = eye_templates[0]
        quality_score = first['quality_score']

        return JSONResponse({
            "success": True,
            "emp_id": emp_id,
            "template_index": template_index,
            "status": "ACTIVE" if quality_score >= 15.0 else "REJECTED",
            **first,
            "eyes": eye_templates,
            "message": f"Thu thập mẫu #{template_index} thành công ({len(eye_templates)} mắt, độ sắc nét: {quality_score})"
        })
    except Exception as e:
        print("Lỗi enroll_multi:", e)
        return JSONResponse({
            "success": False,
            "status": "ERROR",
            "message": f"Lỗi bóc tách sinh trắc: {str(e)}",
            "quality_score": 0.0
        }, status_code=500)

@app.post("/api/verify")
@app.post("/api/verify_hybrid")
def verify_iris(file: UploadFile = File(...), liveness_proof: str = Form(''), user_id: str = Form(''),
                method: str = Form('')):
    t_request = time.time()
    if FACE_REQUIRED:
        return JSONResponse({'match': False, 'user_id': None, 'confidence': 0.0, 'door_status': 'LOCKED',
                             'status_code': 'FACE_REQUIRED',
                             'message': 'Hệ thống đang yêu cầu quét hai bước (khuôn mặt rồi mống mắt). Tải lại trang.'})
    matcher = matcher_for(method if isinstance(method, str) else '')
    rules = THRESHOLDS if matcher is extractor else matcher.thresholds
    claimed = user_id.strip().upper() if isinstance(user_id, str) else ''
    if claimed and not (claimed.startswith('EMP') and claimed[3:].isdigit() and int(claimed[3:]) > 0):
        return JSONResponse({'match': False, 'confidence': 0.0, 'door_status': 'LOCKED',
                             'status_code': 'INVALID_USER_ID', 'user_id': None,
                             'message': 'Mã nhân viên không hợp lệ.'}, status_code=400)
    contents = file.file.read()
    liveness_required = {'match': False, 'confidence': 0.0, 'door_status': 'LOCKED',
                         'spoof_detected': False, 'spoof_type': 'LIVENESS_REQUIRED',
                         'status_code': 'LIVENESS_REQUIRED'}
    proof_ok, burst_frames = liveness.take(liveness_proof, contents) if liveness_proof else (True, [])
    if liveness_proof and not proof_ok:
        return JSONResponse({**liveness_required,
                             'message': 'Phiên quét cũ đã hết hạn. Tải lại trang rồi quét bằng camera.'})
    if not contents:
        return JSONResponse({'match': False, 'door_status': 'LOCKED', 'message': 'Empty camera frame'}, status_code=400)
    nparr = np.frombuffer(contents, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    if image is None:
        return JSONResponse({"match": False, "confidence": 0.0, "message": "File ảnh hỏng hoặc không đúng định dạng", "door_status": "LOCKED"})

    with INSPECTION_LOCK:
        observation = blink_observer.observe(image)
    if observation.face is not None and not observation.eyes_open:
        return JSONResponse({'match': False, 'confidence': 0.0, 'door_status': 'LOCKED',
                             'spoof_detected': False, 'status_code': 'EYES_CLOSED',
                             'message': 'Phát hiện nhắm mắt. Vui lòng mở cả hai mắt để quét.'})
    if not liveness_proof:
        return JSONResponse({**liveness_required,
                             'message': 'Thiếu bằng chứng kiểm tra người thật. Vui lòng quét trực tiếp bằng camera tại kiosk.'})

    t_start = time.time()
    gray_full = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    with DETECTION_LOCK:
        faces = segmenter.detect_face(gray_full)
        face_box = tuple(faces[0]) if len(faces) == 1 else None
        all_eyes = segmenter.segment_all(image, face_box=face_box) if face_box is not None else []
        segmenter.last_face_box = face_box
    seg_time = round((time.time() - t_start) * 1000, 2)

    if face_box is None:
        return JSONResponse({
            "match": False,
            "confidence": 0.0,
            "status_code": "NO_FACE",
            "message": "Cần thấy rõ một khuôn mặt trước camera. Vui lòng nhìn thẳng và quét lại.",
            "spoof_detected": False,
            "door_status": "LOCKED"
        })

    if len(all_eyes) == 0:
        return JSONResponse({
            "match": False,
            "confidence": 0.0,
            "status_code": "EYES_CLOSED",
            "message": "Phát hiện nhắm mắt hoặc mắt đang bị che. Vui lòng bỏ tay khỏi mặt và mở cả hai mắt để quét.",
            "spoof_detected": False,
            "door_status": "LOCKED"
        })

    if face_box is not None and not is_nir_frame(image):
        fx, fy, fw, fh = face_box
        face_roi = image[fy:fy+fh, fx:fx+fw]
        if face_roi.size > 0:
            face_skin = segmenter.compute_skin_ratio(face_roi)
            face_hsv = cv2.cvtColor(face_roi, cv2.COLOR_BGR2HSV)
            gray_plastic = float(np.sum((face_hsv[:,:,1] < 18) & (face_hsv[:,:,2] >= 25) & (face_hsv[:,:,2] <= 215))) / float(face_roi.shape[0] * face_roi.shape[1])
            unnatural_colors = float(np.sum(((face_hsv[:,:,0] >= 35) & (face_hsv[:,:,0] <= 165)) & (face_hsv[:,:,1] >= 65))) / float(face_roi.shape[0] * face_roi.shape[1])

            if (face_skin < 0.04 and gray_plastic > 0.40) or unnatural_colors > 0.32:
                return JSONResponse({
                    "match": False,
                    "confidence": 0.0,
                    "message": "CẢNH BÁO GIẢ MẠO: Phát hiện vật thể nhân tạo hoặc không phải mô sinh học người (Hình nộm / Robot / Mắt giả)",
                    "spoof_detected": True,
                    "status_code": "SPOOF_DETECTED",
                    "spoof_type": "SYNTHETIC_OBJECT",
                    "door_status": "LOCKED"
                })

    t_live = time.time()
    first_eye = all_eyes[0]
    crop_enhanced = first_eye[2]
    crop_color = first_eye[5] if len(first_eye) > 5 else crop_enhanced
    liveness_check = ai_assistant.local_optical_liveness_check(crop_color, full_frame=image, face_box=face_box)
    liveness_time = round((time.time() - t_live) * 1000, 2)

    if not liveness_check.get("is_valid", False):
        return JSONResponse({
            "match": False,
            "confidence": 0.0,
            "message": liveness_check.get('reason', 'Nghi ngờ giả mạo'),
            "spoof_detected": True,
            "status_code": "SPOOF_DETECTED",
            "spoof_type": liveness_check.get('spoof_type', 'STATIC_PHOTO_SPOOF'),
            "door_status": "LOCKED",
            "pipeline_details": {
                "resolution": f"{image.shape[1]}x{image.shape[0]}",
                "liveness": {
                    "time_ms": liveness_time,
                    "reason": liveness_check.get('reason'),
                    "is_valid": False,
                    "spoof_type": liveness_check.get('spoof_type')
                }
            }
        })

    best_score = 0.0
    best_match_id = None
    best_match_score = 0.0
    legacy_templates = set()

    import base64
    first_p_hd, first_i_hd, first_crop_enh, first_op, first_oi = all_eyes[0][:5]
    t_ext = time.time()
    first_norm, first_feat, first_mask_info = extract_eye_features(first_crop_enh, first_p_hd, first_i_hd, for_probe=True,
                                                                    seg_info=seg_info_of(all_eyes[0]))
    first_ext_time = round((time.time() - t_ext) * 1000, 2)
    first_norm_time = 0.0
    first_seg_info = all_eyes[0][6] if len(all_eyes[0]) > 6 else {}
    first_cnn = np.asarray(first_feat['cnn'], dtype=float)

    _, f_crop_buf = cv2.imencode('.jpg', first_crop_enh, [cv2.IMWRITE_JPEG_QUALITY, 85])
    f_crop_b64 = "data:image/jpeg;base64," + base64.b64encode(f_crop_buf).decode('utf-8')

    f_hough_b64 = annotate_segmentation(first_crop_enh, first_p_hd, first_i_hd)

    _, f_norm_buf = cv2.imencode('.jpg', first_norm, [cv2.IMWRITE_JPEG_QUALITY, 85])
    f_norm_b64 = "data:image/jpeg;base64," + base64.b64encode(f_norm_buf).decode('utf-8')

    best_eye_meta = {
        "pupil": first_op,
        "iris": first_oi,
        "norm_size": f"{first_norm.shape[1]}x{first_norm.shape[0]}",
        "vector_len": EMBEDDING_DIM,
        "norm_time": first_norm_time,
        "ext_time": first_ext_time,
        "crop_b64": f_crop_b64,
        "hough_b64": f_hough_b64,
        "norm_b64": f_norm_b64,
        "vector_sample": [round(float(v), 4) for v in first_cnn[:128]],
        "spectrum": embedding_spectrum(first_cnn),
        "pupil_hd": [int(v) for v in first_p_hd],
        "iris_hd": [int(v) for v in first_i_hd],
        "vector_stats": {
            "mean": round(float(np.mean(first_cnn)), 5),
            "std": round(float(np.std(first_cnn)), 5),
            "min": round(float(np.min(first_cnn)), 5),
            "max": round(float(np.max(first_cnn)), 5),
            "norm": round(float(np.linalg.norm(first_cnn)), 5)
        },
        "scores": {},
        "segment_info": {k: v for k, v in first_seg_info.items() if not k.startswith('_')},
        "mask_info": first_mask_info
    }

    t_match_start = time.time()

    current_db = load_db()
    if claimed:
        current_db = {uid: features for uid, features in current_db.items()
                      if uid.split('_T', 1)[0] == claimed}
        if not current_db:
            return JSONResponse({'match': False, 'user_id': None, 'confidence': 0.0, 'door_status': 'LOCKED',
                                 'status_code': 'NOT_ENROLLED', 'mode': '1:1',
                                 'model_version': config.MODEL_VERSION, 'threshold': active_threshold(rules),
                                 'message': 'Mã nhân viên này chưa có mẫu mống mắt. Liên hệ quản trị để đăng ký.'})

    for eye_index, item in enumerate(all_eyes):
        pupil_hd, iris_hd, crop_enhanced, orig_pupil, orig_iris = item[:5]
        if eye_index == 0:
            norm_img, norm_time = first_norm, first_norm_time
            features, ext_time = first_feat, first_ext_time
        else:
            t_ext = time.time()
            norm_img, features, mask_info = extract_eye_features(crop_enhanced, pupil_hd, iris_hd, for_probe=True,
                                                                          seg_info=seg_info_of(item))
            ext_time = round((time.time() - t_ext) * 1000, 2)
            norm_time = 0.0

        cnn_arr = np.asarray(features['cnn'], dtype=float)
        real_vector_sample = [round(float(v), 4) for v in cnn_arr[:128]]
        real_vector_stats = {
            "mean": round(float(np.mean(cnn_arr)), 5),
            "std": round(float(np.std(cnn_arr)), 5),
            "min": round(float(np.min(cnn_arr)), 5),
            "max": round(float(np.max(cnn_arr)), 5),
            "norm": round(float(np.linalg.norm(cnn_arr)), 5)
        }

        for uid, stored_features in current_db.items():
            is_match, score, scores_dict = matcher.match(features, stored_features)
            if scores_dict.get('needs_reenroll'):
                legacy_templates.add(uid)
            if is_match and score > best_match_score:
                best_match_id = uid.split("_T", 1)[0]
                best_match_score = score
            if score > best_score:
                best_score = score

                import base64
                _, crop_buf = cv2.imencode('.jpg', crop_enhanced, [cv2.IMWRITE_JPEG_QUALITY, 85])
                crop_b64 = "data:image/jpeg;base64," + base64.b64encode(crop_buf).decode('utf-8')

                hough_b64 = annotate_segmentation(crop_enhanced, pupil_hd, iris_hd)

                _, norm_buf = cv2.imencode('.jpg', norm_img, [cv2.IMWRITE_JPEG_QUALITY, 85])
                norm_b64 = "data:image/jpeg;base64," + base64.b64encode(norm_buf).decode('utf-8')

                best_eye_meta = {
                    "pupil": orig_pupil,
                    "iris": orig_iris,
                    "norm_size": f"{norm_img.shape[1]}x{norm_img.shape[0]}",
                    "vector_len": EMBEDDING_DIM,
                    "norm_time": norm_time,
                    "ext_time": ext_time,
                    "crop_b64": crop_b64,
                    "hough_b64": hough_b64,
                    "norm_b64": norm_b64,
                    "vector_sample": real_vector_sample,
                    "spectrum": embedding_spectrum(cnn_arr),
                    "pupil_hd": [int(v) for v in pupil_hd],
                    "iris_hd": [int(v) for v in iris_hd],
                    "vector_stats": real_vector_stats,
                    "scores": scores_dict,
                    "segment_info": {k: v for k, v in seg_info_of(item).items() if not k.startswith('_')},
                    "mask_info": first_mask_info if eye_index == 0 else mask_info
                }

    frame_scores = [round(float(best_score), 4)]
    if claimed and burst_frames:
        votes = 1 if best_match_id else 0
        for raw in burst_frames:
            extra = (score_burst_frame(raw, current_db) if matcher is extractor
                     else score_burst_frame(raw, current_db, matcher))
            if extra is not None:
                frame_scores.append(round(extra[1], 4))
                votes += 1 if extra[0] else 0
        count = len(frame_scores)
        mean_score = sum(frame_scores) / count
        if count > 1:
            accepted = mean_score >= active_threshold(rules) and votes >= (count + 1) // 2 and not legacy_templates
            best_match_id = claimed.upper() if accepted else None
            best_match_score = mean_score if accepted else 0.0
            best_score = mean_score
    match_time = round((time.time() - t_match_start) * 1000, 2)

    if best_eye_meta is None:
        best_eye_meta = {
            "pupil": [image.shape[1]//2, image.shape[0]//2, 20],
            "iris": [image.shape[1]//2, image.shape[0]//2, 50],
            "norm_size": "512x64",
            "vector_len": EMBEDDING_DIM,
            "norm_time": 10.0,
            "ext_time": 30.0
        }

    best_match_id = best_match_id if best_match_score > 0 else None

    pipeline_data = {
        "resolution": f"{image.shape[1]}x{image.shape[0]}",
        "segmentation": {
            "pupil": [int(best_eye_meta["pupil"][0]), int(best_eye_meta["pupil"][1]), int(best_eye_meta["pupil"][2])],
            "iris": [int(best_eye_meta["iris"][0]), int(best_eye_meta["iris"][1]), int(best_eye_meta["iris"][2])],
            "time_ms": seg_time,
            "crop_img": best_eye_meta.get("crop_b64"),
            "hough_img": best_eye_meta.get("hough_b64"),
            "pupil_hd": best_eye_meta.get("pupil_hd"),
            "iris_hd": best_eye_meta.get("iris_hd"),
            "iris_boundary_method": best_eye_meta.get("segment_info", {}).get("iris_method"),
            "iris_valid_fraction": round(float(best_eye_meta.get("mask_info", {}).get("valid_fraction", 0.0)), 3),
            "noise_mask_source": best_eye_meta.get("mask_info", {}).get("mask_source")
        },
        "normalization": {
            "size": best_eye_meta["norm_size"],
            "time_ms": best_eye_meta["norm_time"],
            "strip_img": best_eye_meta.get("norm_b64")
        },
        "extraction": {
            "backbone": EMBEDDING_LABEL,
            "vector_len": best_eye_meta["vector_len"],
            "time_ms": best_eye_meta["ext_time"],
            "vector_sample": best_eye_meta.get("vector_sample", []),
            "spectrum": best_eye_meta.get("spectrum", []),
            "stats": best_eye_meta.get("vector_stats", {})
        },
        "matching": {
            "best_score": round(float(best_score), 4),
            "threshold": active_threshold(rules),
            "decision": rules.get('decision', 'fused'),
            "threshold_source": THRESHOLDS.get('source'),
            "rotation_shifts": list(config.ROTATION_SHIFTS),
            "time_ms": match_time,
            "cnn_score": best_eye_meta.get("scores", {}).get("cnn_score", 0.0),
            "gabor_score": best_eye_meta.get("scores", {}).get("gabor_score", 0.0),
            "weighted_hybrid": best_eye_meta.get("scores", {}).get("weighted_hybrid", 0.0),
            "method": best_eye_meta.get("scores", {}).get("method"),
            "periocular_centered": best_eye_meta.get("scores", {}).get("periocular_cent"),
            "periocular_centered_required": THRESHOLDS['periocular_centered'],
            "iris_cnn_required": THRESHOLDS['cnn_raw_with_periocular'],
            "legacy_templates_rejected": len(legacy_templates),
            "frames": len(frame_scores),
            "frame_scores": frame_scores
        },
        "liveness": {
            "reason": liveness_check.get('reason', 'Mắt người thật (Phản xạ giác mạc tự nhiên)'),
            "time_ms": liveness_time,
            "is_valid": True,
            "spoof_type": liveness_check.get('spoof_type', 'GENUINE')
        }
    }

    display_confidence = round(min(99.8, best_score * 100), 1)
    if best_score >= active_threshold(rules) and not legacy_templates:
        deny_text = "CHẶN TRUY CẬP: Chưa đủ điều kiện nhận diện. Nhìn thẳng, giữ yên và quét lại."
    elif claimed:
        deny_text = "CHẶN TRUY CẬP: Mống mắt không khớp với mã nhân viên đã nhập."
    else:
        deny_text = "CHẶN TRUY CẬP: Không khớp với nhân viên nào đã đăng ký."
    legacy_note = (f" Có {len(legacy_templates)} mẫu cũ (thiếu vùng quanh mắt hoặc của mô hình trước)"
                   " không được dùng để mở cửa: nhân viên cần đăng ký lại.") if legacy_templates else ""

    contract = {
        "mode": "1:1" if claimed else "1:N",
        "threshold": active_threshold(rules),
        "model_version": config.MODEL_VERSION,
        "latency_ms": round((time.time() - t_request) * 1000, 2),
    }
    pipeline_data["latency_ms"] = contract["latency_ms"]
    pipeline_data["model_version"] = config.MODEL_VERSION
    pipeline_data["mode"] = contract["mode"]
    if best_match_id:
        return JSONResponse({
            **contract,
            "match": True,
            "status_code": "REGISTERED_MATCH",
            "user_id": best_match_id,
            "confidence": display_confidence,
            "door_status": "UNLOCKED",
            "message": f"Truy cập hợp lệ. Cửa đã mở cho nhân viên ID: {best_match_id}",
            "pipeline_details": pipeline_data
        })
    else:
        return JSONResponse({
            **contract,
            "match": False,
            "user_id": None,
            "status_code": "UNKNOWN_PERSON",
            "confidence": 0.0,
            "door_status": "LOCKED",
            "message": deny_text + legacy_note,
            "pipeline_details": pipeline_data
        })

@app.post('/api/calibration/scores')
def calibration_scores(file: UploadFile = File(...), liveness_proof: str = Form('')):
    contents = file.file.read(8 * 1024 * 1024 + 1)
    ok, burst = liveness.take(liveness_proof, contents) if liveness_proof else (False, [])
    if not contents or not ok:
        return JSONResponse({'success': False, 'status_code': 'LIVENESS_REQUIRED',
                             'message': 'Thiếu hoặc hết hạn bằng chứng kiểm tra người thật. Quét lại bằng camera.'},
                            status_code=400)
    by_employee = {}
    for uid, stored in load_db().items():
        by_employee.setdefault(uid.split('_T', 1)[0], []).append(stored)
    frames = []
    for raw in [contents] + list(burst):
        best = {}
        for features in probe_features(raw):
            for employee, templates in by_employee.items():
                for stored in templates:
                    for method, value in method_scores(features, stored).items():
                        if value is None:
                            continue
                        slot = best.setdefault(employee, {})
                        slot[method] = max(slot.get(method, -1.0), value)
        frames.append(best)
    seen = [f for f in frames if f]
    return {'success': bool(seen), 'frames': frames, 'frames_with_eyes': len(seen),
            'model_version': config.MODEL_VERSION, 'decision': THRESHOLDS.get('decision'),
            'message': 'Đã chấm điểm.' if seen else 'Không thấy mắt trong khung nào. Thử lại.'}


@app.get("/api/stats")
def get_stats(action: str = "stats"):
    if action == "recent_logs":
        return {
            "logs": [
                {
                    "logged_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "emp_id": 8,
                    "emp_name": "Lê Trường Giang",
                    "lab_name": "Phòng Thí Nghiệm AI & IoT",
                    "access_granted": 1,
                    "similarity_score": 0.85
                }
            ]
        }
    labels = [f"{i:02d}:00" for i in range(24)]
    granted = [4, 2, 1, 0, 0, 1, 6, 18, 32, 40, 35, 28, 30, 27, 34, 38, 36, 22, 12, 8, 7, 5, 4, 3]
    denied = [0, 0, 0, 0, 0, 0, 1, 2, 2, 1, 1, 2, 1, 2, 2, 1, 1, 1, 0, 0, 0, 0, 0, 0]
    return {
        "labels": labels,
        "granted": granted,
        "denied": denied
    }

@app.post("/api/security-audit")
def security_audit(data: dict):
    logs_list = data.get("logs", [])
    if not isinstance(logs_list, list) or not logs_list:
        return JSONResponse({"status": "error", "message": "Không có dữ liệu log để phân tích"}, status_code=400)
    logs_list = logs_list[:500]
    t0 = time.time()
    result = ai_assistant.analyze_security_logs(logs_list)
    return JSONResponse({
        "status": "success",
        "source": result['source'],
        "model": result.get('model'),
        "report": result['report'],
        "ai_report": result['text'],
        "warning": result.get('error'),
        "records": len(logs_list),
        "latency_ms": round((time.time() - t0) * 1000, 2),
    })

app.include_router(demo_test.build_router(segmenter, normalizer, normalizer_raw, DETECTION_LOCK,
                                          annotate_segmentation, matcher_for, active_threshold))

app.include_router(face_iris.build_router(globals()))

if __name__ == "__main__":
    print("="*50)
    print(" KHỞI ĐỘNG FASTAPI BACKEND SERVER V2.0 (ROBUST BIOMETRIC ENGINE)")
    print("="*50)
    uvicorn.run(app, host="127.0.0.1", port=8000, reload=False)
