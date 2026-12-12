import argparse
import csv
import sys
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.noise_mask import eye_noise_mask
from experiments.pipeline import ExperimentPipeline

GOOD_DIAMETER = 120


def open_camera(index):
    cam = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)
    return cam


def frames_from_camera(index, seconds):
    cam = open_camera(index)
    if not cam.isOpened():
        raise SystemExit('Không mở được camera (đóng trang kiosk, hoặc thử --camera 1).')
    started, t0 = False, 0.0
    while True:
        ok, frame = cam.read()
        if not ok:
            frame = np.zeros((480, 640, 3), np.uint8)
        view = cv2.flip(frame, 1)
        size = f'camera {index}: {frame.shape[1]}x{frame.shape[0]}'
        text = f'{seconds - (time.time() - t0):.0f}s' if started else 'SPACE: quay   C: doi camera   Q: thoat'
        cv2.putText(view, text, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        cv2.putText(view, size, (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
        if view.shape[1] > 1280:
            view = cv2.resize(view, None, fx=1280 / view.shape[1], fy=1280 / view.shape[1])
        cv2.imshow('Quay mat', view)
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q') or (started and time.time() - t0 > seconds):
            break
        if key == ord('c') and not started:
            cam.release()
            index = (index + 1) % 4
            cam = open_camera(index)
        if key == ord(' ') and not started:
            started, t0 = True, time.time()
        if started and ok:
            yield frame
    cam.release()
    cv2.destroyAllWindows()


def pupil_diameter(frame):
    gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    glint = gray > 200
    best = 0
    for level in range(20, 71, 5):
        mask = cv2.morphologyEx((gray < level).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            area = cv2.contourArea(c)
            (x, y), r = cv2.minEnclosingCircle(c)
            if not (600 < area < 60000) or area / (np.pi * r * r) < 0.75:
                continue
            disk = np.zeros(gray.shape, np.uint8)
            cv2.drawContours(disk, [c], -1, 1, -1)
            if glint[disk > 0].any():
                best = max(best, int(2 * np.sqrt(area / np.pi)))
    return best


def frames_from_ir(seconds, label=''):
    request = urllib.request.Request('http://127.0.0.1:8765/frame.jpg', headers={'Origin': 'http://127.0.0.1:3000'})
    started, t0 = False, 0.0
    while True:
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                data = response.read()
        except OSError as error:
            raise SystemExit(f'Không lấy được khung IR: {error}. Hãy chạy CAM_IR.bat và để cửa sổ mở.')
        frame = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            continue
        view = cv2.resize(cv2.flip(frame, 1), None, fx=1.5, fy=1.5)
        text = f'{seconds - (time.time() - t0):.0f}s' if started else 'SPACE: quay   Q: thoat'
        cv2.putText(view, text, (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        center = (view.shape[1] // 2, view.shape[0] // 2)
        cv2.circle(view, center, 210, (0, 255, 255), 2)
        cv2.circle(view, center, 100, (0, 255, 0), 2)
        d = pupil_diameter(frame)
        hint = 'chua thay con nguoi' if not d else f'con nguoi {d}px: ' + ('DU GAN' if d >= 100 else 'LAI GAN HON')
        cv2.putText(view, hint, (20, view.shape[0] - 30), cv2.FONT_HERSHEY_SIMPLEX, 1.2,
                    (0, 255, 0) if d >= 100 else (0, 165, 255), 3)
        if label:
            cv2.putText(view, label, (20, 90), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 0), 3)
        cv2.imshow('Quay mat hong ngoai', view)
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q') or (started and time.time() - t0 > seconds):
            break
        if key == ord(' ') and not started:
            started, t0 = True, time.time()
        if started:
            yield frame
    cv2.destroyAllWindows()


def frames_from_video(path):
    video = cv2.VideoCapture(path)
    if not video.isOpened():
        raise SystemExit(f'Không mở được video: {path}')
    while True:
        ok, frame = video.read()
        if not ok:
            return
        yield frame


def eyes_in(pipe, frame):
    faces = pipe.segmenter.detect_face(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
    out = []
    if len(faces) == 1:
        for eye in pipe.segmenter.segment_all(frame, face_box=tuple(faces[0])):
            pupil, iris, crop = eye[:3]
            info = eye[6] if len(eye) > 6 and isinstance(eye[6], dict) else {}
            _, mask = eye_noise_mask(crop, pupil, iris, info)
            out.append((*eye[4], mask['valid_fraction']))
    else:
        seg = pipe.segment(frame)
        if seg:
            left, top, scale = seg['transform']
            x, y, r = seg['iris']
            _, mask = eye_noise_mask(seg['crop_enhanced'], seg['pupil'], seg['iris'], seg['seg_info'])
            out.append((int(x / scale - left), int(y / scale - top), int(r / scale), mask['valid_fraction']))
    return out


def sharpness(frame, x, y, r):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    patch = gray[max(0, y - r):y + r, max(0, x - r):x + r]
    if patch.size < 100:
        return 0.0
    return float(cv2.Laplacian(cv2.GaussianBlur(patch, (3, 3), 0), cv2.CV_64F).var())


def main():
    ap = argparse.ArgumentParser()
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument('--camera', type=int)
    src.add_argument('--ir', action='store_true')
    src.add_argument('--video')
    ap.add_argument('--seconds', type=float, default=8)
    ap.add_argument('--keep', type=int, default=5)
    ap.add_argument('--name', default=time.strftime('lan_%H%M%S'))
    args = ap.parse_args()
    if args.video:
        source = frames_from_video(args.video)
    elif args.ir:
        source = frames_from_ir(args.seconds)
    else:
        source = frames_from_camera(args.camera, args.seconds)
    frames = list(source)
    if not frames:
        raise SystemExit('Không có khung hình nào.')
    out = ROOT / 'results' / 'best_frames' / args.name
    out.mkdir(parents=True, exist_ok=True)
    for k in np.linspace(0, len(frames) - 1, min(8, len(frames))).astype(int):
        cv2.imencode('.png', frames[k])[1].tofile(str(out / f'goc_{k:03d}.png'))
    pipe = ExperimentPipeline()
    rows = []
    for k, frame in enumerate(frames):
        for x, y, r, valid in eyes_in(pipe, frame):
            s = sharpness(frame, x, y, r)
            rows.append({'frame': k, 'x': x, 'y': y, 'duong_kinh': 2 * r, 'do_net': round(s, 1),
                         'khong_bi_che': round(valid, 3), 'diem': round(s * valid, 1)})
    if not rows:
        raise SystemExit(f'Đã xem {len(frames)} khung, không khung nào tách được mống mắt.')
    median = float(np.median([row['duong_kinh'] for row in rows]))
    usable = [row for row in rows if 0.75 * median <= row['duong_kinh'] <= 1.3 * median]
    best = sorted(usable, key=lambda row: row['diem'], reverse=True)[:args.keep]
    with open(out / 'scores.csv', 'w', newline='', encoding='utf-8-sig') as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for n, row in enumerate(best, 1):
        cv2.imencode('.png', frames[row['frame']])[1].tofile(str(out / f'tot_{n}_khung{row["frame"]}.png'))
    print(f'{len(frames)} khung, {len(rows)} lượt thấy mống mắt. Đường kính trung vị {median:.0f} px.')
    for n, row in enumerate(best, 1):
        print(f'  {n}. khung {row["frame"]:4d}  độ nét {row["do_net"]:7.1f}  không bị che {row["khong_bi_che"]:.0%}  '
              f'đường kính {row["duong_kinh"]} px')
    if median < GOOD_DIAMETER:
        print(f'CẢNH BÁO: mống mắt nhỏ hơn {GOOD_DIAMETER} px. Chọn khung tốt cũng không bù được; cần chụp gần hơn.')
    print('Đã lưu vào', out)


if __name__ == '__main__':
    main()
