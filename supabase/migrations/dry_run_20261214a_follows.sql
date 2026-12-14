-- GENERATED from 20261214000000_follows_saved_searches.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- Run as a role that can read every table and write auth.users (the applier / postgres).
-- Fixtures: THREE temporary auth users ('dryrun-<uuid>@example.invalid') and their follows / saved searches /
-- one notification, inserted INSIDE this transaction and rolled back with it. No existing row is read for
-- assertions or changed.
-- Covers: structure (RLS on, policies owner-only TO authenticated, anon / PUBLIC hold nothing, authenticated may
-- UPDATE saved_searches.name only and never UPDATE a follow, FK CASCADE to auth.users, triggers present,
-- service_role can read directory_events for the alert job, notifications.sections jsonb), owner A (defaults,
-- server-set created_at / last_alerted_at, duplicate follow / query refused, every CHECK, the 11th saved search
-- refused with SQLSTATE MC010, room again after a delete, rename allowed, query / dates not client-writable),
-- user B cannot read / change / delete / plant A's rows, anon refused, the job's last_alerted_at write and the
-- sections CHECK, account deletion through delete_my_account() and a direct auth.users delete, the 200-follow guard
-- (SQLSTATE MC011).

BEGIN;

-- ============================================================
-- Follow societies + saved searches (UX Brief E §3, ticket E-S3) -- 2026-12-14
--   1. public.user_follows: one row per (user, society code) the user follows. PK (user_id, society_code);
--      society_code is the scraper_sources.society short code (1..64 characters, no surrounding spaces).
--      Owner-only RLS (select / insert / delete, TO authenticated, user_id = auth.uid()); there is nothing to
--      update on a follow, so no UPDATE privilege. At most 200 follows per user (trigger, SQLSTATE MC011:
--      a guard against scripted inserts, far above the ~150 societies MedConf lists).
--   2. public.saved_searches: a named directory search. `query` is the directory's NORMALISED URL query
--      string (medconf-website/src/lib/saved-searches.ts normaliseSavedSearchQuery: printable ASCII, no '?',
--      1..2000 characters); `name` 1..80 characters. UNIQUE (user_id, query). At most 10 per user, enforced by
--      a BEFORE INSERT trigger that raises SQLSTATE MC010 'saved_search_limit' (the website maps it to "You can
--      save up to 10 searches - delete one to save another"). Owner-only RLS (select / insert / update /
--      delete); clients may UPDATE the `name` column only (column grant), so `query`, `created_at` and
--      `last_alerted_at` stay server-controlled. created_at is set to now() and last_alerted_at to NULL on
--      insert whatever the client sends; last_alerted_at is written by the alert job (service role) only.
--   3. public.notifications.sections jsonb (nullable): the sections of a batched "new events" alert written by
--      medconf-scraper/fire_specialty_alerts.py (specialty / societies you follow / saved searches), so the
--      website can link each section to its filtered directory. Array of at most 20 objects, <= 16 kB. Existing
--      rows stay NULL. The existing notifications policies and grants are NOT changed.
--   4. Account deletion: public._erase_user_contributions(uid) -- run by the BEFORE DELETE trigger on auth.users
--      that public.delete_my_account() fires (and by dashboard / GoTrue deletions) -- now also deletes the user's
--      user_follows and saved_searches rows explicitly. The auth.users FK ON DELETE CASCADE on both tables
--      removes the same rows a second way. delete_my_account() itself is unchanged.
-- Anon: no privilege on either table, no function. The alert job reads both tables with the service role.
-- Existing tables other than notifications (new column only) and existing grants / policies: untouched.
-- Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps). Rollback:
-- 20261214000000_follows_saved_searches_rollback.sql. Dry run: dry_run_20261214a_follows.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------
-- 1. user_follows
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.user_follows (
  user_id       uuid        NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  society_code  text        NOT NULL CONSTRAINT user_follows_society_code_check
                              CHECK (char_length(society_code) BETWEEN 1 AND 64 AND society_code = btrim(society_code)),
  created_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT user_follows_pkey PRIMARY KEY (user_id, society_code)
);

