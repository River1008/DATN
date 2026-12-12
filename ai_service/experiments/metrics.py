import numpy as np
from sklearn.metrics import roc_curve, auc

from core import config


def _l2rows(m):
    m = np.asarray(m, dtype=np.float32)
    n = np.linalg.norm(m, axis=1, keepdims=True)
    n[n == 0] = 1
    return m / n


def cosine_matrices(a, b=None):
    b = a if b is None else b
    raw = _l2rows(a) @ _l2rows(b).T
    ca = np.asarray(a, np.float32) - np.asarray(a, np.float32).mean(axis=1, keepdims=True)
    cb = np.asarray(b, np.float32) - np.asarray(b, np.float32).mean(axis=1, keepdims=True)
    cent = _l2rows(ca) @ _l2rows(cb).T
    return raw, cent


def rotation_cosine(rotations, base):
    best_raw, best_cent = None, None
    for k in range(rotations.shape[1]):
        raw, cent = cosine_matrices(rotations[:, k, :], base)
        if best_raw is None:
            best_raw, best_cent = raw, cent
        else:
            better = raw > best_raw
            best_raw = np.where(better, raw, best_raw)
            best_cent = np.where(better, cent, best_cent)
    return best_raw, best_cent


def combine(raw, cent):
    return 0.6 * raw + 0.4 * cent


def iriscode_matrix(codes, masks, shifts=config.IRISCODE_SHIFTS, chunk=128):
    n = len(codes)
    A = np.stack([c.reshape(-1) for c in codes]).astype(np.float32)
    M = np.stack([m.reshape(-1) for m in masks]).astype(np.float32)
    shape = codes[0].shape
    best = np.full((n, n), np.inf, dtype=np.float32)
    MA = M * A
    for shift in shifts:
        codes_s = np.roll(A.reshape((n,) + shape), shift, axis=3).reshape(n, -1)
        masks_s = np.roll(M.reshape((n,) + shape), shift, axis=3).reshape(n, -1)
        MB = masks_s * codes_s
        for start in range(0, n, chunk):
            sl = slice(start, start + chunk)
            valid = M[sl] @ masks_s.T
            diff = MA[sl] @ masks_s.T + M[sl] @ MB.T - 2 * (MA[sl] @ MB.T)
            hd = np.where(valid >= 0.2 * A.shape[1], diff / np.maximum(valid, 1), 1.0)
            best[sl] = np.minimum(best[sl], hd)
    return 1.0 - best


def pair_scores(matrix, labels):
    labels = np.asarray(labels)
    iu = np.triu_indices(len(labels), k=1)
    same = labels[iu[0]] == labels[iu[1]]
    scores = np.asarray(matrix)[iu]
    return scores[same], scores[~same]


def d_prime(genuine, impostor):
    return float(abs(np.mean(genuine) - np.mean(impostor)) /
                 np.sqrt((np.var(genuine) + np.var(impostor)) / 2 + 1e-12))


def verification_metrics(genuine, impostor, far_targets=(0.01, 0.001)):
    y = np.concatenate([np.ones(len(genuine)), np.zeros(len(impostor))])
    s = np.concatenate([genuine, impostor])
    fpr, tpr, thr = roc_curve(y, s)
    fnr = 1 - tpr
    i = int(np.nanargmin(np.abs(fnr - fpr)))
    out = {
        'genuine_pairs': int(len(genuine)), 'impostor_pairs': int(len(impostor)),
        'EER': float((fpr[i] + fnr[i]) / 2), 'EER_threshold': float(thr[i]),
        'AUC': float(auc(fpr, tpr)), 'd_prime': d_prime(genuine, impostor),
        'genuine_mean': float(np.mean(genuine)), 'impostor_mean': float(np.mean(impostor)),
    }
    for target in far_targets:
        ok = np.where(fpr <= target)[0]
        j = ok[-1] if len(ok) else 0
        out[f'FRR@FAR={target:g}'] = float(fnr[j])
        out[f'threshold@FAR={target:g}'] = float(thr[j])
    return out, (fpr, fnr, thr)


def rates_at(genuine, impostor, threshold):
    return {'threshold': float(threshold),
            'FAR': float(np.mean(np.asarray(impostor) >= threshold)) if len(impostor) else 0.0,
            'FRR': float(np.mean(np.asarray(genuine) < threshold)) if len(genuine) else 0.0}


def decision_rates(decision_matrix, labels):
    accepted_genuine, accepted_impostor = pair_scores(decision_matrix.astype(float), labels)
    return {'FAR': float(np.mean(accepted_impostor)) if len(accepted_impostor) else 0.0,
            'FRR': float(1 - np.mean(accepted_genuine)) if len(accepted_genuine) else 0.0}


def rank1(matrix, labels):
    labels = np.asarray(labels)
    gallery = {}
    for idx, lab in enumerate(labels):
        gallery.setdefault(lab, idx)
    g_idx = np.array(list(gallery.values()))
    g_lab = labels[g_idx]
    gallery_set = set(g_idx.tolist())
    probes = [i for i in range(len(labels)) if i not in gallery_set]
    if not probes:
        return float('nan')
    scores = np.asarray(matrix)[probes][:, g_idx]
    predicted = g_lab[np.argmax(scores, axis=1)]
    return float(np.mean(predicted == labels[probes]))
