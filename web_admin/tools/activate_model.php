<?php
if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit('Chỉ chạy bằng dòng lệnh.');
}
require_once __DIR__ . '/../config.php';
require_once __DIR__ . '/../includes/biometric_store.php';

$m = iris_model_info(true);
echo "Mô hình: {$m['model_version']} ({$m['source']})\n";
echo "  Phân vùng : {$m['segmentation_label']}\n";
echo "  Embedding : {$m['embedding_label']} ({$m['embedding_dim']} chiều)\n";
echo "  Quy tắc   : {$m['decision']}, ngưỡng {$m['threshold']}\n";

if (!in_array('model_version', iris_table_columns($pdo, 'iris_templates'), true)) {
    fwrite(STDERR, "CSDL chưa có iris_templates.model_version: chạy database/migration_v5_model_registry.sql\n");
    exit(2);
}

$pdo->beginTransaction();
try {
    $pdo->prepare('INSERT INTO model_versions (model_version, segmentation, embedding, threshold, threshold_source, notes, is_active)
                   VALUES (?, ?, ?, ?, ?, ?, 0)
                   ON DUPLICATE KEY UPDATE segmentation = VALUES(segmentation), embedding = VALUES(embedding),
                       threshold = VALUES(threshold), threshold_source = VALUES(threshold_source)')
        ->execute([$m['model_version'], mb_substr($m['segmentation_label'], 0, 120), mb_substr($m['embedding_label'], 0, 120),
                   $m['threshold'], mb_substr($m['threshold_source'], 0, 255),
                   'Quy tắc ' . $m['decision'] . ($m['source'] === 'manifest' ? '; kích hoạt ' . ($m['activated_at'] ?? '') : '; bản cơ sở')]);
    $pdo->exec('UPDATE model_versions SET is_active = 0');
    $pdo->prepare('UPDATE model_versions SET is_active = 1 WHERE model_version = ?')->execute([$m['model_version']]);
    $pdo->commit();
} catch (Throwable $e) {
    $pdo->rollBack();
    fwrite(STDERR, 'Không ghi được model_versions: ' . $e->getMessage() . "\n");
    exit(2);
}

$count = iris_sync_store($pdo);
echo "Kho mẫu cho AI: $count mẫu của mô hình đang chạy.\n";

$health = @file_get_contents(preg_replace('~/api$~', '', API_BASE_URL) . '/health');
$h = $health ? json_decode($health, true) : null;
if (!$h) {
    echo "CẢNH BÁO: không gọi được dịch vụ AI. Khởi động lại AI (deployment\\Setup.ps1 -NoBrowser) rồi chạy lại.\n";
} elseif (($h['model_version'] ?? '') !== $m['model_version']) {
    echo "CẢNH BÁO: AI đang chạy '{$h['model_version']}', khác manifest. Khởi động lại dịch vụ AI.\n";
} else {
    echo "Dịch vụ AI đang chạy đúng mô hình ({$h['embedding_backbone']}, {$h['embedding_dim']} chiều, {$h['segmentation']}).\n";
}

$stale = iris_employees_needing_reenroll($pdo);
if ($stale) {
    echo "\nNhân viên PHẢI ĐĂNG KÝ LẠI (" . count($stale) . "): mẫu thuộc mô hình cũ, không dùng để mở cửa.\n";
    foreach ($stale as $row) {
        echo "  NV#{$row['emp_id']}  {$row['full_name']}  (mẫu: {$row['old_version']})\n";
    }
} else {
    echo "Không có nhân viên nào phải đăng ký lại.\n";
}
