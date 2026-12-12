import argparse
import collections
import os
import re
import shutil

NAME = re.compile(r'^(\d+)_([12])_(\d+)\.(bmp|png|jpe?g|tiff?)$', re.IGNORECASE)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--raw', required=True, help='Thư mục đã giải nén CUST-Iris.zip')
    ap.add_argument('--out', required=True)
    args = ap.parse_args()

    per_eye, skipped = collections.Counter(), []
    for base, _, files in os.walk(args.raw):
        for name in sorted(files):
            path = os.path.join(base, name)
            m = NAME.match(name)
            if not m or os.path.getsize(path) == 0:
                if name.lower().endswith(('.bmp', '.png', '.jpg', '.jpeg', '.tif', '.tiff')):
                    skipped.append(path)
                continue
            subject, eye = f'CUST{int(m.group(1)):04d}', f'E{m.group(2)}'
            dst_dir = os.path.join(args.out, subject, eye)
            os.makedirs(dst_dir, exist_ok=True)
            dst = os.path.join(dst_dir, name)
            if not os.path.exists(dst):
                try:
                    os.link(path, dst)
                except OSError:
                    shutil.copy2(path, dst)
            per_eye[(subject, eye)] += 1

    counts = collections.Counter(per_eye.values())
    print(f'Ảnh: {sum(per_eye.values())}; mắt: {len(per_eye)}; người: {len({s for s, _ in per_eye})}; '
          f'bỏ: {len(skipped)}')
    print('Số ảnh mỗi mắt -> số mắt:', dict(sorted(counts.items())))
    with open(os.path.join(args.out, 'MAPPING_LOG.txt'), 'w', encoding='utf-8') as f:
        f.write(f'anh={sum(per_eye.values())} mat={len(per_eye)}\n')
        f.writelines(f'skipped {p}\n' for p in skipped)


if __name__ == '__main__':
    main()
