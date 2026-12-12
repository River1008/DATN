<?php
require_once __DIR__ . '/includes/two_step.php';
/**
 * TRANG ĐĂNG NHẬP SINH TRẮC MỐNG MẮT (PHIÊN BẢN CHUYÊN NGHIỆP v3.0)
 * Giao diện Dark Slate Chuẩn An Ninh Phòng Lab • Tự Động Bắt Điểm Mắt 60 FPS
 */
require_once __DIR__ . '/includes/http_security.php';
iris_session_start();

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/auth_guard.php';

// Nếu đã đăng nhập -> Điều hướng thông minh
if (is_logged_in()) {
    if (is_admin()) {
        header('Location: dashboard.php');
    } else {
        header('Location: user_portal.php');
    }
    exit;
}

$error = null;

// Xử lý đăng nhập bằng Mật khẩu (Dự phòng cho Quản trị viên)
if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_POST['action']) && $_POST['action'] === 'password_login') {
    require_once __DIR__ . '/includes/admin_auth.php';
    $username = trim($_POST['username'] ?? '');
    $password = (string)($_POST['password'] ?? '');

    // Đề cương: không ghi cứng mật khẩu; kiểm tra bằng password_verify() trên bảng admin_users.
    $lockedFor = iris_login_locked_seconds($username);
    $adminRow = $lockedFor > 0 ? null : iris_admin_verify($pdo, $username, $password);
    if ($adminRow) {
        iris_login_clear_failures($username);
        session_regenerate_id(true);   // chống cố định phiên (session fixation)
        $_SESSION['admin_logged_in'] = true;
        $_SESSION['logged_in']       = true;
        $_SESSION['user_id']         = 'ADMIN_MASTER';
        $_SESSION['user_name']       = 'Quản Trị Viên (' . $adminRow['username'] . ')';
        $_SESSION['user_email']      = 'admin@iris-security.lab';
        $_SESSION['user_role']       = 'Quản trị viên';
        $_SESSION['is_admin']        = true;
        $_SESSION['auth_method']     = 'CREDENTIALS';
        $_SESSION['lab_id']          = 1;
        $_SESSION['login_time']      = date('H:i:s d/m/Y');

        try {
            // Nhật ký kiểm toán: gắn với nhân viên liên kết tài khoản admin (nếu có), không đoán ID.
            $stmt = $pdo->prepare("INSERT INTO access_logs (emp_id, lab_id, action, confidence_score, ai_reason, match_method) VALUES (?, 1, 'ENTRY_GRANTED', 100.0, ?, 'PASSWORD')");
            $stmt->execute([$adminRow['emp_id'] ?: null, 'ĐĂNG NHẬP QUẢN TRỊ BẰNG MẬT KHẨU [' . $adminRow['username'] . ']']);
        } catch (Exception $e) {}

        header('Location: dashboard.php');
        exit;
    } else {
        if ($lockedFor > 0) {
            $error = "Đăng nhập sai quá nhiều lần. Thử lại sau " . ceil($lockedFor / 60) . " phút.";
        } else {
            iris_login_record_failure($username);
            $error = "Tài khoản hoặc mật khẩu Quản trị viên không chính xác!";
        }
    }
}
?>
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Cổng Xác Thực Mống Mắt Sinh Trắc Học - Iris Lab Security</title>
    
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
            --bg-deep: #f8fafc;
            --bg-card: #ffffff;
            --border-glass: #e2e8f0;
            --accent-blue: #2563eb;
            --accent-indigo: #4f46e5;
            --accent-emerald: #059669;
            --accent-amber: #d97706;
            --accent-rose: #e11d48;
        }

        body {
            background-color: var(--bg-deep);
            min-height: 100vh;
            color: #0f172a;
            font-family: 'Inter', -apple-system, system-ui, sans-serif;
            display: flex;
            flex-direction: column;
            letter-spacing: -0.01em;
        }

        .login-page-container {
            flex: 1;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 2rem 1.25rem;
        }

        .terminal-panel {
            width: 100%;
            max-width: 1100px;
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 20px;
            box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.02);
            overflow: hidden;
            transition: all 0.3s ease;
        }

        /* Top Bar */
        .terminal-header {
            padding: 1.2rem 2rem;
            background: #ffffff;
            border-bottom: 1px solid #e2e8f0;
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 1.25rem;
        }

        .brand-badge {
            width: 42px;
            height: 42px;
            border-radius: 12px;
            background: #eff6ff;
            border: 1px solid #bfdbfe;
            display: flex;
            align-items: center;
            justify-content: center;
            color: #2563eb;
            font-size: 1.2rem;
        }

        /* Nav Pills */
        .mode-tabs {
            display: inline-flex;
            background: #f1f5f9;
            padding: 4px;
            border-radius: 9999px;
            border: 1px solid #e2e8f0;
            gap: 4px;
        }

        .mode-tab-btn {
            border: none;
            background: transparent;
            color: #64748b;
            font-weight: 500;
            font-size: 0.875rem;
            padding: 0.5rem 1.2rem;
            border-radius: 9999px;
            transition: all 0.2s ease;
            display: flex;
            align-items: center;
            gap: 0.55rem;
        }

        .mode-tab-btn:hover {
            color: #0f172a;
        }

        .mode-tab-btn.active {
            background: #ffffff;
            color: #2563eb;
            font-weight: 600;
            box-shadow: 0 1px 3px rgba(0, 0, 0, 0.08);
        }

        /* Camera Box */
        .camera-viewport {
            position: relative;
            background: #0f172a;
            border-radius: 16px;
            overflow: hidden;
            border: 1px solid #cbd5e1;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
            aspect-ratio: 16 / 10;
            max-height: 460px;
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

        /* Badges over camera */
        .cam-badge-top-left {
            position: absolute;
            top: 14px;
            left: 14px;
            background: rgba(255, 255, 255, 0.92);
            backdrop-filter: blur(8px);
            padding: 0.3rem 0.8rem;
            border-radius: 9999px;
            border: 1px solid rgba(0, 0, 0, 0.08);
            font-size: 0.75rem;
            font-weight: 600;
            color: #0f172a;
            display: flex;
            align-items: center;
            gap: 0.5rem;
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
            bottom: 16px;
            left: 50%;
            transform: translateX(-50%);
            background: rgba(255, 255, 255, 0.95);
            backdrop-filter: blur(12px);
            border: 1px solid #cbd5e1;
            padding: 0.55rem 1.4rem;
            border-radius: 9999px;
            font-size: 0.85rem;
            font-weight: 600;
            color: #0f172a;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.1);
            display: flex;
            align-items: center;
            gap: 0.55rem;
            white-space: nowrap;
            z-index: 6;
            max-width: 90%;
            text-overflow: ellipsis;
            overflow: hidden;
            transition: all 0.25s ease;
        }

        /* Glass Panels */
        .glass-panel {
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 14px;
            padding: 1.35rem;
            transition: all 0.2s ease;
        }

        .glass-panel:hover {
            border-color: #cbd5e1;
            background: #f1f5f9;
        }

        /* Custom Form Controls */
        .form-select-dark, .form-control-dark {
            background: #ffffff !important;
            border: 1px solid #cbd5e1 !important;
            color: #0f172a !important;
            border-radius: 8px;
            padding: 0.55rem 0.85rem;
            font-size: 0.875rem;
            transition: all 0.15s ease;
        }

        .form-select-dark:focus, .form-control-dark:focus {
            border-color: #2563eb !important;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.12) !important;
        }

        .btn-primary-soft {
            background: #2563eb;
            border: 1px solid #2563eb;
            color: #ffffff;
            font-weight: 600;
            border-radius: 10px;
            padding: 0.75rem 1.4rem;
            box-shadow: 0 2px 4px rgba(37, 99, 235, 0.2);
            transition: all 0.15s ease;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 0.55rem;
        }

        .btn-primary-soft:hover {
            background: #1d4ed8;
            border-color: #1d4ed8;
            color: #ffffff;
            box-shadow: 0 4px 8px rgba(37, 99, 235, 0.3);
            transform: translateY(-1px);
        }

        .btn-secondary-dark {
            background: #ffffff;
            border: 1px solid #cbd5e1;
            color: #475569;
            font-weight: 500;
            border-radius: 8px;
            padding: 0.55rem 1rem;
            transition: all 0.15s ease;
            display: inline-flex;
            align-items: center;
            gap: 0.5rem;
        }

        .btn-secondary-dark:hover {
            background: #f8fafc;
            color: #0f172a;
            border-color: #94a3b8;
        }

        /* Pulse Animation */
        .pulse-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background-color: #059669;
            box-shadow: 0 0 0 rgba(5, 150, 105, 0.4);
            animation: pulse-ring 2s infinite;
        }

        @keyframes pulse-ring {
            0% { box-shadow: 0 0 0 0 rgba(5, 150, 105, 0.4); }
            70% { box-shadow: 0 0 0 6px rgba(5, 150, 105, 0); }
            100% { box-shadow: 0 0 0 0 rgba(5, 150, 105, 0); }
        }

        /* Metric progress bar */
        .progress-thin {
            height: 6px;
            background: #e2e8f0;
            border-radius: 9999px;
            overflow: hidden;
        }

        .progress-thin .progress-bar {
            background: #2563eb;
            transition: width 0.15s ease;
        }
    </style>
    <link href="assets/css/login_v2.css?v=20261209" rel="stylesheet">
