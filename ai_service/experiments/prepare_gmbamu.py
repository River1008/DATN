import argparse
import csv
import hashlib
import os
import re
import shutil
from pathlib import Path

NAME = re.compile(r'^\s*([LR])[\s_\-]*\(?\s*(\d+)\s*\)?\.(jpe?g|bmp|png)$', re.I)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--raw', required=True)
    ap.add_argument('--out', required=True)
    args = ap.parse_args()
    raw, out = Path(args.raw), Path(args.out)
    folders = []
    for folder, dirs, files in os.walk(raw):
        dirs.sort()
        images = [Path(folder) / f for f in sorted(files) if f.lower().endswith(('.jpg', '.jpeg', '.bmp', '.png'))]
        if images:
            folders.append(images)

    parent, owner = list(range(len(folders))), {}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    digests = {}
    for i, images in enumerate(folders):
        for path in images:
            digests[path] = hashlib.md5(path.read_bytes()).hexdigest()
            j = owner.setdefault(digests[path], i)
            parent[find(i)] = find(j)

    seen, rows, skipped, ids, counter = {}, [], [], {}, {}
    for i, images in enumerate(folders):
        pid = ids.setdefault(find(i), f'GMB{len(ids) + 1:04d}')
        for path in images:
            source = str(path.relative_to(raw))
            m = NAME.match(path.name)
            if not m:
                skipped.append((source, 'tên không rõ mắt trái/phải'))
                continue
            if digests[path] in seen:
                skipped.append((source, 'trùng nội dung với ' + seen[digests[path]]))
                continue
            seen[digests[path]] = source
            eye = m.group(1).upper()
            counter[pid, eye] = counter.get((pid, eye), 0) + 1
            target = out / pid / eye / f'{pid}_{eye}_{counter[pid, eye]:02d}{path.suffix.lower()}'
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            rows.append((pid, eye, source))
    for report, header, data in (('mapping.csv', ('subject', 'eye', 'source'), rows), ('skipped.csv', ('source', 'reason'), skipped)):
        with open(out.parent / report, 'w', encoding='utf-8-sig', newline='') as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(data)
    subjects = {r[0] for r in rows}
    print(f'{len(subjects)} người, {len({r[:2] for r in rows})} mắt, {len(rows)} ảnh; bỏ qua {len(skipped)} (xem skipped.csv)')


if __name__ == '__main__':
    main()
