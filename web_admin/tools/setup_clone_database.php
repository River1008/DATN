<?php
if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("Chỉ chạy từ dòng lệnh.\n");
}
require_once __DIR__ . '/../includes/runtime_config.php';

$target = DB_NAME;
if ($target === 'iris_lab_security' || !preg_match('/^[A-Za-z0-9_]+$/', $target)) {
    exit("Từ chối: DB_NAME phải là CSDL riêng của bản sửa (hiện tại: $target).\n");
}
$mysql = getenv('IRIS_MYSQL_BIN') ?: 'C:/xampp/mysql/bin/mysql.exe';
if (!is_file($mysql)) {
    exit("Không tìm thấy $mysql (đặt biến môi trường IRIS_MYSQL_BIN).\n");
}
$root = dirname(__DIR__, 2);

function run_sql($mysql, $database, $sql, $force = false) {
    $args = [$mysql, '-h', DB_HOST, '-P', DB_PORT, '-u', DB_USER, '--default-character-set=utf8mb4'];
    if (DB_PASS !== '') {
        $args[] = '-p' . DB_PASS;
    }
    if ($force) {
        $args[] = '--force';
    }
    if ($database) {
        $args[] = $database;
    }
    $proc = proc_open($args, [0 => ['pipe', 'r'], 1 => ['pipe', 'w'], 2 => ['pipe', 'w']], $pipes);
    fwrite($pipes[0], $sql);
    fclose($pipes[0]);
    $out = stream_get_contents($pipes[1]);
    $err = stream_get_contents($pipes[2]);
    $code = proc_close($proc);
    return [$code, trim($out . "\n" . $err)];
}

$steps = [];
[$code, $log] = run_sql($mysql, null, "CREATE DATABASE IF NOT EXISTS `$target` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;");
if ($code !== 0) {
    exit("Không tạo được CSDL $target:\n$log\n");
}
echo "1. Đã tạo CSDL $target\n";

$dump = file_get_contents("$root/database/iris_lab_security_full_dump.sql");
$dump = str_replace('`iris_lab_security`', "`$target`", $dump);
[$code, $log] = run_sql($mysql, $target, $dump);
echo "2. Nhập dữ liệu từ bản dump: " . ($code === 0 ? 'OK' : "LỖI\n$log") . "\n";

$v2 = file_get_contents("$root/database/migration_v2_multi_template.sql");
$v2 = preg_replace('/^\s*(CREATE DATABASE|USE)\b.*$/mi', '', $v2);
[$code, $log] = run_sql($mysql, $target, $v2, true);
echo "3. Migration v2 (bỏ qua lỗi cột đã tồn tại): " . ($code === 0 ? 'OK' : 'có cảnh báo') . "\n";

[$code, $log] = run_sql($mysql, $target, file_get_contents("$root/database/migration_v3_biometric_store.sql"));
echo "4. Migration v3: " . ($code === 0 ? 'OK' : "LỖI\n$log") . "\n";

[$code, $log] = run_sql($mysql, $target, file_get_contents("$root/database/migration_v4_outline.sql"));
echo "4b. Migration v4 (bám đề cương): " . ($code === 0 ? 'OK' : "LỖI\n$log") . "\n";

require_once __DIR__ . '/../config.php';
require_once __DIR__ . '/../includes/biometric_store.php';
echo "5. Dựng bộ đệm JSON từ MySQL: " . iris_sync_store($pdo) . " mẫu\n";
