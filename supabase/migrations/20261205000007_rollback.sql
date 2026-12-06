-- Rollback of 20261205000007_description_backups.sql: drops the backup table (the backed-up old texts are lost).
SET LOCAL lock_timeout = '10s';
DROP TABLE IF EXISTS public.description_backups;
