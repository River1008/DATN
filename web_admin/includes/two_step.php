<?php
require_once __DIR__ . '/runtime_config.php';
require_once __DIR__ . '/access_log.php';

const IRIS_CLOSE_FRAMES = 6;

function iris_two_step_required(): bool {
    return in_array(strtolower((string)iris_setting('FACE_REQUIRED', '0')), ['1', 'true', 'yes'], true);
}

function iris_ai_post(string $path, array $fields, int $timeout): array {
    $ch = curl_init(API_BASE_URL . $path);
    curl_setopt_array($ch, [CURLOPT_POST => true, CURLOPT_POSTFIELDS => $fields, CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 3, CURLOPT_TIMEOUT => $timeout]);
    $body = curl_exec($ch);
    $out = ['api_response' => $body, 'http_code' => curl_getinfo($ch, CURLINFO_HTTP_CODE), 'curl_error' => curl_error($ch)];
    curl_close($ch);
    return $out;
}

function iris_upload(string $field): ?CURLFile {
    $file = $_FILES[$field] ?? null;
    if (!$file || $file['error'] !== UPLOAD_ERR_OK || $file['size'] > 8 * 1024 * 1024 || !is_uploaded_file($file['tmp_name'])) {
        return null;
    }
    return new CURLFile($file['tmp_name'], 'image/jpeg', $field . '.jpg');
}

function iris_two_step(PDO $pdo, int $claimedId, string $method, array $logContext): array {
    $step = $_POST['step'] ?? '';
    $denied = fn(string $code, string $message) => ['reply' => ['status' => 'denied', 'door_status' => 'LOCKED',
        'door' => 'LOCKED', 'status_code' => $code, 'message' => $message, 'ai_message' => $message]];

    if ($step === 'face' && ($frame = iris_upload('eye_image'))) {
        $call = iris_ai_post('/face/verify', ['file' => $frame, 'user_id' => 'EMP' . $claimedId,
            'liveness_proof' => $_POST['liveness_proof'] ?? ''], 20);
        $result = json_decode((string)$call['api_response'], true);
        if ($call['http_code'] !== 200 || !is_array($result)) {
            return ['reply' => ['status' => 'error', 'message' => 'Không kết nối được dịch vụ AI (bước khuôn mặt).']];
        }
        if (!empty($result['success'])) {
            return ['reply' => ['status' => 'face_ok', 'face_ticket' => $result['face_ticket'],
                'face_score' => $result['face_score'] ?? null, 'message' => $result['message'] ?? '']];
        }
        iris_log_access($pdo, $logContext + ['action' => 'ENTRY_DENIED', 'claimed_emp_id' => $claimedId,
            'verify_mode' => '1:1', 'reason' => '[Bước khuôn mặt] ' . ($result['message'] ?? '')]);
        return $denied($result['status_code'] ?? 'FACE_MISMATCH', $result['message'] ?? 'Khuôn mặt không khớp.');
    }

    if ($step === 'iris') {
        $fields = ['face_ticket' => $_POST['face_ticket'] ?? '', 'user_id' => 'EMP' . $claimedId, 'method' => $method];
        $count = 0;
        for ($i = 1; $i <= IRIS_CLOSE_FRAMES; $i++) {
            if ($frame = iris_upload("f$i")) {
                $fields['f' . (++$count)] = $frame;
            }
        }
        if ($count > 0) {
            return iris_ai_post('/iris/verify', $fields, 25);
        }
    }
    return $denied('FACE_REQUIRED', 'Hệ thống yêu cầu quét hai bước. Tải lại trang rồi quét lại.');
}
