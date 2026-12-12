<?php
if (PHP_SAPI !== 'cli') { http_response_code(404); exit(1); }
require_once __DIR__ . '/../config.php';
require_once __DIR__ . '/../includes/admin_auth.php';

$username = $argv[1] ?? 'admin';
$password = getenv('IRIS_NEW_ADMIN_PASSWORD');
if ($password === false || $password === '') {
    fwrite(STDOUT, "Mật khẩu mới cho '$username' (tối thiểu " . IRIS_ADMIN_MIN_PASSWORD . " ký tự): ");
    $password = rtrim((string)fgets(STDIN), "\r\n");
    fwrite(STDOUT, 'Nhập lại: ');
    if (rtrim((string)fgets(STDIN), "\r\n") !== $password) {
        fwrite(STDERR, "Hai lần nhập không khớp.\n");
        exit(2);
    }
}
try {
    $created = iris_admin_set_password($pdo, $username, $password);
    echo ($created ? 'Đã tạo' : 'Đã đổi mật khẩu') . " tài khoản quản trị '$username'.\n";
} catch (Throwable $e) {
    fwrite(STDERR, 'Lỗi: ' . $e->getMessage() . "\n");
    exit(2);
}
