import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.best_frames import frames_from_ir

STEPS = (('A4', 'KIEM TRA 1/4: MAT THU NHAT'), ('A5', 'KIEM TRA 2/4: MAT THU NHAT'),
         ('B3', 'KIEM TRA 3/4: DOI MAT KIA'), ('B4', 'KIEM TRA 4/4: MAT KIA'),
         ('A2', 'LUOT 1/4: MAT VUA CHUP'), ('A3', 'LUOT 2/4: MAT VUA CHUP'),
         ('B1', 'MAT KIA - lan 1'), ('B2', 'MAT KIA - lan 2'))


def main():
    only = sys.argv[1:]
    for name, label in [s for s in STEPS if not only or s[0] in only]:
        frames = list(frames_from_ir(5, label))
        if not frames:
            print('Dung o luot', name)
            return
        out = ROOT / 'results' / 'so_mat' / name
        out.mkdir(parents=True, exist_ok=True)
        for old in out.glob('*.png'):
            old.unlink()
        for k, frame in enumerate(frames):
            cv2.imencode('.png', frame)[1].tofile(str(out / f'{k:03d}.png'))
        print(name, len(frames), 'khung')


if __name__ == '__main__':
    main()
