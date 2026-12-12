<?php
require_once 'auth_guard.php';
require_admin();
require_once 'config.php';
require_once 'includes/runtime_config.php';
require_once 'includes/ir_pad_samples.php';

if (empty($_SESSION['csrf_token'])) {
    $_SESSION['csrf_token'] = bin2hex(random_bytes(32));
}

if ($_SERVER['REQUEST_METHOD'] === 'POST' || ($_GET['action'] ?? '') === 'counts') {
    header('Content-Type: application/json; charset=utf-8');
    if ($_SERVER['REQUEST_METHOD'] === 'POST') {
        $token = $_POST['csrf_token'] ?? '';
        if (!is_string($token) || !hash_equals($_SESSION['csrf_token'], $token)) {
            http_response_code(403);
            echo json_encode(['status' => 'error', 'message' => 'Phiên làm việc không hợp lệ, tải lại trang.']);
            exit;
        }
        $label = is_string($_POST['label'] ?? null) ? $_POST['label'] : '';
        $file = $_FILES['frame'] ?? null;
        $bytes = ($file && ($file['error'] ?? 1) === UPLOAD_ERR_OK && is_uploaded_file($file['tmp_name']))
            ? (string)file_get_contents($file['tmp_name'], false, null, 0, IRIS_IR_PAD_MAX_BYTES + 1) : '';
        if (iris_ir_pad_save($label, $bytes) === null) {
            http_response_code(422);
            echo json_encode(['status' => 'error', 'message' => 'Khung không hợp lệ (nhãn lạ, không phải JPEG hoặc quá lớn).']);
            exit;
        }
    }
    echo json_encode(['status' => 'success', 'counts' => iris_ir_pad_counts()]);
    exit;
}

$pageTitle = 'Thu mẫu chống giả IR';
$currentPage = 'ir_collect';
require_once 'includes/header.php';
require_once 'includes/sidebar.php';
$labels = IRIS_IR_PAD_LABELS;
?>
<div class="main-wrapper">
<?php include __DIR__ . '/includes/navbar.php'; ?>
<div class="content-container">
<h4 class="mb-1">Thu mẫu chống giả mạo bằng camera hồng ngoại</h4>
<p class="text-muted">Thu khung IR có nhãn để hiệu chuẩn lớp chống giả IR và báo cáo APCER/BPCER (ISO/IEC 30107-3). Chọn nhãn, đưa <b>người thật</b>
hoặc <b>vật tấn công</b> (ảnh in, điện thoại, laptop) trước camera, bấm thu. Mỗi lần bấm lưu một loạt khung.</p>
<div class="alert alert-info small">Cần tối thiểu <b>30 ảnh người thật</b> và <b>20 ảnh cho mỗi loại tấn công</b> thì ngưỡng mới có hiệu lực; nên thu nhiều hơn,
đổi khoảng cách, góc đầu và ánh sáng. Ảnh nằm trong <code>.runtime/ir_pad</code> (không công khai, không gắn danh tính). Chạy
<code>CAM_IR.bat</code> trước khi thu.</div>
<div class="row g-4">
  <div class="col-lg-7">
    <div class="card border-0 shadow-sm"><div class="card-body">
      <div class="position-relative bg-dark rounded overflow-hidden" style="aspect-ratio:4/3">
        <video id="webcam" autoplay playsinline muted class="w-100 h-100" style="object-fit:contain"></video>
        <div id="st" class="position-absolute bottom-0 start-0 end-0 p-2 text-white small" style="background:rgba(15,23,42,.7)">Chờ camera...</div>
      </div>
      <div class="d-flex flex-wrap gap-2 mt-3 align-items-center">
        <select id="cameraSelect" class="form-select form-select-sm" style="max-width:280px"></select>
        <select id="label" class="form-select form-select-sm" style="max-width:300px">
          <?php foreach ($labels as $key => $text): ?><option value="<?= htmlspecialchars($key) ?>"><?= htmlspecialchars($text) ?></option><?php endforeach; ?>
        </select>
        <button id="btn" class="btn btn-primary btn-sm">Thu 5 khung</button>
      </div>
    </div></div>
  </div>
  <div class="col-lg-5">
    <div class="card border-0 shadow-sm"><div class="card-body">
      <h6>Số mẫu đã thu</h6><div id="counts" class="small text-muted">Đang tải...</div>
    </div></div>
    <div class="alert alert-secondary small mt-3 mb-0">Đủ mẫu thì chạy trong thư mục dự án:<br>
      <code>python\python.exe ai_service\experiments\ir_pad_calibrate.py --data .runtime\ir_pad --out results\ir_pad --write</code></div>
  </div>
