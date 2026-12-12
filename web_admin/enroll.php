<?php
require_once __DIR__ . '/auth_guard.php';
require_admin();

require_once __DIR__ . '/config.php';

$pageTitle = "Đăng Ký Mống Mắt Mới";
$currentPage = "enroll";

$labs = $pdo->query("SELECT * FROM laboratories ORDER BY lab_id ASC")->fetchAll(PDO::FETCH_ASSOC);

include __DIR__ . '/includes/header.php';
include __DIR__ . '/includes/sidebar.php';
?>

<script src="assets/js/enrollment_capture.js?v=20261121-2"></script>
<script src="assets/js/camera_picker.js?v=20261221"></script>

<div class="main-wrapper">
    <?php include __DIR__ . '/includes/navbar.php'; ?>

    <div class="content-container">

        <div class="d-flex flex-wrap align-items-center justify-content-between gap-3 mb-4">
            <div>
                <h3 class="fw-bold mb-1 text-dark">Đăng Ký Nhân Sự & Thu Thập Mống Mắt</h3>
                <p class="text-secondary small mb-0">Chụp rõ vùng mắt ở khoảng cách camera lấy nét được; không cần thấy đủ khuôn mặt.</p>
            </div>
            <a href="employees.php" class="btn btn-cyber-secondary">
                <i class="fas fa-users"></i> Xem Danh Sách Nhân Sự
            </a>
        </div>

        <div class="row g-4">
            
            <div class="col-lg-5">
                <div class="glass-card p-4 h-100">
                    <h5 class="fw-bold text-dark mb-3">
                        <i class="fas fa-user-pen text-primary me-2"></i> 1. Thông Tin Hồ Sơ
                    </h5>
                    
                    <form id="enrollForm">
                        <input type="hidden" name="action" value="register">

                        <div class="mb-3">
                            <label class="form-label">Họ và Tên Nhân Viên <span class="text-danger">*</span></label>
                            <input type="text" name="fullname" id="fullname" class="form-control" placeholder="Ví dụ: Lê Trường Giang" required>
                        </div>

                        <div class="mb-3">
                            <label class="form-label">Email Doanh Nghiệp <span class="text-danger">*</span></label>
                            <input type="email" name="email" id="email" class="form-control" placeholder="giang.le@lab-security.ai" required>
                        </div>

                        <div class="mb-3">
                            <label class="form-label text-dark fw-bold">
                                <i class="fas fa-shield-alt text-primary me-1"></i> Phân Quyền & Vai Trò (Role)
                            </label>
                            <select name="role" id="role" class="form-select" required>
                                <option value="Nhà nghiên cứu">Nhà nghiên cứu (RESEARCHER) - Vào Cổng User & Phòng Lab</option>
                                <option value="Quản trị viên">Quản trị viên (ADMIN) - Toàn quyền Dashboard & Quản trị</option>
                                <option value="Nhân viên">Nhân viên (STAFF) - Chỉ vào Cửa được cấp phép</option>
                            </select>
                            <div class="text-muted small mt-1">
                                Người có vai trò <strong>Quản trị viên</strong> mới được vào trang Quản trị.
                            </div>
                        </div>

                        <div class="mb-4">
                            <label class="form-label">Phòng Lab Được Cấp Phép Ra/Vào</label>
                            <select name="lab_id" id="lab_id" class="form-select">
                                <?php foreach ($labs as $lab): ?>
                                    <option value="<?= $lab['lab_id'] ?>">
                                        <?= htmlspecialchars($lab['lab_name']) ?> (Mức an ninh: <?= $lab['security_level'] ?>)
                                    </option>
                                <?php endforeach; ?>
                            </select>
                        </div>

                        <div class="p-3 rounded-3 mb-3 small bg-light border" id="photoStatusCard">
                            <div class="d-flex align-items-center justify-content-between">
                                <span class="text-muted"><i class="fas fa-camera me-1"></i> Mẫu mống mắt:</span>
                                <span class="text-danger fw-semibold" id="photoStatusBadge">
                                    <i class="fas fa-times-circle"></i> Chưa chụp ảnh
                                </span>
                            </div>
                        </div>

                        <button type="submit" class="btn btn-cyber-primary w-100 py-3 justify-content-center" id="btnSubmitEnroll">
                            <i class="fas fa-floppy-disk"></i> LƯU HỒ SƠ & TRÍCH XUẤT MỐNG MẮT
                        </button>
                    </form>
                </div>
            </div>

            <div class="col-lg-7">
                <div class="glass-card p-4">
                    <div class="d-flex align-items-center justify-content-between mb-3">
                        <h5 class="fw-bold mb-0 text-dark">
                            <i class="fas fa-camera text-primary me-2"></i> 2. Thu Thập Mống Mắt (Tự Động Bắt Điểm)
                        </h5>
                        <span class="badge bg-success bg-opacity-10 text-success border border-success border-opacity-25">
                            AUTO-CROP SẴN SÀNG
                        </span>
                    </div>

                    <div class="biometric-reticle-container" style="aspect-ratio: 4 / 3; max-height: 380px;">
                        <video id="enrollWebcam" autoplay playsinline muted></video>
                        <canvas id="enrollOverlayCanvas" class="tracking-canvas-overlay"></canvas>
                        <canvas id="enrollCanvas" style="display: none;"></canvas>

                        <div class="status-pill text-dark" id="enrollCameraStatus">
                            <i class="fas fa-eye text-primary me-1"></i> Đang khởi tạo camera...
                        </div>
                    </div>

                    <div class="mt-3 row g-2 align-items-center">
                        <div class="col-md-6">
                            <div class="d-flex align-items-center gap-2">
                                <label class="small text-muted flex-shrink-0">
                                    <i class="fas fa-video me-1"></i> Camera:
                                </label>
                                <select id="enrollCameraSelect" class="form-select form-select-sm"></select>
                            </div>
                        </div>
                        <div class="col-md-6 d-flex gap-2">
                            <button type="button" class="btn btn-cyber-primary flex-grow-1" id="btnSnapEye">
                                <i class="fas fa-camera"></i> Chụp Mắt Ngay
                            </button>
                        </div>
                    </div>

                    <div class="mt-4 pt-3 border-top">
                        <label class="form-label small text-muted">
                            <i class="fas fa-file-arrow-up text-primary me-1"></i> Hoặc tải ảnh mống mắt từ máy tính:
                        </label>
                        <input type="file" id="fallbackImageInput" class="form-control form-control-sm" accept="image/*">
                    </div>

                    <div id="capturedPreviewArea" class="mt-3 p-3 rounded-3 bg-light border" style="display: none;">
                        <div class="d-flex align-items-center gap-3">
                            <img id="previewImg" src="" style="width: 70px; height: 70px; object-fit: cover; border-radius: 10px; border: 2px solid #10b981;">
                            <div>
                                <div class="text-success fw-bold small"><i class="fas fa-check-circle me-1"></i> Ảnh mống mắt đã sẵn sàng!</div>
                                <div class="text-muted small">Ảnh đã qua kiểm tra vùng mống mắt, ánh sáng và độ nét trước khi lưu.</div>
                            </div>
                        </div>
                    </div>

                </div>
            </div>

        </div>

    </div>

