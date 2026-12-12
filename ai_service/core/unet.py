import os

import cv2
import numpy as np

UNET_WEIGHTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'models', 'iris_unet.pt')
INPUT_SIZE = 256


def _torch():
    import torch
    import torch.nn as nn
    return torch, nn


def build_unet(base=16, classes=1):
    torch, nn = _torch()

    def block(cin, cout):
        return nn.Sequential(
            nn.Conv2d(cin, cout, 3, padding=1, bias=False), nn.BatchNorm2d(cout), nn.ReLU(inplace=True),
            nn.Conv2d(cout, cout, 3, padding=1, bias=False), nn.BatchNorm2d(cout), nn.ReLU(inplace=True))

    class UNet(nn.Module):
        def __init__(self):
            super().__init__()
            c = [base, base * 2, base * 4, base * 8, base * 16]
            self.enc = nn.ModuleList([block(1, c[0]), block(c[0], c[1]), block(c[1], c[2]), block(c[2], c[3])])
            self.pool = nn.MaxPool2d(2)
            self.bottleneck = block(c[3], c[4])
            self.up = nn.ModuleList([nn.ConvTranspose2d(c[i + 1], c[i], 2, stride=2) for i in range(3, -1, -1)])
            self.dec = nn.ModuleList([block(c[i] * 2, c[i]) for i in range(3, -1, -1)])
            self.head = nn.Conv2d(c[0], classes, 1)

        def forward(self, x):
            skips = []
            for enc in self.enc:
                x = enc(x)
                skips.append(x)
                x = self.pool(x)
            x = self.bottleneck(x)
            for up, dec, skip in zip(self.up, self.dec, reversed(skips)):
                x = dec(torch.cat([up(x), skip], dim=1))
            return self.head(x)

    return UNet()


def load_unet(path=UNET_WEIGHTS):
    if not path or not os.path.isfile(path):
        return None, None
    torch, _ = _torch()
    state = torch.load(path, map_location='cpu')
    meta = state.get('meta', {}) if isinstance(state, dict) else {}
    model = build_unet(base=int(meta.get('base', 16)), classes=int(meta.get('classes', 1)))
    model.load_state_dict(state['model'] if 'model' in state else state)
    model.eval()
    return model, meta


