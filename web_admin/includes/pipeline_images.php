<?php
require_once __DIR__ . '/runtime_config.php';

const IRIS_PIPELINE_IMAGE_MAX_BYTES = 2097152;
const IRIS_PIPELINE_IMAGE_URL = 'pipeline_image.php?f=';

function iris_pipeline_images_off_flag(): string {
    return (string)iris_setting('PIPELINE_OFF_FLAG', dirname(__DIR__, 2) . '/.runtime/pipeline_images.off');
}

function iris_pipeline_images_enabled(): bool {
    if (is_file(iris_pipeline_images_off_flag())) {
        return false;
    }
    return in_array(strtolower((string)iris_setting('STORE_DEBUG_IMAGES', '1')), ['1', 'true', 'yes'], true);
}

function iris_pipeline_image_retention_days(): int {
    return max(0, (int)iris_setting('DEBUG_IMAGE_RETENTION_DAYS', '30'));
}

function iris_pipeline_image_dir(bool $create = true): ?string {
    $dir = (string)iris_setting('PIPELINE_IMAGE_DIR', dirname(__DIR__, 2) . '/.runtime/pipeline_images');
    if (!is_dir($dir)) {
        if (!$create || !@mkdir($dir, 0775, true) && !is_dir($dir)) {
            return null;
        }
    }
    $guard = $dir . '/.htaccess';
    if ($create && !is_file($guard)) {
        @file_put_contents($guard, "Require all denied\nDeny from all\n");
    }
    return $dir;
}

function iris_pipeline_image_name_valid($name): bool {
    return is_string($name) && preg_match('/^\d{8}_[0-9a-f]{32}_(?:crop|hough|strip|img)\.(?:jpg|png)$/D', $name) === 1;
}

function iris_pipeline_image_path($name): ?string {
    if (!iris_pipeline_image_name_valid($name)) {
        return null;
    }
    $dir = iris_pipeline_image_dir(false);
    $path = $dir === null ? null : $dir . '/' . $name;
    return ($path !== null && is_file($path)) ? $path : null;
}

function iris_pipeline_image_kind($key): string {
    return ['crop_img' => 'crop', 'hough_img' => 'hough', 'strip_img' => 'strip'][(string)$key] ?? 'img';
}

function iris_pipeline_image_save(string $dataUri, string $kind = 'img'): ?string {
    if (strlen($dataUri) > (int)(IRIS_PIPELINE_IMAGE_MAX_BYTES * 4 / 3) + 128
        || !preg_match('~^data:image/(?:jpeg|jpg|png);base64,~', $dataUri, $head)) {
        return null;
    }
    $bytes = base64_decode(preg_replace('/\s+/', '', substr($dataUri, strlen($head[0]))), true);
    if ($bytes === false || $bytes === '' || strlen($bytes) > IRIS_PIPELINE_IMAGE_MAX_BYTES) {
        return null;
    }
    if (strncmp($bytes, "\xFF\xD8\xFF", 3) === 0) {
        $ext = 'jpg';
    } elseif (strncmp($bytes, "\x89PNG\r\n\x1a\n", 8) === 0) {
        $ext = 'png';
    } else {
        return null;
    }
    if (!in_array($kind, ['crop', 'hough', 'strip', 'img'], true)) {
        $kind = 'img';
    }
    $dir = iris_pipeline_image_dir();
    if ($dir === null) {
        return null;
    }
    iris_pipeline_images_purge();
    $name = date('Ymd') . '_' . bin2hex(random_bytes(16)) . '_' . $kind . '.' . $ext;
    if (@file_put_contents($dir . '/' . $name, $bytes, LOCK_EX) === false) {
        return null;
    }
    return IRIS_PIPELINE_IMAGE_URL . $name;
}

function iris_pipeline_images_purge(?int $days = null, bool $force = false): int {
    $days = $days ?? iris_pipeline_image_retention_days();
    $dir = iris_pipeline_image_dir(false);
    if ($days <= 0 || $dir === null) {
        return 0;
    }
    $marker = $dir . '/.purge';
    if (!$force && is_file($marker) && time() - (int)@filemtime($marker) < 3600) {
        return 0;
    }
    @touch($marker);
    $cutoff = time() - $days * 86400;
    $removed = 0;
    foreach (new DirectoryIterator($dir) as $file) {
        if ($file->isFile() && iris_pipeline_image_name_valid($file->getFilename()) && $file->getMTime() < $cutoff
            && @unlink($file->getPathname())) {
            $removed++;
        }
    }
    return $removed;
}
