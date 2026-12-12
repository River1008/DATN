<?php
require_once __DIR__ . '/includes/two_step.php';
/**
 * TRẠM KIOSK KIỂM SOÁT CỬA RA VÀO (PHIÊN BẢN CHUYÊN NGHIỆP v3.0)
 * Giao diện Dark Slate Chuẩn An Ninh Phòng Lab • Tự Động Bắt Điểm Mắt 60 FPS
 */
require_once __DIR__ . '/includes/http_security.php';
iris_send_security_headers();
iris_session_start();
require_once __DIR__ . '/config.php';
require_once __DIR__ . '/auth_guard.php';

$currentUser = current_user();

// Lấy danh sách phòng lab từ CSDL
$labs = $pdo->query("SELECT * FROM laboratories ORDER BY lab_id ASC")->fetchAll(PDO::FETCH_ASSOC);
?>
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Trạm Kiosk Kiểm Soát Cửa - Iris Biometric Terminal</title>
    
    <!-- Bootstrap 5.3.2 -->
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css" rel="stylesheet">
    <!-- FontAwesome 6.5.1 -->
    <link href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css" rel="stylesheet">
    <!-- Google Fonts: Inter & IBM Plex Mono -->
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
    <!-- SweetAlert2 -->
    <link href="https://cdn.jsdelivr.net/npm/sweetalert2@11/dist/sweetalert2.min.css" rel="stylesheet">
    <!-- Design System Global -->
    <link href="assets/css/style.css" rel="stylesheet">

    <style>
        :root {
            --bg-deep: #090e17;
            --bg-card: rgba(15, 23, 42, 0.78);
            --border-glass: rgba(255, 255, 255, 0.09);
            --border-glow-cyan: rgba(56, 189, 248, 0.35);
            --accent-cyan: #38bdf8;
            --accent-emerald: #10b981;
            --accent-amber: #f59e0b;
            --accent-rose: #ef4444;
        }

        body {
            background-color: var(--bg-deep);
            background-image: 
                radial-gradient(circle at 10% 15%, rgba(56, 189, 248, 0.12) 0%, transparent 45%),
                radial-gradient(circle at 90% 85%, rgba(16, 185, 129, 0.09) 0%, transparent 45%),
                linear-gradient(180deg, #090e17 0%, #0f172a 100%);
            min-height: 100vh;
            color: #f8fafc;
            font-family: 'Inter', system-ui, sans-serif;
            display: flex;
            flex-direction: column;
        }

        .kiosk-navbar {
            padding: 1.1rem 2rem;
            background: rgba(15, 23, 42, 0.65);
            border-bottom: 1px solid var(--border-glass);
            display: flex;
            align-items: center;
            justify-content: space-between;
            backdrop-filter: blur(20px);
        }

        .brand-badge {
            width: 44px;
            height: 44px;
            border-radius: 12px;
            background: linear-gradient(135deg, rgba(56, 189, 248, 0.2), rgba(16, 185, 129, 0.15));
            border: 1px solid rgba(56, 189, 248, 0.4);
            display: flex;
            align-items: center;
            justify-content: center;
            color: var(--accent-cyan);
            font-size: 1.3rem;
            box-shadow: 0 0 20px rgba(56, 189, 248, 0.25);
        }

        .kiosk-main {
            flex: 1;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 2rem 1rem;
        }

        .kiosk-panel {
            width: 100%;
            max-width: 1140px;
            background: var(--bg-card);
            backdrop-filter: blur(24px);
            border: 1px solid var(--border-glass);
            border-radius: 24px;
            box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.7);
            overflow: hidden;
            padding: 2rem;
        }

        .camera-viewport {
            position: relative;
            background: #000000;
            border-radius: 20px;
            overflow: hidden;
            border: 1px solid rgba(255, 255, 255, 0.12);
            box-shadow: inset 0 0 30px rgba(0, 0, 0, 0.8), 0 12px 30px rgba(0, 0, 0, 0.5);
            aspect-ratio: 16 / 10;
            max-height: 480px;
            display: flex;
            align-items: center;
            justify-content: center;
        }

        .camera-viewport video {
            width: 100%;
            height: 100%;
            object-fit: cover;
            transform: scaleX(-1);
            display: block;
        }

        .camera-viewport canvas.overlay-canvas {
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            pointer-events: none;
            z-index: 5;
        }

        .cam-badge-top-left {
            position: absolute;
            top: 14px;
            left: 14px;
            background: rgba(15, 23, 42, 0.78);
            backdrop-filter: blur(8px);
            padding: 0.35rem 0.85rem;
            border-radius: 9999px;
            border: 1px solid rgba(255, 255, 255, 0.14);
            font-size: 0.75rem;
            font-weight: 600;
            color: #e2e8f0;
            display: flex;
            align-items: center;
            gap: 0.45rem;
            z-index: 6;
        }

        .cam-badge-top-right {
            position: absolute;
            top: 14px;
            right: 14px;
            z-index: 6;
        }

        .cam-status-pill {
            position: absolute;
            bottom: 14px;
            left: 50%;
            transform: translateX(-50%);
            background: rgba(15, 23, 42, 0.88);
            backdrop-filter: blur(12px);
            border: 1px solid rgba(255, 255, 255, 0.16);
            padding: 0.55rem 1.4rem;
            border-radius: 9999px;
            font-size: 0.84rem;
            font-weight: 500;
            color: #f1f5f9;
            box-shadow: 0 8px 25px rgba(0, 0, 0, 0.5);
            display: flex;
            align-items: center;
            gap: 0.55rem;
            white-space: nowrap;
            z-index: 6;
            max-width: 90%;
            text-overflow: ellipsis;
            overflow: hidden;
        }

        .glass-panel {
            background: rgba(30, 41, 59, 0.5);
            border: 1px solid var(--border-glass);
            border-radius: 16px;
            padding: 1.25rem;
        }

        /* Door Status Banner */
        .door-status-banner {
            padding: 1.25rem 1.5rem;
            border-radius: 16px;
            display: flex;
            align-items: center;
            gap: 1.25rem;
            transition: all 0.35s ease;
        }

        .door-status-locked {
            background: rgba(239, 68, 68, 0.12);
            border: 1px solid rgba(239, 68, 68, 0.35);
            color: #fca5a5;
        }

        .door-status-unlocked {
            background: rgba(16, 185, 129, 0.18);
            border: 2px solid #10b981;
            color: #6ee7b7;
            box-shadow: 0 0 35px rgba(16, 185, 129, 0.35);
        }

        .form-select-dark {
            background: rgba(15, 23, 42, 0.8) !important;
            border: 1px solid rgba(255, 255, 255, 0.15) !important;
            color: #f8fafc !important;
            border-radius: 10px;
            padding: 0.55rem 0.9rem;
            font-size: 0.875rem;
        }

        .btn-secondary-dark {
            background: rgba(30, 41, 59, 0.8);
            border: 1px solid rgba(255, 255, 255, 0.12);
            color: #cbd5e1;
            font-weight: 500;
            border-radius: 10px;
            padding: 0.55rem 1rem;
            transition: all 0.2s ease;
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
        }

        .btn-secondary-dark:hover {
            background: rgba(51, 65, 85, 0.8);
            color: #f8fafc;
            border-color: rgba(255, 255, 255, 0.2);
        }

        .btn-cyan-gradient {
            background: linear-gradient(135deg, #0ea5e9, #0284c7);
            border: 1px solid rgba(56, 189, 248, 0.5);
            color: #ffffff;
            font-weight: 600;
            border-radius: 12px;
            padding: 0.75rem 1.4rem;
            box-shadow: 0 4px 15px rgba(14, 165, 233, 0.35);
            transition: all 0.2s ease;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 0.5rem;
        }

        .btn-cyan-gradient:hover {
            background: linear-gradient(135deg, #38bdf8, #0ea5e9);
            color: #ffffff;
            transform: translateY(-1px);
        }

        .pulse-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background-color: #10b981;
            box-shadow: 0 0 0 rgba(16, 185, 129, 0.7);
            animation: pulse-ring 1.8s infinite;
        }

        @keyframes pulse-ring {
            0% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0.7); }
            70% { box-shadow: 0 0 0 8px rgba(16, 185, 129, 0); }
            100% { box-shadow: 0 0 0 0 rgba(16, 185, 129, 0); }
        }

        /* Ô nhập mã: giữ nền tối và chữ sáng cả khi đang gõ (style.css đặt nền trắng khi focus) */
        .form-control.form-select-dark,
        .form-control.form-select-dark:focus,
        .form-control.form-select-dark:-webkit-autofill {
            background: rgba(15, 23, 42, 0.92) !important;
            color: #f8fafc !important;
            -webkit-text-fill-color: #f8fafc !important;
            caret-color: #f8fafc;
            font-size: 1.15rem;
            letter-spacing: 0.08em;
            font-weight: 600;
        }
        .form-control.form-select-dark::placeholder { color: #64748b !important; font-weight: 400; letter-spacing: 0; }
        .form-control.form-select-dark:focus { border-color: #38bdf8 !important; box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.25) !important; }

        /* Hướng dẫn khoảng cách (face_guide.js) */
        .distance-chip { position: absolute; top: 54px; left: 50%; transform: translateX(-50%); z-index: 7; display: flex; align-items: center; gap: .75rem;
            padding: .5rem 1.1rem .5rem .6rem; background: rgba(15,23,42,.78); backdrop-filter: blur(10px); border: 1.5px solid rgba(255,255,255,.22);
            border-radius: 9999px; color: #f8fafc; max-width: min(80%, 520px); transition: border-color .2s ease; }
        .distance-chip > i { width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center; background: #475569; flex: none; }
        .distance-chip .chip-title { font-weight: 700; font-size: .95rem; line-height: 1.2; }
        .distance-chip .chip-sub { font-size: .78rem; color: #cbd5e1; line-height: 1.25; }
        .distance-chip .chip-sub:empty { display: none; }
        .distance-chip[data-state="far"] { border-color: #ef4444; } .distance-chip[data-state="far"] > i { background: #ef4444; }
        .distance-chip[data-state="near"], .distance-chip[data-state="close"] { border-color: #f59e0b; }
        .distance-chip[data-state="near"] > i, .distance-chip[data-state="close"] > i { background: #f59e0b; }
        .distance-chip[data-state="ideal"] { border-color: #10b981; } .distance-chip[data-state="ideal"] > i { background: #10b981; }
        .distance-chip[data-state="far"] > i, .distance-chip[data-state="near"] > i { animation: nudge-down 1.1s ease-in-out infinite; }
        .distance-chip[data-state="close"] > i { animation: nudge-up 1.1s ease-in-out infinite; }
        @keyframes nudge-down { 50% { transform: translateY(3px); } }
        @keyframes nudge-up { 50% { transform: translateY(-3px); } }
        .distance-gauge { position: absolute; right: 12px; top: 112px; bottom: 74px; z-index: 7; display: flex; flex-direction: column; align-items: center; gap: 6px;
            color: #e2e8f0; font-size: .7rem; font-weight: 700; text-transform: uppercase; }
        .gauge-track { position: relative; flex: 1; width: 14px; border-radius: 9999px; overflow: hidden; display: flex; flex-direction: column-reverse;
            background: rgba(15,23,42,.6); border: 1px solid rgba(255,255,255,.25); }
        .gauge-track .zone { display: block; width: 100%; opacity: .6; }
        .gauge-track .zone-far { flex: 35; background: #ef4444; } .gauge-track .zone-near { flex: 15; background: #f59e0b; }
        .gauge-track .zone-ideal { flex: 35; background: #10b981; opacity: .95; } .gauge-track .zone-close { flex: 15; background: #f59e0b; }
        .gauge-marker { position: absolute; left: -5px; right: -5px; height: 6px; border-radius: 3px; background: #fff;
            box-shadow: 0 0 0 2px rgba(15,23,42,.8), 0 0 10px rgba(255,255,255,.8); transform: translateY(50%); transition: bottom .25s ease; }
        #kioskViewportBox[data-scanning="1"] .distance-chip, #kioskViewportBox[data-scanning="1"] .distance-gauge { display: none; }

        /* Thanh tiến độ chụp mống mắt: 4 ảnh đạt yêu cầu */
        .ir-progress { position: absolute; left: 50%; bottom: 66px; transform: translateX(-50%); z-index: 8; display: none; width: min(86%, 430px);
            padding: .55rem .8rem .65rem; background: rgba(15,23,42,.82); backdrop-filter: blur(10px); border: 1.5px solid rgba(56,189,248,.5); border-radius: 14px; color: #f8fafc; }
        .ir-progress.show { display: block; }
        .ir-progress .ir-title { font-size: .82rem; font-weight: 700; display: flex; justify-content: space-between; margin-bottom: .4rem; }
        .ir-progress .ir-seg-row { display: flex; gap: 6px; }
        .ir-progress .ir-seg { flex: 1; height: 22px; border-radius: 6px; background: rgba(148,163,184,.25); display: grid; place-items: center;
            font-size: .72rem; font-weight: 700; color: #94a3b8; transition: background .2s ease, color .2s ease; }
        .ir-progress .ir-seg.on { background: #10b981; color: #fff; }
    </style>
</head>
<body>

    <!-- Kiosk Top Navigation Bar -->
    <header class="kiosk-navbar">
        <div class="d-flex align-items-center gap-3">
            <div class="brand-badge">
                <i class="fas fa-door-open"></i>
            </div>
            <div>
                <div class="d-flex align-items-center gap-2">
                    <h5 class="mb-0 fw-bold text-white tracking-wide">TRẠM KIỂM SOÁT CỬA RA VÀO (KIOSK TERMINAL)</h5>
                    <span class="badge bg-success bg-opacity-20 text-emerald border border-success border-opacity-30 font-mono small">AUTO ACTIVE</span>
                </div>
                <p class="text-secondary small mb-0 font-mono">Nhận Diện Mống Mắt Tự Động • Kiểm Soát Khóa Điện Tử Phòng Lab</p>
            </div>
        </div>

        <div class="d-flex align-items-center gap-3">
            <div class="d-none d-md-flex align-items-center gap-2 px-3 py-1 rounded-pill" style="background: rgba(15, 23, 42, 0.6); border: 1px solid var(--border-glass);">
                <span class="pulse-dot"></span>
                <span class="font-mono small text-secondary">Thời gian:</span>
                <span id="kioskClock" class="font-mono small text-cyan fw-bold">--:--:--</span>
            </div>

            <?php if ($currentUser && $currentUser['is_admin']): ?>
                <a href="dashboard.php" class="btn btn-secondary-dark btn-sm">
                    <i class="fas fa-gauge-high text-cyan"></i> Bảng Quản Trị
                </a>
            <?php else: ?>
                <a href="login.php" class="btn btn-secondary-dark btn-sm">
                    <i class="fas fa-arrow-right-to-bracket text-cyan"></i> Đăng Nhập
                </a>
            <?php endif; ?>
        </div>
    </header>

    <!-- Main Content Area -->
    <main class="kiosk-main">
        <div class="kiosk-panel">
            <div class="row g-4 align-items-center">
                
                <!-- Left: Scanner Viewport (Col 7) -->
                <div class="col-lg-7">
                    <div class="camera-viewport" id="kioskViewportBox">
                        <video id="kioskVideo" autoplay playsinline muted data-eye-inspection="<?= htmlspecialchars(API_BASE_URL . '/inspect', ENT_QUOTES, 'UTF-8') ?>"></video>
                        <canvas id="kioskOverlayCanvas" class="overlay-canvas"></canvas>
                        <canvas id="kioskGuideCanvas" class="overlay-canvas"></canvas>
                        <canvas id="kioskCanvas" style="display: none;"></canvas>

                        <div class="cam-badge-top-left">
                            <span class="pulse-dot"></span>
                            <span class="font-mono">KIOSK SCANNER HD</span>
                        </div>

                        <div class="cam-badge-top-right">
                            <span class="badge bg-primary bg-opacity-20 text-info border border-info border-opacity-30 px-3 py-2 font-mono" id="kioskPresenceBadge">
                                <i class="fas fa-radar me-1"></i> Chờ tiếp cận
                            </span>
                        </div>

                        <div class="distance-chip" id="distanceChip" data-state="none" role="status" aria-live="polite">
                            <i class="fas fa-user"></i>
                            <div>
                                <div class="chip-title">Đưa khuôn mặt vào khung</div>
                                <div class="chip-sub">Đứng trước camera, nhìn thẳng, thấy đủ cả hai mắt.</div>
                            </div>
                        </div>
                        <div class="distance-gauge" id="distanceGauge" data-state="none" aria-hidden="true">
                            <span>Gần</span>
                            <div class="gauge-track">
                                <span class="zone zone-close"></span><span class="zone zone-ideal"></span><span class="zone zone-near"></span><span class="zone zone-far"></span>
                                <span class="gauge-marker"></span>
                            </div>
                            <span>Xa</span>
                        </div>
                        <div class="ir-progress" id="irProgress">
                            <div class="ir-title"><span>Đưa camera hồng ngoại sát một mắt (khoảng 10 cm)</span><span id="irCount">0/4</span></div>
                            <div class="ir-seg-row"><div class="ir-seg">1</div><div class="ir-seg">2</div><div class="ir-seg">3</div><div class="ir-seg">4</div></div>
                        </div>

                        <div class="cam-status-pill" id="kioskStatusPill">
                            <i class="fas fa-user-clock text-info me-1"></i> Chờ người tiếp cận... (Đứng trước camera để mở cửa)
                        </div>
                    </div>

                    <!-- Compact Camera Switcher -->
                    <div class="d-flex align-items-center justify-content-between mt-3 pt-2">
                        <div class="d-flex align-items-center gap-2" style="max-width: 320px;">
                            <i class="fas fa-video text-muted small"></i>
                            <select id="kioskCameraSelect" class="form-select form-select-sm form-select-dark"></select>
                        </div>
                    </div>
                </div>

                <!-- Right: Door Status & Actions (Col 5) -->
                <div class="col-lg-5">
                    <div class="d-flex flex-column gap-3 ps-lg-2">
                        
                        <!-- Mã nhân viên: xác minh 1:1 (đề cương) -->
                        <div class="glass-panel">
                            <label for="employeeCode" class="form-label text-secondary small font-mono fw-bold mb-2">
                                <i class="fas fa-id-badge text-cyan me-1"></i> MÃ NHÂN VIÊN (xác minh 1:1):
                            </label>
                            <input id="employeeCode" type="text" inputmode="numeric" autocomplete="off" maxlength="14"
                                   class="form-control form-select-dark" placeholder="Ví dụ: 12 hoặc EMP12">
                            <div class="small text-secondary mt-1">Nhập mã trước, sau đó nhìn vào camera. Hệ thống chỉ so mống mắt với mẫu của mã này.</div>
                            <div id="methodPicker" class="mt-2" style="display:none"></div>
                        </div>

                        <!-- Room Selection -->
                        <div class="glass-panel">
                            <label class="form-label text-secondary small font-mono fw-bold mb-2">
                                <i class="fas fa-building text-cyan me-1"></i> PHÒNG THÍ NGHIỆM ĐIỀU KHIỂN:
                            </label>
                            <select id="kioskLabSelect" class="form-select form-select-dark">
                                <?php foreach ($labs as $lab): ?>
                                    <option value="<?= $lab['lab_id'] ?>">
                                        <?= htmlspecialchars($lab['lab_name']) ?> (Cấp độ: <?= $lab['security_level'] ?>)
                                    </option>
                                <?php endforeach; ?>
                            </select>
                        </div>

                        <!-- Live Door Status Banner -->
                        <div class="door-status-banner door-status-locked" id="doorBanner">
                            <div class="fs-2" id="doorIconBox">
                                <i class="fas fa-lock text-rose" id="doorIcon"></i>
                            </div>
                            <div class="text-start">
                                <div class="fs-5 fw-bold" id="doorTitle">CỬA ĐANG KHÓA (LOCKED)</div>
                                <div class="small text-secondary" id="doorSub">Nhìn thẳng vào camera. Chờ “bíp” rồi nhắm mắt, giữ nhắm đến “bíp bíp” rồi mở mắt.</div>
                            </div>
                        </div>

                        <!-- Controls -->
                        <div class="glass-panel d-flex flex-column gap-2">
                            <div class="d-flex align-items-center justify-content-between mb-2">
                                <div class="d-flex align-items-center gap-2">
                                    <div class="pulse-dot"></div>
                                    <span class="small font-mono fw-bold text-white">Tự Động Nhận Diện (Smart Presence)</span>
                                </div>
                                <span class="badge bg-success bg-opacity-20 text-emerald font-mono small" id="autoStatusText">ĐANG BẬT</span>
                            </div>

                            <button type="button" class="btn btn-secondary-dark w-100 py-2 justify-content-center" id="btnToggleAuto" onclick="toggleAutoScan()">
                                <i class="fas fa-pause me-1"></i> Tạm dừng tự động quét
                            </button>

                            <button type="button" class="btn btn-cyan-gradient w-100 py-2 justify-content-center mt-1" id="btnManualScan" onclick="performScan()">
                                <i class="fas fa-camera me-1"></i> Quét Ngay Thủ Công (Phím Space)
                            </button>
                        </div>

                        

                    </div>
                </div>

            </div>
        </div>
    </main>

    <!-- SweetAlert2 -->
    <script src="https://cdn.jsdelivr.net/npm/sweetalert2@11"></script>
    <!-- Biometric Scanner HUD Engine v3.0 -->
    <script src="assets/js/iris_scanner_hud.js"></script>
    <script src="assets/js/active_liveness.js?v=20261213-2"></script>
    <script src="assets/js/camera_picker.js?v=20261222"></script>
    <script src="assets/js/two_step_scan.js?v=2"></script>
    <script src="assets/js/face_guide.js?v=20261210"></script>
    <script>window.IRIS_TWO_STEP = <?= iris_two_step_required() ? 'true' : 'false' ?>; IrisCamera.preferRgb = window.IRIS_TWO_STEP;</script>

    <script src="assets/js/method_picker.js?v=20261222"></script>
<script>if (window.IRIS_TWO_STEP) IrisMethod.force('iriscode');</script>
<script>
        // Clock
        function updateKioskClock() {
            const now = new Date();
            const timeStr = now.toTimeString().split(' ')[0];
            const clockEl = document.getElementById('kioskClock');
            if (clockEl) clockEl.textContent = timeStr;
        }
        setInterval(updateKioskClock, 1000);
        updateKioskClock();

        const video = document.getElementById('kioskVideo');
        const eyeInspectionUrl = video.dataset.eyeInspection;
        const overlayCanvas = document.getElementById('kioskOverlayCanvas');
        const canvas = document.getElementById('kioskCanvas');
        const ctx = canvas.getContext('2d');
        const cameraSelect = document.getElementById('kioskCameraSelect');
        const labSelect = document.getElementById('kioskLabSelect');
        const employeeCodeInput = document.getElementById('employeeCode');
        const employeeCode = () => employeeCodeInput.value.trim();
        const statusPill = document.getElementById('kioskStatusPill');
        FaceGuide.init(document.getElementById('kioskGuideCanvas'), { isBusy: () => isScanning });
        setInterval(() => { document.getElementById('kioskViewportBox').dataset.scanning = isScanning ? '1' : '0'; }, 150);
        function irProgress(p) {
            const box = document.getElementById('irProgress');
            if (!p) { box.classList.remove('show'); return; }
            box.classList.add('show');
            box.querySelectorAll('.ir-seg').forEach((el, i) => el.classList.toggle('on', i < p.got));
            document.getElementById('irCount').textContent = p.got + '/' + p.wanted;
        }
        const doorBanner = document.getElementById('doorBanner');
        const doorIcon = document.getElementById('doorIcon');
        const doorTitle = document.getElementById('doorTitle');
        const doorSub = document.getElementById('doorSub');
        const btnToggle = document.getElementById('btnToggleAuto');
        const btnManualScan = document.getElementById('btnManualScan');
        const idleManualScanHtml = btnManualScan.innerHTML;
        let resultManualScanHtml = null;
        const autoStatusText = document.getElementById('autoStatusText');
        const presenceBadge = document.getElementById('kioskPresenceBadge');

        let currentStream = null;
        let isScanning = false;
        let scanController = null;
        let autoNeedsClear = false;
        let scanResultVisible = false;
        let doorResetTimer = null;
        let isAutoPresenceActive = true;
        let stableLockFrames = 0;
        const REQUIRED_STABLE_FRAMES = 2;
        let smoothEyeX = 0, smoothEyeY = 0;
        let consecutiveEmptyFrames = 0;
        let lastTrackPos = { x: 0, y: 0 };
        let visionLoopTimer = null;
        let visionGeneration = 0;

        // Initialize HUD v3.0
        const kioskHUD = new IrisScannerHUD(overlayCanvas, {
            primaryColor: '#38bdf8',
            lockColor: '#10b981',
            warningColor: '#f59e0b',
            spoofColor: '#ef4444',
            successColor: '#22c55e',
            soundEnabled: true
        });

        async function initCamera(deviceId = null) {
            if (scanController) scanController.abort(new Error('Đã đổi camera. Chờ camera sẵn sàng rồi bấm quét lại.'));
            clearTimeout(visionLoopTimer);
            visionGeneration++;
            latestVision = { timestamp: 0, visionUnavailable: true };
            stableLockFrames = 0;
            if (currentStream) {
                currentStream.getTracks().forEach(t => t.stop());
            }


            try {
                const opened = await IrisCamera.open(deviceId);
                currentStream = opened.stream;
                IrisCamera.fill(cameraSelect, opened.devices, opened.deviceId);
                video.srcObject = currentStream;
                await video.play();

                if (video.videoWidth && video.videoHeight) {
                    const box = document.getElementById('kioskViewportBox');
                    if (box) box.style.aspectRatio = `${video.videoWidth} / ${video.videoHeight}`;
                }

                statusPill.innerHTML = '<i class="fas fa-arrows-to-eye text-cyan me-1"></i> Camera Kiosk sẵn sàng • Nhìn vào màn hình để mở cửa...';
                startSmartEyeTracking();
            } catch (err) {
                console.error("Camera Error:", err);
                statusPill.innerHTML = '<i class="fas fa-triangle-exclamation text-rose me-1"></i> Không tìm thấy camera!';
            }
        }

        async function populateCameraList() {
            try {
                const devices = await navigator.mediaDevices.enumerateDevices();
                const videoDevices = devices.filter(d => d.kind === 'videoinput');
                cameraSelect.innerHTML = '';
                videoDevices.forEach((dev, idx) => {
                    const opt = document.createElement('option');
                    opt.value = dev.deviceId;
                    opt.text = dev.label || `Camera ${idx + 1}`;
                    cameraSelect.appendChild(opt);
                });
            } catch (e) {}
        }

        cameraSelect.addEventListener('change', () => initCamera(cameraSelect.value));

        // Gate scanning on the same server-side face/eye detector used for enrollment and verification.
        const visionCanvas = document.createElement('canvas');
        const visionCtx = visionCanvas.getContext('2d');
        let latestVision = { timestamp: 0, visionUnavailable: true };
        let lastServerEye = null;

        function analyzeCameraFrame() {
            if (!latestVision.timestamp || Date.now() - latestVision.timestamp > 1800) {
                return { hasPerson: false, isOpenEye: false, isHandCovered: false, isSteady: false, eyePos: null, visionUnavailable: true };
            }
            return latestVision;
        }

        function startSmartEyeTracking() {
            if (visionLoopTimer) clearTimeout(visionLoopTimer);
            visionGeneration++;
            latestVision = { timestamp: 0, visionUnavailable: true };
            lastServerEye = null;
            inspectCameraFrame();
        }

        async function inspectCameraFrame() {
            const generation = visionGeneration;
            if (isScanning) {
                visionLoopTimer = setTimeout(inspectCameraFrame, 200);
                return;
            }
            if (!video || !video.videoWidth) {
                visionLoopTimer = setTimeout(inspectCameraFrame, 300);
                return;
            }

            try {
                const scale = Math.min(1, 640 / video.videoWidth);
                visionCanvas.width = Math.max(1, Math.round(video.videoWidth * scale));
                visionCanvas.height = Math.max(1, Math.round(video.videoHeight * scale));
                visionCtx.drawImage(video, 0, 0, visionCanvas.width, visionCanvas.height);
                const blob = await new Promise(resolve => visionCanvas.toBlob(resolve, 'image/jpeg', 0.72));
                if (!blob) throw new Error('Could not capture frame');

                const formData = new FormData();
                formData.append('file', blob, 'camera_frame.jpg');
                const result = await IrisLiveness.jsonRequest(eyeInspectionUrl, {
                    method: 'POST', body: formData
                }, 5000);
                if (generation !== visionGeneration) return;
                FaceGuide.update(result.guide);
                const position = result.eye_position;
                const isSteady = !!position && (!lastServerEye || Math.hypot(position.x - lastServerEye.x, position.y - lastServerEye.y) < 0.12);
                if (position) lastServerEye = position;
                else lastServerEye = null;
                const cw = video.offsetWidth || video.clientWidth || 640;
                const ch = video.offsetHeight || video.clientHeight || 480;
                latestVision = {
                    hasPerson: !!result.face_detected,
                    isOpenEye: !!result.face_detected && !!result.eye_detected,
                    isHandCovered: false,
                    isSteady,
                    message: result.message,
                    eyePos: position ? { x: (1 - position.x) * cw, y: position.y * ch } : null,
                    timestamp: Date.now(),
                    visionUnavailable: false
                };
            } catch (error) {
                if (generation !== visionGeneration) return;
                latestVision = { timestamp: Date.now(), visionUnavailable: true };
                FaceGuide.update(null);
                console.error('AI eye inspection failed:', error);
            } finally {
                if (generation === visionGeneration) {
                    if (!isScanning) processVisionFrame();
                    visionLoopTimer = setTimeout(inspectCameraFrame, 60);
                }
            }
        }

        function processVisionFrame() {
            if (!video || !video.videoWidth) return;

            const vision = analyzeCameraFrame();

            if (vision.visionUnavailable) {
                stableLockFrames = 0;
                kioskHUD.setTarget(0, 0, 45, false);
                kioskHUD.setState('STANDBY');
                kioskHUD.setLockProgress(0);
                if (statusPill && !isScanning && !scanResultVisible) {
                    statusPill.innerHTML = '<i class="fas fa-triangle-exclamation text-rose me-1"></i> Không kết nối được dịch vụ nhận diện mắt';
                }
                return;
            }

            if (!vision.hasPerson) {
                consecutiveEmptyFrames++;
                stableLockFrames = 0;
                kioskHUD.setTarget(0, 0, 45, false);
                kioskHUD.setState('STANDBY');
                kioskHUD.setLockProgress(0);

                if (consecutiveEmptyFrames >= 2) {
                    autoNeedsClear = false;
                    if (presenceBadge) {
                        presenceBadge.className = 'badge bg-primary bg-opacity-20 text-info border border-info border-opacity-30 px-3 py-2 font-mono';
                        presenceBadge.innerHTML = '<i class="fas fa-radar me-1"></i> Chờ tiếp cận';
                    }
                    if (statusPill && !isScanning && !scanResultVisible) {
                        statusPill.textContent = vision.message || 'Chờ người tiếp cận... Đứng trước camera để mở cửa.';
                    }
                }
                return;
            }

            consecutiveEmptyFrames = 0;

            if (vision.isHandCovered || !vision.isOpenEye || !vision.eyePos) {
                stableLockFrames = Math.max(0, stableLockFrames - 2);
                kioskHUD.setLockProgress(0);

                if (vision.isHandCovered) {
                    kioskHUD.setState('WARNING', 'TAY CHE MẮT');
                    if (presenceBadge) {
                        presenceBadge.className = 'badge bg-warning bg-opacity-20 text-warning border border-warning border-opacity-30 px-3 py-2 font-mono';
                        presenceBadge.innerHTML = '<i class="fas fa-hand-paper me-1"></i> Tay che mắt';
                    }
                    if (statusPill && !isScanning && !scanResultVisible) {
                        statusPill.innerHTML = '<i class="fas fa-hand-paper text-warning me-1"></i> Phát hiện bàn tay đang che mắt. Vui lòng bỏ tay ra để mở cửa';
                    }
                } else {
                    kioskHUD.setState('WARNING', 'MẮT BỊ CHE / CHƯA RÕ');
                    if (presenceBadge) {
                        presenceBadge.className = 'badge bg-warning bg-opacity-20 text-warning border border-warning border-opacity-30 px-3 py-2 font-mono';
                        presenceBadge.innerHTML = '<i class="fas fa-eye-slash me-1"></i> Mắt chưa rõ';
                    }
                    if (statusPill && !isScanning && !scanResultVisible) {
                        statusPill.innerHTML = '<i class="fas fa-eye-slash text-warning me-1"></i> Bỏ tay khỏi mặt, mở mắt và nhìn thẳng vào camera';
                    }
                }
                return;
            }

            if (smoothEyeX === 0) {
                smoothEyeX = vision.eyePos.x;
                smoothEyeY = vision.eyePos.y;
            } else {
                smoothEyeX += (vision.eyePos.x - smoothEyeX) * 0.45;
                smoothEyeY += (vision.eyePos.y - smoothEyeY) * 0.45;
            }
            const targetX = smoothEyeX;
            const targetY = smoothEyeY;

            if (autoNeedsClear) {
                stableLockFrames = 0;
                kioskHUD.setLockProgress(0);
                kioskHUD.setState('STANDBY');
                if (!scanResultVisible) statusPill.textContent = 'Bấm quét thủ công để thử lại.';
                return;
            }

            if (presenceBadge) {
                presenceBadge.className = 'badge bg-success bg-opacity-20 text-emerald border border-success border-opacity-30 px-3 py-2 font-mono';
                presenceBadge.innerHTML = '<i class="fas fa-eye me-1"></i> Mắt hợp lệ';
            }

            const jitter = Math.hypot(targetX - lastTrackPos.x, targetY - lastTrackPos.y);
            lastTrackPos = { x: targetX, y: targetY };

            if (jitter < 80 || vision.isSteady) {
                stableLockFrames++;
                const lockPercent = Math.min(100, Math.round((stableLockFrames / REQUIRED_STABLE_FRAMES) * 100));

                kioskHUD.setState('LOCKING', `CĂN CHỈNH: ${lockPercent}%`);
                kioskHUD.setTarget(targetX, targetY, 40, true);
                kioskHUD.setLockProgress(lockPercent / 100);

                if (statusPill && !isScanning && !scanResultVisible) {
                    statusPill.innerHTML = `<i class="fas fa-spinner fa-spin text-primary me-1"></i> Đang căn chỉnh mống mắt: <strong>${lockPercent}%</strong>... Nhìn thẳng`;
                }

                // Tự quét chỉ khi đã nhập mã nhân viên (xác minh 1:1).
                if (lockPercent >= 100 && isAutoPresenceActive && !isScanning && employeeCode()) {
                    stableLockFrames = 0;
                    performScan();
                }
            } else {
                stableLockFrames = Math.max(0, stableLockFrames - 1);
                const lockPercent = Math.min(100, Math.round((stableLockFrames / REQUIRED_STABLE_FRAMES) * 100));
                kioskHUD.setLockProgress(lockPercent / 100);

                if (statusPill && !isScanning && !scanResultVisible) {
                    statusPill.innerHTML = '<i class="fas fa-arrows-to-eye text-primary me-1"></i> Đã bắt điểm mắt - Vui lòng nhìn thẳng và giữ yên...';
                }
            }
        }

        async function performScan() {
            if (isScanning) return;
            if (!employeeCode()) {
                showLockedDoor('NHẬP MÃ NHÂN VIÊN', 'Nhập mã nhân viên rồi nhìn vào camera để xác minh.');
                employeeCodeInput.focus();
                return;
            }
            scanResultVisible = false;
            resultManualScanHtml = null;
            clearTimeout(doorResetTimer);
            showLockedDoor('ĐANG ĐỐI CHIẾU MỐNG MẮT', 'Giữ mắt mở và nhìn thẳng vào camera');
            isScanning = true;
            scanController = new AbortController();
            autoNeedsClear = true;
            stableLockFrames = 0;
            kioskHUD.setLockProgress(0);
            kioskHUD.setState('STANDBY');
            kioskHUD.setTarget(0, 0, 45, false);
            btnManualScan.disabled = true;
            btnManualScan.innerHTML = '<i class="fas fa-spinner fa-spin me-1"></i> Đang xác thực...';

            statusPill.innerHTML = '<i class="fas fa-spinner fa-spin text-primary me-2"></i> Đang chụp và xác thực sinh trắc mống mắt...';

            try {
                let data;
                if (window.IRIS_TWO_STEP) {
                    data = await IrisTwoStep.run(video, 'verify_process.php', () => { const form = new FormData(); form.append('lab_id', labSelect.value); form.append('employee_code', employeeCode()); form.append('method', IrisMethod.value()); return form; },
                        scanController.signal, message => { statusPill.textContent = message; }, () => initCamera(), irProgress);
                } else {
                    // Kiểm tra người thật theo chuỗi khung hình rồi mới gửi đúng khung hình đã được cấp proof.
                    const verified = await IrisLiveness.captureVerified(video, scanController.signal, message => {
                        statusPill.textContent = message;
                    });
                    const formData = new FormData();
                    formData.append('eye_image', verified.blob, 'kiosk_scan.jpg');
                    formData.append('liveness_proof', verified.proof);
                    formData.append('lab_id', labSelect.value);
                    formData.append('employee_code', employeeCode());
                formData.append('method', IrisMethod.value());

                    data = await IrisLiveness.jsonRequest('verify_process.php', {
                        method: 'POST', body: formData
                    }, 8000);
                }

                if (data.status === 'success' && data.door_status === 'UNLOCKED') {
                    // TRƯỜNG HỢP 1: CÓ TRONG CSDL -> CẤP QUYỀN MỞ CỬA
                    scanResultVisible = true;
                    kioskHUD.setState('SUCCESS');
                    
                    // Unlock Door Banner
                    doorBanner.className = 'door-status-banner door-status-unlocked';
                    doorIcon.className = 'fas fa-door-open text-emerald';
                    doorTitle.textContent = `ĐƯỢC PHÉP VÀO • ${data.user_name || 'Nhân viên'}`;
                    doorSub.textContent = `Điểm ${IrisMethod.label()}: ${(data.confidence / 100).toFixed(4)} • Phiên truy cập hợp lệ`;

                    statusPill.innerHTML = `<i class="fas fa-check-circle text-emerald me-1"></i> Được phép vào: <strong>${data.user_name || 'Nhân viên'}</strong>. Cửa đã mở!`;

                    doorResetTimer = setTimeout(() => {
                        showLockedDoor('CỬA ĐANG KHÓA', 'Sẵn sàng quét mống mắt');
                    }, 5000);

                } else {
                    scanResultVisible = true;
                    autoNeedsClear = true;
                    resultManualScanHtml = '<i class="fas fa-rotate-right me-1"></i> Quét lại';

                    if (data.status_code === 'EYES_CLOSED') {
                        // TRƯỜNG HỢP 4: NHẮM MẮT -> CẢNH BÁO NHẮM MẮT
                        kioskHUD.setState('WARNING', 'NHẮM MẮT');
                        showLockedDoor('CẢNH BÁO: NHẮM MẮT', data.message || 'Phát hiện nhắm mắt. Vui lòng mở cả hai mắt để quét.');
                        statusPill.innerHTML = `<i class="fas fa-eye-slash text-warning me-1"></i> ${data.message || 'Phát hiện nhắm mắt. Vui lòng mở to mắt nhìn thẳng vào camera.'}`;

                    } else if (data.spoof_detected || data.status_code === 'SPOOF_DETECTED') {
                        // TRƯỜNG HỢP 3: ẢNH TĨNH / GIẢ MẠO -> BÁO GIẢ MẠO NGAY
                        kioskHUD.setState('SPOOF', 'CẢNH BÁO GIẢ MẠO');
                        showLockedDoor('CẢNH BÁO GIẢ MẠO', data.message || 'Phát hiện ảnh tĩnh hoặc thiết bị hiển thị không phải người thật.');
                        statusPill.innerHTML = `<i class="fas fa-triangle-exclamation text-rose me-1"></i> ${data.message || 'CẢNH BÁO GIẢ MẠO: Phát hiện ảnh tĩnh / thiết bị hiển thị!'}`;

                    } else {
                        // TRƯỜNG HỢP 2: KHÔNG CÓ TRONG CSDL -> BÁO NGƯỜI LẠ, CHẶN CỬA
                        kioskHUD.setState('STANDBY');
                        showLockedDoor('CHẶN TRUY CẬP: NGƯỜI LẠ', data.message || 'Khách lạ chưa đăng ký. Cửa khóa an toàn.');
                        statusPill.innerHTML = `<i class="fas fa-user-xmark text-rose me-1"></i> ${data.message || 'CHẶN TRUY CẬP: Khách lạ chưa đăng ký. Cửa khóa an toàn.'}`;
                    }
                }

            } catch (err) {
                scanResultVisible = true;
                autoNeedsClear = true;
                resultManualScanHtml = '<i class="fas fa-rotate-right me-1"></i> Kiểm tra lỗi — quét lại';
                kioskHUD.setState('STANDBY');
                console.error("Scan Error:", err);
                showLockedDoor('QUÉT CHƯA HOÀN TẤT', err.message || 'Lỗi camera hoặc kết nối AI.');
                statusPill.textContent = `Xác thực chưa hoàn tất: ${err.message || 'Lỗi camera hoặc kết nối AI.'} Bấm quét thủ công để thử lại.`;
            } finally {
                isScanning = false;
                scanController = null;
                employeeCodeInput.value = '';   // kiosk dùng chung: người sau nhập mã của mình
                btnManualScan.disabled = false;
                btnManualScan.innerHTML = resultManualScanHtml || idleManualScanHtml;
            }
        }

        function showLockedDoor(title, message) {
            doorBanner.className = 'door-status-banner door-status-locked';
            doorIcon.className = 'fas fa-lock text-rose';
            doorTitle.textContent = title;
            doorSub.textContent = message;
        }

        function toggleAutoScan() {
            isAutoPresenceActive = !isAutoPresenceActive;
            if (isAutoPresenceActive) {
                if (!isScanning) {
                    autoNeedsClear = false;
                    scanResultVisible = false;
                }
                btnToggle.innerHTML = '<i class="fas fa-pause me-1"></i> Tạm dừng tự động quét';
                btnToggle.className = 'btn btn-secondary-dark w-100 py-2 justify-content-center';
                autoStatusText.className = 'badge bg-success bg-opacity-20 text-emerald font-mono small';
                autoStatusText.textContent = 'ĐANG BẬT';
                statusPill.innerHTML = '<i class="fas fa-radar text-info me-1"></i> Đã bật radar. Chờ người tiếp cận...';
            } else {
                if (scanController) scanController.abort(new Error('Đã dừng tự động quét. Bấm quét thủ công khi bạn sẵn sàng.'));
                btnToggle.innerHTML = '<i class="fas fa-play me-1"></i> Kích hoạt tự động quét';
                btnToggle.className = 'btn btn-secondary-dark w-100 py-2 justify-content-center';
                autoStatusText.className = 'badge bg-secondary bg-opacity-20 text-muted font-mono small';
                autoStatusText.textContent = 'ĐANG TẮT';
                statusPill.innerHTML = '<i class="fas fa-hand me-1"></i> Tự động quét đã TẮT. Bấm nút bên dưới để quét thủ công.';
            }
        }

        window.addEventListener('keydown', (e) => {
            if (e.code === 'Space' && !['SELECT', 'INPUT'].includes(e.target.tagName) && !isScanning) {
                e.preventDefault();
                performScan();
            }
        });

        window.addEventListener('DOMContentLoaded', () => {
            initCamera();
        });
    </script>
</body>
</html>
