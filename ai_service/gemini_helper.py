import json
import os
import time
from collections import Counter
from typing import List, Literal

import cv2
import numpy as np
from dotenv import load_dotenv
from pydantic import BaseModel, Field

try:
    from google import genai
    from google.genai import types as genai_types
except ImportError:
    genai = None
    genai_types = None

load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env'))

GEMINI_API_KEY = os.getenv('GEMINI_API_KEY', '')
GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-2.5-flash')
GEMINI_TIMEOUT_MS = int(os.getenv('GEMINI_TIMEOUT_MS', '4000'))
GEMINI_RETRIES = int(os.getenv('GEMINI_RETRIES', '1'))
GEMINI_ENABLED = bool(genai and GEMINI_API_KEY and GEMINI_API_KEY != 'your_gemini_api_key_here')
if not GEMINI_ENABLED:
    print('Thông báo: Gemini chưa cấu hình (GEMINI_API_KEY / google-genai). Dùng lớp kiểm tra cục bộ và phân tích log theo luật.')


class EyeQualitySignal(BaseModel):
    quality_ok: bool
    blur_risk: Literal['low', 'medium', 'high']
    eye_closed: bool
    screen_or_print_risk: Literal['low', 'medium', 'high']
    reason: str = Field(description='Lý do ngắn gọn bằng tiếng Việt')
    confidence_note: str = Field(description='Mức độ chắc chắn và giới hạn của đánh giá')


class SecurityReport(BaseModel):
    risk_level: Literal['Bình thường', 'Đáng ngờ', 'Cảnh báo đỏ']
    findings: List[str]
    recommendations: List[str]
    summary: str


EYE_PROMPT = (
    'Bạn là bộ sàng lọc chất lượng ảnh mắt cho hệ thống kiểm soát ra vào bằng mống mắt. '
    'Chỉ đánh giá ảnh: mờ, mắt nhắm, vùng mắt không rõ, dấu hiệu ảnh in hoặc màn hình hiển thị lại '
    '(viền màn hình, vân moiré, điểm ảnh, phản xạ phẳng). Không khẳng định chắc chắn là người thật. '
    'Trả lời theo đúng lược đồ JSON, lý do bằng tiếng Việt.'
)
LOG_PROMPT = (
    'Bạn là AI Security Copilot cho phòng thí nghiệm. Dữ liệu là nhật ký ra vào đã ẩn danh '
    '(mã nhân viên dạng NV#, không có tên). Tìm: chuỗi thất bại liên tiếp với cùng một mã, '
    'nghi giả mạo (SPOOFING_ATTEMPT), truy cập ngoài giờ (22h-6h), dò mã không tồn tại. '
    'Chỉ kết luận dựa trên dữ liệu được cung cấp, không bịa số liệu. Trả lời bằng tiếng Việt theo lược đồ JSON.'
)


def _structured_call(client, contents, schema):
    last_error = None
    for attempt in range(GEMINI_RETRIES + 1):
        try:
            response = client.models.generate_content(
                model=GEMINI_MODEL, contents=contents,
                config=genai_types.GenerateContentConfig(
                    response_mime_type='application/json', response_schema=schema, temperature=0))
            parsed = response.parsed
            if isinstance(parsed, BaseModel):
                return parsed.model_dump(), None
            return schema.model_validate_json(response.text).model_dump(), None
        except Exception as exc:
            last_error = f'{type(exc).__name__}: {exc}'
            time.sleep(0.3 * (attempt + 1))
    return None, last_error


