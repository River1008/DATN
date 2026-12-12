<?php
require_once __DIR__ . '/../includes/biometric_decision.php';
$valid = ['match' => true, 'door_status' => 'UNLOCKED', 'user_id' => 'EMP12'];
$cases = [
    [null, null],
    [[], null],
    [$valid, '12'],
    [array_replace($valid, ['match' => false]), null],
    [array_replace($valid, ['match' => 'true']), null],
    [array_replace($valid, ['door_status' => 'LOCKED']), null],
    [array_replace($valid, ['spoof_detected' => true]), null],
    [array_replace($valid, ['user_id' => null]), null],
    [array_replace($valid, ['user_id' => '12']), null],
    [array_replace($valid, ['user_id' => 'EMP12_T1']), null],
    [array_replace($valid, ['user_id' => 'EMP0']), null],
    [array_replace($valid, ['user_id' => 'EMP12bad']), null],
];
foreach ($cases as $index => [$input, $expected]) {
    if (iris_identity_candidate($input) !== $expected) {
        throw new RuntimeException('Access decision regression: ' . $index);
    }
}
echo count($cases) . " access decision cases passed\n";
