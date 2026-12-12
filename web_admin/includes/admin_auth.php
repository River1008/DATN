<?php

const IRIS_ADMIN_MIN_PASSWORD = 8;

function iris_admin_valid_username(string $username): bool {
    return (bool)preg_match('/^[A-Za-z0-9_.-]{3,50}$/', $username);
}

function iris_admin_verify(PDO $pdo, string $username, string $password): ?array {
    if (!iris_admin_valid_username($username) || $password === '') {
        return null;
    }
    try {
        $stmt = $pdo->prepare('SELECT admin_id, username, password_hash, emp_id FROM admin_users WHERE username = ?');
        $stmt->execute([$username]);
        $row = $stmt->fetch(PDO::FETCH_ASSOC);
    } catch (PDOException $e) {
        return null;
    }
    $hash = $row['password_hash'] ?? '$2y$10$abcdefghijklmnopqrstuuJ9hQ9W2y6r1oD3m8wqvM0F7eE8xG6aK';
    if (!password_verify($password, $hash) || !$row) {
        return null;
    }
    if (password_needs_rehash($row['password_hash'], PASSWORD_DEFAULT)) {
        try { iris_admin_set_password($pdo, $username, $password); } catch (InvalidArgumentException $e) {}
    }
    $pdo->prepare('UPDATE admin_users SET last_login = CURRENT_TIMESTAMP WHERE admin_id = ?')->execute([$row['admin_id']]);
    unset($row['password_hash']);
    return $row;
}

function iris_admin_set_password(PDO $pdo, string $username, string $password, ?int $empId = null): bool {
    if (!iris_admin_valid_username($username)) {
        throw new InvalidArgumentException('Tên đăng nhập chỉ gồm chữ, số, . _ - (3-50 ký tự)');
    }
    if (strlen($password) < IRIS_ADMIN_MIN_PASSWORD) {
        throw new InvalidArgumentException('Mật khẩu tối thiểu ' . IRIS_ADMIN_MIN_PASSWORD . ' ký tự');
    }
    $hash = password_hash($password, PASSWORD_DEFAULT);
    $exists = $pdo->prepare('SELECT admin_id FROM admin_users WHERE username = ?');
    $exists->execute([$username]);
    if ($exists->fetchColumn()) {
        $pdo->prepare('UPDATE admin_users SET password_hash = ? WHERE username = ?')->execute([$hash, $username]);
        return false;
    }
    $pdo->prepare('INSERT INTO admin_users (username, password_hash, emp_id) VALUES (?, ?, ?)')
        ->execute([$username, $hash, $empId]);
    return true;
}

function iris_admin_count(PDO $pdo): int {
    try {
        return (int)$pdo->query('SELECT COUNT(*) FROM admin_users')->fetchColumn();
    } catch (PDOException $e) {
        return 0;
    }
}

function iris_admin_random_password(int $length = 14): string {
    $alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789';
    $out = '';
    for ($i = 0; $i < $length; $i++) {
        $out .= $alphabet[random_int(0, strlen($alphabet) - 1)];
    }
    return $out;
}
