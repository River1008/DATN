import hashlib
import json
import os

AI_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELS_DIR = os.path.join(AI_ROOT, 'models')
MANIFEST_PATH = os.path.join(MODELS_DIR, 'active_model.json')

BASELINE_VERSION = 'iris-hybrid-mnv2-imagenet+periocular-v1'
PERIOCULAR = {'arch': 'mobilenet_v2', 'weights': 'imagenet', 'dim': 1280}
EMBEDDING_DIMS = {'mobilenet_v2': 1280, 'resnet18': 512, 'mobilenet_v3_large': 960, 'mobilenet_v3_small': 576}


class ManifestError(RuntimeError):
    pass


def sha256_file(path, chunk=1 << 20):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(chunk), b''):
            digest.update(block)
    return digest.hexdigest()


def baseline_manifest():
    return {
        'model_version': os.getenv('MODEL_VERSION', BASELINE_VERSION),
        'source': 'baseline',
        'segmentation': {'type': 'classical', 'weights': None,
                         'label': 'Hough + toán tử vi tích phân Daugman (chưa có U-Net đã huấn luyện)'},
        'embedding': {'arch': 'mobilenet_v2', 'weights': None, 'source': 'imagenet', 'dim': 1280,
                      'label': 'MobileNetV2 ImageNet (chưa tinh chỉnh)'},
        'periocular': dict(PERIOCULAR),
        'thresholds': None,
    }


def resolve(relative):
    path = os.path.normpath(os.path.join(MODELS_DIR, relative))
    if os.path.commonpath([path, MODELS_DIR]) != MODELS_DIR:
        raise ManifestError(f'File trọng số phải nằm trong {MODELS_DIR}: {relative}')
    return path


def _check_file(section, name, verify_hash):
    rel = section.get('weights')
    if not rel:
        raise ManifestError(f'Manifest thiếu {name}.weights')
    path = resolve(rel)
    if not os.path.isfile(path):
        raise ManifestError(f'Không thấy file {name}: {path}')
    if verify_hash:
        actual = sha256_file(path)
        if actual != section.get('sha256'):
            raise ManifestError(f'SHA-256 của {rel} không khớp manifest (file đã bị thay?). '
                                'Chạy lại experiments/activate_model.py.')
    return path


def load_active(path=None, verify_hash=True):
    path = path or MANIFEST_PATH
    if not os.path.isfile(path):
        return baseline_manifest()
    try:
        with open(path, encoding='utf-8') as stream:
            manifest = json.load(stream)
    except (OSError, ValueError) as exc:
        raise ManifestError(f'Không đọc được {path}: {exc}') from exc
    for key in ('model_version', 'segmentation', 'embedding', 'thresholds'):
        if key not in manifest:
            raise ManifestError(f'Manifest thiếu trường {key}')
    manifest['source'] = 'manifest'
    seg = manifest['segmentation']
    if seg.get('type') == 'unet':
        seg['path'] = _check_file(seg, 'segmentation', verify_hash)
    elif seg.get('type') != 'classical':
        raise ManifestError(f"segmentation.type không hợp lệ: {seg.get('type')}")
    emb = manifest['embedding']
    if emb.get('arch') not in EMBEDDING_DIMS:
        raise ManifestError(f"embedding.arch không hỗ trợ: {emb.get('arch')}")
    if int(emb.get('dim', 0)) != EMBEDDING_DIMS[emb['arch']]:
        raise ManifestError(f"embedding.dim {emb.get('dim')} không khớp {emb['arch']} ({EMBEDDING_DIMS[emb['arch']]})")
    if emb.get('weights'):
        emb['path'] = _check_file(emb, 'embedding', verify_hash)
    elif emb.get('source') != 'imagenet':
        raise ManifestError('embedding không có file trọng số thì phải là ImageNet')
    manifest.setdefault('periocular', dict(PERIOCULAR))
    if not isinstance(manifest['thresholds'], dict) or 'decision' not in manifest['thresholds']:
        raise ManifestError('Manifest phải có thresholds (kèm decision) chọn trên validation')
    return manifest


def binding_of(segmentation_sha, embedding_arch, embedding_sha):
    return {'segmentation_sha256': segmentation_sha, 'embedding_arch': embedding_arch,
            'embedding_sha256': embedding_sha}


def manifest_binding(manifest):
    seg, emb = manifest['segmentation'], manifest['embedding']
    return binding_of(seg.get('sha256') if seg.get('type') == 'unet' else None,
                      emb['arch'], emb.get('sha256') if emb.get('weights') else None)


def write_manifest(manifest, path=None):
    path = path or MANIFEST_PATH
    clean = json.loads(json.dumps(manifest, ensure_ascii=False, default=str))
    for section in ('segmentation', 'embedding'):
        clean.get(section, {}).pop('path', None)
    clean.pop('source', None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        os.replace(path, path.replace('.json', '.prev.json'))
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as stream:
        json.dump(clean, stream, ensure_ascii=False, indent=2)
    os.replace(tmp, path)
    return path
