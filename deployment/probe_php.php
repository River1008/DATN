<?php
if (PHP_SAPI !== 'cli') { http_response_code(404); exit(1); }
$missing = array_values(array_diff(['pdo_mysql','curl','mbstring','openssl','fileinfo'], get_loaded_extensions()));
echo json_encode(['version'=>PHP_VERSION, 'missing'=>$missing, 'ok'=>PHP_VERSION_ID >= 80100 && !$missing]);
exit(PHP_VERSION_ID >= 80100 && !$missing ? 0 : 1);
