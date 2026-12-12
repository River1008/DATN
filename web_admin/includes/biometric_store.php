<?php

require_once __DIR__ . '/model_info.php';
require_once __DIR__ . '/biometric_crypto.php';

if (!defined('IRIS_CNN_DIM')) {
    define('IRIS_CNN_DIM', iris_model_info()['embedding_dim']);
}
const IRIS_PERIOCULAR_DIM = 1280;
const IRIS_IRISCODE_BYTES = 16384;
const IRIS_GABOR_DIM = 64;
const IRIS_FACE_DIM = 512;
const IRIS_TEMPLATES_PER_EMPLOYEE = 3;
const IRIS_MAX_TEMPLATES = 6;

function iris_iriscode_valid($vector): bool {
    if (!is_array($vector) || count($vector) !== IRIS_IRISCODE_BYTES) {
        return false;
    }
    foreach ($vector as $v) {
        if (!(is_int($v) || (is_float($v) && floor($v) == $v)) || $v < 0 || $v > 255) {
            return false;
        }
    }
    return true;
}

function iris_vector_valid($vector, int $dim): bool {
    if (!is_array($vector) || count($vector) !== $dim) {
        return false;
    }
    foreach ($vector as $value) {
        if (!is_int($value) && !is_float($value) && !(is_string($value) && is_numeric($value))) {
            return false;
        }
        if (!is_finite((float)$value)) {
            return false;
        }
    }
    return true;
}

function iris_validate_templates($templates): array {
    if (!is_array($templates) || count($templates) < IRIS_TEMPLATES_PER_EMPLOYEE
        || count($templates) > IRIS_MAX_TEMPLATES) {
        throw new RuntimeException('Cần đủ 3 lần chụp (tối đa 6 mẫu: 3 lần x 2 mắt).');
    }
    $valid = [];
    foreach ($templates as $t) {
        if (!is_array($t)) {
            throw new RuntimeException('Dữ liệu mẫu mống mắt không hợp lệ.');
        }
        $index = intval($t['template_index'] ?? 0);
        if ($index < 1 || $index > count($templates) || isset($valid[$index])) {
            throw new RuntimeException('Thứ tự mẫu phải liên tiếp từ 1 và không trùng nhau.');
        }
        if (($t['status'] ?? 'ACTIVE') !== 'ACTIVE') {
            throw new RuntimeException("Mẫu #$index chưa đạt chất lượng.");
        }
        $activeVersion = iris_model_info()['model_version'];
        if (isset($t['model_version']) && $t['model_version'] !== $activeVersion) {
            throw new RuntimeException("Mẫu #$index do mô hình '" . $t['model_version'] . "' tạo, hệ thống đang dùng '"
                . $activeVersion . "'. Khởi động lại dịch vụ AI rồi chụp lại.");
        }
        $cnn = $t['cnn_vector'] ?? $t['embedding'] ?? null;
        if (!iris_vector_valid($cnn, IRIS_CNN_DIM)) {
            throw new RuntimeException("Mẫu #$index: vector mống mắt phải có " . IRIS_CNN_DIM . ' giá trị hợp lệ.');
        }
        $gabor = $t['gabor_vector'] ?? null;
        if (!iris_vector_valid($gabor, IRIS_GABOR_DIM)) {
            $got = is_array($gabor) ? count($gabor) : 0;
            throw new RuntimeException("Mẫu #$index: vector Gabor phải có " . IRIS_GABOR_DIM . " giá trị (nhận $got).");
        }
        $peri = $t['periocular_vector'] ?? null;
        if (!iris_vector_valid($peri, IRIS_PERIOCULAR_DIM)) {
            throw new RuntimeException("Mẫu #$index: vector vùng quanh mắt phải có " . IRIS_PERIOCULAR_DIM . ' giá trị hợp lệ.');
        }
        $code = $t['iriscode_vector'] ?? null;
        if ($code !== null && !iris_iriscode_valid($code)) {
            throw new RuntimeException("Mẫu #$index: IrisCode phải có " . IRIS_IRISCODE_BYTES . ' byte (0-255).');
        }
        if ($code === null && iris_model_info()['decision'] === 'iriscode') {
            throw new RuntimeException("Mẫu #$index thiếu IrisCode. Khởi động lại dịch vụ AI rồi chụp lại.");
        }
        $face = $t['face_vector'] ?? null;
        if ($face !== null && !iris_vector_valid($face, IRIS_FACE_DIM)) {
            throw new RuntimeException("Mẫu #$index: vector khuôn mặt phải có " . IRIS_FACE_DIM . ' giá trị.');
        }
        if ($face === null && in_array(strtolower((string)iris_setting('FACE_REQUIRED', '0')), ['1', 'true', 'yes'], true)) {
            throw new RuntimeException("Mẫu #$index thiếu khuôn mặt. Đăng ký bằng trang hai bước (mặt rồi mống mắt).");
        }
        $valid[$index] = [
            'face' => $face === null ? null : array_map('floatval', $face),
            'iriscode' => $code === null ? null : array_map('intval', $code),
            'template_index' => $index,
            'cnn' => array_map('floatval', $cnn),
            'periocular' => array_map('floatval', $peri),
            'gabor' => array_map('floatval', $gabor),
            'quality_score' => floatval($t['quality_score'] ?? 0),
            'model_version' => $activeVersion,
        ];
    }
    ksort($valid);
    return $valid;
}

