<?php

require_once __DIR__ . '/includes/runtime_config.php';
require_once __DIR__ . '/includes/model_info.php';

define('API_BASE_URL', 'http://127.0.0.1:8000/api');

try {
    $pdo = new PDO("mysql:host=" . DB_HOST . ";port=" . DB_PORT . ";dbname=" . DB_NAME . ";charset=utf8mb4", DB_USER, DB_PASS);
    $pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
} catch(PDOException $e) {
    die(json_encode([
        "status" => "error", 
        "message" => "LỖI KẾT NỐI DATABASE MYSQL: " . $e->getMessage()
    ]));
}
?>

