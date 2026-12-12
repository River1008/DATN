const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function fakeElement(props) {
    let html = props.innerHTML ?? '';
    let text = props.textContent;
    const el = { ...props };
    delete el.innerHTML;
    delete el.textContent;
    Object.defineProperty(el, 'innerHTML', {
        get: () => html,
        set: value => { html = String(value); text = undefined; },
        enumerable: true
    });
    Object.defineProperty(el, 'textContent', {
        get: () => text !== undefined ? text : (html ? html.replace(/<[^>]*>/g, '').replace(/\s+/g, ' ').trim() : undefined),
        set: value => { text = String(value); html = text; },
        enumerable: true
    });
    return el;
}

test('inline scripts on enrollment, login and kiosk pages compile', () => {
    for (const file of ['enroll.php', 'enroll_multi.php', 'login.php', 'kiosk.php']) {
        const source = fs.readFileSync(path.join(__dirname, '..', file), 'utf8');
        for (const match of source.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)) {
            const code = match[1].replace(/<\?[\s\S]*?\?>/g, 'null');
            if (code.trim()) new vm.Script(code, { filename: file });
        }
    }
});

function setup(script, fetch) {
    let frame = 0;
    const prompts = [];
    const video = {
        srcObject: { getVideoTracks: () => [{ readyState: 'live' }] },
        videoWidth: 1280, videoHeight: 720, readyState: 4,
        parentElement: { appendChild: p => prompts.push(p) }
    };
    const canvas = {
        getContext: () => ({ drawImage() { frame++; } }),
        toBlob: callback => callback(new Blob([`frame-${frame}`], { type: 'image/jpeg' }))
    };
    const context = {
        window: {}, Blob, FormData, AbortController, AbortSignal, fetch, clearTimeout,
        setTimeout: (callback, ms) => setTimeout(callback, ms <= 350 ? Math.min(ms, 5) : ms),
        document: {
            hidden: false,
            createElement: tag => tag === 'canvas' ? canvas : {
                setAttribute() {}, style: {}, remove() { this.removed = true; }
            }
        }
    };
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js', script), 'utf8'), context);
    return { context, video, canvas, prompts };
}

test('enrollment retries autofocus and returns the exact inspected frame at native resolution', async () => {
    const inspected = [];
    const { context, video, canvas } = setup('enrollment_capture.js', async (url, options) => {
        assert.equal(url, '/api/inspect');
        assert.equal(options.body.get('mode'), 'enroll');
        inspected.push(await options.body.get('file').text());
        return { ok: true, json: async () => ({ capture_ready: inspected.length === 2, message: 'focus' }) };
    });
    const result = await context.window.IrisEnrollment.capture(video, '/api/');
    assert.equal(await result.blob.text(), 'frame-2');
    assert.deepEqual(inspected, ['frame-1', 'frame-2']);
    assert.equal(canvas.width, 1280);
    assert.equal(canvas.height, 720);
});

test('enrollment never pins a frame rejected by quality inspection', async () => {
    let calls = 0;
    const { context, video } = setup('enrollment_capture.js', async () => {
        calls++;
        return { ok: true, json: async () => ({ capture_ready: false, message: 'unfocused' }) };
    });
    await assert.rejects(context.window.IrisEnrollment.capture(video, '/api'), /unfocused/);
    assert.equal(calls, 3);
});

test('unready camera produces no enrollment request', async () => {
    const { context, video } = setup('enrollment_capture.js', () => assert.fail('unexpected request'));
    video.readyState = 0;
    await assert.rejects(context.window.IrisEnrollment.capture(video, '/api'));
});

test('raw capture helper only captures a frame and does not authorize verification', async () => {
    const { context, video, canvas } = setup('active_liveness.js', () => assert.fail('unexpected request'));
    const blob = await context.window.IrisLiveness.captureFrame(video, new AbortController().signal);
    assert.equal(await blob.text(), 'frame-1');
    assert.equal(canvas.width, 1280);
    assert.equal(canvas.height, 720);
    video.readyState = 0;
    await assert.rejects(context.window.IrisLiveness.captureFrame(video, new AbortController().signal), /Camera/);
});

