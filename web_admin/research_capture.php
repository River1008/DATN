<?php
require_once __DIR__ . '/auth_guard.php';
require_admin();
require_once __DIR__ . '/config.php';
require_once __DIR__ . '/includes/research.php';

if (empty($_SESSION['csrf_token'])) {
    $_SESSION['csrf_token'] = bin2hex(random_bytes(32));
}
$csrfOk = fn() => is_string($_POST['csrf_token'] ?? null) && hash_equals($_SESSION['csrf_token'], $_POST['csrf_token']);

$tablesReady = true;
try {
    $pdo->query('SELECT 1 FROM research_subjects LIMIT 1');
} catch (PDOException $e) {
    $tablesReady = false;
}

if ($_SERVER['REQUEST_METHOD'] === 'POST' && ($_POST['action'] ?? '') === 'upload') {
    header('Content-Type: application/json; charset=utf-8');
    $fail = function (int $code, string $msg) {
        http_response_code($code);
        echo json_encode(['status' => 'error', 'message' => $msg], JSON_UNESCAPED_UNICODE);
        exit;
    };
    if (!$csrfOk()) $fail(403, 'Phiên làm việc không hợp lệ, tải lại trang.');
    if (!$tablesReady) $fail(503, 'CSDL chưa chạy migration v4.');
    $subject = $_POST['subject_id'] ?? '';
    $eye = $_POST['eye'] ?? '';
    $session = (int)($_POST['session'] ?? 0);
    $stmt = $pdo->prepare('SELECT retention_until FROM research_subjects WHERE subject_id = ?');
    $stmt->execute([is_string($subject) ? $subject : '']);
    $until = $stmt->fetchColumn();
    if (!$until) $fail(404, 'Người tham gia chưa được đăng ký đồng ý.');
    if ($until < date('Y-m-d')) $fail(410, 'Đã hết thời hạn lưu: không thu thêm, hãy chạy công cụ xóa dữ liệu.');
    $count = $pdo->prepare('SELECT COUNT(*) FROM research_captures WHERE subject_id = ? AND eye_side = ? AND session = ?');
    $count->execute([$subject, $eye, $session]);
    $index = (int)$count->fetchColumn() + 1;
    $rel = iris_research_relpath($subject, $eye, $session, $index);
    if ($rel === null) $fail(400, $index > IRIS_RESEARCH_IMAGES_PER_SESSION
        ? 'Phiên này đã đủ ' . IRIS_RESEARCH_IMAGES_PER_SESSION . ' ảnh.' : 'Tham số mắt/phiên không hợp lệ.');
    $file = $_FILES['file'] ?? null;
    if (!$file || $file['error'] !== UPLOAD_ERR_OK || $file['size'] > 10 * 1024 * 1024 || !is_uploaded_file($file['tmp_name'])) {
        $fail(400, 'Không nhận được ảnh hoặc ảnh quá lớn.');
    }
    $info = @getimagesize($file['tmp_name']);
    if (!$info || $info[2] !== IMAGETYPE_JPEG) $fail(400, 'Ảnh phải là JPEG.');

    $quality = null;
    $qualityMsg = 'Dịch vụ AI không chạy: chưa đánh giá chất lượng.';
    if (function_exists('curl_init')) {
        $ch = curl_init(API_BASE_URL . '/inspect');
        curl_setopt_array($ch, [CURLOPT_POST => true, CURLOPT_RETURNTRANSFER => true, CURLOPT_CONNECTTIMEOUT => 2,
            CURLOPT_TIMEOUT => 8, CURLOPT_POSTFIELDS => ['mode' => 'enroll',
            'file' => new CURLFile($file['tmp_name'], 'image/jpeg', 'capture.jpg')]]);
        $body = curl_exec($ch);
        curl_close($ch);
        $resp = $body ? json_decode($body, true) : null;
        if (is_array($resp) && array_key_exists('capture_ready', $resp)) {
            $quality = $resp['capture_ready'] ? 1 : 0;
            $qualityMsg = (string)($resp['message'] ?? ($quality ? 'Đạt' : 'Không đạt'));
        }
    }
    $path = iris_research_root() . '/' . $rel;
    if (!is_dir(dirname($path)) && !mkdir(dirname($path), 0700, true)) $fail(500, 'Không tạo được thư mục lưu.');
    if (!move_uploaded_file($file['tmp_name'], $path)) $fail(500, 'Không lưu được ảnh.');
    $capture = ['subject_id' => $subject, 'eye_side' => $eye, 'session' => $session, 'image_index' => $index,
                'quality_ok' => $quality, 'quality_message' => $qualityMsg];
    $meta = iris_research_metadata($capture, $_POST + ['resolution' => $info[0] . 'x' . $info[1]]);
    file_put_contents(substr($path, 0, -4) . '.json', json_encode($meta, JSON_PRETTY_PRINT | JSON_UNESCAPED_UNICODE));
    $pdo->prepare('INSERT INTO research_captures (subject_id, eye_side, session, image_index, file_path, device, resolution, quality_ok)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)')
        ->execute([$subject, $eye, $session, $index, $rel, $meta['device'] ?? null, $meta['resolution'] ?? null, $quality]);
    echo json_encode(['status' => 'success', 'index' => $index, 'quality_ok' => $quality, 'message' => $qualityMsg,
                      'progress' => iris_research_progress($pdo, $subject)], JSON_UNESCAPED_UNICODE);
    exit;
}

