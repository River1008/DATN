<?php
require_once __DIR__ . '/auth_guard.php';
require_admin();
require_once __DIR__ . '/config.php';

$pageTitle = "Thử Nhận Dạng Bằng Ảnh Mẫu";
$currentPage = "demo_test";

include __DIR__ . '/includes/header.php';
include __DIR__ . '/includes/sidebar.php';
?>

<div class="main-wrapper">
    <?php include __DIR__ . '/includes/navbar.php'; ?>

    <div class="content-container">
        <div class="mb-3">
            <h3 class="fw-bold mb-1">Thử Nhận Dạng Bằng Ảnh Mẫu</h3>
            <p class="text-secondary small mb-0">50 "Mẫu test", mỗi mẫu hai mắt. Xử lý và quy tắc so khớp giống hệ thống đang chạy.</p>
        </div>
        <div class="alert alert-warning small">
            <i class="fas fa-circle-info me-1"></i>
            Chế độ minh họa: ảnh hồng ngoại lấy từ bộ dữ liệu <b>CUST-Iris</b> (những người mô hình không học),
            <b>không phải ảnh quét từ camera</b>. Không có bước kiểm tra chớp mắt, không mở cửa, không ghi nhật ký.
            Ảnh để thử không nằm trong ảnh đã đăng ký.
            <div id="totals" class="mt-1 fw-semibold"></div>
        </div>
        <div id="error" class="alert alert-danger d-none"></div>

        <div class="glass-card p-4 mb-3">
            <h5 class="fw-bold">1. Nhập mã nhân viên</h5>
            <div class="d-flex flex-wrap gap-2 align-items-center">
                <input id="code" class="form-control" style="max-width: 220px" inputmode="numeric" autocomplete="off" placeholder="900001 – 900050">
                <button id="checkCode" class="btn btn-cyber-primary" type="button">Xác nhận mã</button>
                <span id="who" class="small"></span>
            </div>
            <div class="small text-muted mt-2">Mẫu test 1 có mã 900001, … Mẫu test 50 có mã 900050.</div>
            <div id="methodPicker" class="mt-3"></div>
        </div>

        <div id="pickCard" class="glass-card p-4 mb-3 d-none">
            <h5 class="fw-bold">2. Chọn ảnh mắt (thay cho quét camera)</h5>
            <div class="d-flex flex-wrap gap-2 mb-2">
                <input id="filter" class="form-control form-control-sm" style="max-width: 220px" inputmode="numeric" placeholder="Lọc theo số mẫu (1–50)">
                <span class="small text-muted align-self-center">Chọn ảnh của chính người đó hoặc của người khác đều được.</span>
            </div>
            <div id="grid" class="d-flex flex-wrap gap-2" style="max-height: 330px; overflow: auto"></div>
        </div>

        <div id="result" class="d-none">
            <div id="verdict" class="glass-card p-4 mb-3"></div>

            <div class="row g-3 mb-3" id="stages"></div>

            <div class="glass-card p-4 mb-3">
                <h5 class="fw-bold">So khớp 1:1 với từng mẫu đã đăng ký của mã được khai</h5>
                <p id="formula" class="small text-muted mb-2"></p>
                <div class="table-responsive">
                    <table class="table table-sm align-middle mb-0">
                        <thead><tr id="head"></tr></thead>
                        <tbody id="rows"></tbody>
                    </table>
                </div>
            </div>
        </div>
    </div>
</div>

