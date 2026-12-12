<?php
$imageDir = sys_get_temp_dir() . DIRECTORY_SEPARATOR . 'iris_pipeline_test_' . bin2hex(random_bytes(4));
putenv('IRIS_PIPELINE_IMAGE_DIR=' . $imageDir);
require_once __DIR__ . '/../includes/access_log.php';

$passed = 0;
function check($cond, $name) {
    global $passed;
    if (!$cond) { throw new RuntimeException('FAIL: ' . $name); }
    $passed++;
}

check(iris_parse_employee_code('12') === 12, 'Mã số thuần');
check(iris_parse_employee_code(' emp 12 ') === 12, 'Mã dạng EMP, có khoảng trắng, chữ thường');
foreach (['', '0', 'EMP0', '12a', "12' OR 1=1", 'EMP-3', null, [], '99999999999'] as $bad) {
    check(iris_parse_employee_code($bad) === null, 'Từ chối mã sai: ' . json_encode($bad));
}

$ok = ['match' => true, 'door_status' => 'UNLOCKED', 'user_id' => 'EMP12'];
check(iris_result_matches_claim($ok, 12), 'AI khớp đúng người đã khai -> chấp nhận');
check(!iris_result_matches_claim($ok, 13), 'AI khớp người KHÁC người đã khai -> từ chối');
check(!iris_result_matches_claim(array_replace($ok, ['spoof_detected' => true]), 12), 'Có dấu hiệu giả mạo -> từ chối');

$pipeline = ['segmentation' => ['crop_img' => 'data:image/jpeg;base64,AAAA', 'time_ms' => 5,
             'hough_img' => 'data:image/jpeg;base64,BBBB'], 'normalization' => ['strip_img' => 'data:image/png;base64,C'],
             'matching' => ['best_score' => .8]];
$stored = iris_pipeline_for_storage($pipeline, false);
check(!str_contains(json_encode($stored), 'data:image'), 'Mặc định bỏ mọi ảnh base64');
check(json_encode(iris_pipeline_for_storage(['segmentation' => ['pupil' => [479, 246, 15], 'time_ms' => 1.5]], false)['segmentation']['pupil']) === '[479,246,15]', 'Danh sách [x, y, r] vẫn là mảng JSON sau khi lọc ảnh');
check(iris_pipeline_for_storage(['extraction' => ['vector_len' => 1280, 'vector_sample' => [0.1, 0.2]]], false)['extraction'] === ['vector_len' => 1280, 'images_stored' => false], 'Không lưu vector đặc trưng, giữ số chiều');
$storedNew = iris_pipeline_for_storage(['extraction' => ['vector_len' => 1280, 'vector_sample' => [0.1, 0.2], 'spectrum' => [0.5, 1.0, 0.25]],
    'segmentation' => ['pupil_hd' => [128, 128, 20], 'iris_hd' => [128, 128, 60]]], false);
check(!array_key_exists('vector_sample', $storedNew['extraction']), 'Phổ gộp nhóm đi kèm vẫn không kéo theo vector_sample');
check($storedNew['extraction']['spectrum'] === [0.5, 1.0, 0.25], 'Phổ độ lớn đã gộp nhóm được lưu để vẽ bước CNN');
check($storedNew['segmentation']['pupil_hd'] === [128, 128, 20] && array_is_list($storedNew['segmentation']['iris_hd']), 'Toạ độ vòng trong ô cắt được giữ nguyên dạng danh sách');
check($stored['segmentation']['time_ms'] === 5 && $stored['matching']['best_score'] === .8, 'Giữ số liệu đo');

const TEST_JPEG = "\xFF\xD8\xFF\xE0" . 'JFIF-fake-but-valid-magic';
$png = base64_decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==');
$jpgUri = 'data:image/jpeg;base64,' . base64_encode(TEST_JPEG);
$pngUri = 'data:image/png;base64,' . base64_encode($png);

check(iris_pipeline_images_enabled() === true, 'Mặc định bật lưu ảnh phân tích cho quản trị viên');
$ref = iris_pipeline_image_save($jpgUri, 'crop');
check($ref !== null && preg_match('/^pipeline_image\.php\?f=(\d{8}_[0-9a-f]{32}_crop\.jpg)$/D', $ref, $m) === 1, 'Ảnh JPEG lưu thành tệp, trả về đường dẫn tham chiếu');
check(file_get_contents(iris_pipeline_image_path($m[1])) === TEST_JPEG, 'Tệp lưu đúng nội dung ảnh gốc');
check(is_file($imageDir . '/.htaccess'), 'Thư mục ảnh có chặn truy cập trực tiếp (Apache)');
check(iris_pipeline_image_save($pngUri, 'strip') !== null && str_ends_with(iris_pipeline_image_save($pngUri, 'strip'), '_strip.png'), 'Ảnh PNG lưu với đuôi .png');
check(iris_pipeline_image_save($jpgUri, '../../etc') !== null && str_contains(iris_pipeline_image_save($jpgUri, '../../etc'), '_img.jpg'), 'Loại ảnh lạ bị đưa về img, không tạo đường dẫn lạ');

