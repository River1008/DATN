<?php
if (PHP_SAPI !== 'cli') { http_response_code(404); exit(1); }
require dirname(__DIR__) . '/web_admin/includes/runtime_config.php';
$init = in_array('--init', $argv, true);
try {
    if (!preg_match('/^[A-Za-z0-9_]+$/', DB_NAME)) throw new RuntimeException('Invalid DB_NAME');
    $pdo = new PDO('mysql:host='.DB_HOST.';port='.DB_PORT.';charset=utf8mb4', DB_USER, DB_PASS,
        [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION, PDO::ATTR_TIMEOUT => 5]);
    $q = $pdo->prepare('SELECT SCHEMA_NAME FROM INFORMATION_SCHEMA.SCHEMATA WHERE SCHEMA_NAME=?');
    $q->execute([DB_NAME]);
    $exists = (bool)$q->fetchColumn();
    if (!$exists && !$init) throw new RuntimeException('Database missing: run CAI_DAT_VA_CHAY.bat');
    $fresh = !$exists;
    if (!$exists) $pdo->exec('CREATE DATABASE `'.DB_NAME.'` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci');
    $pdo->exec('USE `'.DB_NAME.'`');
    $tables = $pdo->query('SHOW TABLES')->fetchAll(PDO::FETCH_COLUMN);
    if (!$tables && $init) {
        $sql = file_get_contents(__DIR__.'/schema-fresh.sql');
        foreach (explode(';', $sql) as $statement) {
            if (trim($statement) !== '') $pdo->exec($statement);
        }
        $fresh = true;
        if (!is_dir(dirname(__DIR__).'/.runtime')) mkdir(dirname(__DIR__).'/.runtime', 0700, true);
        $relative = '.runtime/iris_database.json';
        $path = dirname(__DIR__).'/'.$relative;
        if (is_file($path)) {
            $relative = '.runtime/iris_database_'.DB_NAME.'_'.bin2hex(random_bytes(4)).'.json';
            $path = dirname(__DIR__).'/'.$relative;
        }
        if (file_put_contents($path, '{}', LOCK_EX) === false) throw new RuntimeException('Cannot create empty biometric store');
        $irisLocal['BIOMETRIC_FILE'] = $relative;
        if (file_put_contents($irisLocalFile, json_encode($irisLocal, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES), LOCK_EX) === false) {
            throw new RuntimeException('Cannot save .runtime/config.json');
        }
    }
    $adminNote = null;
    if ($init) {
        foreach (['migration_v4_outline.sql', 'migration_v5_model_registry.sql'] as $file) {
            $migration = dirname(__DIR__).'/database/'.$file;
            if (!is_file($migration)) continue;
            $sql = preg_replace('/^\s*--.*$/m', '', file_get_contents($migration));
            foreach (explode(';', $sql) as $statement) {
                if (trim($statement) !== '') $pdo->exec($statement);
            }
        }
        require_once dirname(__DIR__).'/web_admin/includes/admin_auth.php';
        if (iris_admin_count($pdo) === 0) {
            $initial = getenv('IRIS_ADMIN_INITIAL_PASSWORD') ?: iris_admin_random_password();
            iris_admin_set_password($pdo, 'admin', $initial);
            $noteFile = dirname(__DIR__).'/.runtime/MAT_KHAU_ADMIN_BAN_DAU.txt';
            if (!is_dir(dirname($noteFile))) mkdir(dirname($noteFile), 0700, true);
            file_put_contents($noteFile, "Tai khoan: admin\nMat khau ban dau: $initial\n"
                ."Doi ngay: php web_admin\\tools\\set_admin_password.php admin\n", LOCK_EX);
            $adminNote = 'Tai khoan admin moi; mat khau ban dau trong .runtime/MAT_KHAU_ADMIN_BAN_DAU.txt';
        }
    }
    $missing = [];
    $spec = json_decode(file_get_contents(__DIR__.'/schema-columns.json'), true);
    $tables = $pdo->query('SHOW TABLES')->fetchAll(PDO::FETCH_COLUMN);
    foreach ($spec as $table => $required) {
        if (!in_array($table, $tables, true)) { $missing[] = $table; continue; }
        $columns = $pdo->query('SHOW COLUMNS FROM `'.$table.'`')->fetchAll(PDO::FETCH_COLUMN);
        foreach (array_diff($required, $columns) as $column) $missing[] = "$table.$column";
    }
    if ($missing) throw new RuntimeException('Schema incomplete (backup and migrate first): '.implode(', ', $missing));
    echo json_encode(array_filter(['ok'=>true, 'database'=>DB_NAME, 'fresh'=>$fresh, 'tables'=>count($spec), 'admin'=>$adminNote], fn($v) => $v !== null), JSON_UNESCAPED_UNICODE).PHP_EOL;
} catch (Throwable $e) {
    fwrite(STDERR, 'DATABASE: '.$e->getMessage().PHP_EOL);
    exit(2);
}
