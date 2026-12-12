<?php
if (PHP_SAPI !== 'cli') { http_response_code(404); exit(1); }
require_once __DIR__ . '/../config.php';
require_once __DIR__ . '/../includes/security_audit.php';

$opts = getopt('', ['days::', 'out::']);
$days = max(1, (int)($opts['days'] ?? 30));
$since = date('Y-m-d H:i:s', time() - $days * 86400);
$fmt = fn($v, $suffix = '') => $v === null ? '—' : $v . $suffix;

$lines = ["# Chỉ số vận hành ($days ngày, từ $since)", '', 'Nguồn: bảng access_logs và research_captures. Ô "—" = chưa có dữ liệu.', ''];

$m = iris_dashboard_metrics($pdo, $days);
$lines[] = '## Lượt quét sinh trắc (không tính đăng nhập mật khẩu)';
$lines[] = '';
$lines[] = '| Chỉ số | Giá trị |';
$lines[] = '|---|---|';
$lines[] = "| Lượt quét | {$m['total_scans']} |";
$lines[] = "| Bị từ chối (gồm nghi giả mạo) | {$m['denied']} |";
$lines[] = "| Nghi giả mạo (SPOOFING_ATTEMPT) | {$m['spoofing']} |";
$lines[] = '| Tỷ lệ từ chối | ' . $fmt($m['denial_rate'], '%') . ' |';
$lines[] = "| Lượt xác minh 1:1 | {$m['one_to_one']} |";

$lat = [];
if (iris_column_exists($pdo, 'access_logs', 'latency_ms')) {
    $stmt = $pdo->prepare("SELECT latency_ms FROM access_logs WHERE access_time >= ? AND latency_ms IS NOT NULL
                           AND (match_method IS NULL OR match_method <> 'PASSWORD')");
    $stmt->execute([$since]);
    $lat = array_map('floatval', $stmt->fetchAll(PDO::FETCH_COLUMN));
}
$r1 = fn($v) => $v === null ? null : round($v, 1);
$lines[] = '| Mẫu đo độ trễ | ' . count($lat) . ' |';
$lines[] = '| Độ trễ trung bình | ' . $fmt($lat ? $r1(array_sum($lat) / count($lat)) : null, ' ms') . ' |';
$lines[] = '| Độ trễ P50 | ' . $fmt($r1(iris_percentile($lat, 50)), ' ms') . ' |';
$lines[] = '| Độ trễ P95 | ' . $fmt($r1(iris_percentile($lat, 95)), ' ms') . ' |';
$lines[] = '| Độ trễ lớn nhất | ' . $fmt($lat ? $r1(max($lat)) : null, ' ms') . ' |';
$lines[] = '| Phiên bản mô hình (nhiều nhất trong log) | ' . $fmt($m['model_in_logs']) . ' |';
$lines[] = '';

$lines[] = '## FTA trên bộ mobile scenario (research_captures)';
$lines[] = '';
try {
    $rows = $pdo->query('SELECT s.split, c.session, COUNT(*) total, SUM(c.quality_ok IS NOT NULL) rated, SUM(c.quality_ok = 0) failed
                         FROM research_captures c JOIN research_subjects s ON s.subject_id = c.subject_id
                         GROUP BY s.split, c.session ORDER BY s.split, c.session')->fetchAll(PDO::FETCH_ASSOC);
} catch (PDOException $e) {
    $rows = null;
}
if (!$rows) {
    $lines[] = $rows === null ? 'Chưa có bảng research_captures (chạy migration v4).' : 'Chưa thu ảnh nào.';
} else {
    $lines[] = '| Nhóm | Phiên | Ảnh | Đã đánh giá | Không đạt | FTA |';
    $lines[] = '|---|---|---|---|---|---|';
    foreach ($rows as $r) {
        $fta = (int)$r['rated'] ? round(100 * (int)$r['failed'] / (int)$r['rated'], 1) . '%' : '—';
        $lines[] = "| {$r['split']} | {$r['session']} | {$r['total']} | {$r['rated']} | {$r['failed']} | $fta |";
    }
    $subjects = (int)$pdo->query('SELECT COUNT(*) FROM research_subjects')->fetchColumn();
    $lines[] = '';
    $lines[] = "Người tham gia: $subjects/20 (mục tiêu đề cương: 5 calibration + 15 test, 400 ảnh).";
}
$lines[] = '';
$lines[] = 'FAR/FRR/EER trên dữ liệu công khai: chạy `python -m experiments.evaluate` (ai_service).';

$text = implode("\n", $lines) . "\n";
if (!empty($opts['out'])) {
    if (!is_dir(dirname($opts['out']))) mkdir(dirname($opts['out']), 0775, true);
    file_put_contents($opts['out'], $text);
    echo "Đã ghi {$opts['out']}\n";
} else {
    echo $text;
}