</head>
<body>

<div class="login-page-container">
    <div class="terminal-panel">

        <!-- Top Header Navigation -->
        <header class="terminal-header">
            <div class="d-flex align-items-center gap-3">
                <div class="brand-badge">
                    <i class="fas fa-eye text-primary"></i>
                </div>
                <div>
                    <div class="d-flex align-items-center gap-2">
                        <h5 class="mb-0 fw-bold text-dark tracking-wide">HỆ THỐNG XÁC THỰC MỐNG MẮT</h5>
                        <span class="badge bg-primary bg-opacity-10 text-primary border border-primary border-opacity-25 small fw-semibold">Doanh Nghiệp</span>
                    </div>
                    <p class="text-secondary small mb-0">Cổng Kiểm Soát Ra Vào Sinh Trắc Học • Tiêu Chuẩn An Toàn Phòng Lab</p>
                </div>
            </div>

            <!-- Controls & Mode Selector -->
            <div class="d-flex align-items-center gap-3">
                <div class="d-none d-lg-flex align-items-center gap-2 px-3 py-1 rounded-pill" style="background: #f1f5f9; border: 1px solid #e2e8f0;">
                    <span class="pulse-dot"></span>
                    <span class="small text-secondary">Hệ thống: <strong class="text-emerald">Sẵn sàng</strong></span>
                    <span class="text-muted mx-1">|</span>
                    <span id="digitalClock" class="font-mono small text-primary fw-bold">--:--:--</span>
                </div>

                <div class="mode-tabs">
                    <button type="button" class="mode-tab-btn active" id="tabBtnIris" onclick="switchLoginMode('iris')">
                        <i class="fas fa-eye text-primary"></i> Quét Mống Mắt
                    </button>
                    <button type="button" class="mode-tab-btn" id="tabBtnPassword" onclick="switchLoginMode('password')">
                        <i class="fas fa-user-shield text-muted"></i> Quản Trị Viên
                    </button>
                </div>
            </div>
        </header>

        <!-- Main Body -->
        <div class="p-4 p-lg-5">
            
            <!-- VIEW 1: QUÉT KHUÔN MẶT + MỐNG MẮT -->
            <div id="viewIrisMode">
                <div class="row g-4">

                    <!-- Trái: camera toàn mặt, thước khoảng cách -->
                    <div class="col-lg-7">
                        <div class="camera-viewport scan-stage" id="cameraViewportBox">
                            <video id="webcam" autoplay playsinline muted data-eye-inspection="<?= htmlspecialchars(API_BASE_URL . '/inspect', ENT_QUOTES, 'UTF-8') ?>"></video>
                            <canvas id="eyeOverlayCanvas" class="overlay-canvas"></canvas>
                            <canvas id="faceGuideCanvas" class="overlay-canvas"></canvas>
                            <canvas id="snapshotCanvas" style="display: none;"></canvas>

                            <div class="cam-badge-top-left">
                                <span class="pulse-dot"></span>
                                <span class="small">Camera trực tiếp</span>
                            </div>

                            <div class="cam-badge-top-right">
                                <span class="badge bg-secondary bg-opacity-30 text-light px-3 py-2 font-mono" id="presenceStatusBadge">
                                    <i class="fas fa-user-clock me-1"></i> Sẵn sàng
                                </span>
                            </div>

                            <!-- Gợi ý khoảng cách: đổi màu và mũi tên theo vị trí thật của khuôn mặt -->
                            <div class="distance-chip" id="distanceChip" data-state="none" role="status" aria-live="polite">
                                <i class="fas fa-user"></i>
                                <div>
                                    <div class="chip-title">Đưa khuôn mặt vào khung</div>
                                    <div class="chip-sub">Đứng trước camera, nhìn thẳng, thấy đủ cả hai mắt.</div>
                                </div>
                            </div>

                            <!-- Thước khoảng cách: vạch trắng là vị trí khuôn mặt hiện tại -->
                            <div class="distance-gauge" id="distanceGauge" data-state="none" aria-hidden="true">
                                <span>Gần</span>
                                <div class="gauge-track">
                                    <span class="zone zone-close"></span>
                                    <span class="zone zone-ideal"></span>
                                    <span class="zone zone-near"></span>
                                    <span class="zone zone-far"></span>
                                    <span class="gauge-marker"></span>
                                </div>
                                <span>Xa</span>
                            </div>

                            <div class="cam-status-pill" id="scanStatusPill">
                                <i class="fas fa-eye text-info me-1"></i> Vui lòng nhìn tự nhiên vào màn hình camera...
                            </div>
                        </div>

                        <div class="d-flex flex-wrap align-items-center justify-content-between gap-3 mt-3 pt-1">
                            <div class="d-flex align-items-center gap-2 flex-grow-1" style="max-width: 320px;">
                                <i class="fas fa-video text-muted small"></i>
                                <select id="cameraSelect" class="form-select form-select-sm form-select-dark"></select>
                            </div>
                            <div class="form-check form-switch mb-0 d-flex align-items-center gap-2">
                                <input class="form-check-input ms-0" type="checkbox" id="autoScanSwitch" checked style="cursor: pointer;">
                                <label class="form-check-label small text-secondary" for="autoScanSwitch" style="cursor: pointer;">
                                    Tự động quét khi khuôn mặt đúng khoảng cách
                                </label>
                            </div>
                        </div>
                    </div>

                    <!-- Phải: ba bước rõ ràng -->
                    <div class="col-lg-5">
                        <div class="step-card">
                            <div class="d-flex align-items-center justify-content-between mb-3">
                                <div>
                                    <h5 class="fw-bold text-dark mb-1">Xác thực khuôn mặt và mống mắt</h5>
                                    <p class="text-secondary small mb-0">Làm theo ba bước, camera sẽ tự quét khi bạn đã đúng vị trí.</p>
                                </div>
                            </div>

                            <ol class="step-list">
                                <li class="step active" id="step1">
                                    <div class="num"><span>1</span></div>
                                    <div>
                                        <h6>Nhập mã nhân viên</h6>
                                        <p class="mb-2">Hệ thống chỉ so khuôn mặt với mẫu của đúng người này.</p>
                                        <input id="employeeCode" type="text" inputmode="numeric" autocomplete="username" maxlength="14"
                                               class="form-control" placeholder="Ví dụ: 12 hoặc EMP12">
                                        <div id="methodPicker" class="mt-2"></div>
                                    </div>
                                </li>
                                <li class="step" id="step2">
                                    <div class="num"><span>2</span></div>
                                    <div>
                                        <h6>Đặt khuôn mặt vào khung</h6>
                                        <p class="mb-2" id="step2Hint">Nhìn thẳng, đủ sáng. Làm theo mũi tên trên camera: vạch trắng nằm trong vùng xanh là đúng khoảng cách.</p>
                                        <div class="d-flex align-items-center justify-content-between mb-1">
                                            <span class="small text-secondary">Tiến độ căn chỉnh</span>
                                            <span class="font-mono small fw-bold text-primary" id="lockProgressText">0%</span>
                                        </div>
                                        <div class="progress-thin"><div class="progress-bar" id="lockProgressBar" style="width: 0%;"></div></div>
                                    </div>
                                </li>
                                <li class="step" id="step3">
                                    <div class="num"><span>3</span></div>
                                    <div>
                                        <h6>Nhắm và mở mắt theo tiếng bíp</h6>
                                        <p>Nghe “bíp” thì nhắm mắt, nghe “bíp bíp” thì mở mắt. Thời điểm bíp ngẫu nhiên để chống dùng ảnh hoặc video.</p>
                                    </div>
                                </li>
                            </ol>

                            <button type="button" class="btn-scan mt-3 mb-3" id="btnScanNow" title="Phím tắt: Phím Cách (Space)">
                                <i class="fas fa-camera me-2"></i> QUÉT NGAY
                            </button>

                            <div id="scanResultPanel" class="alert alert-info small mb-2" role="status" aria-live="polite" aria-atomic="true">
                                <strong id="scanResultTitle" class="d-block mb-1">Chưa có kết quả xác thực</strong>
                                <span id="scanResultDetail">Nhập mã nhân viên, đặt mặt vào khung rồi làm theo tiếng bíp.</span>
                            </div>

                            <div class="d-flex align-items-center justify-content-between pt-2 border-top">
                                <div class="step-note mb-0">Màn hình kiosk gắn tại cửa phòng lab</div>
                                <a href="kiosk.php" target="_blank" class="btn btn-secondary-dark btn-sm">
                                    <i class="fas fa-arrow-up-right-from-square text-primary"></i> Mở Kiosk
                                </a>
                            </div>
                        </div>
                    </div>

                </div>
            </div>

            <!-- VIEW 2: ĐĂNG NHẬP MẬT KHẨU QUẢN TRỊ VIÊN -->
            <div id="viewPasswordMode" style="display: none;">
                <div class="row justify-content-center py-4">
                    <div class="col-md-7 col-lg-5">
                        <div class="glass-panel p-4 p-md-5">
                            
                            <div class="text-center mb-4">
                                <div class="brand-badge mx-auto mb-3" style="width: 54px; height: 54px;">
                                    <i class="fas fa-user-shield text-primary fs-4"></i>
                                </div>
                                <h4 class="fw-bold text-dark mb-1">Đăng Nhập Quản Trị Viên</h4>
                                <p class="text-secondary small font-mono">Cổng xác thực dự phòng bằng thông tin quản trị</p>
                            </div>

                            <?php if ($error): ?>
                                <div class="alert alert-danger py-2 small mb-4 d-flex align-items-center gap-2">
                                    <i class="fas fa-circle-exclamation fs-5"></i>
                                    <div><?= htmlspecialchars($error) ?></div>
                                </div>
                            <?php endif; ?>

                            <form method="POST">
                                <input type="hidden" name="action" value="password_login">
                                
                                <div class="mb-3">
                                    <label class="form-label small text-secondary">Tài khoản Quản trị</label>
                                    <div class="input-group">
                                        <span class="input-group-text bg-light text-muted border-end-0">
                                            <i class="fas fa-user"></i>
                                        </span>
                                        <input type="text" name="username" class="form-control" required autocomplete="username" placeholder="Nhập tài khoản admin">
                                    </div>
                                </div>

                                <div class="mb-4">
                                    <label class="form-label small text-secondary">Mật khẩu</label>
                                    <div class="input-group">
                                        <span class="input-group-text bg-light text-muted border-end-0">
                                            <i class="fas fa-lock"></i>
                                        </span>
                                        <input type="password" name="password" id="inputAdminPassword" class="form-control" required autocomplete="current-password" placeholder="Nhập mật khẩu">
                                        <button class="btn btn-outline-secondary" type="button" onclick="togglePasswordVisibility()">
                                            <i class="fas fa-eye" id="togglePasswordIcon"></i>
                                        </button>
                                    </div>
                                </div>

                                <button type="submit" class="btn btn-cyber-primary w-100 py-3 mb-3 fs-6">
                                    <i class="fas fa-arrow-right-to-bracket me-2"></i> ĐĂNG NHẬP VÀO BẢNG QUẢN TRỊ
                                </button>

                                <button type="button" class="btn btn-cyber-secondary w-100 py-2 justify-content-center" onclick="switchLoginMode('iris')">
                                    <i class="fas fa-arrow-left me-2"></i> Quay lại Quét Mống Mắt
                                </button>
                            </form>

                        </div>
                    </div>
                </div>
            </div>

        </div>

        <!-- Terminal Footer -->
        <footer class="terminal-header border-top border-bottom-0 py-3 text-secondary small font-mono">
            <div class="d-flex align-items-center gap-2">
                <i class="fas fa-shield-halved text-emerald"></i>
                <span>Xác thực hai bước: khuôn mặt, rồi mống mắt</span>
            </div>
            <div>
                <span>Bản quyền © 2026 Iris Biometric Access System. Bảo mật sinh trắc học cấp độ cao.</span>
            </div>
        </footer>

    </div>
