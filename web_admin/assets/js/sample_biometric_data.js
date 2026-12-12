
(function () {
    function placeholder(label, note) {
        const text = String(label || 'Ảnh').replace(/[<>&"]/g, '');
        const sub = String(note || 'Không lưu ảnh – bảo vệ dữ liệu sinh trắc học').replace(/[<>&"]/g, '');
        const svg = '<svg xmlns="http://www.w3.org/2000/svg" width="512" height="160" viewBox="0 0 512 160">'
            + '<rect width="512" height="160" fill="#1e293b"/>'
            + '<rect x="6" y="6" width="500" height="148" fill="none" stroke="#475569" stroke-dasharray="8 6"/>'
            + '<text x="256" y="70" fill="#cbd5e1" font-family="Arial" font-size="18" text-anchor="middle">' + text + '</text>'
            + '<text x="256" y="100" fill="#94a3b8" font-family="Arial" font-size="13" text-anchor="middle">'
            + sub + '</text></svg>';
        return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    }
    window.SAMPLE_BIOMETRIC_ASSETS = {
        placeholder: placeholder,
        crop: placeholder('Ảnh vùng mắt'),
        hough: placeholder('Ảnh khoanh vùng Hough'),
        strip: placeholder('Dải chuẩn hóa Daugman')
    };
})();
