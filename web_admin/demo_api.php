<?php
require_once __DIR__ . '/auth_guard.php';
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
if (!is_admin()) {
    http_response_code(403);
    echo json_encode(['status' => 'error', 'message' => 'Cần đăng nhập quản trị.'], JSON_UNESCAPED_UNICODE);
    exit;
}
$post = $_SERVER['REQUEST_METHOD'] === 'POST';
$ch = curl_init('http://127.0.0.1:8000/api/demo/' . ($post ? 'verify' : 'people'));
curl_setopt_array($ch, [CURLOPT_RETURNTRANSFER => true, CURLOPT_CONNECTTIMEOUT => 2, CURLOPT_TIMEOUT => 30]);
if ($post) {
    curl_setopt_array($ch, [CURLOPT_POST => true, CURLOPT_POSTFIELDS => http_build_query([
        'code' => (int)($_POST['code'] ?? 0), 'no' => (int)($_POST['no'] ?? 0), 'eye' => (string)($_POST['eye'] ?? ''),
        'method' => (string)($_POST['method'] ?? 'cnn')])]);
}
$body = curl_exec($ch);
$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);
if ($body === false || !$status || !is_array(json_decode($body, true))) {
    http_response_code(503);
    echo json_encode(['status' => 'error', 'message' => 'Dịch vụ AI chưa chạy ở cổng 8000.'], JSON_UNESCAPED_UNICODE);
    exit;
}
http_response_code($status);
echo $body;
