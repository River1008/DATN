<?php
require_once __DIR__ . '/auth_guard.php';
require_admin();
require_once __DIR__ . '/config.php';
require_once __DIR__ . '/includes/biometric_store.php';
header('Content-Type: application/json');

$data = json_decode(file_get_contents('php://input'), true);
$emp_id = filter_var($data['emp_id'] ?? null, FILTER_VALIDATE_INT, ['options' => ['min_range' => 1]]);

if (!$emp_id) {
    http_response_code(400);
    echo json_encode(['success' => false, 'error' => 'Thiếu mã nhân viên']);
    exit;
}

try {
    $validTemplates = iris_validate_templates($data['templates'] ?? null);
} catch (RuntimeException $e) {
    http_response_code(400);
    echo json_encode(['success' => false, 'error' => $e->getMessage()]);
    exit;
}

try {
    $exists = $pdo->prepare('SELECT emp_id FROM employees WHERE emp_id = ?');
    $exists->execute([$emp_id]);
    if (!$exists->fetchColumn()) {
        http_response_code(404);
        echo json_encode(['success' => false, 'error' => 'Không tìm thấy nhân viên']);
        exit;
    }

    iris_save_templates($pdo, $emp_id, $validTemplates);
    $sync = iris_try_sync_store($pdo);

    echo json_encode([
        'success' => true,
        'synced' => $sync['ok'],
        'message' => $sync['ok']
            ? 'Lưu sinh trắc thành công'
            : 'Đã lưu mẫu vào CSDL nhưng chưa đồng bộ được cho AI. Chạy tools/rebuild_biometric_store.php rồi thử lại.',
    ]);
} catch (Throwable $e) {
    http_response_code(500);
    echo json_encode(['success' => false, 'error' => $e->getMessage()]);
}
