<?php
if (PHP_SAPI !== 'cli') {
    require_once __DIR__ . '/auth_guard.php';
    require_admin();
}
require_once 'config.php';
require_once __DIR__ . '/includes/biometric_store.php';
header('Content-Type: application/json; charset=utf-8');

function enrollIrisToAI($emp_id, $file_path, $file_type, $file_name) {
    $cfile = new CURLFile($file_path, $file_type, $file_name);
    $post_data = array(
        'user_id' => 'EMP' . $emp_id, 
        'file' => $cfile
    );
    
    $ch = curl_init();
    curl_setopt($ch, CURLOPT_URL, API_BASE_URL . "/enroll");
    curl_setopt($ch, CURLOPT_POST, 1);
    curl_setopt($ch, CURLOPT_POSTFIELDS, $post_data);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 5);
    curl_setopt($ch, CURLOPT_TIMEOUT, 60);
    
    $response = curl_exec($ch);
    $http_code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $curl_error = curl_error($ch);
    curl_close($ch);
    
    if($http_code != 200) {
        $ai_result = json_decode($response ?: '', true);
        $detail = $ai_result['detail'] ?? $ai_result['message'] ?? $curl_error;
        return [
            "status" => "error",
            "message" => $detail
                ? "AI từ chối ảnh đăng ký (HTTP $http_code): $detail"
                : "Không nhận được phản hồi hợp lệ từ AI (HTTP $http_code)."
        ];
    }
    return json_decode($response, true);
}

if ($_SERVER['REQUEST_METHOD'] === 'POST' && isset($_POST['action']) && $_POST['action'] === 'register') {
    $fullName = trim($_POST['fullname'] ?? '');
    $email = trim($_POST['email'] ?? '');
    $role = $_POST['role'] ?? 'Nhân viên';
    $labId = $_POST['lab_id'] ?? 1;
    
    if (empty($fullName) || empty($email)) {
        echo json_encode(["status" => "error", "message" => "Vui lòng điền đủ Tên và Email."]);
        exit;
    }

    $duplicateCheck = $pdo->prepare("SELECT emp_id FROM employees WHERE email = ? LIMIT 1");
    $duplicateCheck->execute([$email]);
    if ($duplicateCheck->fetchColumn()) {
        echo json_encode(["status" => "error", "message" => "Email này đã được sử dụng. Hãy nhập email khác."]);
        exit;
    }

    $emp_id = null;
    try {
        $stmt = $pdo->prepare("INSERT INTO employees (full_name, email, role, allowed_lab_id) VALUES (?, ?, ?, ?)");
        $stmt->execute([$fullName, $email, $role, $labId]);
        $emp_id = intval($pdo->lastInsertId());

        if (isset($_FILES['eye_image']) && $_FILES['eye_image']['error'] === UPLOAD_ERR_OK) {
            $api_res = enrollIrisToAI(
                $emp_id,
                $_FILES['eye_image']['tmp_name'],
                $_FILES['eye_image']['type'],
                $_FILES['eye_image']['name']
            );
            if (($api_res['status'] ?? '') !== 'success') {
                throw new Exception("Lỗi Đăng ký Sinh trắc: " . ($api_res['message'] ?? 'AI không phản hồi hợp lệ.'));
            }
            $template = [
                'template_index' => 1,
                'cnn' => $api_res['cnn_vector'] ?? $api_res['embedding'] ?? null,
                'periocular' => $api_res['periocular_vector'] ?? null,
                'gabor' => $api_res['gabor_vector'] ?? null,
                'quality_score' => 0,
                'model_version' => $api_res['model_version'] ?? iris_model_info()['model_version'],
            ];
            if ($template['model_version'] !== iris_model_info()['model_version']) {
                throw new Exception('Dịch vụ AI đang chạy mô hình khác với cấu hình hệ thống. Khởi động lại dịch vụ AI.');
            }
            if (!iris_vector_valid($template['cnn'], IRIS_CNN_DIM) ||
                !iris_vector_valid($template['periocular'], IRIS_PERIOCULAR_DIM) ||
                !iris_vector_valid($template['gabor'], IRIS_GABOR_DIM)) {
                throw new Exception('AI trả về vector không đúng kích thước.');
            }
            iris_save_templates($pdo, $emp_id, [1 => $template]);
            iris_try_sync_store($pdo);
        }

        echo json_encode(["status" => "success", "emp_id" => $emp_id,
            "message" => "Đã thêm nhân viên {$fullName}. Bước tiếp theo: chụp đủ 3 mẫu mống mắt để nhận diện ổn định."]);

    } catch(PDOException $e) {
        if ($emp_id) {
            $pdo->prepare("DELETE FROM employees WHERE emp_id = ?")->execute([$emp_id]);
        }
        $message = $e->getCode() === '23000'
            ? 'Email này đã được đăng ký cho một nhân viên khác. Hãy dùng email khác.'
            : 'Không thể lưu hồ sơ nhân viên. Vui lòng kiểm tra dữ liệu và thử lại.';
        echo json_encode(["status" => "error", "message" => $message]);
    } catch(Exception $e) {
        if ($emp_id) {
            $pdo->prepare("DELETE FROM employees WHERE emp_id = ?")->execute([$emp_id]);
        }
        echo json_encode(["status" => "error", "message" => $e->getMessage()]);
    }
} else {
    echo json_encode(["status" => "error", "message" => "Thao tác không được hỗ trợ."]);
}
?>

