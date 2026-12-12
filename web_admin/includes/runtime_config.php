<?php
$irisRoot = dirname(__DIR__, 2);
$irisLocalFile = $irisRoot . '/.runtime/config.json';
$irisLocal = is_file($irisLocalFile) ? json_decode(preg_replace('/^\xEF\xBB\xBF/', '', file_get_contents($irisLocalFile)), true) : [];
if (!is_array($irisLocal)) {
    throw new RuntimeException('Invalid .runtime/config.json');
}
function iris_setting($name, $default) {
    global $irisLocal;
    $value = getenv('IRIS_' . $name);
    return $value !== false ? $value : ($irisLocal[$name] ?? $default);
}
date_default_timezone_set(iris_setting('TIMEZONE', 'Asia/Ho_Chi_Minh'));
define('DB_HOST', iris_setting('DB_HOST', '127.0.0.1'));
define('DB_PORT', iris_setting('DB_PORT', '3306'));
define('DB_USER', iris_setting('DB_USER', 'root'));
define('DB_PASS', iris_setting('DB_PASS', ''));
define('DB_NAME', iris_setting('DB_NAME', 'iris_lab_security'));
$irisJson = iris_setting('BIOMETRIC_FILE', 'ai_service/iris_database.json');
define('IRIS_BIOMETRIC_FILE', preg_match('~^(?:[A-Za-z]:[\\\\/]|/)~', $irisJson) ? $irisJson : $irisRoot . '/' . $irisJson);
