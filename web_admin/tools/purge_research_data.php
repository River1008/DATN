<?php
if (PHP_SAPI !== 'cli') { http_response_code(404); exit(1); }
require_once __DIR__ . '/../config.php';
require_once __DIR__ . '/../includes/research.php';

$subject = $argv[1] ?? null;
$n = iris_research_purge($pdo, $subject);
echo "Đã xóa dữ liệu của $n người tham gia.\n";
