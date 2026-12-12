import cv2
import numpy as np

from experiments.pipeline import to_eye_crop

MIN_PUPIL_RADIUS = 35


def pupil(gray):
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    best = None
    for level in range(20, 71, 5):
        mask = cv2.morphologyEx((blur < level).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            area = cv2.contourArea(c)
            (x, y), r = cv2.minEnclosingCircle(c)
            if not (600 < area < 60000) or area / (np.pi * r * r) < 0.75:
                continue
            disk = np.zeros(gray.shape, np.uint8)
            cv2.drawContours(disk, [c], -1, 1, -1)
            if (blur[disk > 0] > 200).any() and (best is None or area > best[3]):
                best = (x, y, np.sqrt(area / np.pi), area)
    return best[:3] if best else None


def close_eye(segmenter, image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    found = pupil(gray)
    if not found:
        return None, 'Chưa thấy con ngươi. Đưa camera hồng ngoại sát một mắt (khoảng 10 cm), mở to mắt.'
    x, y, rp = found
    if rp < MIN_PUPIL_RADIUS:
        return None, 'Còn xa quá. Đưa camera lại gần mắt hơn.'

    half = int(5.5 * rp)
    pad = cv2.copyMakeBorder(gray, half, half, half, half, cv2.BORDER_REPLICATE)
    around = pad[int(y):int(y) + 2 * half, int(x):int(x) + 2 * half]
    crop_color, transform = to_eye_crop(cv2.cvtColor(around, cv2.COLOR_GRAY2BGR))
    result = segmenter.segment_single_hd(segmenter.clahe.apply(cv2.cvtColor(crop_color, cv2.COLOR_BGR2GRAY)),
                                         (0, 0, 256, 256))
    radius = result[1][2] / transform[2] if result else 2.3 * rp
    if not 1.5 * rp <= radius <= 5.0 * rp:
        return None, 'Không đo được viền mống mắt. Mở to mắt và giữ yên.'

    half = int(2.5 * radius)
    pad = cv2.copyMakeBorder(gray, half, half, half, half, cv2.BORDER_REPLICATE)
    crop = pad[int(y):int(y) + 2 * half, int(x):int(x) + 2 * half]
    enhanced = segmenter.clahe.apply(cv2.resize(crop, (256, 256), interpolation=cv2.INTER_CUBIC))
    scale = 256 / (2 * half)
    return (enhanced, (128, 128, int(round(rp * scale))), (128, 128, int(round(radius * scale)))), None
