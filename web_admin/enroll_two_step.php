<?php
require_once 'auth_guard.php';
require_admin();
require_once 'config.php';
$emp_id = (int)($_GET['emp_id'] ?? 0);
$stmt = $pdo->prepare('SELECT full_name FROM employees WHERE emp_id = ?');
$stmt->execute([$emp_id]);
$name = $stmt->fetchColumn();
require_once 'includes/header.php';
?>
<div class="container-fluid mt-4"><div class="row"><div class="col-lg-8 mx-auto"><div class="card border-0 shadow-glow"><div class="card-body p-4">
<h4 class="mb-1">Đăng Ký Khuôn Mặt + Mống Mắt</h4>
<p class="text-muted mb-3"><?= $name === false ? 'Không tìm thấy nhân viên.' : htmlspecialchars("EMP$emp_id · $name") ?></p>
<ol class="small text-muted">
  <li>Đối chiếu đúng người (thẻ nhân viên, CCCD) trước khi chụp.</li>
  <li>Bước 1: camera màu, nhìn thẳng. Bước 2: camera hồng ngoại sát mắt (khoảng 10 cm), chụp mỗi mắt 3 lần.</li>
</ol>
<video id="video" autoplay playsinline muted style="width:100%;max-width:640px;border-radius:12px;background:#000;display:block;margin:0 auto"></video>
<div id="status" class="alert alert-secondary mt-3" role="status">Sẵn sàng.</div>
<div class="d-flex gap-2 justify-content-center flex-wrap">
  <button class="btn btn-primary" id="go" <?= $name === false ? 'disabled' : '' ?>>Bắt đầu</button>
  <button class="btn btn-outline-secondary" id="skip" hidden>Bỏ qua mắt này</button>
  <a class="btn btn-outline-secondary" href="employees.php">Thoát</a>
</div>
</div></div></div></div></div>
<script src="assets/js/camera_picker.js?v=20261222"></script>
<script>
const AI = <?= json_encode(API_BASE_URL) ?>, EMP = <?= json_encode($emp_id) ?>;
const video = document.getElementById('video'), go = document.getElementById('go'), skip = document.getElementById('skip');
const sleep = ms => new Promise(r => setTimeout(r, ms));
const say = (text, kind = 'secondary') => { const s = document.getElementById('status'); s.className = 'alert mt-3 alert-' + kind; s.textContent = text; };
IrisCamera.preferRgb = true;
let skipped = false;
skip.onclick = () => { skipped = true; };

async function show(id) {
    if (video.srcObject) video.srcObject.getTracks().forEach(t => t.stop());
    video.srcObject = null;
    video.srcObject = (await IrisCamera.open(id)).stream;
    await video.play().catch(() => {});
    for (let i = 0; i < 50 && !video.videoWidth; i++) await sleep(100);
}
async function post(path, extra = {}) {
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth; canvas.height = video.videoHeight;
    canvas.getContext('2d').drawImage(video, 0, 0);
    const blob = await new Promise(r => canvas.toBlob(r, 'image/jpeg', .95));
    const body = new FormData(); body.append('file', blob, 'frame.jpg');
    Object.entries(extra).forEach(([key, value]) => body.append(key, value));
    const response = await fetch(AI + path, {method: 'POST', body});
    if (!response.ok) throw new Error('AI lỗi HTTP ' + response.status);
    return response.json();
}
async function captureFace() {
    await show(null);
    say('Bước 1: nhìn thẳng vào camera màu, đủ sáng, không đeo khẩu trang.', 'info');
    await sleep(1500);
    const vectors = [], deadline = Date.now() + 30000;
    while (vectors.length < 3 && Date.now() < deadline) {
        const r = await post('/face/enroll');
        if (r.success) { vectors.push(r.face_vector); say(`Khuôn mặt ${vectors.length}/3`, 'success'); await sleep(500); }
        else { say(r.message, 'warning'); await sleep(300); }
    }
    if (vectors.length < 3) throw new Error('Chưa chụp được khuôn mặt.');
    const mean = vectors[0].map((_, i) => (vectors[0][i] + vectors[1][i] + vectors[2][i]) / 3);
    const norm = Math.hypot(...mean);
    return mean.map(v => v / norm);
}

