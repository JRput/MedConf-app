-- Rollback of 20261214000001_profile_home_region.sql: drops the three optional profile columns (EVERY user's home
-- region / country and additional specialties with them) and their CHECK constraints.
-- Deploy order: the website reads the columns in their own queries and shows an error state on the Settings
-- "Interests and location" section when they are missing (the main profile save and the directory keep working;
-- For you falls back to specialty + follows + saved searches with no home ordering); the alert job tolerates a
-- missing extra_specialties column. So the rollback is safe with the code still deployed.
-- No BEGIN/COMMIT (the applier wraps).
SET LOCAL lock_timeout = '10s';

ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_extra_specialties_check;
ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_home_one_place_check;
ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_home_country_check;
ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_home_region_check;

ALTER TABLE public.user_profiles DROP COLUMN IF EXISTS extra_specialties;
ALTER TABLE public.user_profiles DROP COLUMN IF EXISTS home_country;
ALTER TABLE public.user_profiles DROP COLUMN IF EXISTS home_region;