-- The alert job reads followers per society code as well as per user.
CREATE INDEX IF NOT EXISTS idx_user_follows_society ON public.user_follows (society_code);

CREATE OR REPLACE FUNCTION public.user_follows_before_insert()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
BEGIN
  NEW.created_at := now();
  -- Serialise this user's inserts so two concurrent requests cannot both pass the count.
  PERFORM pg_advisory_xact_lock(hashtext('user_follows:' || NEW.user_id::text));
  IF (SELECT count(*) FROM public.user_follows WHERE user_id = NEW.user_id) >= 200 THEN
    RAISE EXCEPTION 'follow_limit' USING ERRCODE = 'MC011', HINT = 'You can follow up to 200 societies.';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_user_follows_before_insert ON public.user_follows;
CREATE TRIGGER trg_user_follows_before_insert
  BEFORE INSERT ON public.user_follows
  FOR EACH ROW EXECUTE FUNCTION public.user_follows_before_insert();

ALTER TABLE public.user_follows ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own user_follows" ON public.user_follows;
CREATE POLICY "Owner can select own user_follows" ON public.user_follows
  FOR SELECT TO authenticated USING (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can insert own user_follows" ON public.user_follows;
CREATE POLICY "Owner can insert own user_follows" ON public.user_follows
  FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can delete own user_follows" ON public.user_follows;
CREATE POLICY "Owner can delete own user_follows" ON public.user_follows
  FOR DELETE TO authenticated USING (user_id = auth.uid());

-- Supabase's default privileges hand new tables to anon too: take that away explicitly.
REVOKE ALL ON TABLE public.user_follows FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, DELETE ON TABLE public.user_follows TO authenticated;
GRANT ALL ON TABLE public.user_follows TO service_role;

-- ------------------------------------------------------------
-- 2. saved_searches
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.saved_searches (
  id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          uuid        NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  name             text        NOT NULL CONSTRAINT saved_searches_name_check
                                 CHECK (char_length(btrim(name)) >= 1 AND char_length(name) <= 80),
  -- Normalised directory URL params, e.g. 'specialty=oncology&society=ESMO'. Printable ASCII only (the
  -- website percent-encodes everything else), so the unique index entry stays small.
  query            text        NOT NULL CONSTRAINT saved_searches_query_check
                                 CHECK (char_length(query) BETWEEN 1 AND 2000 AND query ~ '^[!-~]+$' AND left(query, 1) <> '?'),
  created_at       timestamptz NOT NULL DEFAULT now(),
  last_alerted_at  timestamptz,
  CONSTRAINT saved_searches_user_query_key UNIQUE (user_id, query)
);

CREATE OR REPLACE FUNCTION public.saved_searches_before_insert()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
BEGIN
  NEW.created_at := now();
  NEW.last_alerted_at := NULL;
  -- Serialise this user's inserts so two concurrent requests cannot both pass the count.
  PERFORM pg_advisory_xact_lock(hashtext('saved_searches:' || NEW.user_id::text));
  IF (SELECT count(*) FROM public.saved_searches WHERE user_id = NEW.user_id) >= 10 THEN
    RAISE EXCEPTION 'saved_search_limit' USING ERRCODE = 'MC010', HINT = 'You can save up to 10 searches.';
  END IF;
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_saved_searches_before_insert ON public.saved_searches;
CREATE TRIGGER trg_saved_searches_before_insert
  BEFORE INSERT ON public.saved_searches
  FOR EACH ROW EXECUTE FUNCTION public.saved_searches_before_insert();

ALTER TABLE public.saved_searches ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own saved_searches" ON public.saved_searches;
CREATE POLICY "Owner can select own saved_searches" ON public.saved_searches
  FOR SELECT TO authenticated USING (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can insert own saved_searches" ON public.saved_searches;
CREATE POLICY "Owner can insert own saved_searches" ON public.saved_searches
  FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can update own saved_searches" ON public.saved_searches;
CREATE POLICY "Owner can update own saved_searches" ON public.saved_searches
  FOR UPDATE TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can delete own saved_searches" ON public.saved_searches;
CREATE POLICY "Owner can delete own saved_searches" ON public.saved_searches
  FOR DELETE TO authenticated USING (user_id = auth.uid());

REVOKE ALL ON TABLE public.saved_searches FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, DELETE ON TABLE public.saved_searches TO authenticated;
-- Rename only: the query, the dates and the owner are not client-writable after insert.
GRANT UPDATE (name) ON TABLE public.saved_searches TO authenticated;
GRANT ALL ON TABLE public.saved_searches TO service_role;

-- ------------------------------------------------------------
-- 3. notifications.sections (batched alert sections; written by the service role only)
-- ------------------------------------------------------------
ALTER TABLE public.notifications ADD COLUMN IF NOT EXISTS sections jsonb;
ALTER TABLE public.notifications DROP CONSTRAINT IF EXISTS notifications_sections_check;
ALTER TABLE public.notifications ADD CONSTRAINT notifications_sections_check
  CHECK (sections IS NULL OR (jsonb_typeof(sections) = 'array' AND jsonb_array_length(sections) <= 20
                              AND pg_column_size(sections) <= 16384));

-- ------------------------------------------------------------
-- 4. account deletion: the internal erase function also removes follows and saved searches
-- ------------------------------------------------------------
-- Same text as 20261213000000_cpd_log_calendar_feed.sql plus the two Brief E §3 deletes. Runs from the BEFORE
-- DELETE trigger on auth.users, so delete_my_account() and dashboard / GoTrue deletions both reach it.
CREATE OR REPLACE FUNCTION public._erase_user_contributions(uid UUID)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, auth AS $$
BEGIN
  -- Same key as the insert trigger: a concurrent insert by this user waits, then fails its FK.
  PERFORM pg_advisory_xact_lock(hashtext(uid::text));
  -- Transaction-local marker read by community_contributions_before_update().
  PERFORM set_config('medconf.account_deletion', 'on', true);

  -- Queued / sent emails for this user (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.email_outbox WHERE user_id = uid;

  -- Brief D: CPD log (with reflections), "did you attend?" dismissals and the calendar feed token
  -- (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.cpd_entries WHERE user_id = uid;
  DELETE FROM public.cpd_prompt_dismissals WHERE user_id = uid;
  DELETE FROM public.calendar_feed_tokens WHERE user_id = uid;

  -- Brief E §3: followed societies and saved searches (also covered by ON DELETE CASCADE; explicit so it is auditable).
  DELETE FROM public.user_follows WHERE user_id = uid;
  DELETE FROM public.saved_searches WHERE user_id = uid;

  -- Unpublished contributions go (their facts / tiers cascade).
  DELETE FROM public.community_contributions
   WHERE user_id = uid AND status NOT IN ('published', 'merged');

  -- Published / merged contributions stay, anonymised.
  UPDATE public.community_contributions
     SET user_id = NULL, note = NULL, evidence_url = NULL
   WHERE user_id = uid;
END $$;

REVOKE ALL ON FUNCTION public._erase_user_contributions(UUID) FROM PUBLIC, anon, authenticated;

-- ===== fixtures: three temporary auth users inside this transaction =====
CREATE TEMP TABLE t_u (tag text PRIMARY KEY, id uuid);
INSERT INTO t_u VALUES ('a', gen_random_uuid()), ('b', gen_random_uuid()), ('c', gen_random_uuid());
GRANT SELECT ON t_u TO anon, authenticated;
INSERT INTO auth.users (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u;
INSERT INTO public.user_profiles (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u
ON CONFLICT (id) DO NOTHING;

-- ===== structure: RLS, policies, grants, FKs, triggers, the job's read access =====
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['user_follows','saved_searches'] LOOP
    IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid = ('public.' || t)::regclass) THEN RAISE EXCEPTION 'RLS FAIL: % RLS off', t; END IF;
    IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename=t AND roles <> '{authenticated}'::name[])
      THEN RAISE EXCEPTION 'RLS FAIL: % has a policy not limited to authenticated', t; END IF;
    IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename=t
                AND NOT (coalesce(qual, '') LIKE '%user_id = auth.uid()%' OR coalesce(with_check, '') LIKE '%user_id = auth.uid()%'))
      THEN RAISE EXCEPTION 'RLS FAIL: % has a policy that is not owner-only', t; END IF;
    IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename=t AND cmd IN ('UPDATE','ALL')
                AND NOT (coalesce(qual, '') LIKE '%user_id = auth.uid()%' AND coalesce(with_check, '') LIKE '%user_id = auth.uid()%'))
      THEN RAISE EXCEPTION 'RLS FAIL: % update policy lacks USING + WITH CHECK owner', t; END IF;
    IF has_table_privilege('anon', 'public.' || t, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
       OR has_table_privilege('public', 'public.' || t, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
      THEN RAISE EXCEPTION 'GRANT FAIL: anon / PUBLIC hold a privilege on %', t; END IF;
    IF (SELECT count(*) FROM information_schema.column_privileges WHERE table_schema='public' AND table_name=t AND grantee IN ('anon','PUBLIC')) <> 0
      THEN RAISE EXCEPTION 'GRANT FAIL: anon / PUBLIC hold a column privilege on %', t; END IF;
    IF NOT has_table_privilege('service_role', 'public.' || t, 'SELECT,INSERT,UPDATE,DELETE')
      THEN RAISE EXCEPTION 'GRANT FAIL: service_role cannot read / write %', t; END IF;
    IF (SELECT confdeltype FROM pg_constraint WHERE conrelid=('public.' || t)::regclass AND contype='f' AND confrelid='auth.users'::regclass) <> 'c'
      THEN RAISE EXCEPTION 'FK FAIL: % auth.users delete action is not CASCADE', t; END IF;
  END LOOP;
  IF (SELECT array_agg(cmd::text ORDER BY cmd::text) FROM pg_policies WHERE schemaname='public' AND tablename='user_follows') <> ARRAY['DELETE','INSERT','SELECT']
    THEN RAISE EXCEPTION 'RLS FAIL: user_follows policies'; END IF;
  IF (SELECT array_agg(cmd::text ORDER BY cmd::text) FROM pg_policies WHERE schemaname='public' AND tablename='saved_searches') <> ARRAY['DELETE','INSERT','SELECT','UPDATE']
    THEN RAISE EXCEPTION 'RLS FAIL: saved_searches policies'; END IF;
  IF NOT has_table_privilege('authenticated','public.user_follows','SELECT,INSERT,DELETE')
     OR has_table_privilege('authenticated','public.user_follows','UPDATE')
     OR has_table_privilege('authenticated','public.user_follows','TRUNCATE')
     OR NOT has_table_privilege('authenticated','public.saved_searches','SELECT,INSERT,DELETE')
     OR has_table_privilege('authenticated','public.saved_searches','UPDATE')       -- table-level UPDATE: no
     OR has_table_privilege('authenticated','public.saved_searches','TRUNCATE')
     OR NOT has_column_privilege('authenticated','public.saved_searches','name','UPDATE')
     OR has_column_privilege('authenticated','public.saved_searches','query','UPDATE')
     OR has_column_privilege('authenticated','public.saved_searches','user_id','UPDATE')
     OR has_column_privilege('authenticated','public.saved_searches','created_at','UPDATE')
     OR has_column_privilege('authenticated','public.saved_searches','last_alerted_at','UPDATE')
    THEN RAISE EXCEPTION 'GRANT FAIL: authenticated privileges'; END IF;
  IF (SELECT count(*) FROM pg_trigger WHERE tgrelid='public.saved_searches'::regclass AND tgname='trg_saved_searches_before_insert' AND NOT tgisinternal) <> 1
     OR (SELECT count(*) FROM pg_trigger WHERE tgrelid='public.user_follows'::regclass AND tgname='trg_user_follows_before_insert' AND NOT tgisinternal) <> 1
    THEN RAISE EXCEPTION 'TRIGGER FAIL: limit triggers missing'; END IF;
  -- the alert job (service role) reads the directory view with the same filters as the website
  IF NOT has_table_privilege('service_role','public.directory_events','SELECT')
    THEN RAISE EXCEPTION 'GRANT FAIL: service_role cannot read directory_events (alert job)'; END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events' AND column_name='society')
     OR NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events' AND column_name='created_at')
     OR NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='directory_events' AND column_name='is_non_clinical')
    THEN RAISE EXCEPTION 'VIEW FAIL: directory_events lacks society / created_at / is_non_clinical'; END IF;
  -- notifications.sections: jsonb, nullable; the existing policies untouched (3: select / update / delete)
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='notifications'
                  AND column_name='sections' AND data_type='jsonb' AND is_nullable='YES')
    THEN RAISE EXCEPTION 'COLUMN FAIL: notifications.sections'; END IF;
  -- account deletion: the erase function deletes from both tables, and delete_my_account is unchanged + authenticated only
  IF pg_get_functiondef('public._erase_user_contributions(uuid)'::regprocedure) NOT LIKE '%DELETE FROM public.user_follows WHERE user_id = uid%'
     OR pg_get_functiondef('public._erase_user_contributions(uuid)'::regprocedure) NOT LIKE '%DELETE FROM public.saved_searches WHERE user_id = uid%'
     OR pg_get_functiondef('public._erase_user_contributions(uuid)'::regprocedure) NOT LIKE '%DELETE FROM public.cpd_entries WHERE user_id = uid%'
     OR pg_get_functiondef('public._erase_user_contributions(uuid)'::regprocedure) NOT LIKE '%DELETE FROM public.email_outbox WHERE user_id = uid%'
    THEN RAISE EXCEPTION 'ERASE FAIL: _erase_user_contributions lost a delete'; END IF;
  IF pg_get_functiondef('public.delete_my_account()'::regprocedure) NOT LIKE '%DELETE FROM auth.users WHERE id = uid%'
     OR NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid='auth.users'::regclass AND NOT tgisinternal
                     AND pg_get_triggerdef(oid) LIKE '%auth_users_before_delete%')
    THEN RAISE EXCEPTION 'ERASE FAIL: delete_my_account() no longer reaches the erase trigger'; END IF;
  IF has_function_privilege('anon','public.delete_my_account()','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.delete_my_account()','EXECUTE')
     OR has_function_privilege('authenticated','public._erase_user_contributions(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'GRANT FAIL: deletion function privileges'; END IF;
END $$;

-- ===== owner A: follows, saved searches, the 10-search limit, CHECKs, server-controlled columns =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  caught boolean; n int; v_code text; v_uid uuid; v_created timestamptz; v_alerted timestamptz;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;

  -- follow (user_id from the default; a planted created_at is replaced by now())
  INSERT INTO public.user_follows (society_code, created_at) VALUES ('ESMO', '2000-01-01');
  INSERT INTO public.user_follows (society_code) VALUES ('RCP');
  SELECT user_id, created_at INTO v_uid, v_created FROM public.user_follows WHERE society_code = 'ESMO';
  IF v_uid IS DISTINCT FROM a THEN RAISE EXCEPTION 'default FAIL: follow user_id is not auth.uid()'; END IF;
  IF v_created < now() - interval '1 minute' THEN RAISE EXCEPTION 'trigger FAIL: follow created_at taken from the client'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.user_follows (society_code) VALUES ('ESMO');
  EXCEPTION WHEN unique_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'PK FAIL: duplicate follow accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.user_follows (society_code) VALUES (repeat('x', 65));
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: 65-character society code accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.user_follows (society_code) VALUES (' ESMO');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: padded society code accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.user_follows (society_code) VALUES ('');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: empty society code accepted'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.user_follows SET society_code = 'BTS' WHERE society_code = 'RCP';
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'GRANT FAIL: owner could UPDATE a follow'; END IF;
  DELETE FROM public.user_follows WHERE society_code = 'RCP';
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 'unfollow FAIL: owner could not delete own follow'; END IF;

  -- saved searches: 10 accepted (planted dates replaced), the 11th refused with MC010
  FOR i IN 1..10 LOOP
    INSERT INTO public.saved_searches (name, query, created_at, last_alerted_at)
    VALUES ('DRYRUN search ' || i, 'specialty=oncology&q=dryrun' || i, '2000-01-01', '2000-01-01');
  END LOOP;
  SELECT user_id, created_at, last_alerted_at INTO v_uid, v_created, v_alerted FROM public.saved_searches WHERE name = 'DRYRUN search 1';
  IF v_uid IS DISTINCT FROM a THEN RAISE EXCEPTION 'default FAIL: saved search user_id is not auth.uid()'; END IF;
  IF v_created < now() - interval '1 minute' THEN RAISE EXCEPTION 'trigger FAIL: saved search created_at taken from the client'; END IF;
  IF v_alerted IS NOT NULL THEN RAISE EXCEPTION 'trigger FAIL: client set last_alerted_at on insert'; END IF;
  caught := FALSE; v_code := NULL;
  BEGIN INSERT INTO public.saved_searches (name, query) VALUES ('DRYRUN eleventh', 'specialty=cardiology');
  EXCEPTION WHEN OTHERS THEN caught := TRUE; v_code := SQLSTATE; END;
  IF NOT caught OR v_code IS DISTINCT FROM 'MC010' THEN RAISE EXCEPTION 'LIMIT FAIL: 11th saved search (caught %, code %)', caught, v_code; END IF;
  IF (SELECT count(*) FROM public.saved_searches) <> 10 THEN RAISE EXCEPTION 'LIMIT FAIL: count is not 10'; END IF;

  -- after a delete there is room again; a duplicate query is refused
  DELETE FROM public.saved_searches WHERE name = 'DRYRUN search 10';
  caught := FALSE;
  BEGIN INSERT INTO public.saved_searches (name, query) VALUES ('dup', 'specialty=oncology&q=dryrun1');
  EXCEPTION WHEN unique_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'UNIQUE FAIL: duplicate (user, query) accepted'; END IF;
  INSERT INTO public.saved_searches (name, query) VALUES ('DRYRUN search 10b', 'society=ESMO');

  -- CHECKs: name 1..80 (not blank), query 1..2000 printable ASCII, no leading '?'
  caught := FALSE;
  BEGIN UPDATE public.saved_searches SET name = repeat('n', 81) WHERE name = 'DRYRUN search 1';
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: 81-character name accepted'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.saved_searches SET name = '   ' WHERE name = 'DRYRUN search 1';
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: blank name accepted'; END IF;
  DELETE FROM public.saved_searches WHERE name = 'DRYRUN search 9';
  caught := FALSE;
  BEGIN INSERT INTO public.saved_searches (name, query) VALUES ('x', 'q=two words');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: query with a space accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.saved_searches (name, query) VALUES ('x', '?specialty=oncology');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: query with a leading ? accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.saved_searches (name, query) VALUES ('x', 'q=' || repeat('a', 1999));
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: 2001-character query accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.saved_searches (name, query) VALUES ('x', 'q=caf' || chr(233));
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: non-ASCII query accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.saved_searches (name, query) VALUES (repeat('n', 81), 'specialty=x');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: 81-character name accepted on insert'; END IF;

  -- rename works; the query, dates and owner cannot be changed by the client
  UPDATE public.saved_searches SET name = 'DRYRUN renamed' WHERE name = 'DRYRUN search 1';
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 'rename FAIL: owner could not rename own search'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.saved_searches SET query = 'specialty=cardiology' WHERE name = 'DRYRUN renamed';
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'GRANT FAIL: owner could change the query'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.saved_searches SET last_alerted_at = now() + interval '1 year' WHERE name = 'DRYRUN renamed';
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'GRANT FAIL: owner could change last_alerted_at'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.saved_searches SET created_at = '2000-01-01' WHERE name = 'DRYRUN renamed';
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'GRANT FAIL: owner could change created_at'; END IF;

  RESET ROLE;
  IF (SELECT count(*) FROM public.saved_searches WHERE user_id = a) <> 9 THEN RAISE EXCEPTION 'fixture FAIL: A should have 9 searches'; END IF;
  IF (SELECT count(*) FROM public.user_follows WHERE user_id = a) <> 1 THEN RAISE EXCEPTION 'fixture FAIL: A should follow 1 society'; END IF;
END $$;

-- ===== another user B cannot read, change, delete or plant A's rows; B's own limit is separate =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  b uuid := (SELECT id FROM t_u WHERE tag='b');
  caught boolean; n int;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', b::text, true);
  SET LOCAL ROLE authenticated;

  IF (SELECT count(*) FROM public.user_follows) <> 0 OR (SELECT count(*) FROM public.saved_searches) <> 0
    THEN RAISE EXCEPTION 'RLS FAIL: B sees A''s rows'; END IF;
  UPDATE public.saved_searches SET name = 'hijack' WHERE user_id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'RLS FAIL: B renamed % of A''s searches', n; END IF;
  DELETE FROM public.saved_searches WHERE user_id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'RLS FAIL: B deleted % of A''s searches', n; END IF;
  DELETE FROM public.user_follows WHERE user_id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'RLS FAIL: B deleted % of A''s follows', n; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.user_follows (user_id, society_code) VALUES (a, 'BTS');
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'RLS FAIL: B planted a follow for A'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.saved_searches (user_id, name, query) VALUES (a, 'planted', 'society=BTS');
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'RLS FAIL: B planted a saved search for A'; END IF;
  -- B may save the same query as A (the unique key is per user) and has a limit of their own
  INSERT INTO public.saved_searches (name, query) VALUES ('B copy', 'society=ESMO');
  INSERT INTO public.user_follows (society_code) VALUES ('ESMO');

  RESET ROLE;
  IF (SELECT count(*) FROM public.saved_searches WHERE user_id = a) <> 9 OR (SELECT count(*) FROM public.user_follows WHERE user_id = a) <> 1
    THEN RAISE EXCEPTION 'RLS FAIL: A''s rows changed while acting as B'; END IF;
END $$;

-- ===== anon: no access at all =====
DO $$
DECLARE caught boolean;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('role', 'anon')::text, true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  SET LOCAL ROLE anon;
  caught := FALSE;
  BEGIN PERFORM 1 FROM public.user_follows LIMIT 1;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'ANON FAIL: anon can read user_follows'; END IF;
  caught := FALSE;
  BEGIN PERFORM 1 FROM public.saved_searches LIMIT 1;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'ANON FAIL: anon can read saved_searches'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.user_follows (user_id, society_code) VALUES (gen_random_uuid(), 'X');
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'ANON FAIL: anon can insert a follow'; END IF;
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', '', true);
END $$;

-- ===== service role: the job's last_alerted_at write; notifications.sections CHECK =====
DO $$
DECLARE a uuid := (SELECT id FROM t_u WHERE tag='a'); caught boolean;
BEGIN
  UPDATE public.saved_searches SET last_alerted_at = now() WHERE user_id = a AND name = 'DRYRUN renamed';
  IF (SELECT last_alerted_at FROM public.saved_searches WHERE user_id = a AND name = 'DRYRUN renamed') IS NULL
    THEN RAISE EXCEPTION 'JOB FAIL: last_alerted_at not writable by the service path'; END IF;
  INSERT INTO public.notifications (user_id, type, title, body, conference_ids, sections)
  VALUES (a, 'new_in_specialty', '2 new events for you', 'DRYRUN', ARRAY[1, 2],
          '[{"kind":"society","label":"ESMO","key":["ESMO"],"count":1,"names":["x"]}]'::jsonb);
  caught := FALSE;
  BEGIN
    INSERT INTO public.notifications (user_id, type, title, sections) VALUES (a, 'new_in_specialty', 'x', '{"kind":"society"}'::jsonb);
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: non-array sections accepted'; END IF;
  caught := FALSE;
  BEGIN
    INSERT INTO public.notifications (user_id, type, title, sections)
    VALUES (a, 'new_in_specialty', 'x', (SELECT jsonb_agg(jsonb_build_object('kind', 'society', 'n', g)) FROM generate_series(1, 21) g));
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'CHECK FAIL: 21 sections accepted'; END IF;
END $$;

-- ===== account deletion: delete_my_account() (A) and a direct auth.users delete (B) remove both tables' rows =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  b uuid := (SELECT id FROM t_u WHERE tag='b');
  n_b_follows int; n_b_searches int;
BEGIN
  SELECT count(*) INTO n_b_follows FROM public.user_follows WHERE user_id = b;
  SELECT count(*) INTO n_b_searches FROM public.saved_searches WHERE user_id = b;
  IF n_b_follows = 0 OR n_b_searches = 0 THEN RAISE EXCEPTION 'fixture FAIL: B rows missing'; END IF;

  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  PERFORM public.delete_my_account();
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);

  IF EXISTS (SELECT 1 FROM public.user_follows WHERE user_id = a) THEN RAISE EXCEPTION 'DELETE FAIL: follows survived delete_my_account'; END IF;
  IF EXISTS (SELECT 1 FROM public.saved_searches WHERE user_id = a) THEN RAISE EXCEPTION 'DELETE FAIL: saved searches survived delete_my_account'; END IF;
  IF EXISTS (SELECT 1 FROM auth.users WHERE id = a) THEN RAISE EXCEPTION 'DELETE FAIL: account survived'; END IF;
  IF (SELECT count(*) FROM public.user_follows WHERE user_id = b) <> n_b_follows
     OR (SELECT count(*) FROM public.saved_searches WHERE user_id = b) <> n_b_searches
    THEN RAISE EXCEPTION 'DELETE FAIL: another user''s rows changed'; END IF;

  DELETE FROM auth.users WHERE id = b;
  IF EXISTS (SELECT 1 FROM public.user_follows WHERE user_id = b) OR EXISTS (SELECT 1 FROM public.saved_searches WHERE user_id = b)
    THEN RAISE EXCEPTION 'DELETE FAIL: direct auth.users delete left rows'; END IF;
END $$;

-- ===== the 200-follow guard fires (service path, user C) =====
DO $$
DECLARE c uuid := (SELECT id FROM t_u WHERE tag='c'); caught boolean; v_code text;
BEGIN
  INSERT INTO public.user_follows (user_id, society_code) SELECT c, 'DRYRUN' || g FROM generate_series(1, 200) g;
  caught := FALSE;
  BEGIN INSERT INTO public.user_follows (user_id, society_code) VALUES (c, 'DRYRUN201');
  EXCEPTION WHEN OTHERS THEN caught := TRUE; v_code := SQLSTATE; END;
  IF NOT caught OR v_code IS DISTINCT FROM 'MC011' THEN RAISE EXCEPTION 'LIMIT FAIL: 201st follow (caught %, code %)', caught, v_code; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;
