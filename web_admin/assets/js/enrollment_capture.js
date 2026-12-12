
window.IrisEnrollment = (() => {
    async function snapshot(video) {
        if (!video.srcObject || video.readyState < 2 || !video.videoWidth) {
            throw new Error('Camera chưa sẵn sàng. Chờ hình ảnh rồi chụp lại.');
        }
        const canvas = document.createElement('canvas');
        canvas.width = video.videoWidth;
        canvas.height = video.videoHeight;
        canvas.getContext('2d').drawImage(video, 0, 0);
        const blob = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', .95));
        if (!blob) throw new Error('Không chụp được ảnh camera. Hãy thử lại.');
        return blob;
    }

    async function inspect(blob, apiBase) {
        const form = new FormData();
        form.append('file', blob, 'enrollment.jpg');
        form.append('mode', 'enroll');
        const response = await fetch(`${apiBase.replace(/\/$/, '')}/inspect`, {
            method: 'POST', body: form, signal: AbortSignal.timeout(12000)
        });
        if (response.status === 404) throw new Error('Dịch vụ AI đang thiếu API kiểm tra ảnh mắt (404). Chạy bộ cập nhật trong đúng thư mục dự án rồi khởi động lại hệ thống.');
        const result = await response.json();
        if (!response.ok) throw new Error(result.message || result.detail || `AI HTTP ${response.status}`);
        return result;
    }

    async function capture(video, apiBase, onProgress = () => {}) {
        let message = 'Giữ yên để camera lấy nét; không cần dí sát mắt vào camera.';

        for (let attempt = 0; attempt < 3; attempt++) {
            const blob = await snapshot(video);
            const result = await inspect(blob, apiBase);
            if (result.capture_ready) return { blob, result };
            message = result.message || message;
            onProgress(message);
            if (attempt < 2) await new Promise(resolve => setTimeout(resolve, 350));
        }
        throw new Error(message);
    }
    return { snapshot, inspect, capture };
})();
