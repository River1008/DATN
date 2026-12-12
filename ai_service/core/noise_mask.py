import cv2
import numpy as np


def annulus_mask(shape, pupil, iris):
    h, w = shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    px, py, pr = pupil
    ix, iy, ir = iris
    inside_iris = (xx - ix) ** 2 + (yy - iy) ** 2 <= ir ** 2
    outside_pupil = (xx - px) ** 2 + (yy - py) ** 2 > pr ** 2
    return (inside_iris & outside_pupil).astype(np.uint8) * 255


def _fit_parabola(xs, ys, min_points=8):
    if len(xs) < min_points:
        return None
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    keep = np.ones(len(xs), bool)
    coeffs = None
    for _ in range(3):
        if keep.sum() < min_points:
            return None
        coeffs = np.polyfit(xs[keep], ys[keep], 2)
        residual = np.abs(np.polyval(coeffs, xs) - ys)
        limit = max(2.0, 2.5 * np.median(residual[keep]))
        keep = residual <= limit
    return coeffs


def eyelid_boundaries(gray, pupil, iris):
    ix, iy, ir = iris
    px, py, pr = pupil
    h, w = gray.shape
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    grad_y = cv2.Sobel(blurred, cv2.CV_32F, 0, 1, ksize=3)
    upper_x, upper_y, lower_x, lower_y = [], [], [], []
    x_from, x_to = max(0, ix - int(ir * 0.85)), min(w, ix + int(ir * 0.85))
    for x in range(x_from, x_to, 2):
        top_from, top_to = max(0, iy - ir), max(0, py - pr - 2)
        if top_to - top_from > 3:
            column = grad_y[top_from:top_to, x]
            idx = int(np.argmin(column))
            if column[idx] < -20:
                upper_x.append(x)
                upper_y.append(top_from + idx)
        bot_from, bot_to = min(h, py + pr + 2), min(h, iy + ir)
        if bot_to - bot_from > 3:
            column = grad_y[bot_from:bot_to, x]
            idx = int(np.argmax(column))
            if column[idx] > 20:
                lower_x.append(x)
                lower_y.append(bot_from + idx)
    return _fit_parabola(upper_x, upper_y), _fit_parabola(lower_x, lower_y)


def build_noise_mask(gray, pupil, iris, use_eyelids=True, use_lashes=True, use_reflections=True):
    gray = gray if gray.ndim == 2 else cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    mask = annulus_mask(gray.shape, pupil, iris)
    h, w = gray.shape
    yy, xx = np.mgrid[0:h, 0:w]
    info = {'upper_eyelid': False, 'lower_eyelid': False}
    if use_eyelids:
        upper, lower = eyelid_boundaries(gray, pupil, iris)
        if upper is not None and upper[0] >= -0.005:
            mask[yy < np.polyval(upper, xx)] = 0
            info['upper_eyelid'] = True
        if lower is not None and lower[0] <= 0.005:
            mask[yy > np.polyval(lower, xx)] = 0
            info['lower_eyelid'] = True
    region = gray[mask > 0]
    if region.size > 50:
        if use_lashes:
            dark_limit = min(np.percentile(region, 5), np.median(region) * 0.55)
            mask[(gray < dark_limit) & (mask > 0)] = 0
        if use_reflections:
            bright_limit = max(np.percentile(region, 99), 235)
            reflections = (gray >= bright_limit).astype(np.uint8)
            reflections = cv2.dilate(reflections, np.ones((5, 5), np.uint8))
            mask[reflections > 0] = 0
    info['valid_fraction'] = float((mask > 0).sum()) / max(1, int((annulus_mask(gray.shape, pupil, iris) > 0).sum()))
    return mask, info


def eye_noise_mask(gray, pupil, iris, seg_info=None):
    unet_mask = (seg_info or {}).get('_unet_iris_mask')
    if unet_mask is None or unet_mask.shape[:2] != gray.shape[:2]:
        mask, info = build_noise_mask(gray, pupil, iris)
        info['mask_source'] = 'heuristic'
        return mask, info
    mask, info = build_noise_mask(gray, pupil, iris, use_eyelids=False)
    annulus = annulus_mask(gray.shape, pupil, iris)
    mask = cv2.bitwise_and(mask, (unet_mask > 127).astype(np.uint8) * 255)
    total = max(1, int((annulus > 0).sum()))
    info = dict(info, valid_fraction=float((mask > 0).sum()) / total, mask_source='unet')
    return mask, info