foreach ([
    'data:image/svg+xml;base64,' . base64_encode('<svg onload="alert(1)"/>'),
    'data:image/png;base64,' . base64_encode('<?php echo 1;'),
    'data:image/jpeg;base64,!!!not-base64!!!',
    'data:image/jpeg;base64,',
    'data:text/html;base64,' . base64_encode('<script>1</script>'),
    'data:image/jpeg;base64,' . base64_encode(TEST_JPEG . str_repeat('x', IRIS_PIPELINE_IMAGE_MAX_BYTES)),
] as $i => $bad) {
    check(iris_pipeline_image_save($bad, 'crop') === null, "Từ chối ảnh không hợp lệ #$i");
}

$mismatch = iris_pipeline_image_save('data:image/jpeg;base64,' . base64_encode($png), 'crop');
check($mismatch !== null && str_ends_with($mismatch, '.png'), 'Khai báo JPEG nhưng nội dung là PNG thật: lưu theo định dạng thật của nội dung');

foreach (['../x.jpg', '..\\x.jpg', '20261209_' . str_repeat('a', 32) . '_crop.php', '20261209_' . str_repeat('A', 32) . '_crop.jpg',
          '20261209_' . str_repeat('a', 31) . '_crop.jpg', ".htaccess", '', null, ['x']] as $badName) {
    check(iris_pipeline_image_path($badName) === null, 'Từ chối tên tệp lạ: ' . json_encode($badName));
}
check(iris_pipeline_image_path('20261209_' . str_repeat('a', 32) . '_crop.jpg') === null, 'Tên đúng định dạng nhưng không có tệp -> null');

$goodPipeline = ['segmentation' => ['crop_img' => $jpgUri, 'time_ms' => 5, 'hough_img' => $jpgUri],
                'normalization' => ['strip_img' => $pngUri], 'matching' => ['best_score' => .8],
                'extraction' => ['vector_len' => 960, 'vector_sample' => [0.1, 0.2]]];
$kept = iris_pipeline_for_storage($goodPipeline, true);
$keptJson = json_encode($kept);
check(!str_contains($keptJson, 'data:image') && !str_contains($keptJson, 'vector_sample'), 'Nhật ký chỉ chứa đường dẫn, không chứa ảnh base64 hay vector');
check(str_starts_with($kept['segmentation']['crop_img'], 'pipeline_image.php?f=') && str_ends_with($kept['segmentation']['hough_img'], '_hough.jpg')
      && str_ends_with($kept['normalization']['strip_img'], '_strip.png'), 'Cả 3 ảnh crop/hough/strip được lưu và tham chiếu');
check($kept['segmentation']['images_stored'] === true && !isset($kept['matching']['images_stored']), 'Chỉ đánh dấu images_stored ở nơi thật sự có ảnh');
check($kept['segmentation']['time_ms'] === 5 && $kept['matching']['best_score'] === .8, 'Giữ nguyên số liệu đo');
$broken = iris_pipeline_for_storage(['segmentation' => ['crop_img' => 'data:image/jpeg;base64,AAAA', 'time_ms' => 3]], true);
check(!isset($broken['segmentation']['crop_img']) && $broken['segmentation']['time_ms'] === 3, 'Ảnh hỏng bị bỏ, không để lại tham chiếu, vẫn giữ số liệu');

$old = iris_pipeline_image_save($jpgUri, 'crop');
$young = iris_pipeline_image_save($jpgUri, 'crop');
$oldPath = iris_pipeline_image_path(substr($old, strlen(IRIS_PIPELINE_IMAGE_URL)));
touch($oldPath, time() - 40 * 86400);
file_put_contents($imageDir . '/ghi-chu.txt', 'khong duoc xoa');
touch($imageDir . '/ghi-chu.txt', time() - 400 * 86400);
check(iris_pipeline_images_purge(30, true) >= 1 && !is_file($oldPath), 'Ảnh quá 30 ngày bị xóa');
check(iris_pipeline_image_path(substr($young, strlen(IRIS_PIPELINE_IMAGE_URL))) !== null, 'Ảnh còn hạn được giữ');
check(is_file($imageDir . '/ghi-chu.txt'), 'Không xóa tệp không phải ảnh của hệ thống');
check(iris_pipeline_images_purge(0, true) === 0, 'Hạn lưu 0 = giữ mãi, không xóa gì');

$pdo = new PDO('sqlite::memory:');
$pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
$pdo->exec("CREATE TABLE laboratories (lab_id INTEGER PRIMARY KEY, lab_name TEXT)");
$pdo->exec("CREATE TABLE employees (emp_id INTEGER PRIMARY KEY, full_name TEXT, status TEXT, allowed_lab_id INTEGER, role TEXT, email TEXT)");
$pdo->exec("CREATE TABLE iris_templates (template_id INTEGER PRIMARY KEY, emp_id INTEGER, status TEXT)");
$pdo->exec("CREATE TABLE access_logs (log_id INTEGER PRIMARY KEY, emp_id INTEGER, lab_id INTEGER, action TEXT,
            confidence_score REAL, ai_reason TEXT, pipeline_details TEXT, match_method TEXT,
            model_version TEXT, threshold REAL, latency_ms REAL, verify_mode TEXT, claimed_emp_id INTEGER)");
