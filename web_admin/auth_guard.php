<?php

require_once __DIR__ . '/includes/http_security.php';
iris_send_security_headers();
iris_session_start();
iris_reject_cross_site_write();

function is_logged_in() {
    return (isset($_SESSION['user_id']) && !empty($_SESSION['user_id'])) 
        || (isset($_SESSION['admin_logged_in']) && $_SESSION['admin_logged_in'] === true);
}

function is_admin_role($role) {
    if (empty($role)) return false;
    $r = mb_strtolower(trim($role), 'UTF-8');
    $adminKeywords = ['admin', 'quản trị viên', 'quan tri vien', 'quản trị', 'quan tri', 'administrator', 'giám đốc', 'superadmin'];
    foreach ($adminKeywords as $kw) {
        if (strpos($r, $kw) !== false) {
            return true;
        }
    }
    return false;
}

function is_admin() {
    if (!is_logged_in()) {
        return false;
    }
    if (isset($_SESSION['admin_logged_in']) && $_SESSION['admin_logged_in'] === true) {
        return true;
    }
    if (isset($_SESSION['is_admin']) && $_SESSION['is_admin'] === true) {
        return true;
    }
    if (isset($_SESSION['user_role']) && is_admin_role($_SESSION['user_role'])) {
        return true;
    }
    return false;
}

function current_user() {
    if (!is_logged_in()) {
        return null;
    }
    return [
        'id'          => $_SESSION['user_id'] ?? 'MASTER',
        'name'        => $_SESSION['user_name'] ?? 'Quản Trị Viên Hệ Thống',
        'email'       => $_SESSION['user_email'] ?? 'admin@security.lab',
        'role'        => $_SESSION['user_role'] ?? 'Quản trị viên Tối cao',
        'is_admin'    => is_admin(),
        'auth_method' => $_SESSION['auth_method'] ?? 'CREDENTIALS',
        'lab_id'      => $_SESSION['lab_id'] ?? 1,
        'login_time'  => $_SESSION['login_time'] ?? date('H:i:s d/m/Y')
    ];
}

function require_login() {
    if (!is_logged_in()) {
        $currentUri = $_SERVER['REQUEST_URI'] ?? 'dashboard.php';
        header("Location: login.php?redirect=" . urlencode($currentUri));
        exit;
    }
}

function require_admin() {
    if (!is_logged_in()) {
        $currentUri = $_SERVER['REQUEST_URI'] ?? 'dashboard.php';
        header("Location: login.php?redirect=" . urlencode($currentUri));
        exit;
    }

    if (!is_admin()) {
        try {
            require_once __DIR__ . '/config.php';
            if (isset($pdo)) {
                $uid = $_SESSION['user_id'] ?? null;
                $empId = is_numeric($uid) ? intval($uid) : null;
                $uri = htmlspecialchars($_SERVER['REQUEST_URI'] ?? 'admin_page');
                $stmt = $pdo->prepare("INSERT INTO access_logs (emp_id, lab_id, action, confidence_score, ai_reason) VALUES (?, 1, 'ENTRY_DENIED', 0, ?)");
                $stmt->execute([$empId, "CẢNH BÁO BẢO MẬT: Người dùng không có quyền Admin cố tình truy cập URL bị cấm: $uri"]);
            }
        } catch (Exception $e) {
        }

        header("Location: 403.php?attempt=" . urlencode($_SERVER['REQUEST_URI'] ?? ''));
        exit;
    }
}
?>
