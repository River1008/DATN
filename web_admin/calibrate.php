<?php
require_once 'auth_guard.php';
require_admin();
require_once 'config.php';
$pageTitle = 'Hiệu chỉnh ngưỡng bằng webcam';
$currentPage = 'calibrate';
require_once 'includes/header.php';
require_once 'includes/sidebar.php';
$employees = $pdo->query("SELECT emp_id, full_name FROM employees WHERE status = 'ACTIVE' AND iris_enrolled = 1 ORDER BY emp_id")->fetchAll(PDO::FETCH_ASSOC);
?>
<div class="main-wrapper">
<?php include __DIR__ . '/includes/navbar.php'; ?>
<div class="content-container">
<h4 class="mb-1">Hiệu chỉnh ngưỡng bằng webcam</h4>
<p class="text-muted">Mỗi lần quét cho điểm của người đứng trước camera so với <b>mọi</b> nhân viên đã đăng ký: điểm với đúng người là
mẫu "người thật", điểm với những người còn lại là mẫu "người lạ". Từ đó chọn phương pháp và ngưỡng đúng với camera của bạn.</p>
<div class="alert alert-info small">Cần tối thiểu <b>3 nhân viên đã đăng ký</b> và mỗi người quét <b>≥ 10 lần</b>, thay đổi khoảng cách, góc đầu và ánh sáng
như khi dùng thật. Không lưu ảnh hay vector, chỉ lưu điểm số trong <code>.runtime/calibration.jsonl</code>. Lần quét hiệu chỉnh không mở cửa.</div>
<?php if (count($employees) < 2): ?>
    <div class="alert alert-warning">Mới có <?= count($employees) ?> nhân viên đã đăng ký mô hình hiện tại. Cần ít nhất 2 (khuyến nghị 3+) để có điểm người lạ.</div>
<?php endif; ?>
<div class="row g-4">
  <div class="col-lg-7">
    <div class="card border-0 shadow-sm"><div class="card-body">
      <div class="position-relative bg-dark rounded overflow-hidden" style="aspect-ratio:16/9">
        <video id="webcam" autoplay playsinline muted class="w-100 h-100" style="transform:scaleX(-1);object-fit:cover"
               data-eye-inspection="<?= htmlspecialchars(API_BASE_URL . '/inspect', ENT_QUOTES, 'UTF-8') ?>"></video>
        <div id="calStatus" class="position-absolute bottom-0 start-0 end-0 p-2 text-white small" style="background:rgba(15,23,42,.7)">Chờ camera...</div>
      </div>
      <div class="d-flex flex-wrap gap-2 mt-3 align-items-center">
        <select id="cameraSelect" class="form-select form-select-sm" style="max-width:260px"></select>
        <select id="standing" class="form-select form-select-sm" style="max-width:300px">
          <option value="">Ai đang đứng trước camera?</option>
          <?php foreach ($employees as $e): ?>
            <option value="<?= (int)$e['emp_id'] ?>">#<?= (int)$e['emp_id'] ?> · <?= htmlspecialchars($e['full_name']) ?></option>
          <?php endforeach; ?>
        </select>
        <button id="btnCal" class="btn btn-primary btn-sm">Quét hiệu chỉnh</button>
      </div>
    </div></div>
  </div>
  <div class="col-lg-5">
    <div class="card border-0 shadow-sm mb-3"><div class="card-body">
      <h6>Số lần đã quét theo người</h6>
      <div id="summary" class="small text-muted">Đang tải...</div>
    </div></div>
    <div class="card border-0 shadow-sm"><div class="card-body">
      <h6>Lần quét gần nhất</h6>
      <div id="last" class="small text-muted">Chưa có.</div>
    </div></div>
    <div class="alert alert-secondary small mt-3 mb-0">Đủ dữ liệu thì chạy trong thư mục dự án:<br>
      <code>python\python.exe ai_service\experiments\calibrate_webcam.py</code></div>
  </div>
</div>
</div></div>
<script src="assets/js/camera_picker.js?v=20261221"></script>
<script src="assets/js/active_liveness.js?v=20261213"></script>
<script>
const video = document.getElementById('webcam'), statusEl = document.getElementById('calStatus');
const btn = document.getElementById('btnCal'), standing = document.getElementById('standing');
const names = <?= json_encode(array_column($employees, 'full_name', 'emp_id'), JSON_UNESCAPED_UNICODE) ?>;
let stream = null, busy = false;
const say = t => { statusEl.textContent = t; };
async function initCamera(deviceId = null) {
    try {
        if (stream) stream.getTracks().forEach(t => t.stop());
        const opened = await IrisCamera.open(deviceId);
        stream = opened.stream; IrisCamera.fill(document.getElementById('cameraSelect'), opened.devices, opened.deviceId);
        video.srcObject = stream; await video.play(); say('Camera sẵn sàng. Chọn người đang đứng trước camera rồi bấm Quét hiệu chỉnh.');
    } catch (e) { say('Không mở được camera: ' + e.message); }
}
function renderSummary(c) {
    const keys = Object.keys(c || {});
    document.getElementById('summary').innerHTML = keys.length ? keys.map(k => {
        const id = k.replace('EMP', ''); const n = c[k];
        return `<div>${k} ${names[id] ? '· ' + names[id].replace(/</g, '&lt;') : ''}: <b>${n}</b> lần ${n >= 10 ? '✅' : '(cần ≥ 10)'}</div>`;
    }).join('') : 'Chưa có lần quét nào.';
}
async function loadSummary() {
    try { const r = await fetch('calibration_record.php?action=summary'); renderSummary((await r.json()).captures); } catch (_) {}
}
btn.addEventListener('click', async () => {
    if (busy) return;
    if (!standing.value) { say('Chọn người đang đứng trước camera trước.'); return; }
    busy = true; btn.disabled = true;
    const controller = new AbortController();
    try {
        const verified = await IrisLiveness.captureVerified(video, controller.signal, say);
        const fd = new FormData();
        fd.append('eye_image', verified.blob, 'cal.jpg');
        fd.append('liveness_proof', verified.proof);
        fd.append('standing_emp', standing.value);
        const data = await IrisLiveness.jsonRequest('calibration_record.php', { method: 'POST', body: fd }, 40000);
        renderSummary(data.captures);
        const lines = [];
        (data.frames || []).forEach((f, i) => Object.keys(f).forEach(emp => {
            const s = f[emp]; const own = ('EMP' + standing.value) === emp;
            lines.push(`khung ${i + 1} · ${emp}${own ? ' (đúng người)' : ''}: IrisCode ${s.iriscode ?? '-'} · CNN ${s.cnn ?? '-'} · quanh mắt ${s.periocular ?? '-'}`);
        }));
        document.getElementById('last').innerHTML = lines.length ? lines.map(l => `<div>${l}</div>`).join('') : 'Không thấy mắt trong khung nào.';
        say('Đã ghi lần quét hiệu chỉnh. Có thể quét tiếp (đổi khoảng cách/góc đầu).');
    } catch (e) { say(e.message || 'Quét hiệu chỉnh chưa hoàn tất.'); }
    finally { busy = false; btn.disabled = false; }
});
document.getElementById('cameraSelect').addEventListener('change', e => initCamera(e.target.value));
window.addEventListener('pagehide', () => { if (stream) stream.getTracks().forEach(t => t.stop()); });
initCamera(); loadSummary();
</script>
<?php require_once 'includes/footer.php'; ?>