</div>

<!-- SweetAlert2 -->
<script src="https://cdn.jsdelivr.net/npm/sweetalert2@11"></script>
<!-- Biometric Scanner HUD Engine v3.0 -->
<script src="assets/js/iris_scanner_hud.js"></script>
<script src="assets/js/face_guide.js?v=20261210"></script>
<script src="assets/js/active_liveness.js?v=20261213-2"></script>
<script src="assets/js/camera_picker.js?v=20261222"></script>
<script src="assets/js/two_step_scan.js?v=1"></script>
<script>window.IRIS_TWO_STEP = <?= iris_two_step_required() ? 'true' : 'false' ?>; IrisCamera.preferRgb = window.IRIS_TWO_STEP;</script>

<script src="assets/js/method_picker.js?v=20261222"></script>
<script>if (window.IRIS_TWO_STEP) IrisMethod.force('iriscode');</script>
<script>
    // Digital Clock
    function updateClock() {
        const now = new Date();
        const timeStr = now.toTimeString().split(' ')[0];
        const clockEl = document.getElementById('digitalClock');
        if (clockEl) clockEl.textContent = timeStr;
    }
    setInterval(updateClock, 1000);
    updateClock();

    // Mode Switcher (Iris vs Password)
    function switchLoginMode(mode) {
        const viewIris = document.getElementById('viewIrisMode');
        const viewPassword = document.getElementById('viewPasswordMode');
        const tabIris = document.getElementById('tabBtnIris');
        const tabPassword = document.getElementById('tabBtnPassword');

        if (mode === 'password') {
            viewIris.style.display = 'none';
            viewPassword.style.display = 'block';
            tabIris.classList.remove('active');
            tabPassword.classList.add('active');
            passwordMode = true;
            syncCamera();
        } else {
            viewPassword.style.display = 'none';
            viewIris.style.display = 'block';
            tabPassword.classList.remove('active');
            tabIris.classList.add('active');
            passwordMode = false;
            syncCamera();
        }
    }

    // Toggle Password Visibility
    function togglePasswordVisibility() {
        const input = document.getElementById('inputAdminPassword');
        const icon = document.getElementById('togglePasswordIcon');
        if (input.type === 'password') {
            input.type = 'text';
            icon.className = 'fas fa-eye-slash';
        } else {
            input.type = 'password';
            icon.className = 'fas fa-eye';
        }
    }

    // Camera & Biometrics Variables
    const video = document.getElementById('webcam');
    const eyeInspectionUrl = video.dataset.eyeInspection;
    const overlayCanvas = document.getElementById('eyeOverlayCanvas');
    const snapshotCanvas = document.getElementById('snapshotCanvas');
    const cameraSelect = document.getElementById('cameraSelect');
    const statusPill = document.getElementById('scanStatusPill');
    const btnScan = document.getElementById('btnScanNow');
    const employeeCodeInput = document.getElementById('employeeCode');
    const employeeCode = () => employeeCodeInput.value.trim();
    const autoScanSwitch = document.getElementById('autoScanSwitch');
    const presenceBadge = document.getElementById('presenceStatusBadge');
    const lockProgressBar = document.getElementById('lockProgressBar');
    const lockProgressText = document.getElementById('lockProgressText');
    const metricSkin = document.getElementById('metricSkin');
    const metricEye = document.getElementById('metricEye');

    let currentStream = null;
    let isVerifying = false;
    let scanController = null;
    let autoNeedsClear = false;
    let scanResultVisible = false;
    let stableLockFrames = 0;
    const REQUIRED_STABLE_FRAMES = 5; // ~0.4s phản hồi siêu tốc, không bị trễ
    let consecutiveEmptyFrames = 0;
    let lastTrackPos = { x: 0, y: 0 };
    let smoothEyeX = 0, smoothEyeY = 0;
    let visionLoopTimer = null;
    let visionGeneration = 0;

    // Initialize HUD v3.5
    const irisHUD = new IrisScannerHUD(overlayCanvas, {
        primaryColor: '#2563eb',
        focusColor: '#3b82f6',
        lockColor: '#10b981',
        warningColor: '#f59e0b',
        spoofColor: '#ef4444',
        successColor: '#10b981',
        soundEnabled: true
    });

    // Khung khuôn mặt + thước khoảng cách (face_guide.js)
    FaceGuide.init(document.getElementById('faceGuideCanvas'), { isBusy: () => isVerifying });
    const stepEls = [1, 2, 3].map(n => document.getElementById('step' + n));
    function updateSteps() {
        const codeOk = !!employeeCode();
        const dist = FaceGuide.distanceState();
        const states = [codeOk ? 'done' : 'active',
                        !codeOk ? '' : (isVerifying || dist.ok ? 'done' : 'active'),
                        isVerifying ? 'active' : ''];
        stepEls.forEach((el, i) => { if (el) el.className = 'step ' + states[i]; });
        document.body.dataset.locking = (stableLockFrames > 0 && !isVerifying) ? '1' : '0';
        const hint = document.getElementById('step2Hint');
        if (hint && isVerifying) hint.textContent = 'Đã đúng vị trí. Giữ yên và làm theo tiếng bíp.';
        else if (hint) hint.textContent = dist.known ? dist.title + '. ' + dist.hint
            : 'Nhìn thẳng, đủ sáng. Làm theo mũi tên trên camera: vạch trắng nằm trong vùng xanh là đúng khoảng cách.';
    }
    document.addEventListener('faceguide:state', updateSteps);
    employeeCodeInput.addEventListener('input', updateSteps);
    setInterval(updateSteps, 400);

    // 1. Khởi động Camera
    // Camera chỉ bật khi đang ở tab mống mắt VÀ mã nhân viên đúng (có mẫu mống mắt, không bị khóa).
    let passwordMode = false, cameraStarting = false, cameraTimer = null;
    let verifiedCode = null, rejectedCode = null, rejectedMessage = '';
    const cameraWanted = () => !passwordMode && verifiedCode !== null && verifiedCode === employeeCode();
    const cameraHint = (icon, text) => { statusPill.innerHTML = `<i class="fas ${icon} text-muted me-1"></i> ${text}`; };
    function syncCamera() {
        clearTimeout(cameraTimer);
        if (cameraWanted()) {
            if (!currentStream && !cameraStarting) initCamera();
            return;
        }
        if (currentStream) releaseCamera();
        if (passwordMode) return;
        cameraHint('fa-keyboard', 'Nhập mã nhân viên để bật camera.');
        const code = employeeCode();
        if (code) cameraTimer = setTimeout(() => checkCode(code), 700); // đợi gõ xong mã
    }
    async function checkCode(code) {
        let data;
        try {
            const body = new FormData();
            body.append('employee_code', code);
            data = await (await fetch('check_employee.php', { method: 'POST', body })).json();
        } catch (e) {
            data = { ok: false, message: 'Không kiểm tra được mã nhân viên.' };
        }
        if (passwordMode || code !== employeeCode()) return; // mã đã đổi trong lúc chờ
        if (data.ok) {
            verifiedCode = code;
            rejectedCode = null;
            syncCamera();
        } else {
            rejectedCode = code;
            rejectedMessage = data.message;
            cameraHint('fa-circle-xmark', data.message);
        }
    }
    employeeCodeInput.addEventListener('input', syncCamera);

    function releaseCamera() {
        if (scanController) scanController.abort(new Error('Đã dừng camera.'));
        clearTimeout(visionLoopTimer);
        visionGeneration++;
        if (currentStream) currentStream.getTracks().forEach(t => t.stop());
        currentStream = null;
        video.srcObject = null;
        stableLockFrames = 0;
        latestVision = { timestamp: 0, visionUnavailable: true };
        irisHUD.setState('STANDBY');
        irisHUD.setLockProgress(0);
        FaceGuide.update(null);
    }

    async function initCamera(deviceId = null) {
        if (scanController) scanController.abort(new Error('Đã đổi camera. Chờ camera sẵn sàng rồi bấm quét lại.'));
        clearTimeout(visionLoopTimer);
        visionGeneration++;
        latestVision = { timestamp: 0, visionUnavailable: true };
        stableLockFrames = 0;
        if (currentStream) {
            currentStream.getTracks().forEach(t => t.stop());
        }


        cameraStarting = true;
        try {
            const opened = await IrisCamera.open(deviceId);
            // Trong lúc đang mở, mã có thể đã bị xóa hoặc đã sang tab mật khẩu.
            if (!cameraWanted()) { opened.stream.getTracks().forEach(t => t.stop()); currentStream = null; return; }
            currentStream = opened.stream;
            IrisCamera.fill(cameraSelect, opened.devices, opened.deviceId);
            video.srcObject = currentStream;
            await video.play();

            if (video.videoWidth && video.videoHeight) {
                const box = document.getElementById('cameraViewportBox');
                if (box) box.style.aspectRatio = `${video.videoWidth} / ${video.videoHeight}`;
            }

            statusPill.innerHTML = '<i class="fas fa-arrows-to-eye text-cyan me-1"></i> Camera đã kết nối • Nhìn tự nhiên vào màn hình...';
            startSmartEyeTracking();
        } catch (err) {
            console.error("Camera Error:", err);
            statusPill.innerHTML = '<i class="fas fa-triangle-exclamation text-rose me-1"></i> Không thể truy cập Camera. Vui lòng cấp quyền!';
        } finally {
            cameraStarting = false;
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

    cameraSelect.addEventListener('change', () => { if (cameraWanted()) initCamera(cameraSelect.value); });

    // 2. Thị Giác Máy Tính Nội Bộ (Client-side Vision Telemetry - 5 Edge Cases)
    // Gate every scan using server-side face and eye detections.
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
        if (isVerifying) {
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
                if (!isVerifying) processVisionFrame();
                visionLoopTimer = setTimeout(inspectCameraFrame, 60);
            }
        }
    }

    function processVisionFrame() {
        if (!video || !video.videoWidth) return;

        const vision = analyzeCameraFrame();
        const now = Date.now();

        if (vision.visionUnavailable) {
            stableLockFrames = 0;
            irisHUD.setTarget(0, 0, 42, false);
            irisHUD.setState('STANDBY');
            irisHUD.setLockProgress(0);
            if (lockProgressBar) lockProgressBar.style.width = '0%';
            if (lockProgressText) lockProgressText.textContent = '0%';
            if (statusPill && !isVerifying && !scanResultVisible) {
                statusPill.innerHTML = '<i class="fas fa-triangle-exclamation text-rose me-1"></i> Không kết nối được dịch vụ nhận diện mắt';
            }
            return;
        }

        // TRƯỜNG HỢP 1: KHÔNG CÓ NGƯỜI (PHÒNG TRỐNG / TƯỜNG TRẮNG)
        if (!vision.hasPerson) {
            consecutiveEmptyFrames++;
            if (consecutiveEmptyFrames >= 2) {
                autoNeedsClear = false;
            }
            stableLockFrames = 0;
            irisHUD.setTarget(0, 0, 42, false);
            irisHUD.setState('STANDBY');
            irisHUD.setLockProgress(0);

            if (lockProgressBar) lockProgressBar.style.width = '0%';
            if (lockProgressText) lockProgressText.textContent = '0%';

            if (presenceBadge) {
                presenceBadge.className = 'badge bg-secondary bg-opacity-20 text-light border border-secondary border-opacity-30 px-3 py-2 font-mono';
                presenceBadge.innerHTML = '<i class="fas fa-user-clock me-1"></i> Sẵn sàng';
            }
            if (statusPill && !isVerifying && !scanResultVisible) {
                statusPill.textContent = vision.message || 'Chờ người tiếp cận... Đứng trước camera để quét.';
            }
            return;
        }

        consecutiveEmptyFrames = 0;
        if (scanResultVisible && !autoNeedsClear) scanResultVisible = false;

        // TRƯỜNG HỢP 2: BÀN TAY CHE MẮT HOẶC NHẮM MẮT
        if (vision.isHandCovered || !vision.isOpenEye || !vision.eyePos) {
            stableLockFrames = Math.max(0, stableLockFrames - 2);
            irisHUD.setLockProgress(0);
            if (lockProgressBar) lockProgressBar.style.width = '0%';
            if (lockProgressText) lockProgressText.textContent = '0%';

            if (vision.isHandCovered) {
                irisHUD.setState('WARNING', 'TAY CHE MẮT');
                if (presenceBadge) {
                    presenceBadge.className = 'badge bg-warning bg-opacity-20 text-warning border border-warning border-opacity-30 px-3 py-2 font-mono';
                    presenceBadge.innerHTML = '<i class="fas fa-hand-paper me-1"></i> Tay che mắt';
                }
                if (statusPill && !isVerifying && !scanResultVisible) {
                    statusPill.innerHTML = '<i class="fas fa-hand-paper text-warning me-1"></i> Phát hiện bàn tay đang che mắt. Vui lòng bỏ tay ra để nhận diện';
                }
            } else {
                irisHUD.setState('WARNING', 'MẮT BỊ CHE / CHƯA RÕ');
                if (presenceBadge) {
                    presenceBadge.className = 'badge bg-warning bg-opacity-20 text-warning border border-warning border-opacity-30 px-3 py-2 font-mono';
                    presenceBadge.innerHTML = '<i class="fas fa-eye-slash me-1"></i> Mắt chưa rõ';
                }
                if (statusPill && !isVerifying && !scanResultVisible) {
                    statusPill.innerHTML = '<i class="fas fa-eye-slash text-warning me-1"></i> Bỏ tay khỏi mặt, mở mắt và nhìn thẳng vào camera';
                }
            }
            return;
        }

        // TRƯỜNG HỢP 3: CÓ NGƯỜI & MẮT MỞ HỢP LỆ -> BẮT ĐIỂM VÀ CĂN CHỈNH TỰ ĐỘNG
        if (smoothEyeX === 0) {
            smoothEyeX = vision.eyePos.x;
            smoothEyeY = vision.eyePos.y;
        } else {
            smoothEyeX += (vision.eyePos.x - smoothEyeX) * 0.45;
            smoothEyeY += (vision.eyePos.y - smoothEyeY) * 0.45;
        }

        const targetX = smoothEyeX;
        const targetY = smoothEyeY;

        if (scanResultVisible || autoNeedsClear) {
            stableLockFrames = 0;
            irisHUD.setLockProgress(0);
            irisHUD.setState('STANDBY');
            if (!scanResultVisible) statusPill.textContent = 'Bấm Quét ngay để thử lại.';
            return;
        }

        if (presenceBadge) {
            presenceBadge.className = 'badge bg-success bg-opacity-20 text-emerald border border-success border-opacity-30 px-3 py-2 font-mono';
            presenceBadge.innerHTML = '<i class="fas fa-eye me-1"></i> Mắt hợp lệ';
        }

        // Chưa đúng khoảng cách thì chưa căn chỉnh/khoá tự động (vẫn bấm Quét ngay được).
        const dist = FaceGuide.distanceState();
        if (dist.known && !dist.ok) {
            stableLockFrames = 0;
            irisHUD.setLockProgress(0);
            if (lockProgressBar) lockProgressBar.style.width = '0%';
            if (lockProgressText) lockProgressText.textContent = '0%';
            if (statusPill && !isVerifying && !scanResultVisible) statusPill.textContent = dist.title + ': ' + dist.hint;
            return;
        }

        const jitter = Math.hypot(targetX - lastTrackPos.x, targetY - lastTrackPos.y);
        lastTrackPos = { x: targetX, y: targetY };

        if (jitter < 80 || vision.isSteady) {
            stableLockFrames++;
            const lockPercent = Math.min(100, Math.round((stableLockFrames / REQUIRED_STABLE_FRAMES) * 100));

            irisHUD.setState('LOCKING', `CĂN CHỈNH: ${lockPercent}%`);
            irisHUD.setTarget(targetX, targetY, 40, true);
            irisHUD.setLockProgress(lockPercent / 100);

            if (lockProgressBar) lockProgressBar.style.width = `${lockPercent}%`;
            if (lockProgressText) lockProgressText.textContent = `${lockPercent}%`;

            if (statusPill && !isVerifying && !scanResultVisible) {
                statusPill.innerHTML = `<i class="fas fa-spinner fa-spin text-primary me-1"></i> Đang căn chỉnh mống mắt: <strong>${lockPercent}%</strong>... Nhìn thẳng`;
            }

            // Tự động chụp & xác thực khi đạt 100% (chỉ mất ~0.4s)
            if (lockPercent >= 100 && autoScanSwitch.checked && !isVerifying && employeeCode()) {
                stableLockFrames = 0;
                captureAndVerify();
            }
        } else {
            stableLockFrames = Math.max(0, stableLockFrames - 1);
            const lockPercent = Math.min(100, Math.round((stableLockFrames / REQUIRED_STABLE_FRAMES) * 100));
            irisHUD.setLockProgress(lockPercent / 100);
            if (lockProgressBar) lockProgressBar.style.width = `${lockPercent}%`;
            if (lockProgressText) lockProgressText.textContent = `${lockPercent}%`;
        }
    }

    function showScanResult(title, detail, tone = 'info') {
        const panel = document.getElementById('scanResultPanel');
        const heading = document.getElementById('scanResultTitle');
        const description = document.getElementById('scanResultDetail');
        if (panel && heading && description) {
            panel.className = `alert alert-${tone} small mb-3`;
            heading.textContent = title;
            description.textContent = detail;
        }
    }

    // 3. Chụp Ảnh & Xác Thực Sinh Trắc Mống Mắt (Xử lý tức thì < 0.3s)
    async function captureAndVerify() {
        if (isVerifying) return;
        if (!employeeCode()) {
            showScanResult('Nhập mã nhân viên', 'Nhập mã nhân viên trước, sau đó bấm nhận diện. Hệ thống chỉ so mống mắt với mẫu của mã này (xác minh 1:1).', 'warning');
            employeeCodeInput.focus();
            return;
        }
        if (employeeCode() === rejectedCode) {
            showScanResult('Mã nhân viên chưa đúng', rejectedMessage, 'warning');
            employeeCodeInput.focus();
            return;
        }
        scanResultVisible = false;
        isVerifying = true;
        scanController = new AbortController();
        autoNeedsClear = true;
        stableLockFrames = 0;
        irisHUD.setLockProgress(0);
        irisHUD.setState('STANDBY');
        irisHUD.setTarget(0, 0, 42, false);
        if (lockProgressBar) lockProgressBar.style.width = '0%';
        if (lockProgressText) lockProgressText.textContent = '0%';

        let originalBtnHtml = null;
        let resultBtnHtml = null;
        if (btnScan) {
            originalBtnHtml = btnScan.innerHTML;
            btnScan.disabled = true;
            btnScan.innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i> Đang trích xuất & đối chiếu...';
        }

        statusPill.innerHTML = '<i class="fas fa-spinner fa-spin text-primary me-2"></i> Đang chụp và xác thực sinh trắc mống mắt...';
        showScanResult('Đang xử lý sinh trắc học', 'Hệ thống đang phân tích mống mắt và kiểm tra an ninh trong thời gian thực...');

        try {
            let data;
            if (window.IRIS_TWO_STEP) {
                data = await IrisTwoStep.run(video, 'verify_login.php', () => { const form = new FormData(); form.append('employee_code', employeeCode()); form.append('method', IrisMethod.value()); return form; },
                    scanController.signal, message => { statusPill.textContent = message; FaceGuide.setBanner(message); }, () => initCamera());
                FaceGuide.setBanner('');
            } else {
                // Kiểm tra người thật theo chuỗi khung hình (chuyển động tự nhiên/chớp mắt), nhận proof
                // dùng một lần gắn với đúng khung hình gửi đi. AI từ chối mọi yêu cầu không có proof.
                const verified = await IrisLiveness.captureVerified(video, scanController.signal, message => {
                    statusPill.textContent = message;
                    FaceGuide.setBanner(message);
                });
                FaceGuide.setBanner('');
                const formData = new FormData();
                formData.append('eye_image', verified.blob, 'iris_login.jpg');
                formData.append('liveness_proof', verified.proof);
                formData.append('employee_code', employeeCode());
                formData.append('method', IrisMethod.value());

                data = await IrisLiveness.jsonRequest('verify_login.php', {
                    method: 'POST',
                    body: formData
                }, 12000);
            }

            if (data.status === 'success') {
                // TRƯỜNG HỢP 1: CÓ TRONG CSDL -> XÁC THỰC THÀNH CÔNG & MỞ CỬA
                showScanResult('Xác thực thành công', `Đã nhận diện: ${data.user_name || 'Nhân sự'}. Cửa đã mở, đang chuyển trang...`, 'success');
                irisHUD.setState('SUCCESS');
                statusPill.innerHTML = `<i class="fas fa-check-circle text-emerald me-1"></i> Xác thực thành công: <strong>${data.user_name}</strong>. Cửa mở!`;
                setTimeout(() => { window.location.href = data.redirect; }, 600);
                return;

            } else {
                scanResultVisible = true;
                autoNeedsClear = true;
                resultBtnHtml = '<i class="fas fa-rotate-right me-2"></i> Quét lại';
                stableLockFrames = 0;
                irisHUD.setLockProgress(0);
                if (lockProgressBar) lockProgressBar.style.width = '0%';
                if (lockProgressText) lockProgressText.textContent = '0%';

                if (data.status_code === 'EYES_CLOSED') {
                    // TRƯỜNG HỢP 4: NHẮM MẮT -> CẢNH BÁO NHẮM MẮT
                    irisHUD.setState('WARNING', 'NHẮM MẮT');
                    showScanResult('Cảnh báo: Phát hiện nhắm mắt', data.message || 'Phát hiện nhắm mắt. Vui lòng mở cả hai mắt để quét.', 'warning');
                    statusPill.innerHTML = `<i class="fas fa-eye-slash text-warning me-1"></i> ${data.message || 'Phát hiện nhắm mắt. Vui lòng mở to mắt nhìn thẳng vào camera.'}`;

                } else if (data.spoof_detected || data.status_code === 'SPOOF_DETECTED') {
                    // TRƯỜNG HỢP 3: ẢNH TĨNH / GIẢ MẠO -> BÁO GIẢ MẠO NGAY
                    irisHUD.setState('SPOOF', 'CẢNH BÁO GIẢ MẠO');
                    showScanResult('Cảnh báo an ninh: Giả mạo sinh trắc', data.message || 'Phát hiện ảnh tĩnh hoặc thiết bị hiển thị không phải người thật.', 'danger');
                    statusPill.innerHTML = `<i class="fas fa-triangle-exclamation text-rose me-1"></i> ${data.message || 'CẢNH BÁO GIẢ MẠO: Phát hiện ảnh tĩnh / thiết bị hiển thị!'}`;

                } else {
                    // TRƯỜNG HỢP 2: KHÔNG CÓ TRONG CSDL -> BÁO NGƯỜI LẠ, CHẶN CỬA
                    irisHUD.setState('STANDBY');
                    showScanResult('Từ chối truy cập: Khách lạ', data.message || 'CHẶN TRUY CẬP: Khách lạ chưa đăng ký. Mống mắt không khớp hồ sơ trong hệ thống.', 'danger');
                    statusPill.innerHTML = `<i class="fas fa-user-xmark text-rose me-1"></i> ${data.message || 'CHẶN TRUY CẬP: Khách lạ chưa đăng ký. Cửa khóa an toàn.'}`;
                }
            }

        } catch (err) {
            scanResultVisible = true;
            autoNeedsClear = true;
            resultBtnHtml = '<i class="fas fa-rotate-right me-2"></i> Chưa có kết quả — quét lại';
            showScanResult('Xác thực chưa hoàn tất', err.message || 'Lỗi camera hoặc kết nối AI. Vui lòng thử lại.', 'warning');
            stableLockFrames = 0;
            irisHUD.setLockProgress(0);
            if (lockProgressBar) lockProgressBar.style.width = '0%';
            if (lockProgressText) lockProgressText.textContent = '0%';
            irisHUD.setState('STANDBY');
            console.error("Verify API Error:", err);
            statusPill.innerHTML = `<i class="fas fa-triangle-exclamation text-warning me-1"></i> Xác thực chưa hoàn tất: ${err.message || 'Lỗi kết nối AI.'} Bấm Quét ngay để thử lại.`;
        } finally {
            if (btnScan && originalBtnHtml) {
                btnScan.disabled = false;
                btnScan.innerHTML = resultBtnHtml || originalBtnHtml;
            }
            isVerifying = false;
            scanController = null;
        }
    }

    // 4. Sự kiện Quét Thủ Công & Phím Tắt Space
    btnScan.addEventListener('click', () => captureAndVerify());
    window.addEventListener('keydown', (e) => {
        if (e.code === 'Space' && e.target.tagName !== 'INPUT' && !isVerifying) {
            e.preventDefault();
            captureAndVerify();
        }
    });

    autoScanSwitch.addEventListener('change', () => {
        if (!autoScanSwitch.checked) {
            if (scanController) scanController.abort(new Error('Đã dừng tự động quét. Bấm Quét ngay khi bạn sẵn sàng.'));
            statusPill.innerHTML = '<i class="fas fa-pause text-muted me-1"></i> Tự động quét đã TẮT. Bấm [Quét ngay] hoặc phím Space để quét.';
            if (presenceBadge) {
                presenceBadge.className = 'badge bg-secondary bg-opacity-20 text-muted border border-secondary border-opacity-30 px-3 py-2 font-mono';
                presenceBadge.innerHTML = '<i class="fas fa-power-off me-1"></i> Quét thủ công';
            }
        } else if (!isVerifying) {
            autoNeedsClear = false;
            scanResultVisible = false;
            statusPill.innerHTML = '<i class="fas fa-radar text-info me-1"></i> Đã bật radar. Chờ người tiếp cận...';
            if (presenceBadge) {
                presenceBadge.className = 'badge bg-primary bg-opacity-20 text-info border border-info border-opacity-30 px-3 py-2 font-mono';
                presenceBadge.innerHTML = '<i class="fas fa-radar me-1"></i> Chờ tiếp cận';
            }
        }
    });

    window.addEventListener('DOMContentLoaded', () => {
        syncCamera();
    });
</script>
</body>
</html>
