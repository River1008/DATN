<?php

const IRIS_BASELINE_MODEL_VERSION = 'iris-hybrid-mnv2-imagenet+periocular-v1';

function iris_model_manifest_path(): string {
    if (defined('IRIS_MODEL_MANIFEST')) {
        return IRIS_MODEL_MANIFEST;
    }
    $env = getenv('IRIS_MODEL_MANIFEST');
    return $env !== false && $env !== '' ? $env : dirname(__DIR__, 2) . '/ai_service/models/active_model.json';
}

function iris_baseline_thresholds(): array {
    $values = ['fused' => 0.75, 'cnn_only' => 0.75, 'decision' => 'fused',
               'source' => 'Giá trị chỉnh tay trước thực nghiệm (chưa có cơ sở).'];
    $file = dirname(__DIR__, 2) . '/ai_service/thresholds.json';
    if (is_file($file)) {
        $stored = json_decode(file_get_contents($file), true);
        $binding = $stored['binding'] ?? null;
        $isBaseline = !$binding || (($binding['embedding_arch'] ?? '') === 'mobilenet_v2'
            && empty($binding['embedding_sha256']) && empty($binding['segmentation_sha256']));
        if (is_array($stored) && $isBaseline) {
            $values = array_merge($values, array_intersect_key($stored, $values));
        }
    }
    return $values;
}

function iris_model_info(bool $refresh = false): array {
    static $cache = null;
    if ($cache !== null && !$refresh) {
        return $cache;
    }
    $path = iris_model_manifest_path();
    if (!is_file($path)) {
        $t = iris_baseline_thresholds();
        return $cache = [
            'source' => 'baseline',
            'model_version' => getenv('MODEL_VERSION') ?: IRIS_BASELINE_MODEL_VERSION,
            'segmentation_label' => 'Hough + toán tử vi tích phân Daugman',
            'embedding_arch' => 'mobilenet_v2',
            'embedding_dim' => 1280,
            'embedding_label' => 'MobileNetV2 ImageNet 1280-D',
            'decision' => $t['decision'],
            'threshold' => iris_decision_threshold($t),
            'threshold_source' => $t['source'],
        ];
    }
    $m = json_decode(file_get_contents($path), true);
    $dims = ['mobilenet_v2' => 1280, 'resnet18' => 512, 'mobilenet_v3_large' => 960, 'mobilenet_v3_small' => 576];
    $arch = $m['embedding']['arch'] ?? null;
    if (!is_array($m) || empty($m['model_version']) || !isset($dims[$arch])
        || intval($m['embedding']['dim'] ?? 0) !== $dims[$arch] || !is_array($m['thresholds'] ?? null)) {
        throw new RuntimeException('File mô hình ' . $path . ' hỏng. Chạy lại experiments/activate_model.py.');
    }
    $t = $m['thresholds'];
    $decision = in_array($t['decision'] ?? 'fused', ['iris_only', 'iriscode'], true) ? $t['decision'] : 'fused';
    return $cache = [
        'source' => 'manifest',
        'model_version' => (string)$m['model_version'],
        'segmentation_label' => (string)($m['segmentation']['label'] ?? $m['segmentation']['type'] ?? '—'),
        'embedding_arch' => $arch,
        'embedding_dim' => $dims[$arch],
        'embedding_label' => (string)($m['embedding']['label'] ?? $arch),
        'decision' => $decision,
        'threshold' => iris_decision_threshold(['decision' => $decision] + $t),
        'threshold_source' => (string)($t['source'] ?? ''),
        'activated_at' => $m['activated_at'] ?? null,
    ];
}

function iris_decision_threshold(array $t): float {
    $d = $t['decision'] ?? 'fused';
    if ($d === 'iriscode') {
        return round(1 - (float)($t['hamming_max'] ?? 0.3734), 4);
    }
    return (float)($d === 'iris_only' ? ($t['cnn_only'] ?? 0) : ($t['fused'] ?? 0));
}

function iris_model_summary(): string {
    $m = iris_model_info();
    if ($m['decision'] === 'iriscode') {
        return $m['segmentation_label'] . ' · IrisCode Daugman' . ' · Hamming ≤ ' . number_format(1 - $m['threshold'], 4, ',', '');
    }
    $rule = $m['decision'] === 'iris_only' ? 'Cosine mống mắt' : 'kết hợp quanh mắt + mống mắt';
    return $m['segmentation_label'] . ' · ' . $m['embedding_label'] . ' · ' . $rule
        . ' ≥ ' . number_format($m['threshold'], 4, ',', '');
}

function iris_score_text($percent): string {
    return (float)$percent > 0 ? number_format((float)$percent / 100, 4) : '—';
}
