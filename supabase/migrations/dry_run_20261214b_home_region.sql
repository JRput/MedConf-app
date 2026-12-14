-- GENERATED from 20261214000001_profile_home_region.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- Run as a role that can read every table and write auth.users (the applier / postgres).
-- Fixtures: TWO temporary auth users ('dryrun-<uuid>@example.invalid') and their profiles, inserted INSIDE this
-- transaction and rolled back with it. Asserts that no existing row holds a value in the new columns; no existing row
-- is changed.
-- Covers: column shapes (nullable, no default), the four CHECKs validated, user_profiles RLS on with owner-only write
-- policies and owner / moderator reads only (no policy or grant change; authenticated already reaches the new
-- columns), FK CASCADE from auth.users; owner A writes and reads back, 14 bad values refused (unknown / wrong-case
-- region, region + country together, 'United Kingdom', padded / empty / 81-character country, 4 slugs, upper-case,
-- NULL element, comma inside a slug, empty slug, 2-D array, 49-character slug), every UK region and an outside-UK
-- country accepted; user B cannot read or change A's values; anon reads / writes nothing; delete_my_account()
-- removes A's profile row and leaves B's.

BEGIN;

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

-- ===== fixtures: two temporary auth users inside this transaction =====
CREATE TEMP TABLE t_u (tag text PRIMARY KEY, id uuid);
INSERT INTO t_u VALUES ('a', gen_random_uuid()), ('b', gen_random_uuid());
GRANT SELECT ON t_u TO anon, authenticated;
INSERT INTO auth.users (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u;
INSERT INTO public.user_profiles (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u
ON CONFLICT (id) DO NOTHING;

-- ===== structure: columns, constraints, existing RLS covers them, no grant needed, cascade from auth.users =====
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='user_profiles'
                  AND column_name='home_region' AND data_type='text' AND is_nullable='YES' AND column_default IS NULL)
     OR NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='user_profiles'
                  AND column_name='home_country' AND data_type='text' AND is_nullable='YES' AND column_default IS NULL)
     OR NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='user_profiles'
                  AND column_name='extra_specialties' AND data_type='ARRAY' AND udt_name='_text' AND is_nullable='YES' AND column_default IS NULL)
    THEN RAISE EXCEPTION 'COLUMN FAIL: home_region / home_country / extra_specialties shape'; END IF;
  IF (SELECT count(*) FROM pg_constraint WHERE conrelid='public.user_profiles'::regclass AND contype='c' AND convalidated
       AND conname IN ('user_profiles_home_region_check','user_profiles_home_country_check',
                       'user_profiles_home_one_place_check','user_profiles_extra_specialties_check')) <> 4
    THEN RAISE EXCEPTION 'CHECK FAIL: constraints missing or not validated'; END IF;
  -- every existing row passes (the columns are new, so all NULL)
  IF EXISTS (SELECT 1 FROM public.user_profiles WHERE home_region IS NOT NULL OR home_country IS NOT NULL OR extra_specialties IS NOT NULL)
    THEN RAISE EXCEPTION 'DATA FAIL: a pre-existing row has a value in a new column'; END IF;
  IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid='public.user_profiles'::regclass)
    THEN RAISE EXCEPTION 'RLS FAIL: user_profiles RLS off'; END IF;
  -- every write policy is owner-only; every read policy is owner-only or the existing moderator (is_admin) read
  IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='user_profiles' AND cmd IN ('INSERT','UPDATE','DELETE','ALL')
              AND NOT ((coalesce(qual, '') ~ 'auth\.uid\(\) = id|id = auth\.uid\(\)' OR qual IS NULL)
                       AND (coalesce(with_check, '') ~ 'auth\.uid\(\) = id|id = auth\.uid\(\)' OR with_check IS NULL)
                       AND (qual IS NOT NULL OR with_check IS NOT NULL)))
    THEN RAISE EXCEPTION 'RLS FAIL: a user_profiles write policy is not owner-only'; END IF;
  IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='user_profiles' AND cmd = 'SELECT'
              AND NOT (coalesce(qual, '') ~ 'auth\.uid\(\) = id|id = auth\.uid\(\)' OR coalesce(qual, '') ~ 'is_admin\(\)'))
    THEN RAISE EXCEPTION 'RLS FAIL: a user_profiles read policy is neither owner-only nor the moderator read'; END IF;
  -- the existing table privileges already reach the new columns for the owner's own row (no grant added)
  IF NOT has_column_privilege('authenticated','public.user_profiles','home_region','SELECT,UPDATE')
     OR NOT has_column_privilege('authenticated','public.user_profiles','home_country','SELECT,UPDATE')
     OR NOT has_column_privilege('authenticated','public.user_profiles','extra_specialties','SELECT,UPDATE')
    THEN RAISE EXCEPTION 'GRANT FAIL: authenticated cannot read / update the new columns (a grant would be needed)'; END IF;
  IF (SELECT confdeltype FROM pg_constraint WHERE conrelid='public.user_profiles'::regclass AND contype='f' AND confrelid='auth.users'::regclass) <> 'c'
    THEN RAISE EXCEPTION 'FK FAIL: user_profiles is not ON DELETE CASCADE from auth.users'; END IF;
  IF pg_get_functiondef('public.delete_my_account()'::regprocedure) NOT LIKE '%DELETE FROM auth.users WHERE id = uid%'
     OR has_function_privilege('anon','public.delete_my_account()','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.delete_my_account()','EXECUTE')
    THEN RAISE EXCEPTION 'ERASE FAIL: delete_my_account() changed'; END IF;
