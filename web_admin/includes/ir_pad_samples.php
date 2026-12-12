<?php
const IRIS_IR_PAD_LABELS = [
    'bona_fide'     => 'Người thật',
    'print_color'   => 'Tấn công: ảnh in màu',
    'print_bw'      => 'Tấn công: ảnh in đen trắng',
    'phone_screen'  => 'Tấn công: ảnh trên màn hình điện thoại',
    'laptop_screen' => 'Tấn công: ảnh trên màn hình laptop',
];
const IRIS_IR_PAD_MAX_BYTES = 400000;

function iris_ir_pad_root(bool $create = true): ?string {
    $dir = (string)iris_setting('IR_PAD_DIR', dirname(__DIR__, 2) . '/.runtime/ir_pad');
    if (!is_dir($dir) && (!$create || (!@mkdir($dir, 0775, true) && !is_dir($dir)))) {
        return null;
    }
    if ($create && !is_file($dir . '/.htaccess')) {
        @file_put_contents($dir . '/.htaccess', "Require all denied\nDeny from all\n");
    }
    return $dir;
}

function iris_ir_pad_label_dir(string $label, bool $create = true): ?string {
    if (!isset(IRIS_IR_PAD_LABELS[$label])) {
        return null;
    }
    $root = iris_ir_pad_root($create);
    if ($root === null) {
        return null;
    }
    $dir = $label === 'bona_fide' ? $root . '/bona_fide' : $root . '/attack/' . $label;
    if (!is_dir($dir) && (!$create || (!@mkdir($dir, 0775, true) && !is_dir($dir)))) {
        return null;
    }
    return $dir;
}

function iris_ir_pad_save(string $label, string $jpeg): ?string {
    if ($jpeg === '' || strlen($jpeg) > IRIS_IR_PAD_MAX_BYTES || substr($jpeg, 0, 3) !== "\xFF\xD8\xFF") {
        return null;
    }
    $info = @getimagesizefromstring($jpeg);
    if (!$info || $info[2] !== IMAGETYPE_JPEG || $info[0] < 160 || $info[1] < 160 || $info[0] > 2000 || $info[1] > 2000) {
        return null;
    }
    $dir = iris_ir_pad_label_dir($label, true);
    if ($dir === null) {
        return null;
    }
    $name = gmdate('Ymd_His') . '_' . bin2hex(random_bytes(8)) . '.jpg';
    return @file_put_contents($dir . '/' . $name, $jpeg, LOCK_EX) === false ? null : $name;
}

function iris_ir_pad_counts(): array {
    $out = [];
    foreach (array_keys(IRIS_IR_PAD_LABELS) as $label) {
        $dir = iris_ir_pad_label_dir($label, false);
        $out[$label] = $dir ? count(glob($dir . '/*.jpg') ?: []) : 0;
    }
    return $out;
}
