-- One-time migration: move tax / พ.ร.บ. / insurance expiry dates into the car record.
-- Existing vehicle_document data is retained as a backup but is no longer used by the app.

ALTER TABLE car
  ADD COLUMN car_tax_expiry DATE NULL AFTER car_registration_date,
  ADD COLUMN car_act_expiry DATE NULL AFTER car_tax_expiry,
  ADD COLUMN car_insurance_expiry DATE NULL AFTER car_act_expiry,
  ADD KEY idx_car_tax_expiry (car_tax_expiry),
  ADD KEY idx_car_act_expiry (car_act_expiry),
  ADD KEY idx_car_insurance_expiry (car_insurance_expiry);

UPDATE car c
LEFT JOIN (
  SELECT car_id,
         MAX(CASE WHEN document_type='tax' THEN expiry_date END) AS tax_expiry,
         MAX(CASE WHEN document_type='act' THEN expiry_date END) AS act_expiry,
         MAX(CASE WHEN document_type='insurance' THEN expiry_date END) AS insurance_expiry
  FROM vehicle_document
  GROUP BY car_id
) legacy ON legacy.car_id=c.car_id
SET c.car_tax_expiry=COALESCE(c.car_tax_expiry, legacy.tax_expiry),
    c.car_act_expiry=COALESCE(c.car_act_expiry, legacy.act_expiry),
    c.car_insurance_expiry=COALESCE(c.car_insurance_expiry, legacy.insurance_expiry);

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

CREATE TABLE IF NOT EXISTS vehicle_car_document_notification_read (
  car_id VARCHAR(64) NOT NULL,
  document_type ENUM('tax','act','insurance') NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  expiry_date DATE NOT NULL,
  read_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (car_id, document_type, user_id, expiry_date),
  KEY idx_vehicle_car_document_notification_user (user_id, read_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
