import argparse
import datetime
import json
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

METHODS = ('iriscode', 'cnn', 'periocular')
MIN_GENUINE, MIN_IMPOSTOR = 30, 60
FUSION_WEIGHTS = tuple(round(w, 2) for w in np.arange(0.1, 1.0, 0.1))


def load_rows(path):
    rows = []
    with open(path, encoding='utf-8') as stream:
        for line in stream:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def capture_scores(rows):
    out = []
    for row in rows:
        per_emp = {}
        for frame in row.get('frames') or []:
            for emp, scores in (frame or {}).items():
                slot = per_emp.setdefault(emp, {m: [] for m in METHODS})
                for method in METHODS:
                    if scores.get(method) is not None:
                        slot[method].append(float(scores[method]))
        for emp, slot in per_emp.items():
            item = {'genuine': emp == row.get('standing'), 'emp': emp, 'standing': row.get('standing')}
            for method in METHODS:
                item[method] = float(np.mean(slot[method])) if slot[method] else None
            out.append(item)
    return out


def split(items, key):
    genuine = np.array([i[key] for i in items if i['genuine'] and i[key] is not None])
    impostor = np.array([i[key] for i in items if not i['genuine'] and i[key] is not None])
    return genuine, impostor


def fused_items(items, weight):
    out = []
    for i in items:
        if i['cnn'] is None or i['periocular'] is None:
            continue
        out.append(dict(i, fused=weight * i['periocular'] + (1 - weight) * i['cnn']))
    return out


def rates(genuine, impostor, threshold):
    far = float(np.mean(impostor >= threshold)) if len(impostor) else float('nan')
    frr = float(np.mean(genuine < threshold)) if len(genuine) else float('nan')
    return far, frr


def evaluate(genuine, impostor):
    if len(genuine) < 2 or len(impostor) < 2:
        return None
    grid = np.unique(np.concatenate([genuine, impostor]))
    best = None
    for t in grid:
        far, frr = rates(genuine, impostor, t)
        gap = abs(far - frr)
        if best is None or gap < best[0]:
            best = (gap, t, far, frr)
    _, t_eer, far, frr = best
    pooled = np.sqrt((genuine.var() + impostor.var()) / 2) or 1e-9
    zero_far_t = float(impostor.max()) + 0.005
    return {'eer': (far + frr) / 2, 'eer_threshold': float(t_eer),
            'dprime': float((genuine.mean() - impostor.mean()) / pooled),
            'genuine_mean': float(genuine.mean()), 'impostor_mean': float(impostor.mean()),
            'impostor_max': float(impostor.max()), 'zero_far_threshold': zero_far_t,
            'frr_at_zero_far': rates(genuine, impostor, zero_far_t)[1],
            'n_genuine': int(len(genuine)), 'n_impostor': int(len(impostor))}


def analyse(items):
    results = []
    for method in METHODS:
        g, i = split(items, method)
        info = evaluate(g, i)
        if info:
            results.append(dict(info, method=method, label=method))
    best_fused = None
    for w in FUSION_WEIGHTS:
        fi = fused_items(items, w)
        g, i = split(fi, 'fused')
        info = evaluate(g, i)
        if info and (best_fused is None or info['eer'] < best_fused['eer']):
            best_fused = dict(info, method='fused', weight=w, label=f'fused (quanh mắt {w:.0%} + CNN)')
    if best_fused:
        results.append(best_fused)
    results.sort(key=lambda r: (r['eer'], -r['dprime']))
    return results


def threshold_for(result):
    return round(max(result['zero_far_threshold'], result['eer_threshold']), 4)


def thresholds_payload(result, current, stats):
    t = dict(current)
    value = threshold_for(result)
    if result['method'] == 'iriscode':
        t.update(decision='iriscode', hamming_max=round(1.0 - value, 4))
    elif result['method'] == 'cnn':
        t.update(decision='iris_only', cnn_only=value)
    elif result['method'] == 'periocular':
        t.update(decision='fused', fused=value, fusion_weight_periocular=1.0,
                 periocular_centered=0.0, cnn_raw_with_periocular=0.0)
    else:
        t.update(decision='fused', fused=value, fusion_weight_periocular=result['weight'],
                 periocular_centered=0.0, cnn_raw_with_periocular=0.0)
    t['source'] = (f"Hiệu chỉnh bằng webcam thật ({datetime.date.today().isoformat()}): {result['label']}, "
                   f"{result['n_genuine']} lần quét đúng người, {result['n_impostor']} cặp người lạ; EER {result['eer']:.1%}, "
                   f"FRR {result['frr_at_zero_far']:.1%} tại ngưỡng không nhận nhầm ai; giới hạn trên FAR 95% ~ "
                   f"{min(1.0, 3 / max(1, result['n_impostor'])):.1%}; ngưỡng {value}")
    t['selected_on'] = stats
    return t