$pdo->exec("INSERT INTO laboratories VALUES (1, 'Lab AI')");
$pdo->exec("INSERT INTO employees VALUES (1, 'A', 'ACTIVE', 1, 'Nhà nghiên cứu', 'a@x'), (2, 'B', 'SUSPENDED', 1, 'Nhà nghiên cứu', 'b@x'),
            (3, 'C', 'ACTIVE', 1, 'Nhà nghiên cứu', 'c@x')");
$pdo->exec("INSERT INTO iris_templates VALUES (1, 1, 'ACTIVE'), (2, 2, 'ACTIVE'), (3, 3, 'REJECTED')");

check(iris_claimed_employee($pdo, 'EMP1')['employee']['full_name'] === 'A', 'Mã hợp lệ, có mẫu -> được quét');
check(iris_claimed_employee($pdo, '2')['status_code'] === 'SUSPENDED', 'Nhân viên tạm khóa -> không gọi AI');
check(iris_claimed_employee($pdo, '3')['status_code'] === 'NOT_ENROLLED', 'Chỉ có mẫu bị từ chối -> coi như chưa đăng ký');
$missing = iris_claimed_employee($pdo, '99');
check($missing['status_code'] === 'NOT_ENROLLED' && $missing['error'] === iris_claimed_employee($pdo, '3')['error'],
      'Mã không tồn tại và chưa đăng ký dùng chung một thông báo (không dò được mã)');

iris_log_access($pdo, ['emp_id' => 1, 'action' => 'ENTRY_GRANTED', 'confidence' => 88.0, 'reason' => 'ok',
    'claimed_emp_id' => 1, 'result' => ['model_version' => 'v-test', 'threshold' => .75, 'latency_ms' => 812.5,
    'mode' => '1:1', 'pipeline_details' => $pipeline]]);
$row = $pdo->query('SELECT * FROM access_logs')->fetch(PDO::FETCH_ASSOC);
check($row['model_version'] === 'v-test' && (float)$row['threshold'] === .75 && (float)$row['latency_ms'] === 812.5,
      'Nhật ký lưu model_version, threshold, latency_ms');
check($row['verify_mode'] === '1:1' && (int)$row['claimed_emp_id'] === 1, 'Nhật ký lưu chế độ 1:1 và mã đã khai');
check(!str_contains($row['pipeline_details'], 'data:image'), 'Nhật ký không chứa ảnh base64 trong CSDL');

$jpegPipeline = ['segmentation' => ['pupil' => [10, 10, 5], 'iris' => [10, 10, 20], 'crop_img' => $jpgUri, 'hough_img' => $jpgUri],
                 'normalization' => ['strip_img' => $pngUri]];
iris_log_access($pdo, ['emp_id' => 1, 'action' => 'ENTRY_GRANTED', 'confidence' => 90.0, 'reason' => 'ok',
    'result' => ['pipeline_details' => $jpegPipeline]]);
$stored = json_decode($pdo->query('SELECT pipeline_details FROM access_logs ORDER BY log_id DESC LIMIT 1')->fetchColumn(), true);
check(!str_contains(json_encode($stored), 'data:image'), 'CSDL không chứa base64 của ảnh');
foreach ([$stored['segmentation']['crop_img'], $stored['segmentation']['hough_img'], $stored['normalization']['strip_img']] as $ref) {
    check(strncmp($ref, IRIS_PIPELINE_IMAGE_URL, strlen(IRIS_PIPELINE_IMAGE_URL)) === 0
          && iris_pipeline_image_path(substr($ref, strlen(IRIS_PIPELINE_IMAGE_URL))) !== null, 'Tham chiếu trong nhật ký trỏ tới tệp ảnh có thật');
}
check($stored['segmentation']['pupil'] === [10, 10, 5], 'Danh sách [x, y, r] vẫn là mảng sau khi lưu ảnh');

putenv('IRIS_STORE_DEBUG_IMAGES=0');
iris_log_access($pdo, ['emp_id' => 1, 'action' => 'ENTRY_GRANTED', 'confidence' => 90.0, 'reason' => 'ok',
    'result' => ['pipeline_details' => $jpegPipeline]]);
$off = json_decode($pdo->query('SELECT pipeline_details FROM access_logs ORDER BY log_id DESC LIMIT 1')->fetchColumn(), true);
check(!isset($off['segmentation']['crop_img']) && $off['segmentation']['images_stored'] === false, 'IRIS_STORE_DEBUG_IMAGES=0 tắt hẳn việc lưu ảnh');
putenv('IRIS_STORE_DEBUG_IMAGES');

foreach (glob($imageDir . '/{,.}*', GLOB_BRACE) ?: [] as $f) { if (is_file($f)) { unlink($f); } }
@rmdir($imageDir);

echo "$passed access log cases passed\n";