def rule_based_log_report(records):
    records = [r for r in records if isinstance(r, dict)]
    actions = Counter(r.get('action') for r in records)
    denied_by_code = Counter(r.get('claimed') for r in records
                             if r.get('action') in ('ENTRY_DENIED', 'SPOOFING_ATTEMPT') and r.get('claimed'))
    night = [r for r in records if str(r.get('time', ''))[11:13].isdigit()
             and (int(str(r['time'])[11:13]) >= 22 or int(str(r['time'])[11:13]) < 6)]
    findings, recommendations = [], []
    if actions.get('SPOOFING_ATTEMPT'):
        findings.append(f"{actions['SPOOFING_ATTEMPT']} lượt bị đánh dấu nghi giả mạo.")
        recommendations.append('Xem lại các lượt SPOOFING_ATTEMPT và camera tại cửa tương ứng.')
    for code, count in denied_by_code.most_common():
        if count >= 3:
            findings.append(f'{code}: {count} lượt bị từ chối.')
            recommendations.append(f'Kiểm tra mẫu đăng ký của {code} (có thể cần đăng ký lại) hoặc khả năng bị mạo danh.')
    if night:
        findings.append(f'{len(night)} lượt truy cập trong khung 22h-6h.')
        recommendations.append('Đối chiếu các lượt ngoài giờ với lịch làm việc.')
    scans = [r for r in records if r.get('method') != 'PASSWORD']
    denied_scans = sum(1 for r in scans if r.get('action') != 'ENTRY_GRANTED')
    if len(scans) >= 10 and denied_scans / len(scans) >= 0.5:
        findings.append(f'Tỷ lệ từ chối cao: {denied_scans}/{len(scans)} lượt quét '
                        f'({100 * denied_scans / len(scans):.0f}%).')
        recommendations.append('Kiểm tra ánh sáng/camera tại cửa và chất lượng mẫu đăng ký; '
                               'tỷ lệ từ chối cao cũng có thể là dấu hiệu dò thử.')
    level ='Cảnh báo đỏ' if actions.get('SPOOFING_ATTEMPT', 0) >= 3 else ('Đáng ngờ' if findings else 'Bình thường')
    summary = (f"Đã kiểm tra {len(records)} bản ghi: {actions.get('ENTRY_GRANTED', 0)} cho phép, "
               f"{actions.get('ENTRY_DENIED', 0)} từ chối, {actions.get('SPOOFING_ATTEMPT', 0)} nghi giả mạo.")
    return {'risk_level': level, 'findings': findings or ['Không có mẫu bất thường theo các luật đã định.'],
            'recommendations': recommendations or ['Tiếp tục giám sát định kỳ.'], 'summary': summary}


def report_to_text(report):
    lines = [f"Mức rủi ro: {report['risk_level']}", report['summary'], '', 'Phát hiện:']
    lines += [f'- {item}' for item in report['findings']]
    lines += ['', 'Khuyến nghị:'] + [f'- {item}' for item in report['recommendations']]
    return '\n'.join(lines)


from core.ir_pad import is_nir_frame


