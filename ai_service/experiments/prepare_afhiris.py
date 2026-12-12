import argparse
import collections
import glob
import os
import re
import shutil

NAME = re.compile(r'^Iris_(\d{8})_(\d{6})_(Left|Right|Diag|Dual)(?:-\w+)?\.bmp$', re.IGNORECASE)


def read_sheet(xlsx):
    import openpyxl
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    ws = wb['CATEGORY 1 AND 2']
    rows = []
    for r in ws.iter_rows(min_row=2, max_col=3, values_only=True):
        sn, plain, spec = r[:3]
        if not str(sn).strip().isdigit():
            continue
        rows.append((int(sn), plain, spec))
    return rows


def code(v):
    if v is None or str(v).strip() == '':
        return None
    try:
        return f'{int(float(v)):06d}'
    except ValueError:
        return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--raw', required=True, help='Thư mục đã giải nén AFHIRIS (cả ảnh và file xlsx)')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()

    xlsx = glob.glob(os.path.join(args.raw, '**', '*SUPPLEMENTARY*.xlsx'), recursive=True)
    if not xlsx:
        raise SystemExit('Không thấy AFHIRIS SUPPLEMENTARY FILE.xlsx')
    by_time = collections.defaultdict(list)
    for path in glob.glob(os.path.join(args.raw, '**', '*.bmp'), recursive=True):
        if 'CATEGORY 1 AND 2' not in path.upper():
            continue
        m = NAME.match(os.path.basename(path))
        if m and m.group(3).lower() in ('left', 'right') and os.path.getsize(path) > 0:
            by_time[m.group(2)].append((m.group(1), m.group(3)[0].upper(), path))

    rows = read_sheet(xlsx[0])
    entries = []
    for sn, plain, spec in rows:
        for tag, value in (('nospec', plain), ('spec', spec)):
            t = code(value)
            if t is not None:
                entries.append((f'AFH{sn:04d}', tag, t, sorted({d for d, _, _ in by_time.get(t, [])})))
    sure = [e[3][0] if len(e[3]) == 1 else None for e in entries]
    made = collections.Counter()
    missing, ambiguous, used, resolved, plan = [], [], set(), 0, []
    for k, (subject, tag, t, dates) in enumerate(entries):
        if not dates:
            missing.append((subject, tag, t))
            continue
        if len(dates) > 1:
            lo = next((sure[j] for j in range(k - 1, -1, -1) if sure[j]), '0')
            hi = next((sure[j] for j in range(k + 1, len(entries)) if sure[j]), '9')
            fit = [d for d in dates if lo <= d <= hi]
            if len(fit) != 1:
                ambiguous.append((subject, tag, t, dates))
                continue
            dates, resolved = fit, resolved + 1
        plan += [(subject, tag, eye, path) for d, eye, path in by_time[t] if d == dates[0]]

    owners = collections.defaultdict(set)
    for subject, _, _, path in plan:
        owners[path].add(subject)
    conflict = sorted(p for p, s in owners.items() if len(s) > 1)
    for subject, tag, eye, path in plan:
        if len(owners[path]) > 1:
            continue
        dst_dir = os.path.join(args.out, subject, eye)
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, f'{tag}_{os.path.basename(path)}')
        if not os.path.exists(dst):
            try:
                os.link(path, dst)
            except OSError:
                shutil.copy2(path, dst)
        made[(subject, eye)] += 1
        used.add(path)

    total = sum(len(v) for v in by_time.values())
    eyes2 = sum(1 for n in made.values() if n >= 2)
    print(f'Người trong phụ lục: {len(rows)}; ảnh Left/Right tìm thấy: {total}; đã ghép: {len(used)}')
    print(f'Con mắt (eye_id): {len(made)}; có >= 2 ảnh: {eyes2}; người: {len({s for s, _ in made})}')
    print(f'Mã giờ không có ảnh: {len(missing)}; trùng ngày đã phân xử: {resolved}; trùng không phân xử được (bỏ): {len(ambiguous)}')
    with open(os.path.join(args.out, 'MAPPING_LOG.txt'), 'w', encoding='utf-8') as f:
        f.write(f'ghep={len(used)} eye_id={len(made)} eye_id_ge2={eyes2}\n')
        for x in missing:
            f.write(f'missing {x}\n')
        for x in ambiguous:
            f.write(f'ambiguous {x}\n')
        for x in conflict:
            f.write(f'conflict (2 người cùng mã giờ, bỏ) {x}\n')
    print(f'Ảnh bị hai người cùng nhận (bỏ): {len(conflict)}')


if __name__ == '__main__':
    main()
