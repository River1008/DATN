<?php
require_once __DIR__ . '/includes/http_security.php';
iris_send_security_headers();
iris_session_start();
iris_reject_cross_site_write();

$_SESSION = [];
if (ini_get("session.use_cookies")) {
    $params = session_get_cookie_params();
    setcookie(session_name(), '', time() - 42000,
        $params["path"], $params["domain"],
        $params["secure"], $params["httponly"]
    );
}
session_destroy();

header("Location: login.php?msg=logged_out");
exit;
?>
