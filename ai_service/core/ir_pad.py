import json
import os

import cv2
import numpy as np

FEATURES = ('mean', 'std', 'sat_frac', 'lap_var', 'hf_ratio', 'eye_std', 'chroma')
MIN_BONA_FIDE = 30
MIN_PER_ATTACK = 20
DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'models', 'ir_pad.json')


def is_nir_frame(frame):
    if frame is None or getattr(frame, 'ndim', 0) < 2:
        return False
    if frame.ndim == 2:
        return True
    if frame.ndim != 3 or frame.shape[2] < 3:
        return False
    b, g, r = (frame[..., i].astype(np.int16) for i in range(3))
    return float((np.abs(r - g) + np.abs(g - b)).mean()) < 0.15


def _to_gray(image):
    if image.ndim == 2:
        return image, 0.0
    b, g, r = (image[..., i].astype(np.float32) for i in range(3))
    chroma = float((np.abs(r - g) + np.abs(g - b)).mean())
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), chroma


def extract(image, face_box=None):
    gray, chroma = _to_gray(image)
    if face_box is not None:
        x, y, w, h = (int(v) for v in face_box)
        x, y = max(0, x), max(0, y)
        face = gray[y:y + h, x:x + w]
        if face.size == 0:
            face = gray
    else:
        face = gray
    face = cv2.resize(face, (192, 192), interpolation=cv2.INTER_AREA)
    f = face.astype(np.float32)
    spec = np.abs(np.fft.fftshift(np.fft.fft2(f - f.mean())))
    yy, xx = np.ogrid[:192, :192]
    radius = np.hypot(yy - 96, xx - 96) / 96.0
    total = float(spec.sum()) + 1e-6
    eye_band = f[int(192 * .25):int(192 * .5), :]
    return {
        'mean': float(f.mean()),
        'std': float(f.std()),
        'sat_frac': float((face >= 250).mean()),
        'lap_var': float(cv2.Laplacian(face, cv2.CV_32F).var()),
        'hf_ratio': float(spec[radius > .5].sum() / total),
        'eye_std': float(eye_band.std()),
        'chroma': chroma,
    }


def load(path=DEFAULT_PATH):
    try:
        with open(path, 'r', encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def calibrated(profile):
    if not profile or not profile.get('bounds'):
        return False
    counts = profile.get('counts', {})
    attacks = counts.get('attacks', {})
    return (counts.get('bona_fide', 0) >= MIN_BONA_FIDE and bool(attacks)
            and all(n >= MIN_PER_ATTACK for n in attacks.values()))


def decide(features, profile):
    if not calibrated(profile):
        return 'uncalibrated', 'Chưa hiệu chuẩn chống giả IR (thiếu mẫu).'
    out = [name for name, (lo, hi) in profile['bounds'].items()
           if name in features and not (lo <= features[name] <= hi)]
    if out:
        return 'spoof', 'Ngoài dải người thật: ' + ', '.join(sorted(out))
    return 'live', 'Trong dải người thật'
