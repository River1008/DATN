<?php

require_once __DIR__ . '/includes/http_security.php';
iris_send_security_headers();
iris_session_start();
iris_reject_cross_site_write();

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/auth_guard.php';
require_once __DIR__ . '/includes/biometric_decision.php';
require_once __DIR__ . '/includes/access_log.php';
require_once __DIR__ . '/includes/two_step.php';

header('Content-Type: application/json; charset=utf-8');

if ($_SERVER['REQUEST_METHOD'] !== 'POST' || (!isset($_FILES['eye_image']) && ($_POST['step'] ?? '') !== 'iris')) {
    echo json_encode(['status' => 'error', 'message' => 'Yêu cầu không hợp lệ hoặc thiếu dữ liệu ảnh mống mắt.']);
    exit;
}

set_time_limit(40);
$method = in_array($_POST['method'] ?? '', ['cnn', 'iriscode'], true) ? $_POST['method'] : '';
if (iris_two_step_required()) {
    $method = 'iriscode';
}
$methodTag = $method === 'iriscode' ? '[IrisCode] ' : '';

try {
    $claim = iris_claimed_employee($pdo, $_POST['employee_code'] ?? '');
    if (isset($claim['error'])) {
        iris_log_access($pdo, ['action' => 'ENTRY_DENIED', 'verify_mode' => '1:1',
            'reason' => 'ĐĂNG NHẬP THẤT BẠI: ' . $claim['error'],
            'claimed_emp_id' => isset($claim['employee']) ? $claim['employee']['emp_id'] : null]);
        echo json_encode(['status' => 'denied', 'door_status' => 'LOCKED',
            'status_code' => $claim['status_code'], 'message' => $claim['error']]);
        exit;
    }
    $employee = $claim['employee'];
    $claimedId = (int)$employee['emp_id'];

    if (iris_two_step_required()) {
        $call = iris_two_step($pdo, $claimedId, $method, []);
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
        curl_setopt($ch, CURLOPT_POSTFIELDS, ['file' => $cfile, 'liveness_proof' => $_POST['liveness_proof'] ?? '',
                                              'user_id' => 'EMP' . $claimedId, 'method' => $method]);
        curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
        curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 3);
        curl_setopt($ch, CURLOPT_TIMEOUT, 10);
        $api_response = curl_exec($ch);
        $http_code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        $curl_error = curl_error($ch);
        curl_close($ch);
    }

    if ($http_code !== 200 || !$api_response) {
        echo json_encode(['status' => 'error',
            'message' => "Lỗi kết nối Máy chủ AI Mống mắt (HTTP $http_code): " . ($curl_error ?: 'Không phản hồi')]);
        exit;
    }

    $result = json_decode($api_response, true) ?: [];
    $confidence = floatval($result['confidence'] ?? 0.0);
    $ai_message = $result['message'] ?? '';
    $is_spoof = !empty($result['spoof_detected']) || (strpos($ai_message, 'CẢNH BÁO') !== false) || (strpos($ai_message, 'GIẢ MẠO') !== false);

    if ($is_spoof || !iris_result_matches_claim($result, $claimedId)) {
        $log_action = $is_spoof ? 'SPOOFING_ATTEMPT' : 'ENTRY_DENIED';
        iris_log_access($pdo, ['action' => $log_action, 'confidence' => $confidence, 'result' => $result,
            'claimed_emp_id' => $claimedId,
            'reason' => $methodTag . ($is_spoof ? "[CẢNH BÁO GIẢ MẠO]: " : "ĐĂNG NHẬP THẤT BẠI: ") . $ai_message]);
        echo json_encode([
            'status' => 'denied',
            'door_status' => 'LOCKED',
            'status_code' => $result['status_code'] ?? null,
            'spoof_detected' => $is_spoof,
            'spoof_type' => $result['spoof_type'] ?? null,
            'message' => $ai_message ?: "CHẶN TRUY CẬP: Mống mắt không khớp với mã nhân viên đã nhập.",
            'confidence' => $confidence
        ]);
        exit;
    }

    $isAdmin = is_admin_role($employee['role']);
    session_regenerate_id(true);
    $_SESSION['logged_in']   = true;
    $_SESSION['user_id']     = $employee['emp_id'];
    $_SESSION['user_name']   = $employee['full_name'];
    $_SESSION['user_email']  = $employee['email'];
    $_SESSION['user_role']   = $employee['role'];
    $_SESSION['is_admin']    = $isAdmin;
    $_SESSION['auth_method'] = 'IRIS';
    $_SESSION['lab_id']      = $employee['allowed_lab_id'];
    $_SESSION['lab_name']    = $employee['lab_name'] ?? 'Phòng Lab AI';
    $_SESSION['login_time']  = date('H:i:s d/m/Y');

    iris_log_access($pdo, ['emp_id' => $employee['emp_id'], 'lab_id' => $employee['allowed_lab_id'] ?: 1,
        'action' => 'ENTRY_GRANTED', 'confidence' => $confidence, 'result' => $result,
        'claimed_emp_id' => $claimedId,
        'reason' => $methodTag . "ĐĂNG NHẬP SINH TRẮC MỐNG MẮT THÀNH CÔNG [Role: {$employee['role']}]"]);

    echo json_encode([
        'status' => 'success',
        'is_admin' => $isAdmin,
        'user_name' => $employee['full_name'],
        'role' => $employee['role'],
        'confidence' => $confidence,
        'redirect' => $isAdmin ? 'dashboard.php' : 'user_portal.php',
        'message' => "Đăng nhập thành công! Xin chào {$employee['full_name']}."
    ]);

} catch (Exception $e) {
    echo json_encode(['status' => 'error', 'message' => 'Lỗi xử lý máy chủ: ' . $e->getMessage()]);
}
