import base64
import json
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

CACHE_AAD = 'iris_cache'
_ROOT = Path(__file__).resolve().parents[2]


def _key_path():
    path = os.getenv('IRIS_BIOMETRIC_KEY_FILE')
    config = _ROOT / '.runtime' / 'config.json'
    if not path and config.is_file():
        path = json.loads(config.read_text(encoding='utf-8-sig')).get('BIOMETRIC_KEY_FILE')
    return Path(path) if path else _ROOT / '.runtime' / 'biometric.key'


def load_key():
    path = _key_path()
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(path, 'x', encoding='ascii') as stream:
                stream.write(base64.b64encode(os.urandom(32)).decode('ascii'))
        except FileExistsError:
            pass
    key = base64.b64decode(path.read_text(encoding='ascii').strip(), validate=True)
    if len(key) != 32:
        raise ValueError('Khoá mã hoá mẫu sinh trắc hỏng')
    return key


def seal(text, aad=CACHE_AAD):
    iv = os.urandom(12)
    sealed = AESGCM(load_key()).encrypt(iv, text.encode('utf-8'), aad.encode('utf-8'))
    cipher, tag = sealed[:-16], sealed[-16:]
    return json.dumps({'enc': 'gcm1', 'd': base64.b64encode(iv + tag + cipher).decode('ascii')},
                      separators=(',', ':'))


def open_sealed(stored, aad=CACHE_AAD):
    data = json.loads(stored)
    if not isinstance(data, dict) or data.get('enc') != 'gcm1':
        raise ValueError('Kho mẫu sinh trắc chưa được mã hoá')
    raw = base64.b64decode(data['d'], validate=True)
    try:
        plain = AESGCM(load_key()).decrypt(raw[:12], raw[28:] + raw[12:28], aad.encode('utf-8'))
    except Exception as error:
        raise ValueError('Không giải mã được kho mẫu sinh trắc (sai khoá hoặc dữ liệu bị sửa)') from error
    return plain.decode('utf-8')