$message = null;
$messageType = 'success';
if ($_SERVER['REQUEST_METHOD'] === 'POST' && $tablesReady) {
    if (!$csrfOk()) {
        [$message, $messageType] = ['Phiên làm việc không hợp lệ, tải lại trang.', 'danger'];
    } elseif (($_POST['action'] ?? '') === 'add_subject') {
        $errors = iris_research_validate_subject($_POST);
        if ($errors) {
            [$message, $messageType] = [implode(' ', $errors), 'danger'];
        } else {
            try {
                $pdo->prepare('INSERT INTO research_subjects (subject_id, split, age_confirmed_18, consent_at, consent_version, retention_until)
                               VALUES (?, ?, 1, NOW(), ?, ?)')
                    ->execute([$_POST['subject_id'], $_POST['split'], IRIS_RESEARCH_CONSENT_VERSION, $_POST['retention_until']]);
                $message = 'Đã ghi nhận đồng ý của ' . $_POST['subject_id'] . '.';
            } catch (PDOException $e) {
                [$message, $messageType] = ['Mã ' . $_POST['subject_id'] . ' đã tồn tại.', 'danger'];
            }
        }
    } elseif (($_POST['action'] ?? '') === 'withdraw') {
        $n = iris_research_purge($pdo, (string)($_POST['subject_id'] ?? ''));
        $message = $n ? 'Đã xóa toàn bộ ảnh và bản ghi của ' . $_POST['subject_id'] . ' (rút lại đồng ý).' : 'Không tìm thấy người tham gia.';
        $messageType = $n ? 'success' : 'danger';
    }
}

$subjects = [];
if ($tablesReady) {
    $subjects = $pdo->query('SELECT subject_id, split, consent_at, retention_until FROM research_subjects ORDER BY subject_id')
                    ->fetchAll(PDO::FETCH_ASSOC);
    foreach ($subjects as &$s) {
        $s['progress'] = iris_research_progress($pdo, $s['subject_id']);
    }
    unset($s);
}
$defaultRetention = date('Y-m-d', strtotime('+180 days'));

$pageTitle = 'Thu dữ liệu mobile scenario';
$currentPage = 'research';
include __DIR__ . '/includes/header.php';
include __DIR__ . '/includes/sidebar.php';
?>
<div class="main-wrapper">
    <?php include __DIR__ . '/includes/navbar.php'; ?>
    <div class="content-container">
        <h3 class="fw-bold mb-1">Thu bộ dữ liệu mobile scenario (nghiên cứu)</h3>
        <p class="text-secondary small mb-3">20 người ≥ 18 tuổi • 2 mắt • phiên 1 (enrollment/calibration) và phiên 2 (probe), mỗi phiên 5 ảnh/mắt •
            ảnh lưu tại <code>data/scenario/&lt;mã&gt;/&lt;L|R&gt;/session&lt;1|2&gt;/</code>, tách khỏi dữ liệu vận hành, không đưa lên web.</p>

        <?php if (!$tablesReady): ?>
            <div class="alert alert-warning">CSDL chưa có bảng research_subjects. Chạy <code>database/migration_v4_outline.sql</code> (bộ cài tự chạy).</div>
        <?php endif; ?>
        <?php if ($message): ?>
            <div class="alert alert-<?= $messageType ?>"><?= htmlspecialchars($message) ?></div>
        <?php endif; ?>

        <div class="row g-4">
            <div class="col-lg-5">
                <div class="glass-card p-4 mb-4">
                    <h5 class="fw-bold">1. Đồng ý tham gia</h5>
                    <div class="small border rounded p-2 mb-3 bg-light">
                        <strong>Thông báo cho người tham gia (<?= IRIS_RESEARCH_CONSENT_VERSION ?>):</strong>
                        ảnh vùng mắt chụp bằng camera điện thoại chỉ dùng để đánh giá độ chính xác của đồ án tốt nghiệp
                        (ngưỡng, Quality Gate, FAR/FRR). Không ghi họ tên; chỉ dùng mã ẩn danh. Ảnh lưu trên máy thực nghiệm,
                        không công bố, chỉ quản trị viên truy cập, và bị xóa khi hết hạn lưu hoặc khi bạn rút lại đồng ý.
                        Chỉ nhận người từ đủ 18 tuổi.
                    </div>
                    <form method="post">
                        <input type="hidden" name="action" value="add_subject">
                        <input type="hidden" name="csrf_token" value="<?= htmlspecialchars($_SESSION['csrf_token']) ?>">
                        <div class="row g-2">
                            <div class="col-6"><label class="form-label small">Mã ẩn danh</label>
                                <input name="subject_id" class="form-control" pattern="S\d{2}" placeholder="S01" required></div>
                            <div class="col-6"><label class="form-label small">Nhóm</label>
                                <select name="split" class="form-select"><option value="calibration">calibration (5 người)</option><option value="test" selected>test (15 người)</option></select></div>
                            <div class="col-12"><label class="form-label small">Hết hạn lưu (xóa sau ngày này)</label>
                                <input type="date" name="retention_until" class="form-control" value="<?= $defaultRetention ?>" required></div>
                        </div>
                        <div class="form-check mt-2"><input class="form-check-input" type="checkbox" name="age_confirmed_18" value="1" id="age18" required>
                            <label class="form-check-label small" for="age18">Người tham gia đã xác nhận từ đủ 18 tuổi</label></div>
                        <div class="form-check"><input class="form-check-input" type="checkbox" name="consent" value="1" id="consent" required>
                            <label class="form-check-label small" for="consent">Người tham gia đã đọc thông báo trên và đồng ý</label></div>
                        <button class="btn btn-cyber-primary mt-3" <?= $tablesReady ? '' : 'disabled' ?>>Ghi nhận đồng ý</button>
                    </form>
                </div>

                <div class="glass-card p-4">
                    <h5 class="fw-bold">Tiến độ (ảnh đạt Quality Gate / đã chụp)</h5>
                    <table class="table table-sm small align-middle">
                        <thead><tr><th>Mã</th><th>Nhóm</th><th>L-P1</th><th>L-P2</th><th>R-P1</th><th>R-P2</th><th>Hạn lưu</th><th></th></tr></thead>
                        <tbody>
                        <?php foreach ($subjects as $s): ?>
                            <tr>
                                <td class="font-mono"><?= htmlspecialchars($s['subject_id']) ?></td>
                                <td><?= htmlspecialchars($s['split']) ?></td>
                                <?php foreach (['L', 'R'] as $e) foreach ([1, 2] as $p): $g = $s['progress'][$e][$p]; ?>
                                    <td class="<?= $g['total'] >= IRIS_RESEARCH_IMAGES_PER_SESSION ? 'text-success fw-bold' : '' ?>"><?= $g['ok'] ?>/<?= $g['total'] ?></td>
                                <?php endforeach; ?>
                                <td><?= htmlspecialchars($s['retention_until']) ?></td>
                                <td><form method="post" onsubmit="return confirm('Xóa vĩnh viễn toàn bộ ảnh của <?= htmlspecialchars($s['subject_id']) ?>?')">
                                    <input type="hidden" name="action" value="withdraw">
                                    <input type="hidden" name="csrf_token" value="<?= htmlspecialchars($_SESSION['csrf_token']) ?>">
                                    <input type="hidden" name="subject_id" value="<?= htmlspecialchars($s['subject_id']) ?>">
                                    <button class="btn btn-sm btn-outline-danger" title="Rút đồng ý: xóa dữ liệu">Xóa</button></form></td>
                            </tr>
                        <?php endforeach; ?>
                        <?php if (!$subjects): ?><tr><td colspan="8" class="text-muted">Chưa có người tham gia.</td></tr><?php endif; ?>
                        </tbody>
                    </table>
                </div>
            </div>

            <div class="col-lg-7">
                <div class="glass-card p-4">
                    <h5 class="fw-bold">2. Chụp ảnh</h5>
                    <div class="row g-2 mb-2">
                        <div class="col-4"><label class="form-label small">Người tham gia</label>
                            <select id="subject" class="form-select"><?php foreach ($subjects as $s): ?><option><?= htmlspecialchars($s['subject_id']) ?></option><?php endforeach; ?></select></div>
                        <div class="col-2"><label class="form-label small">Mắt</label>
                            <select id="eye" class="form-select"><option value="L">Trái</option><option value="R">Phải</option></select></div>
                        <div class="col-3"><label class="form-label small">Phiên</label>
                            <select id="session" class="form-select"><option value="1">1 - enrollment</option><option value="2">2 - probe</option></select></div>
                        <div class="col-3"><label class="form-label small" for="facing">Camera</label>
                            <select id="facing" class="form-select"><option value="">Tự chọn (webcam máy)</option></select></div>
                    </div>
                    <p class="small text-secondary mb-2">Khoảng cách 25-40 cm, trong nhà, không dùng đèn NIR; phiên 2 thu ở thời điểm khác phiên 1.</p>
                    <video id="video" autoplay playsinline muted class="w-100 rounded bg-dark" style="max-height: 360px;"></video>
                    <canvas id="canvas" class="d-none"></canvas>
                    <div class="d-flex gap-2 mt-2">
                        <button class="btn btn-outline-secondary" id="btnStart">Bật camera</button>
                        <button class="btn btn-cyber-primary" id="btnShot" disabled>Chụp &amp; lưu</button>
                    </div>
                    <div id="status" class="small mt-2" aria-live="polite"></div>
                </div>
            </div>
        </div>
    </div>
</div>
<script src="assets/js/camera_picker.js?v=20261221"></script>
<script>
(function () {
    const CSRF = <?= json_encode($_SESSION['csrf_token']) ?>;
    const video = document.getElementById('video');
    const canvas = document.getElementById('canvas');
    const status = document.getElementById('status');
    const btnShot = document.getElementById('btnShot');
    let stream = null;

    function say(text, cls) { status.className = 'small mt-2 ' + (cls || ''); status.textContent = text; }

    async function startCam() {
        if (stream) stream.getTracks().forEach(t => t.stop());
        try {
            const sel = document.getElementById('facing');
            const opened = await IrisCamera.open(sel.value || null, { width: { ideal: 1920 }, height: { ideal: 1080 } });
            stream = opened.stream;
            IrisCamera.fill(sel, opened.devices, opened.deviceId);
            video.srcObject = stream;
            btnShot.disabled = false;
            say('Camera sẵn sàng.');
        } catch (e) {
            say('Không mở được camera: ' + e.message, 'text-danger');
        }
    }
    document.getElementById('btnStart').addEventListener('click', startCam);
    document.getElementById('facing').addEventListener('change', () => { if (stream) startCam(); });

    btnShot.addEventListener('click', async () => {
        if (!video.videoWidth) return;
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        canvas.getContext('2d').drawImage(video, 0, 0);
        const blob = await new Promise(r => canvas.toBlob(r, 'image/jpeg', 0.95));
        const form = new FormData();
        form.append('action', 'upload');
        form.append('csrf_token', CSRF);
        form.append('subject_id', document.getElementById('subject').value);
        form.append('eye', document.getElementById('eye').value);
        form.append('session', document.getElementById('session').value);
        const camSel = document.getElementById('facing');
        form.append('facing_mode', camSel.selectedOptions[0] ? camSel.selectedOptions[0].text.slice(0, 20) : '');
        form.append('device', navigator.userAgent);
        form.append('file', blob, 'capture.jpg');
        btnShot.disabled = true;
        say('Đang lưu và kiểm tra chất lượng...');
        try {
            const resp = await fetch('research_capture.php', { method: 'POST', body: form, credentials: 'same-origin' });
            const data = await resp.json();
            if (!resp.ok || data.status !== 'success') throw new Error(data.message || ('HTTP ' + resp.status));
            const q = data.quality_ok === 1 ? 'ĐẠT Quality Gate' : (data.quality_ok === 0 ? 'KHÔNG đạt Quality Gate' : 'chưa đánh giá');
            say('Đã lưu ảnh ' + data.index + '/5: ' + q + '. ' + data.message, data.quality_ok === 1 ? 'text-success' : 'text-warning');
        } catch (e) {
            say('Lỗi: ' + e.message, 'text-danger');
        } finally {
            btnShot.disabled = false;
        }
    });
})();
</script>
<?php include __DIR__ . '/includes/footer.php'; ?>
