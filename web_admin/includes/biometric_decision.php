<?php
function iris_identity_candidate($result) {
    if (!is_array($result) || ($result['match'] ?? null) !== true ||
        ($result['door_status'] ?? '') !== 'UNLOCKED' ||
        !empty($result['spoof_detected']) ||
        !is_string($result['user_id'] ?? null) ||
        !preg_match('/^EMP([1-9][0-9]*)$/D', $result['user_id'], $parts)) {
        return null;
    }
    return $parts[1];
}
