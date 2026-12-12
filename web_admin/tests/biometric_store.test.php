<?php
require_once __DIR__ . '/../includes/biometric_store.php';

$passed = 0;
function check($condition, $name) {
    global $passed;
    if (!$condition) {
        fwrite(STDERR, "FAIL: $name\n");
        exit(1);
    }
    $passed++;
    echo "PASS: $name\n";
}
function expect_error(callable $fn, $name) {
    try {
        $fn();
    } catch (RuntimeException $e) {
        check(true, $name . ' -> ' . $e->getMessage());
        return;
    }
    check(false, $name);
}
function vec($n, $seed = 1) {
    $out = [];
    for ($i = 0; $i < $n; $i++) {
        $out[] = sin($i * 0.37 + $seed) / 10;
    }
    return $out;
}
function template($index, $gaborDim = IRIS_GABOR_DIM, $seed = 1) {
    return ['template_index' => $index, 'status' => 'ACTIVE', 'quality_score' => 50,
            'cnn_vector' => vec(IRIS_CNN_DIM, $seed), 'periocular_vector' => vec(IRIS_PERIOCULAR_DIM, $seed + 1),
            'gabor_vector' => vec($gaborDim, $seed + 2),
            'iriscode_vector' => array_map(fn($i) => ($i * 7 + $seed) % 256, range(0, IRIS_IRISCODE_BYTES - 1))];
}
function three($gaborDim = IRIS_GABOR_DIM, $seed = 1) {
    return [template(1, $gaborDim, $seed), template(2, $gaborDim, $seed + 3), template(3, $gaborDim, $seed + 6)];
}

$noCode = three(); unset($noCode[0]['iriscode_vector']);
if (iris_model_info()['decision'] === 'iriscode') {
    expect_error(fn() => iris_validate_templates($noCode), 'Quy tắc IrisCode: mẫu thiếu IrisCode bị từ chối');
}
$shortCode = three(); $shortCode[1]['iriscode_vector'] = [1, 2, 3];
expect_error(fn() => iris_validate_templates($shortCode), 'IrisCode sai độ dài bị từ chối');
$badCode = three(); $badCode[2]['iriscode_vector'][10] = 300;
expect_error(fn() => iris_validate_templates($badCode), 'IrisCode có byte ngoài 0-255 bị từ chối');
check(count(iris_validate_templates(three())[1]['iriscode']) === IRIS_IRISCODE_BYTES, 'IrisCode hợp lệ được giữ nguyên khi chuẩn hóa mẫu');
check(IRIS_GABOR_DIM === 64, 'Kích thước Gabor PHP = 64 (khớp ai_service/core/config.py)');
check(count(iris_validate_templates(three())) === 3, 'Hồi quy 3.10.1: 3 mẫu có Gabor 64 phần tử được chấp nhận');
expect_error(fn() => iris_validate_templates(three(256)), 'Gabor 256 phần tử bị từ chối');
expect_error(fn() => iris_validate_templates(three(63)), 'Gabor 63 phần tử bị từ chối');
expect_error(fn() => iris_validate_templates(array_slice(three(), 0, 2)), 'Thiếu mẫu (2/3) bị từ chối');
$six = array_map(fn($i) => template($i, IRIS_GABOR_DIM, $i * 3), range(1, 6));
check(count(iris_validate_templates($six)) === 6, '3 lần chụp x 2 mắt = 6 mẫu được chấp nhận');
expect_error(fn() => iris_validate_templates(array_merge($six, [template(7)])), 'Quá 6 mẫu bị từ chối');
expect_error(fn() => iris_validate_templates([template(1), template(2), template(5)]), 'Thứ tự mẫu không liên tiếp bị từ chối');
expect_error(fn() => iris_validate_templates([template(1), template(1), template(3)]), 'Trùng thứ tự mẫu bị từ chối');
$bad = three();
$bad[1]['cnn_vector'][5] = 'abc';
expect_error(fn() => iris_validate_templates($bad), 'Vector chứa giá trị không phải số bị từ chối');
$bad = three();
$bad[2]['cnn_vector'][5] = INF;
expect_error(fn() => iris_validate_templates($bad), 'Vector chứa giá trị vô hạn bị từ chối');
$bad = three();
unset($bad[0]['periocular_vector']);
expect_error(fn() => iris_validate_templates($bad), 'Thiếu vector vùng quanh mắt bị từ chối');
$bad = three();
$bad[0]['status'] = 'REJECTED';
expect_error(fn() => iris_validate_templates($bad), 'Mẫu chất lượng kém (REJECTED) bị từ chối');