async function captureEye(eye, other) {
    let kept = [], mismatches = 0;
    skipped = false; skip.hidden = false;
    try {
        while (kept.length < 3 && !skipped) {
            say(`${eye}: đã có ${kept.length}/3 mẫu. Đưa camera sát mắt, mở to.`, 'info');
            await sleep(1500);
            let last = 'Chưa thấy mắt.';
            const deadline = Date.now() + 25000;
            while (!skipped && Date.now() < deadline) {
                const r = await post('/iris/enroll', {same: JSON.stringify(kept.map(t => t.iriscode_vector)),
                                                      other: JSON.stringify(other.map(t => t.iriscode_vector))});
                if (!r.success) { last = r.message; say(`${eye} ${kept.length + 1}/3: ${last}`, 'warning'); await sleep(250); continue; }
                if (r.other_eye !== null && r.other_eye >= r.match_min) {
                    say(`Đây giống mắt đã chụp rồi. Hãy đưa sang ${eye}.`, 'warning'); await sleep(1200); continue;
                }
                if (r.same_eye !== null && r.same_eye < r.match_min) {
                    say(`${eye}: ảnh chưa khớp với mẫu trước (${r.same_eye.toFixed(2)}). Giữ yên, mở to hơn.`, 'warning');

                    if (++mismatches >= (kept.length < 2 ? 5 : 10)) { kept = []; mismatches = 0; say(`${eye}: chụp lại từ đầu cho rõ hơn.`, 'warning'); await sleep(1500); break; }
                    await sleep(500); continue;
                }
                kept.push(r); mismatches = 0;
                say(`${eye}: được mẫu ${kept.length}/3.`, 'success');
                await sleep(600);
                break;
            }
        }
        return skipped ? [] : kept;
    } finally { skip.hidden = true; }
}
go.onclick = async () => {
    go.disabled = true;
    try {
        const face = await captureFace();
        say('Bước 2: chuyển sang camera hồng ngoại. Đưa camera sát MẮT TRÁI.', 'info');
        await show(IrisCamera.BRIDGE_ID);
        await sleep(2500);
        const left = await captureEye('MẮT TRÁI', []);
        say('Chuyển sang MẮT PHẢI.', 'info');
        await sleep(2000);
        const right = await captureEye('MẮT PHẢI', left);
        const templates = [...left, ...right].map((r, i) => ({...r, face_vector: face, status: 'ACTIVE', template_index: i + 1}));
        if (templates.length < 3) throw new Error('Cần đủ 3 mẫu của ít nhất một mắt.');
        say('Đang lưu (mã hoá)...');
        const res = await fetch('enrollment_handler.php', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({emp_id: EMP, templates})});
        const d = await res.json();
        if (!d.success) throw new Error(d.error || 'Không lưu được.');
        const missing = !left.length ? 'MẮT TRÁI' : !right.length ? 'MẮT PHẢI' : '';
        say(`Xong: đã lưu khuôn mặt, mắt trái ${left.length}/3, mắt phải ${right.length}/3.`
            + (missing ? ` ${missing} chưa đăng ký nên khi quét sẽ bị từ chối.` : ''), missing ? 'warning' : 'success');
    } catch (e) {
        say(e.message + (/hồng ngoại|IR/i.test(e.message) ? '' : ' Bấm Bắt đầu để làm lại.'), 'danger');
        go.disabled = false;
    } finally {
        if (video.srcObject) video.srcObject.getTracks().forEach(t => t.stop());
        video.srcObject = null;
    }
};
window.addEventListener('pagehide', () => { if (video.srcObject) video.srcObject.getTracks().forEach(t => t.stop()); });
</script>
<?php require_once 'includes/footer.php'; ?>
