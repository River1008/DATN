<?php
require_once __DIR__ . '/auth_guard.php';
require_admin();

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/includes/security_audit.php';

if (empty($_SESSION['csrf_token'])) {
    $_SESSION['csrf_token'] = bin2hex(random_bytes(32));
}

$pageTitle = "Bảng Điều Khiển Quản Trị";
$currentPage = "dashboard";

try {
    $totalEmployees = $pdo->query("SELECT COUNT(*) FROM employees")->fetchColumn() ?: 0;

    $todayAccess = $pdo->query("SELECT COUNT(*) FROM access_logs WHERE DATE(access_time) = CURDATE()")->fetchColumn() ?: 0;

    $todayAlerts = $pdo->query("SELECT COUNT(*) FROM access_logs WHERE action IN ('ENTRY_DENIED', 'SPOOFING_ATTEMPT') AND DATE(access_time) = CURDATE()")->fetchColumn() ?: 0;

    $totalIris = $pdo->query("SELECT COUNT(*) FROM iris_templates")->fetchColumn() ?: 0;

    $stmtRecent = $pdo->query("SELECT al.*, e.full_name, e.role, l.lab_name
                               FROM access_logs al
                               LEFT JOIN employees e ON al.emp_id = e.emp_id
                               LEFT JOIN laboratories l ON al.lab_id = l.lab_id
                               ORDER BY al.access_time DESC LIMIT 8");
    $recentLogs = $stmtRecent->fetchAll(PDO::FETCH_ASSOC);

    $chartDays = [];
    $chartGranted = [];
    $chartDenied = [];
    for ($i = 6; $i >= 0; $i--) {
        $d = date('Y-m-d', strtotime("-$i days"));
        $dayLabel = date('d/m', strtotime($d));
        $chartDays[] = $dayLabel;

        $stmtDay = $pdo->prepare("SELECT SUM(action = 'ENTRY_GRANTED'), SUM(action <> 'ENTRY_GRANTED') FROM access_logs WHERE DATE(access_time) = ?");
        $stmtDay->execute([$d]);
        [$gCount, $dCount] = $stmtDay->fetch(PDO::FETCH_NUM);
        $chartGranted[] = intval($gCount);
        $chartDenied[] = intval($dCount);
    }

} catch (Exception $e) {
    $totalEmployees = 0;
    $todayAccess = 0;
    $todayAlerts = 0;
    $totalIris = 0;
    $recentLogs = [];
    $chartDays = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
    $chartGranted = [0, 0, 0, 0, 0, 0, 0];
    $chartDenied = [0, 0, 0, 0, 0, 0, 0];
}

try {
    $metrics = iris_dashboard_metrics($pdo, 7);
    $lastReport = iris_latest_security_report($pdo);
} catch (Exception $e) {
    $metrics = ['denial_rate' => null, 'latency_avg_ms' => null, 'latency_p95_ms' => null, 'latency_samples' => 0,
                'total_scans' => 0, 'denied' => 0, 'spoofing' => 0, 'one_to_one' => 0, 'model_in_logs' => null, 'model_active' => null];
    $lastReport = null;
}
$na = fn($v, $suffix = '') => $v === null ? '—' : htmlspecialchars($v . $suffix);

include __DIR__ . '/includes/header.php';
include __DIR__ . '/includes/sidebar.php';
?>

<div class="main-wrapper">
    <?php include __DIR__ . '/includes/navbar.php'; ?>

    <div class="content-container">

        <div class="d-flex flex-wrap align-items-center justify-content-between gap-3 mb-4">
            <div>
                <h3 class="fw-bold mb-1">Trung Tâm Chỉ Huy An Ninh Sinh Trắc Học</h3>
                <p class="text-secondary small mb-0 font-mono">Giám sát ra/vào và phân tích trí tuệ nhân tạo theo thời gian thực</p>
            </div>
            <div class="d-flex gap-2">
                <a href="enroll.php" class="btn btn-cyber-primary">
                    <i class="fas fa-user-plus"></i> Đăng Ký Nhân Viên Mới
                </a>
                <a href="tracking.php" class="btn btn-cyber-secondary">
                    <i class="fas fa-microchip text-cyan"></i> Xem Luồng AI Pipeline
                </a>
                <a href="kiosk.php" target="_blank" class="btn btn-cyber-secondary">
                    <i class="fas fa-camera text-rose"></i> Kiosk Quét Cửa
                </a>
            </div>
        </div>

        <div class="row g-3 mb-4">
            <div class="col-sm-6 col-xl-3">
                <div class="glass-card kpi-card card-interactive">
                    <div class="d-flex align-items-center justify-content-between mb-3">
                        <span class="text-muted small fw-semibold text-uppercase font-mono">Tổng Nhân Sự</span>
                        <div class="kpi-icon-badge" style="background: rgba(6, 182, 212, 0.15); color: var(--neon-cyan);">
                            <i class="fas fa-users"></i>
                        </div>
                    </div>
                    <h2 class="fw-bold mb-1 text-dark"><?= number_format($totalEmployees) ?></h2>
                    <div class="small text-muted font-mono">
                        <i class="fas fa-id-badge text-cyan me-1"></i> <?= $totalIris ?> hồ sơ có mống mắt AI
                    </div>
                </div>
            </div>

            <div class="col-sm-6 col-xl-3">
                <div class="glass-card kpi-card card-interactive">
                    <div class="d-flex align-items-center justify-content-between mb-3">
                        <span class="text-muted small fw-semibold text-uppercase font-mono">Lượt Quét Hôm Nay</span>
                        <div class="kpi-icon-badge" style="background: rgba(16, 185, 129, 0.15); color: var(--neon-emerald);">
                            <i class="fas fa-eye"></i>
                        </div>
                    </div>
                    <h2 class="fw-bold mb-1 text-emerald"><?= number_format($todayAccess) ?></h2>
                    <div class="small text-muted font-mono">
                        <i class="fas fa-check-circle text-emerald me-1"></i> Tự động kiểm soát mở cửa
                    </div>
                </div>
            </div>

            <div class="col-sm-6 col-xl-3">
                <div class="glass-card kpi-card card-interactive">
                    <div class="d-flex align-items-center justify-content-between mb-3">
                        <span class="text-muted small fw-semibold text-uppercase font-mono">Cảnh Báo Từ Chối</span>
                        <div class="kpi-icon-badge" style="background: rgba(244, 63, 94, 0.15); color: var(--neon-rose);">
                            <i class="fas fa-shield-virus"></i>
                        </div>
                    </div>
                    <h2 class="fw-bold mb-1 <?= $todayAlerts > 0 ? 'text-rose' : 'text-dark' ?>"><?= number_format($todayAlerts) ?></h2>
                    <div class="small text-muted font-mono">
                        <i class="fas fa-triangle-exclamation text-rose me-1"></i> Tỷ lệ từ chối 7 ngày: <strong><?= $na($metrics['denial_rate'], '%') ?></strong>
                        (<?= (int)$metrics['denied'] ?>/<?= (int)$metrics['total_scans'] ?> lượt quét)
                    </div>
                </div>
            </div>

            <div class="col-sm-6 col-xl-3">
                <div class="glass-card kpi-card card-interactive">
                    <div class="d-flex align-items-center justify-content-between mb-3">
                        <span class="text-muted small fw-semibold text-uppercase font-mono">Độ Trễ AI P95 (7 ngày)</span>
                        <div class="kpi-icon-badge" style="background: rgba(37, 99, 235, 0.1); color: var(--color-primary);">
                            <i class="fas fa-server"></i>
                        </div>
                    </div>
                    <h2 class="fw-bold mb-1 text-primary font-mono" style="font-size: 1.7rem;"><?= $na($metrics['latency_p95_ms'], ' ms') ?></h2>
                    <div class="small text-muted font-mono">
                        TB <?= $na($metrics['latency_avg_ms'], ' ms') ?> • <?= (int)$metrics['latency_samples'] ?> mẫu đo<br>
                        Mô hình: <span title="Phiên bản ghi trong nhật ký / phiên bản đang kích hoạt"><?= $na($metrics['model_in_logs'] ?? $metrics['model_active']) ?></span>
                    </div>
                </div>
            </div>
        </div>

        <a href="demo_test.php" class="glass-card p-4 mb-4 d-flex align-items-center gap-3 text-decoration-none card-interactive">
            <i class="fas fa-images fs-3 text-primary"></i>
            <div class="flex-grow-1">
                <div class="fw-bold">Thử nhận dạng bằng ảnh mẫu</div>
                <div class="small text-muted">50 mẫu test từ bộ ảnh hồng ngoại, chọn ảnh thay cho quét camera, xem từng bước và điểm số.</div>
            </div>
            <i class="fas fa-arrow-right text-muted"></i>
        </a>

        <div class="glass-card p-4 mb-4" style="background: #ffffff; border-left: 4px solid var(--color-emerald);">
            <div class="d-flex flex-wrap align-items-center justify-content-between gap-3 mb-3">
                <div class="d-flex align-items-center gap-3">
                    <div class="rounded-circle d-flex align-items-center justify-content-center" style="width: 42px; height: 42px; background: rgba(5, 150, 105, 0.1); color: var(--color-emerald);">
                        <i class="fas fa-wand-magic-sparkles fs-5"></i>
                    </div>
                    <div>
                        <h5 class="fw-bold mb-0 text-dark">AI Security Report - Trợ Lý Phân Tích Nhật Ký</h5>
                        <p class="text-muted small mb-0 font-mono">Gemini (đầu ra JSON có cấu trúc) • tự chuyển sang phân tích theo luật khi Gemini lỗi</p>
                    </div>
                </div>
                <button class="btn btn-sm btn-cyber-primary" id="btnRunAudit" onclick="runAISecurityAudit()">
                    <i class="fas fa-bolt"></i> Khởi Chạy Phân Tích Bảo Mật Ngay
                </button>
            </div>

            <div id="aiAuditResult" class="p-3 rounded-3 small bg-light border">
                <?php if ($lastReport && is_array($lastReport['report'])): ?>
                    <div class="text-muted mb-2 font-mono">Báo cáo gần nhất #<?= (int)$lastReport['report_id'] ?> lúc <?= htmlspecialchars($lastReport['created_at']) ?> •
                        nguồn: <?= $lastReport['source'] === 'gemini' ? 'Gemini (' . htmlspecialchars((string)$lastReport['model']) . ')' : 'phân tích theo luật' ?> •
                        <?= (int)$lastReport['log_count'] ?> bản ghi</div>
                    <div class="fw-bold mb-1">Mức rủi ro: <?= htmlspecialchars($lastReport['report']['risk_level'] ?? '') ?></div>
                    <div class="mb-2"><?= htmlspecialchars($lastReport['report']['summary'] ?? '') ?></div>
                    <div class="fw-semibold">Phát hiện</div>
                    <ul class="mb-2"><?php foreach (($lastReport['report']['findings'] ?? []) as $f): ?><li><?= htmlspecialchars((string)$f) ?></li><?php endforeach; ?></ul>
                    <div class="fw-semibold">Khuyến nghị</div>
                    <ul class="mb-0"><?php foreach (($lastReport['report']['recommendations'] ?? []) as $f): ?><li><?= htmlspecialchars((string)$f) ?></li><?php endforeach; ?></ul>
                <?php else: ?>
                <div class="text-muted">
                    <i class="fas fa-circle-info text-primary me-1"></i>
                    Chưa có báo cáo. Nhấn <strong>"Khởi Chạy Phân Tích"</strong>: hệ thống gửi nhật ký 7 ngày đã ẩn danh (mã NV#, không họ tên, không ảnh) cho AI để lập báo cáo rủi ro.
                </div>
                <?php endif; ?>
            </div>
        </div>

        <div class="row g-4">

            <div class="col-lg-7">
                <div class="glass-card p-4 h-100">
                    <div class="d-flex align-items-center justify-content-between mb-4">
                        <div>
                            <h5 class="fw-bold mb-1">
                                <i class="fas fa-chart-area text-cyan me-2"></i> Lưu Lượng Quét Cửa 7 Ngày Qua
                            </h5>
                            <span class="text-muted small font-mono">Thống kê dữ liệu thực tế từ bảng access_logs</span>
                        </div>
                    </div>
                    <div style="height: 280px; position: relative;">
                        <canvas id="trafficChart"></canvas>
                    </div>
                </div>
            </div>

            <div class="col-lg-5">
                <div class="glass-card p-4 h-100">
                    <div class="d-flex align-items-center justify-content-between mb-3">
                        <h5 class="fw-bold mb-0">
                            <i class="fas fa-clock-rotate-left text-indigo me-2"></i> Lịch Sử Quét Gần Nhất
                        </h5>
                        <a href="tracking.php" class="small text-cyan text-decoration-none">Xem Chi Tiết AI <i class="fas fa-arrow-right"></i></a>
                    </div>

                    <div class="table-responsive">
                        <table class="table-cyber" style="border-spacing: 0 6px;">
                            <thead>
                                <tr>
                                    <th>Nhân Sự</th>
                                    <th>Kết Quả</th>
                                    <th>Thời Gian</th>
                                </tr>
                            </thead>
                            <tbody>
                                <?php if (empty($recentLogs)): ?>
                                    <tr><td colspan="3" class="text-center text-muted py-4">Chưa có dữ liệu quét cửa nào!</td></tr>
                                <?php else: ?>
                                    <?php foreach ($recentLogs as $log):
                                        $isSuccess = $log['action'] === 'ENTRY_GRANTED';
                                        $name = $log['full_name'] ?: 'Khách chưa rõ';
                                    ?>
                                        <tr>
                                            <td>
                                                <div class="fw-semibold text-dark small"><?= htmlspecialchars($name) ?></div>
                                                <div class="text-muted font-mono" style="font-size: 0.7rem;"><?= htmlspecialchars($log['lab_name'] ?? 'Lab 1') ?></div>
                                            </td>
                                            <td>
                                                <?php if ($isSuccess): ?>
                                                    <span class="badge bg-success bg-opacity-25 text-emerald border border-success border-opacity-25" style="font-size: 0.68rem;">
                                                        <i class="fas fa-unlock"></i> HỢP LỆ
                                                    </span>
                                                <?php else: ?>
                                                    <span class="badge bg-danger bg-opacity-25 text-rose border border-danger border-opacity-25" style="font-size: 0.68rem;">
                                                        <i class="fas fa-lock"></i> TỪ CHỐI
                                                    </span>
                                                <?php endif; ?>
                                            </td>
                                            <td class="font-mono text-muted small" style="font-size: 0.72rem;">
                                                <?= date('H:i:s d/m', strtotime($log['access_time'])) ?>
                                            </td>
                                        </tr>
                                    <?php endforeach; ?>
                                <?php endif; ?>
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>

        </div>

    </div>

<script>
    const ctx = document.getElementById('trafficChart').getContext('2d');

    const gradGranted = ctx.createLinearGradient(0, 0, 0, 280);
    gradGranted.addColorStop(0, 'rgba(16, 185, 129, 0.4)');
    gradGranted.addColorStop(1, 'rgba(16, 185, 129, 0.0)');

    const gradDenied = ctx.createLinearGradient(0, 0, 0, 280);
    gradDenied.addColorStop(0, 'rgba(244, 63, 94, 0.4)');
    gradDenied.addColorStop(1, 'rgba(244, 63, 94, 0.0)');

    new Chart(ctx, {
        type: 'line',
        data: {
            labels: <?= json_encode($chartDays) ?>,
            datasets: [
                {
                    label: 'Cấp quyền vào cửa (Granted)',
                    data: <?= json_encode($chartGranted) ?>,
                    borderColor: '#10b981',
                    backgroundColor: gradGranted,
                    borderWidth: 2.5,
                    fill: true,
                    tension: 0.35,
                    pointBackgroundColor: '#10b981',
                    pointRadius: 4
                },
                {
                    label: 'Từ chối / Cảnh báo (Denied)',
                    data: <?= json_encode($chartDenied) ?>,
                    borderColor: '#f43f5e',
                    backgroundColor: gradDenied,
                    borderWidth: 2,
                    borderDash: [5, 5],
                    fill: true,
                    tension: 0.35,
                    pointBackgroundColor: '#f43f5e',
                    pointRadius: 4
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    labels: {
                        color: '#475569',
                        font: { family: 'Inter', size: 12 }
                    }
                }
            },
            scales: {
                x: {
                    grid: { color: 'rgba(0, 0, 0, 0.05)' },
                    ticks: { color: '#64748b', font: { family: 'IBM Plex Mono', size: 11 } }
                },
                y: {
                    grid: { color: 'rgba(0, 0, 0, 0.05)' },
                    ticks: { color: '#64748b', font: { family: 'IBM Plex Mono', size: 11 }, precision: 0 }
                }
            }
        }
    });

    const CSRF_TOKEN = <?= json_encode($_SESSION['csrf_token']) ?>;

    function el(tag, text, cls) {
        const node = document.createElement(tag);
        if (text !== undefined && text !== null) node.textContent = text;
        if (cls) node.className = cls;
        return node;
    }

    function renderList(title, items) {
        const frag = document.createDocumentFragment();
        frag.appendChild(el('div', title, 'fw-semibold'));
        const ul = el('ul', null, 'mb-2');
        (items || []).forEach(t => ul.appendChild(el('li', String(t))));
        frag.appendChild(ul);
        return frag;
    }

    async function runAISecurityAudit() {
        const btn = document.getElementById('btnRunAudit');
        const resultDiv = document.getElementById('aiAuditResult');
        btn.disabled = true;
        btn.innerHTML = '<i class="fas fa-spinner fa-spin me-1"></i> Đang phân tích...';
        resultDiv.replaceChildren(el('div', 'Đang gửi nhật ký đã ẩn danh cho AI...', 'text-primary'));

        try {
            const body = new URLSearchParams({ csrf_token: CSRF_TOKEN, hours: '168' });
            const resp = await fetch('security_audit.php', { method: 'POST', body, credentials: 'same-origin' });
            const data = await resp.json().catch(() => ({}));
            if (!resp.ok || data.status !== 'success') {
                throw new Error(data.message || ('HTTP ' + resp.status));
            }
            const r = data.report;
            const source = data.source === 'gemini' ? ('Gemini (' + (data.model || '') + ')') : 'phân tích theo luật (Gemini không dùng được)';
            resultDiv.replaceChildren(
                el('div', 'Báo cáo #' + (data.report_id ?? '—') + ' • nguồn: ' + source + ' • ' + data.records
                    + ' bản ghi từ ' + data.window.from + ' đến ' + data.window.to, 'text-muted mb-2 font-mono'),
                el('div', 'Mức rủi ro: ' + r.risk_level, 'fw-bold mb-1'),
                el('div', r.summary, 'mb-2'),
                renderList('Phát hiện', r.findings),
                renderList('Khuyến nghị', r.recommendations)
            );
            if (data.warning) resultDiv.appendChild(el('div', 'Ghi chú: ' + data.warning, 'small text-warning'));
        } catch (e) {

            resultDiv.replaceChildren(el('div', 'Chưa lập được báo cáo: ' + e.message, 'text-danger'));
        } finally {
            btn.disabled = false;
            btn.innerHTML = '<i class="fas fa-bolt"></i> Khởi Chạy Phân Tích Bảo Mật Ngay';
        }
    }
</script>

<?php include __DIR__ . '/includes/footer.php'; ?>