$pdo = new PDO('sqlite::memory:');
$pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
$pdo->exec('PRAGMA foreign_keys = ON');
$pdo->exec("CREATE TABLE employees (emp_id INTEGER PRIMARY KEY, full_name TEXT, status TEXT DEFAULT 'ACTIVE',
            allowed_lab_id INTEGER, iris_enrolled INTEGER DEFAULT 0)");
$pdo->exec("CREATE TABLE iris_templates (template_id INTEGER PRIMARY KEY AUTOINCREMENT,
            emp_id INTEGER NOT NULL REFERENCES employees(emp_id) ON DELETE CASCADE,
            template_index INTEGER NOT NULL DEFAULT 1, embedding_vector TEXT NOT NULL, cnn_vector TEXT,
            periocular_vector TEXT, gabor_vector TEXT, quality_score REAL, status TEXT DEFAULT 'ACTIVE',
            registered_at TEXT DEFAULT CURRENT_TIMESTAMP)");
$pdo->exec("CREATE TABLE lab_permissions (permission_id INTEGER PRIMARY KEY, lab_id INTEGER, emp_id INTEGER
            REFERENCES employees(emp_id) ON DELETE CASCADE, expires_at TEXT)");
$pdo->exec("INSERT INTO employees (emp_id, full_name, allowed_lab_id) VALUES (1, 'A', 1), (2, 'B', 2)");
$pdo->exec("CREATE TABLE access_logs (log_id INTEGER PRIMARY KEY, emp_id INTEGER REFERENCES employees(emp_id),
            ai_reason TEXT)");
$pdo->sqliteCreateFunction('CONCAT', fn(...$parts) => implode('', $parts));

iris_save_templates($pdo, 1, iris_validate_templates(three()));
iris_save_templates($pdo, 2, iris_validate_templates(three(IRIS_GABOR_DIM, 20)));
$entries = iris_store_entries($pdo);
check(count($entries) === 6, 'Đăng ký 2 nhân viên x 3 mẫu -> 6 mẫu trong bộ đệm');
check(isset($entries['EMP1_T1'], $entries['EMP1_T2'], $entries['EMP1_T3']), 'Khóa bộ đệm có dạng EMPx_Ty');
check(count($entries['EMP1_T1']['periocular']) === IRIS_PERIOCULAR_DIM && count($entries['EMP1_T1']['gabor']) === IRIS_GABOR_DIM,
      'MySQL lưu đủ vector vùng quanh mắt và Gabor (dựng lại được bộ đệm đầy đủ)');
check($pdo->query('SELECT iris_enrolled FROM employees WHERE emp_id = 1')->fetchColumn() == 1, 'Đánh dấu nhân viên đã đăng ký');

iris_save_templates($pdo, 1, iris_validate_templates(three(IRIS_GABOR_DIM, 40)));
check($pdo->query('SELECT COUNT(*) FROM iris_templates WHERE emp_id = 1')->fetchColumn() == 3, 'Đăng ký lại thay thế mẫu cũ (vẫn 3 mẫu)');
check(abs(iris_store_entries($pdo)['EMP1_T1']['cnn'][0] - sin(40) / 10) < 1e-9, 'Bộ đệm phản ánh mẫu mới sau đăng ký lại');

