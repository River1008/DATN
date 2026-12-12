ALTER TABLE iris_templates
    ADD COLUMN IF NOT EXISTS model_version VARCHAR(80) NULL
    COMMENT 'Mô hình tạo ra vector (khớp model_versions.model_version)' AFTER status;

CREATE INDEX IF NOT EXISTS idx_iris_templates_model ON iris_templates (model_version);