<script src="assets/js/method_picker.js?v=20261212"></script>
<script>
(() => {
    const $ = id => document.getElementById(id);
    const num = (v, d = 4) => Number(v).toFixed(d).replace('.', ',');
    let data = null, claimed = null, last = null;

    const fail = message => { $('error').textContent = message; $('error').classList.remove('d-none'); };
    const el = (tag, cls, text) => {
        const node = document.createElement(tag);
        if (cls) node.className = cls;
        if (text !== undefined) node.textContent = text;
        return node;
    };

    async function call(options) {
        const response = await fetch('demo_api.php', options);
        const body = await response.json();
        if (!response.ok) throw new Error(body.message || ('HTTP ' + response.status));
        return body;
    }

    function drawGrid() {
        const wanted = $('filter').value.trim();
        $('grid').replaceChildren();
        data.people.filter(p => !wanted || String(p.no) === wanted).forEach(p => {
            ['E1', 'E2'].forEach((eye, i) => {
                const button = el('button', 'btn btn-light border p-1');
                button.type = 'button';
                button.dataset.no = p.no;
                button.dataset.eye = eye;
                const img = el('img', 'd-block rounded');
                img.src = p.thumbs[eye];
                img.width = img.height = 90;
                img.alt = '';
                button.append(img, el('span', 'small', `Mẫu ${p.no} · mắt ${i + 1}`));
                button.addEventListener('click', () => verify(p.no, eye, button));
                $('grid').append(button);
            });
        });
    }

    function checkCode() {
        $('error').classList.add('d-none');
        $('result').classList.add('d-none');
        last = null;
        const code = Number($('code').value.trim());
        claimed = data ? data.people.find(p => p.code === code) : null;
        $('who').textContent = claimed ? `${claimed.name}: đã đăng ký ${claimed.templates} mẫu mống mắt.` : 'Không có mã này.';
        $('who').className = 'small ' + (claimed ? 'text-success' : 'text-danger');
        $('pickCard').classList.toggle('d-none', !claimed);
    }

    function stage(title, image, note, wide) {
        const column = el('div', wide ? 'col-12' : 'col-md-6');
        const card = el('div', 'glass-card p-3 h-100');
        card.append(el('div', 'fw-bold mb-2', title));
        if (image) {
            const img = el('img', 'img-fluid rounded border mb-2');
            img.src = image;
            img.alt = title;
            if (wide) img.style.width = '100%'; else img.style.maxWidth = '360px';
            card.append(img);
        }
        card.append(el('div', 'small text-muted', note));
        column.append(card);
        return column;
    }

    function show(r) {
        const t = r.timing_ms;
        const verdict = $('verdict');
        verdict.replaceChildren(
            el('div', 'fs-3 fw-bold ' + (r.granted ? 'text-success' : 'text-danger'), r.granted ? 'CHẤP NHẬN' : 'TỪ CHỐI'),
            el('div', '', `Cách chấm ${r.method === 'iriscode' ? 'IrisCode' : 'CNN'}. Điểm cao nhất ${num(r.score)} ${r.score >= r.threshold ? '≥' : '<'} ngưỡng ${num(r.threshold)}.`),
            el('div', '', `Khai mã ${r.claimed.code} (${r.claimed.name}). Ảnh chọn: ${r.picked.name}, ${r.picked.eye.toLowerCase()}.`),
            el('div', 'fw-semibold ' + (r.granted === r.same_person ? 'text-success' : 'text-danger'),
               'Thực tế: ' + (r.same_person ? 'đúng người' : 'khác người') + ' → hệ thống quyết định '
               + (r.granted === r.same_person ? 'ĐÚNG.' : 'SAI.'))
        );
        $('stages').replaceChildren(
            stage('Bước 1. Ảnh đầu vào', r.images.input, `Ảnh mắt hồng ngoại của ${r.picked.name}.`),
            stage('Bước 2. Tách đồng tử và mống mắt (U-Net)', r.images.segmentation,
                  `Đồng tử bán kính ${r.pupil[2]} px, mống mắt ${r.iris[2]} px (trên ảnh 256×256). ${num(t.segmentation, 1)} ms.`),
            stage('Bước 3. Trải phẳng mống mắt (Daugman) và tăng tương phản', r.images.strip,
                  `Dải 64×512. ${num(t.normalization, 1)} ms.`, true),
            stage('Bước 4. Mặt nạ loại mí, lông mi, phản sáng', r.images.mask,
                  `Vùng trắng được dùng: ${num(100 * r.valid_fraction, 1)}%. ${num(t.mask, 1)} ms.`, true),
            r.method === 'iriscode'
                ? stage('Bước 5. Mã hóa IrisCode (Daugman, lọc Gabor pha)', null,
                        `Chuỗi bit lấy từ pha của dải mống mắt chưa tăng tương phản, kèm mặt nạ bit hợp lệ. Thời gian trích đặc trưng ${num(t.features, 1)} ms.`, true)
                : stage('Bước 5. Trích đặc trưng (MobileNetV3-Large)', null,
                        `Vector ${r.feature.dim} chiều, độ dài ${num(r.feature.norm, 2)}. 12 giá trị đầu: ${r.feature.sample.map(v => num(v, 3)).join('  ')}. ${num(t.features, 1)} ms.`, true)
        );
        const code = r.method === 'iriscode';
        $('formula').textContent = (code
            ? 'Điểm = 1 − khoảng cách Hamming (tỉ lệ bit khác nhau, có bù xoay).'
            : 'Điểm = 0,6 × cosine + 0,4 × cosine đã trừ trung bình.') + ' Chỉ cần một mẫu đạt ngưỡng là được chấp nhận.';
        const columns = ['Mẫu đăng ký', 'Mắt', ...(code ? ['Khoảng cách Hamming'] : ['Cosine', 'Cosine trừ trung bình']), 'Điểm', 'Kết quả'];
        $('head').replaceChildren(...columns.map(name => el('th', '', name)));
        $('rows').replaceChildren(...r.templates.map(row => {
            const tr = el('tr');
            const middle = code ? [row.hamming === null ? '–' : num(row.hamming)] : [num(row.cosine), num(row.centered)];
            [row.template, row.eye, ...middle, num(row.score)].forEach(v => tr.append(el('td', '', v)));
            tr.append(el('td', row.passed ? 'text-success fw-bold' : 'text-danger', row.passed ? 'Đạt' : 'Không đạt'));
            return tr;
        }));
        $('result').classList.remove('d-none');
        $('verdict').scrollIntoView({ behavior: 'smooth' });
    }

    async function verify(no, eye, button) {
        last = [no, eye, button];
        $('error').classList.add('d-none');
        $('result').classList.add('d-none');
        $('grid').querySelectorAll('button').forEach(b => { b.disabled = true; b.classList.remove('border-primary', 'border-3'); });
        button.classList.add('border-primary', 'border-3');
        try {
            show(await call({ method: 'POST', body: new URLSearchParams({ code: claimed.code, no, eye, method: IrisMethod.value() }) }));
        } catch (error) {
            fail(error.message);
        } finally {
            $('grid').querySelectorAll('button').forEach(b => { b.disabled = false; });
        }
    }

    $('checkCode').addEventListener('click', checkCode);
    $('code').addEventListener('keydown', e => { if (e.key === 'Enter') checkCode(); });
    $('filter').addEventListener('input', drawGrid);

    function showTotals() {
        const c = data.totals[IrisMethod.value()];
        $('totals').textContent = `Chạy trước toàn bộ ${c.genuine} ảnh thử bằng ${IrisMethod.label()}: đúng người được chấp nhận ${c.genuine_ok}/${c.genuine}; `
            + `người khác bị nhận nhầm ${c.impostor_ok}/${c.impostor} lượt so.`;
    }

    $('methodPicker').addEventListener('methodchange', () => {
        if (data) showTotals();
        if (last && claimed && !$('result').classList.contains('d-none')) verify(...last);
    });

    call().then(body => {
        data = body;
        showTotals();
        drawGrid();
    }).catch(error => fail(error.message));
})();
</script>

<?php include __DIR__ . '/includes/footer.php'; ?>
