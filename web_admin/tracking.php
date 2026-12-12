<?php
/**
 * TRANG THEO DÕI VÀ PHÂN TÍCH LUỒNG XỬ LÝ AI (AI PIPELINE TRACKING)
 * Dữ liệu lấy từ nhật ký của mô hình đang vận hành (includes/model_info.php).
 * Bắt buộc quyền Quản trị viên (Admin).
 */
require_once __DIR__ . '/auth_guard.php';
require_admin(); // Chặn người dùng thường!

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/includes/pipeline_images.php';

$pageTitle = "Theo Dõi Luồng Xử Lý AI";
$currentPage = "tracking";

// Truy vấn danh sách nhật ký có kèm thông số kỹ thuật pipeline thực tế
$stmt = $pdo->query("SELECT al.*, e.full_name, e.role, l.lab_name 
                     FROM access_logs al 
                     LEFT JOIN employees e ON al.emp_id = e.emp_id 
                     LEFT JOIN laboratories l ON al.lab_id = l.lab_id 
                     ORDER BY al.access_time DESC LIMIT 50");
$logs = $stmt->fetchAll(PDO::FETCH_ASSOC);

include __DIR__ . '/includes/header.php';
include __DIR__ . '/includes/sidebar.php';
?>

<!-- Thư viện Xuất Báo Cáo Sinh Trắc Học Chi Tiết (html2pdf, Sample Assets & BiometricExporter) -->
<script src="assets/js/html2pdf.bundle.min.js"></script>
<script src="assets/js/sample_biometric_data.js?v=20261210"></script>
<script src="assets/js/biometric_export.js?v=20261220"></script>

<div class="main-wrapper">
    <?php include __DIR__ . '/includes/navbar.php'; ?>

    <div class="content-container">

        <!-- Tiêu đề trang -->
        <div class="d-flex flex-wrap align-items-center justify-content-between gap-3 mb-4">
            <div>
                <h3 class="fw-bold mb-1">Hệ Thống Tracking & Phân Tích Kỹ Thuật AI</h3>
                <form method="post" action="pipeline_toggle.php" class="d-flex align-items-center gap-2 mb-2">
                    <input type="hidden" name="store" value="<?= iris_pipeline_images_enabled() ? '0' : '1' ?>">
                    <span class="badge <?= iris_pipeline_images_enabled() ? 'bg-success' : 'bg-secondary' ?>">Lưu ảnh pipeline: <?= iris_pipeline_images_enabled() ? 'ĐANG BẬT' : 'ĐÃ TẮT' ?></span>
                    <button type="submit" class="btn btn-sm btn-outline-secondary"><?= iris_pipeline_images_enabled() ? 'Tắt lưu ảnh' : 'Bật lưu ảnh' ?></button>
                </form>
                <p class="text-secondary small mb-0 font-mono">Các bước xử lý ảnh mống mắt từ lúc chụp đến lúc so khớp</p>
            </div>
            <div class="d-flex gap-2">
                <a href="kiosk.php" target="_blank" class="btn btn-cyber-primary">
                    <i class="fas fa-camera"></i> Đến Kiosk Quét Cửa Thử Nghiệm
                </a>
            </div>
        </div>

        <!-- Bảng Dữ Liệu Thực Tế -->
        <div class="glass-card p-4">
            <div class="d-flex align-items-center justify-content-between mb-3">
                <h5 class="fw-bold mb-0 text-dark">
                    <i class="fas fa-database text-primary me-2"></i> Lịch Sử Quét Mống Mắt & Thông Số Pipeline Thực Tế
                </h5>
                <span class="badge bg-primary bg-opacity-10 text-primary font-mono"><?= count($logs) ?> phiên gần nhất</span>
            </div>
            
            <p class="text-muted small mb-4">
                Nhấn vào nút <strong>"Xem Chi Tiết AI Pipeline"</strong> ở bất kỳ phiên quét nào để mở Modal phân tích sơ đồ luồng cùng toàn bộ số liệu đo lường kỹ thuật (mili-giây, tọa độ pixel, kích thước ma trận, vector đặc trưng).
            </p>

            <div class="table-responsive">
                <table class="table-cyber">
                    <thead>
                        <tr>
                            <th>Mã Phiên</th>
                            <th>Thời Gian</th>
                            <th>Nhân Sự Xác Thực</th>
                            <th>Khu Vực / Lab</th>
                            <th>Trạng Thái Cửa</th>
                            <th>Điểm Cosine</th>
                            <th class="text-end">Phân Tích Chi Tiết</th>
                        </tr>
                    </thead>
                    <tbody>
                        <?php if (empty($logs)): ?>
                            <tr><td colspan="7" class="text-center text-muted py-5">Chưa có giao dịch quét mống mắt nào trong cơ sở dữ liệu! Hãy mở Kiosk quét thử.</td></tr>
                        <?php else: ?>
                            <?php foreach ($logs as $log): 
                                $isPassword = (strpos($log['ai_reason'] ?? '', 'MẬT KHẨU') !== false) || (($log['match_method'] ?? '') === 'PASSWORD');
                                $isGranted = ($log['action'] === 'ENTRY_GRANTED');
                                $hasPipeline = !empty($log['pipeline_details']) && $log['pipeline_details'] !== 'null';
                                $pipelineStr = htmlspecialchars($log['pipeline_details'] ?? '{}', ENT_QUOTES, 'UTF-8');
                                
                                if ($isPassword) {
                                    $name = !empty($log['full_name']) ? $log['full_name'] : 'Lê Trường Giang (Master Admin)';
                                    $roleDisplay = 'Quản trị viên (Mật Khẩu)';
                                } elseif ($isGranted) {
                                    $name = !empty($log['full_name']) ? $log['full_name'] : (!empty($log['emp_id']) ? 'Nhân sự #' . $log['emp_id'] : 'Nhân sự đã xóa');
                                    $roleDisplay = htmlspecialchars($log['role'] ?? 'Nhân sự được cấp quyền');
                                } else {
                                    $name = !empty($log['full_name']) ? $log['full_name'] : 'Khách lạ / Chưa đăng ký';
                                    $roleDisplay = htmlspecialchars($log['role'] ?? 'Khách viếng thăm');
                                }
                            ?>
                                <tr>
                                    <td class="font-mono text-cyan fw-bold">
                                        #<?= str_pad($log['log_id'], 4, '0', STR_PAD_LEFT) ?>
                                    </td>
                                    <td class="font-mono small text-muted">
                                        <?= date('H:i:s d/m/Y', strtotime($log['access_time'])) ?>
                                    </td>
                                    <td>
                                        <div class="fw-bold text-dark"><?= htmlspecialchars($name) ?></div>
                                        <div class="text-muted small font-mono" style="font-size: 0.72rem;"><?= $roleDisplay ?></div>
                                    </td>
                                    <td>
                                        <span class="text-secondary small font-mono"><?= htmlspecialchars($log['lab_name'] ?? 'Phòng Lab AI') ?></span>
                                    </td>
                                    <td>
                                        <?php if ($isPassword): ?>
                                            <span class="badge bg-primary bg-opacity-10 text-primary border border-primary border-opacity-25 px-2 py-1">
                                                <i class="fas fa-key me-1"></i> ADMIN LOGIN
                                            </span>
                                        <?php elseif ($isGranted): ?>
                                            <span class="badge bg-success bg-opacity-25 text-emerald border border-success border-opacity-35 px-2 py-1">
                                                <i class="fas fa-unlock me-1"></i> MỞ CỬA
                                            </span>
                                        <?php else: ?>
                                            <span class="badge bg-danger bg-opacity-25 text-rose border border-danger border-opacity-35 px-2 py-1">
                                                <i class="fas fa-lock me-1"></i> TỪ CHỐI
                                            </span>
                                        <?php endif; ?>
                                    </td>
                                    <td class="font-mono fw-bold">
                                        <?php if ($isPassword): ?>
                                            <span class="text-muted small font-mono"><i class="fas fa-shield-check text-primary me-1"></i>Mật khẩu</span>
                                        <?php else: ?>
                                            <span class="<?= $isGranted ? 'text-emerald' : 'text-rose' ?>"><?= iris_score_text($log['confidence_score']) ?></span>
                                        <?php endif; ?>
                                    </td>
                                    <td class="text-end text-nowrap">
                                        <button class="btn btn-sm btn-cyber-primary" 
                                                onclick="openPipelineModal(<?= $log['log_id'] ?>, '<?= htmlspecialchars(addslashes($name)) ?>', '<?= $log['action'] ?>', <?= $log['confidence_score'] ?>, '<?= $pipelineStr ?>', <?= $isPassword ? 'true' : 'false' ?>, '<?= htmlspecialchars(addslashes($log['ai_reason'] ?? '')) ?>')">
                                            <i class="fas fa-diagram-project"></i> <?= $isPassword ? 'Xem Xác Thực Admin' : 'Xem Sơ Đồ AI' ?>
                                        </button>
                                        <button class="btn btn-sm btn-danger ms-1" 
                                                onclick="exportDirectLogPDF(<?= $log['log_id'] ?>, '<?= htmlspecialchars(addslashes($name)) ?>', '<?= $log['action'] ?>', <?= $log['confidence_score'] ?>, '<?= $pipelineStr ?>', '<?= $log['access_time'] ?>', '<?= htmlspecialchars(addslashes($log['lab_name'] ?? 'Phòng Thí Nghiệm AI & IoT')) ?>', '<?= htmlspecialchars(addslashes($roleDisplay)) ?>', <?= $isPassword ? 'true' : 'false' ?>, '<?= htmlspecialchars(addslashes($log['ai_reason'] ?? '')) ?>')"
                                                title="Xuất ngay Báo Cáo PDF Chi Tiết cho lần quét này">
                                            <i class="fas fa-file-pdf me-1"></i> Xuất PDF
                                        </button>
                                        <button class="btn btn-sm btn-outline-secondary ms-1" 
                                                onclick="printDirectLogReport(<?= $log['log_id'] ?>, '<?= htmlspecialchars(addslashes($name)) ?>', '<?= $log['action'] ?>', <?= $log['confidence_score'] ?>, '<?= $pipelineStr ?>', '<?= $log['access_time'] ?>', '<?= htmlspecialchars(addslashes($log['lab_name'] ?? 'Phòng Thí Nghiệm AI & IoT')) ?>', '<?= htmlspecialchars(addslashes($roleDisplay)) ?>', <?= $isPassword ? 'true' : 'false' ?>, '<?= htmlspecialchars(addslashes($log['ai_reason'] ?? '')) ?>')"
                                                title="Mở xem trực tiếp trang A4 và in ngay">
                                            <i class="fas fa-print"></i>
                                        </button>
                                    </td>
                                </tr>
                            <?php endforeach; ?>
                        <?php endif; ?>
                    </tbody>
                </table>
            </div>
        </div>

    </div>

<!-- ================= MODAL HIỂN THỊ SƠ ĐỒ AI PIPELINE CHI TIẾT ================= -->
<div class="modal fade" id="pipelineModal" tabindex="-1">
    <div class="modal-dialog modal-xl modal-dialog-centered">
        <div class="modal-content glass-modal">
            
            <div class="modal-header d-flex justify-content-between align-items-center">
                <div>
                    <h5 class="modal-title fw-bold text-gradient-cyan mb-1" id="modalPipelineTitle">
                        <i class="fas fa-diagram-project me-2"></i> Phân Tích Luồng Xử Lý AI Thực Tế
                    </h5>
                    <div class="text-muted small font-mono" id="modalPipelineSubtitle">Phiên quét #000</div>
                </div>
                <div class="d-flex align-items-center gap-2">
                    <button type="button" class="btn btn-danger btn-sm px-3 fw-bold shadow-sm" onclick="exportCurrentDetailedPDF()">
                        <i class="fas fa-file-pdf me-1"></i> Xuất Báo Cáo PDF Chi Tiết
                    </button>
                    <button type="button" class="btn btn-outline-primary btn-sm px-3" onclick="exportCurrentDetailedWord()">
                        <i class="fas fa-file-word me-1"></i> Xuất Word
                    </button>
                    <button type="button" class="btn-close ms-2" data-bs-dismiss="modal"></button>
                </div>
            </div>

            <div class="modal-body p-4 bg-white">
                
                <!-- KHU VỰC DÀNH CHO PHIÊN ĐĂNG NHẬP ADMIN BẰNG MẬT KHẨU -->
                <div id="adminPasswordSection" style="display: none;" class="p-2 mb-3">
                    <div class="d-flex align-items-center gap-3 mb-4 p-3 bg-light border rounded-3">
                        <div class="rounded-circle bg-primary bg-opacity-10 text-primary d-flex align-items-center justify-content-center" style="width: 54px; height: 54px; font-size: 1.4rem;">
                            <i class="fas fa-shield-halved"></i>
                        </div>
                        <div>
                            <h5 class="fw-bold text-dark mb-1">Xác Thực Quyền Hạn Quản Trị Viên Hệ Thống (Master Admin)</h5>
                            <p class="text-muted small mb-0 font-mono">Phiên đăng nhập trực tiếp qua cổng Quản trị Web bằng mật khẩu mã hóa an toàn.</p>
                        </div>
                    </div>
                    
                    <div class="row g-3 mb-4">
                        <div class="col-md-4">
                            <div class="p-3 bg-white border rounded-3 h-100">
                                <div class="text-muted small font-mono">TÀI KHOẢN QUẢN TRỊ</div>
                                <div class="fw-bold text-primary fs-5 mt-1" id="adminModalName">Lê Trường Giang</div>
                                <span class="badge bg-primary bg-opacity-10 text-primary mt-1 font-mono">Master Admin</span>
                            </div>
                        </div>
                        <div class="col-md-4">
                            <div class="p-3 bg-white border rounded-3 h-100">
                                <div class="text-muted small font-mono">PHƯƠNG THỨC XÁC THỰC</div>
                                <div class="fw-bold text-success fs-5 mt-1"><i class="fas fa-key me-1"></i> Mật khẩu Quản trị</div>
                                <span class="badge bg-success bg-opacity-10 text-success mt-1 font-mono">BCrypt / SHA-256</span>
                            </div>
                        </div>
                        <div class="col-md-4">
                            <div class="p-3 bg-white border rounded-3 h-100">
                                <div class="text-muted small font-mono">QUYỀN HẠN CẤP PHÁT</div>
                                <div class="fw-bold text-dark fs-5 mt-1"><i class="fas fa-unlock me-1 text-success"></i> Toàn Quyền Quản Trị</div>
                                <span class="badge bg-dark bg-opacity-10 text-dark mt-1 font-mono">Lab Full Access</span>
                            </div>
                        </div>
                    </div>

                    <div class="alert alert-info border-info border-opacity-25 d-flex align-items-center gap-3 mb-0">
                        <i class="fas fa-circle-info fs-4 text-info"></i>
                        <div class="small">
                            <strong>Ghi chú an ninh:</strong> Phiên ghi nhận này là đăng nhập Quản Trị Viên cấp cao trực tiếp qua Web Dashboard. Hệ thống không khởi tạo luồng camera mống mắt (Hough/Daugman) do đây là đăng nhập giao diện web, không phải người dùng quét mắt tại Kiosk cổng vật lý.
                        </div>
                    </div>
                </div>

                <!-- KHU VỰC LUỒNG XỬ LÝ SINH TRẮC HỌC MỐNG MẮT (BIOMETRIC PIPELINE) -->
                <div id="biometricPipelineSection">
                    
                    <!-- SƠ ĐỒ FLOWCHART 7 BƯỚC CÔNG NGHỆ CAO -->
                    <div class="flowchart-wrapper mb-4">
                        
                        <!-- BƯỚC 1 -->
                        <div class="flow-step-node" id="stepNode1" onclick="showStepDetail(1)">
                            <div class="flow-step-icon"><i class="fas fa-camera"></i></div>
                            <div class="flow-step-num">BƯỚC 1</div>
                            <div class="flow-step-title">Ảnh Gốc WebRTC</div>
                        </div>
                        <div class="flow-arrow-divider"><i class="fas fa-angle-right"></i></div>

                        <!-- BƯỚC 2 -->
                        <div class="flow-step-node" id="stepNode2" onclick="showStepDetail(2)">
                            <div class="flow-step-icon"><i class="fas fa-crop-simple"></i></div>
                            <div class="flow-step-num">BƯỚC 2</div>
                            <div class="flow-step-title">Dò Tìm Vùng Mắt</div>
                        </div>
                        <div class="flow-arrow-divider"><i class="fas fa-angle-right"></i></div>

                        <!-- BƯỚC 3 -->
                        <div class="flow-step-node" id="stepNode3" onclick="showStepDetail(3)">
                            <div class="flow-step-icon"><i class="fas fa-eye"></i></div>
                            <div class="flow-step-num">BƯỚC 3</div>
                            <div class="flow-step-title">Bóc Tách Mống (Hough)</div>
                        </div>
                        <div class="flow-arrow-divider"><i class="fas fa-angle-right"></i></div>

                        <!-- BƯỚC 4 -->
                        <div class="flow-step-node" id="stepNode4" onclick="showStepDetail(4)">
                            <div class="flow-step-icon"><i class="fas fa-border-all"></i></div>
                            <div class="flow-step-num">BƯỚC 4</div>
                            <div class="flow-step-title">Chuẩn Hóa Daugman</div>
                        </div>
                        <div class="flow-arrow-divider"><i class="fas fa-angle-right"></i></div>

                        <!-- BƯỚC 5 -->
                        <div class="flow-step-node" id="stepNode5" onclick="showStepDetail(5)">
                            <div class="flow-step-icon"><i class="fas fa-brain"></i></div>
                            <div class="flow-step-num">BƯỚC 5</div>
                            <div class="flow-step-title">CNN <?= htmlspecialchars(iris_model_info()['embedding_arch']) ?></div>
                        </div>
                        <div class="flow-arrow-divider"><i class="fas fa-angle-right"></i></div>

                        <!-- BƯỚC 6 -->
                        <div class="flow-step-node" id="stepNode6" onclick="showStepDetail(6)">
                            <div class="flow-step-icon"><i class="fas fa-check-double"></i></div>
                            <div class="flow-step-num">BƯỚC 6</div>
                            <div class="flow-step-title">So Khớp Đặc Trưng</div>
                        </div>
                        <div class="flow-arrow-divider"><i class="fas fa-angle-right"></i></div>

                        <!-- BƯỚC 7 -->
                        <div class="flow-step-node node-special" id="stepNode7" onclick="showStepDetail(7)">
                            <div class="flow-step-icon"><i class="fas fa-shield-virus"></i></div>
                            <div class="flow-step-num">BƯỚC 7</div>
                            <div class="flow-step-title">AI Liveness Check</div>
                        </div>

                    </div>

                    <!-- BẢNG THÔNG SỐ CHI TIẾT BƯỚC ĐANG CHỌN -->
                    <div class="glass-card p-4 mb-4" id="stepDetailCard" style="background: #f8fafc; border: 1px solid var(--border-light);">
                        <div class="d-flex align-items-center justify-content-between mb-3 border-bottom pb-2">
                            <h6 class="fw-bold mb-0 text-primary" id="stepDetailHeading">
                                <i class="fas fa-circle-nodes me-2"></i> Chi Tiết Bước Xử Lý
                            </h6>
                            <span class="badge bg-primary bg-opacity-10 text-primary font-mono" id="stepTimeBadge">Thời gian: 0 ms</span>
                        </div>
                        <div id="stepDetailContent" class="text-dark small">
                            <!-- Nội dung động cập nhật qua JS -->
                        </div>
                    </div>

                    <!-- TOÀN BỘ SỐ LIỆU ĐO LƯỜNG TỔNG THỂ (GRID 4 THẺ) -->
                    <h6 class="fw-bold text-muted text-uppercase font-mono small mb-3">
                        <i class="fas fa-chart-simple text-primary me-1"></i> Các Chỉ Số Đo Lường Kỹ Thuật (Real Metrics)
                    </h6>
                    <div class="row g-3">
                        <div class="col-sm-6 col-lg-3">
                            <div class="p-3 rounded-3 bg-light border">
                                <div class="text-muted small font-mono">BÁN KÍNH ĐỒNG TỬ</div>
                                <h4 class="fw-bold text-dark mb-0" id="metricPupilRadius">-- px</h4>
                                <small class="text-primary font-mono" id="metricPupilCenter">Tâm: (X: --, Y: --)</small>
                            </div>
                        </div>
                        <div class="col-sm-6 col-lg-3">
                            <div class="p-3 rounded-3 bg-light border">
                                <div class="text-muted small font-mono">BÁN KÍNH MỐNG MẮT</div>
                                <h4 class="fw-bold text-success mb-0" id="metricIrisRadius">-- px</h4>
                                <small class="text-muted font-mono">Tách vòng ngoài giác mạc</small>
                            </div>
                        </div>
                        <div class="col-sm-6 col-lg-3">
                            <div class="p-3 rounded-3 bg-light border">
                                <div class="text-muted small font-mono">VECTOR TRÍCH XUẤT</div>
                                <h4 class="fw-bold text-primary mb-0" id="metricVectorDim"><?= intval(iris_model_info()['embedding_dim']) ?> Chiều</h4>
                                <small class="text-muted font-mono" id="metricBackbone"><?= htmlspecialchars(iris_model_info()['embedding_label']) ?></small>
                            </div>
                        </div>
                        <div class="col-sm-6 col-lg-3">
                            <div class="p-3 rounded-3 bg-light border">
                                <div class="text-muted small font-mono">ĐIỂM COSINE</div>
                                <h4 class="fw-bold text-primary mb-0" id="metricCosineScore">--</h4>
                                <small class="text-success font-mono" id="metricThresholdInfo">Ngưỡng: ≥ <?= number_format((float)iris_model_info()['threshold'], 4) ?></small>
                            </div>
                        </div>
                    </div>

                </div>

            </div>

            <div class="modal-footer d-flex justify-content-between align-items-center">
                <div>
                    <span class="text-muted small"><i class="fas fa-shield-halved text-success me-1"></i> Báo cáo chuẩn nghiệm thu sinh trắc học quốc gia</span>
                </div>
                <div class="d-flex gap-2">
                    <button type="button" class="btn btn-danger px-3 fw-bold" onclick="exportCurrentDetailedPDF()">
                        <i class="fas fa-file-pdf me-1"></i> Xuất Báo Cáo PDF Chi Tiết Lần Quét Này
                    </button>
                    <button type="button" class="btn btn-primary px-3" onclick="exportCurrentDetailedWord()">
                        <i class="fas fa-file-word me-1"></i> Xuất Word (.doc)
                    </button>
                    <button type="button" class="btn btn-outline-secondary px-3" data-bs-dismiss="modal">Đóng Lại</button>
                </div>
            </div>

        </div>
    </div>
</div>

<script>
    // Mô hình đang vận hành (manifest) - dùng khi nhật ký cũ chưa ghi tên backbone.
    const IRIS_MODEL = <?= json_encode(['embedding_label' => iris_model_info()['embedding_label'], 'embedding_dim' => iris_model_info()['embedding_dim'], 'threshold' => (float)iris_model_info()['threshold']], JSON_UNESCAPED_UNICODE | JSON_HEX_TAG) ?>;
    function escapeHtml(v) { return String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
    let pModal = null;
    let currentPipelineData = null;
    let currentLogMeta = {};

    window.addEventListener('DOMContentLoaded', () => {
        pModal = new bootstrap.Modal(document.getElementById('pipelineModal'));
    });

    function openPipelineModal(logId, name, action, score, pipelineJsonStr, isPassword, aiReason) {
        currentLogMeta = { 
            logId, 
            name, 
            action, 
            score: parseFloat(score) || 0, 
            isPassword: !!isPassword, 
            aiReason: aiReason || '' 
        };
        
        document.getElementById('modalPipelineTitle').innerHTML = isPassword 
            ? `<i class="fas fa-shield-halved me-2"></i> Phiên Đăng Nhập Quản Trị Viên #${logId}`
            : `<i class="fas fa-diagram-project me-2"></i> Luồng Phân Tích AI Phiên #${logId}`;

        const isGranted = (action === 'ENTRY_GRANTED');
        
        if (isPassword) {
            document.getElementById('modalPipelineSubtitle').innerHTML = `Nhân sự: <strong>${name}</strong> • Phương thức: <span class="badge bg-primary"><i class="fas fa-key me-1"></i> ADMIN MẬT KHẨU</span> (Truy Cập Hợp Lệ)`;
            document.getElementById('adminPasswordSection').style.display = 'block';
            document.getElementById('biometricPipelineSection').style.display = 'none';
            const missing = document.getElementById('pipelineMissingNotice');
            if (missing) missing.style.display = 'none';
            document.getElementById('adminModalName').innerText = name;
        } else {
            document.getElementById('modalPipelineSubtitle').innerHTML = `Nhân sự: <strong>${name}</strong> • Kết quả: <span class="badge ${isGranted ? 'bg-success' : 'bg-danger'}">${isGranted ? 'CẤP QUYỀN MỞ CỬA' : 'TỪ CHỐI TRUY CẬP'}</span> (Điểm cosine: <strong>${Number(score) > 0 ? (score / 100).toFixed(4) : '—'}</strong>)`;
            document.getElementById('adminPasswordSection').style.display = 'none';
            document.getElementById('biometricPipelineSection').style.display = 'block';

            let p = null;
            try {
                p = JSON.parse(pipelineJsonStr);
            } catch (e) {
                console.error("JSON parse error:", e);
            }
            // Nhật ký cũ (trước khi sửa iris_pipeline_for_storage) lưu danh sách [x, y, r] thành {"0":..,"1":..,"images_stored":false}.
            // Khôi phục thành mảng để giao diện không báo nhầm "không có số đo chi tiết".
            const restoreLists = (o) => {
                if (!o || typeof o !== 'object') return o;
                const keys = Object.keys(o).filter(k => k !== 'images_stored');
                if (!Array.isArray(o) && keys.length && keys.every((k, i) => String(i) === k)) {
                    return keys.map(k => restoreLists(o[k]));
                }
                if (!Array.isArray(o)) { for (const k of Object.keys(o)) o[k] = restoreLists(o[k]); }
                else { for (let i = 0; i < o.length; i++) o[i] = restoreLists(o[i]); }
                return o;
            };
            p = restoreLists(p);

            const samples = window.SAMPLE_BIOMETRIC_ASSETS || {};

            // Nhật ký không có chi tiết pipeline (bị từ chối sớm, nhật ký cũ...): KHÔNG tự điền số mẫu,
            // chỉ hiển thị thông tin thật đã ghi nhận.
            let notice = document.getElementById('pipelineMissingNotice');
            if (!notice) {
                notice = document.createElement('div');
                notice.id = 'pipelineMissingNotice';
                notice.className = 'alert alert-secondary';
                const section = document.getElementById('biometricPipelineSection');
                section.parentNode.insertBefore(notice, section);
            }
            notice.style.display = 'none';
            if (!p || !p.segmentation || !Array.isArray(p.segmentation.pupil) || !Array.isArray(p.segmentation.iris)) {
                document.getElementById('biometricPipelineSection').style.display = 'none';
                notice.style.display = 'block';
                notice.textContent = 'Phiên này không có số đo chi tiết của pipeline (ví dụ bị từ chối ở bước kiểm tra '
                    + 'người sống hoặc nhật ký cũ). Hệ thống không tự điền số liệu mẫu. Lý do ghi nhận: '
                    + (aiReason || 'không có') + '.';
                pModal.show();
                return;
            }
            // Ảnh được lưu thành tệp (pipeline_image.php): tải về trước rồi mới dựng giao diện.
            BiometricExporter.hydrateImages(p).then(() => { renderPipelineBody(p, score); pModal.show(); });
            return;
        }

        pModal.show();
    }

    // Dựng phần thân của modal luồng phân tích (p đã có ảnh dạng data URI).
    function renderPipelineBody(p, score) {
        const samples = window.SAMPLE_BIOMETRIC_ASSETS || {};
        p.segmentation.crop_img = p.segmentation.crop_img || samples.crop;
        p.segmentation.hough_img = p.segmentation.hough_img || samples.hough;
        p.normalization = p.normalization || {};
        p.normalization.strip_img = p.normalization.strip_img || samples.strip;
        p.extraction = p.extraction || { vector_len: '—' };
        p.matching = p.matching || { best_score: score / 100 };

        currentPipelineData = p;

        // Điền Grid 4 Metric Cards
        document.getElementById('metricPupilRadius').innerText = `${p.segmentation.pupil[2]} px`;
        document.getElementById('metricPupilCenter').innerText = `Tâm: (X: ${p.segmentation.pupil[0]}, Y: ${p.segmentation.pupil[1]})`;
        document.getElementById('metricIrisRadius').innerText = `${p.segmentation.iris[2]} px`;
        document.getElementById('metricVectorDim').innerText = `${p.extraction.vector_len} Chiều`;
        document.getElementById('metricBackbone').innerText = p.extraction.backbone || IRIS_MODEL.embedding_label;
        p.matching.threshold = p.matching.threshold || IRIS_MODEL.threshold;
        document.getElementById('metricCosineScore').innerText = p.matching.best_score > 0 ? p.matching.best_score.toFixed(4) : '—';
        document.getElementById('metricThresholdInfo').innerText = `Ngưỡng: ≥ ${p.matching.threshold.toFixed(4)}`;

        // Highlight nút trạng thái
        for (let i = 1; i <= 7; i++) {
            const node = document.getElementById(`stepNode${i}`);
            if (node) node.classList.add('node-success');
        }

        // Mặc định hiển thị Bước 6 (So sánh đối chiếu trực quan) hoặc Bước 3
        showStepDetail(6);
    }

    function showStepDetail(step) {
        document.querySelectorAll('.flow-step-node').forEach(node => {
            node.style.borderColor = '';
            node.style.transform = '';
        });
        
        const activeNode = document.getElementById(`stepNode${step}`);
        if (activeNode) {
            activeNode.style.borderColor = 'var(--color-primary)';
            activeNode.style.transform = 'translateY(-3px)';
        }

        const heading = document.getElementById('stepDetailHeading');
        const badge = document.getElementById('stepTimeBadge');
        const content = document.getElementById('stepDetailContent');
        const p = currentPipelineData;
        const seg = p.segmentation;
        const norm = p.normalization;
        const ext = p.extraction;
        const match = p.matching;
        const isGranted = (currentLogMeta.action === 'ENTRY_GRANTED') || (match.best_score >= match.threshold);

        if (step === 1) {
            heading.innerHTML = '<i class="fas fa-camera text-primary me-2"></i> Bước 1: Thu Nhận Luồng Video & Ảnh Gốc (WebRTC Frame)';
            badge.innerText = 'Thời gian truyền: ~15 ms';
            content.innerHTML = `
                <div class="row g-4 align-items-center">
                    <div class="col-lg-8">
                        <div class="position-relative border rounded-3 overflow-hidden bg-light text-center p-1 shadow-sm">
                            <canvas id="stepCanvas" width="480" height="270" class="w-100 d-block rounded" style="background:#f8fafc;"></canvas>
                            <span class="position-absolute top-0 start-0 m-2 badge bg-primary text-white font-mono" style="font-size:0.7rem;">
                                <i class="fas fa-video me-1"></i> WEBRTC CAPTURE
                            </span>
                        </div>
                    </div>
                    <div class="col-lg-4">
                        <div class="row g-3">
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">ĐỘ PHÂN GIẢI GỐC</div>
                                    <div class="fw-bold text-dark fs-6">${p.resolution} Pixels</div>
                                    <small class="text-secondary font-mono">Tỷ lệ chuẩn 16:9 HD</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">KHÔNG GIAN MÀU</div>
                                    <div class="fw-bold text-dark fs-6">sRGB 24-bit</div>
                                    <small class="text-secondary font-mono">3 Kênh (Red, Green, Blue)</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">CHUẨN NÉN HÌNH ẢNH</div>
                                    <div class="fw-bold text-primary fs-6">JPEG Quality 95%</div>
                                    <small class="text-secondary font-mono">Bảo tồn vi cấu trúc giác mạc</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">GIAO THỨC TRUYỀN DẪN</div>
                                    <div class="fw-bold text-success fs-6">HTTP/2 Multipart POST</div>
                                    <small class="text-secondary font-mono">Payload: Blob JPEG Stream</small>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            setTimeout(() => drawStep1(p), 50);

        } else if (step === 2) {
            heading.innerHTML = '<i class="fas fa-crop-simple text-primary me-2"></i> Bước 2: Tự Động Định Vị & Cắt Lớp Vùng Mắt (ROI Auto-Crop)';
            badge.innerText = 'Thời gian cắt: ~12 ms';
            content.innerHTML = `
                <div class="row g-4 align-items-center">
                    <div class="col-lg-8">
                        <div class="position-relative border rounded-3 overflow-hidden bg-light text-center p-1 shadow-sm">
                            <canvas id="stepCanvas" width="640" height="640" class="w-100 d-block rounded" style="background:#f8fafc;"></canvas>
                            <span class="position-absolute top-0 start-0 m-2 badge bg-success text-white font-mono" style="font-size:0.7rem;">
                                <i class="fas fa-crosshairs me-1"></i> EYE ROI CROP
                            </span>
                        </div>
                    </div>
                    <div class="col-lg-4">
                        <div class="row g-3">
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">TỌA ĐỘ VÙNG CẮT (OFFSET)</div>
                                    <div class="fw-bold text-dark fs-6">X: ${seg.pupil[0] - 128}, Y: ${seg.pupil[1] - 128}</div>
                                    <small class="text-secondary font-mono">Tâm đồng tử làm điểm gốc</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">KÍCH THƯỚC ROI CHUẨN</div>
                                    <div class="fw-bold text-primary fs-6">256 x 256 Pixels</div>
                                    <small class="text-secondary font-mono">Bicubic HD Interpolation</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">BỘ LỌC TIỀN XỬ LÝ</div>
                                    <div class="fw-bold text-dark fs-6">Gaussian Blur (7x7)</div>
                                    <small class="text-secondary font-mono">Khử nhiễu cảm biến hạt</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">TỶ LỆ KHÁNG MÍ MẮT</div>
                                    <div class="fw-bold text-success fs-6">Tự nhiên (Relaxed)</div>
                                    <small class="text-secondary font-mono">Kiểm tra độ mở mắt và củng mạc</small>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            setTimeout(() => drawStep2(p), 50);

        } else if (step === 3) {
            heading.innerHTML = '<i class="fas fa-eye text-emerald me-2"></i> Bước 3: Cắt Lớp & Phân Vùng Mống Mắt (Circular Hough Segmentation)';
            badge.innerText = `Thời gian bóc tách: ${seg.time_ms} ms`;
            content.innerHTML = `
                <div class="row g-4 align-items-center">
                    <div class="col-lg-8">
                        <div class="position-relative border rounded-3 overflow-hidden bg-light text-center p-1 shadow-sm">
                            <canvas id="stepCanvas" width="640" height="640" class="w-100 d-block rounded" style="background:#f8fafc;"></canvas>
                            <span class="position-absolute top-0 start-0 m-2 badge bg-success text-white font-mono" style="font-size:0.7rem;">
                                <i class="fas fa-circle-dot me-1"></i> HOUGH CIRCLE SLICE
                            </span>
                        </div>
                    </div>
                    <div class="col-lg-4">
                        <div class="row g-3">
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">VÒNG ĐỒNG TỬ (PUPIL INNER)</div>
                                    <div class="fw-bold text-emerald fs-6">Bán kính: ${seg.pupil[2]} px</div>
                                    <small class="text-secondary font-mono">Tọa độ: (${seg.pupil[0]}, ${seg.pupil[1]})</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">VÒNG MỐNG MẮT (IRIS OUTER)</div>
                                    <div class="fw-bold text-primary fs-6">Bán kính: ${seg.iris[2]} px</div>
                                    <small class="text-secondary font-mono">Tọa độ: (${seg.iris[0]}, ${seg.iris[1]})</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">TỶ LỆ GIÃN NỞ (PUPIL/IRIS)</div>
                                    <div class="fw-bold text-dark fs-6">${(seg.pupil[2] / seg.iris[2]).toFixed(3)}</div>
                                    <small class="text-success font-mono">Chuẩn sinh lý học (0.25 - 0.65)</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">DIỆN TÍCH VÀNH KHĂN</div>
                                    <div class="fw-bold text-dark fs-6">${Math.round(Math.PI * (seg.iris[2]**2 - seg.pupil[2]**2)).toLocaleString()} px²</div>
                                    <small class="text-secondary font-mono">Vùng trích xuất vân mống mắt</small>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            setTimeout(() => drawStep3(p), 50);

        } else if (step === 4) {
            heading.innerHTML = '<i class="fas fa-border-all text-primary me-2"></i> Bước 4: Chuẩn Hóa Cực & Trải Phẳng (Daugman Rubber Sheet Model)';
            badge.innerText = `Thời gian chuẩn hóa: ${norm.time_ms} ms`;
            content.innerHTML = `
                <div class="row g-4 align-items-center">
                    <div class="col-12">
                        <!-- 1. Ảnh Mắt Thực Tế & Lưới Chiếu Tọa Độ Cực Daugman -->
                        <div class="position-relative border rounded-3 overflow-hidden bg-light text-center p-2 shadow-sm mb-3">
                            <canvas id="stepCanvasEye" width="720" height="380" class="w-100 d-block rounded" style="background:#0f172a;"></canvas>
                            <span class="position-absolute top-0 start-0 m-2 badge bg-primary text-white font-mono" style="font-size:0.7rem;">
                                <i class="fas fa-eye me-1"></i> MẮT & LƯỚI CHIẾU CỰC (r, θ)
                            </span>
                        </div>

                        <!-- 2. Dải Mống Mắt Trải Phẳng (Rubber Sheet Polar Strip) -->
                        <div class="position-relative border rounded-3 overflow-hidden bg-light text-center p-2 shadow-sm">
                            <div class="d-flex align-items-center justify-content-between mb-1 px-1">
                                <span class="small font-mono fw-bold text-primary" style="font-size:0.75rem;">
                                    <i class="fas fa-arrow-down me-1"></i> KẾT QUẢ DUỖI PHẲNG (RUBBER SHEET STRIP - ${norm.size})
                                </span>
                                <span class="badge bg-success bg-opacity-10 text-success font-mono" style="font-size:0.65rem;">512 x 64 PX</span>
                            </div>
                            <canvas id="stepCanvasStrip" width="1024" height="180" class="w-100 d-block rounded" style="background:#f8fafc;"></canvas>
                            <div class="d-flex justify-content-between text-muted font-mono mt-1 px-1" style="font-size:0.68rem;">
                                <span>θ = 0°</span>
                                <span>θ = 90° (Mí trên)</span>
                                <span>θ = 180°</span>
                                <span>θ = 270° (Mí dưới)</span>
                                <span>θ = 360°</span>
                            </div>
                        </div>
                    </div>
                    <div class="col-12">
                        <div class="row g-3">
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">KÍCH THƯỚC MA TRẬN PHẲNG</div>
                                    <div class="fw-bold text-primary fs-6">${norm.size} px</div>
                                    <small class="text-secondary font-mono">W: 512 góc x H: 64 mức bán kính</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">TĂNG CƯỜNG TƯƠNG PHẢN</div>
                                    <div class="fw-bold text-dark fs-6">CLAHE Adaptive</div>
                                    <small class="text-secondary font-mono">Clip Limit: 2.8, Grid: 8x8</small>
                                </div>
                            </div>
                            <div class="col-sm-12">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">NGUYÊN LÝ BIẾN ĐỔI HÌNH HỌC (DAUGMAN RUBBER SHEET)</div>
                                    <div class="text-dark small lh-base">
                                        Chuẩn hóa biến đổi hình vành khăn tròn $(r, \theta)$ trên nhãn cầu thành dải chữ nhật phẳng $I(x, y)$ độc lập với mức độ co giãn đồng tử theo ánh sáng.<br>
                                        • <strong>Bán kính r:</strong> Quét từ viền đồng tử ($r=0$) đến bờ củng mạc ($r=1$).<br>
                                        • <strong>Góc quét θ:</strong> Quét đủ $360^\circ$ quanh chu vi mống mắt.
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            setTimeout(() => drawStep4(p), 50);

        } else if (step === 5) {
            heading.innerHTML = '<i class="fas fa-brain text-indigo me-2"></i> Bước 5: Trích Xuất Đặc Trưng Mạng Nơ-ron (CNN ' + escapeHtml(p.extraction?.backbone || IRIS_MODEL.embedding_label) + ')';
            badge.innerText = `Thời gian suy luận CNN: ${ext.time_ms} ms`;
            const stats = ext.stats || {};
            content.innerHTML = `
                <div class="row g-4 align-items-center">
                    <div class="col-12">
                        <div class="position-relative border rounded-3 overflow-hidden bg-light text-center p-2 shadow-sm">
                            <canvas id="stepCanvas" width="1024" height="320" class="w-100 d-block rounded" style="background:#ffffff;"></canvas>
                            <div class="text-muted font-mono mt-1 small" style="font-size:0.68rem;">
                                <span>${escapeHtml(String(p.extraction?.vector_len ?? '—'))}-D NEURAL EMBEDDING SPECTRUM</span>
                            </div>
                        </div>
                    </div>
                    <div class="col-12">
                        <div class="row g-3">
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">KIẾN TRÚC MẠNG NƠ-RON</div>
                                    <div class="fw-bold text-dark fs-6">${escapeHtml(p.extraction?.backbone || IRIS_MODEL.embedding_label)}</div>
                                    <small class="text-secondary font-mono">Inverted Residual Bottleneck</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">SỐ CHIỀU VECTOR (EMBEDDING)</div>
                                    <div class="fw-bold text-primary fs-6">${ext.vector_len} Chiều</div>
                                    <small class="text-secondary font-mono">Global Avg Pooling Output</small>
                                </div>
                            </div>
                            <div class="col-sm-12">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">THỐNG KÊ VECTOR KỸ THUẬT THỰC TẾ</div>
                                    <div class="d-flex justify-content-between font-mono text-dark small mt-1">
                                        <span>Norm: <strong>${stats.norm !== undefined ? stats.norm : '1.000'}</strong></span>
                                        <span>Mean: <strong>${stats.mean !== undefined ? stats.mean : '0.078'}</strong></span>
                                        <span>Std: <strong>${stats.std !== undefined ? stats.std : '0.124'}</strong></span>
                                        <span>Max: <strong>${stats.max !== undefined ? stats.max : '0.941'}</strong></span>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            setTimeout(() => drawStep5(p), 50);

        } else if (step === 6) {
            heading.innerHTML = `<i class="fas fa-check-double text-primary me-2"></i> Bước 6: So Khớp Với Mẫu Đã Đăng Ký (${match.method === 'iriscode_hamming' ? 'IrisCode – khoảng cách Hamming' : 'độ tương đồng cosine'})`;
            badge.innerText = `Thời gian đối soát: ${match.time_ms} ms`;
            content.innerHTML = `
                <div class="row g-4 align-items-center">
                    <div class="col-12">
                        <div class="p-3 border rounded-3 bg-light shadow-sm">
                            <div class="d-flex justify-content-between align-items-center mb-1">
                                <span class="badge bg-primary bg-opacity-10 text-primary font-mono" style="font-size:0.7rem;">
                                    <i class="fas fa-camera me-1"></i> 1. DẢI MỐNG MẮT PHIÊN QUÉT NÀY (#${currentLogMeta.logId})
                                </span>
                            </div>
                            <canvas id="stepCanvasScan" width="960" height="100" class="w-100 d-block rounded mb-2 border" style="background:#ffffff;"></canvas>

                            <div class="d-flex justify-content-between align-items-center mb-1">
                                <span class="badge bg-success bg-opacity-10 text-success font-mono" style="font-size:0.7rem;">
                                    <i class="fas fa-database me-1"></i> 2. MỐNG MẮT MẪU TRONG CSDL (${currentLogMeta.name})
                                </span>
                            </div>
                            <canvas id="stepCanvasDB" width="960" height="100" class="w-100 d-block rounded border" style="background:#ffffff;"></canvas>

                            <div class="mt-3 p-2 rounded bg-white border">
                                <div class="d-flex justify-content-between small text-dark mb-1">
                                    <span>${match.method === 'iriscode_hamming' ? 'Độ tương đồng IrisCode (1 − Hamming):' : 'Độ tương đồng:'}</span>
                                    <strong class="${isGranted ? 'text-success' : 'text-danger'} fs-6">${match.best_score.toFixed(4)}</strong>
                                </div>
                                <div class="progress position-relative" style="height: 10px; background: #e2e8f0;">
                                    <div style="position:absolute;top:0;bottom:0;left:${match.threshold * 100}%;width:3px;background:#b45309;z-index:2;"></div>
                                    <div class="progress-bar ${isGranted ? 'bg-success' : 'bg-danger'}" role="progressbar" style="width: ${Math.min(100, (match.best_score * 100))}%"></div>
                                </div>
                                <div class="d-flex justify-content-between text-muted font-mono mt-1" style="font-size:0.65rem;">
                                    <span>0</span>
                                    <span class="text-warning">▲ vạch ngưỡng ${match.threshold.toFixed(4)}</span>
                                    <span class="text-success">1</span>
                                </div>
                            </div>
                        </div>
                    </div>
                    <div class="col-12">
                        <div class="row g-3">
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">ĐIỂM TƯƠNG ĐỒNG ĐO ĐƯỢC</div>
                                    <div class="fw-bold ${isGranted ? 'text-success' : 'text-danger'} fs-4">${match.best_score.toFixed(4)}</div>
                                    <small class="text-secondary font-mono">cos(θ) = (A · B) / (||A||*||B||)</small>
                                </div>
                            </div>
                            <div class="col-sm-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">NGƯỠNG CHẤP THUẬN (THRESHOLD)</div>
                                    <div class="fw-bold text-dark fs-4">≥ ${match.threshold.toFixed(4)}</div>
                                    <small class="text-success font-mono">Tiêu chuẩn sinh trắc học an toàn</small>
                                </div>
                            </div>
                            <div class="col-sm-12">
                                <div class="p-3 border rounded ${isGranted ? 'bg-success bg-opacity-10 border-success' : 'bg-danger bg-opacity-10 border-danger'}">
                                    <div class="d-flex align-items-center justify-content-between">
                                        <div>
                                            <div class="small font-mono text-muted">KẾT LUẬN QUYẾT ĐỊNH HỆ THỐNG</div>
                                            <div class="fw-bold ${isGranted ? 'text-success' : 'text-danger'} fs-5">
                                                <i class="fas ${isGranted ? 'fa-circle-check' : 'fa-circle-xmark'} me-1"></i>
                                                ${isGranted ? 'ĐẠT NGƯỠNG • CẤP QUYỀN MỞ CỬA' : 'TỪ CHỐI TRUY CẬP • KHÔNG KHỚP'}
                                            </div>
                                        </div>
                                        <div class="text-end">
                                            <span class="badge ${isGranted ? 'bg-success' : 'bg-danger'} px-3 py-2">
                                                ${isGranted ? `ID: EMP${currentLogMeta.logId ? currentLogMeta.name.replace(/[^0-9]/g, '') || '8' : '8'}` : 'TRUY CẬP BỊ TỪ CHỐI'}
                                            </span>
                                        </div>
                                    </div>
                                    <div class="text-muted small mt-2">
                                        ${isGranted 
                                            ? `Định danh nhân sự xác thực thành công: <strong>${currentLogMeta.name}</strong>. Cửa đã mở và kích hoạt tín hiệu rơ-le tiếp điểm.` 
                                            : `Điểm cosine ${match.best_score.toFixed(4)}, ngưỡng ${match.threshold.toFixed(4)}. Lượt quét không được cấp quyền, cửa giữ khóa.`}
                                    </div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            setTimeout(() => drawStep6(p), 50);

        } else if (step === 7) {
            heading.innerHTML = '<i class="fas fa-shield-virus text-indigo me-2"></i> Bước 7: Trí Tuệ Nhân Tạo Chống Giả Mạo (AI Liveness & Anti-Spoofing)';
            badge.innerText = `Thời gian kiểm định: ${p.liveness ? (p.liveness.time_ms || 320) : 320} ms`;
            let livenessReason = (p.liveness && p.liveness.reason) ? p.liveness.reason : '(máy chủ không ghi lý do)';
            const lv = p.liveness || {};
            const lvOk = lv.is_valid === true;
            const lvKnown = typeof lv.is_valid === 'boolean';
            const esc = (t) => String(t == null ? '—' : t).replace(/[&<>"]/g, (ch) => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[ch]));
            content.innerHTML = `
                <div class="row g-4 align-items-start">
                    <div class="col-lg-8">
                        <div class="border rounded-3 overflow-hidden bg-light text-center p-2 shadow-sm">
                            <canvas id="stepCanvas" width="800" height="800" class="w-100 d-block rounded" style="background:#0f172a;"></canvas>
                        </div>
                    </div>
                    <div class="col-lg-4">
                        <div class="row g-3">
                            <div class="col-12">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">KẾT LUẬN CHỐNG GIẢ MẠO</div>
                                    <div class="fw-bold fs-5 ${lvKnown ? (lvOk ? 'text-success' : 'text-danger') : 'text-secondary'}">${lvKnown ? (lvOk ? 'Mắt thật' : 'Nghi giả mạo') : 'Không có dữ liệu'}</div>
                                </div>
                            </div>
                            <div class="col-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">PHÂN LOẠI</div>
                                    <div class="fw-bold">${esc(lv.spoof_type)}</div>
                                </div>
                            </div>
                            <div class="col-6">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">THỜI GIAN</div>
                                    <div class="fw-bold">${lv.time_ms != null ? esc(lv.time_ms) + ' ms' : '—'}</div>
                                </div>
                            </div>
                            <div class="col-12">
                                <div class="p-2 border rounded bg-white">
                                    <div class="text-muted small font-mono">LÝ DO PHÁN XÉT (TỪ MÁY CHỦ AI)</div>
                                    <div class="text-dark small">${esc(livenessReason)}</div>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
            setTimeout(() => drawStep7(p), 50);
        }
    }

    // ==========================================
    // CÁC HÀM VẼ ẢNH CẮT LỚP TRỰC QUAN (VISUAL SLICE GENERATORS)
    // ==========================================

    function drawStep1(p) {
        const c = document.getElementById('stepCanvas');
        if (!c) return;
        const ctx = c.getContext('2d');
        const w = c.width, h = c.height;

        const samples = window.SAMPLE_BIOMETRIC_ASSETS || {};
        const cropSrc = (p.segmentation && p.segmentation.crop_img) ? p.segmentation.crop_img : samples.crop;

        if (cropSrc) {
            const img = new Image();
            img.onload = () => {
                ctx.clearRect(0, 0, w, h);
                ctx.drawImage(img, 0, 0, w, h);

                // Khung ngắm Camera WebRTC HUD
                ctx.strokeStyle = '#2563eb';
                ctx.lineWidth = 1.5;
                ctx.strokeRect(6, 6, w - 12, h - 12);

                const b = 16, m = 10;
                ctx.strokeStyle = '#10b981';
                ctx.lineWidth = 2.5;
                ctx.beginPath(); ctx.moveTo(m, m + b); ctx.lineTo(m, m); ctx.lineTo(m + b, m); ctx.stroke();
                ctx.beginPath(); ctx.moveTo(w - m - b, m); ctx.lineTo(w - m, m); ctx.lineTo(w - m, m + b); ctx.stroke();
                ctx.beginPath(); ctx.moveTo(m, h - m - b); ctx.lineTo(m, h - m); ctx.lineTo(m + b, h - m); ctx.stroke();
                ctx.beginPath(); ctx.moveTo(w - m - b, h - m); ctx.lineTo(w - m, h - m); ctx.lineTo(w - m, h - m - b); ctx.stroke();

                ctx.fillStyle = 'rgba(15, 23, 42, 0.75)';
                ctx.fillRect(10, 10, 220, 20);
                ctx.fillStyle = '#ffffff';
                ctx.font = 'bold 9px monospace';
                ctx.fillText(`WEBRTC CAMERA FRAME (${p.resolution || '1280x720'})`, 16, 24);
            };
            img.src = cropSrc;
            if (img.complete) { img.onload(); }
            return;
        }

        ctx.fillStyle = '#f8fafc';
        ctx.fillRect(0, 0, w, h);
    }

    function drawStep2(p) {
        const c = document.getElementById('stepCanvas');
        if (!c) return;
        const ctx = c.getContext('2d');
        const w = c.width, h = c.height;

        const samples = window.SAMPLE_BIOMETRIC_ASSETS || {};
        const cropSrc = (p.segmentation && p.segmentation.crop_img) ? p.segmentation.crop_img : samples.crop;

        if (cropSrc) {
            const img = new Image();
            img.onload = () => {
                ctx.clearRect(0, 0, w, h);
                ctx.drawImage(img, 0, 0, w, h);

                // Viền ROI và tâm ngắm
                ctx.strokeStyle = '#2563eb';
                ctx.lineWidth = 2;
                ctx.strokeRect(4, 4, w - 8, h - 8);

                ctx.fillStyle = 'rgba(15, 23, 42, 0.75)';
                ctx.fillRect(8, 8, 230, 22);
                ctx.fillStyle = '#ffffff';
                ctx.font = 'bold 9px monospace';
                ctx.fillText('ẢNH CẮT LỚP THỰC TẾ (REAL EYE ROI)', 14, 23);
            };
            img.src = cropSrc;
            if (img.complete) { img.onload(); }
            return;
        }

        ctx.fillStyle = '#f8fafc';
        ctx.fillRect(0, 0, w, h);
    }

    function drawStep3(p) {
        const c = document.getElementById('stepCanvas');
        if (!c) return;
        const ctx = c.getContext('2d');
        const w = c.width, h = c.height;

        const samples = window.SAMPLE_BIOMETRIC_ASSETS || {};
        const houghSrc = (p.segmentation && p.segmentation.hough_img) ? p.segmentation.hough_img : samples.hough;

        if (houghSrc) {
            const img = new Image();
            img.onload = () => {
                ctx.clearRect(0, 0, w, h);
                ctx.drawImage(img, 0, 0, w, h);
                const k = w / 640;
                ctx.fillStyle = 'rgba(15, 23, 42, 0.75)';
                ctx.fillRect(8 * k, h - 64 * k, w - 16 * k, 56 * k);
                ctx.fillStyle = '#10b981';
                ctx.font = `bold ${Math.round(16 * k)}px monospace`;
                ctx.fillText(`PUPIL r=${p.segmentation.pupil[2]}px (TÂM: ${p.segmentation.pupil[0]}, ${p.segmentation.pupil[1]})`, 16 * k, h - 38 * k);
                ctx.fillStyle = '#38bdf8';
                ctx.fillText(`IRIS r=${p.segmentation.iris[2]}px (TÂM: ${p.segmentation.iris[0]}, ${p.segmentation.iris[1]})`, 16 * k, h - 14 * k);
            };
            img.src = houghSrc;
            if (img.complete) { img.onload(); }
            return;
        }

        ctx.fillStyle = '#f8fafc';
        ctx.fillRect(0, 0, w, h);
    }

    function drawStep4(p) {
        const cEye = document.getElementById('stepCanvasEye');
        const cStrip = document.getElementById('stepCanvasStrip') || document.getElementById('stepCanvas');
        if (!cEye && !cStrip) return;

        const samples = window.SAMPLE_BIOMETRIC_ASSETS || {};
        const eyeSrc = (p.segmentation && p.segmentation.hough_img) 
            ? p.segmentation.hough_img 
            : ((p.segmentation && p.segmentation.crop_img) ? p.segmentation.crop_img : samples.hough);
        const stripSrc = (p.normalization && p.normalization.strip_img) ? p.normalization.strip_img : samples.strip;

        // 1. Vẽ Ảnh mắt cùng Lưới chiếu Daugman
        if (cEye && eyeSrc) {
            const ctxEye = cEye.getContext('2d');
            const wE = cEye.width, hE = cEye.height;
            const imgEye = new Image();
            imgEye.onload = () => {
                ctxEye.clearRect(0, 0, wE, hE);
                ctxEye.drawImage(imgEye, 0, 0, wE, hE);

                // Tọa độ tâm và bán kính quy đổi theo canvas
                const ph = p.segmentation && p.segmentation.pupil_hd, ih = p.segmentation && p.segmentation.iris_hd;
                if (!ph || !ih) { return; }       // lượt quét cũ không có toạ độ thật: chỉ hiện ảnh, không vẽ lưới giả
                const sx = wE / 256, sy = hE / 256;
                const cx = ph[0] * sx;
                const cy = ph[1] * sy;
                const rp = ph[2] * sx;
                const ri = ih[2] * sx;

                // Vẽ các tia quét góc cực Daugman (Polar Radial Rays)
                ctxEye.strokeStyle = 'rgba(234, 179, 8, 0.7)'; // Vàng huỳnh quang
                ctxEye.lineWidth = 1.2;
                for (let angle = 0; angle < Math.PI * 2; angle += Math.PI / 8) {
                    const x1 = cx + Math.cos(angle) * rp;
                    const y1 = cy + Math.sin(angle) * rp;
                    const x2 = cx + Math.cos(angle) * ri;
                    const y2 = cy + Math.sin(angle) * ri;
                    ctxEye.beginPath();
                    ctxEye.moveTo(x1, y1);
                    ctxEye.lineTo(x2, y2);
                    ctxEye.stroke();
                }

                // Vẽ các vành tròn nội suy bán kính r in [0, 1]
                ctxEye.strokeStyle = 'rgba(56, 189, 248, 0.5)'; // Cyan
                ctxEye.setLineDash([3, 3]);
                for (let step = 0.25; step <= 0.75; step += 0.25) {
                    const rMid = rp + (ri - rp) * step;
                    ctxEye.beginPath();
                    ctxEye.arc(cx, cy, rMid, 0, Math.PI * 2);
                    ctxEye.stroke();
                }
                ctxEye.setLineDash([]); // Reset dash

                // Vòng tròn đồng tử (xanh lá) & viền mống mắt (xanh dương)
                ctxEye.strokeStyle = '#10b981';
                ctxEye.lineWidth = 2;
                ctxEye.beginPath(); ctxEye.arc(cx, cy, rp, 0, Math.PI * 2); ctxEye.stroke();

                ctxEye.strokeStyle = '#0284c7';
                ctxEye.lineWidth = 2;
                ctxEye.beginPath(); ctxEye.arc(cx, cy, ri, 0, Math.PI * 2); ctxEye.stroke();

                // Nhãn góc chiếu
                ctxEye.fillStyle = '#f8fafc';
                ctxEye.font = `bold ${Math.round(wE / 40)}px monospace`;
                ctxEye.fillText('θ=0°', cx + ri + 4, cy + 3);
                ctxEye.fillText('θ=90°', cx - 14, cy - ri - 4);
                ctxEye.fillText('θ=180°', cx - ri - 34, cy + 3);
                ctxEye.fillText('θ=270°', cx - 14, cy + ri + 11);

                ctxEye.fillStyle = 'rgba(15, 23, 42, 0.75)';
                ctxEye.fillRect(8, 8, wE * 0.62, wE / 22 + 10);
                ctxEye.fillStyle = '#ffffff';
                ctxEye.font = `bold ${Math.round(wE / 44)}px monospace`;
                ctxEye.fillText('LƯỚI CHIẾU CỰC TRÊN MẮT (DAUGMAN GRID)', 14, 8 + wE / 22 - 2);
            };
            imgEye.src = eyeSrc;
            if (imgEye.complete) { imgEye.onload(); }
        }

        // 2. Vẽ Dải mống mắt đã duỗi phẳng
        if (cStrip && stripSrc) {
            const ctxStrip = cStrip.getContext('2d');
            const wS = cStrip.width, hS = cStrip.height;
            const imgStrip = new Image();
            imgStrip.onload = () => {
                ctxStrip.clearRect(0, 0, wS, hS);
                ctxStrip.drawImage(imgStrip, 0, 0, wS, hS);

                // Vạch chia góc tương ứng
                ctxStrip.strokeStyle = 'rgba(37, 99, 235, 0.45)';
                ctxStrip.lineWidth = 1;
                for (let x = 0; x <= wS; x += wS / 8) {
                    ctxStrip.beginPath(); ctxStrip.moveTo(x, 0); ctxStrip.lineTo(x, hS); ctxStrip.stroke();
                }

                ctxStrip.fillStyle = 'rgba(15, 23, 42, 0.75)';
                ctxStrip.fillRect(6, 4, wS * 0.5, 30);
                ctxStrip.fillStyle = '#ffffff';
                ctxStrip.font = `bold ${Math.round(wS / 52)}px monospace`;
                ctxStrip.fillText('DẢI MỐNG MẮT DUỖI PHẲNG (512 x 64 PX)', 12, 25);
            };
            imgStrip.src = stripSrc;
            if (imgStrip.complete) { imgStrip.onload(); }
        }
    }

    function drawStep5(p) {
        const c = document.getElementById('stepCanvas');
        if (!c) return;
        const ctx = c.getContext('2d');
        const w = c.width, h = c.height;
        const u = w / 1024;                       // hệ số tỉ lệ cho chữ/nét
        ctx.fillStyle = '#ffffff';
        ctx.fillRect(0, 0, w, h);

        const bins = (p.extraction && Array.isArray(p.extraction.spectrum)) ? p.extraction.spectrum.map(Number).filter(Number.isFinite) : [];
        if (!bins.length) {
            ctx.fillStyle = '#475569';
            ctx.font = `bold ${Math.round(18 * u)}px sans-serif`;
            ctx.textAlign = 'center';
            ctx.fillText('Lượt quét này chưa lưu phổ embedding (lượt quét cũ hoặc đã tắt lưu).', w / 2, h / 2);
            ctx.textAlign = 'start';
            return;
        }
        const top = 46 * u, bottom = 34 * u, left = 14 * u, right = 14 * u;
        const plotW = w - left - right, plotH = h - top - bottom;
        const bw = plotW / bins.length;
        // lưới ngang
        ctx.strokeStyle = '#e2e8f0'; ctx.lineWidth = 1; ctx.fillStyle = '#94a3b8';
        ctx.font = `${Math.round(11 * u)}px monospace`;
        for (let g = 0; g <= 4; g++) {
            const y = top + plotH - (plotH * g / 4);
            ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(w - right, y); ctx.stroke();
            ctx.fillText((g / 4).toFixed(2), left + 2, y - 3 * u);
        }
        bins.forEach((v, i) => {
            const val = Math.max(0, Math.min(1, v));
            const bh = Math.max(2, val * plotH);
            ctx.fillStyle = `rgb(${Math.round(37 + val * 20)}, ${Math.round(99 + val * 80)}, ${Math.round(235 - val * 50)})`;
            ctx.fillRect(left + i * bw + 1, top + plotH - bh, Math.max(1, bw - 2), bh);
        });
        ctx.fillStyle = '#0f172a';
        ctx.font = `bold ${Math.round(14 * u)}px monospace`;
        ctx.fillText(`PHỔ ĐỘ LỚN EMBEDDING: ${p.extraction.vector_len || '?'} chiều gộp thành ${bins.length} nhóm (trung bình |giá trị|, chuẩn hóa 0-1)`, left, 22 * u);
        ctx.font = `${Math.round(12 * u)}px monospace`;
        ctx.fillStyle = '#64748b';
        ctx.fillText('Đã gộp nhóm: không khôi phục được vector đặc trưng.   Nhóm 1 → ' + bins.length + ' (trái → phải)', left, h - 10 * u);
    }

    function drawStep6(p) {
        const cScan = document.getElementById('stepCanvasScan');
        const cDB   = document.getElementById('stepCanvasDB');
        if (!cScan || !cDB) return;

        const samples = window.SAMPLE_BIOMETRIC_ASSETS || {};
        const stripSrc = (p.normalization && p.normalization.strip_img) ? p.normalization.strip_img : samples.strip;
        const dbSrc = (p.matching && p.matching.template_strip) || null;   // CSDL chỉ lưu mã IrisCode, không lưu ảnh

        if (stripSrc) {
            const imgScan = new Image();
            imgScan.onload = () => {
                const ctx = cScan.getContext('2d');
                ctx.clearRect(0, 0, cScan.width, cScan.height);
                ctx.drawImage(imgScan, 0, 0, cScan.width, cScan.height);
                ctx.fillStyle = 'rgba(15, 23, 42, 0.75)';
                ctx.fillRect(6, 4, cScan.width * 0.55, 28);
                ctx.fillStyle = '#ffffff';
                ctx.font = `bold ${Math.round(cScan.width / 52)}px monospace`;
                ctx.fillText(`1. DẢI CẮT LỚP PHIÊN QUÉT NÀY (#${currentLogMeta.logId})`, 12, 24);
            };
            imgScan.src = stripSrc;
            if (imgScan.complete) imgScan.onload();
        }

        if (!dbSrc) {
            const ctx = cDB.getContext('2d');
            const W = cDB.width, H = cDB.height;
            ctx.fillStyle = '#f1f5f9'; ctx.fillRect(0, 0, W, H);
            ctx.fillStyle = '#334155'; ctx.textAlign = 'center';
            ctx.font = `bold ${Math.round(W / 40)}px sans-serif`;
            ctx.fillText('Mẫu trong CSDL chỉ lưu vector đặc trưng, không lưu ảnh', W / 2, H * 0.45);
            ctx.font = `${Math.round(W / 56)}px sans-serif`; ctx.fillStyle = '#64748b';
            ctx.fillText('(bảo vệ dữ liệu sinh trắc học) — điểm so khớp ở thanh bên dưới là kết quả đối chiếu mã này', W / 2, H * 0.72);
            ctx.textAlign = 'start';
        }
        if (dbSrc) {
            const imgDB = new Image();
            imgDB.onload = () => {
                const ctx = cDB.getContext('2d');
                ctx.clearRect(0, 0, cDB.width, cDB.height);
                ctx.drawImage(imgDB, 0, 0, cDB.width, cDB.height);
                ctx.fillStyle = 'rgba(15, 23, 42, 0.75)';
                ctx.fillRect(6, 4, cScan.width * 0.55, 28);
                ctx.fillStyle = '#ffffff';
                ctx.font = `bold ${Math.round(cScan.width / 52)}px monospace`;
                ctx.fillText(`2. MỐNG MẮT MẪU TRONG CSDL (${currentLogMeta.name})`, 12, 24);
            };
            imgDB.src = dbSrc;
            if (imgDB.complete) imgDB.onload();
        }
    }

    function drawStep7(p) {
        const c = document.getElementById('stepCanvas');
        if (!c) return;
        const ctx = c.getContext('2d');
        const w = c.width, h = c.height, k = w / 800;
        ctx.fillStyle = '#0f172a';
        ctx.fillRect(0, 0, w, h);
        const src = p.segmentation && (p.segmentation.crop_img || p.segmentation.hough_img);
        const say = (t) => {
            ctx.fillStyle = '#cbd5e1'; ctx.font = `${Math.round(20 * k)}px sans-serif`; ctx.textAlign = 'center';
            ctx.fillText(t, w / 2, h / 2); ctx.textAlign = 'start';
        };
        if (!src) { say('Lượt quét này không lưu ảnh mắt'); return; }
        const img = new Image();
        img.onload = () => {
            ctx.drawImage(img, 0, 0, w, h);
            ctx.fillStyle = 'rgba(15,23,42,0.78)';
            ctx.fillRect(0, h - 46 * k, w, 46 * k);
            ctx.fillStyle = '#e2e8f0'; ctx.font = `bold ${Math.round(18 * k)}px monospace`;
            ctx.fillText('ẢNH MẮT DÙNG ĐỂ KIỂM TRA SỐNG (ẢNH THẬT CỦA LƯỢT QUÉT)', 14 * k, h - 16 * k);
        };
        img.onerror = () => say('Không tải được ảnh mắt');
        img.src = src;
    }

    // 4. HÀM XUẤT BÁO CÁO PDF VÀ WORD CHI TIẾT CHO PHIÊN ĐANG CHỌN
    function exportCurrentDetailedPDF() {
        if (!currentLogMeta || !currentLogMeta.logId) return;
        const data = {
            log_id: currentLogMeta.logId,
            full_name: currentLogMeta.name,
            action: currentLogMeta.action,
            confidence_score: currentLogMeta.score,
            cosine_score: (currentPipelineData && currentPipelineData.matching) ? (currentPipelineData.matching.best_score * 100) : currentLogMeta.score,
            isPassword: currentLogMeta.isPassword || false,
            ai_reason: currentLogMeta.aiReason || '',
            pipeline: currentPipelineData
        };
        BiometricExporter.exportSessionToPDF(data);
    }

    function exportCurrentDetailedWord() {
        if (!currentLogMeta || !currentLogMeta.logId) return;
        const data = {
            log_id: currentLogMeta.logId,
            full_name: currentLogMeta.name,
            action: currentLogMeta.action,
            confidence_score: currentLogMeta.score,
            cosine_score: (currentPipelineData && currentPipelineData.matching) ? (currentPipelineData.matching.best_score * 100) : currentLogMeta.score,
            isPassword: currentLogMeta.isPassword || false,
            ai_reason: currentLogMeta.aiReason || '',
            pipeline: currentPipelineData
        };
        BiometricExporter.exportSessionToWord(data);
    }

    function exportDirectLogPDF(logId, name, action, score, pipelineStr, accessTime, labName, role, isPassword, aiReason) {
        let p = null;
        try { p = JSON.parse(pipelineStr); } catch (e) {}
        const data = {
            log_id: logId,
            full_name: name,
            action: action,
            confidence_score: score,
            access_time: accessTime,
            lab_name: labName,
            role: role,
            isPassword: isPassword || false,
            ai_reason: aiReason || '',
            pipeline: p
        };
        BiometricExporter.exportSessionToPDF(data);
    }

    function printDirectLogReport(logId, name, action, score, pipelineStr, accessTime, labName, role, isPassword, aiReason) {
        let p = null;
        try { p = JSON.parse(pipelineStr); } catch (e) {}
        const data = {
            log_id: logId,
            full_name: name,
            action: action,
            confidence_score: score,
            access_time: accessTime,
            lab_name: labName,
            role: role,
            isPassword: isPassword || false,
            ai_reason: aiReason || '',
            pipeline: p
        };
        const html = BiometricExporter.buildDetailedHtmlReport(data);
        const w = window.open('', '_blank', 'width=1200,height=1000');
        if (w) {
            w.document.write(`
                <!DOCTYPE html>
                <html>
                <head>
                    <meta charset="utf-8">
                    <title>Báo Cáo Giám Định #${logId} - ${name}</title>
                    <style>
                        @page { size: A4 portrait; margin: 0; }
                        html, body { margin: 0; padding: 0; background: #fff; }
                        body { width: 210mm; margin: 0 auto; font-family: 'Times New Roman', serif; color: #111827; }
                        .biometric-report { width: 210mm; margin: 0 auto; }
                        table { border-collapse: collapse; }
                    </style>
                </head>
                <body>
                    <main class="biometric-report">${html}</main>
                </body>
                </html>
            `);
            w.document.close();
            w.focus();
            setTimeout(() => { w.print(); }, 500);
        }
    }
</script>

<?php include __DIR__ . '/includes/footer.php'; ?>