</div>
</div></div>
<script src="assets/js/camera_picker.js?v=20261221"></script>
<script>
const CSRF = <?= json_encode($_SESSION['csrf_token']) ?>;
const NEED = {bona_fide: 30};
const labels = <?= json_encode($labels, JSON_UNESCAPED_UNICODE) ?>;
const video = document.getElementById('webcam'), st = document.getElementById('st'), btn = document.getElementById('btn');
let stream = null, busy = false;
const say = t => { st.textContent = t; };
function renderCounts(c) {
    document.getElementById('counts').innerHTML = Object.keys(labels).map(k => {
        const n = (c && c[k]) || 0, need = NEED[k] || 20;
        return `<div>${labels[k]}: <b>${n}</b> ${n >= need ? '✅' : '(cần ≥ ' + need + ')'}</div>`;
    }).join('');
}
async function loadCounts() { try { renderCounts((await (await fetch('ir_collect.php?action=counts')).json()).counts); } catch (_) {} }
async function initCamera(id = null) {
    try {
        if (stream) stream.getTracks().forEach(t => t.stop());
        const o = await IrisCamera.open(id);
        stream = o.stream; IrisCamera.fill(document.getElementById('cameraSelect'), o.devices, o.deviceId);
        video.srcObject = stream; await video.play();
        const ir = o.deviceId === IrisCamera.BRIDGE_ID;
        say(ir ? 'Đang dùng camera IR qua cầu nối. Chọn nhãn rồi bấm Thu.' : 'CẢNH BÁO: không phải camera IR (hãy chạy CAM_IR.bat rồi tải lại trang). Ảnh thu sẽ không dùng được để hiệu chuẩn IR.');
    } catch (e) { say('Không mở được camera: ' + e.message); }
}
const canvas = document.createElement('canvas');
function grab() {
    canvas.width = video.videoWidth; canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);
    return new Promise(r => canvas.toBlob(r, 'image/jpeg', 0.92));
}
btn.addEventListener('click', async () => {
    if (busy || !video.videoWidth) return;
    busy = true; btn.disabled = true;
    const label = document.getElementById('label').value; let ok = 0;
    try {
        for (let i = 0; i < 5; i++) {
            const fd = new FormData();
            fd.append('csrf_token', CSRF); fd.append('label', label); fd.append('frame', await grab(), 'f.jpg');
            const r = await fetch('ir_collect.php', {method: 'POST', body: fd});
            const d = await r.json();
            if (!r.ok) throw new Error(d.message || 'Lưu thất bại');
            ok++; renderCounts(d.counts); say(`Đã lưu ${ok}/5 khung`);
            await new Promise(r => setTimeout(r, 350));
        }
        say('Đã thu xong 5 khung. Đổi góc/khoảng cách rồi thu tiếp.');
    } catch (e) { say(e.message); }
    finally { busy = false; btn.disabled = false; }
});
document.getElementById('cameraSelect').addEventListener('change', e => initCamera(e.target.value));
window.addEventListener('pagehide', () => { if (stream) stream.getTracks().forEach(t => t.stop()); });
initCamera(); loadCounts();
</script>
<?php require_once 'includes/footer.php'; ?>
