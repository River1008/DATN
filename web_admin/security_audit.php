<?php
require_once __DIR__ . '/auth_guard.php';
require_admin();
require_once __DIR__ . '/config.php';
require_once __DIR__ . '/includes/security_audit.php';

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

function audit_fail(int $code, string $message): void {
    http_response_code($code);
    echo json_encode(['status' => 'error', 'message' => $message], JSON_UNESCAPED_UNICODE);
    exit;
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    audit_fail(405, 'Chỉ chấp nhận POST.');
}
$token = $_POST['csrf_token'] ?? '';
if (!is_string($token) || empty($_SESSION['csrf_token']) || !hash_equals($_SESSION['csrf_token'], $token)) {
    audit_fail(403, 'Phiên làm việc không hợp lệ, tải lại trang rồi thử lại.');
}
$hours = (int)($_POST['hours'] ?? 168);
$hours = max(1, min(24 * 90, $hours));

$records = iris_audit_records($pdo, $hours, 500);
if (!$records) {
    audit_fail(400, "Không có nhật ký nào trong $hours giờ qua để phân tích.");
}
if (!function_exists('curl_init')) {
    audit_fail(503, 'PHP thiếu cURL.');
}

$ch = curl_init(API_BASE_URL . '/security-audit');
curl_setopt_array($ch, [
    CURLOPT_POST => true,
    CURLOPT_POSTFIELDS => json_encode(['logs' => $records], JSON_UNESCAPED_UNICODE),
    CURLOPT_HTTPHEADER => ['Content-Type: application/json'],
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_CONNECTTIMEOUT => 2,
    CURLOPT_TIMEOUT => 20,
]);
$body = curl_exec($ch);
$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);
if ($body === false || !$status) {
    audit_fail(503, 'Dịch vụ AI (cổng 8000) chưa chạy nên chưa lập được báo cáo.');
}
$resp = json_decode($body, true);
if ($status !== 200 || !is_array($resp) || ($resp['status'] ?? '') !== 'success' || !is_array($resp['report'] ?? null)) {
    audit_fail(502, is_array($resp) && !empty($resp['message']) ? (string)$resp['message'] : 'Dịch vụ AI trả về dữ liệu không hợp lệ.');
}

$times = array_column($records, 'time');
$reportId = iris_save_security_report($pdo, $resp, count($records), min($times), max($times),
    (string)($_SESSION['user_name'] ?? 'admin'));

echo json_encode([
    'status' => 'success',
    'report_id' => $reportId,
    'source' => $resp['source'] ?? null,
    'model' => $resp['model'] ?? null,
    'warning' => $resp['warning'] ?? null,
    'records' => count($records),
    'window' => ['from' => min($times), 'to' => max($times)],
    'latency_ms' => $resp['latency_ms'] ?? null,
    'report' => $resp['report'],
], JSON_UNESCAPED_UNICODE);