<script>
    const video = document.getElementById('enrollWebcam');
    const overlayCanvas = document.getElementById('enrollOverlayCanvas');
    const overlayCtx = overlayCanvas.getContext('2d');
    const canvas = document.getElementById('enrollCanvas');
    const cameraSelect = document.getElementById('enrollCameraSelect');
    const statusText = document.getElementById('enrollCameraStatus');
    const btnSnap = document.getElementById('btnSnapEye');
    const fallbackInput = document.getElementById('fallbackImageInput');
    const form = document.getElementById('enrollForm');
    const photoBadge = document.getElementById('photoStatusBadge');
    const previewArea = document.getElementById('capturedPreviewArea');
    const previewImg = document.getElementById('previewImg');
    const btnSubmit = document.getElementById('btnSubmitEnroll');

    let currentStream = null;
    let capturedBlob = null;
    const enrollmentApi = <?= json_encode(API_BASE_URL) ?>;
    let inspectionTimer = null;
    let inspectionGeneration = 0;
    let enrollmentBusy = false;
    let previewUrl = null;

    async function startCamera(deviceId = null) {
        inspectionGeneration++;
        clearTimeout(inspectionTimer);
        if (currentStream) {
            currentStream.getTracks().forEach(t => t.stop());
        }

        try {
            const opened = await IrisCamera.open(deviceId);
            currentStream = opened.stream;
            IrisCamera.fill(cameraSelect, opened.devices, opened.deviceId);
            video.srcObject = currentStream;
            video.onloadedmetadata = () => {
                if (video.videoWidth && video.videoHeight) {
                    video.parentElement.style.aspectRatio = `${video.videoWidth} / ${video.videoHeight}`;
                }
            };
            statusText.innerHTML = '<i class="fas fa-circle-check text-success me-1"></i> Camera sẵn sàng • Đưa vùng mắt vào khung, giữ yên để lấy nét';
            startTracking();
        } catch (e) {
            console.error(e);
            statusText.innerHTML = '<i class="fas fa-triangle-exclamation text-danger me-1"></i> Không thể bật camera • Hãy chọn ảnh tải lên';
        }
    }

    async function loadCameras() {
        try {
            const devices = await navigator.mediaDevices.enumerateDevices();
            const vids = devices.filter(d => d.kind === 'videoinput');
            cameraSelect.innerHTML = '';
            vids.forEach((d, i) => {
                const opt = document.createElement('option');
                opt.value = d.deviceId;
                opt.text = d.label || `Camera ${i + 1}`;
                cameraSelect.appendChild(opt);
            });
        } catch (e) {}
    }

    cameraSelect.addEventListener('change', () => startCamera(cameraSelect.value));

    function startTracking() {
        clearTimeout(inspectionTimer);
        const generation = ++inspectionGeneration;
        async function inspectCamera() {
            if (generation !== inspectionGeneration) return;
            try {
                if (!enrollmentBusy && !document.hidden && video.readyState >= 2) {
                    const blob = await IrisEnrollment.snapshot(video);
                    const result = await IrisEnrollment.inspect(blob, enrollmentApi);
                    if (generation !== inspectionGeneration || enrollmentBusy) return;
                    const cw = video.clientWidth, ch = video.clientHeight;
                    overlayCanvas.width = cw;
                    overlayCanvas.height = ch;
                    overlayCtx.clearRect(0, 0, cw, ch);
                    statusText.textContent = result.message;
                    if (result.capture_ready && result.eye_position) {
                        const eye = result.eye_position;
                        overlayCtx.strokeStyle = '#10b981';
                        overlayCtx.lineWidth = 2;
                        overlayCtx.beginPath();
                        overlayCtx.ellipse((1 - eye.x) * cw, eye.y * ch,
                            Math.max(6, eye.radius_x * cw), Math.max(6, eye.radius_y * ch), 0, 0, Math.PI * 2);
                        overlayCtx.stroke();
                    }
                }
            } catch (error) {
                if (generation === inspectionGeneration && !enrollmentBusy) {
                    overlayCtx.clearRect(0, 0, overlayCanvas.width, overlayCanvas.height);
                    statusText.textContent = 'Chưa kiểm tra được chất lượng ảnh: ' + error.message;
                }
            } finally {
                if (generation === inspectionGeneration) inspectionTimer = setTimeout(inspectCamera, 1000);
            }
        }
        inspectCamera();
    }

    function clearCapture() {
        capturedBlob = null;
        if (previewUrl) URL.revokeObjectURL(previewUrl);
        previewUrl = null;
        previewArea.style.display = 'none';
        previewImg.removeAttribute('src');
        photoBadge.textContent = 'Chưa có ảnh đạt chất lượng';
        photoBadge.className = 'text-danger fw-semibold';
    }

    async function selectCapture(file = null) {
        if (enrollmentBusy) return;
        enrollmentBusy = true;
        btnSnap.disabled = true;
        btnSubmit.disabled = true;
        fallbackInput.disabled = true;
        clearCapture();
        statusText.textContent = 'Đang kiểm tra vùng mắt và độ nét, giữ camera yên...';
        try {
            let blob;
            if (file) {
                const result = await IrisEnrollment.inspect(file, enrollmentApi);
                if (!result.capture_ready) throw new Error(result.message || 'Vùng mống mắt chưa rõ.');
                blob = file;
            } else {
                const capture = await IrisEnrollment.capture(video, enrollmentApi, message => {
                    statusText.textContent = message;
                });
                blob = capture.blob;
            }
            capturedBlob = blob;
            previewUrl = URL.createObjectURL(blob);
            previewImg.src = previewUrl;
            previewArea.style.display = 'block';
            photoBadge.textContent = 'Ảnh đạt chất lượng, sẵn sàng lưu';
            photoBadge.className = 'text-success fw-semibold';
            statusText.textContent = 'Đã ghim ảnh mắt rõ. Điền thông tin và bấm Lưu hồ sơ.';
        } catch (error) {
            statusText.textContent = error.message;
            await Swal.fire({ icon: 'warning', title: 'Chưa lấy được mẫu mắt rõ', text: error.message });
        } finally {
            enrollmentBusy = false;
            btnSnap.disabled = false;
            btnSubmit.disabled = false;
            fallbackInput.disabled = false;
        }
    }

    btnSnap.addEventListener('click', () => selectCapture());
    fallbackInput.addEventListener('change', event => {
        if (event.target.files && event.target.files[0]) selectCapture(event.target.files[0]);
        event.target.value = '';
    });
    window.addEventListener('pagehide', () => {
        inspectionGeneration++;
        clearTimeout(inspectionTimer);
        if (currentStream) currentStream.getTracks().forEach(track => track.stop());
        if (previewUrl) URL.revokeObjectURL(previewUrl);
    });

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (enrollmentBusy) return;

        if (!capturedBlob) {
            Swal.fire({
                icon: 'warning',
                title: 'Thiếu Ảnh Mống Mắt!',
                text: 'Vui lòng nhìn vào camera bấm "Chụp Mắt Ngay" hoặc tải ảnh lên trước khi lưu.'
            });
            return;
        }

        enrollmentBusy = true;
        btnSnap.disabled = true;
        fallbackInput.disabled = true;
        btnSubmit.disabled = true;
        btnSubmit.innerHTML = '<i class="fas fa-spinner fa-spin me-2"></i> Đang trích xuất Vector Mống Mắt qua CNN...';

        const formData = new FormData(form);
        formData.append('eye_image', capturedBlob, 'iris_enroll.jpg');

        try {
            const resp = await fetch('employee_manager.php', {
                method: 'POST',
                body: formData
            });

            const data = await resp.json();

            if (data.status === 'success') {
                Swal.fire({
                    icon: 'success',
                    title: 'Đăng Ký Thành Công!',
                    text: data.message,
                    confirmButtonText: 'Chụp đủ 3 mẫu'
                }).then(() => {

                    window.location.href = data.emp_id ? 'enroll_multi.php?emp_id=' + encodeURIComponent(data.emp_id) : 'employees.php';
                });
            } else {
                Swal.fire({
                    icon: 'error',
                    title: 'Lỗi Đăng Ký Sinh Trắc!',
                    text: data.message || 'Không thể trích xuất mống mắt.'
                });
            }
        } catch (err) {
            Swal.fire({
                icon: 'error',
                title: 'Lỗi Máy Chủ!',
                text: 'Không thể kết nối đến máy chủ AI hoặc CSDL: ' + err
            });
        } finally {
            enrollmentBusy = false;
            btnSnap.disabled = false;
            fallbackInput.disabled = false;
            btnSubmit.disabled = false;
            btnSubmit.innerHTML = '<i class="fas fa-floppy-disk"></i> LƯU HỒ SƠ & TRÍCH XUẤT MỐNG MẮT';
        }
    });

    window.addEventListener('DOMContentLoaded', () => startCamera());
</script>

<?php include __DIR__ . '/includes/footer.php'; ?>
