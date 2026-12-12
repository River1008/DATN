<?php
$tmp = sys_get_temp_dir() . '/iris_model_' . bin2hex(random_bytes(4));
mkdir($tmp);
$manifestPath = "$tmp/active_model.json";
define('IRIS_MODEL_MANIFEST', $manifestPath);
$manifest = [
    'model_version' => 'iris-unet-resnet18-finetuned-test',
    'segmentation' => ['type' => 'unet', 'label' => 'U-Net 3 lớp (Dice test 0.930)'],
    'embedding' => ['arch' => 'resnet18', 'dim' => 512, 'label' => 'ResNet18 512-D huấn luyện theo eye_id (ce)'],
    'thresholds' => ['decision' => 'iris_only', 'cnn_only' => 0.6123, 'fused' => 0.7, 'source' => 'validation test'],
];
file_put_contents($manifestPath, json_encode($manifest));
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
    return array_map(fn($i) => sin($i * 0.37 + $seed) / 10, range(0, $n - 1));
}
function tpl($index, $cnnDim = 512, $version = null) {
    $t = ['template_index' => $index, 'status' => 'ACTIVE', 'quality_score' => 50,
          'cnn_vector' => vec($cnnDim, $index), 'periocular_vector' => vec(1280, $index + 1), 'gabor_vector' => vec(64, $index + 2)];
    if ($version !== null) {
        $t['model_version'] = $version;
    }
    return $t;
}

$info = iris_model_info();
check($info['source'] === 'manifest', 'Có manifest -> dùng mô hình đã kích hoạt');
check($info['embedding_dim'] === 512 && IRIS_CNN_DIM === 512, 'ResNet18: PHP kiểm tra vector 512 chiều (không còn cứng 1280)');
check($info['decision'] === 'iris_only' && abs($info['threshold'] - 0.6123) < 1e-9, 'Quy tắc iris_only dùng ngưỡng cnn_only chọn trên validation');
check(strpos(iris_model_summary(), 'ResNet18 512-D') !== false, 'Giao diện hiển thị đúng tên backbone đang chạy');

check(count(iris_validate_templates([tpl(1), tpl(2), tpl(3)])) === 3, 'Mẫu 512 chiều của ResNet18 được chấp nhận');
expect_error(fn() => iris_validate_templates([tpl(1, 1280), tpl(2, 1280), tpl(3, 1280)]),
    'Mẫu 1280 chiều (MobileNetV2 cũ) bị từ chối');
expect_error(fn() => iris_validate_templates([tpl(1, 512, 'iris-hybrid-mnv2-imagenet+periocular-v1'), tpl(2), tpl(3)]),
    'Mẫu có model_version khác mô hình đang chạy bị từ chối');
$valid = iris_validate_templates([tpl(1, 512, $info['model_version']), tpl(2), tpl(3)]);
check($valid[1]['model_version'] === $info['model_version'], 'Mẫu hợp lệ được gắn model_version hiện tại');

$pdo = new PDO('sqlite::memory:');
$pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
$pdo->exec("CREATE TABLE employees (emp_id INTEGER PRIMARY KEY, full_name TEXT, status TEXT DEFAULT 'ACTIVE', iris_enrolled INTEGER DEFAULT 0)");
$pdo->exec("CREATE TABLE iris_templates (template_id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER, template_index INTEGER,
            embedding_vector TEXT, cnn_vector TEXT, periocular_vector TEXT, gabor_vector TEXT, quality_score REAL,
            status TEXT DEFAULT 'ACTIVE', model_version TEXT NULL)");
$pdo->exec("INSERT INTO employees (emp_id, full_name) VALUES (1, 'Nhân viên A'), (2, 'Nhân viên B'), (3, 'Nhân viên C')");
$old = json_encode(vec(1280));
$pdo->prepare("INSERT INTO iris_templates (emp_id, template_index, embedding_vector, cnn_vector, periocular_vector, gabor_vector, status)
               VALUES (1, 1, ?, ?, ?, ?, 'ACTIVE')")->execute([$old, $old, json_encode(vec(1280)), json_encode(vec(64))]);
iris_save_templates($pdo, 2, iris_validate_templates([tpl(1), tpl(2), tpl(3)]));
$versions = $pdo->query('SELECT DISTINCT model_version FROM iris_templates WHERE emp_id = 2')->fetchAll(PDO::FETCH_COLUMN);
check($versions === [$info['model_version']], 'Lưu mẫu ghi model_version của mô hình đang chạy');

$entries = iris_store_entries($pdo);
check(count($entries) === 3 && !array_filter(array_keys($entries), fn($k) => str_starts_with($k, 'EMP1_')),
    'Kho mẫu cho AI chỉ gồm mẫu của mô hình mới (mẫu cũ NV1 bị loại)');
check(count(reset($entries)['cnn']) === 512, 'Vector trong kho mẫu có 512 chiều');

$stale = iris_employees_needing_reenroll($pdo);
check(count($stale) === 1 && intval($stale[0]['emp_id']) === 1, 'NV1 (chỉ có mẫu cũ) nằm trong danh sách phải đăng ký lại');
check(iris_template_state($pdo, 1) === 'stale', 'Trạng thái mẫu NV1 = stale');
$pdo->exec("UPDATE employees SET status = 'SUSPENDED' WHERE emp_id = 1");
check(iris_employees_needing_reenroll($pdo) === [] && count(iris_employees_needing_reenroll($pdo, false)) === 1,
    'Nhân viên tạm khóa có mẫu cũ: không vào danh sách vận hành nhưng vẫn hiện "cần đăng ký lại" ở trang quản lý');
$pdo->exec("UPDATE employees SET status = 'ACTIVE' WHERE emp_id = 1");
check(iris_template_state($pdo, 2) === 'current', 'Trạng thái mẫu NV2 = current');
check(iris_template_state($pdo, 3) === 'none', 'Trạng thái mẫu NV3 = none');

$broken = $manifest;
$broken['embedding']['dim'] = 1280;
file_put_contents($manifestPath, json_encode($broken));
expect_error(fn() => iris_model_info(true), 'Manifest sai số chiều bị từ chối');
file_put_contents($manifestPath, '{hỏng');
expect_error(fn() => iris_model_info(true), 'Manifest không phải JSON bị từ chối');

unlink($manifestPath);
$base = iris_model_info(true);
check($base['source'] === 'baseline' && $base['embedding_dim'] === 1280 && $base['decision'] === 'fused',
    'Chưa kích hoạt: bản cơ sở MobileNetV2 1280 chiều, quy tắc kết hợp');
check($base['model_version'] === IRIS_BASELINE_MODEL_VERSION || getenv('MODEL_VERSION'), 'model_version bản cơ sở');

rmdir($tmp);
echo "\nOK: $passed kiểm thử đạt.\n";
