-- In-app notifications for expiry dates stored directly on car.
-- For an existing installation, run move_document_expiry_to_car.sql instead.

CREATE TABLE IF NOT EXISTS vehicle_car_document_notification_read (
  car_id VARCHAR(64) NOT NULL,
  document_type ENUM('tax','act','insurance') NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  expiry_date DATE NOT NULL,
  read_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (car_id, document_type, user_id, expiry_date),
  KEY idx_vehicle_car_document_notification_user (user_id, read_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
