<?php
$path = rawurldecode(parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH) ?? '/');
if (strpos($path, "\0") !== false || strpos($path, '\\') !== false || preg_match('~(?:^|/)\.~', $path) ||
    !($path === '/' || $path === '/index.php' || strpos($path, '/web_admin/') === 0) ||
    preg_match('~\.(?:sql|json|log|ini|env|bak)$~i', $path)) {
    http_response_code(404);
    exit('Not found');
}
return false;
