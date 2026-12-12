<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
$action = $_GET['action'] ?? '';
if ($_SERVER['REQUEST_METHOD'] !== 'POST' || !in_array($action, ['inspect', 'liveness/start', 'liveness/frame', 'liveness/ir', 'iris/inspect'], true)) {
    http_response_code(400);
    echo json_encode(['message' => 'Yêu cầu kiểm tra camera không hợp lệ.']);
    exit;
}
if (!function_exists('curl_init')) {
    http_response_code(503);
    echo json_encode(['message' => 'PHP thiếu cURL. Chạy lại bộ cài để kiểm tra môi trường.']);
    exit;
}
$fields = [];
foreach (['mode', 'session_id'] as $key) {
    if (isset($_POST[$key]) && is_string($_POST[$key])) $fields[$key] = $_POST[$key];
}
foreach (['file', 'f1', 'f2', 'f3'] as $name) {
    if (!isset($_FILES[$name])) continue;
    $file = $_FILES[$name];
    if ($file['error'] !== UPLOAD_ERR_OK || $file['size'] > 8 * 1024 * 1024 || !is_uploaded_file($file['tmp_name'])) {
        http_response_code(400);
        echo json_encode(['message' => 'Không tải được khung hình camera hoặc ảnh quá lớn.']);
        exit;
    }
    $fields[$name] = new CURLFile($file['tmp_name'], 'image/jpeg', 'camera.jpg');
}
$ch = curl_init('http://127.0.0.1:8000/api/' . $action);
curl_setopt_array($ch, [CURLOPT_POST => true, CURLOPT_POSTFIELDS => $fields,
    CURLOPT_RETURNTRANSFER => true, CURLOPT_CONNECTTIMEOUT => 2, CURLOPT_TIMEOUT => 6]);
$body = curl_exec($ch);
$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);
if ($body === false || !$status) {
    http_response_code(503);
    echo json_encode(['message' => 'Dịch vụ AI chưa chạy hoặc mất kết nối ở cổng 8000. Mở START_SYSTEM.bat trong thư mục dự án, chờ AI sẵn sàng rồi quét lại.']);
    exit;
}
if (!is_array(json_decode($body, true))) {
    http_response_code(502);
    echo json_encode(['message' => 'Dịch vụ AI phản hồi sai định dạng. Khởi động lại IRIS bằng START_SYSTEM.bat.']);
    exit;
}
http_response_code($status);
echo $body;
