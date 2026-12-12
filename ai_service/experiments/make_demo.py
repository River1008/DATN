import base64
import json
import random
import shutil
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import config
from experiments.pipeline import ExperimentPipeline
from experiments.test_employees import features_of, images

DATA = Path(r'C:\DATN\datasets\cust_iris')
OUT = ROOT / 'demo_data'
COUNT, SEED, FIRST_CODE = 50, 50, 900001


def main():
    root = DATA / 'by_subject'
    holdout = sorted((DATA / 'holdout_subjects.txt').read_text(encoding='utf-8').split())
    random.Random(SEED).shuffle(holdout)
    pipe = ExperimentPipeline()
    shutil.rmtree(OUT, ignore_errors=True)
    (OUT / 'probes').mkdir(parents=True)

    people, arrays, probes = [], {}, []
    for subject in holdout:
        if len(people) == COUNT:
            break
        files = {eye: images(root, subject, eye) for eye in ('E1', 'E2')}
        templates = [features_of(pipe, p) for eye in files for p in files[eye][:3]]
        tests = {eye: features_of(pipe, files[eye][3], probe=True) for eye in files}
        if any(t is None for t in templates) or any(t is None for t in tests.values()):
            print('Bỏ qua', subject, '(có ảnh không phân đoạn được)')
            continue
        no = len(people) + 1
        for i, t in enumerate(templates):
            for key in ('cnn', 'periocular', 'gabor', 'iriscode'):
                arrays[f'{no}_{i}_{key}'] = np.asarray(t[key])
        thumbs = {}
        for eye in ('E1', 'E2'):
            shutil.copyfile(files[eye][3], OUT / 'probes' / f'{no:02d}_{eye}.jpg')
            image = cv2.imdecode(np.fromfile(str(files[eye][3]), np.uint8), cv2.IMREAD_COLOR)
            ok, buf = cv2.imencode('.jpg', cv2.resize(image, (120, 120), interpolation=cv2.INTER_AREA))
            thumbs[eye] = 'data:image/jpeg;base64,' + base64.b64encode(buf).decode()
            probes.append((no, eye, tests[eye]))
        people.append({'no': no, 'code': FIRST_CODE + no - 1, 'name': f'Mẫu test {no}', 'source': subject,
                       'templates': len(templates), 'thumbs': thumbs})
        print(f'Mẫu test {no}: {subject}')

    gallery = {p['no']: [{k: arrays[f"{p['no']}_{i}_{k}"] for k in ('cnn', 'periocular', 'gabor', 'iriscode')}
                         for i in range(p['templates'])] for p in people}
    base = dict(pipe.extractor.thresholds)
    hamming_max = config.ACTIVE_MODEL['thresholds']['selected_on']['iriscode_reference']['hamming_max']
    totals = {}
    for method, rules in (('cnn', dict(base, decision='iris_only')),
                          ('iriscode', dict(base, decision='iriscode', hamming_max=hamming_max))):
        pipe.extractor.thresholds = rules
        counts = totals[method] = {'genuine': 0, 'genuine_ok': 0, 'impostor': 0, 'impostor_ok': 0}
        for own, eye, probe in probes:
            for no, templates in gallery.items():
                ok = any(pipe.extractor.match(probe, t)[0] for t in templates)
                kind = 'genuine' if no == own else 'impostor'
                counts[kind] += 1
                counts[kind + '_ok'] += int(ok)

    np.savez_compressed(OUT / 'gallery.npz', **arrays)
    (OUT / 'people.json').write_text(json.dumps(
        {'model_version': config.MODEL_VERSION, 'totals': totals, 'people': people}, ensure_ascii=False),
        encoding='utf-8')
    print(totals)


if __name__ == '__main__':
    main()
