<?php
require_once __DIR__ . '/auth_guard.php';
require_once __DIR__ . '/includes/pipeline_images.php';

function pipeline_image_fail(int $code, string $message): void {
    http_response_code($code);
    header('Content-Type: text/plain; charset=utf-8');
    header('Cache-Control: no-store');
    exit($message);
}

if (!is_logged_in() || !is_admin()) {
    pipeline_image_fail(403, 'Forbidden');
}
session_write_close();

if (($_SERVER['REQUEST_METHOD'] ?? 'GET') !== 'GET') {
    pipeline_image_fail(405, 'Method not allowed');
}
$name = $_GET['f'] ?? '';
$path = is_string($name) ? iris_pipeline_image_path($name) : null;
if ($path === null) {
    pipeline_image_fail(404, 'Not found');
}

header('Content-Type: ' . (substr($name, -4) === '.png' ? 'image/png' : 'image/jpeg'));
header('Content-Length: ' . filesize($path));
header('Content-Disposition: inline; filename="' . $name . '"');
header('Cache-Control: private, no-store');
header('X-Content-Type-Options: nosniff');
readfile($path);
