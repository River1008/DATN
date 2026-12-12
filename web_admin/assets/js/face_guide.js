
window.FaceGuide = (() => {

    const FACE_ZONES = { far: 0.14, near: 0.20, close: 0.34, gaugeMax: 0.40 };
    const ZONES = FACE_ZONES;
    const COLORS = { none: '#e2e8f0', far: '#ef4444', near: '#f59e0b', ideal: '#10b981', close: '#f59e0b' };
    const HINTS = {
        none:  { icon: 'fa-user', title: 'Đưa khuôn mặt vào khung', hint: 'Đứng trước camera, nhìn thẳng, thấy đủ cả hai mắt.' },
        far:   { icon: 'fa-arrow-down-long', title: 'Lại gần hơn nhiều', hint: 'Mặt còn quá nhỏ: mống mắt chỉ có vài điểm ảnh nên không so khớp được.' },
        near:  { icon: 'fa-arrow-down-long', title: 'Lại gần thêm một chút', hint: 'Gần hơn để mống mắt có nhiều điểm ảnh hơn, vẫn thấy đủ cả khuôn mặt.' },
        ideal: { icon: 'fa-check', title: 'Khoảng cách tốt', hint: 'Giữ yên và nhìn thẳng vào camera.' },
        close: { icon: 'fa-arrow-up-long', title: 'Hơi gần quá', hint: 'Lùi ra một chút để cả hai mắt nằm trong khung.' },
    };

    let canvas = null, ctx = null, busy = () => false;
    let guide = null, guideAt = 0, banner = '';

    const shown = { cx: 0.5, cy: 0.5, w: 0.40, h: 0.82, lx: 0.4, ly: 0.45, rx: 0.6, ry: 0.45, eyes: false };
    let chip = null, gauge = null, marker = null, running = false, lastState = 'none';

    function state() {
        if (!guide || !guide.face || Date.now() - guideAt > 1500) return 'none';
        const s = guide.span;
        if (s == null) return 'far';
        if (s < ZONES.far) return 'far';
        if (s < ZONES.near) return 'near';
        if (s > ZONES.close) return 'close';
        return 'ideal';
    }

    function distanceState() {
        const key = state();
        return Object.assign({ key, known: key !== 'none', ok: key === 'ideal' }, HINTS[key]);
    }

    function updateDom() {
        const key = state();
        if (chip) {
            const h = distanceState();
            chip.dataset.state = key;
            const icon = chip.querySelector('i'), title = chip.querySelector('.chip-title'), sub = chip.querySelector('.chip-sub');
            if (icon) icon.className = 'fas ' + h.icon;
            if (title) title.textContent = banner || h.title;
            if (sub) sub.textContent = banner ? '' : h.hint;
        }
        if (gauge) {
            gauge.dataset.state = key;
            if (marker) {
                const span = guide && guide.span != null && key !== 'none' ? guide.span : 0;
                marker.style.bottom = Math.max(2, Math.min(98, (span / ZONES.gaugeMax) * 100)) + '%';
                marker.style.opacity = key === 'none' ? '0' : '1';
            }
        }
        if (key !== lastState) {
            lastState = key;
            document.dispatchEvent(new CustomEvent('faceguide:state', { detail: distanceState() }));
        }
    }

    function resize() {
        if (!canvas || !canvas.parentElement) return;
        const w = canvas.parentElement.clientWidth || 640, h = canvas.parentElement.clientHeight || 400;
        const ratio = window.devicePixelRatio || 1;
        if (canvas.width !== Math.round(w * ratio) || canvas.height !== Math.round(h * ratio)) {
            canvas.width = Math.round(w * ratio);
            canvas.height = Math.round(h * ratio);
        }
    }

    function smoothTargets() {
        const key = state();
        let t;
        if (guide && guide.face && key !== 'none') {
            const f = guide.face;

            const w = Math.min(0.95, f.w * 1.28), h = Math.min(1.0, f.h * 1.45);
            t = { cx: 1 - (f.x + f.w / 2), cy: f.y + f.h / 2 + f.h * 0.04, w, h };
            if (guide.left && guide.right) {
                Object.assign(t, { lx: 1 - guide.left.x, ly: guide.left.y, rx: 1 - guide.right.x, ry: guide.right.y, eyes: true });
            } else t.eyes = false;
        } else {
            t = { cx: 0.5, cy: 0.56, w: 0.40, h: 0.74, eyes: false };
        }
        const k = 0.28;
        for (const name of ['cx', 'cy', 'w', 'h']) shown[name] += (t[name] - shown[name]) * k;
        if (t.eyes) for (const name of ['lx', 'ly', 'rx', 'ry']) shown[name] += (t[name] - shown[name]) * 0.4;
        shown.eyes = t.eyes;
    }

    function drawOval(w, h, color, dashed) {
        const cx = shown.cx * w, cy = shown.cy * h, rx = (shown.w * w) / 2, ry = (shown.h * h) / 2;

        ctx.save();
        ctx.fillStyle = 'rgba(15, 23, 42, 0.42)';
        ctx.beginPath();
        ctx.rect(0, 0, w, h);
        ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2, true);
        ctx.fill('evenodd');
        ctx.restore();

        ctx.save();
        ctx.lineWidth = 3;
        ctx.strokeStyle = color;
        ctx.shadowColor = color;
        ctx.shadowBlur = dashed ? 0 : 14;
        if (dashed) ctx.setLineDash([10, 9]);
        ctx.beginPath();
        ctx.ellipse(cx, cy, rx, ry, 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
        return { cx, cy, rx, ry };
    }

    function drawBrackets(w, h, color) {
        const m = 18, L = 30;
        ctx.save();
        ctx.strokeStyle = color;
        ctx.lineWidth = 3;
        ctx.lineCap = 'round';
        for (const [x, y, dx, dy] of [[m, m, 1, 1], [w - m, m, -1, 1], [m, h - m, 1, -1], [w - m, h - m, -1, -1]]) {
            ctx.beginPath();
            ctx.moveTo(x, y + dy * L); ctx.lineTo(x, y); ctx.lineTo(x + dx * L, y);
            ctx.stroke();
        }
        ctx.restore();
    }

    function drawEyes(w, h, color, o) {

        const eyeY = shown.eyes ? (shown.ly + shown.ry) / 2 * h : o.cy - o.ry * 0.18;
        ctx.save();
        ctx.strokeStyle = 'rgba(255,255,255,0.35)';
        ctx.lineWidth = 1.5;
        ctx.setLineDash([4, 6]);
        ctx.beginPath();
        ctx.moveTo(o.cx - o.rx * 0.92, eyeY); ctx.lineTo(o.cx + o.rx * 0.92, eyeY);
        ctx.stroke();
        ctx.restore();
        if (!shown.eyes) return;
        const r = Math.max(9, o.rx * 0.11);
        for (const [x, y] of [[shown.lx * w, shown.ly * h], [shown.rx * w, shown.ry * h]]) {
            ctx.save();
            ctx.strokeStyle = color;
            ctx.lineWidth = 2.5;
            ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
            ctx.beginPath(); ctx.arc(x, y, 2.5, 0, Math.PI * 2); ctx.fillStyle = color; ctx.fill();
            ctx.restore();
        }
    }

    function drawSweep(w, h, color, o, t) {

        const period = 2000, phase = (t % period) / period;
        const y = o.cy - o.ry + phase * o.ry * 2;
        ctx.save();
        ctx.beginPath();
        ctx.ellipse(o.cx, o.cy, o.rx, o.ry, 0, 0, Math.PI * 2);
        ctx.clip();
        const g = ctx.createLinearGradient(0, y - 46, 0, y + 6);
        g.addColorStop(0, 'rgba(255,255,255,0)');
        g.addColorStop(1, color + 'aa');
        ctx.fillStyle = g;
        ctx.fillRect(o.cx - o.rx, y - 46, o.rx * 2, 52);
        ctx.fillStyle = color;
        ctx.fillRect(o.cx - o.rx, y, o.rx * 2, 2);
        ctx.restore();
    }

    function frame(time) {
        if (!running) return;
        requestAnimationFrame(frame);
        if (!ctx) return;
        resize();
        const ratio = window.devicePixelRatio || 1;
        const w = canvas.width / ratio, h = canvas.height / ratio;
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        ctx.clearRect(0, 0, w, h);
        smoothTargets();
        const key = state();
        const color = COLORS[key] || COLORS.near;
        const o = drawOval(w, h, color, key === 'none');
        drawBrackets(w, h, color);
        drawEyes(w, h, color, o);
        if (busy() || (key === 'ideal' && document.body.dataset.locking === '1')) drawSweep(w, h, color, o, time);
        updateDom();
    }

    return {
        ZONES,
        init(canvasEl, options = {}) {
            canvas = canvasEl;
            ctx = canvas ? canvas.getContext('2d') : null;
            busy = options.isBusy || busy;
            chip = document.getElementById(options.chipId || 'distanceChip');
            gauge = document.getElementById(options.gaugeId || 'distanceGauge');
            marker = gauge ? gauge.querySelector('.gauge-marker') : null;
            if (!running && ctx) { running = true; requestAnimationFrame(frame); }
        },
        update(next) { guide = next || null; guideAt = Date.now(); },
        setBanner(text) { banner = text || ''; },
        distanceState,
    };
})();
