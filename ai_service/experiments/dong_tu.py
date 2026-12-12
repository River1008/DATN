import argparse
import csv
import random
import sys
import time
import urllib.request
import winsound
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiments.best_frames import pupil_diameter
from experiments.cham_mat import pupil as pupil_circle

OUT = ROOT / 'results' / 'pupil_reflex'
WINDOW = 'Do dong tu'
FLASHES = 3


def grab():
    request = urllib.request.Request('http://127.0.0.1:8765/frame.jpg', headers={'Origin': 'http://127.0.0.1:3000'})
    with urllib.request.urlopen(request, timeout=8) as response:
        return cv2.imdecode(np.frombuffer(response.read(), np.uint8), cv2.IMREAD_GRAYSCALE)


def screen(value, frame=None, text='', small_preview=False):
    view = np.full((720, 1280, 3), value, np.uint8)
    if small_preview and frame is not None:
        small = cv2.resize(cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_GRAY2BGR), (240, 180)) // 3
        view[10:190, 520:760] = small
        cv2.circle(view, (640, 100), 45, (0, 120, 0), 1)
        cv2.putText(view, text, (380, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 120, 0) if not text.startswith('MAT') else (0, 120, 255), 2)
    elif frame is not None:
        small = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_GRAY2BGR)
        h, w = small.shape[:2]
        view[120:120 + h, (1280 - w) // 2:(1280 - w) // 2 + w] = small
        cv2.putText(view, text, (60, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 220, 0), 2)
    else:
        cv2.circle(view, (640, 360), 9, (128, 128, 128), -1)
    cv2.imshow(WINDOW, view)
    return cv2.waitKey(1) & 0xFF


def record(name):
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    cv2.setWindowProperty(WINDOW, cv2.WND_PROP_TOPMOST, 1)

    waited, good = time.time(), None
    while True:
        frame = grab()
        d = pupil_diameter(cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR))
        good = (good or time.time()) if d >= 35 else None
        hint = f'con nguoi {d}px - giu yen' if d >= 35 else 'Dua MOT mat sat camera (~10 cm). Q: thoat'
        key = screen(0, frame, hint)
        if key == ord('q') or time.time() - waited > 120:
            cv2.destroyAllWindows()
            raise SystemExit('Chưa bắt đầu đo (không thấy mắt hoặc đã bấm Q).')
        if key == ord(' ') or (good and time.time() - good > 2.0):
            break

    plan, t = [], random.uniform(4.0, 5.0)
    for _ in range(FLASHES):
        plan.append((t, t + 1.5))
        t += 1.5 + random.uniform(4.0, 6.0)
    winsound.Beep(700, 250)
    start, rows, frames = time.time(), [], []
    last, seen = grab(), time.time()
    while time.time() - start < t:
        now = time.time() - start
        white = any(a <= now < b for a, b in plan)
        if pupil_diameter(cv2.cvtColor(last, cv2.COLOR_GRAY2BGR)) >= 35:
            seen = time.time()
        lost = time.time() - seen > 0.8
        screen(255 if white else 0, last, 'MAT RA NGOAI - dua lai gan' if lost else 'giu yen mat trong vong', True)
        frame = last = grab()
        frames.append(frame)
        rows.append((round(time.time() - start, 3), int(white)))
    winsound.Beep(1000, 200)
    winsound.Beep(1000, 200)
    cv2.destroyAllWindows()
    for i, frame in enumerate(frames):
        cv2.imencode('.png', frame)[1].tofile(str(out / f'{i:04d}.png'))
    with open(out / 'khung.csv', 'w', newline='', encoding='utf-8') as fh:
        csv.writer(fh).writerows([('t', 'loe'), *rows])
    return out


