-- Canonical Dreamaker role names used by the API policy.
-- Run once to keep role labels in the user-management screen consistent.

UPDATE role SET role_name='ผู้ดูแลระบบ' WHERE role_id='R0001';
UPDATE role SET role_name='เซล' WHERE role_id='R0002';
UPDATE role SET role_name='แอดมินบริษัท' WHERE role_id='R0003';
UPDATE role SET role_name='พนักงาน / คนขับ' WHERE role_id='R0004';