def report(results, items):
    lines = ['| Phương pháp | EER | d\' | Người thật TB | Người lạ TB | Người lạ cao nhất | FRR tại FAR=0 | Ngưỡng khuyến nghị |',
             '|---|---|---|---|---|---|---|---|']
    for r in results:
        lines.append(f"| {r['label']} | {r['eer']:.1%} | {r['dprime']:.2f} | {r['genuine_mean']:.3f} | {r['impostor_mean']:.3f} | "
                     f"{r['impostor_max']:.3f} | {r['frr_at_zero_far']:.1%} | {threshold_for(r)} |")
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    root = os.path.dirname(ROOT)
    ap.add_argument('--data', default=os.path.join(root, '.runtime', 'calibration.jsonl'))
    ap.add_argument('--manifest', default=os.path.join(ROOT, 'models', 'active_model.json'))
    ap.add_argument('--method', choices=METHODS + ('fused',), help='Ép dùng một phương pháp thay vì chọn EER thấp nhất')
    ap.add_argument('--apply', action='store_true', help='Ghi ngưỡng vào models/active_model.json (có bản sao active_model.prev.json)')
    ap.add_argument('--force', action='store_true', help='Cho phép ghi dù dữ liệu chưa đủ (không khuyến nghị)')
    args = ap.parse_args()

    rows = load_rows(args.data)
    items = capture_scores(rows)
    n_g = sum(1 for i in items if i['genuine'])
    n_i = len(items) - n_g
    people = sorted({r.get('standing') for r in rows})
    print(f'{len(rows)} lần quét, {len(people)} người đứng trước camera ({", ".join(map(str, people))}); '
          f'{n_g} điểm đúng người, {n_i} điểm người lạ.')
    results = analyse(items)
    if not results:
        raise SystemExit('Chưa có đủ dữ liệu để so sánh. Quét thêm bằng trang Hiệu chỉnh.')
    print(report(results, items))
    enough = n_g >= MIN_GENUINE and n_i >= MIN_IMPOSTOR
    if not enough:
        print(f'\n⚠ DỮ LIỆU CHƯA ĐỦ (cần ≥ {MIN_GENUINE} điểm đúng người và ≥ {MIN_IMPOSTOR} điểm người lạ): kết quả '
              'chỉ để tham khảo, KHÔNG nên áp dụng.')
    chosen = next((r for r in results if r['method'] == args.method), None) if args.method else results[0]
    if chosen is None:
        raise SystemExit(f'Không có dữ liệu cho phương pháp {args.method}.')
    print(f"\nPhương pháp được chọn: {chosen['label']}  | ngưỡng {threshold_for(chosen)}")
    print(f"Độ tin cậy: {chosen['n_impostor']} cặp người lạ -> giới hạn trên FAR 95% ~ {min(1.0, 3 / max(1, chosen['n_impostor'])):.2%} "
          '(thêm dữ liệu để thu hẹp).')
    if not args.apply:
        print('\nChưa ghi gì. Thêm --apply để áp dụng.')
        return
    if not enough and not args.force:
        raise SystemExit('Từ chối áp dụng: dữ liệu chưa đủ. Quét thêm hoặc dùng --force (không khuyến nghị).')
    with open(args.manifest, encoding='utf-8') as stream:
        manifest = json.load(stream)
    stats = {'captures': len(rows), 'people': len(people), 'genuine': n_g, 'impostor': n_i,
             'eer': chosen['eer'], 'dprime': chosen['dprime'], 'method': chosen['label']}
    manifest['thresholds'] = thresholds_payload(chosen, manifest['thresholds'], stats)
    from core import model_registry as reg
    path = reg.write_manifest(manifest)
    reg.load_active(path)
    print(f'Đã ghi {path} (bản trước: active_model.prev.json). Khởi động lại dịch vụ AI để nạp ngưỡng mới.')


if __name__ == '__main__':
    main()
