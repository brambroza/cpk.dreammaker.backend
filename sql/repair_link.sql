-- ============================================================
-- คนขับแจ้งซ่อมผ่านลิงก์ (ไม่ต้อง login) + ประเภทซ่อม/ค่าซ่อม/อนุมัติ
-- ============================================================

-- ลิงก์แบบ token ผูกกับรถ 1 คัน (เพิกถอน/หมดอายุได้)
CREATE TABLE IF NOT EXISTS repair_link (
  link_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  token VARCHAR(64) NOT NULL,
  car_id VARCHAR(64) NOT NULL,
  created_by VARCHAR(64) NOT NULL,
  expires_at DATETIME NULL,
  revoked TINYINT(1) NOT NULL DEFAULT 0,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (link_id),
  UNIQUE KEY uq_repair_link_token (token),
  KEY idx_repair_link_car (car_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- เพิ่มฟิลด์ให้ vehicle_repair (รันครั้งเดียว — MySQL 8 ไม่มี IF NOT EXISTS สำหรับ ADD COLUMN)
ALTER TABLE `vehicle_repair`
  ADD COLUMN `repair_type` VARCHAR(50) NULL AFTER `description`,
  ADD COLUMN `status` ENUM('pending','approved','rejected') NOT NULL DEFAULT 'pending' AFTER `repair_type`,
  ADD COLUMN `cost` DECIMAL(12,2) NULL AFTER `status`,
  ADD COLUMN `approved_by` VARCHAR(64) NULL AFTER `cost`,
  ADD COLUMN `approved_at` DATETIME NULL AFTER `approved_by`;

-- รายการซ่อมเดิม (สร้างโดย staff ก่อนมีระบบอนุมัติ) ให้ถือว่าอนุมัติแล้ว
UPDATE `vehicle_repair` SET `status`='approved' WHERE `created_by` NOT LIKE 'link:%';
