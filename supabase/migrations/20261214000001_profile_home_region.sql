-- ============================================================
-- Home region + additional specialties on the profile (UX Brief E §1, ticket E-S1) -- 2026-12-14
--   Three NULLABLE columns on public.user_profiles, all optional and never required:
--   1. home_region text: one of the 12 canonical UK regions (medconf-website/src/lib/taxonomy/regions.ts
--      UK_REGIONS == medconf-scraper/data/location_vocab.json). "UK - <region>" in Settings / onboarding.
--   2. home_country text: a country outside the UK ("Outside the UK - <country>"), 1..80 characters, no
--      surrounding spaces, never 'United Kingdom' (a UK user picks a region instead). The website offers the
--      canonical COUNTRIES list; the database only bounds the shape.
--      At most one of home_region / home_country is set (user_profiles_home_one_place_check).
--   3. extra_specialties text[]: up to 3 additional specialties of interest, as taxonomy PARENT slugs
--      (src/lib/taxonomy/specialties.ts; the taxonomy lives only in TypeScript, so the database checks the
--      shape: a one-dimensional array of <= 3 non-null lower-case slugs [a-z0-9-], each 1..48 characters).
--      Empty array allowed (the website writes NULL for "none").
--   Used by the directory's "For you" tab (ordering: home region / UK first) and the in-app new-event alert
--   (medconf-scraper/fire_specialty_alerts.py already reads extra_specialties, tolerating its absence).
-- Access: covered by the EXISTING user_profiles policies (owner SELECT / INSERT / UPDATE with auth.uid() = id,
--   plus the existing "Admins can view profiles" SELECT for moderators). No policy, grant or function changes.
-- Account deletion: delete_my_account() deletes the auth.users row, which cascades to user_profiles (FK ON DELETE
--   CASCADE) and so to these columns. Unchanged.
-- Idempotent to re-apply (constraints dropped and re-added). No BEGIN/COMMIT (the applier wraps).
-- Rollback: 20261214000001_profile_home_region_rollback.sql. Dry run: dry_run_20261214b_home_region.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

ALTER TABLE public.user_profiles ADD COLUMN IF NOT EXISTS home_region text;
ALTER TABLE public.user_profiles ADD COLUMN IF NOT EXISTS home_country text;
ALTER TABLE public.user_profiles ADD COLUMN IF NOT EXISTS extra_specialties text[];

ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_home_region_check;
ALTER TABLE public.user_profiles ADD CONSTRAINT user_profiles_home_region_check
  CHECK (home_region IS NULL OR home_region IN (
    'London', 'South East', 'South West', 'East of England', 'East Midlands', 'West Midlands',
    'Yorkshire and the Humber', 'North West', 'North East', 'Wales', 'Scotland', 'Northern Ireland'));

ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_home_country_check;
ALTER TABLE public.user_profiles ADD CONSTRAINT user_profiles_home_country_check
  CHECK (home_country IS NULL OR (char_length(home_country) BETWEEN 1 AND 80
                                  AND home_country = btrim(home_country)
                                  AND home_country <> 'United Kingdom'));

ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_home_one_place_check;
ALTER TABLE public.user_profiles ADD CONSTRAINT user_profiles_home_one_place_check
  CHECK (home_region IS NULL OR home_country IS NULL);

-- array_to_string() skips NULL elements, so NULLs are refused separately (array_position(.., NULL)); the comma count
-- stops one element like 'a,b' from passing as two.
ALTER TABLE public.user_profiles DROP CONSTRAINT IF EXISTS user_profiles_extra_specialties_check;
ALTER TABLE public.user_profiles ADD CONSTRAINT user_profiles_extra_specialties_check
  CHECK (extra_specialties IS NULL
         OR cardinality(extra_specialties) = 0
         OR (array_ndims(extra_specialties) = 1
             AND cardinality(extra_specialties) <= 3
             AND array_position(extra_specialties, NULL) IS NULL
             AND array_to_string(extra_specialties, ',') ~ '^[a-z0-9-]{1,48}(,[a-z0-9-]{1,48}){0,2}$'
             -- exactly one separator per boundary: no element may itself contain a comma
             AND char_length(array_to_string(extra_specialties, ','))
                 - char_length(replace(array_to_string(extra_specialties, ','), ',', '')) = cardinality(extra_specialties) - 1));

COMMENT ON COLUMN public.user_profiles.home_region IS
  'Optional home UK region (canonical UK_REGIONS). For you ordering. Brief E §1.';
COMMENT ON COLUMN public.user_profiles.home_country IS
  'Optional home country outside the UK. For you ordering. Brief E §1.';
COMMENT ON COLUMN public.user_profiles.extra_specialties IS
  'Up to 3 additional specialty parent slugs of interest. For you + new-event alerts. Brief E §1.';