def preprocess(eye_gray):
    img = cv2.resize(eye_gray, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
    return img.astype(np.float32) / 255.0


def predict_masks(model, eye_gray, threshold=0.5):
    torch, _ = _torch()
    h, w = eye_gray.shape[:2]
    x = torch.from_numpy(preprocess(eye_gray))[None, None]
    with torch.no_grad():
        logits = model(x)[0]
    if logits.shape[0] == 1:
        iris = (torch.sigmoid(logits[0]).numpy() >= threshold).astype(np.uint8) * 255
        pupil = None
    else:
        labels = logits.argmax(0).numpy().astype(np.uint8)
        iris = (labels == 1).astype(np.uint8) * 255
        pupil = (labels == 2).astype(np.uint8) * 255
        pupil = cv2.resize(pupil, (w, h), interpolation=cv2.INTER_NEAREST)
    return {'iris': cv2.resize(iris, (w, h), interpolation=cv2.INTER_NEAREST), 'pupil': pupil}


def predict_mask(model, eye_gray, threshold=0.5):
    return predict_masks(model, eye_gray, threshold)['iris']


def labels_from_masks(iris, pupil=None):
    iris_b = (np.asarray(iris) > 127).astype(np.uint8)
    if pupil is not None:
        pupil_b = fill_contours((np.asarray(pupil) > 127).astype(np.uint8))
    else:
        pupil_b = largest_hole(iris_b)
    labels = np.zeros(iris_b.shape, np.uint8)
    labels[iris_b > 0] = 1
    labels[pupil_b > 0] = 2
    return labels


def fill_contours(binary):
    contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    filled = np.zeros_like(binary)
    cv2.drawContours(filled, contours, -1, 1, thickness=-1)
    return filled


def largest_hole(binary):
    contours, hierarchy = cv2.findContours(binary.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    hole = np.zeros(binary.shape, np.uint8)
    if not contours or hierarchy is None:
        return hole
    holes = [c for c, hinfo in zip(contours, hierarchy[0]) if hinfo[3] != -1]
    if holes:
        cv2.drawContours(hole, [max(holes, key=cv2.contourArea)], -1, 1, thickness=-1)
    return hole


def fit_circle(points):
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    if len(pts) < 5:
        return None
    x, y = pts[:, 0], pts[:, 1]
    a = np.column_stack([x, y, np.ones_like(x)])
    b = x ** 2 + y ** 2
    try:
        (c1, c2, c3), *_ = np.linalg.lstsq(a, b, rcond=None)
    except np.linalg.LinAlgError:
        return None
    cx, cy = c1 / 2.0, c2 / 2.0
    r2 = c3 + cx ** 2 + cy ** 2
    if r2 <= 0:
        return None
    return float(cx), float(cy), float(np.sqrt(r2))


def robust_fit_circle(points, iterations=5):
    pts = np.asarray(points, dtype=np.float64).reshape(-1, 2)
    circle = fit_circle(pts)
    for _ in range(iterations):
        if circle is None:
            return None
        cx, cy, r = circle
        resid = np.abs(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy) - r)
        mad = np.median(resid)
        keep = resid <= max(1.0, 2.5 * mad)
        if keep.all() or keep.sum() < 5:
            break
        pts = pts[keep]
        circle = fit_circle(pts)
    return circle


def lateral_points(contour, center, max_angle_deg=60):
    pts = contour.reshape(-1, 2).astype(np.float64)
    dx, dy = pts[:, 0] - center[0], pts[:, 1] - center[1]
    keep = np.abs(dy) <= np.tan(np.radians(max_angle_deg)) * np.abs(dx)
    return pts[keep]


def pupil_inside_iris(gray, iris, min_ratio=0.2, max_ratio=0.7, sigma=1.5, center_frac=0.15):
    if gray is None:
        return None
    img = gray if gray.ndim == 2 else cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    ix, iy, ir = iris
    disk = np.zeros(img.shape[:2], np.uint8)
    cv2.circle(disk, (int(round(ix)), int(round(iy))), int(round(ir)), 1, -1)
    inside = img[disk > 0]
    if inside.size:
        level = max(float(np.percentile(inside, 50)) + 60.0, float(np.percentile(inside, 97)))
        glare = ((img > level) & (disk > 0)).astype(np.uint8)
        if glare.any():
            glare = cv2.dilate(glare, np.ones((5, 5), np.uint8))
            img = cv2.inpaint(img.astype(np.uint8), glare, 3, cv2.INPAINT_TELEA)
    img = cv2.GaussianBlur(img, (5, 5), 0).astype(np.float32)
    radii = np.arange(max(3, int(ir * min_ratio)), max(4, int(ir * max_ratio)))
    if len(radii) < 6:
        return None
    angles = np.linspace(-np.pi, np.pi, 72, endpoint=False)
    angles = angles[~((angles > -5 * np.pi / 6) & (angles < -np.pi / 6))]
    kernel = cv2.getGaussianKernel(int(6 * sigma + 1), sigma).flatten()
    step = max(1, int(round(ir * 0.03)))
    span = int(round(ir * center_frac))
    best = None
    for dy in range(-span, span + 1, step):
        for dx in range(-span, span + 1, step):
            cx, cy = ix + dx, iy + dy
            xs = (cx + radii[:, None] * np.cos(angles)[None, :]).astype(np.float32)
            ys = (cy + radii[:, None] * np.sin(angles)[None, :]).astype(np.float32)
            profile = cv2.remap(img, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).mean(axis=1)
            derivative = np.diff(profile.astype(np.float64))
            smooth = np.convolve(derivative, kernel, mode='same')
            start = (len(smooth) - len(derivative)) // 2
            smooth = smooth[start:start + len(derivative)]
            idx = int(np.argmax(smooth))
            if smooth[idx] > 0 and (best is None or smooth[idx] > best[0]):
                best = (float(smooth[idx]), float(smooth[idx] / (np.std(smooth) + 1e-6)),
                        float(cx), float(cy), float(radii[idx + 1]))
    if best is None or best[1] < 1.5:
        return None
    return best[2:]


def _iris_only_circles(iris_b, gray, min_area_ratio):
    h, w = iris_b.shape[:2]
    if iris_b.sum() < min_area_ratio * h * w:
        return None
    cnts, _ = cv2.findContours(iris_b, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not cnts:
        return None
    outer = max(cnts, key=cv2.contourArea)
    (ex, ey), er = cv2.minEnclosingCircle(outer)
    m = cv2.moments(outer)
    center = (m['m10'] / m['m00'], m['m01'] / m['m00']) if m['m00'] > 0 else (ex, ey)
    iris = robust_fit_circle(lateral_points(outer, center))
    if iris is None or not (0.7 * er <= iris[2] <= 1.3 * er) or np.hypot(iris[0] - ex, iris[1] - ey) > 0.3 * er:
        iris = (ex, ey, er)
    pupil = pupil_inside_iris(gray, iris)
    if pupil is None:
        return None
    return pupil, iris


def circles_from_masks(iris_mask, pupil_mask=None, min_area_ratio=0.01, gray=None):
    h, w = iris_mask.shape[:2]
    iris_b = (iris_mask > 127).astype(np.uint8)
    pupil_b = (pupil_mask > 127).astype(np.uint8) if pupil_mask is not None else largest_hole(iris_b)
    if pupil_b.sum() < 20 and gray is not None:
        found = _iris_only_circles(iris_b, gray, min_area_ratio)
        if found is None:
            return None
        (px, py, pr), (ix, iy, ir) = found
        if not (0.1 < pr / max(ir, 1e-6) < 0.8) or np.hypot(px - ix, py - iy) > ir * 0.5:
            return None
        as_int = lambda c: tuple(int(round(v)) for v in c)
        return as_int((px, py, pr)), as_int((ix, iy, ir))
    if iris_b.sum() < min_area_ratio * h * w or pupil_b.sum() < 20:
        return None
    pupil_cnts, _ = cv2.findContours(pupil_b, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not pupil_cnts:
        return None
    pupil_cnt = max(pupil_cnts, key=cv2.contourArea)
    pupil = fit_circle(pupil_cnt)
    if pupil is None:
        (px, py), pr = cv2.minEnclosingCircle(pupil_cnt)
        pupil = (px, py, pr)
    px, py, pr = pupil
    eye_region = ((iris_b > 0) | (pupil_b > 0)).astype(np.uint8)
    outer_cnts, _ = cv2.findContours(eye_region, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not outer_cnts:
        return None
    outer = max(outer_cnts, key=cv2.contourArea)
    (ex, ey), er = cv2.minEnclosingCircle(outer)
    iris = robust_fit_circle(lateral_points(outer, (px, py)))
    if iris is None or not (0.7 * er <= iris[2] <= 1.3 * er) or np.hypot(iris[0] - ex, iris[1] - ey) > 0.3 * er:
        iris = (ex, ey, er)
    ix, iy, ir = iris
    if not (0.1 < pr / max(ir, 1e-6) < 0.8) or np.hypot(px - ix, py - iy) > ir * 0.5:
        return None
    as_int = lambda c: tuple(int(round(v)) for v in c)
    return as_int((px, py, pr)), as_int((ix, iy, ir))


def circles_from_mask(mask, min_area_ratio=0.01):
    return circles_from_masks(mask, None, min_area_ratio)


def per_class_dice_iou(pred_labels, true_labels, classes=(1, 2)):
    return {c: dice_iou(np.asarray(pred_labels) == c, np.asarray(true_labels) == c) for c in classes}


def dice_iou(pred, target):
    p = np.asarray(pred) > 0
    t = np.asarray(target) > 0
    inter = np.logical_and(p, t).sum()
    total = p.sum() + t.sum()
    union = np.logical_or(p, t).sum()
    dice = 1.0 if total == 0 else 2.0 * inter / total
    iou = 1.0 if union == 0 else inter / union
    return float(dice), float(iou)
