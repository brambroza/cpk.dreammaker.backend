-- Dreamaker vehicle maintenance, document expiry, and LINE reminder schema
-- Run this file once. Document expiry dates are part of the car record.
ALTER TABLE car
  ADD COLUMN car_tax_expiry DATE NULL AFTER car_registration_date,
  ADD COLUMN car_act_expiry DATE NULL AFTER car_tax_expiry,
  ADD COLUMN car_insurance_expiry DATE NULL AFTER car_act_expiry,
  ADD KEY idx_car_tax_expiry (car_tax_expiry),
  ADD KEY idx_car_act_expiry (car_act_expiry),
  ADD KEY idx_car_insurance_expiry (car_insurance_expiry);

CREATE TABLE IF NOT EXISTS vehicle_repair (
  repair_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  car_id VARCHAR(64) NOT NULL,
  mileage DECIMAL(12,2) NULL,
  description TEXT NOT NULL,
  attachment_path VARCHAR(500) NULL,
  created_by VARCHAR(64) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (repair_id),
  KEY idx_vehicle_repair_car_date (car_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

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

-- line_target accepts either a LINE user ID or a group ID. Store no channel token here.
CREATE TABLE IF NOT EXISTS vehicle_line_recipient (
  recipient_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  company_id VARCHAR(64) NOT NULL,
  recipient_type ENUM('customer','admin') NOT NULL,
  line_target VARCHAR(128) NOT NULL,
  active TINYINT(1) NOT NULL DEFAULT 1,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (recipient_id),
  UNIQUE KEY uq_vehicle_line_recipient (company_id, recipient_type, line_target),
  KEY idx_vehicle_line_recipient_company (company_id, active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS vehicle_car_document_reminder_log (
  reminder_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  car_id VARCHAR(64) NOT NULL,
  document_type ENUM('tax','act','insurance') NOT NULL,
  line_target VARCHAR(128) NOT NULL,
  reminder_date DATE NOT NULL,
  sent_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (reminder_id),
  UNIQUE KEY uq_vehicle_car_document_reminder_daily (car_id, document_type, line_target, reminder_date),
  KEY idx_vehicle_car_document_reminder (car_id, document_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- สถานะอ่านของการแจ้งเตือนในแอป ผูกกับ expiry_date เพื่อให้แจ้งใหม่หลังต่ออายุเอกสาร
CREATE TABLE IF NOT EXISTS vehicle_car_document_notification_read (
  car_id VARCHAR(64) NOT NULL,
  document_type ENUM('tax','act','insurance') NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  expiry_date DATE NOT NULL,
  read_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (car_id, document_type, user_id, expiry_date),
  KEY idx_vehicle_car_document_notification_user (user_id, read_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Example configuration. Replace values with actual LINE IDs; never store the channel token in SQL.
-- INSERT INTO vehicle_line_recipient (company_id, recipient_type, line_target)
-- VALUES ('COMPANY_ID', 'customer', 'Uxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx'),
--        ('COMPANY_ID', 'admin', 'Cxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx');
