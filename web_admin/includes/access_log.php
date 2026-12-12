<?php
require_once __DIR__ . '/runtime_config.php';
require_once __DIR__ . '/biometric_store.php';
require_once __DIR__ . '/pipeline_images.php';

function iris_parse_employee_code($raw): ?int {
    if (!is_string($raw) && !is_int($raw)) {
        return null;
    }
    $code = strtoupper(preg_replace('/\s+/', '', (string)$raw));
    if (!preg_match('/^(?:EMP)?([1-9][0-9]{0,9})$/D', $code, $m)) {
        return null;
    }
    return (int)$m[1];
}

function iris_claimed_employee(PDO $pdo, $raw): array {
    $empId = iris_parse_employee_code($raw);
    if ($empId === null) {
        return ['error' => 'Nhập mã nhân viên (ví dụ 12 hoặc EMP12) trước khi quét.', 'status_code' => 'INVALID_USER_ID'];
    }
    $stmt = $pdo->prepare("SELECT e.*, l.lab_name,
            (SELECT COUNT(*) FROM iris_templates t WHERE t.emp_id = e.emp_id AND t.status = 'ACTIVE') AS template_count
        FROM employees e LEFT JOIN laboratories l ON e.allowed_lab_id = l.lab_id
        WHERE e.emp_id = ? LIMIT 1");
    $stmt->execute([$empId]);
    $employee = $stmt->fetch(PDO::FETCH_ASSOC);
    if (!$employee || (int)$employee['template_count'] === 0) {
        return ['error' => 'Mã nhân viên không tồn tại hoặc chưa đăng ký mống mắt.', 'status_code' => 'NOT_ENROLLED'];
    }
    if (($employee['status'] ?? 'ACTIVE') !== 'ACTIVE') {
        return ['error' => 'Hồ sơ nhân viên đang bị tạm khóa.', 'status_code' => 'SUSPENDED', 'employee' => $employee];
    }
    return ['employee' => $employee];
}

function iris_result_matches_claim($result, int $claimedEmpId): bool {
    require_once __DIR__ . '/biometric_decision.php';
    $candidate = iris_identity_candidate($result);
    return $candidate !== null && (int)$candidate === $claimedEmpId;
}

function iris_pipeline_for_storage($pipeline, ?bool $keepImages = null) {
    if (!is_array($pipeline)) {
        return null;
    }
    $keepImages = $keepImages ?? iris_pipeline_images_enabled();
    $clean = [];
    $saved = 0;
    foreach ($pipeline as $key => $value) {
        if (is_string($value) && strncmp($value, 'data:image', 10) === 0) {
            $ref = $keepImages ? iris_pipeline_image_save($value, iris_pipeline_image_kind($key)) : null;
            if ($ref !== null) {
                $clean[$key] = $ref;
                $saved++;
            }
            continue;
        }
        if ($key === 'vector_sample') {
            continue;
        }
        $clean[$key] = is_array($value) ? iris_pipeline_for_storage($value, $keepImages) : $value;
    }
    if (!array_is_list($pipeline) && (!$keepImages || $saved > 0)) {
        $clean['images_stored'] = $saved > 0;
    }
    return $clean;
}

function iris_log_access(PDO $pdo, array $row): void {
    static $columns = null;
    if ($columns === null) {
        $columns = iris_table_columns($pdo, 'access_logs');
    }
    $result = $row['result'] ?? [];
    $pipeline = iris_pipeline_for_storage($row['pipeline'] ?? ($result['pipeline_details'] ?? null));
    $data = [
        'emp_id' => $row['emp_id'] ?? null,
        'lab_id' => $row['lab_id'] ?? 1,
        'action' => $row['action'],
        'confidence_score' => $row['confidence'] ?? 0.0,
        'ai_reason' => $row['reason'] ?? '',
        'pipeline_details' => $pipeline ? json_encode($pipeline, JSON_UNESCAPED_UNICODE) : null,
    ];
    if (isset($row['match_method'])) {
        $data['match_method'] = $row['match_method'];
    }
    $optional = [
        'model_version' => $result['model_version'] ?? ($row['model_version'] ?? null),
        'threshold' => $result['threshold'] ?? null,
        'latency_ms' => $result['latency_ms'] ?? null,
        'verify_mode' => $result['mode'] ?? ($row['verify_mode'] ?? null),
        'claimed_emp_id' => $row['claimed_emp_id'] ?? null,
    ];
    foreach ($optional as $name => $value) {
        if ($value !== null && in_array($name, $columns, true)) {
            $data[$name] = $value;
        }
    }
    $sql = 'INSERT INTO access_logs (' . implode(', ', array_keys($data)) . ') VALUES ('
        . implode(', ', array_fill(0, count($data), '?')) . ')';
    $pdo->prepare($sql)->execute(array_values($data));
}
