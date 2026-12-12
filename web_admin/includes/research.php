<?php

const IRIS_RESEARCH_CONSENT_VERSION = 'v1-2026';
const IRIS_RESEARCH_IMAGES_PER_SESSION = 5;
const IRIS_RESEARCH_MAX_RETENTION_DAYS = 730;

function iris_research_root(): string {
    return dirname(__DIR__, 2) . '/data/scenario';
}

function iris_research_valid_subject($id): bool {
    return is_string($id) && (bool)preg_match('/^S\d{2}$/', $id);
}

function iris_research_validate_subject(array $in, ?string $today = null): array {
    $today = $today ?? date('Y-m-d');
    $errors = [];
    if (!iris_research_valid_subject($in['subject_id'] ?? null)) {
        $errors[] = 'Mã người tham gia phải dạng S01..S99 (không dùng họ tên).';
    }
    if (!in_array($in['split'] ?? '', ['calibration', 'test'], true)) {
        $errors[] = 'Chọn nhóm calibration hoặc test.';
    }
    if (empty($in['age_confirmed_18'])) {
        $errors[] = 'Chỉ thu dữ liệu của người từ đủ 18 tuổi.';
    }
    if (empty($in['consent'])) {
        $errors[] = 'Người tham gia phải đồng ý sau khi được thông báo mục đích, phạm vi và thời hạn lưu.';
    }
    $until = $in['retention_until'] ?? '';
    $d = DateTime::createFromFormat('Y-m-d', (string)$until);
    if (!$d || $d->format('Y-m-d') !== $until || $until <= $today) {
        $errors[] = 'Ngày hết hạn lưu phải là một ngày trong tương lai.';
    } elseif ((new DateTime($today))->diff($d)->days > IRIS_RESEARCH_MAX_RETENTION_DAYS) {
        $errors[] = 'Thời hạn lưu tối đa ' . IRIS_RESEARCH_MAX_RETENTION_DAYS . ' ngày.';
    }
    return $errors;
}

function iris_research_relpath($subject, $eye, $session, $index): ?string {
    if (!iris_research_valid_subject($subject) || !in_array($eye, ['L', 'R'], true)
        || !in_array((int)$session, [1, 2], true) || (int)$index < 1 || (int)$index > IRIS_RESEARCH_IMAGES_PER_SESSION) {
        return null;
    }
    return sprintf('%s/%s/session%d/%02d.jpg', $subject, $eye, (int)$session, (int)$index);
}

function iris_research_metadata(array $capture, array $client): array {
    $clean = fn($v, $n = 120) => is_string($v) ? mb_substr(trim(preg_replace('/[\x00-\x1F]/u', '', $v)), 0, $n) : null;
    return array_filter([
        'subject_id' => $capture['subject_id'],
        'eye' => $capture['eye_side'],
        'session' => (int)$capture['session'],
        'index' => (int)$capture['image_index'],
        'captured_at' => date('c'),
        'device' => $clean($client['device'] ?? null, 255),
        'resolution' => $clean($client['resolution'] ?? null, 20),
        'facing_mode' => $clean($client['facing_mode'] ?? null, 20),
        'quality_ok' => $capture['quality_ok'] ?? null,
        'quality_message' => $clean($capture['quality_message'] ?? null, 255),
        'consent_version' => IRIS_RESEARCH_CONSENT_VERSION,
    ], fn($v) => $v !== null);
}

function iris_research_progress(PDO $pdo, string $subject): array {
    $out = [];
    foreach (['L', 'R'] as $eye) {
        foreach ([1, 2] as $s) {
            $out[$eye][$s] = ['total' => 0, 'ok' => 0];
        }
    }
    $stmt = $pdo->prepare('SELECT eye_side, session, COUNT(*) total, SUM(quality_ok = 1) ok
                           FROM research_captures WHERE subject_id = ? GROUP BY eye_side, session');
    $stmt->execute([$subject]);
    foreach ($stmt->fetchAll(PDO::FETCH_ASSOC) as $r) {
        $out[$r['eye_side']][(int)$r['session']] = ['total' => (int)$r['total'], 'ok' => (int)$r['ok']];
    }
    return $out;
}

function iris_research_purge(PDO $pdo, ?string $onlySubject = null, ?string $today = null): int {
    $today = $today ?? date('Y-m-d');
    if ($onlySubject !== null) {
        if (!iris_research_valid_subject($onlySubject)) {
            return 0;
        }
        $subjects = [$onlySubject];
    } else {
        $stmt = $pdo->prepare('SELECT subject_id FROM research_subjects WHERE retention_until < ?');
        $stmt->execute([$today]);
        $subjects = $stmt->fetchAll(PDO::FETCH_COLUMN);
    }
    $count = 0;
    foreach ($subjects as $subject) {
        $dir = iris_research_root() . '/' . $subject;
        if (is_dir($dir)) {
            $it = new RecursiveIteratorIterator(new RecursiveDirectoryIterator($dir, FilesystemIterator::SKIP_DOTS),
                RecursiveIteratorIterator::CHILD_FIRST);
            foreach ($it as $f) {
                $f->isDir() ? rmdir($f->getPathname()) : unlink($f->getPathname());
            }
            rmdir($dir);
        }
        $pdo->prepare('DELETE FROM research_captures WHERE subject_id = ?')->execute([$subject]);
        $del = $pdo->prepare('DELETE FROM research_subjects WHERE subject_id = ?');
        $del->execute([$subject]);
        $count += $del->rowCount() > 0 ? 1 : 0;
    }
    return $count;
}