END $$;

-- ===== owner A: writes, every CHECK =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  caught boolean; n int; v_region text; v_country text; v_extra text[];
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;

  UPDATE public.user_profiles SET home_region = 'London', extra_specialties = ARRAY['oncology','cardiology','leadership-management'] WHERE id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 'OWNER FAIL: own update touched % rows', n; END IF;
  SELECT home_region, home_country, extra_specialties INTO v_region, v_country, v_extra FROM public.user_profiles WHERE id = a;
  IF v_region IS DISTINCT FROM 'London' OR v_country IS NOT NULL OR v_extra IS DISTINCT FROM ARRAY['oncology','cardiology','leadership-management']
    THEN RAISE EXCEPTION 'OWNER FAIL: read back %, %, %', v_region, v_country, v_extra; END IF;

  -- each bad value is refused with a check_violation
  FOR n IN 1..13 LOOP
    caught := FALSE;
    BEGIN
      CASE n
        WHEN 1 THEN UPDATE public.user_profiles SET home_region = 'Narnia' WHERE id = a;
        WHEN 2 THEN UPDATE public.user_profiles SET home_region = 'london' WHERE id = a;
        WHEN 3 THEN UPDATE public.user_profiles SET home_country = 'France' WHERE id = a;          -- region still set
        WHEN 4 THEN UPDATE public.user_profiles SET home_region = NULL, home_country = 'United Kingdom' WHERE id = a;
        WHEN 5 THEN UPDATE public.user_profiles SET home_region = NULL, home_country = ' France' WHERE id = a;
        WHEN 6 THEN UPDATE public.user_profiles SET home_region = NULL, home_country = repeat('x', 81) WHERE id = a;
        WHEN 7 THEN UPDATE public.user_profiles SET home_region = NULL, home_country = '' WHERE id = a;
        WHEN 8 THEN UPDATE public.user_profiles SET extra_specialties = ARRAY['oncology','cardiology','urology','dermatology'] WHERE id = a;
        WHEN 9 THEN UPDATE public.user_profiles SET extra_specialties = ARRAY['Oncology'] WHERE id = a;
        WHEN 10 THEN UPDATE public.user_profiles SET extra_specialties = ARRAY['oncology', NULL] WHERE id = a;
        WHEN 11 THEN UPDATE public.user_profiles SET extra_specialties = ARRAY['onc,ology'] WHERE id = a;
        WHEN 12 THEN UPDATE public.user_profiles SET extra_specialties = ARRAY[''] WHERE id = a;
        WHEN 13 THEN UPDATE public.user_profiles SET extra_specialties = ARRAY[ARRAY['oncology'],ARRAY['urology']] WHERE id = a;
      END CASE;
    EXCEPTION WHEN check_violation THEN caught := TRUE; END;
    IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: bad value % accepted', n; END IF;
  END LOOP;
  caught := FALSE;
  BEGIN UPDATE public.user_profiles SET extra_specialties = ARRAY[repeat('a', 49)] WHERE id = a;
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: 49-character slug accepted'; END IF;

  -- good values: outside the UK, every UK region, empty list, clearing
  UPDATE public.user_profiles SET home_region = NULL, home_country = 'France', extra_specialties = '{}' WHERE id = a;
  FOREACH v_region IN ARRAY ARRAY['London','South East','South West','East of England','East Midlands','West Midlands',
                                  'Yorkshire and the Humber','North West','North East','Wales','Scotland','Northern Ireland'] LOOP
    UPDATE public.user_profiles SET home_country = NULL, home_region = v_region WHERE id = a;
  END LOOP;
  UPDATE public.user_profiles SET home_region = 'Yorkshire and the Humber', extra_specialties = ARRAY['a', repeat('b', 48)] WHERE id = a;
  UPDATE public.user_profiles SET home_region = 'Wales', home_country = NULL, extra_specialties = ARRAY['oncology'] WHERE id = a;
  RESET ROLE;
