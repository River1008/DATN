<?php
if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("Chỉ chạy từ dòng lệnh.\n");
}
require_once __DIR__ . '/../config.php';
require_once __DIR__ . '/../includes/biometric_store.php';

$entries = iris_store_entries($pdo);
$path = IRIS_BIOMETRIC_FILE;
$current = is_file($path) ? json_decode(file_get_contents($path), true) : null;

$currentKeys = is_array($current) ? array_keys($current) : [];
$expectedKeys = array_keys($entries);
$missing = array_diff($expectedKeys, $currentKeys);
$extra = array_diff($currentKeys, $expectedKeys);

echo "MySQL (nhân viên ACTIVE, mẫu ACTIVE): " . count($entries) . " mẫu\n";
echo "File JSON hiện tại ($path): " . (is_array($current) ? count($current) . ' mẫu' : 'không đọc được') . "\n";
echo "Thiếu trong JSON: " . (count($missing) ? implode(', ', $missing) : 'không') . "\n";
echo "Thừa trong JSON (đã xóa/khóa trong MySQL): " . (count($extra) ? implode(', ', $extra) : 'không') . "\n";

if (in_array('--check', $argv, true)) {
    exit(count($missing) || count($extra) || !is_array($current) ? 1 : 0);
}
iris_write_store_atomic($path, $entries);
echo "Đã dựng lại bộ đệm JSON từ MySQL.\n";
