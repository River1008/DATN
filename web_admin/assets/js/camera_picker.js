
(function (global) {
    const STORAGE_KEY = 'iris_camera_device_id';
    const VIRTUAL = /iriun|droidcam|obs|virtual|epoccam|camo\b|manycam|xsplit|snap camera|nvidia broadcast|ndi/i;

    const INFRARED = /\bIR\b|infrared|hồng ngoại|windows hello/i;

    const BRIDGE_ID = 'ir-bridge';
    const BRIDGE_URL = 'http://127.0.0.1:8765';

    async function bridgeDevice() {
        try {
            const ctl = new AbortController();
            const timer = setTimeout(() => ctl.abort(), 700);
            const res = await fetch(BRIDGE_URL + '/status', { signal: ctl.signal, cache: 'no-store' });
            clearTimeout(timer);
            const st = await res.json();
            if (!st || !st.available) return null;
            return { deviceId: BRIDGE_ID, kind: 'videoinput', label: (st.device || 'Camera IR') + ' (hồng ngoại, cầu nối)', bridge: true };
        } catch (e) { return null; }
    }

    async function openBridge() {
        const canvas = document.createElement('canvas');
        canvas.width = 640; canvas.height = 480;
        const ctx = canvas.getContext('2d');
        let alive = true;
        const first = await fetchFrame();
        if (!first) throw new Error('Cầu nối camera hồng ngoại không trả ảnh. Hãy chạy CAM_IR.bat và đóng ứng dụng khác đang dùng camera IR.');
        draw(first);
        const stream = canvas.captureStream(15);
        const track = stream.getVideoTracks()[0];
        const origStop = track.stop.bind(track);
        track.stop = () => { alive = false; origStop(); };
        (async () => {
            while (alive) {

                if (document.hidden) { await new Promise(r => setTimeout(r, 500)); continue; }
                const bmp = await fetchFrame();
                if (!alive) break;
                if (bmp) draw(bmp); else await new Promise(r => setTimeout(r, 300));
            }
        })();
        stream.irBridge = true;
        return stream;

        async function fetchFrame() {
            try {
                const res = await fetch(BRIDGE_URL + '/frame.jpg?t=' + Date.now(), { cache: 'no-store' });
                if (!res.ok) return null;
                return await createImageBitmap(await res.blob());
            } catch (e) { return null; }
        }
        function draw(bmp) {
            if (canvas.width !== bmp.width || canvas.height !== bmp.height) { canvas.width = bmp.width; canvas.height = bmp.height; }
            ctx.drawImage(bmp, 0, 0);
            if (bmp.close) bmp.close();
        }
    }

    function isInfrared(device) {
        return !!(device && device.bridge) || INFRARED.test((device && device.label) || '');
    }

    function isVirtual(device) {
        return VIRTUAL.test((device && device.label) || '');
    }

    function describe(device, index) {
        const label = device.label || `Camera ${index + 1}`;
        if (/iriun/i.test(label)) return `${label} (điện thoại qua Iriun)`;
        if (isInfrared(device)) return `${label} (hồng ngoại)`;
        return isVirtual(device) ? `${label} (camera ảo)` : label;
    }

    function saved() {
        try { return global.localStorage ? global.localStorage.getItem(STORAGE_KEY) : null; } catch (e) { return null; }
    }

    function remember(deviceId) {
        try { if (global.localStorage && deviceId) global.localStorage.setItem(STORAGE_KEY, deviceId); } catch (e) {}
    }

    function preferred(videoDevices, savedId) {
        if (!videoDevices.length) return null;

        if (global.IrisCamera && global.IrisCamera.preferRgb) {
            const rgb = videoDevices.filter(d => !d.bridge && !isInfrared(d));
            const kept = rgb.find(d => d.deviceId && d.deviceId === savedId) || rgb.find(d => !isVirtual(d)) || rgb[0];
            if (kept) return kept.deviceId || null;
        }

        const bridge = videoDevices.find(d => d.bridge);
        if (bridge) return bridge.deviceId;
        const stored = videoDevices.find(d => d.deviceId && d.deviceId === savedId);
        if (stored) return stored.deviceId;
        const real = videoDevices.find(d => !isVirtual(d) && !isInfrared(d));
        return (real || videoDevices[0]).deviceId || null;
    }

    async function listVideo() {
        const devices = await navigator.mediaDevices.enumerateDevices();
        const list = devices.filter(d => d.kind === 'videoinput');
        const bridge = await bridgeDevice();
        if (bridge) list.push(bridge);
        return list;
    }

    function activeId(stream) {
        const track = stream && stream.getVideoTracks ? stream.getVideoTracks()[0] : null;
        const settings = track && track.getSettings ? track.getSettings() : {};
        return settings.deviceId || null;
    }

    async function open(requestedId, size) {
        const base = Object.assign({ width: { ideal: 1280, min: 640 }, height: { ideal: 720, min: 480 } }, size || {});
        if (requestedId === BRIDGE_ID) {
            const stream = await openBridge();
            remember(BRIDGE_ID);
            return { stream, devices: await listVideo().catch(() => []), deviceId: BRIDGE_ID };
        }
        const withId = id => ({ audio: false, video: Object.assign({}, base, { deviceId: { exact: id } }) });
        let target = requestedId || null;
        if (!target) {

            const before = await listVideo().catch(() => []);
            if (before.some(d => d.label)) target = preferred(before, saved());
        }

        const openDevice = async id => {
            if (id === BRIDGE_ID) return openBridge();
            try {
                return await navigator.mediaDevices.getUserMedia(withId(id));
            } catch (e) {
                if (e && e.name === 'OverconstrainedError') {
                    return await navigator.mediaDevices.getUserMedia({ audio: false, video: { deviceId: { exact: id } } });
                }
                throw e;
            }
        };
        let stream = target ? await openDevice(target) : await navigator.mediaDevices.getUserMedia({ audio: false, video: base });
        let devices = await listVideo().catch(() => []);
        if (!target) {
            const best = preferred(devices, saved());
            if (best && best !== activeId(stream)) {
                stream.getTracks().forEach(t => t.stop());
                stream = await openDevice(best);
            }
        }
        if (requestedId) remember(requestedId);
        return { stream, devices, deviceId: activeId(stream) || target };
    }

    function fill(select, devices, currentId) {
        if (!select) return;
        select.innerHTML = '';
        devices.forEach((d, i) => {
            const opt = document.createElement('option');
            opt.value = d.deviceId;
            opt.text = describe(d, i);
            if (d.deviceId === currentId) opt.selected = true;
            select.appendChild(opt);
        });
        if (currentId) select.value = currentId;
    }

    global.IrisCamera = { BRIDGE_ID, open, fill, preferred, isVirtual, isInfrared, describe, remember, STORAGE_KEY };
})(typeof window !== 'undefined' ? window : globalThis);
