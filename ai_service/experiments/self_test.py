import argparse
import itertools
import pickle
import sys
import time
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'results' / 'self_test'


def eyes_of(app, image):
    faces = app.segmenter.detect_face(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
    if len(faces) != 1:
        return []
    x, _, w, _ = faces[0]
    eyes, _ = app.enrollment_eyes(image)
    out = {}
    for eye in eyes:
        pupil_hd, iris_hd, crop, orig_pupil = eye[:4]
        _, feats, _ = app.extract_eye_features(crop, pupil_hd, iris_hd, for_probe=True, seg_info=app.seg_info_of(eye))
        out['A' if orig_pupil[0] < x + w / 2 else 'B'] = feats
    return list(out.items())


def capture(app, args):
    samples = []
    if args.images:
        files = sorted(Path(args.images).glob('*.jpg'))
        frames = (cv2.imdecode(np.fromfile(str(f), np.uint8), cv2.IMREAD_COLOR) for f in files)
        for image in frames:
            samples += eyes_of(app, image)
        return samples
    cam = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    if not cam.isOpened():
        raise SystemExit('Không mở được camera. Đóng trang kiosk/ứng dụng đang dùng camera, hoặc thử --camera 1.')
    print('Nhìn thẳng, mở to hai mắt. SPACE = chụp, Q = xong.')
    taken = 0
    while taken < args.shots:
        ok, frame = cam.read()
        if not ok:
            break
        view = cv2.flip(frame, 1)
        cv2.putText(view, f'{taken}/{args.shots}  SPACE: chup  Q: xong', (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        cv2.imshow('Tu lay mau', view)
        key = cv2.waitKey(30) & 0xFF
        if key == ord('q'):
            break
        if key == ord(' '):
            found = eyes_of(app, frame)
            if found:
                samples += found
                taken += 1
                print(f'Lượt {taken}: lấy được mắt {", ".join(k for k, _ in found)}')
            else:
                print('Không lấy được mắt (cần thấy rõ một khuôn mặt, đủ sáng, lại gần hơn).')
    cam.release()
    cv2.destroyAllWindows()
    return samples


def report(app):
    samples = []
    for f in sorted(OUT.glob('*.pkl')):
        samples += [(f.stem, eye, feats) for eye, feats in pickle.loads(f.read_bytes())]
    same, other = [], []
    for (s1, e1, a), (s2, e2, b) in itertools.combinations(samples, 2):
        score = app.extractor.match(a, b)[2]['score']
        (same if e1 == e2 else other).append(score)
    if not same or not other:
        raise SystemExit('Chưa đủ mẫu: cần ít nhất 2 lượt chụp thấy được cả hai mắt.')
    threshold = app.active_threshold()
    print(f'\n{len(samples)} mẫu mắt từ {len({s for s, _, _ in samples})} lần chạy. Ngưỡng đang dùng {threshold:.4f}')
    for name, v in (('Cùng một mắt', same), ('Mắt khác (thay người lạ)', other)):
        print(f'{name:26s} {len(v):4d} cặp | thấp nhất {min(v):.3f}  trung bình {np.mean(v):.3f}  cao nhất {max(v):.3f}')
    print('\nNgưỡng   Mắt khác lọt qua   Đúng mắt bị từ chối')
    for t in sorted({round(threshold, 4), 0.50, 0.55, 0.60, 0.65, 0.70}):
        print(f'{t:.4f}   {100 * np.mean(np.array(other) >= t):10.1f}%   {100 * np.mean(np.array(same) < t):14.1f}%')
    print('\nChỉ là một người, một camera: dùng để chỉnh demo, không thay được số liệu đo trên nhiều người.')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--label', default=time.strftime('lan_%H%M%S'))
    ap.add_argument('--shots', type=int, default=10)
    ap.add_argument('--camera', type=int, default=0)
    ap.add_argument('--images', help='dùng thư mục ảnh .jpg thay cho camera (để kiểm tra)')
    ap.add_argument('--report', action='store_true')
    ap.add_argument('--out', help=argparse.SUPPRESS)
    args = ap.parse_args()
    global OUT
    if args.out:
        OUT = Path(args.out)
    import main as app

    OUT.mkdir(parents=True, exist_ok=True)
    if not args.report:
        samples = capture(app, args)
        if samples:
            (OUT / f'{args.label}.pkl').write_bytes(pickle.dumps(samples))
            print(f'Đã lưu {len(samples)} mẫu mắt.')
    report(app)


if __name__ == '__main__':
    main()
