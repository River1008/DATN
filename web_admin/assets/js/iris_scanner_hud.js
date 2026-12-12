

class IrisScannerHUD {
    constructor(canvas, options = {}) {
        this.canvas = typeof canvas === 'string' ? document.querySelector(canvas) : canvas;
        if (!this.canvas) return;
        this.ctx = this.canvas.getContext('2d');

        this.options = Object.assign({
            primaryColor: '#0284c7',
            focusColor: '#0ea5e9',
            lockColor: '#10b981',
            warningColor: '#f59e0b',
            spoofColor: '#ef4444',
            successColor: '#10b981',
            soundEnabled: true
        }, options);

        this.state = 'STANDBY';
        this.target = { x: 0, y: 0, radius: 42, visible: false };
        this.current = { x: 0, y: 0, radius: 42, opacity: 0 };
        this.lockProgress = 0;
        this.statusText = '';

        this.guidePulse = 0;

        this.audioCtx = null;
        this.lastSoundTime = 0;
        this.initAudio();

        this.handleResize();
        window.addEventListener('resize', () => this.handleResize());

        this.isRunning = true;
        this.render = this.render.bind(this);
        requestAnimationFrame(this.render);
    }

    handleResize() {
        const parent = this.canvas.parentElement;
        if (!parent) return;
        const w = parent.clientWidth || 640;
        const h = parent.clientHeight || 480;
        if (this.canvas.width !== w || this.canvas.height !== h) {
            this.canvas.width = w;
            this.canvas.height = h;
        }
    }

    initAudio() {
        try {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (AudioCtx) {
                this.audioCtx = new AudioCtx();
            }
        } catch (e) {}
    }

    playSound(type) {
        if (!this.options.soundEnabled || !this.audioCtx) return;
        const now = Date.now();
        if (now - this.lastSoundTime < 240) return;
        this.lastSoundTime = now;

        try {
            if (this.audioCtx.state === 'suspended') {
                this.audioCtx.resume();
            }
            const ctx = this.audioCtx;
            const t = ctx.currentTime;

            if (type === 'lock') {
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = 'sine';
                osc.frequency.setValueAtTime(880, t);
                osc.frequency.exponentialRampToValueAtTime(1320, t + 0.05);
                gain.gain.setValueAtTime(0.03, t);
                gain.gain.exponentialRampToValueAtTime(0.001, t + 0.06);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start(t);
                osc.stop(t + 0.06);
            } else if (type === 'warning' || type === 'spoof') {
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = 'sawtooth';
                osc.frequency.setValueAtTime(240, t);
                osc.frequency.setValueAtTime(180, t + 0.12);
                gain.gain.setValueAtTime(0.05, t);
                gain.gain.exponentialRampToValueAtTime(0.001, t + 0.2);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start(t);
                osc.stop(t + 0.2);
            } else if (type === 'success') {
                [523.25, 659.25, 783.99, 1046.5].forEach((freq, i) => {
                    const osc = ctx.createOscillator();
                    const gain = ctx.createGain();
                    osc.type = 'triangle';
                    osc.frequency.setValueAtTime(freq, t + i * 0.05);
                    gain.gain.setValueAtTime(0.05, t + i * 0.05);
                    gain.gain.exponentialRampToValueAtTime(0.001, t + i * 0.05 + 0.28);
                    osc.connect(gain);
                    gain.connect(ctx.destination);
                    osc.start(t + i * 0.05);
                    osc.stop(t + i * 0.05 + 0.28);
                });
            }
        } catch (e) {}
    }

    setState(state, customText = '') {
        const oldState = this.state;
        this.state = state;
        if (customText) this.statusText = customText;

        if (state === 'SUCCESS' && oldState !== 'SUCCESS') {
            this.playSound('success');
        } else if ((state === 'SPOOF' || state === 'WARNING') && oldState !== state) {
            this.playSound('warning');
        }
    }

    setTarget(x, y, radius = 42, visible = true, text = '') {
        this.target.x = x;
        this.target.y = y;
        this.target.radius = radius;
        this.target.visible = visible;
        if (text) this.statusText = text;
    }

    setLockProgress(progress) {
        const oldP = this.lockProgress;
        this.lockProgress = Math.max(0, Math.min(1, progress));
        if (this.lockProgress > oldP && this.lockProgress > 0.25 && Math.random() < 0.35) {
            this.playSound('lock');
        }
    }