class GeminiSecurityAssistant:
    def __init__(self):
        self.client = None
        self.model_name = GEMINI_MODEL
        if GEMINI_ENABLED:
            try:
                self.client = genai.Client(
                    api_key=GEMINI_API_KEY,
                    http_options=genai_types.HttpOptions(timeout=GEMINI_TIMEOUT_MS))
            except Exception as exc:
                print(f'Lỗi khởi tạo Gemini client: {exc}')
                self.client = None
        self.model = self.client

    def local_optical_liveness_check(self, image_array, full_frame=None, face_box=None):
        try:
            if image_array is None or image_array.size == 0:
                return {"is_valid": False, "reason": "Không thể nạp dữ liệu ảnh", "spoof_type": "INVALID"}

            if len(image_array.shape) == 3:
                gray = cv2.cvtColor(image_array, cv2.COLOR_BGR2GRAY)
            else:
                gray = image_array

            h, w = gray.shape
            if h < 40 or w < 40:
                return {"is_valid": False, "reason": "Độ phân giải mắt quá nhỏ để thẩm định an ninh", "spoof_type": "LOW_RES"}

            probe = full_frame if full_frame is not None else image_array
            nir = is_nir_frame(probe)
            ir_verdict = None
            if nir:
                from core import ir_pad
                ir_verdict, ir_reason = ir_pad.decide(ir_pad.extract(probe, face_box), ir_pad.load())
                if ir_verdict == 'spoof':
                    return {"is_valid": False, "reason": "CẢNH BÁO GIẢ MẠO (hồng ngoại): " + ir_reason,
                            "spoof_type": "IR_PAD", "nir": True, "ir_pad": ir_verdict}
            check_material_roi = None
            if full_frame is not None and face_box is not None:
                fx, fy, fw, fh = face_box
                check_material_roi = full_frame[fy:fy+fh, fx:fx+fw]
            elif len(image_array.shape) == 3:
                check_material_roi = image_array

            if not nir and check_material_roi is not None and check_material_roi.size > 0 and len(check_material_roi.shape) == 3:
                ycrcb = cv2.cvtColor(check_material_roi, cv2.COLOR_BGR2YCrCb)
                hsv = cv2.cvtColor(check_material_roi, cv2.COLOR_BGR2HSV)
                rh, rw = check_material_roi.shape[:2]
                
                skin_mask = (ycrcb[:,:,1] >= 126) & (ycrcb[:,:,1] <= 176) & (ycrcb[:,:,2] >= 75) & (ycrcb[:,:,2] <= 135) & \
                            ((hsv[:,:,0] <= 30) | (hsv[:,:,0] >= 165)) & (hsv[:,:,1] >= 18) & (hsv[:,:,1] <= 215) & (hsv[:,:,2] >= 32)
                skin_ratio = float(np.sum(skin_mask)) / float(rh * rw)

                gray_plastic = float(np.sum((hsv[:,:,1] < 16) & (hsv[:,:,2] >= 25) & (hsv[:,:,2] <= 210))) / float(rh * rw)
                unnatural_colors = float(np.sum(((hsv[:,:,0] >= 38) & (hsv[:,:,0] <= 165)) & (hsv[:,:,1] >= 65))) / float(rh * rw)

                if (skin_ratio < 0.04 and gray_plastic > 0.40) or unnatural_colors > 0.32:
                    return {
                        "is_valid": False,
                        "reason": "CẢNH BÁO GIẢ MẠO: Phát hiện vật thể nhân tạo hoặc không phải mô sinh học người (Hình nộm / Robot / Mắt giả)",
                        "spoof_type": "SYNTHETIC_OBJECT",
                        "metrics": {"skin_ratio": round(skin_ratio, 3), "gray_plastic": round(gray_plastic, 3)}
                    }

                cr_std = float(np.std(ycrcb[:, :, 1]))
                cb_std = float(np.std(ycrcb[:, :, 2]))
                if cr_std < 1.8 and cb_std < 1.8:
                    return {
                        "is_valid": False,
                        "reason": "CẢNH BÁO GIẢ MẠO: Phát hiện ảnh in đơn sắc hoặc bản photocopy đen trắng không có sắc thái sinh học",
                        "spoof_type": "PRINT_MONOCHROME",
                        "metrics": {"cr_std": round(cr_std, 2), "cb_std": round(cb_std, 2)}
                    }

            if full_frame is not None and face_box is not None:
                full_gray = cv2.cvtColor(full_frame, cv2.COLOR_BGR2GRAY) if len(full_frame.shape) == 3 else full_frame
                fh_img, fw_img = full_gray.shape
                fx, fy, fw, fh = face_box
                pad_x = int(fw * 0.75)
                pad_y = int(fh * 0.75)
                x1, y1 = max(0, fx - pad_x), max(0, fy - pad_y)
                x2, y2 = min(fw_img, fx + fw + pad_x), min(fh_img, fy + fh + pad_y)
                roi_ctx = full_gray[y1:y2, x1:x2]

                if roi_ctx.shape[0] > 40 and roi_ctx.shape[1] > 40:
                    edges = cv2.Canny(cv2.GaussianBlur(roi_ctx, (5, 5), 0), 45, 130)
                    min_len = int(min(fw, fh) * 0.75)
                    lines = cv2.HoughLinesP(edges, 1, np.pi/180, threshold=55, minLineLength=min_len, maxLineGap=12)
                    h_lines, v_lines = 0, 0
                    if lines is not None:
                        for l in lines:
                            xa, ya, xb, yb = l[0]
                            dx, dy = abs(xb - xa), abs(yb - ya)
                            if dx > dy * 3: h_lines += 1
                            elif dy > dx * 3: v_lines += 1

                    if (h_lines >= 4 and v_lines >= 4) or (h_lines + v_lines >= 8):
                        return {
                            "is_valid": False,
                            "reason": "CẢNH BÁO GIẢ MẠO: Phát hiện khung viền chữ nhật của màn hình điện thoại / máy tính hoặc mép ảnh in (Screen/Paper Frame Replay)",
                            "spoof_type": "SCREEN_REPLAY",
                            "metrics": {"h_lines": h_lines, "v_lines": v_lines}
                        }

            f = np.fft.fft2(gray)
            fshift = np.fft.fftshift(f)
            magnitude_spectrum = 20 * np.log(np.abs(fshift) + 1e-9)

            cy, cx = h // 2, w // 2
            r_mask = max(6, int(min(h, w) * 0.12))
            mag_high = magnitude_spectrum.copy()
            cv2.circle(mag_high, (cx, cy), r_mask, 0, -1)

            max_peak = float(np.max(mag_high))
            mean_val = float(np.mean(mag_high))
            std_val = float(np.std(mag_high))
            peak_ratio = (max_peak - mean_val) / (std_val + 1e-5)

            if (peak_ratio > 5.5 and max_peak > 245.0) or peak_ratio > 6.5:
                return {
                    "is_valid": False,
                    "reason": "CẢNH BÁO GIẢ MẠO: Phát hiện cấu trúc lưới pixel màn hình điện thoại / máy tính (Moiré screen pattern)",
                    "spoof_type": "SCREEN_REPLAY",
                    "metrics": {"fft_peak": round(max_peak, 1), "peak_ratio": round(peak_ratio, 2)}
                }

            _, bright_mask = cv2.threshold(gray, 245, 255, cv2.THRESH_BINARY)
            contours, _ = cv2.findContours(bright_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            glint_areas = [cv2.contourArea(c) for c in contours]

            max_glint_area = max(glint_areas) if glint_areas else 0
            eye_area = float(h * w)
            if max_glint_area > 3000 and (max_glint_area / eye_area) > 0.30:
                return {
                    "is_valid": False,
                    "reason": "CẢNH BÁO GIẢ MẠO: Bề mặt phản quang phẳng của giấy in ảnh bóng hoặc kính màn hình (Không có độ cong nhãn cầu 3D)",
                    "spoof_type": "PRINT_GLARE",
                    "metrics": {"glint_area": round(max_glint_area, 1), "glint_ratio": round(max_glint_area / eye_area, 3)}
                }

            min_val, max_val, _, _ = cv2.minMaxLoc(gray)
            dynamic_range = max_val - min_val

            if dynamic_range < 28 or (dynamic_range < 42 and min_val > 130):
                return {
                    "is_valid": False,
                    "reason": "CẢNH BÁO GIẢ MẠO: Dải tương phản hình ảnh quá phẳng (Đặc tính của ảnh photocopy hoặc bản in kém chất lượng)",
                    "spoof_type": "PRINT_FLAT_CONTRAST",
                    "metrics": {"dynamic_range": round(dynamic_range, 1), "min_luminance": round(min_val, 1)}
                }

            if len(image_array.shape) == 3:
                b_ch, g_ch, r_ch = cv2.split(image_array)
                blue_spike = float(np.mean(b_ch)) / (float(np.mean(r_ch)) + float(np.mean(g_ch)) + 1e-5)
                if blue_spike > 0.65:
                    return {
                        "is_valid": False,
                        "reason": "CẢNH BÁO GIẢ MẠO: Quang phổ phát xạ ánh sáng xanh lam bất thường của đèn nền màn hình LED/OLED",
                        "spoof_type": "SCREEN_REPLAY",
                        "metrics": {"blue_ratio": round(blue_spike, 3)}
                    }

            return {
                "is_valid": True, "nir": nir, "ir_pad": ir_verdict,
                "reason": "Mắt sinh học thực thể trực diện (Phản xạ giác mạc 3D tự nhiên & Không có vân Moiré màn hình)",
                "spoof_type": "GENUINE",
                "metrics": {
                    "fft_peak": round(max_peak, 1),
                    "peak_ratio": round(peak_ratio, 2),
                    "dynamic_range": round(dynamic_range, 1)
                }
            }

        except Exception:
            return {
                "is_valid": False,
                "spoof_detected": False,
                "reason": "Không thể kiểm tra độ sống của mắt. Vui lòng giữ yên và chụp lại.",
                "spoof_type": "LIVENESS_CHECK_ERROR"
            }

    def gemini_eye_signal(self, image_array):
        if self.client is None:
            return None, 'Gemini chưa cấu hình'
        ok, buffer = cv2.imencode('.jpg', image_array, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            return None, 'Không mã hóa được ảnh'
        contents = [genai_types.Part.from_bytes(data=buffer.tobytes(), mime_type='image/jpeg'), EYE_PROMPT]
        return _structured_call(self.client, contents, EyeQualitySignal)

    def check_eye_liveness_and_quality(self, image_array, full_frame=None, face_box=None):
        local_result = self.local_optical_liveness_check(image_array, full_frame, face_box)
        if not local_result['is_valid']:
            return local_result
        signal, error = self.gemini_eye_signal(image_array)
        result = dict(local_result)
        result['gemini'] = signal if signal is not None else {'available': False, 'error': error}
        if signal is not None and (not signal['quality_ok'] or signal['eye_closed']
                                   or signal['screen_or_print_risk'] == 'high'):
            result.update(is_valid=False,
                          spoof_detected=signal['screen_or_print_risk'] == 'high',
                          spoof_type='GEMINI_SPOOF_RISK' if signal['screen_or_print_risk'] == 'high' else 'GEMINI_QUALITY',
                          reason=f"Gemini yêu cầu chụp lại: {signal['reason']}")
        return result

    def analyze_security_logs(self, logs):
        records = logs if isinstance(logs, list) else []
        if self.client is not None:
            payload = json.dumps(logs, ensure_ascii=False) if not isinstance(logs, str) else logs
            report, error = _structured_call(self.client, [LOG_PROMPT, payload], SecurityReport)
            if report is not None:
                return {'source': 'gemini', 'model': self.model_name, 'report': report, 'text': report_to_text(report)}
            fallback = rule_based_log_report(records)
            return {'source': 'rule_based', 'report': fallback, 'text': report_to_text(fallback),
                    'error': f'Gemini lỗi, đã dùng phân tích theo luật ({error})'}
        fallback = rule_based_log_report(records)
        return {'source': 'rule_based', 'report': fallback, 'text': report_to_text(fallback)}


if __name__ == "__main__":
    print("Kiểm thử GeminiSecurityAssistant độc lập...")
    assistant = GeminiSecurityAssistant()
    test_img = np.zeros((200, 200, 3), dtype=np.uint8)
    cv2.circle(test_img, (100, 100), 40, (150, 150, 150), -1)
    cv2.circle(test_img, (100, 100), 15, (10, 10, 10), -1)
    cv2.circle(test_img, (95, 95), 3, (255, 255, 255), -1)
    print("Kết quả:", assistant.check_eye_liveness_and_quality(test_img))