$pdo->exec('CREATE TRIGGER fail_insert BEFORE INSERT ON iris_templates WHEN NEW.template_index = 3
            BEGIN SELECT RAISE(ABORT, "mô phỏng lỗi ghi"); END');
try {
    iris_save_templates($pdo, 1, iris_validate_templates(three(IRIS_GABOR_DIM, 60)));
    check(false, 'Lỗi ghi phải được ném ra');
} catch (PDOException $e) {
    check($pdo->query('SELECT COUNT(*) FROM iris_templates WHERE emp_id = 1')->fetchColumn() == 3
          && abs(iris_store_entries($pdo)['EMP1_T1']['cnn'][0] - sin(40) / 10) < 1e-9,
          'Lỗi giữa chừng -> rollback, mẫu cũ còn nguyên');
}
$pdo->exec('DROP TRIGGER fail_insert');

$pdo->exec("UPDATE employees SET status = 'SUSPENDED' WHERE emp_id = 2");
check(!isset(iris_store_entries($pdo)['EMP2_T1']), 'Nhân viên bị tạm khóa không còn trong bộ đệm AI');
$pdo->exec("UPDATE employees SET status = 'ACTIVE' WHERE emp_id = 2");
check(isset(iris_store_entries($pdo)['EMP2_T1']), 'Mở khóa -> mẫu trở lại bộ đệm');

$pdo->exec("UPDATE iris_templates SET status = 'REJECTED' WHERE emp_id = 2 AND template_index = 2");
check(!isset(iris_store_entries($pdo)['EMP2_T2']) && isset(iris_store_entries($pdo)['EMP2_T1']), 'Mẫu bị thu hồi không còn trong bộ đệm');

$pdo->exec('DELETE FROM employees WHERE emp_id = 2');
check(count(array_filter(array_keys(iris_store_entries($pdo)), fn($k) => str_starts_with($k, 'EMP2_'))) === 0,
      'Xóa nhân viên -> mẫu bị xóa khỏi MySQL và bộ đệm');

$dir = sys_get_temp_dir() . '/iris_store_test_' . bin2hex(random_bytes(3));
$path = "$dir/iris_database.json";
mkdir($dir);
file_put_contents($path, '{hỏng');
$count = iris_sync_store($pdo, $path);
$decoded = json_decode((string)iris_open(file_get_contents($path), IRIS_CACHE_AAD), true);
check(is_array($decoded) && count($decoded) === $count && $count === 3, 'File JSON hỏng được dựng lại đầy đủ từ MySQL');
check(count(glob("$dir/*.tmp-*")) === 0, 'Không để lại file tạm sau khi ghi');
check(is_file("$path.sync.json"), 'Ghi thông tin lần đồng bộ (.sync.json)');
array_map('unlink', glob("$dir/*"));
rmdir($dir);

$pdo->exec("INSERT INTO employees (emp_id, full_name, allowed_lab_id) VALUES (3, 'C', 1)");
$emp = $pdo->query('SELECT * FROM employees WHERE emp_id = 3')->fetch(PDO::FETCH_ASSOC);
check(iris_lab_access_allowed($pdo, $emp, 1), 'Được vào phòng được gán');
check(!iris_lab_access_allowed($pdo, $emp, 2), 'Không được vào phòng khác khi không có quyền');
$pdo->exec("INSERT INTO lab_permissions (lab_id, emp_id, expires_at) VALUES (2, 3, NULL)");
check(iris_lab_access_allowed($pdo, $emp, 2), 'Được vào phòng khác khi có quyền không thời hạn');
$pdo->exec("UPDATE lab_permissions SET expires_at = '2000-01-01 00:00:00' WHERE emp_id = 3");
check(!iris_lab_access_allowed($pdo, $emp, 2), 'Quyền đã hết hạn -> bị chặn');
$pdo->exec("DELETE FROM lab_permissions WHERE emp_id = 3");
check(!iris_lab_access_allowed($pdo, $emp, 2), 'Thu hồi quyền -> bị chặn ngay');
$emp['status'] = 'SUSPENDED';
check(!iris_lab_access_allowed($pdo, $emp, 1), 'Nhân viên tạm khóa bị chặn cả phòng được gán');

$pdo->exec("INSERT INTO access_logs (log_id, emp_id, ai_reason) VALUES (1, 3, 'Mở cửa'), (2, 1, 'Khác')");
check(iris_delete_employee($pdo, 3), 'Xóa được nhân viên đã có nhật ký ra vào');
check($pdo->query('SELECT COUNT(*) FROM employees WHERE emp_id = 3')->fetchColumn() == 0, 'Hồ sơ đã bị xóa');
$log = $pdo->query('SELECT emp_id, ai_reason FROM access_logs WHERE log_id = 1')->fetch(PDO::FETCH_ASSOC);
check($log && $log['emp_id'] === null && str_contains($log['ai_reason'], 'Nhân viên đã xóa #3: C'),
      'Nhật ký vẫn còn, ghi rõ tên nhân viên đã xóa');
check($pdo->query('SELECT emp_id FROM access_logs WHERE log_id = 2')->fetchColumn() == 1, 'Nhật ký người khác không đổi');
check(!iris_delete_employee($pdo, 999), 'Nhân viên không tồn tại -> false');

echo "$passed biometric store cases passed\n";
