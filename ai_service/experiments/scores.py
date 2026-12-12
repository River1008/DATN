import numpy as np

from core import config
from experiments import metrics


def build_score_matrices(records, fusion_weight=0.55, fusion_weights_sweep=(0.3, 0.45, 0.55, 0.7)):
    stack = lambda key: np.stack([r[key] for r in records])
    out = {}

    cnn_raw, cnn_cent = metrics.cosine_matrices(stack('cnn'))
    rot_raw, rot_cent = metrics.rotation_cosine(stack('cnn_rotations'), stack('cnn'))
    peri_raw, peri_cent = metrics.cosine_matrices(stack('periocular'))
    gabor_raw, gabor_cent = metrics.cosine_matrices(stack('gabor'))
    cnn_score = metrics.combine(cnn_raw, cnn_cent)
    rot_score = metrics.combine(rot_raw, rot_cent)
    peri_score = metrics.combine(peri_raw, peri_cent)
    gabor_score = metrics.combine(gabor_raw, gabor_cent)

    codes = [r['iriscode'][0] for r in records]
    out['B1_iriscode'] = ('IrisCode Daugman (mặt nạ + bù xoay)',
                          metrics.iriscode_matrix(codes, [r['iriscode'][1] for r in records]))
    out['B1b_iriscode_nomask'] = ('IrisCode, không mặt nạ',
                                  metrics.iriscode_matrix([r['iriscode_nomask'][0] for r in records],
                                                          [r['iriscode_nomask'][1] for r in records]))
    out['B1c_iriscode_norotation'] = ('IrisCode, không bù xoay',
                                      metrics.iriscode_matrix(codes, [r['iriscode'][1] for r in records], shifts=(0,)))
    out['A1_cnn_iris'] = ('Chỉ CNN trên dải mống mắt', cnn_score)
    out['A1r_cnn_iris_rotation'] = ('CNN dải mống mắt + bù xoay', rot_score)
    for key, label in (('cnn_nomask', 'CNN dải mống mắt, không mặt nạ'),
                       ('cnn_noclahe', 'CNN dải mống mắt, không CLAHE'),
                       ('cnn_notopcut', 'CNN dải mống mắt, không bỏ 25% hàng đầu')):
        raw, cent = metrics.cosine_matrices(stack(key))
        out['A1_' + key.split('_', 1)[1]] = (label, metrics.combine(raw, cent))
    out['A2_periocular'] = ('Chỉ CNN vùng quanh mắt', peri_score)
    out['A3_gabor'] = (f'Chỉ Gabor {config.GABOR_DIM} chiều', gabor_score)

    fused = fusion_weight * peri_score + (1 - fusion_weight) * rot_score
    out['A4_fused'] = (f'Kết hợp vùng quanh mắt {fusion_weight:.2f} + mống mắt (đề xuất)', fused)
    out['A5_fused_gabor'] = ('Kết hợp + Gabor (trọng số 0,1)', 0.9 * fused + 0.1 * gabor_score)
    for w in fusion_weights_sweep:
        out[f'A8_fused_w{int(round(w * 100))}'] = (f'Kết hợp, trọng số vùng quanh mắt {w:.2f}',
                                                    w * peri_score + (1 - w) * rot_score)
    components = {'peri_cent': peri_cent, 'cnn_raw': rot_raw, 'cnn_cent': rot_cent}
    return out, components


def system_decision(fused, components, thresholds):
    return ((fused >= thresholds['fused'])
            & (components['peri_cent'] >= thresholds['periocular_centered'])
            & (components['cnn_raw'] >= thresholds['cnn_raw_with_periocular']))
