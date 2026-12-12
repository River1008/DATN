import numpy as np

from core import config


def cosine_pair(v1, v2):
    if v1 is None or v2 is None:
        return 0.0, 0.0
    a1 = np.asarray(v1, dtype=np.float32).flatten()
    a2 = np.asarray(v2, dtype=np.float32).flatten()
    if len(a1) != len(a2) or len(a1) == 0:
        return 0.0, 0.0
    n1, n2 = np.linalg.norm(a1), np.linalg.norm(a2)
    raw = float(np.dot(a1, a2) / (n1 * n2)) if n1 > 0 and n2 > 0 else 0.0
    c1, c2 = a1 - a1.mean(), a2 - a2.mean()
    nc1, nc2 = np.linalg.norm(c1), np.linalg.norm(c2)
    cent = float(np.dot(c1, c2) / (nc1 * nc2)) if nc1 > 0 and nc2 > 0 else 0.0
    return raw, cent


def _split_legacy(features):
    if isinstance(features, dict):
        return {
            'cnn': features.get('cnn'),
            'cnn_rotations': features.get('cnn_rotations'),
            'periocular': features.get('periocular'),
            'gabor': features.get('gabor'),
            'iriscode': features.get('iriscode'),
        }
    arr = np.asarray(features, dtype=np.float32)
    dim = config.CNN_DIM
    if len(arr) >= 2 * dim:
        return {'periocular': arr[:dim], 'cnn': arr[dim:2 * dim],
                'gabor': arr[2 * dim:] if len(arr) > 2 * dim else None, 'cnn_rotations': None}
    if len(arr) >= dim:
        return {'periocular': None, 'cnn': arr[:dim],
                'gabor': arr[dim:] if len(arr) > dim else None, 'cnn_rotations': None}
    return {'periocular': None, 'cnn': arr, 'gabor': None, 'cnn_rotations': None}


def _present(value):
    return value is not None and np.asarray(value).size > 0


def component_scores(probe, gallery):
    p, g = _split_legacy(probe), _split_legacy(gallery)
    candidates = p['cnn_rotations'] if _present(p.get('cnn_rotations')) else [p['cnn']]
    best = max((cosine_pair(c, g['cnn']) for c in candidates), key=lambda pair: pair[0])
    scores = {'cnn_raw': best[0], 'cnn_cent': best[1]}
    if _present(p['periocular']) and _present(g['periocular']):
        scores['peri_raw'], scores['peri_cent'] = cosine_pair(p['periocular'], g['periocular'])
    if _present(p['gabor']) and _present(g['gabor']):
        scores['gabor_raw'], scores['gabor_cent'] = cosine_pair(p['gabor'], g['gabor'])
    return scores
