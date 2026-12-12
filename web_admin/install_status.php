<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
$releaseFile = dirname(__DIR__) . '/release.json';
$release = is_file($releaseFile) ? json_decode(file_get_contents($releaseFile), true) : [];
echo json_encode(['application' => 'iris-lab-security', 'release' => $release['version'] ?? 'development']);
