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
