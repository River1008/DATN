import cv2
import numpy as np

R_MIN, R_MAX = 12, 42
MIN_CONTRAST = 6.0
ANGLES = list(range(-35, 36, 5)) + list(range(145, 216, 5)) + list(range(36, 145, 6))


def find_glint(gray):
    h, w = gray.shape
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    opened = cv2.morphologyEx(blur, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    tophat = cv2.subtract(blur, opened)
    mask = (tophat > 45).astype(np.uint8)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(mask)
    wide = cv2.GaussianBlur(gray, (0, 0), 6)
    best, best_score = None, None
    for i in range(1, n):
        area = stats[i, cv2.CC_STAT_AREA]
        cx, cy = cent[i]
        if area > 60 or not (0.2 * w < cx < 0.8 * w and 0.2 * h < cy < 0.8 * h):
            continue
        ring = wide[int(cy), int(cx)]
        if ring > 0.8 * float(np.median(gray)):
            continue
        score = ring + 0.25 * float(np.hypot(cx - w / 2, cy - h / 2))
        if best_score is None or score < best_score:
            best, best_score = (float(cx), float(cy)), score
    return best


def _profile(g, cx, cy, ang, radii):
    a = np.deg2rad(ang)
    xs = np.clip(cx + radii * np.cos(a), 0, g.shape[1] - 1)
    ys = np.clip(cy + radii * np.sin(a), 0, g.shape[0] - 1)
    return cv2.remap(g, xs.astype(np.float32).reshape(1, -1), ys.astype(np.float32).reshape(1, -1),
                     cv2.INTER_LINEAR)[0].astype(np.float32)


def segment(gray):
    h, w = gray.shape[:2]
    glint = find_glint(gray)
    if glint is None:
        return None
    g = cv2.inpaint(gray, cv2.dilate((gray > 235).astype(np.uint8) * 255, np.ones((5, 5), np.uint8)), 3, cv2.INPAINT_TELEA)
    g = cv2.GaussianBlur(g, (0, 0), 1.6)
    cx, cy = glint
    for _ in range(2):
        radii = np.arange(6, R_MAX + 6, 1.0)
        pts, rs, strong = [], [], []
        for ang in ANGLES:
            p = _profile(g, cx, cy, ang, radii)
            d = np.gradient(cv2.GaussianBlur(p.reshape(1, -1), (0, 0), 1.2)[0])
            sel = (radii >= R_MIN) & (radii <= R_MAX)
            idx = np.where(sel)[0]
            k = idx[int(np.argmax(d[idx]))]
            if d[k] < 1.2:
                continue
            a = np.deg2rad(ang)
            pts.append((cx + radii[k] * np.cos(a), cy + radii[k] * np.sin(a)))
            rs.append(radii[k])
            strong.append(float(d[k]))
        if len(rs) < 12:
            return None
        rs = np.asarray(rs)
        med = float(np.median(rs))
        keep = np.abs(rs - med) <= max(4.0, 0.2 * med)
        if keep.sum() < 10:
            return None
        P = np.asarray(pts)[keep]
        A = np.c_[2 * P[:, 0], 2 * P[:, 1], np.ones(len(P))]
        b = (P ** 2).sum(1)
        sol, *_ = np.linalg.lstsq(A, b, rcond=None)
        fx, fy = sol[0], sol[1]
        fr = float(np.sqrt(max(sol[2] + fx * fx + fy * fy, 0)))
        if np.hypot(fx - cx, fy - cy) <= 7 and R_MIN <= fr <= R_MAX:
            cx, cy, r = float(fx), float(fy), fr
        else:
            r = med
    yy, xx = np.ogrid[:h, :w]
    d2 = (xx - cx) ** 2 + (yy - cy) ** 2
    lower = yy > cy - 0.2 * r
    inside = g[(d2 < (0.85 * r) ** 2) & lower]
    outside = g[(d2 > (1.15 * r) ** 2) & (d2 < (1.6 * r) ** 2) & lower]
    if inside.size < 20 or outside.size < 20 or float(outside.mean() - inside.mean()) < MIN_CONTRAST:
        return None
    pr = 0.40 * r
    prof = []
    for ang in range(0, 360, 15):
        p = _profile(g, cx, cy, ang, np.arange(3, 0.7 * r, 0.5))
        prof.append(p)
    mean_prof = np.mean(prof, axis=0)
    dd = np.gradient(cv2.GaussianBlur(mean_prof.reshape(1, -1), (0, 0), 1.0)[0])
    j = int(np.argmax(dd))
    cand = 3 + 0.5 * j
    if dd[j] > 1.5 and 0.25 * r <= cand <= 0.6 * r:
        pr = cand
    return ((int(round(cx)), int(round(cy)), max(3, int(round(pr)))),
            (int(round(cx)), int(round(cy)), int(round(r))),
            {'glint': glint, 'edge_points': int(keep.sum())})
