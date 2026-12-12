/* Quét hai bước: (1) camera màu: nhắm–mở mắt + khuôn mặt; (2) camera hồng ngoại sát mắt: mống mắt.
 * Cần IrisLiveness và IrisCamera. Bật khi trang đặt window.IRIS_TWO_STEP = true. */
window.IrisTwoStep = (() => {
    const WANTED = 4;          // số khung cận đạt yêu cầu cần thu
    const TIME_LIMIT = 30000;  // thời gian cho bước đưa camera sát mắt (vé mặt sống 60 s)
    const sleep = ms => new Promise(r => setTimeout(r, ms));
    let audio = null;

    function beep(freq, ms) {
        try {
            audio = audio || new (window.AudioContext || window.webkitAudioContext)();
            const osc = audio.createOscillator(), gain = audio.createGain();
            osc.frequency.value = freq; gain.gain.value = .15;
            osc.connect(gain); gain.connect(audio.destination);
            osc.start(); osc.stop(audio.currentTime + ms / 1000);
        } catch (e) { /* không có âm thanh thì vẫn còn chữ hướng dẫn */ }
    }

    function stop(video) {
        if (video.srcObject) video.srcObject.getTracks().forEach(t => t.stop());
        video.srcObject = null;
    }

    async function show(video, deviceId) {
        stop(video);
        const opened = await IrisCamera.open(deviceId);
        video.srcObject = opened.stream;
        await video.play().catch(() => {});
        for (let i = 0; i < 50 && !video.videoWidth; i++) await sleep(100);
        return opened;
    }

    async function collect(video, signal, onMessage, onProgress) {
        const base = video.dataset.eyeInspection.replace(/\/inspect$/, '');
        const frames = [], deadline = Date.now() + TIME_LIMIT;
        let last = 'Đưa camera hồng ngoại sát một mắt (khoảng 10 cm), mở to mắt.';
        onMessage(last);
        if (onProgress) onProgress({got: 0, wanted: WANTED});
        while (frames.length < WANTED && Date.now() < deadline) {
            if (signal && signal.aborted) throw signal.reason || new Error('Đã dừng quét.');
            const blob = await IrisLiveness.captureFrame(video, signal);
            const body = new FormData();
            body.append('file', blob, 'close.jpg');
            const result = await IrisLiveness.jsonRequest(base + '/iris/inspect', {method: 'POST', body, signal}, 8000);
            if (result.ready) {
                frames.push(blob);
                if (frames.length === 1) beep(880, 150);
                onMessage(`Giữ yên... ${frames.length}/${WANTED}`);
                if (onProgress) onProgress({got: frames.length, wanted: WANTED});
                await sleep(250);
            } else {
                last = result.message || last;
                onMessage(last);
                await sleep(100);
            }
        }
        if (frames.length < 2) throw new Error(`Chưa chụp được mống mắt. ${last} Cửa vẫn khóa; hãy quét lại.`);
        beep(1320, 120); await sleep(150); beep(1320, 120);
        return frames;
    }

    /**
     * Trả về phản hồi cuối của máy chủ (cùng dạng với quét một bước), kể cả khi bị từ chối ở bước mặt.
     * extra(): FormData chứa mã nhân viên, phòng, cách chấm...
     */
    async function run(video, url, extra, signal, onMessage, restore, onProgress) {
        try {
            if (video.srcObject && video.srcObject.irBridge) await show(video, null);
            onMessage('Bước 1/2: nhìn vào camera màu và làm theo tiếng bíp.');
            const verified = await IrisLiveness.captureVerified(video, signal, onMessage);
            const face = extra();
            face.append('step', 'face');
            face.append('eye_image', verified.blob, 'face.jpg');
            face.append('liveness_proof', verified.proof);
            onMessage('Đang đối chiếu khuôn mặt...');
            const first = await IrisLiveness.jsonRequest(url, {method: 'POST', body: face}, 25000);
            if (first.status !== 'face_ok') return first;

            onMessage('Đúng khuôn mặt. Bước 2/2: đang chuyển sang camera hồng ngoại...');
            await show(video, IrisCamera.BRIDGE_ID);
            const frames = await collect(video, signal, onMessage, onProgress);
            if (onProgress) onProgress(null);
            const iris = extra();
            iris.append('step', 'iris');
            iris.append('face_ticket', first.face_ticket);
            frames.forEach((blob, i) => iris.append('f' + (i + 1), blob, `iris${i + 1}.jpg`));
            onMessage('Đang đối chiếu mống mắt...');
            return await IrisLiveness.jsonRequest(url, {method: 'POST', body: iris}, 30000);
        } finally {
            if (onProgress) onProgress(null);
            // Tắt camera hồng ngoại và để trang mở lại camera màu cho lượt sau.
            if (restore) { stop(video); await restore(); }
            else await show(video, null).catch(() => {});
        }
    }
    return { run };
})();
