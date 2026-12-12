<?php
require_once __DIR__ . '/../includes/security_audit.php';

$passed = 0;
function check($cond, $name) {
    global $passed;
    if (!$cond) { throw new RuntimeException('FAIL: ' . $name); }
    $passed++;
}

check(iris_percentile([], 95) === null, 'Không có dữ liệu -> null (không bịa)');
check(iris_percentile([5], 95) === 5.0, 'Một giá trị');
check(abs(iris_percentile(range(1, 100), 95) - 95.05) < 1e-9, 'P95 nội suy tuyến tính');
check(iris_percentile([100, 1, 50], 50) === 50.0, 'Không phụ thuộc thứ tự');

$pdo = new PDO('sqlite::memory:', null, null, [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
$pdo->exec('CREATE TABLE access_logs (access_time TEXT, lab_id INT, emp_id INT, action TEXT, confidence_score REAL,
            match_method TEXT, ai_reason TEXT, full_name TEXT, pipeline_json TEXT)');
$now = date('Y-m-d H:i:s');
$ins = $pdo->prepare('INSERT INTO access_logs VALUES (?, 1, ?, ?, ?, ?, ?, ?, ?)');
$ins->execute([$now, 3, 'ENTRY_GRANTED', 88.123, 'IRIS', 'Chào mừng Lê Trường Giang', 'Lê Trường Giang', '{"crop_img":"data:image/jpeg"}']);
$ins->execute([$now, null, 'ENTRY_DENIED', 40, 'IRIS', 'Không khớp', null, null]);
$ins->execute([$now, 1, 'ENTRY_GRANTED', 100, 'PASSWORD', 'Đăng nhập', null, null]);
$ins->execute([date('Y-m-d H:i:s', time() - 30 * 86400), 3, 'ENTRY_DENIED', 10, 'IRIS', 'cũ', null, null]);

$records = iris_audit_records($pdo, 168, 500);
check(count($records) === 3, 'Chỉ lấy trong cửa sổ thời gian');
$json = json_encode($records, JSON_UNESCAPED_UNICODE);
check(!str_contains($json, 'Giang') && !str_contains($json, 'data:image'), 'Không gửi họ tên, lý do tự do hay ảnh');
check($records[0]['matched'] === 'NV#3' || $records[1]['matched'] === 'NV#3', 'Mã nhân viên dạng NV#');
check(!array_key_exists('matched', $records[1]) || $records[1]['matched'] !== null, 'Không có trường null');

$m = iris_dashboard_metrics($pdo, 7);
check($m['total_scans'] === 2 && $m['denied'] === 1, 'Không tính đăng nhập mật khẩu vào lượt quét');
check($m['denial_rate'] === 50.0, 'Tỷ lệ từ chối');
check($m['latency_p95_ms'] === null && $m['model_active'] === null, 'CSDL chưa migration v4 -> null, không bịa');

echo "security_audit.test.php: $passed passed\n";
