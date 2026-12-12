<?php

function iris_session_start(): void {
    if (session_status() !== PHP_SESSION_NONE) return;
    session_set_cookie_params([
        'lifetime' => 0,
        'path'     => '/',
        'secure'   => !empty($_SERVER['HTTPS']),
        'httponly' => true,
        'samesite' => 'Lax',
    ]);
    session_start();
}

function iris_send_security_headers(): void {
    if (PHP_SAPI === 'cli' || headers_sent()) return;
    header('X-Frame-Options: SAMEORIGIN');
    header('X-Content-Type-Options: nosniff');
    header('Referrer-Policy: same-origin');
}

function iris_reject_cross_site_write(): void {
    if (PHP_SAPI === 'cli') return;
    $method = $_SERVER['REQUEST_METHOD'] ?? 'GET';
    if (in_array($method, ['GET', 'HEAD', 'OPTIONS'], true)) return;
    $site = $_SERVER['HTTP_SEC_FETCH_SITE'] ?? '';
    if ($site !== '') {
        if (in_array($site, ['same-origin', 'none'], true)) return;
        iris_forbid_cross_site();
    }
    $origin = $_SERVER['HTTP_ORIGIN'] ?? '';
    if ($origin !== '' && $origin !== 'null') {
        $originHost = parse_url($origin, PHP_URL_HOST);
        $originPort = parse_url($origin, PHP_URL_PORT);
        $hostHeader = $_SERVER['HTTP_HOST'] ?? '';
        $normalized = $originHost . ($originPort ? ':' . $originPort : '');
        if (!hash_equals(strtolower($hostHeader), strtolower((string)$normalized))) iris_forbid_cross_site();
    } elseif ($origin === 'null') {
        iris_forbid_cross_site();
    }
}

function iris_forbid_cross_site(): void {
    http_response_code(403);
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode(['status' => 'error', 'message' => 'Yêu cầu bị chặn: không đến từ chính trang quản trị này.'], JSON_UNESCAPED_UNICODE);
    exit;
}

const IRIS_LOGIN_MAX_FAILURES = 5;
const IRIS_LOGIN_WINDOW_SECONDS = 900;

function iris_login_throttle_file(): string {
    $dir = dirname(__DIR__, 2) . '/.runtime';
    if (!is_dir($dir)) @mkdir($dir, 0700, true);
    return $dir . '/login_attempts.json';
}

function iris_login_throttle_key(string $username): string {
    return hash('sha256', ($_SERVER['REMOTE_ADDR'] ?? 'cli') . '|' . mb_strtolower(trim($username), 'UTF-8'));
}

function iris_login_throttle_update(callable $mutate): array {
    $file = iris_login_throttle_file();
    $fh = @fopen($file, 'c+');
    if (!$fh) return [];
    flock($fh, LOCK_EX);
    $data = json_decode(stream_get_contents($fh) ?: '[]', true);
    if (!is_array($data)) $data = [];
    $now = time();
    foreach ($data as $k => $times) {
        $data[$k] = array_values(array_filter((array)$times, fn($t) => $now - (int)$t < IRIS_LOGIN_WINDOW_SECONDS));
        if (!$data[$k]) unset($data[$k]);
    }
    $data = $mutate($data, $now);
    ftruncate($fh, 0); rewind($fh);
    fwrite($fh, json_encode($data));
    flock($fh, LOCK_UN); fclose($fh);
    return $data;
}

function iris_login_locked_seconds(string $username): int {
    $key = iris_login_throttle_key($username);
    $locked = 0;
    iris_login_throttle_update(function ($data, $now) use ($key, &$locked) {
        $times = $data[$key] ?? [];
        if (count($times) >= IRIS_LOGIN_MAX_FAILURES) $locked = max(0, IRIS_LOGIN_WINDOW_SECONDS - ($now - max($times)));
        return $data;
    });
    return $locked;
}

function iris_login_record_failure(string $username): void {
    $key = iris_login_throttle_key($username);
    iris_login_throttle_update(function ($data, $now) use ($key) { $data[$key][] = $now; return $data; });
}

function iris_login_clear_failures(string $username): void {
    $key = iris_login_throttle_key($username);
    iris_login_throttle_update(function ($data) use ($key) { unset($data[$key]); return $data; });
}
