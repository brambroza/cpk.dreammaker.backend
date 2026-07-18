-- Add the inspection sequence field used by GET /api/cars/<car_id>/checks/history.
-- Run once against the Dreamaker MySQL database.
--
-- The API already calculates `rid` as the reliable per-car display sequence.
-- This nullable field keeps the existing `check_no` response backwards compatible
-- without altering historical inspection records.

ALTER TABLE car_check_log
  ADD COLUMN check_no INT UNSIGNED NULL
  AFTER car_check_log_user_id;
