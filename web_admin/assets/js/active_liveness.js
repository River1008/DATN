
window.IrisLiveness = (() => {
    const cancelled = signal => signal.reason || new Error('Đã dừng quét. Bấm quét lại khi camera sẵn sàng.');
    function abortable(promise, signal) {
        return new Promise((resolve, reject) => {
            const abort = () => reject(cancelled(signal));
            signal.addEventListener('abort', abort, { once: true });
            Promise.resolve(promise).then(resolve, reject).finally(() => signal.removeEventListener('abort', abort));
            if (signal.aborted) abort();
        });
    }
    async function jsonRequest(url, options = {}, timeoutMs = 7000) {

        const localAI = /^https?:\/\/(?:127\.0\.0\.1|localhost):8000\/api\/(inspect|liveness\/start|liveness\/frame|liveness\/ir)$/.exec(url);
        if (localAI) url = 'ai_proxy.php?action=' + encodeURIComponent(localAI[1]);
        const controller = new AbortController();
        const abort = () => controller.abort(cancelled(options.signal));
        const timer = setTimeout(() => controller.abort(new Error('Dịch vụ nhận diện phản hồi quá lâu. Bấm quét lại; nếu còn lỗi, khởi động lại hệ thống.')), timeoutMs);
        if (options.signal) {
            options.signal.addEventListener('abort', abort, { once: true });
            if (options.signal.aborted) abort();
        }
        try {

            return await abortable((async () => {
                if (controller.signal.aborted) throw cancelled(controller.signal);
                const response = await fetch(url, { ...options, signal: controller.signal });
                if (response.status === 404) throw new Error('Dịch vụ AI đang thiếu API nhận diện (404). Chạy bộ cập nhật trong đúng thư mục dự án rồi khởi động lại hệ thống.');
                const data = await response.json();
                if (!response.ok) throw new Error(data.message || data.detail || `AI HTTP ${response.status}`);
                return data;
            })(), controller.signal);
        } finally {
            clearTimeout(timer);
            if (options.signal) options.signal.removeEventListener('abort', abort);
        }
    }
    async function captureFrame(video, signal, maxWidth = 1280) {
        if (!video.srcObject?.getVideoTracks().some(track => track.readyState === 'live') ||
            !video.videoWidth || !video.videoHeight || video.readyState < 2 || document.hidden) {
            throw new Error('Camera chưa sẵn sàng. Bật camera rồi quét lại.');
        }
        if (signal.aborted) throw cancelled(signal);
        const canvas = document.createElement('canvas');
        const scale = Math.min(1, maxWidth / video.videoWidth);
        canvas.width = Math.round(video.videoWidth * scale);
        canvas.height = Math.round(video.videoHeight * scale);
        canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
        const blob = await abortable(new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', .9)), signal);
        if (!blob) throw new Error('Không chụp được khung hình camera.');
        return blob;
    }

    let audioContext = null;
    function audio() {
        try {
            const Context = window.AudioContext || window.webkitAudioContext;
            if (!Context) return null;
            audioContext = audioContext || new Context();
            if (audioContext.state === 'suspended') audioContext.resume();
            return audioContext;
        } catch (_) { return null; }
    }
    if (typeof window.addEventListener === 'function') {
        ['pointerdown', 'keydown', 'touchstart'].forEach(name => window.addEventListener(name, audio, { passive: true }));
    }
    function beep(frequency, delayMs = 0) {
        const ctx = audio();
        if (!ctx) return;
        const start = ctx.currentTime + delayMs / 1000;
        const tone = ctx.createOscillator();
        const gain = ctx.createGain();
        tone.frequency.value = frequency;
        gain.gain.setValueAtTime(0.0001, start);
        gain.gain.exponentialRampToValueAtTime(0.35, start + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.16);
        tone.connect(gain).connect(ctx.destination);
        tone.start(start);
        tone.stop(start + 0.2);
    }
    function say(text) {
        try {
            const synth = window.speechSynthesis;
            if (!synth || typeof window.SpeechSynthesisUtterance !== 'function') return;

            const voice = synth.getVoices().find(v => /^vi/i.test(v.lang));
            if (!voice) return;
            synth.cancel();
            const utterance = new window.SpeechSynthesisUtterance(text);
            utterance.voice = voice;
            utterance.lang = voice.lang;
            synth.speak(utterance);
        } catch (_) {  }
    }
    function cue(stage) {
        if (stage === 'close') { beep(660); say('Nhắm mắt'); }
        else if (stage === 'open') { beep(990); beep(990, 220); say('Mở mắt'); }
    }
    async function captureVerified(video, signal, onMessage) {
        const base = video.dataset.eyeInspection.replace(/\/inspect$/, '');

        if (video.srcObject && video.srcObject.irBridge) {
            try {
                const fast = await captureIrFast(video, base, signal);
                if (fast) { onMessage(fast.message || 'Hồng ngoại: đã xác nhận người thật.'); return fast.result; }
            } catch (e) {
                if (e && e.name === 'AbortError') throw e;
            }
        }
        const session = await jsonRequest(base + '/liveness/start', {method: 'POST', signal});
        const deadline = Date.now() + 20000;
        let lastMessage = '';
        let lastStage = 'calibrate';

        let shown = '';
        let shownAt = 0;
        const show = (text, force) => {
            if (!text || text === shown) return;
            if (!force && Date.now() - shownAt < 1200) return;
            shown = text;
            shownAt = Date.now();
            onMessage(text);
        };
        while (Date.now() < deadline) {
            const blob = await captureFrame(video, signal);
            const body = new FormData();
            body.append('session_id', session.session_id);
            body.append('file', blob, 'challenge.jpg');
            const result = await jsonRequest(base + '/liveness/frame', {method: 'POST', body, signal});
            lastMessage = result.message || lastMessage;
            const stageChanged = Boolean(result.stage && result.stage !== lastStage);
            if (stageChanged) {
                cue(result.stage);
                lastStage = result.stage;
            }
            if (result.rejected) throw new Error(result.message || 'Không đủ bằng chứng xác minh người thật.');
            if (result.done && result.proof) {
                show(result.message, true);
                return {blob, proof: result.proof};
            }
            show(result.message || 'Đang kiểm tra người thật...', stageChanged);
        }
        throw new Error(`Chưa hoàn tất kiểm tra camera. ${lastMessage || 'Chưa ghi nhận được chuyển động khuôn mặt đủ rõ.'} Cửa vẫn khóa; vui lòng quét lại.`);
    }

    async function captureIrFast(video, base, signal) {
        const blobs = [];
        for (let i = 0; i < 3; i++) {
            if (i) await new Promise(r => setTimeout(r, 200));
            blobs.push(await captureFrame(video, signal));
        }
        const body = new FormData();
        blobs.forEach((b, i) => body.append('f' + (i + 1), b, 'ir' + (i + 1) + '.jpg'));
        const res = await jsonRequest(base + '/liveness/ir', {method: 'POST', body, signal});
        if (!res || !res.fast || !res.proof) return null;
        return {message: res.message, result: {blob: blobs[2], proof: res.proof}};
    }
    return { captureFrame, captureVerified, captureIrFast, jsonRequest };
})();
