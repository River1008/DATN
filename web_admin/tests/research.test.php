<?php
require_once __DIR__ . '/../includes/research.php';

$passed = 0;
function check($cond, $name) {
    global $passed;
    if (!$cond) { throw new RuntimeException('FAIL: ' . $name); }
    $passed++;
}

$ok = ['subject_id' => 'S01', 'split' => 'test', 'age_confirmed_18' => '1', 'consent' => '1', 'retention_until' => '2027-06-01'];
check(iris_research_validate_subject($ok, '2026-12-08') === [], 'Hồ sơ hợp lệ');
foreach ([
    ['subject_id' => 'Le Truong Giang'], ['subject_id' => 'S1'], ['split' => 'train'],
    ['age_confirmed_18' => ''], ['consent' => null], ['retention_until' => '2026-12-01'],
    ['retention_until' => '2030-01-01'], ['retention_until' => '01/06/2027'],
] as $bad) {
    check(iris_research_validate_subject(array_replace($ok, $bad), '2026-12-08') !== [], 'Từ chối: ' . json_encode($bad, JSON_UNESCAPED_UNICODE));
}
check(iris_research_relpath('S07', 'L', 2, 3) === 'S07/L/session2/03.jpg', 'Bố cục subject/eye/session');
foreach ([['../x', 'L', 1, 1], ['S07', 'X', 1, 1], ['S07', 'R', 3, 1], ['S07', 'R', 1, 0], ['S07', 'R', 1, 6]] as $a) {
    check(iris_research_relpath(...$a) === null, 'Đường dẫn sai bị chặn: ' . json_encode($a));
}
$meta = iris_research_metadata(['subject_id' => 'S07', 'eye_side' => 'R', 'session' => 1, 'image_index' => 2, 'quality_ok' => 1],
    ['device' => "Mozilla\x01/5.0", 'resolution' => '1920x1080', 'full_name' => 'Không được lưu']);
check(!isset($meta['full_name']) && $meta['device'] === 'Mozilla/5.0', 'Metadata không lấy trường lạ, lọc ký tự điều khiển');

$pdo = new PDO('sqlite::memory:', null, null, [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
$pdo->exec('CREATE TABLE research_subjects (subject_id TEXT PRIMARY KEY, retention_until TEXT)');
$pdo->exec('CREATE TABLE research_captures (subject_id TEXT, eye_side TEXT, session INT, quality_ok INT)');
$pdo->exec("INSERT INTO research_subjects VALUES ('S98', '2026-01-01'), ('S99', '2027-12-31')");
$pdo->exec("INSERT INTO research_captures VALUES ('S98','L',1,1), ('S99','R',2,0), ('S99','R',2,1)");
$p = iris_research_progress($pdo, 'S99');
check($p['R'][2] === ['total' => 2, 'ok' => 1] && $p['L'][1]['total'] === 0, 'Tiến độ theo mắt/phiên');
$dir = iris_research_root() . '/S98/L/session1';
@mkdir($dir, 0700, true);
file_put_contents("$dir/01.jpg", 'x');
check(iris_research_purge($pdo, null, '2026-12-08') === 1, 'Chỉ xóa người đã hết hạn');
check(!is_dir(iris_research_root() . '/S98'), 'Ảnh của người hết hạn bị xóa khỏi đĩa');
check((int)$pdo->query("SELECT COUNT(*) FROM research_captures WHERE subject_id='S98'")->fetchColumn() === 0, 'Bản ghi bị xóa');
check((int)$pdo->query("SELECT COUNT(*) FROM research_subjects")->fetchColumn() === 1, 'Người còn hạn giữ nguyên');
check(iris_research_purge($pdo, '../etc') === 0, 'Rút đồng ý với mã sai không xóa gì');
check(iris_research_purge($pdo, 'S99') === 1, 'Rút đồng ý xóa ngay');

echo "research.test.php: $passed passed\n";