def iris_edge(gray, x, y, rp):
    blur = cv2.GaussianBlur(gray, (7, 7), 0).astype(float)
    angles = np.radians(np.r_[-30:31:3, 150:211:3])
    radii = np.arange(max(1.35 * rp, 40), min(260, 6 * rp), 2.0)
    if radii.size < 8:
        return None
    px = (x + radii[:, None] * np.cos(angles)).astype(int)
    py = (y + radii[:, None] * np.sin(angles)).astype(int)
    inside = (px >= 0) & (px < gray.shape[1]) & (py >= 0) & (py < gray.shape[0])
    if inside.mean(axis=1).min() < 0.5:
        keep = inside.mean(axis=1) >= 0.5
        radii, px, py, inside = radii[keep], px[keep], py[keep], inside[keep]
    if radii.size < 8:
        return None
    ring = np.array([np.median(blur[py[k][inside[k]], px[k][inside[k]]]) for k in range(radii.size)])
    step = (ring[4:] - ring[:-4]) / (ring[:-4] + 20)
    return float(radii[2 + int(np.argmax(step))]) if step.size else None


def analyse(out):
    with open(out / 'khung.csv', encoding='utf-8') as fh:
        rows = [(float(r['t']), int(r['loe'])) for r in csv.DictReader(fh)]
    d = np.zeros(len(rows))
    for i in range(len(rows)):
        gray = cv2.imread(str(out / f'{i:04d}.png'), 0)
        found = pupil_circle(gray)
        if not found:
            continue
        ri = iris_edge(gray, *found)
        if ri and 0.1 < found[2] / ri < 0.85:
            d[i] = 100 * found[2] / ri
    t = np.array([r[0] for r in rows])
    flash = np.array([r[1] for r in rows])
    print(f'{len(rows)} khung trong {t[-1]:.1f} s ({len(rows) / t[-1]:.1f} khung/s), thấy đồng tử {int((d > 0).sum())} khung')

    def median(a, b):
        part = d[(t >= a) & (t < b) & (d > 0)]
        return float(np.median(part)) if part.size >= 3 else None

    onsets = [t[i] for i in range(1, len(t)) if flash[i] and not flash[i - 1]]
    for n, on in enumerate(onsets, 1):
        before, after = median(on - 1.0, on), median(on + 0.5, on + 1.7)
        if before is None or after is None:
            print(f'  lóe {n} (giây {on:.1f}): không đủ khung thấy đồng tử')
            continue
        print(f'  lóe {n} (giây {on:.1f}): tỉ lệ trước {before:.1f}% -> sau {after:.1f}%, co {100 * (before - after) / before:.1f}%')
    control = []
    for at in np.arange(1.2, t[-1] - 1.7, 0.4):
        if any(on - 2.0 < at < on + 4.0 for on in onsets):
            continue
        before, after = median(at - 1.0, at), median(at + 0.5, at + 1.7)
        if before and after:
            control.append(100 * (before - after) / before)
    if control:
        print(f'  không lóe ({len(control)} mốc): thay đổi từ {min(control):.1f}% đến {max(control):.1f}%')

    chart = np.full((420, 1200, 3), 255, np.uint8)
    x = lambda s: int(50 + 1130 * s / t[-1])
    top = max(d.max() * 1.15, 10)
    y = lambda v: int(380 - 350 * v / top)
    for on in onsets:
        cv2.rectangle(chart, (x(on), 30), (x(on + 1.5), 380), (180, 235, 255), -1)
    for i in range(len(t)):
        if d[i] > 0:
            cv2.circle(chart, (x(t[i]), y(d[i])), 2, (120, 70, 20), -1)
    for v in range(0, int(top), 20):
        cv2.putText(chart, str(v), (10, y(v) + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1)
    cv2.putText(chart, 'ti le dong tu / mong mat (%) theo giay; vang = loe trang', (60, 405),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 1)
    cv2.imencode('.png', chart)[1].tofile(str(out / 'do_thi.png'))
    print('Đồ thị:', out / 'do_thi.png')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', default=time.strftime('lan_%H%M%S'))
    ap.add_argument('--phan-tich', dest='old')
    args = ap.parse_args()
    analyse(OUT / args.old if args.old else record(args.name))
