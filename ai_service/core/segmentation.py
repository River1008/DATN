import cv2
import numpy as np
import os

from core import config

class IrisSegmenter:
    def __init__(self, unet_model_path=None):
        face_path = os.path.join(cv2.data.haarcascades, 'haarcascade_frontalface_default.xml')
        face_alt_path = os.path.join(cv2.data.haarcascades, 'haarcascade_frontalface_alt2.xml')
        eye_path = os.path.join(cv2.data.haarcascades, 'haarcascade_eye.xml')
        eye_tree_path = os.path.join(cv2.data.haarcascades, 'haarcascade_eye_tree_eyeglasses.xml')
        
        self.face_cascade = cv2.CascadeClassifier(face_path)
        self.face_alt_cascade = cv2.CascadeClassifier(face_alt_path)
        self.eye_cascade = cv2.CascadeClassifier(eye_path)
        self.eye_tree_cascade = cv2.CascadeClassifier(eye_tree_path)
        self.clahe = cv2.createCLAHE(clipLimit=2.8, tileGridSize=(8, 8))
        self.last_face_box = None
        self.last_segment_info = {}
        self.unet, self.unet_meta = None, None
        if unet_model_path is None:
            seg = config.ACTIVE_MODEL.get('segmentation', {})
            unet_model_path = seg.get('path') if seg.get('type') == 'unet' else None
        try:
            from core.unet import load_unet
            if unet_model_path:
                self.unet, self.unet_meta = load_unet(unet_model_path)
        except Exception as exc:
            print(f'[IrisSegmenter] Không nạp được U-Net, dùng Hough/Daugman: {exc}')
            self.unet, self.unet_meta = None, None

    def detect_face(self, gray, min_face=None):
        cascades = (self.face_cascade, self.face_alt_cascade)
        if min_face and min_face > 64:
            scale = 56.0 / float(min_face)
            small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            sh = small.shape[0]
            for source in (small, self.clahe.apply(small)):
                for cascade in cascades:
                    if cascade.empty():
                        continue
                    faces = cascade.detectMultiScale(source, scaleFactor=1.1, minNeighbors=4, minSize=(48, 48))
                    valid = [f for f in faces if not (f[1] > sh * 0.65 and f[3] < sh * 0.28)]
                    if valid:
                        boxes = [tuple(int(round(v / scale)) for v in face) for face in valid]
                        return sorted(boxes, key=lambda face: face[2] * face[3], reverse=True)
            return []
        h, w = gray.shape[:2]
        for source in (gray, self.clahe.apply(gray)):
            for cascade in cascades:
                if cascade.empty():
                    continue
                faces = cascade.detectMultiScale(
                    source, scaleFactor=1.1, minNeighbors=4, minSize=(40, 40)
                )
                if len(faces):
                    valid = [f for f in faces if not (f[1] > h * 0.65 and f[3] < h * 0.28)]
                    if valid:
                        return sorted(valid, key=lambda face: face[2] * face[3], reverse=True)

        enlarged = cv2.resize(gray, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC)
        eh, ew = enlarged.shape[:2]
        for cascade in cascades:
            if cascade.empty():
                continue
            faces = cascade.detectMultiScale(
                enlarged, scaleFactor=1.1, minNeighbors=4, minSize=(50, 50)
            )
            if len(faces):
                valid = [f for f in faces if not (f[1] > eh * 0.65 and f[3] < eh * 0.28)]
                if valid:
                    scaled = [tuple(int(round(value / 1.5)) for value in face) for face in valid]
                    return sorted(scaled, key=lambda face: face[2] * face[3], reverse=True)
        return []

    def compute_skin_ratio(self, bgr_image):
        if bgr_image is None or bgr_image.size == 0:
            return 0.0
        hsv = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2HSV)
        ycrcb = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2YCrCb)
        
        skin_ycrcb = (ycrcb[:,:,1] >= 126) & (ycrcb[:,:,1] <= 176) & (ycrcb[:,:,2] >= 75) & (ycrcb[:,:,2] <= 135)
        skin_hsv = ((hsv[:,:,0] <= 30) | (hsv[:,:,0] >= 165)) & (hsv[:,:,1] >= 18) & (hsv[:,:,1] <= 215) & (hsv[:,:,2] >= 32)
        skin_mask = skin_ycrcb & skin_hsv
        return float(np.sum(skin_mask)) / float(bgr_image.shape[0] * bgr_image.shape[1])

    def detect_eye_candidates(self, image, face_box=None, closeup=False):
        try:
            from core.ir_pad import is_nir_frame
            self.nir_hint = bool(is_nir_frame(image))
        except Exception:
            self.nir_hint = False
        """
        Tìm tất cả các mắt trong khung hình (cả mắt trái và mắt phải, từ xa đến gần).
        Mỗi mắt được tự động cắt, phóng đại chuẩn hóa lên 256x256 HD và tăng cường tương phản.
        """
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image.copy()
            image = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

        h_orig, w_orig = gray.shape
        candidates = []

        self.last_face_box = None
        faces = [] if closeup else ([face_box] if face_box is not None else self.detect_face(gray))

        if len(faces) > 0:
            faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
            self.last_face_box = faces[0]
            (fx, fy, fw, fh) = faces[0]

            ey1 = max(0, fy + int(fh * 0.16))
            ey2 = min(h_orig, fy + int(fh * 0.62))
            ex1 = max(0, fx + int(fw * 0.06))
            ex2 = min(w_orig, fx + int(fw * 0.94))

            face_eyes_roi = gray[ey1:ey2, ex1:ex2]

            eyes = self.eye_tree_cascade.detectMultiScale(face_eyes_roi, scaleFactor=1.05, minNeighbors=3, minSize=(16, 16))
            if len(eyes) == 0:
                eyes = self.eye_cascade.detectMultiScale(face_eyes_roi, scaleFactor=1.06, minNeighbors=3, minSize=(16, 16))
            if len(eyes) == 0:
                enhanced_roi = self.clahe.apply(face_eyes_roi)
                eyes = self.eye_tree_cascade.detectMultiScale(
                    enhanced_roi, scaleFactor=1.05, minNeighbors=3, minSize=(14, 14)
                )
                if len(eyes) == 0:
                    eyes = self.eye_cascade.detectMultiScale(
                        enhanced_roi, scaleFactor=1.06, minNeighbors=3, minSize=(14, 14)
                    )

            if len(eyes) > 0:
                eyes = sorted(eyes, key=lambda e: e[0])
                for (ex, ey, ew, eh) in eyes[:2]:
                    abs_x = ex1 + ex
                    abs_y = ey1 + ey

                    pad_w = int(ew * 0.35)
                    pad_h = int(eh * 0.30)

                    cx1 = max(0, abs_x - pad_w)
                    cy1 = max(0, abs_y - pad_h)
                    cx2 = min(w_orig, abs_x + ew + pad_w)
                    cy2 = min(h_orig, abs_y + eh + pad_h)

                    crop = image[cy1:cy2, cx1:cx2]
                    if crop.size > 0:
                        candidates.append((crop, (cx1, cy1, cx2 - cx1, cy2 - cy1)))

            if len(candidates) < 2:
                eye_top = max(0, fy + int(fh * 0.25))
                eye_bottom = min(h_orig, fy + int(fh * 0.58))
                for eye_left, eye_right in ((0.05, 0.50), (0.50, 0.95)):
                    crop_x1 = max(0, fx + int(fw * eye_left))
                    crop_x2 = min(w_orig, fx + int(fw * eye_right))
                    eye_center_x = fx + fw * ((eye_left + eye_right) / 2)
                    already_detected = any(
                        abs((offset[0] + offset[2] / 2) - eye_center_x) < fw * 0.18
                        for _, offset in candidates
                    )
                    if already_detected:
                        continue
                    crop = image[eye_top:eye_bottom, crop_x1:crop_x2]
                    if crop.size > 0:
                        candidates.append((crop, (crop_x1, eye_top, crop_x2 - crop_x1, eye_bottom - eye_top)))

        skin_coverage = self.compute_skin_ratio(image)
        if len(candidates) == 0 and self.last_face_box is None and skin_coverage >= 0.05:
            direct_eyes = self.eye_tree_cascade.detectMultiScale(
                gray, 
                scaleFactor=1.05, 
                minNeighbors=3, 
                minSize=(24, 24),
                maxSize=(w_orig, h_orig)
            )
            if len(direct_eyes) == 0:
                direct_eyes = self.eye_cascade.detectMultiScale(
                    gray, 
                    scaleFactor=1.05, 
                    minNeighbors=5,
                    minSize=(24, 24),
                    maxSize=(w_orig, h_orig)
                )

            if len(direct_eyes) > 0:
                for (x, y, w, h) in sorted(direct_eyes, key=lambda e: e[2]*e[3], reverse=True)[:2]:
                    pad_w = int(w * 0.35)
                    pad_h = int(h * 0.30)
                    x1 = max(0, x - pad_w)
                    y1 = max(0, y - pad_h)
                    x2 = min(w_orig, x + w + pad_w)
                    y2 = min(h_orig, y + h + pad_h)
                    crop = image[y1:y2, x1:x2]
                    if crop.size > 0:
                        candidates.append((crop, (x1, y1, x2 - x1, y2 - y1)))

        if len(candidates) == 0 and self.last_face_box is None and skin_coverage >= 0.08:
            macro_scale = min(1.0, 320.0 / max(h_orig, w_orig))
            macro_gray = gray if macro_scale == 1.0 else cv2.resize(
                gray,
                (max(1, int(round(w_orig * macro_scale))), max(1, int(round(h_orig * macro_scale)))),
                interpolation=cv2.INTER_AREA
            )
            blurred_full = cv2.GaussianBlur(macro_gray, (9, 9), 0)
            circles = cv2.HoughCircles(
                blurred_full, cv2.HOUGH_GRADIENT, dp=1.2,
                minDist=max(30, int(round(80 * macro_scale))),
                param1=50, param2=22,
                minRadius=max(8, int(round(h_orig * 0.08 * macro_scale))),
                maxRadius=max(16, int(round(h_orig * 0.45 * macro_scale)))
            )
            if circles is not None:
                circles = np.round(circles[0, :]).astype("int")
                for (small_cx, small_cy, small_cr) in circles[:4]:
                    cx = int(round(small_cx / macro_scale))
                    cy = int(round(small_cy / macro_scale))
                    cr = max(1, int(round(small_cr / macro_scale)))
                    roi_center = gray[max(0, cy - cr//2):min(h_orig, cy + cr//2), max(0, cx - cr//2):min(w_orig, cx + cr//2)]
                    if roi_center.size > 0 and np.min(roi_center) < 80:
                        pad = int(cr * 2.0)
                        x1 = max(0, cx - pad)
                        y1 = max(0, cy - pad)
                        x2 = min(w_orig, cx + pad)
                        y2 = min(h_orig, cy + pad)
                        crop = image[y1:y2, x1:x2]
                        if crop.size > 0:
                            candidates.append((crop, (x1, y1, x2 - x1, y2 - y1)))

        results = []
        for (crop, offset) in candidates:
            crop_hd = cv2.resize(crop, (256, 256), interpolation=cv2.INTER_CUBIC)
            crop_gray = cv2.cvtColor(crop_hd, cv2.COLOR_BGR2GRAY)
            crop_enhanced = self.clahe.apply(crop_gray)
            results.append((crop_enhanced, crop_hd, offset))

        return results

    def validate_eye_structure(self, crop_enhanced, crop_color_hd=None):
        h, w = crop_enhanced.shape[:2]

        is_color_frame = (crop_color_hd is not None and len(crop_color_hd.shape) == 3)

        if is_color_frame:
            b_ch, g_ch, r_ch = cv2.split(crop_color_hd)
            is_truly_color = (float(np.mean(np.abs(r_ch.astype(float) - b_ch.astype(float)))) > 4.0)
            if is_truly_color:
                ycrcb = cv2.cvtColor(crop_color_hd, cv2.COLOR_BGR2YCrCb)
                hsv = cv2.cvtColor(crop_color_hd, cv2.COLOR_BGR2HSV)
                skin_mask = (ycrcb[:,:,1] >= 126) & (ycrcb[:,:,1] <= 176) & (ycrcb[:,:,2] >= 75) & (ycrcb[:,:,2] <= 135) & \
                            ((hsv[:,:,0] <= 30) | (hsv[:,:,0] >= 165)) & (hsv[:,:,1] >= 18) & (hsv[:,:,1] <= 215) & (hsv[:,:,2] >= 32)
                total_skin = np.sum(skin_mask) / float(h * w)
                if total_skin < 0.015:
                    return False

        cy1, cy2 = int(h * 0.16), int(h * 0.84)
        cx1, cx2 = int(w * 0.16), int(w * 0.84)
        center = crop_enhanced[cy1:cy2, cx1:cx2]
        min_val, max_val, min_loc, _ = cv2.minMaxLoc(center)

        if min_val > 92 or (max_val - min_val) < 22:
            return False

        thresh_val = min(min_val + 38, 98)
        _, dark_mask = cv2.threshold(center, thresh_val, 255, cv2.THRESH_BINARY_INV)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_OPEN, kernel)

        contours, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return False

        best_cnt = max(contours, key=cv2.contourArea)
        area = cv2.contourArea(best_cnt)
        perimeter = cv2.arcLength(best_cnt, True)
        bx, by, bw, bh = cv2.boundingRect(best_cnt)
        aspect_ratio = float(bh) / max(1, bw)
        circularity = 4.0 * np.pi * area / max(1.0, perimeter * perimeter)

        hull = cv2.convexHull(best_cnt)
        hull_area = cv2.contourArea(hull)
        solidity = area / max(1.0, hull_area)

        if area < 40 or bh < 7 or bw < 7 or aspect_ratio < 0.28 or aspect_ratio > 3.2 or circularity < 0.10 or solidity < 0.35:
            return False

        return True

    MAX_CENTER_OFFSET = 0.20

    @classmethod
    def center_plausible(cls, pupil, w, h):
        return float(np.hypot(pupil[0] - w / 2.0, pupil[1] - h / 2.0)) <= cls.MAX_CENTER_OFFSET * max(w, h)

    def segment_single_hd(self, crop_enhanced, offset):
        h, w = crop_enhanced.shape
        if getattr(self, 'nir_hint', False):
            from core.nir_segment import segment as nir_segment
            nir = nir_segment(crop_enhanced)
            if nir is not None:
                pupil_c, iris_c, nir_info = nir
                self.last_segment_info = {'iris_method': 'nir_glint', 'pupil_method': 'nir_glint',
                                          'iris_pupil_ratio': float(iris_c[2]) / max(1, pupil_c[2])}
                return self._finish_segment(crop_enhanced, offset, pupil_c, iris_c)
        if self.unet is not None:
            from core.unet import circles_from_masks, predict_masks
            masks = predict_masks(self.unet, crop_enhanced)
            circles = circles_from_masks(masks['iris'], masks['pupil'], gray=crop_enhanced)
            if circles is not None and not self.center_plausible(circles[0], w, h):
                circles = None
            if circles is not None:
                (pupil_cx, pupil_cy, pupil_r), (iris_cx, iris_cy, iris_r) = circles
                from core.unet import largest_hole
                pupil_src = masks['pupil'] if masks['pupil'] is not None else largest_hole(masks['iris'] > 127)
                pupil_labeled = int((pupil_src > 0).sum()) >= 20
                self.last_segment_info = {'iris_method': 'unet',
                                          'pupil_method': 'unet' if pupil_labeled else 'daugman_in_unet_iris',
                                          'iris_pupil_ratio': float(iris_r) / max(1, pupil_r),
                                          '_unet_iris_mask': masks['iris']}
                return self._finish_segment(crop_enhanced, offset, (pupil_cx, pupil_cy, pupil_r),
                                            (iris_cx, iris_cy, iris_r))
        blurred = cv2.GaussianBlur(crop_enhanced, (7, 7), 0)

        margin_x = int(w * 0.18)
        margin_y = int(h * 0.18)
        center_roi = blurred[margin_y:h-margin_y, margin_x:w-margin_x]

        min_val, _, _, _ = cv2.minMaxLoc(center_roi)
        dark_thresh = min(min_val + 38, 85)
        _, dark_mask = cv2.threshold(center_roi, dark_thresh, 255, cv2.THRESH_BINARY_INV)

        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_OPEN, kernel)

        contours, _ = cv2.findContours(dark_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        pupil_cx = w // 2
        pupil_cy = h // 2
        pupil_r = 26
        found_pupil = False

        if len(contours) > 0:
            best_cnt = max(contours, key=cv2.contourArea)
            area = cv2.contourArea(best_cnt)
            if area > 60:
                M = cv2.moments(best_cnt)
                if M["m00"] > 0:
                    pupil_cx = int(M["m10"] / M["m00"]) + margin_x
                    pupil_cy = int(M["m01"] / M["m00"]) + margin_y
                    pupil_r = int(np.sqrt(area / np.pi))
                    pupil_r = max(8, min(pupil_r, int(min(h, w) * .28)))
                    found_pupil = True

        pupils = cv2.HoughCircles(
            blurred, cv2.HOUGH_GRADIENT, dp=1.1, minDist=25,
            param1=50, param2=10, minRadius=max(7, pupil_r - 8), maxRadius=min(76, pupil_r + 10)
        )
        if pupils is not None:
            pupils = np.round(pupils[0, :]).astype("int")
            best_dist = float('inf')
            for (px, py, pr) in pupils:
                d = np.hypot(px - pupil_cx, py - pupil_cy)
                if d < best_dist and d < 22:
                    best_dist = d
                    pupil_cx, pupil_cy, pupil_r = px, py, pr
                    found_pupil = True

        if not found_pupil:
            return None

        expected_iris_r = int(pupil_r * config.IRIS_PUPIL_RATIO)
        irises = cv2.HoughCircles(
            blurred, cv2.HOUGH_GRADIENT, dp=1.1, minDist=30,
            param1=50, param2=12, minRadius=max(pupil_r + 8, min(105, expected_iris_r - 20)), maxRadius=min(123, expected_iris_r + 25)
        )

        iris_cx = pupil_cx
        iris_cy = pupil_cy
        iris_r = expected_iris_r

        iris_method = 'ratio_fallback'
        if irises is not None:
            irises = np.round(irises[0, :]).astype("int")
            best_d = float('inf')
            for (ix, iy, ir) in irises:
                d = np.hypot(ix - pupil_cx, iy - pupil_cy)
                if d < best_d and d < 20:
                    best_d = d
                    iris_cx, iris_cy, iris_r = ix, iy, ir
                    iris_method = 'hough'

        if iris_method == 'ratio_fallback':
            refined = self.integro_differential_radius(blurred, (pupil_cx, pupil_cy), pupil_r)
            if refined is not None:
                iris_r = refined
                iris_method = 'integro_differential'
        self.last_segment_info = {'iris_method': iris_method,
                                  'iris_pupil_ratio': float(iris_r) / max(1, pupil_r)}
        return self._finish_segment(crop_enhanced, offset, (pupil_cx, pupil_cy, pupil_r), (iris_cx, iris_cy, iris_r))

    @staticmethod
    def _finish_segment(crop_enhanced, offset, pupil_hd, iris_hd):
        h, w = crop_enhanced.shape
        (pupil_cx, pupil_cy, pupil_r), (iris_cx, iris_cy, iris_r) = pupil_hd, iris_hd
        ox, oy, ow, oh = offset
        scale_x = ow / float(w)
        scale_y = oh / float(h)

        orig_pupil = (int(pupil_cx * scale_x + ox), int(pupil_cy * scale_y + oy), int(pupil_r * scale_x))
        orig_iris = (int(iris_cx * scale_x + ox), int(iris_cy * scale_y + oy), int(iris_r * scale_x))

        pupil_hd = (pupil_cx, pupil_cy, pupil_r)
        iris_hd = (iris_cx, iris_cy, iris_r)

        return pupil_hd, iris_hd, crop_enhanced, orig_pupil, orig_iris

    @staticmethod
    def integro_differential_radius(gray, center, pupil_r, min_ratio=1.6, max_ratio=4.0, sigma=2.0):
        h, w = gray.shape[:2]
        cx, cy = center
        r_min = int(max(pupil_r + 4, pupil_r * min_ratio))
        r_max = int(min(pupil_r * max_ratio, min(cx, cy, w - cx, h - cy) - 1, 125))
        if r_max - r_min < 6:
            return None
        angles = np.concatenate([np.linspace(-np.pi / 4, np.pi / 4, 32),
                                 np.linspace(3 * np.pi / 4, 5 * np.pi / 4, 32)])
        radii = np.arange(r_min, r_max)
        xs = (cx + radii[:, None] * np.cos(angles)[None, :]).astype(np.float32)
        ys = (cy + radii[:, None] * np.sin(angles)[None, :]).astype(np.float32)
        samples = cv2.remap(gray, xs, ys, cv2.INTER_LINEAR)
        profile = samples.mean(axis=1).astype(np.float64)
        derivative = np.diff(profile)
        kernel = cv2.getGaussianKernel(int(6 * sigma + 1), sigma).flatten()
        smooth = np.convolve(derivative, kernel, mode='same')
        start = (len(smooth) - len(derivative)) // 2
        smooth = smooth[start:start + len(derivative)]
        idx = int(np.argmax(smooth))
        if smooth[idx] <= 0 or smooth[idx] < 1.5 * (np.std(smooth) + 1e-6):
            return None
        return int(radii[idx + 1])

    def segment_all(self, image, face_box=None, closeup=False):
        candidates = self.detect_eye_candidates(image, face_box, closeup=closeup)
        results = []
        for (crop_enhanced, crop_color_hd, offset) in candidates:
            if not self.validate_eye_structure(crop_enhanced, crop_color_hd):
                continue
            res = self.segment_single_hd(crop_enhanced, offset)
            if res is not None:
                pupil_hd, iris_hd, crop_enh, op, oi = res
                results.append((pupil_hd, iris_hd, crop_enh, op, oi, crop_color_hd, dict(self.last_segment_info)))
        return results

    def enrollment_capture(self, image):
        eyes = self.segment_all(image)
        face_box = self.last_face_box
        accepted, message = self._enrollment_quality(image, eyes)
        if not accepted and face_box is not None:
            close_eyes = self.segment_all(image, closeup=True)
            self.last_face_box = face_box
            close_accepted, close_message = self._enrollment_quality(image, close_eyes)
            if close_accepted or not eyes:
                return close_accepted, close_message
        return accepted, message

    def _enrollment_quality(self, image, eyes):
        if not eyes:
            return [], 'Chưa thấy đồng tử và vùng mống mắt mở rõ. Để mắt trong khung, giữ yên và thêm ánh sáng phía trước; không cần thấy đủ khuôn mặt.'
        ranked = []
        saw_large_eye = False
        saw_well_lit_eye = False
        for eye in eyes:
            x, y, radius = eye[4]
            if radius < 9:
                continue
            saw_large_eye = True
            height, width = image.shape[:2]
            if x-radius < 0 or y-radius < 0 or x+radius > width or y+radius > height:
                continue
            crop = image[y-radius:y+radius, x-radius:x+radius]
            if crop.size == 0:
                continue
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            light = float(np.mean(gray))
            sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
            if 20 <= light <= 240:
                saw_well_lit_eye = True
            if 20 <= light <= 240 and sharpness >= 12:
                ranked.append((sharpness, eye))
        if not ranked:
            if not saw_large_eye:
                return [], 'Vùng mống mắt còn quá nhỏ. Lại gần nhẹ cho đến khi camera thấy rõ mắt, không cần dí sát.'
            if not saw_well_lit_eye:
                return [], 'Đặt trọn vùng mắt trong khung và thêm ánh sáng dịu phía trước; tránh ngược sáng hoặc đèn chiếu thẳng vào mắt.'
            return [], 'Mắt đã vào khung nhưng ảnh chưa nét. Giữ yên để camera lấy nét; nếu đang dí sát hãy lùi nhẹ, không đưa mắt sát hơn.'
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        return [eye for _, eye in ranked], 'Vùng mắt rõ, có thể dùng để đăng ký.'

    def segment(self, image):
        all_res = self.segment_all(image)
        if len(all_res) > 0:
            p_hd, i_hd, crop_enh, op, oi = all_res[0][:5]
            return op, oi
        return (image.shape[1]//2, image.shape[0]//2, 20), (image.shape[1]//2, image.shape[0]//2, 50)
