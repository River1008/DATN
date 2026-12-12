<?php
if (PHP_SAPI !== 'cli') {
    require_once __DIR__ . '/auth_guard.php';
    require_admin();
}
require_once 'config.php';

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $allowedTypes = ['READ', 'WRITE', 'ADMIN', 'FULL'];
    if (!in_array($_POST['permission_type'] ?? '', $allowedTypes, true) || intval($_POST['lab_id'] ?? 0) <= 0 || intval($_POST['emp_id'] ?? 0) <= 0) {
        http_response_code(400);
        echo json_encode(['success' => false, 'message' => 'Dữ liệu quyền không hợp lệ.']);
        exit;
    }
    $stmt = $pdo->prepare("
        INSERT INTO lab_permissions (lab_id, emp_id, permission_type, granted_by)
        VALUES (?, ?, ?, ?)
        ON DUPLICATE KEY UPDATE permission_type = VALUES(permission_type)
    ");
    $stmt->execute([
        intval($_POST['lab_id']),
        intval($_POST['emp_id']),
        $_POST['permission_type'],
        $_SESSION['admin_id'] ?? 1
    ]);
    echo json_encode(['success' => true]);
}

if ($_SERVER['REQUEST_METHOD'] === 'DELETE' && isset($_GET['delete'])) {
    $pdo->exec("DELETE FROM lab_permissions WHERE permission_id = " . intval($_GET['delete']));
    echo json_encode(['success' => true]);
}
?>
