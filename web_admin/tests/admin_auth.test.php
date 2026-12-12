<?php
require_once __DIR__ . '/../includes/admin_auth.php';

$passed = 0;
function check($cond, $name) {
    global $passed;
    if (!$cond) { throw new RuntimeException('FAIL: ' . $name); }
    $passed++;
}

$pdo = new PDO('sqlite::memory:', null, null, [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
check(iris_admin_verify($pdo, 'admin', 'admin123') === null, 'Chưa có bảng -> không cho đăng nhập');
$pdo->exec('CREATE TABLE admin_users (admin_id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE,
            password_hash TEXT, emp_id INT NULL, last_login TEXT NULL)');
check(iris_admin_count($pdo) === 0, 'Bảng rỗng');
check(iris_admin_verify($pdo, 'admin', 'admin123') === null, 'Không có tài khoản mặc định admin/admin123');

check(iris_admin_set_password($pdo, 'admin', 'S3cure-pass') === true, 'Tạo tài khoản mới');
$hash = $pdo->query("SELECT password_hash FROM admin_users")->fetchColumn();
check($hash !== 'S3cure-pass' && password_get_info($hash)['algo'] !== null, 'Lưu dạng băm, không lưu mật khẩu rõ');
$row = iris_admin_verify($pdo, 'admin', 'S3cure-pass');
check($row !== null && $row['username'] === 'admin', 'Đúng mật khẩu -> đăng nhập');
check(!array_key_exists('password_hash', $row), 'Không trả băm mật khẩu ra ngoài');
check($pdo->query("SELECT last_login FROM admin_users")->fetchColumn() !== null, 'Ghi thời điểm đăng nhập');
check(iris_admin_verify($pdo, 'admin', 'sai-mat-khau') === null, 'Sai mật khẩu -> từ chối');
check(iris_admin_verify($pdo, "admin' OR '1'='1", 'x') === null, 'Tên chứa ký tự SQL bị từ chối');

check(iris_admin_set_password($pdo, 'admin', 'Mat-khau-moi-2') === false, 'Đổi mật khẩu tài khoản cũ');
check(iris_admin_verify($pdo, 'admin', 'S3cure-pass') === null, 'Mật khẩu cũ hết hiệu lực');
check(iris_admin_verify($pdo, 'admin', 'Mat-khau-moi-2') !== null, 'Mật khẩu mới dùng được');

foreach ([['ad', 'dai-du-8-ky-tu'], ['admin', 'ngan'], ['bad name', '12345678']] as [$u, $p]) {
    try { iris_admin_set_password($pdo, $u, $p); check(false, "Phải từ chối $u/$p"); }
    catch (InvalidArgumentException $e) { check(true, "Từ chối $u/$p"); }
}
$r = iris_admin_random_password();
check(strlen($r) === 14 && $r !== iris_admin_random_password(), 'Mật khẩu ban đầu ngẫu nhiên');

$login = file_get_contents(__DIR__ . '/../login.php');
check(!str_contains($login, 'admin123'), 'login.php không còn mật khẩu ghi cứng hay điền sẵn');
check(str_contains($login, 'session_regenerate_id'), 'login.php đổi session id sau đăng nhập');

echo "admin_auth.test.php: $passed passed\n";