function iris_table_columns(PDO $pdo, string $table): array {
    $stmt = $pdo->query("SELECT * FROM $table LIMIT 0");
    $columns = [];
    for ($i = 0; $i < $stmt->columnCount(); $i++) {
        $meta = $stmt->getColumnMeta($i);
        $columns[] = $meta['name'];
    }
    return $columns;
}

function iris_save_templates(PDO $pdo, int $empId, array $validTemplates): void {
    $columns = iris_table_columns($pdo, 'iris_templates');
    foreach (['template_index', 'cnn_vector', 'periocular_vector', 'gabor_vector', 'quality_score', 'status'] as $required) {
        if (!in_array($required, $columns, true)) {
            throw new RuntimeException("CSDL thiếu cột iris_templates.$required. Hãy chạy database/migration_v3_biometric_store.sql.");
        }
    }
    $withVersion = in_array('model_version', $columns, true);
    $withCode = in_array('iriscode_vector', $columns, true);
    $withFace = in_array('face_vector', $columns, true);
    if (!$withFace && array_filter(array_column($validTemplates, 'face'))) {
        throw new RuntimeException('CSDL chưa có cột face_vector. Chạy web_admin/tools/encrypt_templates.php.');
    }
    $seal = fn(string $column, $value) => iris_seal(json_encode($value), iris_template_aad($empId, $column));
    $pdo->beginTransaction();
    try {
        $pdo->prepare('DELETE FROM iris_templates WHERE emp_id = ?')->execute([$empId]);
        $insert = $pdo->prepare('INSERT INTO iris_templates
            (emp_id, template_index, embedding_vector, cnn_vector, periocular_vector, gabor_vector, quality_score, status'
            . ($withVersion ? ', model_version' : '') . ($withCode ? ', iriscode_vector' : '') . ($withFace ? ', face_vector' : '') . ')
            VALUES (?, ?, ?, ?, ?, ?, ?, ?' . ($withVersion ? ', ?' : '') . ($withCode ? ', ?' : '') . ($withFace ? ', ?' : '') . ')');
        foreach ($validTemplates as $t) {
            $values = [$empId, $t['template_index'], $seal('embedding_vector', $t['cnn']), $seal('cnn_vector', $t['cnn']),
                $seal('periocular_vector', $t['periocular']), $seal('gabor_vector', $t['gabor']), $t['quality_score'], 'ACTIVE'];
            if ($withVersion) {
                $values[] = $t['model_version'] ?? iris_model_info()['model_version'];
            }
            if ($withCode) {
                $values[] = isset($t['iriscode']) ? $seal('iriscode_vector', $t['iriscode']) : null;
            }
            if ($withFace) {
                $values[] = isset($t['face']) ? $seal('face_vector', $t['face']) : null;
            }
            $insert->execute($values);
        }
        if (in_array('iris_enrolled', iris_table_columns($pdo, 'employees'), true)) {
            $pdo->prepare('UPDATE employees SET iris_enrolled = 1 WHERE emp_id = ?')->execute([$empId]);
        }
        $pdo->commit();
    } catch (Throwable $e) {
        if ($pdo->inTransaction()) {
            $pdo->rollBack();
        }
        throw $e;
    }
}

function iris_store_entries(PDO $pdo): array {
    $columns = iris_table_columns($pdo, 'iris_templates');
    $has = fn($c) => in_array($c, $columns, true);
    $select = ['t.template_id', 't.emp_id', 't.embedding_vector'];
    foreach (['template_index', 'cnn_vector', 'periocular_vector', 'gabor_vector', 'iriscode_vector', 'face_vector', 'status'] as $c) {
        if ($has($c)) {
            $select[] = "t.$c";
        }
    }
    $where = "e.status = 'ACTIVE'" . ($has('status') ? " AND (t.status IS NULL OR t.status = 'ACTIVE')" : '');
    if ($has('model_version')) {
        $where .= ' AND COALESCE(t.model_version, ' . $pdo->quote(IRIS_BASELINE_MODEL_VERSION) . ') = '
            . $pdo->quote(iris_model_info()['model_version']);
    }
    $sql = 'SELECT ' . implode(', ', $select) . ' FROM iris_templates t
            JOIN employees e ON e.emp_id = t.emp_id
            WHERE ' . $where . ' ORDER BY t.emp_id, t.template_id';
    $entries = [];
    foreach ($pdo->query($sql)->fetchAll(PDO::FETCH_ASSOC) as $row) {
        $read = fn(string $column) => json_decode((string)iris_open($row[$column] ?? null,
            iris_template_aad((int)$row['emp_id'], $column)), true);
        $cnn = $read('cnn_vector');
        if (!iris_vector_valid($cnn, IRIS_CNN_DIM)) {
            $cnn = $read('embedding_vector');
        }
        if (!iris_vector_valid($cnn, IRIS_CNN_DIM)) {
            continue;
        }
        $entry = ['cnn' => array_map('floatval', $cnn)];
        $peri = $read('periocular_vector');
        if (iris_vector_valid($peri, IRIS_PERIOCULAR_DIM)) {
            $entry['periocular'] = array_map('floatval', $peri);
        }
        $gabor = $read('gabor_vector');
        if (iris_vector_valid($gabor, IRIS_GABOR_DIM)) {
            $entry['gabor'] = array_map('floatval', $gabor);
        }
        $code = $read('iriscode_vector');
        if (iris_iriscode_valid($code)) {
            $entry['iriscode'] = array_map('intval', $code);
        }
        $face = $read('face_vector');
        if (iris_vector_valid($face, IRIS_FACE_DIM)) {
            $entry['face'] = array_map('floatval', $face);
        }
        $slot = !empty($row['template_index']) ? $row['template_index'] : ('L' . $row['template_id']);
        $entries['EMP' . $row['emp_id'] . '_T' . $slot] = $entry;
    }
    return $entries;
}

function iris_employees_needing_reenroll(PDO $pdo, bool $activeOnly = true): array {
    if (!in_array('model_version', iris_table_columns($pdo, 'iris_templates'), true)) {
        return [];
    }
    $current = $pdo->quote(iris_model_info()['model_version']);
    $base = $pdo->quote(IRIS_BASELINE_MODEL_VERSION);
    $sql = "SELECT e.emp_id, e.full_name, MAX(COALESCE(t.model_version, $base)) AS old_version
            FROM employees e JOIN iris_templates t ON t.emp_id = e.emp_id
            " . ($activeOnly ? "WHERE e.status = 'ACTIVE'" : '') . "
            GROUP BY e.emp_id, e.full_name
            HAVING SUM(CASE WHEN COALESCE(t.model_version, $base) = $current THEN 1 ELSE 0 END) = 0
            ORDER BY e.emp_id";
    return $pdo->query($sql)->fetchAll(PDO::FETCH_ASSOC);
}

function iris_template_state(PDO $pdo, int $empId): string {
    $columns = iris_table_columns($pdo, 'iris_templates');
    $stmt = $pdo->prepare('SELECT ' . (in_array('model_version', $columns, true) ? 'model_version' : 'NULL AS model_version')
        . ' FROM iris_templates WHERE emp_id = ?');
    $stmt->execute([$empId]);
    $versions = $stmt->fetchAll(PDO::FETCH_COLUMN);
    if (!$versions) {
        return 'none';
    }
    $current = iris_model_info()['model_version'];
    foreach ($versions as $v) {
        if (($v ?? IRIS_BASELINE_MODEL_VERSION) === $current) {
            return 'current';
        }
    }
    return 'stale';
}

function iris_write_store_atomic(string $path, array $entries): void {
    $dir = dirname($path);
    if (!is_dir($dir) && !mkdir($dir, 0775, true) && !is_dir($dir)) {
        throw new RuntimeException('Không tạo được thư mục kho mẫu sinh trắc.');
    }
    $json = json_encode((object)$entries);
    if ($json === false) {
        throw new RuntimeException('Không mã hóa được kho mẫu sinh trắc.');
    }
    if ($entries) {
        $json = iris_seal($json, IRIS_CACHE_AAD);
    }
    $tmp = $path . '.tmp-' . bin2hex(random_bytes(4));
    if (file_put_contents($tmp, $json, LOCK_EX) === false) {
        throw new RuntimeException('Không ghi được file tạm của kho mẫu sinh trắc.');
    }
    if (!rename($tmp, $path)) {
        @unlink($tmp);
        throw new RuntimeException('Không thay được file kho mẫu sinh trắc.');
    }
    $meta = ['synced_at' => date('c'), 'entries' => count($entries), 'sha256' => hash('sha256', $json)];
    @file_put_contents($path . '.sync.json', json_encode($meta, JSON_PRETTY_PRINT), LOCK_EX);
}

function iris_sync_store(PDO $pdo, ?string $path = null): int {
    $entries = iris_store_entries($pdo);
    iris_write_store_atomic($path ?? IRIS_BIOMETRIC_FILE, $entries);
    return count($entries);
}

function iris_delete_employee(PDO $pdo, int $empId): bool {
    $pdo->beginTransaction();
    try {
        $stmt = $pdo->prepare('SELECT full_name FROM employees WHERE emp_id = ?');
        $stmt->execute([$empId]);
        $name = $stmt->fetchColumn();
        if ($name === false) {
            $pdo->rollBack();
            return false;
        }
        $pdo->prepare("UPDATE access_logs SET emp_id = NULL, ai_reason = CONCAT(?, COALESCE(ai_reason, ''))
                       WHERE emp_id = ?")
            ->execute(["[Nhân viên đã xóa #$empId: $name] ", $empId]);
        $pdo->prepare('DELETE FROM employees WHERE emp_id = ?')->execute([$empId]);
        $pdo->commit();
        return true;
    } catch (Throwable $e) {
        $pdo->rollBack();
        throw $e;
    }
}

function iris_try_sync_store(PDO $pdo): array {
    try {
        return ['ok' => true, 'entries' => iris_sync_store($pdo)];
    } catch (Throwable $e) {
        error_log('[biometric_store] sync failed: ' . $e->getMessage());
        return ['ok' => false, 'error' => $e->getMessage()];
    }
}

function iris_lab_access_allowed(PDO $pdo, array $employee, int $labId): bool {
    if (($employee['status'] ?? '') !== 'ACTIVE') {
        return false;
    }
    if (isset($employee['allowed_lab_id']) && intval($employee['allowed_lab_id']) === $labId) {
        return true;
    }
    try {
        $stmt = $pdo->prepare('SELECT expires_at FROM lab_permissions WHERE emp_id = ? AND lab_id = ?');
        $stmt->execute([$employee['emp_id'], $labId]);
        foreach ($stmt->fetchAll(PDO::FETCH_ASSOC) as $row) {
            if (empty($row['expires_at']) || strtotime($row['expires_at']) > time()) {
                return true;
            }
        }
    } catch (PDOException $e) {
    }
    return false;
}