test('a stalled verification response body times out even after headers arrive', async () => {
    let requestSignal;
    const { context } = setup('active_liveness.js', async (_url, options) => {
        requestSignal = options.signal;
        return { ok: true, json: () => new Promise(() => {}) };
    });
    await assert.rejects(context.window.IrisLiveness.jsonRequest('verify_login.php', {}, 5), /phản hồi quá lâu/);
    assert.equal(requestSignal.aborted, true);
});

test('camera verification returns the exact frame bound to the completed proof', async () => {
    let frames = 0;
    let provedFrame;
    const { context, video } = setup('active_liveness.js', async (url, options) => {
        let result;
        if (url === 'ai_proxy.php?action=liveness%2Fstart') result = { session_id: 'session' };
        else {
            assert.equal(url, 'ai_proxy.php?action=liveness%2Fframe');
            assert.equal(options.body.get('session_id'), 'session');
            provedFrame = options.body.get('file');
            result = ++frames === 2 ? {done: true, proof: 'proof'} : {done: false};
        }
        return {ok: true, json: async () => result};
    });
    video.dataset = {eyeInspection: 'http://localhost:8000/api/inspect'};
    const result = await context.window.IrisLiveness.captureVerified(video, new AbortController().signal, () => {});
    assert.equal(frames, 2);
    assert.equal(result.proof, 'proof');
    assert.equal(await result.blob.text(), await provedFrame.text());
});

test('challenge plays one cue when eyes must close and a double cue when they may open', async () => {
    const stages = ['calibrate', 'close', 'close', 'open', 'open'];
    let index = 0;
    const tones = [];
    const { context, video } = setup('active_liveness.js', async url => ({
        ok: true, json: async () => {
            if (url.includes('start')) return { session_id: 'session' };
            const stage = stages[index++];
            return stage ? { done: false, stage, message: stage } : { done: true, stage: 'done', proof: 'proof' };
        }
    }));
    const param = () => ({ setValueAtTime() {}, exponentialRampToValueAtTime() {} });
    context.window.AudioContext = function () {
        this.state = 'running';
        this.currentTime = 0;
        this.destination = {};
        this.createOscillator = () => ({ frequency: {}, connect: node => node,
            start() { tones.push(this.frequency.value); }, stop() {} });
        this.createGain = () => ({ gain: param(), connect: node => node });
    };
    video.dataset = { eyeInspection: 'http://localhost:8000/api/inspect' };
    const result = await context.window.IrisLiveness.captureVerified(video, new AbortController().signal, () => {});
    assert.equal(result.proof, 'proof');
    assert.deepEqual(tones, [660, 990, 990], 'một bíp khi phải nhắm, hai bíp khi được mở mắt');
});

test('instruction text does not flicker on every frame within one stage', async () => {
    const replies = ['a', 'b', 'c', 'd', 'e'];
    let index = 0;
    const shown = [];
    const { context, video } = setup('active_liveness.js', async url => ({
        ok: true, json: async () => {
            if (url.includes('start')) return { session_id: 'session' };
            const message = replies[index++];
            return message ? { done: false, stage: 'calibrate', message } : { done: true, stage: 'done', proof: 'p', message: 'xong' };
        }
    }));
    video.dataset = { eyeInspection: 'http://localhost:8000/api/inspect' };
    await context.window.IrisLiveness.captureVerified(video, new AbortController().signal, text => shown.push(text));
    assert.deepEqual(shown, ['a', 'xong'], 'giữ câu hướng dẫn ít nhất 1,2 giây trong cùng một bước');
});

test('passive camera rejection stops before returning a verification frame', async () => {
    const { context, video } = setup('active_liveness.js', async url => ({
        ok: true, json: async () => url.includes('start') ? {session_id: 'session'} :
            {rejected: true, message: 'Screen detected'}
    }));
    video.dataset = {eyeInspection: 'http://localhost:8000/api/inspect'};
    await assert.rejects(context.window.IrisLiveness.captureVerified(
        video, new AbortController().signal, () => {}), /Screen detected/);
});

