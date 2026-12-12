<?php
require_once __DIR__ . '/runtime_config.php';

function iris_biometric_key(): string {
    static $keys = [];
    $path = (string)iris_setting('BIOMETRIC_KEY_FILE', dirname(__DIR__, 2) . '/.runtime/biometric.key');
    if (isset($keys[$path])) {
        return $keys[$path];
    }
    if (!is_file($path)) {
        $dir = dirname($path);
        if (!is_dir($dir) && !@mkdir($dir, 0775, true) && !is_dir($dir)) {
            throw new RuntimeException('Không tạo được thư mục chứa khoá mã hoá.');
        }
        $handle = @fopen($path, 'x');
        if ($handle !== false) {
            fwrite($handle, base64_encode(random_bytes(32)));
            fclose($handle);
        }
    }
    $key = base64_decode(trim((string)@file_get_contents($path)), true);
    if ($key === false || strlen($key) !== 32) {
        throw new RuntimeException('Khoá mã hoá mẫu sinh trắc thiếu hoặc hỏng (.runtime/biometric.key).');
    }
    return $keys[$path] = $key;
}

function iris_seal(string $plain, string $aad): string {
    $iv = random_bytes(12);
    $tag = '';
    $cipher = openssl_encrypt($plain, 'aes-256-gcm', iris_biometric_key(), OPENSSL_RAW_DATA, $iv, $tag, $aad, 16);
    if ($cipher === false) {
        throw new RuntimeException('Không mã hoá được mẫu sinh trắc.');
    }
    return json_encode(['enc' => 'gcm1', 'd' => base64_encode($iv . $tag . $cipher)]);
}

function iris_is_sealed($stored): bool {
    return is_string($stored) && strncmp($stored, '{"enc":"gcm1"', 13) === 0;
}

function iris_open($stored, string $aad): ?string {
    if (!iris_is_sealed($stored)) {
        return null;
    }
    $raw = base64_decode((string)(json_decode($stored, true)['d'] ?? ''), true);
    if ($raw === false || strlen($raw) < 29) {
        return null;
    }
    $plain = openssl_decrypt(substr($raw, 28), 'aes-256-gcm', iris_biometric_key(), OPENSSL_RAW_DATA,
        substr($raw, 0, 12), substr($raw, 12, 16), $aad);
    return $plain === false ? null : $plain;
}

function iris_template_aad(int $empId, string $column): string {
    return "iris_templates:$empId:$column";
}

const IRIS_CACHE_AAD = 'iris_cache';
