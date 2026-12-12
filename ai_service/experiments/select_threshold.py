import argparse
import datetime
import json
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import config, model_registry
from experiments import metrics, scores
from experiments.dataset import Sample, split_by_subject


def subset(data, keep_paths):
    idx = [i for i, p in enumerate(data['ok_paths']) if p in keep_paths]
    return [data['records'][i] for i in idx], np.array([data['labels'][i] for i in idx])


def pick_threshold(genuine, impostor, criterion, far_target):
    result, (fpr, fnr, thr) = metrics.verification_metrics(genuine, impostor, far_targets=(far_target,))
    if criterion == 'eer':
        return result['EER_threshold'], result
    return result[f'threshold@FAR={far_target:g}'], result


def rule_matrix(kind, matrices, components, t):
    if kind == 'iris_only':
        return matrices['A1r_cnn_iris_rotation'][1] >= t['cnn_only']
    return scores.system_decision(matrices['A4_fused'][1], components, t)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--features', required=True, help='features.pkl do evaluate.py tạo ra')
    ap.add_argument('--criterion', choices=['eer', 'far'], default='far')
    ap.add_argument('--far-target', type=float, default=0.001)
    ap.add_argument('--decision', choices=['auto', 'fused', 'iris_only'], default='auto')
    ap.add_argument('--val-fraction', type=float, default=0.5)
    ap.add_argument('--seed', type=int, default=7)
    ap.add_argument('--write', action='store_true', help='Ghi file ngưỡng')
    ap.add_argument('--save', default=None, help='Nơi ghi (mặc định ai_service/thresholds.json)')
    ap.add_argument('--out', default=None, help='Thư mục ghi threshold_report.md (mặc định cạnh features.pkl)')
    args = ap.parse_args()

    with open(args.features, 'rb') as f:
        data = pickle.load(f)
    samples = [Sample(p, l, s) for p, l, s in zip(data['ok_paths'], data['labels'], data['subjects'])]
    val_s, test_s = split_by_subject(samples, (args.val_fraction, 1 - args.val_fraction), seed=args.seed)
    val_records, val_labels = subset(data, {s.path for s in val_s})
    test_records, test_labels = subset(data, {s.path for s in test_s})
    if len(set(val_labels)) < 2 or len(set(test_labels)) < 2:
        raise SystemExit('Mỗi tập cần ít nhất 2 danh tính. Dùng bộ dữ liệu lớn hơn.')

    val_m, val_c = scores.build_score_matrices(val_records)
    sweep = {k: v for k, v in val_m.items() if k.startswith('A8_fused_w')}
    eers = {k: metrics.verification_metrics(*metrics.pair_scores(m, val_labels))[0]['EER'] for k, (_, m) in sweep.items()}
    best_key = min(eers, key=eers.get)
    weight = int(best_key.rsplit('w', 1)[1]) / 100.0

    val_m, val_c = scores.build_score_matrices(val_records, fusion_weight=weight)
    fused_t, val_result = pick_threshold(*metrics.pair_scores(val_m['A4_fused'][1], val_labels),
                                         args.criterion, args.far_target)
    cnn_t, val_cnn_result = pick_threshold(*metrics.pair_scores(val_m['A1r_cnn_iris_rotation'][1], val_labels),
                                           args.criterion, args.far_target)
    old = config.load_thresholds(path='__không_tồn_tại__', manifest=model_registry.baseline_manifest())
    new = dict(old, fused=round(float(fused_t), 4), cnn_only=round(float(cnn_t), 4),
               fusion_weight_periocular=weight)

    iris_val_g, iris_val_i = metrics.pair_scores(val_m['B1_iriscode'][1], val_labels)
    iris_t, iris_val_result = pick_threshold(iris_val_g, iris_val_i, args.criterion, args.far_target)

    val_a = metrics.rates_at(*metrics.pair_scores(val_m['A4_fused'][1], val_labels), fused_t)
    val_b = metrics.decision_rates(rule_matrix('fused', val_m, val_c, new), val_labels)
    keep_secondary = val_b['FAR'] < val_a['FAR'] or val_b['FRR'] <= val_a['FRR'] + 0.005
    if not keep_secondary:
        new['periocular_centered'] = -1.0
        new['cnn_raw_with_periocular'] = -1.0

    val_rules = {kind: metrics.decision_rates(rule_matrix(kind, val_m, val_c, new), val_labels)
                 for kind in ('iris_only', 'fused')}
    if args.decision != 'auto':
        decision, why = args.decision, 'chỉ định bằng --decision'
    else:
        if args.criterion == 'eer':
            cost = {'iris_only': val_cnn_result['EER'], 'fused': val_result['EER']}
            metric = 'EER'
        else:
            cost = {k: v['FRR'] for k, v in val_rules.items()}
            metric = f'FRR tại FAR ≤ {args.far_target:g}'
        decision = 'iris_only' if cost['iris_only'] <= cost['fused'] else 'fused'
        why = (f"{metric} trên validation: iris_only {100 * cost['iris_only']:.2f}% / "
               f"fused {100 * cost['fused']:.2f}%")
    new['decision'] = decision

    test_m, test_c = scores.build_score_matrices(test_records, fusion_weight=weight)
    g, i = metrics.pair_scores(test_m['A4_fused'][1], test_labels)
    rule_a = metrics.rates_at(g, i, fused_t)
    rule_b = metrics.decision_rates(rule_matrix('fused', test_m, test_c, new), test_labels)
    rule_iris = metrics.decision_rates(rule_matrix('iris_only', test_m, test_c, new), test_labels)
    chosen = rule_iris if decision == 'iris_only' else rule_b
    iris_test_g, iris_test_i = metrics.pair_scores(test_m['B1_iriscode'][1], test_labels)
    rule_iriscode = metrics.rates_at(iris_test_g, iris_test_i, iris_t)
    iris_test_eer = metrics.verification_metrics(iris_test_g, iris_test_i)[0]['EER']
    old_m, old_c = scores.build_score_matrices(test_records, fusion_weight=old['fusion_weight_periocular'])
    rule_c = metrics.decision_rates(scores.system_decision(old_m['A4_fused'][1], old_c, old), test_labels)
    test_eer = metrics.verification_metrics(*metrics.pair_scores(
        test_m['A1r_cnn_iris_rotation' if decision == 'iris_only' else 'A4_fused'][1], test_labels))[0]

    criterion = 'EER' if args.criterion == 'eer' else f'FAR ≤ {args.far_target:g}'
    model_text = f"{data.get('arch', '?')} {data.get('embedding_dim', '?')} chiều, phân vùng {data.get('segmentation', '?')}"
    new['source'] = (f"Chọn trên validation ({len(set(val_labels))} danh tính) của {args.features} [{model_text}], "
                     f"tiêu chí {criterion}, quy tắc {decision}, trọng số vùng quanh mắt {weight:.2f}, "
                     f"điều kiện phụ {'giữ' if keep_secondary else 'tắt'}; ngày {datetime.date.today().isoformat()}")
    new['binding'] = data.get('binding')
    iris_reference = {'hamming_max': round(float(1 - iris_t), 4), 'similarity_min': round(float(iris_t), 4),
                      'test_FAR': rule_iriscode['FAR'], 'test_FRR': rule_iriscode['FRR'], 'test_EER': iris_test_eer}
    new['selected_on'] = {'validation_identities': int(len(set(val_labels))),
                          'test_identities': int(len(set(test_labels))), 'criterion': criterion,
                          'far_target': args.far_target if args.criterion == 'far' else None,
                          'test_FAR': chosen['FAR'], 'test_FRR': chosen['FRR'], 'test_EER': test_eer['EER'],
                          'iriscode_reference': iris_reference}

    sweep_rows = [f'| {k.rsplit("w", 1)[1]} | {100 * v:.2f}% |' for k, v in sorted(eers.items())]
    fixed = [metrics.rates_at(g, i, t) for t in (0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9)]
    report = [
        '# Lựa chọn ngưỡng và quy tắc quyết định', '',
        f'- Mô hình sinh đặc trưng: {model_text}',
        f'- Validation: {len(val_records)} ảnh, {len(set(val_labels))} danh tính; '
        f'Test: {len(test_records)} ảnh, {len(set(test_labels))} danh tính (chia theo người, seed {args.seed})',
        f'- Tiêu chí: {criterion}. Mọi lựa chọn dưới đây dùng validation; test chỉ để báo cáo.', '',
        '## Trọng số kết hợp (validation)', '', '| Trọng số vùng quanh mắt (%) | EER validation |', '|---|---|',
        *sweep_rows, '', f'Chọn trọng số **{weight:.2f}**.', '',
        '## Ngưỡng (validation)', '',
        f'- Điểm kết hợp: **{fused_t:.4f}** (EER validation {100 * val_result["EER"]:.2f}%)',
        f'- Cosine embedding mống mắt (+ bù xoay): **{cnn_t:.4f}** (EER validation {100 * val_cnn_result["EER"]:.2f}%)',
        f"- Điều kiện phụ: {'giữ' if keep_secondary else 'tắt'} (validation: chỉ điểm kết hợp FAR "
        f"{100 * val_a['FAR']:.3f}% / FRR {100 * val_a['FRR']:.2f}%; thêm điều kiện phụ FAR "
        f"{100 * val_b['FAR']:.3f}% / FRR {100 * val_b['FRR']:.2f}%)", '',
        f'## Quy tắc quyết định: **{decision}** ({why})', '',
        '## Kết quả trên tập test (tham số đã khóa)', '', '| Quy tắc | FAR | FRR |', '|---|---|---|',
        f"| iris_only: Cosine mống mắt ≥ {cnn_t:.4f}{' (chọn)' if decision == 'iris_only' else ''} "
        f"| {100 * rule_iris['FAR']:.3f}% | {100 * rule_iris['FRR']:.2f}% |",
        f"| fused (a): chỉ điểm kết hợp ≥ {fused_t:.4f} | {100 * rule_a['FAR']:.3f}% | {100 * rule_a['FRR']:.2f}% |",
        f"| fused (b): (a) + điều kiện phụ{' (chọn)' if decision == 'fused' else ''} "
        f"| {100 * rule_b['FAR']:.3f}% | {100 * rule_b['FRR']:.2f}% |",
        f"| Ngưỡng chỉnh tay cũ ({old['fused']}/{old['periocular_centered']}/{old['cnn_raw_with_periocular']}) "
        f"| {100 * rule_c['FAR']:.3f}% | {100 * rule_c['FRR']:.2f}% |", '',
        f"EER test của điểm theo quy tắc đã chọn: {100 * test_eer['EER']:.2f}%.", '',
        '## IrisCode (Hamming) - ngưỡng tham chiếu', '',
        f"- Chọn trên validation theo {criterion}: khoảng cách Hamming ≤ **{1 - iris_t:.4f}** "
        f"(EER validation {100 * iris_val_result['EER']:.2f}%)",
        f"- Trên test (tham số đã khóa): FAR {100 * rule_iriscode['FAR']:.3f}% / FRR {100 * rule_iriscode['FRR']:.2f}%; "
        f"EER test {100 * iris_test_eer:.2f}%",
        '- **Lưu ý:** đây là kết quả thí nghiệm. Dịch vụ vận hành chưa so khớp bằng IrisCode (chỉ dùng embedding CNN, '
        'vùng quanh mắt và Gabor), nên ngưỡng này không có hiệu lực cho tới khi IrisCode được đưa vào so khớp '
        'trực tiếp (lưu mã nhị phân + mặt nạ cho mỗi mẫu).', '',
        '## FAR/FRR của điểm kết hợp trên test tại một số ngưỡng', '', '| Ngưỡng | FAR | FRR |', '|---|---|---|',
        *[f"| {r['threshold']:.2f} | {100 * r['FAR']:.3f}% | {100 * r['FRR']:.2f}% |" for r in fixed],
    ]
    out_dir = args.out or os.path.dirname(os.path.abspath(args.features))
    with open(os.path.join(out_dir, 'threshold_report.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(report) + '\n')
    print('\n'.join(report))
    if args.write:
        target = args.save or config.THRESHOLD_FILE
        with open(target, 'w', encoding='utf-8') as f:
            json.dump(new, f, ensure_ascii=False, indent=2)
        print(f'\nĐã ghi {target}. Bước tiếp: experiments/activate_model.py --thresholds {target}')


if __name__ == '__main__':
    main()