test('login keeps failure visible and permits an immediate manual retry', async () => {
    const source = fs.readFileSync(path.join(__dirname, '../login.php'), 'utf8');
    const code = [...source.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)].at(-1)[1];
    const elements = new Map();
    let now = 1000;
    let attempts = 0;
    const context = vm.createContext({
        Date: class extends Date { static now() { return now; } },
        document: {
            getElementById(id) {
                if (!elements.has(id)) elements.set(id, fakeElement({
                    checked: true, value: '12', disabled: false, innerHTML: 'Quét ngay', videoWidth: 640,
                    style: {}, dataset: { eyeInspection: '/api/inspect' },
                    addEventListener(type, callback) { this[`on${type}`] = callback; }
                }));
                return elements.get(id);
            },
            addEventListener() {},
            createElement: () => ({ getContext: () => ({}) })
        },
        window: { addEventListener() {} },
        IrisScannerHUD: class { setState() {} setTarget() {} setLockProgress() {} },
        FaceGuide: { init() {}, update() {}, clear() {}, setBanner() {}, distanceState: () => ({ known: false }) },
        IrisLiveness: { async captureVerified() { attempts++; throw new Error('Không thấy rõ một khuôn mặt'); } },
        AbortController, setInterval() {}, console: { error() {} }
    });
    vm.runInContext(code, context);
    const frame = `latestVision = { timestamp: Date.now(), hasPerson: true, isOpenEye: true,
        eyePos: { x: 30, y: 30 }, isSteady: true };`;
    const ticks = `for (let i = 0; i < 5; i++) { ${frame} processVisionFrame(); }`;
    const settle = () => new Promise(resolve => setImmediate(resolve));
    vm.runInContext(ticks, context);
    await settle();
    assert.equal(attempts, 1);
    assert.equal(elements.get('btnScanNow').disabled, false);
    assert.match(elements.get('btnScanNow').innerHTML, /quét lại/i);
    assert.equal(elements.get('lockProgressText').textContent, '0%');
    assert.equal(elements.get('scanResultPanel').className, 'alert alert-warning small mb-3');
    assert.equal(elements.get('scanResultDetail').textContent,
        elements.get('scanStatusPill').textContent.split(': ').slice(1).join(': ').split(' Bấm ')[0]);
    assert.match(elements.get('scanStatusPill').textContent, /Không thấy rõ/);

    vm.runInContext(ticks, context);
    assert.equal(attempts, 1, 'the automatic tracker must not start a duplicate scan');
    assert.match(elements.get('scanStatusPill').textContent, /Không thấy rõ/);
    vm.runInContext(`latestVision = { timestamp: Date.now(), hasPerson: false };
        processVisionFrame(); processVisionFrame();`, context);
    assert.match(elements.get('scanStatusPill').textContent, /Không thấy rõ/);

    vm.runInContext(`latestVision = { timestamp: Date.now(), hasPerson: true, isOpenEye: true,
        eyePos: { x: 30, y: 30 }, isSteady: true };`, context);
    const retry = elements.get('btnScanNow').onclick;
    assert.equal(typeof retry, 'function');
    await retry();
    await settle();
    assert.equal(attempts, 2);
    assert.equal(elements.get('btnScanNow').disabled, false);
    assert.match(elements.get('scanStatusPill').textContent, /Không thấy rõ/);
});

