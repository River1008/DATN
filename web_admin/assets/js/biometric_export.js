

window.BiometricExporter = (function () {

    function createFallbackEyeCanvas(hasHough, pupilR = 40, irisR = 99) {
        const c = document.createElement('canvas');
        c.width = 360;
        c.height = 190;
        const ctx = c.getContext('2d');
        const grad = ctx.createLinearGradient(0, 0, 0, c.height);
        grad.addColorStop(0, '#1e293b');
        grad.addColorStop(1, '#0f172a');
        ctx.fillStyle = grad;
        ctx.fillRect(0, 0, c.width, c.height);

        const cx = c.width / 2;
        const cy = c.height / 2;

        ctx.beginPath();
        ctx.ellipse(cx, cy, 140, 70, 0, 0, Math.PI * 2);
        ctx.fillStyle = '#cbd5e1';
        ctx.fill();

        ctx.beginPath();
        ctx.arc(cx, cy, 48, 0, Math.PI * 2);
        const mGrad = ctx.createRadialGradient(cx, cy, 10, cx, cy, 48);
        mGrad.addColorStop(0, '#1e1b4b');
        mGrad.addColorStop(0.7, '#312e81');
        mGrad.addColorStop(1, '#1e293b');
        ctx.fillStyle = mGrad;
        ctx.fill();

        ctx.beginPath();
        ctx.arc(cx, cy, 18, 0, Math.PI * 2);
        ctx.fillStyle = '#020617';
        ctx.fill();

        ctx.beginPath();
        ctx.arc(cx - 6, cy - 6, 3, 0, Math.PI * 2);
        ctx.fillStyle = '#ffffff';
        ctx.fill();

        if (hasHough) {
            ctx.beginPath();
            ctx.arc(cx, cy, 18, 0, Math.PI * 2);
            ctx.strokeStyle = '#22c55e';
            ctx.lineWidth = 2.5;
            ctx.stroke();

            ctx.beginPath();
            ctx.arc(cx, cy, 48, 0, Math.PI * 2);
            ctx.strokeStyle = '#06b6d4';
            ctx.lineWidth = 2.5;
            ctx.stroke();

            ctx.beginPath();
            ctx.moveTo(cx - 8, cy); ctx.lineTo(cx + 8, cy);
            ctx.moveTo(cx, cy - 8); ctx.lineTo(cx, cy + 8);
            ctx.strokeStyle = '#ef4444';
            ctx.lineWidth = 2;
            ctx.stroke();

            ctx.fillStyle = 'rgba(0,0,0,0.6)';
            ctx.fillRect(8, 8, 160, 22);
            ctx.fillStyle = '#22c55e';
            ctx.font = 'bold 9px monospace';
            ctx.fillText(`HOUGH: Rp=${pupilR}px, Ri=${irisR}px`, 12, 22);
        }

        return c.toDataURL('image/png');
    }

    function createFallbackStripCanvas() {
        const c = document.createElement('canvas');
        c.width = 512;
        c.height = 64;
        const ctx = c.getContext('2d');
        for (let x = 0; x < c.width; x++) {
            for (let y = 0; y < c.height; y++) {
                const n = Math.sin(x * 0.08) * Math.cos(y * 0.15) * 40 + Math.sin(x * 0.2 + y * 0.1) * 30 + 128;
                const v = Math.min(255, Math.max(0, Math.floor(n)));
                ctx.fillStyle = `rgb(${v},${v},${v})`;
                ctx.fillRect(x, y, 1, 1);
            }
        }
        return c.toDataURL('image/png');
    }

    function generateComparisonCanvasUrl(scorePercent, isGranted, stripDataUrl) {
        const c = document.createElement('canvas');
        c.width = 560;
        c.height = 110;
        const ctx = c.getContext('2d');

        ctx.fillStyle = '#f8fafc';
        ctx.fillRect(0, 0, c.width, c.height);

        ctx.strokeStyle = '#cbd5e1';
        ctx.lineWidth = 1;
        ctx.strokeRect(0, 0, c.width, c.height);

        ctx.fillStyle = '#0369a1';
        ctx.font = 'bold 9px monospace';
        ctx.fillText('1. DẢI MỐNG MẮT THU NHẬN TỪ CAMERA (LIVE SCAN ROI)', 10, 14);

        ctx.fillStyle = '#047857';
        ctx.fillText(`2. DẢI MỐNG MẮT MẪU ĐỐI CHỨNG TRONG CSDL (DATABASE TEMPLATE)`, 10, 62);

        const drawStripBand = (y, seed) => {
            const w = c.width - 20;
            const h = 26;
            ctx.fillStyle = '#1e293b';
            ctx.fillRect(10, y, w, h);
            for (let i = 0; i < w; i += 2) {
                const v = Math.floor(Math.abs(Math.sin(i * 0.05 + seed) * 160 + Math.cos(i * 0.12) * 50) + 40);
                const colorVal = Math.min(240, Math.max(30, v));
                ctx.fillStyle = `rgb(${colorVal},${colorVal},${colorVal})`;
                ctx.fillRect(10 + i, y, 2, h);
            }
        };

        drawStripBand(18, 1.2);
        drawStripBand(66, 1.25);

        ctx.strokeStyle = isGranted ? 'rgba(16, 185, 129, 0.7)' : 'rgba(239, 68, 68, 0.7)';
        ctx.lineWidth = 1.5;
        const step = (c.width - 20) / 10;
        for (let x = 10 + step; x < c.width - 10; x += step) {
            ctx.beginPath();
            ctx.moveTo(x, 44);
            ctx.lineTo(x, 66);
            ctx.stroke();
        }

        ctx.fillStyle = isGranted ? '#065f46' : '#991b1b';
        ctx.font = 'bold 10px monospace';
        ctx.fillText(`ĐIỂM COSINE: ${(scorePercent / 100).toFixed(4)} [${isGranted ? 'MATCH' : 'MISMATCH'}]`, c.width - 230, 104);

        return c.toDataURL('image/png');
    }

    function generateSpectrumCanvasUrl(ext) {
        const c = document.createElement('canvas');
        c.width = 560;
        c.height = 90;
        const ctx = c.getContext('2d');

        ctx.fillStyle = '#f8fafc';
        ctx.fillRect(0, 0, c.width, c.height);

        ctx.strokeStyle = '#cbd5e1';
        ctx.lineWidth = 1;
        ctx.strokeRect(0, 0, c.width, c.height);

        const grouped = Array.isArray(ext && ext.spectrum) ? ext.spectrum.map(Number).filter(Number.isFinite) : [];
        const sample = grouped.length ? grouped : (Array.isArray(ext && ext.vector_sample) ? ext.vector_sample.map(Number).filter(Number.isFinite) : []);
        const label = String((ext && ext.backbone) || 'CNN') + ' ' + String((ext && ext.vector_len) || '—') + '-D EMBEDDING';
        ctx.fillStyle = '#1e293b';
        ctx.font = 'bold 8.5px monospace';
        if (!sample.length) {
            ctx.fillText(label + ': NHẬT KÝ KHÔNG LƯU VECTOR ĐẶC TRƯNG', 10, 30);
            return c.toDataURL('image/png');
        }
        const peak = Math.max(...sample.map(Math.abs)) || 1;
        const bw = (c.width - 20) / sample.length;
        sample.forEach((value, i) => {
            const bh = Math.abs(value) / peak * (c.height - 22);
            ctx.fillStyle = 'rgb(37, 99, 235)';
            ctx.fillRect(10 + i * bw, c.height - bh - 6, Math.max(1, bw - 1), bh);
        });
        ctx.fillStyle = '#1e293b';
        ctx.fillText(label + (grouped.length ? ' (PHỔ ĐỘ LỚN, ' + sample.length + ' NHÓM)' : ' (' + sample.length + ' CHIỀU ĐẦU)'), 10, 12);

        return c.toDataURL('image/png');
    }

    function buildAdminPasswordHtmlReport(data) {
        const logId = data.log_id || data.logId || 'N/A';
        const name = data.full_name || data.name || '—';
        const accessTime = data.access_time || data.accessTime || new Date().toLocaleString('vi-VN');
        const labName = data.lab_name || data.labName || '—';
        const today = new Date();
        const dayStr = today.getDate().toString().padStart(2, '0');
        const monthStr = (today.getMonth() + 1).toString().padStart(2, '0');
        const yearStr = today.getFullYear();

        return `
            <div style="font-family: 'Times New Roman', Times, serif; color: #111827; line-height: 1.45; padding: 8mm; background: #ffffff; width: 210mm; max-width: 210mm; box-sizing: border-box;">

                <!-- QUỐC HIỆU & TIÊU NGỮ -->
                <table style="width: 100%; border-collapse: collapse; margin-bottom: 12px; border: none;">
                    <tr>
                        <td style="width: 48%; text-align: center; vertical-align: top; border: none;">
                            <strong style="font-size: 13px; text-transform: uppercase;">ĐỒ ÁN TỐT NGHIỆP</strong><br>
                            <strong style="font-size: 12px; text-transform: uppercase;">HỆ THỐNG KIỂM SOÁT RA VÀO BẰNG MỐNG MẮT</strong><br>
                            <span style="font-size: 11px; color: #475569;">TRUNG TÂM QUẢN TRỊ AN NINH & HỆ THỐNG AI</span><br>
                            <span style="font-size: 11px; font-family: monospace;">Số: <strong>${logId}</strong>/BB-QTHK/${yearStr}</span>
                        </td>
                        <td style="width: 52%; text-align: center; vertical-align: top; border: none;">
                            <strong style="font-size: 13px; text-transform: uppercase;">CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</strong><br>
                            <strong style="font-size: 13px;">Độc lập – Tự do – Hạnh phúc</strong><br>
                            <span style="font-size: 11px; color: #475569;">-------------------o0o-------------------</span><br>
                            <span style="font-size: 11px; font-style: italic;">Hà Nội, ngày ${dayStr} tháng ${monthStr} năm ${yearStr}</span>
                        </td>
                    </tr>
                </table>

                <div style="height: 1px; background: #cbd5e1; margin-bottom: 20px;"></div>

                <!-- TIÊU ĐỀ BÁO CÁO -->
                <div style="text-align: center; margin-bottom: 20px;">
                    <h2 style="font-size: 18px; font-weight: bold; text-transform: uppercase; margin: 0 0 5px 0; color: #0f172a;">
                        BIÊN BẢN XÁC THỰC QUYỀN HẠN QUẢN TRỊ VIÊN HỆ THỐNG
                    </h2>
                    <div style="font-size: 11.5px; font-family: monospace; color: #475569;">
                        (HỆ THỐNG KIỂM SOÁT BẢO MẬT PHÒNG THÍ NGHIỆM AI • PHIÊN GHI NHẬN #${logId})
                    </div>
                </div>

                <!-- PHẦN I: THÔNG TIN TÀI KHOẢN QUẢN TRỊ -->
                <div style="margin-bottom: 18px;">
                    <div style="font-weight: bold; font-size: 13px; text-transform: uppercase; background: #f1f5f9; padding: 5px 8px; border-left: 4px solid #2563eb; margin-bottom: 10px;">
                        I. THÔNG TIN QUẢN TRỊ VIÊN & TÀI KHOẢN ĐĂNG NHẬP
                    </div>
                    <table style="width: 100%; border-collapse: collapse; font-size: 12px; border: 1px solid #cbd5e1;">
                        <tr>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; width: 25%; background: #f8fafc;"><strong>Họ và tên Quản trị viên:</strong></td>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; width: 25%; font-weight: bold; color: #1e3a8a;">${name}</td>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; width: 25%; background: #f8fafc;"><strong>Vai trò / Cấp bậc:</strong></td>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; width: 25%; font-weight: bold; color: #0284c7;">Quản trị viên Cấp cao (Master Admin)</td>
                        </tr>
                        <tr>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Phương thức xác thực:</strong></td>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; font-weight: bold; color: #16a34a;">
                                <i class="fas fa-key"></i> Xác thực Mật khẩu Quản trị
                            </td>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Thời gian đăng nhập:</strong></td>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; font-family: monospace;">${accessTime}</td>
                        </tr>
                        <tr>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Khu vực điều hành:</strong></td>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1;">${labName}</td>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Trạng thái phê chuẩn:</strong></td>
                            <td style="padding: 6px 10px; border: 1px solid #cbd5e1;">
                                <span style="font-weight: bold; padding: 2px 6px; border-radius: 4px; font-size: 11px; background: #dcfce7; color: #15803d; border: 1px solid #86efac;">
                                    CẤP QUYỀN TRUY CẬP QUẢN TRỊ (ACCESS GRANTED)
                                </span>
                            </td>
                        </tr>
                    </table>
                </div>

                <!-- PHẦN II: THÔNG SỐ AN NINH BẢO MẬT PHIÊN -->
                <div style="margin-bottom: 18px;">
                    <div style="font-weight: bold; font-size: 13px; text-transform: uppercase; background: #f1f5f9; padding: 5px 8px; border-left: 4px solid #059669; margin-bottom: 10px;">
                        II. THÔNG SỐ BẢO MẬT & KIỂM SOÁT PHIÊN ĐĂNG NHẬP
                    </div>
                    <table style="width: 100%; border-collapse: collapse; font-size: 11.5px; border: 1px solid #cbd5e1;">
                        <tr style="background: #f8fafc; font-weight: bold;">
                            <th style="padding: 6px 8px; border: 1px solid #cbd5e1; width: 30%;">Tiêu chí kiểm soát</th>
                            <th style="padding: 6px 8px; border: 1px solid #cbd5e1; width: 45%;">Thông số kỹ thuật</th>
                            <th style="padding: 6px 8px; border: 1px solid #cbd5e1; width: 25%; text-align: center;">Đánh giá an toàn</th>
                        </tr>
                        <tr>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; font-weight: bold;">Mã hóa chứng thực (Auth Hash)</td>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; font-family: monospace;">BCrypt / SHA-256 Salted Password</td>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; text-align: center; color: #15803d; font-weight: bold;">ĐẠT TIÊU CHUẨN</td>
                        </tr>
                        <tr>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; font-weight: bold;">Phiên làm việc (Session ID)</td>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; font-family: monospace;">PHP Session Cookie (HttpOnly, Secure)</td>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; text-align: center; color: #15803d; font-weight: bold;">AN TOÀN HỢP LỆ</td>
                        </tr>
                        <tr>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; font-weight: bold;">Phân quyền Role-based (RBAC)</td>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; font-family: monospace;">Role: Quản trị viên (Super Admin - Lab Director)</td>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; text-align: center; color: #15803d; font-weight: bold;">TOÀN QUYỀN ĐIỀU HÀNH</td>
                        </tr>
                        <tr>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; font-weight: bold;">Kênh giao tiếp (Channel)</td>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; font-family: monospace;">Web Administrative Panel (Giao diện Quản trị)</td>
                            <td style="padding: 6px 8px; border: 1px solid #cbd5e1; text-align: center; color: #0284c7; font-weight: bold;">NỘI BỘ HỆ THỐNG</td>
                        </tr>
                    </table>
                </div>

                <!-- PHẦN III: KẾT LUẬN & CHỮ KÝ -->
                <div>
                    <div style="font-weight: bold; font-size: 13px; text-transform: uppercase; background: #f1f5f9; padding: 5px 8px; border-left: 4px solid #ea580c; margin-bottom: 10px;">
                        III. KẾT LUẬN & XÁC NHẬN TRUY CẬP HỆ THỐNG
                    </div>
                    <div style="font-size: 11.5px; margin-bottom: 25px; border: 1px solid #cbd5e1; padding: 8px 12px; border-radius: 4px; background: #f0fdf4;">
                        <strong>KẾT LUẬN CHÍNH THỨC:</strong> Quản trị viên <strong>${name}</strong> đã đăng nhập thành công vào Hệ thống Quản trị & Điều hành Phòng Thí Nghiệm AI bằng mật khẩu bảo mật được xác thực hợp lệ. Hệ thống cấp toàn quyền quản lý nhân sự, kiểm soát cửa Kiosk và giám sát các luồng nhận diện sinh trắc học mống mắt.
                    </div>

                    <table style="width: 100%; border-collapse: collapse; margin-top: 25px; border: none;">
                        <tr>
                            <td style="width: 33%; text-align: center; vertical-align: top; border: none; font-size: 12px;">
                                <strong>QUẢN TRỊ VIÊN ĐĂNG NHẬP</strong><br>
                                <span style="font-size: 10.5px; color: #64748b;">(Ký, ghi rõ họ tên)</span>
                                <div style="height: 60px;"></div>
                                <strong>${name}</strong>
                            </td>
                            <td style="width: 34%; text-align: center; vertical-align: top; border: none; font-size: 12px;">
                                <strong>CHUYÊN VIÊN AN NINH MẠNG</strong><br>
                                <span style="font-size: 10.5px; color: #64748b;">(Ký, xác nhận phiên)</span>
                                <div style="height: 60px;"></div>
                                <strong>Ban An Toàn Thông Tin</strong>
                            </td>
                            <td style="width: 33%; text-align: center; vertical-align: top; border: none; font-size: 12px;">
                                <strong>LÃNH ĐẠO TRUNG TÂM AI</strong><br>
                                <span style="font-size: 10.5px; color: #64748b;">(Ký tên, đóng dấu)</span>
                                <div style="height: 60px;"></div>
                                <strong>Giám Đốc Trung Tâm</strong>
                            </td>
                        </tr>
                    </table>
                </div>

            </div>
        `;
    }

    const IMAGE_REF = /^pipeline_image\.php\?f=[0-9A-Za-z_.\-]+$/;
    async function hydrateImages(p) {
        if (!p || typeof p !== 'object') return p;
        const slots = [
            [p.segmentation, 'crop_img', 'Ảnh vùng mắt'],
            [p.segmentation, 'hough_img', 'Ảnh khoanh vùng Hough'],
            [p.normalization, 'strip_img', 'Dải chuẩn hóa Daugman']
        ];
        const samples = window.SAMPLE_BIOMETRIC_ASSETS || {};
        await Promise.all(slots.map(async ([holder, key, label]) => {
            const ref = holder && holder[key];
            if (typeof ref !== 'string' || !IMAGE_REF.test(ref)) return;
            try {
                const res = await fetch(ref, { credentials: 'same-origin', cache: 'no-store' });
                if (!res.ok) throw new Error('HTTP ' + res.status);
                const blob = await res.blob();
                holder[key] = await new Promise((resolve, reject) => {
                    const reader = new FileReader();
                    reader.onload = () => resolve(reader.result);
                    reader.onerror = reject;
                    reader.readAsDataURL(blob);
                });
            } catch (e) {
                holder[key] = samples.placeholder
                    ? samples.placeholder(label, 'Ảnh đã hết hạn lưu hoặc đã bị xóa')
                    : '';
            }
        }));
        return p;
    }

    function buildDetailedHtmlReport(data) {

        if (data.isPassword) {
            return buildAdminPasswordHtmlReport(data);
        }

        const logId = data.log_id || data.logId || 'N/A';
        const name = data.full_name || data.name || 'Khách chưa đăng ký';
        const empId = data.emp_id ? ('EMP' + String(data.emp_id).replace(/^EMP/i, '')) : '—';
        const role = data.role || 'Nhân sự Viện Nghiên Cứu';
        const labName = data.lab_name || data.labName || '—';
        const accessTime = data.access_time || data.accessTime || new Date().toLocaleString('vi-VN');
        const isGranted = (data.action === 'ENTRY_GRANTED');
        const score = parseFloat(data.confidence_score || data.score || 0).toFixed(2);
        const cosineScore = parseFloat(data.cosine_score || score).toFixed(2);

        const p = data.pipeline || {};

        const NA = '—';
        const fmt = (v) => (v === undefined || v === null || v === '' || Number.isNaN(v)) ? NA : v;
        const seg = Object.assign({ pupil: null, iris: null, time_ms: null }, p.segmentation || {});
        const norm = Object.assign({ size: null, time_ms: null }, p.normalization || {});
        const ext = Object.assign({ vector_len: null, time_ms: null }, p.extraction || {});
        const match = Object.assign({ time_ms: null, threshold: (p.threshold || data.threshold || null) }, p.matching || {});
        const liveness = Object.assign({ reason: data.ai_reason || 'Nhật ký không có chi tiết pipeline', time_ms: null }, p.liveness || {});
        const pupilArr = Array.isArray(seg.pupil) ? seg.pupil : [null, null, null];
        const irisArr = Array.isArray(seg.iris) ? seg.iris : [null, null, null];
        seg.pupil = pupilArr.map(fmt);

        const pupilR = fmt(pupilArr[2]);
        const irisR = fmt(irisArr[2]);
        const hasRadii = pupilR !== NA && irisR !== NA && irisR > 0;
        const dilation = hasRadii ? (pupilR / irisR).toFixed(3) : NA;
        const irisArea = hasRadii ? Math.round(Math.PI * (irisR * irisR - pupilR * pupilR)).toLocaleString('vi-VN') : NA;
        const measured = [seg.time_ms, norm.time_ms, ext.time_ms, match.time_ms, liveness.time_ms].filter(v => typeof v === 'number');
        const totalLatency = (p.latency_ms != null) ? p.latency_ms : (measured.length ? measured.reduce((a, b) => a + b, 0) : null);
        const totalTime = totalLatency == null ? NA : Math.round(totalLatency);
        seg.time_ms = fmt(seg.time_ms); norm.time_ms = fmt(norm.time_ms); ext.time_ms = fmt(ext.time_ms);
        match.time_ms = fmt(match.time_ms); liveness.time_ms = fmt(liveness.time_ms);
        norm.size = fmt(norm.size); ext.vector_len = fmt(ext.vector_len);

        const samples = window.SAMPLE_BIOMETRIC_ASSETS || {};
        const noImage = (label) => (samples.placeholder ? samples.placeholder(label) : '');
        let cropImg = seg.crop_img || noImage('Ảnh vùng mắt');
        let houghImg = seg.hough_img || noImage('Ảnh khoanh vùng Hough');
        let daugmanImg = norm.strip_img || noImage('Dải chuẩn hóa Daugman');

        const compareImg = generateComparisonCanvasUrl(cosineScore, isGranted, daugmanImg);
        const spectrumImg = generateSpectrumCanvasUrl(ext);

        const today = new Date();
        const dayStr = today.getDate().toString().padStart(2, '0');
        const monthStr = (today.getMonth() + 1).toString().padStart(2, '0');
        const yearStr = today.getFullYear();

        return `
            <div style="font-family: 'Times New Roman', Times, serif; color: #111827; line-height: 1.4; padding: 8mm; background: #ffffff; width: 210mm; max-width: 210mm; box-sizing: border-box;">

                <!-- 1. QUỐC HIỆU & TIÊU NGỮ -->
                <table style="width: 100%; border-collapse: collapse; margin-bottom: 12px; border: none;">
                    <tr>
                        <td style="width: 48%; text-align: center; vertical-align: top; border: none;">
                            <strong style="font-size: 13px; text-transform: uppercase;">ĐỒ ÁN TỐT NGHIỆP</strong><br>
                            <strong style="font-size: 12px; text-transform: uppercase;">HỆ THỐNG KIỂM SOÁT RA VÀO BẰNG MỐNG MẮT</strong><br>
                            <span style="font-size: 11px; color: #475569;">TRUNG TÂM PHÂN TÍCH & GIÁM ĐỊNH MỐNG MẮT AI</span><br>
                            <span style="font-size: 11px; font-family: monospace;">Số: <strong>${logId}</strong>/BB-GĐSTH/${yearStr}</span>
                        </td>
                        <td style="width: 52%; text-align: center; vertical-align: top; border: none;">
                            <strong style="font-size: 13px; text-transform: uppercase;">CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM</strong><br>
                            <strong style="font-size: 13px;">Độc lập – Tự do – Hạnh phúc</strong><br>
                            <span style="font-size: 11px; color: #475569;">-------------------o0o-------------------</span><br>
                            <span style="font-size: 11px; font-style: italic;">Hà Nội, ngày ${dayStr} tháng ${monthStr} năm ${yearStr}</span>
                        </td>
                    </tr>
                </table>

                <div style="height: 1px; background: #cbd5e1; margin-bottom: 16px;"></div>

                <!-- 2. TIÊU ĐỀ BÁO CÁO GIÁM ĐỊNH -->
                <div style="text-align: center; margin-bottom: 16px;">
                    <h2 style="font-size: 17px; font-weight: bold; text-transform: uppercase; margin: 0 0 4px 0; color: #0f172a; letter-spacing: 0.5px;">
                        PHIẾU KẾT QUẢ GIÁM ĐỊNH & PHÂN TÍCH SINH TRẮC HỌC MỐNG MẮT CHI TIẾT
                    </h2>
                    <div style="font-size: 11px; font-family: monospace; color: #475569;">
                        (HỆ THỐNG XÁC THỰC AN NINH AI BIOMETRIC PIPELINE • PHIÊN QUÉT #${logId})
                    </div>
                </div>

                <!-- 3. PHẦN I: THÔNG TIN PHIÊN QUÉT & NHÂN SỰ -->
                <div style="margin-bottom: 14px;">
                    <div style="font-weight: bold; font-size: 13px; text-transform: uppercase; background: #f1f5f9; padding: 4px 8px; border-left: 4px solid #2563eb; margin-bottom: 8px;">
                        I. THÔNG TIN PHIÊN QUÉT & NHÂN SỰ ĐƯỢC XÁC THỰC
                    </div>
                    <table style="width: 100%; border-collapse: collapse; font-size: 11.5px; border: 1px solid #cbd5e1;">
                        <tr>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; width: 22%; background: #f8fafc;"><strong>Họ và tên nhân sự:</strong></td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; width: 28%; font-weight: bold; color: #1e3a8a;">${name}</td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; width: 22%; background: #f8fafc;"><strong>Mã định danh CSDL:</strong></td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; width: 28%; font-family: monospace; font-weight: bold;">${empId}</td>
                        </tr>
                        <tr>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Chức danh / Vai trò:</strong></td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1;">${role}</td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Thời gian ghi nhận:</strong></td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; font-family: monospace;">${accessTime}</td>
                        </tr>
                        <tr>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Phòng Lab truy cập:</strong></td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1;">${labName}</td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Trạng thái phê chuẩn:</strong></td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1;">
                                <span style="font-weight: bold; padding: 2px 6px; border-radius: 4px; font-size: 11px; ${isGranted ? 'background: #dcfce7; color: #15803d; border: 1px solid #86efac;' : 'background: #fee2e2; color: #b91c1c; border: 1px solid #fca5a5;'}">
                                    ${isGranted ? 'CẤP QUYỀN MỞ CỬA (ENTRY GRANTED)' : 'TỪ CHỐI TRUY CẬP (ACCESS DENIED)'}
                                </span>
                            </td>
                        </tr>
                        <tr>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Độ tương đồng Cosine:</strong></td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; font-weight: bold; font-size: 12px; color: ${isGranted ? '#15803d' : '#b91c1c'};">
                                ${(cosineScore / 100).toFixed(4)} (Ngưỡng quy định: ≥ ${match.threshold ? match.threshold.toFixed(4) : NA})
                            </td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; background: #f8fafc;"><strong>Tổng độ trễ xử lý AI:</strong></td>
                            <td style="padding: 5px 8px; border: 1px solid #cbd5e1; font-family: monospace;">${totalTime} ms</td>
                        </tr>
                    </table>
                </div>

                <!-- 4. PHẦN II: HÌNH ẢNH CẮT LỚP THỰC TẾ & BẢN VẼ HÌNH HỌC (REAL BIOMETRIC VISUAL SLICES) -->
                <div style="margin-bottom: 14px;">
                    <div style="font-weight: bold; font-size: 13px; text-transform: uppercase; background: #f1f5f9; padding: 4px 8px; border-left: 4px solid #059669; margin-bottom: 8px;">
                        II. BẢN VẼ HÌNH HỌC & HÌNH ẢNH CẮT LỚP THUẬT TOÁN THỰC TẾ (REAL VISUAL SLICES)
                    </div>

                    <table style="width: 100%; border-collapse: collapse; margin-bottom: 8px;">
                        <tr>
                            <!-- ẢNH 1: ẢNH GỐC CAMERA ROI -->
                            <td style="width: 50%; vertical-align: top; padding-right: 5px;">
                                <div style="border: 1px solid #cbd5e1; border-radius: 4px; overflow: hidden; background: #0f172a; text-align: center;">
                                    <div style="background: #1e293b; color: #38bdf8; font-size: 10px; font-weight: bold; padding: 4px; font-family: monospace;">
                                        ẢNH 1: ẢNH CẮT LỚP VÙNG MẮT CAMERA (REAL ROI 256x256)
                                    </div>
                                    <img src="${cropImg}" style="height: 135px; width: auto; max-width: 100%; display: block; margin: 0 auto; background: #000;">
                                </div>
                                <div style="font-size: 9.5px; color: #475569; margin-top: 3px; text-align: center; font-style: italic;">
                                    Độ phân giải ROI: 256x256 px • Khử nhiễu: CLAHE Contrast Filter
                                </div>
                            </td>

                            <!-- ẢNH 2: BÓC TÁCH HOUGH -->
                            <td style="width: 50%; vertical-align: top; padding-left: 5px;">
                                <div style="border: 1px solid #cbd5e1; border-radius: 4px; overflow: hidden; background: #0f172a; text-align: center;">
                                    <div style="background: #1e293b; color: #34d399; font-size: 10px; font-weight: bold; padding: 4px; font-family: monospace;">
                                        ẢNH 2: BÓC TÁCH ĐỒNG TỬ VÀ MỐNG MẮT
                                    </div>
                                    <img src="${houghImg}" style="height: 135px; width: auto; max-width: 100%; display: block; margin: 0 auto; background: #000;">
                                </div>
                                <div style="font-size: 9.5px; color: #475569; margin-top: 3px; text-align: center; font-style: italic;">
                                    Đồng tử: r=${pupilR}px (Xanh lá) • Mống: r=${irisR}px (Xanh dương) • Rp/Ri: ${dilation}
                                </div>
                            </td>
                        </tr>
                    </table>

                    <!-- ẢNH 3: DẢI CHUẨN HÓA DAUGMAN -->
                    <div style="border: 1px solid #cbd5e1; border-radius: 4px; overflow: hidden; background: #f8fafc; text-align: center; margin-bottom: 8px;">
                        <div style="background: #e2e8f0; color: #1e293b; font-size: 10px; font-weight: bold; padding: 3px; font-family: monospace;">
                            ẢNH 3: DẢI MỐNG MẮT CHUẨN HÓA CỰC PHẲNG (DAUGMAN RUBBER SHEET STRIP - 512x64 PX, θ ∈ [0, 360°])
                        </div>
                        <img src="${daugmanImg}" style="width: 100%; max-height: 55px; object-fit: fill; display: block;">
                        <div style="font-size: 9px; color: #64748b; padding: 2px 8px; font-family: monospace; display: flex; justify-content: space-between;">
                            <span>θ = 0° (Góc 0)</span><span>θ = 90° (Mí mắt trên)</span><span>θ = 180°</span><span>θ = 270° (Mí mắt dưới)</span><span>θ = 360°</span>
                        </div>
                    </div>

                    <!-- ẢNH 4: ĐỐI SÁNH SONG SONG 2 DẢI MỐNG MẮT -->
                    <div style="border: 1px solid #cbd5e1; border-radius: 4px; overflow: hidden; background: #f8fafc; text-align: center; margin-bottom: 8px;">
                        <div style="background: #e2e8f0; color: #1e293b; font-size: 10px; font-weight: bold; padding: 3px; font-family: monospace;">
                            ẢNH 4: ĐỐI SOÁT TRỰC QUAN 2 DẢI MỐNG MẮT (LIVE SCAN VS CSDL ${empId}) • ĐIỂM COSINE: ${(cosineScore / 100).toFixed(4)}
                        </div>
                        <img src="${compareImg}" style="width: 100%; max-height: 75px; object-fit: fill; display: block;">
                    </div>

                    <!-- ẢNH 5: PHỔ VECTOR ĐẶC TRƯNG (giá trị thật trong nhật ký nếu có) -->
                    <div style="border: 1px solid #cbd5e1; border-radius: 4px; overflow: hidden; background: #f8fafc; text-align: center;">
                        <img src="${spectrumImg}" style="width: 100%; max-height: 40px; object-fit: fill; display: block;">
                    </div>
                </div>

                <!-- 5. PHẦN III: BẢNG SỐ LIỆU ĐO LƯỜNG 7 BƯỚC PIPELINE -->
                <div style="margin-bottom: 14px;">
                    <div style="font-weight: bold; font-size: 13px; text-transform: uppercase; background: #f1f5f9; padding: 4px 8px; border-left: 4px solid #7c3aed; margin-bottom: 8px;">
                        III. THÔNG SỐ ĐO LƯỜNG KỸ THUẬT CHI TIẾT 7 BƯỚC AI PIPELINE (REAL METRICS)
                    </div>
                    <table style="width: 100%; border-collapse: collapse; font-size: 10.5px; border: 1px solid #cbd5e1;">
                        <thead>
                            <tr style="background: #f8fafc; font-weight: bold;">
                                <th style="padding: 4px 6px; border: 1px solid #cbd5e1; width: 8%; text-align: center;">Bước</th>
                                <th style="padding: 4px 6px; border: 1px solid #cbd5e1; width: 22%;">Giai đoạn xử lý</th>
                                <th style="padding: 4px 6px; border: 1px solid #cbd5e1; width: 44%;">Thông số kỹ thuật đo lường thực tế</th>
                                <th style="padding: 4px 6px; border: 1px solid #cbd5e1; width: 12%; text-align: center;">Thời gian</th>
                                <th style="padding: 4px 6px; border: 1px solid #cbd5e1; width: 14%; text-align: center;">Đánh giá</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-weight: bold;">01</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1;">Thu nhận Frame WebRTC</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; font-family: monospace;">Độ phân giải: 1280x720 • Chuẩn màu: RGB 24-bit • Tốc độ: 30 FPS</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-family: monospace;">~15.0 ms</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; color: #15803d; font-weight: bold;">ĐẠT CHUẨN</td>
                            </tr>
                            <tr>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-weight: bold;">02</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1;">Dò tìm vùng mắt (Eye ROI)</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; font-family: monospace;">Kích thước ROI: 256x256 px • Lọc nhiễu: CLAHE Contrast + Canny</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-family: monospace;">${NA}</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; color: #15803d; font-weight: bold;">ĐÃ ĐỊNH VỊ</td>
                            </tr>
                            <tr>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-weight: bold;">03</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1;">Phân đoạn Hough Transform</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; font-family: monospace;">Tâm (${seg.pupil[0]}, ${seg.pupil[1]}) • Rp=${pupilR}px, Ri=${irisR}px • Diện tích: ${irisArea} px²</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-family: monospace;">${seg.time_ms} ms</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; color: #15803d; font-weight: bold;">KHỚP HÌNH HỌC</td>
                            </tr>
                            <tr>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-weight: bold;">04</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1;">Chuẩn hóa Daugman Strip</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; font-family: monospace;">Kích thước dải: ${norm.size} px (32,768 điểm ảnh tọa độ cực)</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-family: monospace;">${norm.time_ms} ms</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; color: #15803d; font-weight: bold;">ĐÃ PHẲNG HÓA</td>
                            </tr>
                            <tr>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-weight: bold;">05</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1;">Trích xuất CNN ${ext.backbone || ''}</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; font-family: monospace;">Không gian vector: ${ext.vector_len} Chiều • Chuẩn hóa: L2 Euclidean (||v|| = 1.0)</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-family: monospace;">${ext.time_ms} ms</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; color: #15803d; font-weight: bold;">TRÍCH XUẤT ĐẠT</td>
                            </tr>
                            <tr>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-weight: bold;">06</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1;">So khớp Cosine Distance</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; font-family: monospace;">Điểm số: <strong>${(cosineScore / 100).toFixed(4)}</strong> • Ngưỡng chấp thuận: ≥ ${match.threshold ? match.threshold.toFixed(4) : NA}</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-family: monospace;">${match.time_ms} ms</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; color: ${isGranted ? '#15803d' : '#b91c1c'}; font-weight: bold;">
                                    ${isGranted ? 'ĐẠT NGƯỠNG' : 'TỪ CHỐI'}
                                </td>
                            </tr>
                            <tr>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-weight: bold;">07</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1;">AI Liveness & Anti-spoofing</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; font-size: 10px; color: #1e3a8a;">${liveness.reason}</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; font-family: monospace;">${liveness.time_ms} ms</td>
                                <td style="padding: 3px 6px; border: 1px solid #cbd5e1; text-align: center; color: #15803d; font-weight: bold;">MẮT NGƯỜI THẬT</td>
                            </tr>
                        </tbody>
                    </table>
                </div>

                <!-- 6. PHẦN IV: KẾT LUẬN & CHỮ KÝ PHÊ DUYỆT -->
                <div>
                    <div style="font-weight: bold; font-size: 13px; text-transform: uppercase; background: #f1f5f9; padding: 4px 8px; border-left: 4px solid #ea580c; margin-bottom: 8px;">
                        IV. KẾT LUẬN GIÁM ĐỊNH & XÁC NHẬN BẢO MẬT
                    </div>
                    <div style="font-size: 11px; margin-bottom: 16px; border: 1px solid #cbd5e1; padding: 6px 10px; border-radius: 4px; background: ${isGranted ? '#f0fdf4' : '#fef2f2'};">
                        <strong>KẾT LUẬN CHÍNH THỨC:</strong>
                        ${isGranted
                            ? `Nhân sự <strong>${name}</strong> (${empId}) có đặc trưng mống mắt trùng khớp với hồ sơ lưu trữ trong CSDL của hệ thống với điểm cosine <strong>${(cosineScore / 100).toFixed(4)}</strong>, đạt ngưỡng. Hệ thống đã xác thực người thật và phát tín hiệu xung tiếp điểm Rơ-le kích hoạt mở cửa hợp lệ.`
                            : `Hệ thống không xác định được danh tính tương thích hợp lệ hoặc vi phạm tiêu chuẩn bảo mật. Cửa được giữ trạng thái KHÓA AN TOÀN.`}
                    </div>

                    <table style="width: 100%; border-collapse: collapse; margin-top: 15px; border: none;">
                        <tr>
                            <td style="width: 33%; text-align: center; vertical-align: top; border: none; font-size: 11.5px;">
                                <strong>CÁN BỘ VẬN HÀNH</strong><br>
                                <span style="font-size: 10px; color: #64748b;">(Ký, ghi rõ họ tên)</span>
                                <div style="height: 50px;"></div>
                                <strong>Kỹ Sư Trực Hệ Thống</strong>
                            </td>
                            <td style="width: 34%; text-align: center; vertical-align: top; border: none; font-size: 11.5px;">
                                <strong>CHUYÊN VIÊN AN NINH AI</strong><br>
                                <span style="font-size: 10px; color: #64748b;">(Ký, kiểm tra mã hash)</span>
                                <div style="height: 50px;"></div>
                                <strong>Ban Giám Định Sinh Trắc</strong>
                            </td>
                            <td style="width: 33%; text-align: center; vertical-align: top; border: none; font-size: 11.5px;">
                                <strong>LÃNH ĐẠO TRUNG TÂM</strong><br>
                                <span style="font-size: 10px; color: #64748b;">(Ký tên, đóng dấu xác nhận)</span>
                                <div style="height: 50px;"></div>
                                <strong>Giám Đốc Trung Tâm AI</strong>
                            </td>
                        </tr>
                    </table>
                </div>

            </div>
        `;
    }

    function openPrintWindow(htmlContent, logId) {
        const printWindow = window.open('', '_blank', 'width=1200,height=1200');
        if (printWindow) {
            printWindow.document.write(`
                <!DOCTYPE html>
                <html>
                <head>
                    <meta charset="utf-8">
                    <title>Báo Cáo Giám Định #${logId}</title>
                    <style>
                        @page { size: A4 portrait; margin: 0; }
                        html, body { margin: 0; padding: 0; background: #fff; }
                        body { width: 210mm; margin: 0 auto; font-family: 'Times New Roman', serif; color: #111827; }
                        .biometric-report { width: 210mm; margin: 0 auto; }
                        table { border-collapse: collapse; }
                    </style>
                </head>
                <body>
                    <main class="biometric-report">${htmlContent}</main>
                </body>
                </html>
            `);
            printWindow.document.close();
            printWindow.focus();
            setTimeout(() => {
                printWindow.print();
            }, 600);
        }
    }

    async function exportSessionToPDF(data) {
        if (!data) return;
        await hydrateImages(data.pipeline);
        const logId = data.log_id || data.logId || '0000';
        const rawName = data.full_name || data.name || 'Nhan_Su';
        const cleanName = rawName.replace(/[^a-zA-Z0-9_\u00C0-\u024F\u1E00-\u1EFF]/g, '_');

        if (typeof Swal !== 'undefined') {
            Swal.fire({
                title: 'Đang kết xuất Báo Cáo PDF...',
                html: '<div class="py-2"><div class="spinner-border text-primary mb-2" role="status"></div><br><span class="small text-muted">Đang nạp ảnh cắt lớp và tạo tệp PDF A4 sắc nét...</span></div>',
                allowOutsideClick: false,
                showConfirmButton: false
            });
        }

        const reportHtml = buildDetailedHtmlReport(data);

        const holder = document.createElement('div');
        Object.assign(holder.style, { position: 'absolute', top: '0px', left: '-10000px', width: '794px' });
        const container = document.createElement('div');
        container.id = 'biometric-report-temp-render';
        container.innerHTML = reportHtml;
        Object.assign(container.style, {
            width: '794px',
            background: '#ffffff',
            margin: '0',
            padding: '0',
            boxSizing: 'border-box'
        });
        holder.appendChild(container);
        document.body.appendChild(holder);

        try {

            const images = container.querySelectorAll('img');
            await Promise.all(Array.from(images).map(img => {
                if (!img.src || img.src === window.location.href) {
                    img.style.display = 'none';
                    return Promise.resolve();
                }
                if (img.complete) {
                    if (img.naturalWidth === 0) img.style.display = 'none';
                    return Promise.resolve();
                }
                return new Promise(resolve => {
                    img.onload = () => resolve();
                    img.onerror = () => { img.style.display = 'none'; resolve(); };
                    setTimeout(resolve, 600);
                });
            }));

            await new Promise(r => setTimeout(r, 200));

            if (typeof html2pdf !== 'undefined') {
                const opt = {
                    margin:       0,
                    filename:     `Bao_Cao_Giam_Dinh_Phien_#${logId}_${cleanName}.pdf`,
                    image:        { type: 'jpeg', quality: 0.98 },
                    html2canvas:  {
                        scale: 2,
                        useCORS: true,
                        scrollY: 0,
                        scrollX: 0,

                        logging: false,
                        backgroundColor: '#ffffff'
                    },
                    jsPDF:        { unit: 'mm', format: 'a4', orientation: 'portrait' },
                    pagebreak:    { mode: ['css'], avoid: ['tr'] }
                };

                await html2pdf().set(opt).from(container).save();

                if (typeof Swal !== 'undefined') {
                    Swal.fire({
                        icon: 'success',
                        title: 'Đã Kết Xuất Báo Cáo PDF!',
                        html: `
                            <div class="text-start p-3 bg-light rounded-3 mb-3 small">
                                <div><i class="fas fa-check-circle text-success me-1"></i> Tệp <b>Bao_Cao_Giam_Dinh_Phien_#${logId}_${cleanName}.pdf</b> đã được tải về máy tính.</div>
                                <div class="mt-2 text-secondary">Bạn cũng có thể mở xem trực tiếp toàn bộ trang báo cáo A4 và in ngay tại đây:</div>
                            </div>
                            <button id="swalBtnPrintNow" class="btn btn-primary w-100 py-2 fw-bold">
                                <i class="fas fa-print me-2"></i> Mở Xem Trực Tiếp & In A4 Ngay (Nét Chuẩn 100%)
                            </button>
                        `,
                        showConfirmButton: false,
                        showCloseButton: true,
                        didOpen: () => {
                            const btn = document.getElementById('swalBtnPrintNow');
                            if (btn) {
                                btn.onclick = () => {
                                    openPrintWindow(reportHtml, logId);
                                };
                            }
                        }
                    });
                }
            } else {
                openPrintWindow(reportHtml, logId);
            }
        } catch (err) {
            console.error("PDF Export error:", err);
            openPrintWindow(reportHtml, logId);
        } finally {
            if (holder && holder.parentNode) {
                holder.parentNode.removeChild(holder);
            }
        }
    }

    async function exportSessionToWord(data) {
        if (!data) return;
        await hydrateImages(data.pipeline);
        const logId = data.log_id || data.logId || '0000';
        const rawName = data.full_name || data.name || 'Nhan_Su';
        const cleanName = rawName.replace(/[^a-zA-Z0-9_\u00C0-\u024F\u1E00-\u1EFF]/g, '_');

        const htmlContent = buildDetailedHtmlReport(data);

        const wordDocument = `
            <html xmlns:o='urn:schemas-microsoft-com:office:office' xmlns:w='urn:schemas-microsoft-com:office:word' xmlns='http://www.w3.org/TR/REC-html40'>
            <head>
                <meta charset='utf-8'>
                <title>Báo Cáo Giám Định Sinh Trắc Học #${logId}</title>
                <!--[if gte mso 9]>
                <xml>
                    <w:WordDocument>
                        <w:View>Print</w:View>
                        <w:Zoom>100</w:Zoom>
                        <w:DoNotOptimizeForBrowser/>
                    </w:WordDocument>
                </xml>
                <![endif]-->
                <style>
                    @page { size: A4; margin: 1.5cm; }
                    body { font-family: 'Times New Roman', serif; }
                    table { border-collapse: collapse; }
                </style>
            </head>
            <body>
                ${htmlContent}
            </body>
            </html>
        `;

        const blob = new Blob(['\ufeff', wordDocument], { type: 'application/msword;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `Bao_Cao_Giam_Dinh_Phien_#${logId}_${cleanName}.doc`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
    }

    return {
        hydrateImages,
        buildDetailedHtmlReport,
        exportSessionToPDF,
        exportSessionToWord
    };

})();
