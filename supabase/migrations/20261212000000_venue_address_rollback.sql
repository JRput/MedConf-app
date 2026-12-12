-- Rollback of 20261212000000_venue_address.sql.
-- Data caveat: the addresses are dropped with the column; they are read again from the event pages on the next re-reads
-- (nothing else depends on the column; copies of replaced / removed addresses stay in data_quarantine).
-- Run this only after any view / function / website code that selects venue_address has been rolled back (ticket VP3).
SET LOCAL lock_timeout = '10s';
ALTER TABLE public.conferences DROP COLUMN IF EXISTS venue_address;