    render() {
        if (!this.isRunning) return;

        const ctx = this.ctx;
        const w = this.canvas.width;
        const h = this.canvas.height;

        ctx.clearRect(0, 0, w, h);

        if (this.target.visible) {
            this.current.x += (this.target.x - this.current.x) * 0.35;
            this.current.y += (this.target.y - this.current.y) * 0.35;
            this.current.radius += (this.target.radius - this.current.radius) * 0.25;
            this.current.opacity += (1 - this.current.opacity) * 0.25;
        } else {
            this.current.opacity += (0 - this.current.opacity) * 0.20;
        }

        this.guidePulse += 0.035;

        if (this.current.opacity < 0.6) {
            const guideOpacity = (1 - this.current.opacity) * (0.18 + 0.06 * Math.sin(this.guidePulse));
            const guideW = Math.min(w * 0.52, 280);
            const guideH = guideW * 0.62;
            const gx = w / 2;
            const gy = h * 0.46;

            ctx.save();
            ctx.globalAlpha = guideOpacity;
            ctx.strokeStyle = '#ffffff';
            ctx.lineWidth = 1.6;
            ctx.setLineDash([8, 8]);

            ctx.beginPath();
            ctx.ellipse(gx, gy, guideW / 2, guideH / 2, 0, 0, Math.PI * 2);
            ctx.stroke();

            ctx.setLineDash([]);
            ctx.restore();
        }

        if (this.current.opacity > 0.02) {
            const cx = this.current.x;
            const cy = this.current.y;
            const r = Math.max(28, this.current.radius);
            const op = this.current.opacity;

            let activeColor = this.options.focusColor;
            let label = this.statusText || 'ĐANG NHẬN DIỆN';

            if (this.state === 'WARNING') {
                activeColor = this.options.warningColor;
                label = this.statusText || 'VUI LÒNG MỞ MẮT';
            } else if (this.state === 'SPOOF') {
                activeColor = this.options.spoofColor;
                label = this.statusText || 'CẢNH BÁO GIẢ MẠO';
            } else if (this.state === 'SUCCESS') {
                activeColor = this.options.successColor;
                label = 'XÁC NHẬN THÀNH CÔNG';
            } else if (this.state === 'LOCKING') {
                activeColor = this.lockProgress > 0.6 ? this.options.lockColor : this.options.focusColor;
                label = `LẤY NÉT: ${Math.round(this.lockProgress * 100)}%`;
            } else if (this.state === 'COOLDOWN') {
                activeColor = '#94a3b8';
                label = 'CHỜ GIÂY LÁT';
            }

            ctx.save();
            ctx.globalAlpha = op;

            ctx.beginPath();
            ctx.arc(cx, cy, r, 0, Math.PI * 2);
            ctx.strokeStyle = 'rgba(255, 255, 255, 0.22)';
            ctx.lineWidth = 1.5;
            ctx.stroke();

            if (this.lockProgress > 0.01) {
                ctx.beginPath();
                const startAngle = -Math.PI / 2;
                const endAngle = startAngle + (Math.PI * 2 * this.lockProgress);
                ctx.arc(cx, cy, r + 3, startAngle, endAngle);
                ctx.strokeStyle = activeColor;
                ctx.lineWidth = 2.8;
                ctx.lineCap = 'round';
                ctx.stroke();
            }

            ctx.beginPath();
            ctx.arc(cx, cy, 3, 0, Math.PI * 2);
            ctx.fillStyle = activeColor;
            ctx.fill();

            ctx.font = '600 12px "Inter", -apple-system, system-ui, sans-serif';
            const metrics = ctx.measureText(label);
            const tagW = metrics.width + 20;
            const tagH = 24;
            const tagX = Math.max(8, Math.min(w - tagW - 8, cx - tagW / 2));
            const tagY = cy - r - tagH - 8 > 10 ? cy - r - tagH - 8 : cy + r + 10;

            ctx.fillStyle = 'rgba(15, 23, 42, 0.88)';
            ctx.beginPath();
            if (ctx.roundRect) {
                ctx.roundRect(tagX, tagY, tagW, tagH, 6);
            } else {
                ctx.rect(tagX, tagY, tagW, tagH);
            }
            ctx.fill();

            ctx.strokeStyle = activeColor;
            ctx.lineWidth = 1;
            ctx.stroke();

            ctx.fillStyle = '#f8fafc';
            ctx.textBaseline = 'middle';
            ctx.fillText(label, tagX + 10, tagY + tagH / 2);

            ctx.restore();
        }

        requestAnimationFrame(this.render);
    }

    destroy() {
        this.isRunning = false;
    }
}
