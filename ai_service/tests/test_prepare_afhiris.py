import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    import openpyxl
except ImportError:
    openpyxl = None


@unittest.skipIf(openpyxl is None, 'cần openpyxl để tạo phụ lục giả lập')
class PrepareAfhirisTests(unittest.TestCase):
    def test_mapping_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = os.path.join(tmp, 'raw')
            img = os.path.join(raw, 'AFHIRIS CATEGORY 1 AND 2')
            os.makedirs(img)
            os.makedirs(os.path.join(raw, 'sup'))

            def bmp(date, t, eye, size=10, suffix=''):
                with open(os.path.join(img, f'Iris_{date}_{t}_{eye}{suffix}.bmp'), 'wb') as f:
                    f.write(b'x' * size)

            for eye in ('Left', 'Right'):
                bmp('20210101', '100000', eye)
                bmp('20210101', '100100', eye, suffix='-Ab12Cd')
                bmp('20210101', '100200', eye)
                bmp('20210105', '100200', eye)
                bmp('20210105', '110000', eye)
                bmp('20210105', '120000', eye)
            bmp('20210105', '110100', 'Left')
            bmp('20210105', '110100', 'Right', size=0)
            bmp('20210105', '110100', 'Dual')

            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = 'CATEGORY 1 AND 2'
            ws.append([None, None, None])
            ws.append(['S/N', 'WITHOUT SPEC', 'WITH SPEC'])
            ws.append([1, 100000, 100100])
            ws.append([2, 100200, None])
            ws.append([3, 110000, 110100])
            ws.append([4, 120000, None])
            ws.append([5, 120000, None])
            wb.save(os.path.join(raw, 'sup', 'AFHIRIS SUPPLEMENTARY FILE.xlsx'))

            out = os.path.join(tmp, 'out')
            subprocess.run([sys.executable, os.path.join(ROOT, 'experiments', 'prepare_afhiris.py'),
                            '--raw', raw, '--out', out], check=True, capture_output=True,
                           env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})

            def files(subject, eye):
                d = os.path.join(out, subject, eye)
                return sorted(os.listdir(d)) if os.path.isdir(d) else []

            self.assertEqual(files('AFH0001', 'L'), ['nospec_Iris_20210101_100000_Left.bmp',
                                                     'spec_Iris_20210101_100100_Left-Ab12Cd.bmp'])
            self.assertEqual(files('AFH0002', 'L'), [])
            self.assertEqual(files('AFH0003', 'L'), ['nospec_Iris_20210105_110000_Left.bmp',
                                                     'spec_Iris_20210105_110100_Left.bmp'])
            self.assertEqual(files('AFH0003', 'R'), ['nospec_Iris_20210105_110000_Right.bmp'])
            self.assertEqual(files('AFH0004', 'L') + files('AFH0005', 'L'), [])


class PrepareCustIrisTests(unittest.TestCase):
    def test_naming_convention(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = os.path.join(tmp, 'raw', 'CUST-Iris')
            os.makedirs(raw)
            for name, size in (('1_1_1.bmp', 5), ('1_1_2.bmp', 5), ('1_2_1.bmp', 5), ('12_1_1.bmp', 5),
                               ('12_1_2.bmp', 0), ('readme.bmp', 5)):
                with open(os.path.join(raw, name), 'wb') as f:
                    f.write(b'x' * size)
            out = os.path.join(tmp, 'out')
            subprocess.run([sys.executable, os.path.join(ROOT, 'experiments', 'prepare_cust_iris.py'),
                            '--raw', os.path.dirname(raw), '--out', out], check=True, capture_output=True,
                           env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
            self.assertEqual(sorted(os.listdir(os.path.join(out, 'CUST0001', 'E1'))), ['1_1_1.bmp', '1_1_2.bmp'])
            self.assertEqual(os.listdir(os.path.join(out, 'CUST0001', 'E2')), ['1_2_1.bmp'])
            self.assertEqual(os.listdir(os.path.join(out, 'CUST0012', 'E1')), ['12_1_1.bmp'])


if __name__ == '__main__':
    unittest.main()
