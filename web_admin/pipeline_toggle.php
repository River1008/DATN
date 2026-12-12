<?php
require_once __DIR__ . '/auth_guard.php';
require_admin();
require_once __DIR__ . '/includes/http_security.php';
iris_reject_cross_site_write();
require_once __DIR__ . '/includes/pipeline_images.php';

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $flag = iris_pipeline_images_off_flag();
    if (($_POST['store'] ?? '') === '0') {
        @file_put_contents($flag, date('c'));
    } elseif (is_file($flag)) {
        @unlink($flag);
    }
}
header('Location: tracking.php');
