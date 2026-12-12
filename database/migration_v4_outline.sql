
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
