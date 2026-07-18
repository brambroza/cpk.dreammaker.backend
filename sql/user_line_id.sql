-- เพิ่มช่องเก็บ LINE User ID ต่อผู้ใช้ สำหรับส่งแจ้งเตือนเอกสารหมดอายุ (ภาษี / พรบ. / ประกัน)
-- รันครั้งเดียว (MySQL 8 ไม่รองรับ ADD COLUMN IF NOT EXISTS — ถ้ารันซ้ำจะแจ้งว่า column มีอยู่แล้ว ไม่กระทบข้อมูล)
ALTER TABLE `user` ADD COLUMN `user_line_id` VARCHAR(64) NULL AFTER `user_email`;