END $$;

-- ===== another user B cannot read or change A's values =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  b uuid := (SELECT id FROM t_u WHERE tag='b');
  n int;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', b::text, true);
  SET LOCAL ROLE authenticated;
  IF NOT public.is_admin() THEN
    IF EXISTS (SELECT 1 FROM public.user_profiles WHERE id = a) THEN RAISE EXCEPTION 'ISOLATION FAIL: B reads A''s profile'; END IF;
  END IF;
  UPDATE public.user_profiles SET home_region = 'London', home_country = NULL, extra_specialties = ARRAY['urology'] WHERE id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'ISOLATION FAIL: B updated A''s profile'; END IF;
  UPDATE public.user_profiles SET home_country = 'Spain' WHERE id = b;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 'OWNER FAIL: B cannot update own profile'; END IF;
  RESET ROLE;
  IF (SELECT home_region FROM public.user_profiles WHERE id = a) IS DISTINCT FROM 'Wales'
     OR (SELECT extra_specialties FROM public.user_profiles WHERE id = a) IS DISTINCT FROM ARRAY['oncology']
    THEN RAISE EXCEPTION 'ISOLATION FAIL: A''s values changed'; END IF;
END $$;

-- ===== anon: nothing =====
DO $$
DECLARE a uuid := (SELECT id FROM t_u WHERE tag='a'); n int := 0;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('role', 'anon')::text, true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  SET LOCAL ROLE anon;
  BEGIN
    SELECT count(*) INTO n FROM public.user_profiles WHERE id = a AND home_region IS NOT NULL;
  EXCEPTION WHEN insufficient_privilege THEN n := 0; END;
  IF n <> 0 THEN RAISE EXCEPTION 'ANON FAIL: anon reads a home region'; END IF;
  BEGIN
    UPDATE public.user_profiles SET home_region = 'London' WHERE id = a;
    GET DIAGNOSTICS n = ROW_COUNT;
  EXCEPTION WHEN insufficient_privilege THEN n := 0; END;
  IF n <> 0 THEN RAISE EXCEPTION 'ANON FAIL: anon updated a profile'; END IF;
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', '', true);
END $$;

-- ===== account deletion: delete_my_account() removes the profile row, and with it the new values =====
DO $$
DECLARE a uuid := (SELECT id FROM t_u WHERE tag='a'); b uuid := (SELECT id FROM t_u WHERE tag='b');
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  PERFORM public.delete_my_account();
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  IF EXISTS (SELECT 1 FROM public.user_profiles WHERE id = a) THEN RAISE EXCEPTION 'DELETE FAIL: profile survived delete_my_account'; END IF;
  IF EXISTS (SELECT 1 FROM auth.users WHERE id = a) THEN RAISE EXCEPTION 'DELETE FAIL: account survived'; END IF;
  IF (SELECT home_country FROM public.user_profiles WHERE id = b) IS DISTINCT FROM 'Spain'
    THEN RAISE EXCEPTION 'DELETE FAIL: another user''s profile changed'; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;
