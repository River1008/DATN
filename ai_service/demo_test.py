import base64
import json
import os
import time

import cv2
import numpy as np
from fastapi import APIRouter, Form
from fastapi.responses import JSONResponse

from core import config, iriscode
from core.noise_mask import eye_noise_mask
from core.scoring import component_scores
from experiments.pipeline import to_eye_crop

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'demo_data')


def _jpg(image):
    ok, buf = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 90])
    return 'data:image/jpeg;base64,' + base64.b64encode(buf).decode('ascii')


def _error(status, message):
    return JSONResponse({'status': 'error', 'message': message}, status_code=status)


def build_router(segmenter, normalizer, normalizer_raw, lock, annotate, matcher_for, threshold):
    router = APIRouter(prefix='/api/demo')

    def load():
        path = os.path.join(DATA, 'people.json')
        if not os.path.isfile(path):
            return None
        with open(path, encoding='utf-8') as stream:
            return json.load(stream)

    @router.get('/people')
    def people():
        data = load()
        if data is None:
            return _error(404, 'Chưa tạo dữ liệu mẫu. Chạy: python experiments/make_demo.py')
        return {'status': 'success', 'totals': data['totals'],
                'people': [{k: p[k] for k in ('no', 'code', 'name', 'templates', 'thumbs')} for p in data['people']]}

    @router.post('/verify')
    def verify(code: int = Form(...), no: int = Form(...), eye: str = Form(...), method: str = Form('cnn')):
        if method not in ('cnn', 'iriscode'):
            return _error(400, 'Cách chấm không hợp lệ.')
        extractor = matcher_for(method)
        limit = threshold(extractor.thresholds)
        data = load()
        if data is None:
            return _error(404, 'Chưa tạo dữ liệu mẫu.')
        if data['model_version'] != config.MODEL_VERSION:
            return _error(409, 'Mẫu được tạo bằng mô hình khác. Chạy lại experiments/make_demo.py.')
        by_code = {p['code']: p for p in data['people']}
        by_no = {p['no']: p for p in data['people']}
        claimed, picked = by_code.get(code), by_no.get(no)
        if claimed is None or picked is None or eye not in ('E1', 'E2'):
            return _error(400, 'Mã nhân viên hoặc ảnh chọn không hợp lệ.')

        image = cv2.imdecode(np.fromfile(os.path.join(DATA, 'probes', f'{no:02d}_{eye}.jpg'), np.uint8),
                             cv2.IMREAD_COLOR)
        steps, clock = {}, time.perf_counter()

        def lap(name):
            nonlocal clock
            now = time.perf_counter()
            steps[name] = round(1000 * (now - clock), 1)
            clock = now

        crop_color, _ = to_eye_crop(image)
        crop = segmenter.clahe.apply(cv2.cvtColor(crop_color, cv2.COLOR_BGR2GRAY))
        with lock:
            found = segmenter.segment_single_hd(crop, (0, 0, 256, 256))
            info = dict(segmenter.last_segment_info)
        if found is None:
            return _error(422, 'Không tách được đồng tử và mống mắt trên ảnh này.')
        pupil = tuple(int(v) for v in found[0])
        iris = tuple(int(v) for v in found[1])
        lap('segmentation')

        strip = normalizer.normalize(crop, pupil, iris)
        lap('normalization')
        noise, mask_info = eye_noise_mask(crop, pupil, iris, info)
        strip_mask = normalizer.normalize_mask(noise, pupil, iris)
        lap('mask')

        rotations = extractor.extract_cnn_rotations(strip, strip_mask, config.ROTATION_SHIFTS)
        cnn = rotations[list(config.ROTATION_SHIFTS).index(0)]
        probe = {'cnn': cnn, 'cnn_rotations': np.stack(rotations),
                 'periocular': extractor.extract_periocular_features(crop),
                 'gabor': extractor.extract_gabor_features(extractor.apply_mask(strip, strip_mask))}
        code_bits, valid = iriscode.encode(normalizer_raw.normalize(crop, pupil, iris), strip_mask)
        probe['iriscode'] = iriscode.pack(code_bits, valid)
        lap('features')

        rows, matched = [], False
        with np.load(os.path.join(DATA, 'gallery.npz')) as gallery:
            for i in range(claimed['templates']):
                template = {k: gallery[f"{claimed['no']}_{i}_{k}"] for k in ('cnn', 'periocular', 'gabor', 'iriscode')}
                ok, score, detail = extractor.match(probe, template)
                parts = component_scores(probe, template)
                matched = matched or bool(ok)
                rows.append({'template': i + 1, 'eye': 'Mắt 1' if i < claimed['templates'] // 2 else 'Mắt 2',
                             'cosine': round(float(parts['cnn_raw']), 4),
                             'centered': round(float(parts['cnn_cent']), 4),
                             'hamming': None if detail.get('hamming') is None else round(float(detail['hamming']), 4),
                             'score': round(float(score), 4), 'passed': bool(ok)})
        lap('matching')

        vector = np.asarray(cnn, dtype=float)
        return {
            'status': 'success',
            'claimed': {'code': claimed['code'], 'name': claimed['name']},
            'picked': {'no': picked['no'], 'name': picked['name'], 'eye': 'Mắt 1' if eye == 'E1' else 'Mắt 2'},
            'same_person': claimed['no'] == picked['no'],
            'granted': matched,
            'score': max(r['score'] for r in rows),
            'threshold': limit,
            'method': method,
            'templates': rows,
            'timing_ms': steps,
            'pupil': pupil, 'iris': iris,
            'segmentation_method': info.get('iris_method'),
            'valid_fraction': round(float(mask_info['valid_fraction']), 4),
            'feature': {'dim': int(vector.size), 'norm': round(float(np.linalg.norm(vector)), 4),
                        'sample': [round(float(v), 4) for v in vector[:12]]},
            'images': {'input': _jpg(image), 'segmentation': annotate(crop, pupil, iris),
                       'strip': _jpg(strip), 'mask': _jpg(strip_mask)},
        }

    return router
