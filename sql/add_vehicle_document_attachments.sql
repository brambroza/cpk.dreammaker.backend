-- Store one current attachment for each car document type.
-- Run once before deploying the attachment-enabled backend.

CREATE TABLE IF NOT EXISTS vehicle_car_document_attachment (
  car_id VARCHAR(64) NOT NULL,
  document_type ENUM('tax','act','insurance') NOT NULL,
  attachment_path VARCHAR(500) NOT NULL,
  original_name VARCHAR(255) NOT NULL,
  mime_type VARCHAR(100) NULL,
  file_size BIGINT UNSIGNED NOT NULL DEFAULT 0,
  uploaded_by VARCHAR(64) NOT NULL,
  uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (car_id, document_type),
  KEY idx_vehicle_car_document_uploaded (uploaded_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
