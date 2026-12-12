import os
import random
import re
from dataclasses import dataclass

IMAGE_EXT = ('.jpg', '.jpeg', '.png', '.bmp', '.tif', '.tiff')
UBIRIS = re.compile(r'^C(\d+)_S(\d+)_I(\d+)', re.IGNORECASE)
EYE_HINT = re.compile(r'(?:^|[_\-\s])([LR])(?:[_\-\s\d.]|$)', re.IGNORECASE)


@dataclass
class Sample:
    path: str
    identity: str
    subject: str


def _images(root):
    for base, _, files in os.walk(root):
        for name in sorted(files):
            if name.lower().endswith(IMAGE_EXT):
                yield os.path.join(base, name)


def load(root, layout='auto'):
    paths = list(_images(root))
    if not paths:
        raise SystemExit(f'Không tìm thấy ảnh trong {root}')
    if layout == 'auto':
        layout = 'ubiris' if sum(bool(UBIRIS.match(os.path.basename(p))) for p in paths) > 0.8 * len(paths) else 'folder'
    samples = []
    for path in paths:
        name = os.path.basename(path)
        if layout == 'ubiris':
            m = UBIRIS.match(name)
            if not m:
                continue
            samples.append(Sample(path, f'C{int(m.group(1))}', f'C{int(m.group(1))}'))
        else:
            parts = os.path.relpath(path, root).replace('\\', '/').split('/')
            if len(parts) >= 3:
                subject, eye = parts[-3], parts[-2]
            elif len(parts) == 2:
                subject = parts[0]
                hint = EYE_HINT.search(os.path.splitext(name)[0])
                eye = hint.group(1).upper() if hint else 'eye'
            else:
                continue
            samples.append(Sample(path, f'{subject}/{eye}', subject))
    return samples


def filter_samples(samples, min_per_identity=2, max_per_identity=None, max_identities=None, seed=7):
    by_id = {}
    for s in samples:
        by_id.setdefault(s.identity, []).append(s)
    ids = sorted(i for i, items in by_id.items() if len(items) >= min_per_identity)
    rng = random.Random(seed)
    if max_identities and len(ids) > max_identities:
        ids = sorted(rng.sample(ids, max_identities))
    out = []
    for i in ids:
        items = by_id[i]
        out.extend(items[:max_per_identity] if max_per_identity else items)
    return out


def split_by_subject(samples, fractions=(0.5, 0.5), seed=7):
    subjects = sorted({s.subject for s in samples})
    random.Random(seed).shuffle(subjects)
    cuts, start, groups = [], 0, []
    for frac in fractions[:-1]:
        end = start + int(round(frac * len(subjects)))
        groups.append(set(subjects[start:end]))
        start = end
    groups.append(set(subjects[start:]))
    return [[s for s in samples if s.subject in g] for g in groups]
