ALTER TABLE iris_templates
    ADD COLUMN IF NOT EXISTS iriscode_vector LONGTEXT NULL
    COMMENT 'IrisCode đóng gói (mã + mặt nạ), 16384 byte, JSON' AFTER gabor_vector;
