<?php
if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit;
}
require_once __DIR__ . '/../config.php';
require_once __DIR__ . '/../includes/biometric_store.php';

if (!in_array('face_vector', iris_table_columns($pdo, 'iris_templates'), true)) {
    $pdo->exec('ALTER TABLE iris_templates ADD COLUMN face_vector LONGTEXT DEFAULT NULL');
}
$columns = array_values(array_intersect(
    ['embedding_vector', 'cnn_vector', 'periocular_vector', 'gabor_vector', 'iriscode_vector', 'face_vector'],
    iris_table_columns($pdo, 'iris_templates')));
iris_biometric_key();
$pdo->beginTransaction();
$changed = 0;
foreach ($pdo->query('SELECT template_id, emp_id, ' . implode(', ', $columns) . ' FROM iris_templates')->fetchAll(PDO::FETCH_ASSOC) as $row) {
    foreach ($columns as $column) {
        $value = $row[$column];
        if ($value === null || $value === '' || iris_is_sealed($value)) {
            continue;
        }
        $aad = iris_template_aad((int)$row['emp_id'], $column);
        $sealed = iris_seal($value, $aad);
        if (iris_open($sealed, $aad) !== $value) {
            $pdo->rollBack();
            fwrite(STDERR, "Giải mã thử không khớp, đã huỷ, không đổi gì.\n");
            exit(1);
        }
        $pdo->prepare("UPDATE iris_templates SET $column = ? WHERE template_id = ?")->execute([$sealed, $row['template_id']]);
        $changed++;
    }
}
$pdo->commit();
echo "Đã mã hoá $changed ô. Bộ đệm cho AI: " . iris_sync_store($pdo) . " mẫu (đã mã hoá).\n";
