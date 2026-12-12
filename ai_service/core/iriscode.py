import numpy as np

from core import config


def _log_gabor_1d(width, wavelength, sigma_on_f=0.5):
    freqs = np.fft.fftfreq(width)
    f0 = 1.0 / wavelength
    response = np.zeros(width)
    positive = freqs > 0
    response[positive] = np.exp(-(np.log(freqs[positive] / f0) ** 2) / (2 * np.log(sigma_on_f) ** 2))
    return response


def encode(strip, mask=None, wavelengths=(18, 36), rows_step=2):
    strip = np.asarray(strip, dtype=np.float64)
    rows = strip[::rows_step]
    width = rows.shape[1]
    codes = []
    for wavelength in wavelengths:
        filt = _log_gabor_1d(width, wavelength)
        response = np.fft.ifft(np.fft.fft(rows - rows.mean(axis=1, keepdims=True), axis=1) * filt, axis=1)
        codes.append(np.stack([response.real > 0, response.imag > 0], axis=-1))
        valid_energy = np.abs(response) > 1e-6
        codes[-1] = (codes[-1], valid_energy)
    code = np.stack([c for c, _ in codes])
    valid = np.stack([np.repeat(v[..., None], 2, axis=-1) for _, v in codes])
    if mask is not None:
        m = (np.asarray(mask)[::rows_step] > 0)
        valid &= m[None, :, :, None]
    return code, valid


def hamming(code_a, mask_a, code_b, mask_b, shifts=config.IRISCODE_SHIFTS):
    best = 1.0
    for shift in shifts:
        cb = np.roll(code_b, shift, axis=2)
        mb = np.roll(mask_b, shift, axis=2)
        valid = mask_a & mb
        n = int(valid.sum())
        if n < 0.2 * valid.size:
            continue
        hd = float(np.logical_xor(code_a, cb)[valid].sum()) / n
        best = min(best, hd)
    return best


def similarity(template_a, template_b, shifts=config.IRISCODE_SHIFTS):
    code_a, mask_a = template_a
    code_b, mask_b = template_b
    return 1.0 - hamming(code_a, mask_a, code_b, mask_b, shifts)


CODE_SHAPE = (2, 32, config.NORM_WIDTH, 2)
_PACKED_HALF = int(np.prod(CODE_SHAPE)) // 8
PACKED_LEN = 2 * _PACKED_HALF


def pack(code, valid):
    return np.concatenate([np.packbits(np.asarray(code, bool).ravel()),
                           np.packbits(np.asarray(valid, bool).ravel())]).astype(np.uint8)


def unpack(packed):
    arr = np.asarray(packed).astype(np.uint8).ravel()
    if arr.size != PACKED_LEN:
        return None
    n = int(np.prod(CODE_SHAPE))
    code = np.unpackbits(arr[:_PACKED_HALF])[:n].astype(bool).reshape(CODE_SHAPE)
    valid = np.unpackbits(arr[_PACKED_HALF:])[:n].astype(bool).reshape(CODE_SHAPE)
    return code, valid


def hamming_packed(packed_a, packed_b):
    a, b = unpack(packed_a), unpack(packed_b)
    if a is None or b is None:
        return None
    return hamming(a[0], a[1], b[0], b[1])
