import json
import os

PERIOCULAR_DIM = 1280
GABOR_SCALES = 4
GABOR_ORIENTATIONS = 8
GABOR_DIM = GABOR_SCALES * GABOR_ORIENTATIONS * 2

NORM_HEIGHT = 64
NORM_WIDTH = 512

IRIS_PUPIL_RATIO = 2.5

ROTATION_SHIFTS = (-8, 0, 8)
IRISCODE_SHIFTS = tuple(range(-16, 17, 2))

DEFAULT_THRESHOLDS = {
    'fused': 0.75,
    'periocular_centered': 0.70,
    'cnn_raw_with_periocular': 0.70,
    'cnn_only': 0.75,
    'cnn_centered': 0.68,
    'fusion_weight_periocular': 0.55,
    'decision': 'fused',
    'hamming_max': 0.3734,
    'source': 'Giá trị chỉnh tay trước thực nghiệm (chưa có cơ sở).',
}

from core import model_registry

try:
    ACTIVE_MODEL = model_registry.load_active(verify_hash=False)
except model_registry.ManifestError as _exc:
    print(f'[config] Manifest mô hình lỗi: {_exc}')
    ACTIVE_MODEL = model_registry.baseline_manifest()
MODEL_VERSION = ACTIVE_MODEL['model_version']
CNN_DIM = int(ACTIVE_MODEL['embedding']['dim'])

THRESHOLD_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'thresholds.json')


def _baseline_binding():
    return model_registry.binding_of(None, 'mobilenet_v2', None)


def load_thresholds(path=THRESHOLD_FILE, manifest=None):
    manifest = ACTIVE_MODEL if manifest is None else manifest
    values = dict(DEFAULT_THRESHOLDS)
    if manifest.get('source') == 'manifest':
        values.update({k: v for k, v in manifest['thresholds'].items() if k in DEFAULT_THRESHOLDS})
        return values
    if os.path.isfile(path):
        with open(path, encoding='utf-8') as stream:
            stored = json.load(stream)
        binding = stored.get('binding')
        if binding and binding != _baseline_binding():
            values['source'] = (values['source'] + ' (thresholds.json được chọn cho mô hình khác '
                                f"{binding.get('embedding_arch')}; chưa kích hoạt nên không dùng)")
            return values
        values.update({k: v for k, v in stored.items() if k in DEFAULT_THRESHOLDS})
    return values
