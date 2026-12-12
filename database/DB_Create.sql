-- Tao CSDL iris_lab_security (giong cach CAI_DAT_VA_CHAY.bat tao): schema-fresh + migration v4_outline + v5_model_registry. Tai khoan admin tao khi cai dat.
CREATE DATABASE IF NOT EXISTS iris_lab_security CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE iris_lab_security;

CREATE TABLE `laboratories` (
  `lab_id` int(11) NOT NULL AUTO_INCREMENT,
  `lab_name` varchar(100) NOT NULL,
  `security_level` enum('LOW','MEDIUM','HIGH','CRITICAL') DEFAULT 'HIGH',
  `created_at` timestamp NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`lab_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `employees` (
  `emp_id` int(11) NOT NULL AUTO_INCREMENT,
  `full_name` varchar(100) NOT NULL,
  `email` varchar(100) NOT NULL,
  `role` varchar(50) NOT NULL,
  `allowed_lab_id` int(11) DEFAULT NULL,
  `status` enum('ACTIVE','SUSPENDED') DEFAULT 'ACTIVE',
  `iris_enrolled` tinyint(1) NOT NULL DEFAULT 0 COMMENT 'Đã đăng ký mống mắt hay chưa',
  `template_count` tinyint(3) unsigned NOT NULL DEFAULT 0 COMMENT 'Số mẫu sinh trắc đã đăng ký (0-3)',
  `created_at` timestamp NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`emp_id`),
  UNIQUE KEY `email` (`email`),
  KEY `allowed_lab_id` (`allowed_lab_id`),
  CONSTRAINT `employees_ibfk_1` FOREIGN KEY (`allowed_lab_id`) REFERENCES `laboratories` (`lab_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `iris_templates` (
  `template_id` int(11) NOT NULL AUTO_INCREMENT,
  `emp_id` int(11) NOT NULL,
  `template_index` tinyint(3) unsigned NOT NULL DEFAULT 1 COMMENT 'Thứ tự mẫu trong bộ 3 mẫu của nhân viên (1/2/3)',
  `embedding_vector` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NOT NULL CHECK (json_valid(`embedding_vector`)),
  `cnn_vector` longtext DEFAULT NULL,
  `face_vector` longtext DEFAULT NULL,
  `image_path` varchar(255) DEFAULT NULL COMMENT 'Đường dẫn ảnh mống mắt đã chuẩn hóa (đã crop vùng mắt)',
  `gabor_vector` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL COMMENT 'Vector đặc trưng Gabor 32x8=256 chiều (hybrid feature)' CHECK (json_valid(`gabor_vector`)),
  `quality_score` decimal(5,2) DEFAULT 0.00 COMMENT 'Điểm chất lượng ảnh 0-100',
  `status` enum('ACTIVE','PENDING','REJECTED') DEFAULT 'ACTIVE' COMMENT 'Trạng thái mẫu sinh trắc',
  `device_info` varchar(100) DEFAULT NULL COMMENT 'Thông tin thiết bị chụp',
  `ai_notes` text DEFAULT NULL COMMENT 'Nhận xét chất lượng từ AI',
  `registered_at` timestamp NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`template_id`),
  UNIQUE KEY `uk_iris_emp_template` (`emp_id`,`template_index`),
  KEY `idx_iris_templates_status` (`status`),
  CONSTRAINT `iris_templates_ibfk_1` FOREIGN KEY (`emp_id`) REFERENCES `employees` (`emp_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `access_logs` (
  `log_id` int(11) NOT NULL AUTO_INCREMENT,
  `emp_id` int(11) DEFAULT NULL,
  `lab_id` int(11) NOT NULL,
  `access_time` timestamp NOT NULL DEFAULT current_timestamp(),
  `action` enum('ENTRY_GRANTED','ENTRY_DENIED','SPOOFING_ATTEMPT') NOT NULL,
  `confidence_score` decimal(5,2) DEFAULT 0.00,
  `match_method` enum('CNN_ONLY','GABOR_ONLY','HYBRID','PASSWORD') DEFAULT 'HYBRID' COMMENT 'Phương pháp so khớp được sử dụng',
  `matched_template_id` int(11) DEFAULT NULL COMMENT 'ID của mẫu sinh trắc được khớp',
  `cnn_score` decimal(5,2) DEFAULT 0.00 COMMENT 'Điểm khớp CNN (0-100)',
  `gabor_score` decimal(5,2) DEFAULT 0.00 COMMENT 'Điểm khớp Gabor (0-100)',
  `best_template_id` int(11) DEFAULT NULL COMMENT 'Mẫu có điểm cao nhất trong 3 mẫu',
  `ai_reason` text DEFAULT NULL,
  `pipeline_details` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL CHECK (json_valid(`pipeline_details`)),
  PRIMARY KEY (`log_id`),
  KEY `emp_id` (`emp_id`),
  KEY `lab_id` (`lab_id`),
  CONSTRAINT `access_logs_ibfk_1` FOREIGN KEY (`emp_id`) REFERENCES `employees` (`emp_id`),
  CONSTRAINT `access_logs_ibfk_2` FOREIGN KEY (`lab_id`) REFERENCES `laboratories` (`lab_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `enrollment_sessions` (
  `session_id` int(11) NOT NULL AUTO_INCREMENT,
  `emp_id` int(11) NOT NULL,
  `session_token` varchar(64) NOT NULL,
  `current_step` tinyint(3) unsigned NOT NULL DEFAULT 1 COMMENT 'Bước hiện tại (1-3) trong quy trình 3 ảnh',
  `captured_count` tinyint(3) unsigned NOT NULL DEFAULT 0 COMMENT 'Số ảnh đã chụp được (0-3)',
  `status` enum('ACTIVE','COMPLETED','EXPIRED','CANCELLED') DEFAULT 'ACTIVE',
  `started_at` timestamp NOT NULL DEFAULT current_timestamp(),
  `completed_at` timestamp NULL DEFAULT NULL,
  `expires_at` timestamp NULL DEFAULT NULL,
  PRIMARY KEY (`session_id`),
  KEY `idx_enroll_sessions_token` (`session_token`),
  KEY `idx_enroll_sessions_emp` (`emp_id`,`status`),
  CONSTRAINT `enrollment_sessions_ibfk_1` FOREIGN KEY (`emp_id`) REFERENCES `employees` (`emp_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `lab_permissions` (
  `permission_id` int(11) NOT NULL AUTO_INCREMENT,
  `lab_id` int(11) NOT NULL,
  `emp_id` int(11) NOT NULL,
  `permission_type` enum('READ','WRITE','ADMIN','FULL') DEFAULT 'READ',
  `granted_by` int(11) DEFAULT NULL,
  `granted_at` timestamp NOT NULL DEFAULT current_timestamp(),
  `expires_at` timestamp NULL DEFAULT NULL,
  PRIMARY KEY (`permission_id`),
  UNIQUE KEY `uk_lab_perm` (`lab_id`,`emp_id`),
  KEY `emp_id` (`emp_id`),
  KEY `granted_by` (`granted_by`),
  CONSTRAINT `lab_permissions_ibfk_1` FOREIGN KEY (`lab_id`) REFERENCES `laboratories` (`lab_id`) ON DELETE CASCADE,
  CONSTRAINT `lab_permissions_ibfk_2` FOREIGN KEY (`emp_id`) REFERENCES `employees` (`emp_id`) ON DELETE CASCADE,
  CONSTRAINT `lab_permissions_ibfk_3` FOREIGN KEY (`granted_by`) REFERENCES `employees` (`emp_id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `ai_settings` (
  `setting_id` int(11) NOT NULL AUTO_INCREMENT,
  `setting_key` varchar(100) NOT NULL,
  `setting_value` text NOT NULL,
  `value_type` enum('STRING','INT','FLOAT','BOOL','JSON') DEFAULT 'STRING',
  `description` varchar(255) DEFAULT NULL,
  `updated_at` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
  PRIMARY KEY (`setting_id`),
  UNIQUE KEY `setting_key` (`setting_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT INTO laboratories (lab_name,security_level) VALUES ('Phong Lab AI','CRITICAL'),('Phong Nghien Cuu','HIGH');


ALTER TABLE access_logs
    ADD COLUMN IF NOT EXISTS model_version VARCHAR(80) NULL COMMENT 'Phiên bản mô hình đã ra quyết định',
    ADD COLUMN IF NOT EXISTS threshold DECIMAL(6,4) NULL COMMENT 'Ngưỡng điểm kết hợp tại thời điểm xác minh',
    ADD COLUMN IF NOT EXISTS latency_ms DECIMAL(10,2) NULL COMMENT 'Thời gian xử lý của AI (ms)',
    ADD COLUMN IF NOT EXISTS verify_mode ENUM('1:1','1:N') NULL COMMENT 'Xác minh 1:1 (khai mã) hay nhận dạng 1:N',
    ADD COLUMN IF NOT EXISTS claimed_emp_id INT NULL COMMENT 'Mã nhân viên người dùng đã khai (kể cả khi bị từ chối)';
ALTER TABLE access_logs
    MODIFY COLUMN match_method ENUM('CNN_ONLY','GABOR_ONLY','HYBRID','PASSWORD') NULL DEFAULT 'HYBRID';
CREATE INDEX IF NOT EXISTS idx_logs_time ON access_logs (access_time);
CREATE INDEX IF NOT EXISTS idx_logs_claimed ON access_logs (claimed_emp_id);

CREATE TABLE IF NOT EXISTS roles (
    role_id INT AUTO_INCREMENT PRIMARY KEY,
    role_name VARCHAR(50) NOT NULL UNIQUE,
    is_admin TINYINT(1) NOT NULL DEFAULT 0,
    description VARCHAR(255) NULL
) DEFAULT CHARSET=utf8mb4;
INSERT IGNORE INTO roles (role_name, is_admin, description) VALUES
    ('Quản trị viên', 1, 'Quản lý nhân viên, phòng, quyền, mẫu sinh trắc và nhật ký'),
    ('Nhà nghiên cứu', 0, 'Ra vào phòng được cấp quyền'),
    ('Kỹ thuật viên', 0, 'Ra vào phòng được cấp quyền');
INSERT IGNORE INTO roles (role_name, is_admin) SELECT DISTINCT role, 0 FROM employees;

CREATE OR REPLACE VIEW access_permissions AS
    SELECT permission_id, emp_id, lab_id, permission_type, granted_by,
           granted_at AS valid_from, expires_at AS valid_until
    FROM lab_permissions;

CREATE TABLE IF NOT EXISTS model_versions (
    model_version VARCHAR(80) PRIMARY KEY,
    segmentation VARCHAR(120) NOT NULL,
    embedding VARCHAR(120) NOT NULL,
    threshold DECIMAL(6,4) NULL,
    threshold_source VARCHAR(255) NULL,
    notes TEXT NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) DEFAULT CHARSET=utf8mb4;
INSERT IGNORE INTO model_versions (model_version, segmentation, embedding, threshold, threshold_source, notes, is_active)
VALUES ('iris-hybrid-mnv2-imagenet+periocular-v1',
        'Hough + toán tử vi tích phân Daugman (chưa có U-Net đã huấn luyện)',
        'MobileNetV2 ImageNet (chưa tinh chỉnh) + vùng quanh mắt',
        0.7500, 'Chỉnh tay trước thực nghiệm (chưa có cơ sở)',
        'Phiên bản đang chạy. Thay bằng phiên bản mới sau khi huấn luyện U-Net/ResNet18/MobileNetV3 và chọn ngưỡng trên validation.',
        1);

CREATE TABLE IF NOT EXISTS security_reports (
    report_id INT AUTO_INCREMENT PRIMARY KEY,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by VARCHAR(100) NULL,
    source ENUM('gemini','rule_based') NOT NULL,
    model VARCHAR(80) NULL,
    risk_level VARCHAR(30) NOT NULL,
    log_count INT NOT NULL DEFAULT 0,
    window_start TIMESTAMP NULL,
    window_end TIMESTAMP NULL,
    report_json LONGTEXT NOT NULL
) DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS admin_users (
    admin_id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    emp_id INT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login TIMESTAMP NULL,
    FOREIGN KEY (emp_id) REFERENCES employees(emp_id) ON DELETE SET NULL
) DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS research_subjects (
    subject_id VARCHAR(20) PRIMARY KEY COMMENT 'Mã ẩn danh, ví dụ S01, không lưu họ tên',
    split ENUM('calibration','test') NOT NULL,
    age_confirmed_18 TINYINT(1) NOT NULL,
    consent_at TIMESTAMP NOT NULL,
    consent_version VARCHAR(20) NOT NULL,
    retention_until DATE NOT NULL COMMENT 'Hết hạn thì xóa ảnh và bản ghi',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) DEFAULT CHARSET=utf8mb4;
CREATE TABLE IF NOT EXISTS research_captures (
    capture_id INT AUTO_INCREMENT PRIMARY KEY,
    subject_id VARCHAR(20) NOT NULL,
    eye_side ENUM('L','R') NOT NULL,
    session TINYINT NOT NULL COMMENT '1 = enrollment/calibration, 2 = probe',
    image_index TINYINT NOT NULL,
    file_path VARCHAR(255) NOT NULL,
    device VARCHAR(255) NULL,
    resolution VARCHAR(20) NULL,
    quality_ok TINYINT(1) NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_capture (subject_id, eye_side, session, image_index),
    FOREIGN KEY (subject_id) REFERENCES research_subjects(subject_id) ON DELETE CASCADE
) DEFAULT CHARSET=utf8mb4;

ALTER TABLE iris_templates
    ADD COLUMN IF NOT EXISTS model_version VARCHAR(80) NULL
    COMMENT 'Mô hình tạo ra vector (khớp model_versions.model_version)' AFTER status;

CREATE INDEX IF NOT EXISTS idx_iris_templates_model ON iris_templates (model_version);
