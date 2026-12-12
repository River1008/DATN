import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments import calibrate_webcam as cal


def synthetic_rows(seed=0, captures=20, people=('EMP1', 'EMP2', 'EMP3'), good='cnn'):
    rng = np.random.default_rng(seed)
    rows = []
    for person in people:
        for _ in range(captures):
            frames = []
            for _ in range(3):
                frame = {}
                for emp in people:
                    own = emp == person
                    frame[emp] = {
                        'cnn': float(rng.normal(.72 if own else .35, .05)) if good == 'cnn' else float(rng.normal(.5, .1)),
                        'iriscode': float(rng.normal(.5, .02)),
                        'periocular': float(rng.normal(.8 if own else .6, .08)),
                    }
                frames.append(frame)
            rows.append({'standing': person, 'frames': frames})
    return rows


class CalibrateTests(unittest.TestCase):
    def test_labels_and_frame_mean(self):
        rows = [{'standing': 'EMP1', 'frames': [{'EMP1': {'cnn': .6}, 'EMP2': {'cnn': .2}},
                                                 {'EMP1': {'cnn': .8}, 'EMP2': {'cnn': .4}}, {}]}]
        items = {i['emp']: i for i in cal.capture_scores(rows)}
        self.assertTrue(items['EMP1']['genuine'])
        self.assertFalse(items['EMP2']['genuine'])
        self.assertAlmostEqual(items['EMP1']['cnn'], .7)
        self.assertAlmostEqual(items['EMP2']['cnn'], .3)
        self.assertIsNone(items['EMP1']['iriscode'])

    def test_picks_the_method_that_really_separates_people(self):
        results = cal.analyse(cal.capture_scores(synthetic_rows()))
        self.assertIn(results[0]['method'], ('cnn', 'fused'))
        by = {r['method']: r for r in results}
        self.assertLess(by['cnn']['eer'], .05)
        self.assertGreater(by['iriscode']['eer'], .3, 'IrisCode ngẫu nhiên không được chọn')

    def test_threshold_rejects_every_impostor_in_the_data(self):
        items = cal.capture_scores(synthetic_rows())
        best = cal.analyse(items)[0]
        if best['method'] == 'fused':
            g, i = cal.split(cal.fused_items(items, best['weight']), 'fused')
        else:
            g, i = cal.split(items, best['method'])
        far, _ = cal.rates(g, i, cal.threshold_for(best))
        self.assertEqual(far, 0.0)

    def test_payload_maps_method_to_runtime_rule(self):
        cur = {'fused': .7, 'cnn_only': .5, 'decision': 'iriscode', 'hamming_max': .37, 'source': 'cũ'}
        r = {'method': 'cnn', 'label': 'cnn', 'n_genuine': 50, 'n_impostor': 100, 'eer': .02, 'frr_at_zero_far': .1,
             'zero_far_threshold': .55, 'eer_threshold': .5}
        out = cal.thresholds_payload(r, cur, {})
        self.assertEqual(out['decision'], 'iris_only')
        self.assertAlmostEqual(out['cnn_only'], .55)
        ir = dict(r, method='iriscode', zero_far_threshold=.62)
        out = cal.thresholds_payload(ir, cur, {})
        self.assertEqual(out['decision'], 'iriscode')
        self.assertAlmostEqual(out['hamming_max'], .38)
        fu = dict(r, method='fused', weight=.4)
        out = cal.thresholds_payload(fu, cur, {})
        self.assertEqual((out['decision'], out['fusion_weight_periocular'], out['periocular_centered']), ('fused', .4, 0.0))
        self.assertIn('Hiệu chỉnh bằng webcam thật', out['source'])

    def test_too_little_data_returns_none_not_a_guess(self):
        self.assertIsNone(cal.evaluate(np.array([.9]), np.array([.1, .2])))


if __name__ == '__main__':
    unittest.main()
