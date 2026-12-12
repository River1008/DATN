
ALTER TABLE iris_templates
    ADD COLUMN IF NOT EXISTS template_index TINYINT UNSIGNED NOT NULL DEFAULT 1 AFTER emp_id;

ALTER TABLE iris_templates
    ADD COLUMN IF NOT EXISTS cnn_vector LONGTEXT NULL
    COMMENT 'Vector CNN 1280 chiều của dải mống mắt (JSON)' AFTER embedding_vector;

ALTER TABLE iris_templates
    ADD COLUMN IF NOT EXISTS periocular_vector LONGTEXT NULL
    COMMENT 'Vector CNN 1280 chiều của vùng quanh mắt (JSON)' AFTER cnn_vector;

ALTER TABLE iris_templates
    ADD COLUMN IF NOT EXISTS gabor_vector LONGTEXT NULL
    COMMENT 'Vector Gabor 64 chiều = 32 bộ lọc x (trung bình, độ lệch chuẩn) (JSON)' AFTER periocular_vector;

ALTER TABLE iris_templates
    MODIFY COLUMN gabor_vector LONGTEXT NULL
    COMMENT 'Vector Gabor 64 chiều = 32 bộ lọc x (trung bình, độ lệch chuẩn) (JSON)';

ALTER TABLE iris_templates
    ADD COLUMN IF NOT EXISTS quality_score DECIMAL(5, 2) DEFAULT 0.00;

ALTER TABLE iris_templates
    ADD COLUMN IF NOT EXISTS status ENUM('ACTIVE', 'PENDING', 'REJECTED') DEFAULT 'ACTIVE';

ALTER TABLE employees
    ADD COLUMN IF NOT EXISTS iris_enrolled TINYINT(1) NOT NULL DEFAULT 0;

UPDATE iris_templates SET cnn_vector = embedding_vector WHERE cnn_vector IS NULL;

CREATE TABLE IF NOT EXISTS lab_permissions (
    permission_id INT AUTO_INCREMENT PRIMARY KEY,
    lab_id INT NOT NULL,
    emp_id INT NOT NULL,
    permission_type ENUM('READ', 'WRITE', 'ADMIN', 'FULL') DEFAULT 'READ',
    granted_by INT NULL,
    granted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP NULL,
    FOREIGN KEY (lab_id) REFERENCES laboratories(lab_id) ON DELETE CASCADE,
    FOREIGN KEY (emp_id) REFERENCES employees(emp_id) ON DELETE CASCADE,
    UNIQUE KEY uk_lab_perm (lab_id, emp_id)
);

