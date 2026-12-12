<?php
if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("Chỉ chạy từ dòng lệnh.\n");
}
require_once __DIR__ . '/../config.php';
require_once __DIR__ . '/../includes/biometric_store.php';

$mode = $argv[1] ?? '';
$find = $pdo->prepare('SELECT emp_id FROM employees WHERE email = ?');

if ($mode === 'add') {
    $file = __DIR__ . '/../../ai_service/results/test_employees/templates.json';
    if (!is_file($file)) {
        exit("Chưa có $file. Chạy ai_service/experiments/test_employees.py trước.\n");
    }
    foreach (json_decode(file_get_contents($file), true) as $person) {
        $email = strtolower($person['code']) . '@test.invalid';
        $valid = iris_validate_templates($person['templates']);
        $find->execute([$email]);
        $empId = (int)$find->fetchColumn();
        if (!$empId) {
            $pdo->prepare('INSERT INTO employees (full_name, email, role, allowed_lab_id) VALUES (?, ?, ?, 1)')
                ->execute(['[TEST] ' . $person['code'], $email, 'Researcher']);
            $empId = (int)$pdo->lastInsertId();
        }
        iris_save_templates($pdo, $empId, $valid);
        echo "EMP$empId  [TEST] {$person['code']}  " . count($valid) . " mẫu\n";
    }
} elseif ($mode === 'remove') {
    $ids = $pdo->query("SELECT emp_id FROM employees WHERE email LIKE '%@test.invalid'")->fetchAll(PDO::FETCH_COLUMN);
    foreach ($ids as $id) {
        iris_delete_employee($pdo, (int)$id);
    }
    echo 'Đã xóa ' . count($ids) . " nhân viên thử.\n";
} else {
    exit("Dùng: php test_employees.php add|remove\n");
}
$sync = iris_try_sync_store($pdo);
echo $sync['ok'] ? "Đã đồng bộ cho dịch vụ AI.\n" : "Chưa đồng bộ được; chạy rebuild_biometric_store.php.\n";
