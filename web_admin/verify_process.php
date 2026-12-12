<?php
require_once __DIR__ . '/includes/http_security.php';
iris_reject_cross_site_write();
require_once 'config.php';
require_once __DIR__ . '/includes/biometric_decision.php';
require_once __DIR__ . '/includes/biometric_store.php';
require_once __DIR__ . '/includes/access_log.php';
require_once __DIR__ . '/includes/two_step.php';

header('Content-Type: application/json; charset=utf-8');

if ($_SERVER['REQUEST_METHOD'] !== 'POST' || (!isset($_FILES['eye_image']) && ($_POST['step'] ?? '') !== 'iris')) {
    echo json_encode(["status" => "error", "message" => "Yêu cầu không hợp lệ hoặc thiếu dữ liệu ảnh (eye_image)."]);
    exit;
}

set_time_limit(40);
$method = in_array($_POST['method'] ?? '', ['cnn', 'iriscode'], true) ? $_POST['method'] : '';
if (iris_two_step_required()) {
    $method = 'iriscode';
}
$methodTag = $method === 'iriscode' ? '[IrisCode] ' : '';
$lab_id = intval($_POST['lab_id'] ?? 1);

$claim = iris_claimed_employee($pdo, $_POST['employee_code'] ?? '');
if (isset($claim['error'])) {
    iris_log_access($pdo, ['lab_id' => $lab_id, 'action' => 'ENTRY_DENIED',
        'reason' => 'KIOSK: ' . $claim['error'], 'verify_mode' => '1:1',
        'claimed_emp_id' => isset($claim['employee']) ? $claim['employee']['emp_id'] : null]);
    echo json_encode(["status" => "denied", "door_status" => "LOCKED", "door" => "LOCKED",
        "status_code" => $claim['status_code'], "message" => $claim['error'], "ai_message" => $claim['error']]);
    exit;
}
$claimed = $claim['employee'];
$claimedId = (int)$claimed['emp_id'];

if (iris_two_step_required()) {
    $call = iris_two_step($pdo, $claimedId, $method, ['lab_id' => $lab_id]);
    if (isset($call['reply'])) {
        echo json_encode($call['reply']);
        exit;
    }
    ['api_response' => $api_response, 'http_code' => $http_code, 'curl_error' => $curl_error] = $call;
} else {
    $cfile = new CURLFile($_FILES['eye_image']['tmp_name'], $_FILES['eye_image']['type'], $_FILES['eye_image']['name']);
    $ch = curl_init();
    curl_setopt($ch, CURLOPT_URL, API_BASE_URL . "/verify");
    curl_setopt($ch, CURLOPT_POST, 1);
    curl_setopt($ch, CURLOPT_POSTFIELDS, [
        'file' => $cfile,
        'liveness_proof' => $_POST['liveness_proof'] ?? '',
        'user_id' => 'EMP' . $claimedId, 'method' => $method,
    ]);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 3);
    curl_setopt($ch, CURLOPT_TIMEOUT, 10);
    $api_response = curl_exec($ch);
    $http_code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curl_error = curl_error($ch);
    curl_close($ch);
}

if ($http_code !== 200 || !$api_response) {
    iris_log_access($pdo, ['lab_id' => $lab_id, 'action' => 'ENTRY_DENIED', 'claimed_emp_id' => $claimedId,
        'verify_mode' => '1:1', 'reason' => "KIOSK: dịch vụ AI lỗi (HTTP $http_code)"]);
    echo json_encode(["status" => "error", "message" => "Lỗi: Không thể kết nối đến Máy chủ AI Mống mắt (Code: $http_code). " . ($curl_error ?: 'Không phản hồi')]);
    exit;
}

$result = json_decode($api_response, true) ?: [];
$message = $result['message'] ?? '';
$confidence = $result['confidence'] ?? 0.0;
$is_spoof = !empty($result['spoof_detected']) || (strpos($message, 'CẢNH BÁO') !== false) || (strpos($message, 'GIẢ MẠO') !== false);

$verified = !$is_spoof && iris_result_matches_claim($result, $claimedId);
$emp_id = null;
$user_name = null;
if ($verified) {
    if (!iris_lab_access_allowed($pdo, $claimed, $lab_id)) {
        $verified = false;
        $message = 'CHẶN TRUY CẬP: Nhân viên không có quyền vào phòng thí nghiệm này.';
    } else {
        $emp_id = $claimedId;
        $user_name = $claimed['full_name'];
    }
}
$door_status = $verified ? 'UNLOCKED' : 'LOCKED';
$action = $verified ? 'ENTRY_GRANTED' : ($is_spoof ? 'SPOOFING_ATTEMPT' : 'ENTRY_DENIED');

$logReason = $message;
if (!$verified && ($result['status_code'] ?? '') === 'NOT_ENROLLED' && iris_template_state($pdo, $claimedId) === 'stale') {
    $logReason = '[Mẫu thuộc mô hình cũ - cần đăng ký lại] ' . $message;
}
iris_log_access($pdo, ['emp_id' => $emp_id, 'lab_id' => $lab_id, 'action' => $action,
    'confidence' => $confidence, 'reason' => $methodTag . $logReason, 'result' => $result,
    'claimed_emp_id' => $claimedId, 'match_method' => 'HYBRID']);

echo json_encode([
    "status" => $verified ? "success" : "denied",
    "door_status" => $door_status,
    "status_code" => $result['status_code'] ?? null,
    "door" => $door_status,
    "message" => $message,
    "ai_message" => $message,
    "user_name" => $user_name,
    "confidence" => $confidence,
    "model_version" => $result['model_version'] ?? null,
    "latency_ms" => $result['latency_ms'] ?? null,
    "spoof_detected" => $is_spoof,
    "spoof_type" => $result['spoof_type'] ?? null
]);