test('biometric verification result stays visible and successful matches redirect immediately', async () => {
    const source = fs.readFileSync(path.join(__dirname, '../login.php'), 'utf8');
    const code = [...source.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)].at(-1)[1];
    async function runResult(result) {
        const elements = new Map();
        const timers = [];
        const redirects = [];
        let requests = 0;
        const context = vm.createContext({
            document: {
                getElementById(id) {
                    if (!elements.has(id)) elements.set(id, fakeElement({
                        checked: true, value: '12', disabled: false, innerHTML: 'Quét ngay', videoWidth: 640,
                        style: {}, dataset: { eyeInspection: '/api/inspect' },
                    getContext() { return { drawImage() {} }; },
                        addEventListener(type, callback) { this[`on${type}`] = callback; }
                    }));
                    return elements.get(id);
                },
                addEventListener() {},
                createElement: () => ({ getContext: () => ({}) })
            },
            window: { location: {}, addEventListener() {} },
            IrisScannerHUD: class { setState() {} setTarget() {} setLockProgress() {} },
            FaceGuide: { init() {}, update() {}, clear() {}, setBanner() {}, distanceState: () => ({ known: false }) },
            IrisLiveness: {
                async captureVerified() { return {blob: new Blob(['camera-frame']), proof: 'camera-proof'}; },
                async jsonRequest(url, options, timeout) {
                    assert.equal(url, 'verify_login.php');
                    assert.equal(timeout, 12000);
                    assert.equal(await options.body.get('eye_image').text(), 'camera-frame');
                    assert.equal(options.body.get('liveness_proof'), 'camera-proof');
                    requests++;
                    return result;
                }
            },
            Blob, FormData, AbortController, setInterval() {},
            setTimeout(callback, delay) { timers.push({ callback, delay }); return timers.length; },
            clearTimeout() {}, console: { error() {} }
        });
        context.window.location = new Proxy({}, { set(_target, key, value) { redirects.push([key, value]); return true; } });
        vm.runInContext(code, context);
        vm.runInContext(`latestVision = { timestamp: Date.now(), hasPerson: true,
            isOpenEye: true, eyePos: { x: 30, y: 30 }, isSteady: true };`, context);
        await vm.runInContext('captureAndVerify()', context);
        return { elements, timers, redirects, requests, context };
    }

    const rejected = await runResult({ status: 'error', message: 'Mống mắt không khớp' });
    assert.equal(rejected.requests, 1);
    assert.match(rejected.elements.get('scanStatusPill').textContent, /Mống mắt không khớp/);
    assert.match(rejected.elements.get('btnScanNow').innerHTML, /quét lại/i);
    assert.equal(rejected.timers.length, 0, 'failure text must not be cleared by a delayed timer');
    vm.runInContext('processVisionFrame()', rejected.context);
    assert.match(rejected.elements.get('scanStatusPill').textContent, /Mống mắt không khớp/);

    const accepted = await runResult({ status: 'success', user_name: 'Nguyen', redirect: 'dashboard.php' });

    assert.equal(accepted.timers.length, 1, 'chỉ một bộ hẹn giờ chuyển trang');
    assert.ok(accepted.timers[0].delay <= 1000, 'chuyển trang gần như ngay lập tức');
    accepted.timers[0].callback();
    assert.deepEqual(accepted.redirects, [['href', 'dashboard.php']]);
});

test('kiosk failure remains visible and no interval timer clears the outcome', async () => {
    const source = fs.readFileSync(path.join(__dirname, '../kiosk.php'), 'utf8');
    const code = [...source.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)].at(-1)[1];
    const elements = new Map();
    const timers = [];
    const context = vm.createContext({
        Date, Blob, FormData, AbortController,
        document: {
            getElementById(id) {
                if (!elements.has(id)) elements.set(id, fakeElement({
                    checked: true, value: '12', disabled: false, innerHTML: 'Quét ngay', videoWidth: 640,
                    srcObject: { getVideoTracks: () => [{ readyState: 'live' }] },
                    readyState: 4, style: {}, dataset: { eyeInspection: '/api/inspect' },
                    getContext() { return { drawImage() {} }; }, addEventListener() {}
                }));
                return elements.get(id);
            },
            addEventListener() {},
            createElement: () => ({ getContext: () => ({}) })
        },
        window: { addEventListener() {} },
        IrisScannerHUD: class { setState() {} setTarget() {} setLockProgress() {} },
        FaceGuide: { init() {}, update() {}, clear() {}, setBanner() {}, distanceState: () => ({ known: false }) },
        IrisLiveness: {
            async captureVerified() { return {blob: new Blob(['camera']), proof: 'camera-proof'}; },
            async jsonRequest() { return { status: 'denied', message: 'Hồ sơ không khớp' }; }
        },
        setInterval() {},
        setTimeout(callback, delay) { timers.push({ callback, delay }); return timers.length; },
        clearTimeout() {}, console: { error() {} }
    });
    vm.runInContext(code, context);
    vm.runInContext(`latestVision = { timestamp: Date.now(), hasPerson: true,
        isOpenEye: true, eyePos: { x: 20, y: 20 }, isSteady: true };`, context);
    await vm.runInContext('performScan()', context);
    assert.match(elements.get('kioskStatusPill').textContent, /Hồ sơ không khớp/);
    assert.match(elements.get('btnManualScan').innerHTML, /quét lại/i);
    assert.equal(elements.get('btnManualScan').disabled, false);
    assert.match(elements.get('doorTitle').textContent, /CHẶN TRUY CẬP|TỪ CHỐI/);
    assert.equal(timers.length, 0, 'denied result must not be cleared or delayed');
    vm.runInContext('processVisionFrame()', context);
    assert.match(elements.get('kioskStatusPill').textContent, /Hồ sơ không khớp/);
});

