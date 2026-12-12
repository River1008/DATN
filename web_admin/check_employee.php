<?php
require_once __DIR__ . '/includes/http_security.php';
iris_send_security_headers();
iris_session_start();
iris_reject_cross_site_write();

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/includes/access_log.php';

header('Content-Type: application/json; charset=utf-8');
if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    http_response_code(405);
    echo json_encode(['ok' => false, 'message' => 'Yêu cầu không hợp lệ.']);
    exit;
}
try {
    $claim = iris_claimed_employee($pdo, $_POST['employee_code'] ?? '');
    echo json_encode(['ok' => !isset($claim['error']), 'message' => $claim['error'] ?? ''], JSON_UNESCAPED_UNICODE);
} catch (Throwable $e) {
    error_log('check_employee: ' . $e->getMessage());
    http_response_code(500);
    echo json_encode(['ok' => false, 'message' => 'Không kiểm tra được mã nhân viên.'], JSON_UNESCAPED_UNICODE);
}
