-- In-app notifications for repair requests submitted from a driver repair link.
-- Run once after vehicle_maintenance.sql and repair_link.sql.

CREATE TABLE IF NOT EXISTS vehicle_repair_notification (
  notification_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  repair_id BIGINT UNSIGNED NOT NULL,
  company_id VARCHAR(64) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (notification_id),
  UNIQUE KEY uq_vehicle_repair_notification_repair (repair_id),
  KEY idx_vehicle_repair_notification_company_date (company_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS vehicle_repair_notification_read (
  notification_id BIGINT UNSIGNED NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  read_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (notification_id, user_id),
  KEY idx_vehicle_repair_notification_read_user (user_id, read_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
