<?php

function iris_percentile(array $values, float $p): ?float {
    $values = array_values(array_filter($values, 'is_numeric'));
    if (!$values) {
        return null;
    }
    sort($values, SORT_NUMERIC);
    $rank = ($p / 100) * (count($values) - 1);
    $lo = (int)floor($rank);
    $hi = (int)ceil($rank);
    return (float)$values[$lo] + ($rank - $lo) * ((float)$values[$hi] - (float)$values[$lo]);
}

function iris_column_exists(PDO $pdo, string $table, string $column): bool {
    static $cache = [];
    $key = "$table.$column";
    if (!array_key_exists($key, $cache)) {
        try {
            $stmt = $pdo->prepare('SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS
                                   WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = ? AND COLUMN_NAME = ?');
            $stmt->execute([$table, $column]);
            $cache[$key] = (bool)$stmt->fetchColumn();
        } catch (PDOException $e) {
            $cache[$key] = false;
        }
    }
    return $cache[$key];
}

function iris_dashboard_metrics(PDO $pdo, int $days = 7): array {
    $since = date('Y-m-d H:i:s', time() - $days * 86400);
    $hasV4 = iris_column_exists($pdo, 'access_logs', 'latency_ms');
    $cols = 'action' . ($hasV4 ? ', latency_ms, model_version, verify_mode' : '');
    $stmt = $pdo->prepare("SELECT $cols FROM access_logs
                           WHERE access_time >= ? AND (match_method IS NULL OR match_method <> 'PASSWORD')");
    $stmt->execute([$since]);
    $rows = $stmt->fetchAll(PDO::FETCH_ASSOC);

    $total = count($rows);
    $denied = 0;
    $spoof = 0;
    $latencies = [];
    $models = [];
    $oneToOne = 0;
    foreach ($rows as $r) {
        if ($r['action'] !== 'ENTRY_GRANTED') { $denied++; }
        if ($r['action'] === 'SPOOFING_ATTEMPT') { $spoof++; }
        if (isset($r['latency_ms']) && is_numeric($r['latency_ms'])) { $latencies[] = (float)$r['latency_ms']; }
        if (!empty($r['model_version'])) { $models[$r['model_version']] = ($models[$r['model_version']] ?? 0) + 1; }
        if (($r['verify_mode'] ?? null) === '1:1') { $oneToOne++; }
    }
    arsort($models);
    $activeModel = null;
    try {
        $activeModel = $pdo->query("SELECT model_version FROM model_versions WHERE is_active = 1 ORDER BY created_at DESC LIMIT 1")->fetchColumn() ?: null;
    } catch (PDOException $e) {
    }
    return [
        'days' => $days,
        'total_scans' => $total,
        'denied' => $denied,
        'spoofing' => $spoof,
        'denial_rate' => $total ? round(100 * $denied / $total, 1) : null,
        'latency_samples' => count($latencies),
        'latency_avg_ms' => $latencies ? round(array_sum($latencies) / count($latencies), 1) : null,
        'latency_p95_ms' => $latencies ? round(iris_percentile($latencies, 95), 1) : null,
        'one_to_one' => $oneToOne,
        'model_in_logs' => $models ? array_key_first($models) : null,
        'model_active' => $activeModel,
    ];
}

function iris_audit_records(PDO $pdo, int $hours = 168, int $limit = 500): array {
    $since = date('Y-m-d H:i:s', time() - $hours * 3600);
    $hasV4 = iris_column_exists($pdo, 'access_logs', 'claimed_emp_id');
    $cols = 'access_time, lab_id, emp_id, action, confidence_score, match_method'
          . ($hasV4 ? ', claimed_emp_id, verify_mode' : '');
    $stmt = $pdo->prepare("SELECT $cols FROM access_logs WHERE access_time >= ?
                           ORDER BY access_time DESC LIMIT " . max(1, min(500, $limit)));
    $stmt->execute([$since]);
    $out = [];
    foreach ($stmt->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $out[] = array_filter([
            'time' => $r['access_time'],
            'lab' => $r['lab_id'] !== null ? 'LAB#' . $r['lab_id'] : null,
            'action' => $r['action'],
            'method' => $r['match_method'],
            'mode' => $r['verify_mode'] ?? null,
            'score' => $r['confidence_score'] !== null ? round((float)$r['confidence_score'], 1) : null,
            'matched' => $r['emp_id'] !== null ? 'NV#' . $r['emp_id'] : null,
            'claimed' => isset($r['claimed_emp_id']) ? 'NV#' . $r['claimed_emp_id'] : null,
        ], fn($v) => $v !== null);
    }
    return $out;
}

function iris_save_security_report(PDO $pdo, array $resp, int $logCount, ?string $windowStart, ?string $windowEnd, string $by): ?int {
    $report = $resp['report'] ?? null;
    if (!is_array($report)) {
        return null;
    }
    try {
        $stmt = $pdo->prepare('INSERT INTO security_reports
            (created_by, source, model, risk_level, log_count, window_start, window_end, report_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)');
        $stmt->execute([
            $by,
            ($resp['source'] ?? '') === 'gemini' ? 'gemini' : 'rule_based',
            $resp['model'] ?? null,
            (string)($report['risk_level'] ?? ''),
            $logCount,
            $windowStart,
            $windowEnd,
            json_encode($report, JSON_UNESCAPED_UNICODE),
        ]);
        return (int)$pdo->lastInsertId();
    } catch (PDOException $e) {
        return null;
    }
}

function iris_latest_security_report(PDO $pdo): ?array {
    try {
        $row = $pdo->query('SELECT report_id, created_at, created_by, source, model, risk_level, log_count, report_json
                            FROM security_reports ORDER BY report_id DESC LIMIT 1')->fetch(PDO::FETCH_ASSOC);
    } catch (PDOException $e) {
        return null;
    }
    if (!$row) {
        return null;
    }
    $row['report'] = json_decode($row['report_json'], true);
    unset($row['report_json']);
    return $row;
}