test('kiosk verifies 1:1: sends the typed employee code and never scans without one', async () => {
    const source = fs.readFileSync(path.join(__dirname, '../kiosk.php'), 'utf8');
    const code = [...source.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)].at(-1)[1];
    const elements = new Map();
    const sent = [];
    let captures = 0;
    const context = vm.createContext({
        Date, Blob, FormData, AbortController,
        document: {
            getElementById(id) {
                if (!elements.has(id)) elements.set(id, fakeElement({
                    checked: true, value: id === 'employeeCode' ? '' : '1', disabled: false, innerHTML: '',
                    style: {}, dataset: { eyeInspection: '/api/inspect' }, focus() {}, addEventListener() {},
                    getContext() { return { drawImage() {} }; }
                }));
                return elements.get(id);
            },
            addEventListener() {},
            createElement: () => ({ getContext: () => ({}) })
        },
        window: { addEventListener() {} },
        IrisScannerHUD: class { setState() {} setTarget() {} setLockProgress() {} },
        FaceGuide: { init() {}, update() {}, clear() {}, setBanner() {}, distanceState: () => ({ known: false }) },
        IrisLiveness: {
            async captureVerified() { captures++; return {blob: new Blob(['camera']), proof: 'p'}; },
            async jsonRequest(url, options) { sent.push(options.body.get('employee_code')); return { status: 'denied', message: 'x' }; }
        },
        setInterval() {}, setTimeout() {}, clearTimeout() {}, console: { error() {} }
    });
    vm.runInContext(code, context);
    await vm.runInContext('performScan()', context);
    assert.equal(captures, 0, 'chưa nhập mã thì không mở camera kiểm tra, không gọi AI');
    assert.match(elements.get('doorTitle').textContent, /MÃ NHÂN VIÊN/);
    elements.get('employeeCode').value = ' EMP12 ';
    await vm.runInContext('performScan()', context);
    assert.deepEqual(sent, ['EMP12']);
    assert.equal(elements.get('employeeCode').value, '', 'kiosk dùng chung: xóa mã sau mỗi lượt');
});

test('camera picker prefers the real webcam over Iriun and remembers a manual choice', async () => {
    const store = new Map();
    const devices = [
        { kind: 'videoinput', deviceId: 'iriun', label: 'Iriun Webcam' },
        { kind: 'videoinput', deviceId: 'hd', label: 'HD Webcam (04f2:b6dd)' },
        { kind: 'audioinput', deviceId: 'mic', label: 'Microphone' },
    ];
    const opened = [];
    const track = id => ({ stop() {}, getSettings: () => ({ deviceId: id }) });
    const context = {
        localStorage: { getItem: k => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) },
        navigator: { mediaDevices: {
            async enumerateDevices() { return devices; },
            async getUserMedia(c) {

                const id = c.video.deviceId ? c.video.deviceId.exact : 'iriun';
                opened.push(id);
                return { getTracks: () => [track(id)], getVideoTracks: () => [track(id)] };
            }
        } },
        document: { createElement: () => ({}) },
    };
    context.window = context;
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/camera_picker.js'), 'utf8'), context);
    const cam = context.IrisCamera;

    let r = await cam.open(null);
    assert.equal(r.deviceId, 'hd', 'mặc định dùng webcam thật');
    assert.deepEqual(opened, ['hd']);
    assert.equal(r.devices.length, 2, 'chỉ liệt kê camera');
    assert.match(cam.describe(devices[0], 0), /Iriun/);

    r = await cam.open('iriun');
    assert.equal(r.deviceId, 'iriun', 'vẫn chọn được Iriun');
    opened.length = 0;
    r = await cam.open(null);
    assert.equal(r.deviceId, 'iriun', 'nhớ lựa chọn của người dùng');

    store.clear();
    assert.equal(cam.preferred([{ deviceId: 'only', label: 'Iriun Webcam' }], null), 'only', 'chỉ có Iriun thì dùng Iriun');
    assert.equal(cam.preferred([], null), null);
});

