<?php
require_once 'auth_guard.php';
require_admin();
require_once 'config.php';
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
const CALIBRATION_FILE_NAME = 'calibration.jsonl';

function calibration_path(): string {
    $dir = dirname(__DIR__) . DIRECTORY_SEPARATOR . '.runtime';
    if (!is_dir($dir)) {
        mkdir($dir, 0775, true);
    }
    return $dir . DIRECTORY_SEPARATOR . CALIBRATION_FILE_NAME;
}

function calibration_summary(string $path): array {
    $captures = [];
    if (is_file($path)) {
        foreach (file($path, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES) as $line) {
            $row = json_decode($line, true);
            if (is_array($row) && isset($row['standing'])) {
                $captures[$row['standing']] = ($captures[$row['standing']] ?? 0) + 1;
            }
        }
    }
    ksort($captures);
    return $captures;
}

if (($_GET['action'] ?? '') === 'summary') {
    echo json_encode(['success' => true, 'captures' => calibration_summary(calibration_path())]);
    exit;
}
if ($_SERVER['REQUEST_METHOD'] !== 'POST' || !isset($_FILES['eye_image'])) {
    http_response_code(400);
    echo json_encode(['success' => false, 'message' => 'Yêu cầu hiệu chỉnh không hợp lệ.']);
    exit;
}
$standing = intval($_POST['standing_emp'] ?? 0);
$stmt = $pdo->prepare("SELECT emp_id FROM employees WHERE emp_id = ? AND status = 'ACTIVE'");
$stmt->execute([$standing]);
if ($standing <= 0 || !$stmt->fetchColumn()) {
    http_response_code(400);
    echo json_encode(['success' => false, 'message' => 'Chọn đúng nhân viên đang đứng trước camera.']);
    exit;
}
set_time_limit(30);
$ch = curl_init(API_BASE_URL . '/calibration/scores');
curl_setopt_array($ch, [
    CURLOPT_POST => true,
    CURLOPT_POSTFIELDS => ['file' => new CURLFile($_FILES['eye_image']['tmp_name'], 'image/jpeg', 'calibration.jpg'),
                           'liveness_proof' => $_POST['liveness_proof'] ?? ''],
    CURLOPT_RETURNTRANSFER => true, CURLOPT_CONNECTTIMEOUT => 3, CURLOPT_TIMEOUT => 25,
]);
$body = curl_exec($ch);
$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);
$result = is_string($body) ? json_decode($body, true) : null;
if ($status !== 200 || !is_array($result) || empty($result['success'])) {
    http_response_code($status >= 400 ? $status : 502);
    echo json_encode(['success' => false, 'message' => $result['message'] ?? 'Dịch vụ AI không chấm được lần quét này.']);
    exit;
}
$row = ['ts' => date('c'), 'standing' => 'EMP' . $standing, 'model_version' => $result['model_version'] ?? null,
        'frames' => $result['frames']];
file_put_contents(calibration_path(), json_encode($row, JSON_UNESCAPED_UNICODE) . "\n", FILE_APPEND | LOCK_EX);
echo json_encode(['success' => true, 'frames' => $result['frames'], 'frames_with_eyes' => $result['frames_with_eyes'],
                  'captures' => calibration_summary(calibration_path())]);