test('camera picker lists an IR camera, never picks it by default, and opens it when it only offers low resolution', async () => {
    const devices = [
        { kind: 'videoinput', deviceId: 'ir', label: 'Lenovo 510 IR Camera' },
        { kind: 'videoinput', deviceId: 'rgb', label: 'Lenovo 510 RGB Camera' },
    ];
    const calls = [];
    const track = id => ({ stop() {}, getSettings: () => ({ deviceId: id }) });
    const context = {
        localStorage: { getItem: () => null, setItem() {} },
        navigator: { mediaDevices: {
            async enumerateDevices() { return devices; },
            async getUserMedia(c) {
                const id = c.video.deviceId ? c.video.deviceId.exact : 'rgb';
                calls.push({ id, min: !!(c.video.width && c.video.width.min) });
                if (id === 'ir' && c.video.width && c.video.width.min) {
                    const e = new Error('too small'); e.name = 'OverconstrainedError'; throw e;
                }
                return { getTracks: () => [track(id)], getVideoTracks: () => [track(id)] };
            }
        } },
        document: { createElement: () => ({}) },
    };
    context.window = context;
    vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../assets/js/camera_picker.js'), 'utf8'), context);
    const cam = context.IrisCamera;
    assert.equal(cam.preferred(devices, null), 'rgb', 'không tự chọn camera hồng ngoại');
    assert.equal(cam.preferred([devices[0]], null), 'ir', 'chỉ có IR thì vẫn dùng được');
    assert.match(cam.describe(devices[0], 0), /hồng ngoại/);
    assert.equal(cam.isInfrared({ label: 'Integrated IR Camera' }), true);
    assert.equal(cam.isInfrared({ label: 'HD User Facing' }), false);
    const r = await cam.open('ir');
    assert.equal(r.deviceId, 'ir', 'mở được camera IR dù độ phân giải thấp');
    assert.deepEqual(calls.map(c => [c.id, c.min]), [['ir', true], ['ir', false]], 'thử lại không ràng buộc kích thước');
});

test('IR camera: fast path returns the proof for the last uploaded frame, with no blink challenge', async () => {
    const urls = [];
    let last;
    const { context, video } = setup('active_liveness.js', async (url, options) => {
        urls.push(url);
        last = options.body.get('f3');
        return {ok: true, json: async () => ({fast: true, proof: 'ir-proof', message: 'ok'})};
    });
    video.srcObject.irBridge = true;
    video.dataset = {eyeInspection: 'http://localhost:8000/api/inspect'};
    const shown = [];
    const result = await context.window.IrisLiveness.captureVerified(video, new AbortController().signal, t => shown.push(t));
    assert.deepEqual(urls, ['ai_proxy.php?action=liveness%2Fir']);
    assert.equal(result.proof, 'ir-proof');
    assert.equal(await result.blob.text(), await last.text());
});

test('IR camera: when the server says not fast, the blink challenge still runs', async () => {
    const urls = [];
    let frames = 0;
    const { context, video } = setup('active_liveness.js', async url => {
        urls.push(url);
        let result;
        if (url.endsWith('liveness%2Fir')) result = {fast: false, reason: 'uncalibrated'};
        else if (url.endsWith('liveness%2Fstart')) result = {session_id: 's'};
        else result = ++frames === 2 ? {done: true, proof: 'blink-proof'} : {done: false};
        return {ok: true, json: async () => result};
    });
    video.srcObject.irBridge = true;
    video.dataset = {eyeInspection: 'http://localhost:8000/api/inspect'};
    const result = await context.window.IrisLiveness.captureVerified(video, new AbortController().signal, () => {});
    assert.equal(urls[0], 'ai_proxy.php?action=liveness%2Fir');
    assert.ok(urls.includes('ai_proxy.php?action=liveness%2Fstart'));
    assert.equal(result.proof, 'blink-proof');
});

test('IR fast path error also falls back to the blink challenge', async () => {
    let frames = 0;
    const { context, video } = setup('active_liveness.js', async url => {
        if (url.endsWith('liveness%2Fir')) throw new Error('network');
        const result = url.endsWith('liveness%2Fstart') ? {session_id: 's'} : (++frames === 2 ? {done: true, proof: 'p2'} : {done: false});
        return {ok: true, json: async () => result};
    });
    video.srcObject.irBridge = true;
    video.dataset = {eyeInspection: 'http://localhost:8000/api/inspect'};
    const result = await context.window.IrisLiveness.captureVerified(video, new AbortController().signal, () => {});
    assert.equal(result.proof, 'p2');
});
