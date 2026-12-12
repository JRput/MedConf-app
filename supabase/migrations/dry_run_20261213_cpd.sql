-- GENERATED from 20261213000000_cpd_log_calendar_feed.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes (migration text below is byte-identical to the file).
-- Run as a role that can read every table and write auth.users (the applier / postgres).
-- Fixtures: THREE temporary auth users and throwaway conferences ('dryrun://d/...' source_url), pricing tiers and
-- saves inserted INSIDE this transaction and rolled back with it. No existing row is read for assertions or changed.
-- Covers: structure (RLS on, owner-only policies TO authenticated, FK actions, numeric(5,1), the profile column,
-- SECURITY DEFINER + search_path, grants), (a) D8 user B cannot read / change / delete / plant A's entries,
-- dismissals or feed token, (b) unique (user, event) with unlimited manual entries, (c) confirmed needs points, 1.5
-- stored exactly + every CHECK, (d) D10 feed = only A's saved non-archived events, exact output columns, no fee /
-- tier / currency / user / token key, earliest FUTURE early-bird date, unknown / NULL token -> 0 rows and no write,
-- last_used_at stamped once (not again within 5 minutes), reset kills the old token at once, 500-row cap keeps the
-- latest-dated events, (e) anon can EXECUTE the feed only (no table, no token function); NULL auth.uid() refused,
-- (g) D11 archive keeps the entry linked, delete keeps the snapshot with conference_id NULL, (f) D9
-- delete_my_account() and a direct auth.users delete remove entries, dismissals and the token.

BEGIN;

-- ============================================================
-- CPD log + subscribable calendar feed (UX Brief D, ticket D1, §1 "Data" and §2) -- 2026-12-13
--   1. public.cpd_entries: the user's CPD / attendance record. Snapshot fields (title, organiser, dates,
--      location, format, type, specialty) so an entry survives the event being archived or deleted;
--      conference_id is nullable (manual entries) and ON DELETE SET NULL. Owner-only RLS (select / insert /
--      update / delete, TO authenticated, user_id = auth.uid()). No anon privilege at all.
--      UNIQUE (user_id, conference_id): NULLs are distinct, so any number of manual entries.
--   2. public.cpd_prompt_dismissals: the "Did you attend? -- Dismiss" memory, one row per (user, event).
--      Owner-only RLS select / insert / delete. Gone with the event (ON DELETE CASCADE).
--   3. public.user_profiles.cpd_year_start_month smallint NOT NULL DEFAULT 4 (1..12): the appraisal-year start
--      month. The existing owner UPDATE policy ("Users can update own profile", auth.uid() = id) and the
--      table-level UPDATE grant already cover a new column -- no policy or grant change.
--   4. public.calendar_feed_tokens: one secret feed token per user. RLS on; the owner may SELECT their row
--      only; no client INSERT / UPDATE / DELETE privilege. Created / rotated ONLY through
--        public.calendar_feed_token()        -> uuid (creates the row on the first call, then returns it)
--        public.reset_calendar_feed_token()  -> uuid (new token; the old one stops working at once)
--      both SECURITY DEFINER, search_path public, pg_temp, auth.uid() (NULL -> 'Sign in required', 42501),
--      EXECUTE for authenticated only.
--   5. public.calendar_feed_events(p_token uuid): SECURITY DEFINER, VOLATILE (it stamps last_used_at),
--      EXECUTE for anon + authenticated. Returns at most 500 rows: the token owner's saved, non-archived
--      events with exactly the columns lib/ics.ts generateIcsFeed() reads (event VEVENT, abstract-deadline
--      VEVENT, early-bird end date). NO fee amount, tier label, currency, user id or token in the output.
--      Unknown / NULL token -> zero rows (the route answers 404). last_used_at is written at most once per
--      call and not more often than every 5 minutes; a read-only transaction skips the stamp, not the feed.
--   6. Account deletion: public._erase_user_contributions(uid) -- run by the BEFORE DELETE trigger on
--      auth.users that public.delete_my_account() fires (and by dashboard / GoTrue deletions) -- now deletes
--      the user's cpd_entries, cpd_prompt_dismissals and calendar_feed_tokens rows explicitly. The
--      auth.users FK ON DELETE CASCADE on all three tables removes the same rows a second way.
--      delete_my_account() itself is unchanged.
-- Existing tables other than user_profiles (new column only) and existing grants: untouched.
-- Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps). Rollback:
-- 20261213000000_cpd_log_calendar_feed_rollback.sql. Dry run: dry_run_20261213_cpd.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------
-- 1. cpd_entries
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.cpd_entries (
  id               uuid          PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id          uuid          NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  conference_id    integer       REFERENCES public.conferences(id) ON DELETE SET NULL,
  -- snapshot of the event when it was logged (or what the user typed for a manual entry)
  title            text          NOT NULL CONSTRAINT cpd_entries_title_check
                                   CHECK (char_length(btrim(title)) >= 1 AND char_length(title) <= 300),
  organiser        text          CONSTRAINT cpd_entries_organiser_check CHECK (organiser IS NULL OR char_length(organiser) <= 300),
  start_date       date          NOT NULL,
  end_date         date,
  location         text          CONSTRAINT cpd_entries_location_check CHECK (location IS NULL OR char_length(location) <= 300),
  format           text          CONSTRAINT cpd_entries_format_check CHECK (format IS NULL OR format IN ('in_person','online','hybrid')),
  event_type       text          CONSTRAINT cpd_entries_event_type_check
                                   CHECK (event_type IS NULL OR event_type IN ('conference','course','workshop','webinar','other')),
  specialty        text          CONSTRAINT cpd_entries_specialty_check CHECK (specialty IS NULL OR char_length(specialty) <= 100),
  -- points (halves allowed: certificates often say 1.5)
  cpd_points       numeric(5,1)  CONSTRAINT cpd_entries_cpd_points_check CHECK (cpd_points IS NULL OR cpd_points BETWEEN 0 AND 999.9),
  points_source    text          CONSTRAINT cpd_entries_points_source_check CHECK (points_source IS NULL OR points_source IN ('event','user')),
  points_status    text          NOT NULL CONSTRAINT cpd_entries_points_status_check CHECK (points_status IN ('confirmed','needs_input')),
  cpd_category     text          CONSTRAINT cpd_entries_cpd_category_check
                                   CHECK (cpd_category IS NULL OR cpd_category IN ('clinical','non_clinical','personal')),
  reflection       text          CONSTRAINT cpd_entries_reflection_check CHECK (reflection IS NULL OR char_length(reflection) <= 10000),
  certificate_note text          CONSTRAINT cpd_entries_certificate_note_check CHECK (certificate_note IS NULL OR char_length(certificate_note) <= 500),
  created_at       timestamptz   NOT NULL DEFAULT now(),
  updated_at       timestamptz   NOT NULL DEFAULT now(),
  CONSTRAINT cpd_entries_dates_check CHECK (end_date IS NULL OR end_date >= start_date),
  CONSTRAINT cpd_entries_confirmed_needs_points CHECK (points_status <> 'confirmed' OR cpd_points IS NOT NULL),
  -- One entry per (user, event). NULLs are distinct, so manual entries (conference_id NULL) are unlimited and
  -- an entry whose event was deleted (SET NULL) never collides. A plain constraint rather than a partial index
  -- so PostgREST / supabase-js on_conflict=user_id,conference_id can target it.
  CONSTRAINT cpd_entries_user_conference_key UNIQUE (user_id, conference_id)
);

CREATE INDEX IF NOT EXISTS idx_cpd_entries_user_start ON public.cpd_entries (user_id, start_date);
-- ON DELETE SET NULL from conferences scans by conference_id
CREATE INDEX IF NOT EXISTS idx_cpd_entries_conference ON public.cpd_entries (conference_id) WHERE conference_id IS NOT NULL;

-- updated_at on every update; created_at can never be rewritten by a client.
CREATE OR REPLACE FUNCTION public.cpd_entries_before_update()
RETURNS trigger LANGUAGE plpgsql SET search_path = public, pg_temp AS $$
BEGIN
  NEW.created_at := OLD.created_at;
  NEW.updated_at := now();
  RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_cpd_entries_before_update ON public.cpd_entries;
CREATE TRIGGER trg_cpd_entries_before_update
  BEFORE UPDATE ON public.cpd_entries
  FOR EACH ROW EXECUTE FUNCTION public.cpd_entries_before_update();

ALTER TABLE public.cpd_entries ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own cpd_entries" ON public.cpd_entries;
CREATE POLICY "Owner can select own cpd_entries" ON public.cpd_entries
  FOR SELECT TO authenticated USING (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can insert own cpd_entries" ON public.cpd_entries;
CREATE POLICY "Owner can insert own cpd_entries" ON public.cpd_entries
  FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can update own cpd_entries" ON public.cpd_entries;
CREATE POLICY "Owner can update own cpd_entries" ON public.cpd_entries
  FOR UPDATE TO authenticated USING (user_id = auth.uid()) WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can delete own cpd_entries" ON public.cpd_entries;
CREATE POLICY "Owner can delete own cpd_entries" ON public.cpd_entries
  FOR DELETE TO authenticated USING (user_id = auth.uid());

-- Supabase's default privileges hand new tables to anon too: take that away explicitly.
REVOKE ALL ON TABLE public.cpd_entries FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE public.cpd_entries TO authenticated;
GRANT ALL ON TABLE public.cpd_entries TO service_role;

-- ------------------------------------------------------------
-- 2. cpd_prompt_dismissals
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.cpd_prompt_dismissals (
  user_id        uuid        NOT NULL DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE CASCADE,
  conference_id  integer     NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  dismissed_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, conference_id)
);
CREATE INDEX IF NOT EXISTS idx_cpd_prompt_dismissals_conference ON public.cpd_prompt_dismissals (conference_id);

ALTER TABLE public.cpd_prompt_dismissals ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals;
CREATE POLICY "Owner can select own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals
  FOR SELECT TO authenticated USING (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can insert own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals;
CREATE POLICY "Owner can insert own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals
  FOR INSERT TO authenticated WITH CHECK (user_id = auth.uid());
DROP POLICY IF EXISTS "Owner can delete own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals;
CREATE POLICY "Owner can delete own cpd_prompt_dismissals" ON public.cpd_prompt_dismissals
  FOR DELETE TO authenticated USING (user_id = auth.uid());

REVOKE ALL ON TABLE public.cpd_prompt_dismissals FROM PUBLIC, anon, authenticated;
GRANT SELECT, INSERT, DELETE ON TABLE public.cpd_prompt_dismissals TO authenticated;
GRANT ALL ON TABLE public.cpd_prompt_dismissals TO service_role;

-- ------------------------------------------------------------
-- 3. user_profiles.cpd_year_start_month (default April)
-- ------------------------------------------------------------
-- Constant default: metadata-only add, existing rows read 4.
ALTER TABLE public.user_profiles
  ADD COLUMN IF NOT EXISTS cpd_year_start_month smallint NOT NULL DEFAULT 4
    CONSTRAINT user_profiles_cpd_year_start_month_check CHECK (cpd_year_start_month BETWEEN 1 AND 12);

-- ------------------------------------------------------------
-- 4. calendar_feed_tokens + the two token functions
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.calendar_feed_tokens (
  user_id       uuid        PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  token         uuid        NOT NULL DEFAULT gen_random_uuid() CONSTRAINT calendar_feed_tokens_token_key UNIQUE,
  created_at    timestamptz NOT NULL DEFAULT now(),   -- when the CURRENT token was issued (reset renews it)
  last_used_at  timestamptz
);

ALTER TABLE public.calendar_feed_tokens ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Owner can select own calendar_feed_tokens" ON public.calendar_feed_tokens;
CREATE POLICY "Owner can select own calendar_feed_tokens" ON public.calendar_feed_tokens
  FOR SELECT TO authenticated USING (user_id = auth.uid());
-- No INSERT / UPDATE / DELETE policy and no such privilege: writes go through the functions below.

REVOKE ALL ON TABLE public.calendar_feed_tokens FROM PUBLIC, anon, authenticated;
GRANT SELECT ON TABLE public.calendar_feed_tokens TO authenticated;
GRANT ALL ON TABLE public.calendar_feed_tokens TO service_role;

-- The caller's token; the row is created on the first call. Concurrent first calls are safe (ON CONFLICT).
CREATE OR REPLACE FUNCTION public.calendar_feed_token()
RETURNS uuid
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_uid   uuid := auth.uid();
  v_token uuid;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Sign in required' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.calendar_feed_tokens (user_id) VALUES (v_uid)
  ON CONFLICT (user_id) DO NOTHING;
  SELECT t.token INTO v_token FROM public.calendar_feed_tokens t WHERE t.user_id = v_uid;
  RETURN v_token;
END $$;

REVOKE ALL ON FUNCTION public.calendar_feed_token() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.calendar_feed_token() TO authenticated;

-- A new token for the caller (creates the row when there is none). The old token matches nothing from the
-- moment this commits, so the old feed URL starts answering 404.
CREATE OR REPLACE FUNCTION public.reset_calendar_feed_token()
RETURNS uuid
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_uid   uuid := auth.uid();
  v_token uuid;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Sign in required' USING ERRCODE = '42501';
  END IF;
  INSERT INTO public.calendar_feed_tokens AS t (user_id, token) VALUES (v_uid, gen_random_uuid())
  ON CONFLICT (user_id) DO UPDATE
    SET token = EXCLUDED.token, created_at = now(), last_used_at = NULL
  RETURNING t.token INTO v_token;
  RETURN v_token;
END $$;

REVOKE ALL ON FUNCTION public.reset_calendar_feed_token() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.reset_calendar_feed_token() TO authenticated;

-- ------------------------------------------------------------
-- 5. calendar_feed_events: the feed body for GET /api/calendar/<token>.ics
-- ------------------------------------------------------------
-- Column names match directory_events, so the route maps a row onto DirectoryEvent exactly as
-- directoryEventFromRow does for these fields:
--   id -> id (UIDs medconf-<id>@medconf / medconf-<id>-abstract@medconf; href = /conferences/<id>)
--   conference_name -> name; start_date -> startDate; end_date -> endDate; city -> city; region -> region;
--   event_format -> format (LOCATION falls back to 'Online'); abstract_deadline -> abstractDeadline;
--   next_early_bird_deadline -> nextEarlyBirdDeadline (date only: the earliest early_bird_deadline that is
--   today or later -- the same rule as directory_events / reminder_target; no amount, label or currency).
-- Rows: the owner's saved_conferences joined to conferences WHERE archived = FALSE (the directory_events
-- rule). Order: latest relevant date first, so a user with more than 500 saves keeps the upcoming ones.
CREATE OR REPLACE FUNCTION public.calendar_feed_events(p_token uuid)
RETURNS TABLE (
  id                       integer,
  conference_name          text,
  start_date               date,
  end_date                 date,
  city                     text,
  region                   text,
  event_format             text,
  abstract_deadline        date,
  next_early_bird_deadline date
)
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
#variable_conflict use_column
DECLARE
  v_user uuid;
  v_last timestamptz;
BEGIN
  IF p_token IS NULL THEN
    RETURN;
  END IF;

  SELECT t.user_id, t.last_used_at INTO v_user, v_last
    FROM public.calendar_feed_tokens t
   WHERE t.token = p_token;
  IF v_user IS NULL THEN
    RETURN;   -- unknown token: zero rows, nothing written
  END IF;

  -- At most one write per call, and none when the stamp is under 5 minutes old (feed readers poll).
  IF v_last IS NULL OR v_last < now() - interval '5 minutes' THEN
    BEGIN
      UPDATE public.calendar_feed_tokens t
         SET last_used_at = now()
       WHERE t.user_id = v_user
         AND t.token = p_token
         AND (t.last_used_at IS NULL OR t.last_used_at < now() - interval '5 minutes');
    EXCEPTION WHEN read_only_sql_transaction THEN
      NULL;   -- called through a read-only (GET) RPC: serve the feed, skip the stamp
    END;
  END IF;

  RETURN QUERY
  SELECT c.id,
         c.conference_name,
         c.start_date,
         c.end_date,
         c.city,
         c.region,
         c.event_format,
         c.abstract_deadline,
         eb.next_early_bird_deadline
    FROM public.saved_conferences sc
    JOIN public.conferences c ON c.id = sc.conference_id
    LEFT JOIN LATERAL (
      SELECT MIN(pt.early_bird_deadline) AS next_early_bird_deadline
        FROM public.pricing_tiers pt
       WHERE pt.conference_id = c.id AND pt.early_bird_deadline >= current_date
    ) eb ON true
   WHERE sc.user_id = v_user
     AND c.archived = FALSE
   ORDER BY GREATEST(c.start_date, c.end_date, c.abstract_deadline, eb.next_early_bird_deadline) DESC NULLS LAST,
            c.id DESC
   LIMIT 500;
END $$;

REVOKE ALL ON FUNCTION public.calendar_feed_events(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.calendar_feed_events(uuid) TO anon, authenticated;

-- ------------------------------------------------------------
-- 6. account deletion: the internal erase function also removes the CPD log, dismissals and feed token
-- ------------------------------------------------------------
-- Same text as 20261205000003_email.sql plus the three Brief D deletes. Runs from the BEFORE DELETE trigger on
-- auth.users, so delete_my_account() and dashboard / GoTrue deletions both reach it.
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

  -- Unpublished contributions go (their facts / tiers cascade).
  DELETE FROM public.community_contributions
   WHERE user_id = uid AND status NOT IN ('published', 'merged');

  -- Published / merged contributions stay, anonymised.
  UPDATE public.community_contributions
     SET user_id = NULL, note = NULL, evidence_url = NULL
   WHERE user_id = uid;
END $$;

REVOKE ALL ON FUNCTION public._erase_user_contributions(UUID) FROM PUBLIC, anon, authenticated;

-- ===== existing profiles: every row reads the default April =====
DO $$
DECLARE n int;
BEGIN
  SELECT count(*) INTO n FROM public.user_profiles WHERE cpd_year_start_month IS DISTINCT FROM 4;
  IF n <> 0 THEN RAISE EXCEPTION 'profile FAIL: % existing rows not on the April default', n; END IF;
END $$;

-- ===== fixtures: three temporary auth users and throwaway events inside this transaction =====
CREATE TEMP TABLE t_u (tag text PRIMARY KEY, id uuid);
INSERT INTO t_u VALUES ('a', gen_random_uuid()), ('b', gen_random_uuid()), ('c', gen_random_uuid());
INSERT INTO auth.users (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u;
INSERT INTO public.user_profiles (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u
ON CONFLICT (id) DO NOTHING;

CREATE TEMP TABLE t_ev (tag text PRIMARY KEY, id integer);
INSERT INTO public.conferences
  (conference_name, source_url, start_date, end_date, city, region, event_format, abstract_deadline, archived, event_type, cpd_points) VALUES
  ('DRYRUN D e1 future',   'dryrun://d/e1', current_date + 60, current_date + 62, 'Leeds', 'Yorkshire and the Humber', 'in_person', current_date + 20, false, 'conference', 6),
  ('DRYRUN D e2 archived', 'dryrun://d/e2', current_date + 40, current_date + 41, 'York',  NULL, 'in_person', NULL, true,  'conference', NULL),
  ('DRYRUN D e3 b only',   'dryrun://d/e3', current_date + 30, NULL,              'Hull',  NULL, 'hybrid',    NULL, false, 'conference', NULL),
  ('DRYRUN D e4 undated',  'dryrun://d/e4', NULL,              NULL,              NULL,    NULL, 'online',    NULL, false, 'workshop',   NULL),
  ('DRYRUN D e5 past',     'dryrun://d/e5', current_date - 10, current_date - 9,  'Bath',  NULL, 'in_person', NULL, false, 'course',     NULL),
  ('DRYRUN D eg deleted',  'dryrun://d/eg', current_date - 30, current_date - 29, 'Ely',   NULL, 'in_person', NULL, false, 'conference', 4);
INSERT INTO t_ev SELECT substr(source_url, 12), id FROM public.conferences WHERE source_url LIKE 'dryrun://d/%';
INSERT INTO public.pricing_tiers (conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline)
SELECT (SELECT id FROM t_ev WHERE tag='e1'), 'Early bird', 300, 'GBP', true, current_date + 5
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='e1'), 'Later early bird', 350, 'GBP', true, current_date + 30
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='e1'), 'Past early bird', 250, 'GBP', true, current_date - 3
UNION ALL SELECT (SELECT id FROM t_ev WHERE tag='e3'), 'Early bird', 99, 'EUR', true, current_date + 7;
INSERT INTO public.saved_conferences (user_id, conference_id)
SELECT (SELECT id FROM t_u WHERE tag='a'), id FROM t_ev WHERE tag IN ('e1','e2','e4','e5')
UNION ALL SELECT (SELECT id FROM t_u WHERE tag='b'), id FROM t_ev WHERE tag IN ('e1','e3');

-- ===== structure: RLS, policies, defaults, grants =====
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['cpd_entries','cpd_prompt_dismissals','calendar_feed_tokens'] LOOP
    IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid = ('public.' || t)::regclass) THEN RAISE EXCEPTION 'RLS FAIL: % RLS off', t; END IF;
    IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename=t AND roles <> '{authenticated}'::name[])
      THEN RAISE EXCEPTION 'RLS FAIL: % has a policy not limited to authenticated', t; END IF;
    IF EXISTS (SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename=t
                AND NOT (coalesce(qual, '') LIKE '%user_id = auth.uid()%' OR coalesce(with_check, '') LIKE '%user_id = auth.uid()%'))
      THEN RAISE EXCEPTION 'RLS FAIL: % has a policy that is not owner-only', t; END IF;
    IF has_table_privilege('anon', 'public.' || t, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
       OR has_table_privilege('public', 'public.' || t, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
      THEN RAISE EXCEPTION 'GRANT FAIL: anon / PUBLIC hold a privilege on %', t; END IF;
    IF (SELECT count(*) FROM information_schema.column_privileges WHERE table_schema='public' AND table_name=t AND grantee IN ('anon','PUBLIC')) <> 0
      THEN RAISE EXCEPTION 'GRANT FAIL: anon / PUBLIC hold a column privilege on %', t; END IF;
  END LOOP;
  IF (SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename='cpd_entries') <> 4
     OR (SELECT array_agg(cmd::text ORDER BY cmd::text) FROM pg_policies WHERE schemaname='public' AND tablename='cpd_entries') <> ARRAY['DELETE','INSERT','SELECT','UPDATE']
    THEN RAISE EXCEPTION 'RLS FAIL: cpd_entries policies'; END IF;
  IF (SELECT array_agg(cmd::text ORDER BY cmd::text) FROM pg_policies WHERE schemaname='public' AND tablename='cpd_prompt_dismissals') <> ARRAY['DELETE','INSERT','SELECT']
    THEN RAISE EXCEPTION 'RLS FAIL: cpd_prompt_dismissals policies'; END IF;
  IF (SELECT array_agg(cmd::text ORDER BY cmd::text) FROM pg_policies WHERE schemaname='public' AND tablename='calendar_feed_tokens') <> ARRAY['SELECT']
    THEN RAISE EXCEPTION 'RLS FAIL: calendar_feed_tokens policies'; END IF;
  IF NOT has_table_privilege('authenticated','public.cpd_entries','SELECT,INSERT,UPDATE,DELETE')
     OR NOT has_table_privilege('authenticated','public.cpd_prompt_dismissals','SELECT,INSERT,DELETE')
     OR has_table_privilege('authenticated','public.cpd_prompt_dismissals','UPDATE')
     OR NOT has_table_privilege('authenticated','public.calendar_feed_tokens','SELECT')
     OR has_table_privilege('authenticated','public.calendar_feed_tokens','INSERT')
     OR has_table_privilege('authenticated','public.calendar_feed_tokens','UPDATE')
     OR has_table_privilege('authenticated','public.calendar_feed_tokens','DELETE')
    THEN RAISE EXCEPTION 'GRANT FAIL: authenticated table privileges'; END IF;
  -- FK actions: auth.users CASCADE on all three; conferences SET NULL on entries, CASCADE on dismissals
  IF (SELECT confdeltype FROM pg_constraint WHERE conrelid='public.cpd_entries'::regclass AND contype='f' AND confrelid='auth.users'::regclass) <> 'c'
     OR (SELECT confdeltype FROM pg_constraint WHERE conrelid='public.cpd_entries'::regclass AND contype='f' AND confrelid='public.conferences'::regclass) <> 'n'
     OR (SELECT confdeltype FROM pg_constraint WHERE conrelid='public.cpd_prompt_dismissals'::regclass AND contype='f' AND confrelid='auth.users'::regclass) <> 'c'
     OR (SELECT confdeltype FROM pg_constraint WHERE conrelid='public.cpd_prompt_dismissals'::regclass AND contype='f' AND confrelid='public.conferences'::regclass) <> 'c'
     OR (SELECT confdeltype FROM pg_constraint WHERE conrelid='public.calendar_feed_tokens'::regclass AND contype='f' AND confrelid='auth.users'::regclass) <> 'c'
    THEN RAISE EXCEPTION 'FK FAIL: delete actions'; END IF;
  IF (SELECT format_type(atttypid, atttypmod) FROM pg_attribute WHERE attrelid='public.cpd_entries'::regclass AND attname='cpd_points') <> 'numeric(5,1)'
    THEN RAISE EXCEPTION 'TYPE FAIL: cpd_points is not numeric(5,1)'; END IF;
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='user_profiles'
                  AND column_name='cpd_year_start_month' AND data_type='smallint' AND is_nullable='NO' AND column_default='4')
    THEN RAISE EXCEPTION 'profile FAIL: cpd_year_start_month column'; END IF;
  -- functions: definer, fixed search_path, grants
  IF NOT (SELECT bool_and(prosecdef AND proconfig::text LIKE '%search_path=public, pg_temp%') FROM pg_proc
           WHERE oid IN ('public.calendar_feed_token()'::regprocedure, 'public.reset_calendar_feed_token()'::regprocedure,
                         'public.calendar_feed_events(uuid)'::regprocedure))
    THEN RAISE EXCEPTION 'FUNC FAIL: not SECURITY DEFINER with search_path public, pg_temp'; END IF;
  IF (SELECT provolatile FROM pg_proc WHERE oid='public.calendar_feed_events(uuid)'::regprocedure) <> 'v'
    THEN RAISE EXCEPTION 'FUNC FAIL: calendar_feed_events not VOLATILE'; END IF;
  IF has_function_privilege('anon','public.calendar_feed_token()','EXECUTE') OR has_function_privilege('public','public.calendar_feed_token()','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.calendar_feed_token()','EXECUTE')
     OR has_function_privilege('anon','public.reset_calendar_feed_token()','EXECUTE') OR has_function_privilege('public','public.reset_calendar_feed_token()','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.reset_calendar_feed_token()','EXECUTE')
     OR NOT has_function_privilege('anon','public.calendar_feed_events(uuid)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.calendar_feed_events(uuid)','EXECUTE')
     OR has_function_privilege('public','public.calendar_feed_events(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'GRANT FAIL: function privileges'; END IF;
  -- the feed's output columns, exactly; nothing price-, user- or token-shaped
  IF (SELECT array_agg(n ORDER BY i) FROM pg_proc p, unnest(p.proargnames, p.proargmodes) WITH ORDINALITY AS u(n, m, i)
       WHERE p.oid='public.calendar_feed_events(uuid)'::regprocedure AND m = 't')
     <> ARRAY['id','conference_name','start_date','end_date','city','region','event_format','abstract_deadline','next_early_bird_deadline']
    THEN RAISE EXCEPTION 'FEED FAIL: output columns differ from the contract'; END IF;
  IF (SELECT prosrc FROM pg_proc WHERE oid='public.calendar_feed_events(uuid)'::regprocedure) ~* '(price_gbp|tier_label|currency|is_early_bird|email)'
    THEN RAISE EXCEPTION 'FEED FAIL: function body reads a fee / tier / currency / email column'; END IF;
  -- the internal deletion function names the three tables and is still granted to nobody
  IF (SELECT NOT (prosecdef AND prosrc LIKE '%cpd_entries%' AND prosrc LIKE '%cpd_prompt_dismissals%' AND prosrc LIKE '%calendar_feed_tokens%'
                  AND prosrc LIKE '%email_outbox%' AND prosrc LIKE '%pg_advisory_xact_lock%' AND prosrc LIKE '%medconf.account_deletion%')
        FROM pg_proc WHERE oid='public._erase_user_contributions(uuid)'::regprocedure)
    THEN RAISE EXCEPTION 'deletion FAIL: erase function text'; END IF;
  IF has_function_privilege('anon','public._erase_user_contributions(uuid)','EXECUTE')
     OR has_function_privilege('authenticated','public._erase_user_contributions(uuid)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.delete_my_account()','EXECUTE')
     OR has_function_privilege('anon','public.delete_my_account()','EXECUTE')
    THEN RAISE EXCEPTION 'GRANT FAIL: deletion functions'; END IF;
END $$;

-- ===== user A: entries, defaults, constraints (b, c) =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  e5 integer := (SELECT id FROM t_ev WHERE tag='e5');
  e2 integer := (SELECT id FROM t_ev WHERE tag='e2');
  caught boolean; n int; v_pts numeric; v_uid uuid; v_created timestamptz;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;

  -- logged from the event (no points on the event -> needs_input); user_id comes from the default
  INSERT INTO public.cpd_entries (conference_id, title, start_date, end_date, location, format, event_type, specialty, points_status)
  VALUES (e5, 'DRYRUN D e5 past', current_date - 10, current_date - 9, 'Bath', 'in_person', 'course', 'Cardiology', 'needs_input');
  SELECT user_id INTO v_uid FROM public.cpd_entries WHERE conference_id = e5;
  IF v_uid IS DISTINCT FROM a THEN RAISE EXCEPTION 'default FAIL: user_id default is not auth.uid()'; END IF;

  -- (c) halves accepted, stored exactly
  INSERT INTO public.cpd_entries (title, start_date, cpd_points, points_source, points_status, cpd_category, reflection, certificate_note)
  VALUES ('DRYRUN D manual 1', current_date - 40, 1.5, 'user', 'confirmed', 'clinical', 'Learned a lot.', 'CERT-1');
  SELECT cpd_points INTO v_pts FROM public.cpd_entries WHERE title = 'DRYRUN D manual 1';
  IF v_pts IS DISTINCT FROM 1.5 THEN RAISE EXCEPTION 'points FAIL: 1.5 stored as %', v_pts; END IF;

  -- (b) a second manual entry (conference_id NULL) is fine; a second entry for the same event is not
  INSERT INTO public.cpd_entries (title, start_date, points_status) VALUES ('DRYRUN D manual 2', current_date - 50, 'needs_input');
  caught := FALSE;
  BEGIN
    INSERT INTO public.cpd_entries (conference_id, title, start_date, points_status) VALUES (e5, 'dup', current_date - 10, 'needs_input');
  EXCEPTION WHEN unique_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'unique FAIL: second entry for the same (user, event) accepted'; END IF;

  -- (c) confirmed without points refused; other CHECKs
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, points_status) VALUES ('x', current_date, 'confirmed');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: confirmed without points accepted'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.cpd_entries SET points_status = 'confirmed' WHERE title = 'DRYRUN D manual 2';
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: update to confirmed without points accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, cpd_points, points_status) VALUES ('x', current_date, 1000, 'confirmed');
  EXCEPTION WHEN check_violation OR numeric_value_out_of_range THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: 1000 points accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, cpd_points, points_status) VALUES ('x', current_date, -1, 'confirmed');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: negative points accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, points_status) VALUES ('   ', current_date, 'needs_input');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: blank title accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, points_status) VALUES (repeat('t', 301), current_date, 'needs_input');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: 301-char title accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, end_date, points_status) VALUES ('x', current_date, current_date - 1, 'needs_input');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: end before start accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, format, points_status) VALUES ('x', current_date, 'virtual', 'needs_input');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: bad format accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, points_status) VALUES ('x', current_date, 'maybe');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: bad points_status accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, points_status, reflection) VALUES ('x', current_date, 'needs_input', repeat('r', 10001));
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: 10001-char reflection accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (title, start_date, points_status, certificate_note) VALUES ('x', current_date, 'needs_input', repeat('c', 501));
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'check FAIL: 501-char certificate note accepted'; END IF;

  -- needs_input -> confirmed once points are filled; created_at cannot be rewritten
  SELECT created_at INTO v_created FROM public.cpd_entries WHERE title = 'DRYRUN D manual 2';
  UPDATE public.cpd_entries SET cpd_points = 3, points_source = 'user', points_status = 'confirmed', created_at = '2000-01-01'
   WHERE title = 'DRYRUN D manual 2';
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 'update FAIL: owner could not update own entry'; END IF;
  IF (SELECT created_at FROM public.cpd_entries WHERE title = 'DRYRUN D manual 2') IS DISTINCT FROM v_created
    THEN RAISE EXCEPTION 'trigger FAIL: created_at rewritten'; END IF;

  -- dismissal (user_id from the default) and the appraisal month
  INSERT INTO public.cpd_prompt_dismissals (conference_id) VALUES (e2);
  IF (SELECT user_id FROM public.cpd_prompt_dismissals WHERE conference_id = e2) IS DISTINCT FROM a
    THEN RAISE EXCEPTION 'default FAIL: dismissal user_id'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_prompt_dismissals (conference_id) VALUES (e2);
  EXCEPTION WHEN unique_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'dismissal FAIL: duplicate accepted'; END IF;
  UPDATE public.user_profiles SET cpd_year_start_month = 9 WHERE id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 1 THEN RAISE EXCEPTION 'profile FAIL: owner could not set cpd_year_start_month'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.user_profiles SET cpd_year_start_month = 13 WHERE id = a;
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'profile FAIL: month 13 accepted'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.user_profiles SET cpd_year_start_month = 0 WHERE id = a;
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'profile FAIL: month 0 accepted'; END IF;

  -- the feed token: created on first call, stable on the second
  PERFORM public.calendar_feed_token();
  IF public.calendar_feed_token() IS DISTINCT FROM (SELECT token FROM public.calendar_feed_tokens WHERE user_id = a)
    THEN RAISE EXCEPTION 'token FAIL: second call returned a different token'; END IF;
  IF (SELECT count(*) FROM public.calendar_feed_tokens) <> 1 THEN RAISE EXCEPTION 'token FAIL: owner sees other rows'; END IF;
  -- the owner cannot write the token table directly
  caught := FALSE;
  BEGIN UPDATE public.calendar_feed_tokens SET token = gen_random_uuid() WHERE user_id = a;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'token FAIL: owner could UPDATE the token table directly'; END IF;

  RESET ROLE;
  IF (SELECT count(*) FROM public.cpd_entries WHERE user_id = a) <> 3 THEN RAISE EXCEPTION 'fixture FAIL: A should have 3 entries'; END IF;
  IF (SELECT cpd_year_start_month FROM public.user_profiles WHERE id = a) <> 9 THEN RAISE EXCEPTION 'profile FAIL: month not stored'; END IF;
END $$;

-- ===== (a) user B cannot read, change or delete A's rows (D8) =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  b uuid := (SELECT id FROM t_u WHERE tag='b');
  e5 integer := (SELECT id FROM t_ev WHERE tag='e5');
  e2 integer := (SELECT id FROM t_ev WHERE tag='e2');
  snap_before text; snap_after text; tok_a uuid; tok_b uuid; caught boolean; n int;
BEGIN
  SELECT md5(string_agg(to_jsonb(e)::text, ',' ORDER BY e.id)) INTO snap_before FROM public.cpd_entries e WHERE e.user_id = a;
  SELECT token INTO tok_a FROM public.calendar_feed_tokens WHERE user_id = a;

  PERFORM set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', b::text, true);
  SET LOCAL ROLE authenticated;

  -- B may log the same event for themselves
  INSERT INTO public.cpd_entries (conference_id, title, start_date, points_status) VALUES (e5, 'DRYRUN D e5 by B', current_date - 10, 'needs_input');

  SELECT count(*) INTO n FROM public.cpd_entries WHERE user_id = a;
  IF n <> 0 THEN RAISE EXCEPTION 'D8 FAIL: B sees % of A''s cpd_entries', n; END IF;
  IF (SELECT count(*) FROM public.cpd_entries) <> 1 THEN RAISE EXCEPTION 'D8 FAIL: B sees rows that are not B''s'; END IF;
  UPDATE public.cpd_entries SET reflection = 'hijack' WHERE user_id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'D8 FAIL: B updated % of A''s entries', n; END IF;
  DELETE FROM public.cpd_entries WHERE user_id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'D8 FAIL: B deleted % of A''s entries', n; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_entries (user_id, title, start_date, points_status) VALUES (a, 'planted', current_date, 'needs_input');
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'D8 FAIL: B inserted an entry owned by A'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.cpd_entries SET user_id = a WHERE user_id = b;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'D8 FAIL: B moved an entry to A (user_id change on update)'; END IF;

  SELECT count(*) INTO n FROM public.cpd_prompt_dismissals WHERE user_id = a;
  IF n <> 0 THEN RAISE EXCEPTION 'D8 FAIL: B sees A''s dismissals'; END IF;
  DELETE FROM public.cpd_prompt_dismissals WHERE user_id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'D8 FAIL: B deleted A''s dismissals'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.cpd_prompt_dismissals (user_id, conference_id) VALUES (a, e5);
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'D8 FAIL: B inserted a dismissal owned by A'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.cpd_prompt_dismissals SET dismissed_at = now() WHERE user_id = a;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'D8 FAIL: dismissals are updatable'; END IF;

  SELECT count(*) INTO n FROM public.calendar_feed_tokens WHERE user_id = a;
  IF n <> 0 THEN RAISE EXCEPTION 'D8 FAIL: B sees A''s feed token'; END IF;
  caught := FALSE;
  BEGIN UPDATE public.calendar_feed_tokens SET last_used_at = now() WHERE user_id = a;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'D8 FAIL: B could UPDATE calendar_feed_tokens'; END IF;
  caught := FALSE;
  BEGIN DELETE FROM public.calendar_feed_tokens WHERE user_id = a;
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'D8 FAIL: B could DELETE calendar_feed_tokens'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.calendar_feed_tokens (user_id) VALUES (b);
  EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'D8 FAIL: B could INSERT into calendar_feed_tokens'; END IF;
  UPDATE public.user_profiles SET cpd_year_start_month = 1 WHERE id = a;
  GET DIAGNOSTICS n = ROW_COUNT;
  IF n <> 0 THEN RAISE EXCEPTION 'D8 FAIL: B changed A''s appraisal month'; END IF;

  -- B's own token, via the function, is a different one; resetting B's leaves A's alone
  tok_b := public.calendar_feed_token();
  IF tok_b IS NULL OR tok_b = tok_a THEN RAISE EXCEPTION 'D8 FAIL: B''s token missing or equal to A''s'; END IF;
  PERFORM public.reset_calendar_feed_token();
  RESET ROLE;

  SELECT md5(string_agg(to_jsonb(e)::text, ',' ORDER BY e.id)) INTO snap_after FROM public.cpd_entries e WHERE e.user_id = a;
  IF snap_before IS DISTINCT FROM snap_after THEN RAISE EXCEPTION 'D8 FAIL: A''s entries changed while acting as B'; END IF;
  IF (SELECT token FROM public.calendar_feed_tokens WHERE user_id = a) IS DISTINCT FROM tok_a THEN RAISE EXCEPTION 'D8 FAIL: A''s token changed'; END IF;
  IF NOT EXISTS (SELECT 1 FROM public.cpd_prompt_dismissals WHERE user_id = a AND conference_id = e2) THEN RAISE EXCEPTION 'D8 FAIL: A''s dismissal gone'; END IF;
  IF (SELECT cpd_year_start_month FROM public.user_profiles WHERE id = a) <> 9 THEN RAISE EXCEPTION 'D8 FAIL: A''s month changed'; END IF;
END $$;

-- ===== (e) anon: EXECUTE on the feed only; no table, no token function =====
DO $$
DECLARE t text; caught boolean; tok uuid;
BEGIN
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  FOREACH t IN ARRAY ARRAY['cpd_entries','cpd_prompt_dismissals','calendar_feed_tokens'] LOOP
    caught := FALSE;
    SET LOCAL ROLE anon;
    BEGIN EXECUTE format('SELECT 1 FROM public.%I LIMIT 1', t); EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
    RESET ROLE;
    IF NOT caught THEN RAISE EXCEPTION 'anon FAIL: could SELECT %', t; END IF;
  END LOOP;
  caught := FALSE;
  SET LOCAL ROLE anon;
  BEGIN tok := public.calendar_feed_token(); EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'anon FAIL: could EXECUTE calendar_feed_token()'; END IF;
  caught := FALSE;
  SET LOCAL ROLE anon;
  BEGIN tok := public.reset_calendar_feed_token(); EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'anon FAIL: could EXECUTE reset_calendar_feed_token()'; END IF;
  -- signed-in role without a user id: refused with the sign-in message
  caught := FALSE;
  SET LOCAL ROLE authenticated;
  BEGIN tok := public.calendar_feed_token(); EXCEPTION WHEN OTHERS THEN caught := SQLERRM LIKE '%Sign in required%'; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'token FAIL: NULL auth.uid() not refused'; END IF;
  caught := FALSE;
  SET LOCAL ROLE authenticated;
  BEGIN tok := public.reset_calendar_feed_token(); EXCEPTION WHEN OTHERS THEN caught := SQLERRM LIKE '%Sign in required%'; END;
  RESET ROLE;
  IF NOT caught THEN RAISE EXCEPTION 'token FAIL: reset with NULL auth.uid() not refused'; END IF;
END $$;

-- ===== (d) the feed: only A's saved, non-archived events; early bird date only; unknown token; reset (D10) =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  e1 integer := (SELECT id FROM t_ev WHERE tag='e1');
  e4 integer := (SELECT id FROM t_ev WHERE tag='e4');
  e5 integer := (SELECT id FROM t_ev WHERE tag='e5');
  tok uuid; tok2 uuid; ids integer[]; r record; n int; x1 text; x2 text; others_before text; others_after text;
BEGIN
  SELECT token INTO tok FROM public.calendar_feed_tokens WHERE user_id = a;
  IF (SELECT last_used_at FROM public.calendar_feed_tokens WHERE user_id = a) IS NOT NULL THEN RAISE EXCEPTION 'feed FAIL: last_used_at set before use'; END IF;

  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  SET LOCAL ROLE anon;
  SELECT array_agg(f.id ORDER BY f.id) INTO ids FROM public.calendar_feed_events(tok) f;
  RESET ROLE;
  IF ids IS DISTINCT FROM (SELECT array_agg(x ORDER BY x) FROM unnest(ARRAY[e1, e4, e5]) x)
    THEN RAISE EXCEPTION 'D10 FAIL: feed ids % (expected A''s saved non-archived e1, e4, e5)', ids; END IF;
  IF (SELECT last_used_at FROM public.calendar_feed_tokens WHERE user_id = a) IS NULL THEN RAISE EXCEPTION 'feed FAIL: last_used_at not stamped'; END IF;

  -- e1's row: the values the ICS needs, and the earliest FUTURE early-bird date (not the past one, no amount)
  SELECT * INTO r FROM public.calendar_feed_events(tok) f WHERE f.id = e1;
  IF r.conference_name <> 'DRYRUN D e1 future' OR r.start_date <> current_date + 60 OR r.end_date <> current_date + 62
     OR r.city <> 'Leeds' OR r.region <> 'Yorkshire and the Humber' OR r.event_format <> 'in_person'
     OR r.abstract_deadline <> current_date + 20 OR r.next_early_bird_deadline IS DISTINCT FROM current_date + 5
    THEN RAISE EXCEPTION 'D10 FAIL: e1 row wrong: %', row_to_json(r); END IF;
  IF EXISTS (SELECT 1 FROM json_object_keys(row_to_json(r)) k WHERE k ~* '(price|fee|tier|currency|amount|label|user|email|token)')
    THEN RAISE EXCEPTION 'D10 FAIL: a forbidden key in the row: %', row_to_json(r); END IF;
  IF (SELECT f.next_early_bird_deadline FROM public.calendar_feed_events(tok) f WHERE f.id = e5) IS NOT NULL
    THEN RAISE EXCEPTION 'D10 FAIL: e5 got an early-bird date'; END IF;
  -- undated, deadline-less e4 sorts last
  IF (SELECT f.id FROM public.calendar_feed_events(tok) f OFFSET 2 LIMIT 1) <> e4 THEN RAISE EXCEPTION 'feed FAIL: undated event not last'; END IF;

  -- second call inside 5 minutes: no write (ctid changes on every UPDATE, even inside one transaction)
  SELECT ctid::text INTO x1 FROM public.calendar_feed_tokens WHERE user_id = a;
  PERFORM 1 FROM public.calendar_feed_events(tok);
  SELECT ctid::text INTO x2 FROM public.calendar_feed_tokens WHERE user_id = a;
  IF x1 <> x2 THEN RAISE EXCEPTION 'feed FAIL: last_used_at rewritten within 5 minutes'; END IF;

  -- unknown and NULL tokens: zero rows, nothing written
  SELECT md5(string_agg(ctid::text || user_id::text || token::text || coalesce(last_used_at::text, '-'), ',' ORDER BY user_id)) INTO others_before FROM public.calendar_feed_tokens;
  SET LOCAL ROLE anon;
  SELECT count(*) INTO n FROM public.calendar_feed_events(gen_random_uuid());
  RESET ROLE;
  IF n <> 0 THEN RAISE EXCEPTION 'D10 FAIL: unknown token returned % rows', n; END IF;
  SET LOCAL ROLE anon;
  SELECT count(*) INTO n FROM public.calendar_feed_events(NULL);
  RESET ROLE;
  IF n <> 0 THEN RAISE EXCEPTION 'D10 FAIL: NULL token returned % rows', n; END IF;
  SELECT md5(string_agg(ctid::text || user_id::text || token::text || coalesce(last_used_at::text, '-'), ',' ORDER BY user_id)) INTO others_after FROM public.calendar_feed_tokens;
  IF others_before IS DISTINCT FROM others_after THEN RAISE EXCEPTION 'D10 FAIL: an unknown-token call wrote a row'; END IF;

  -- reset: old token dead at once, new one live, calendar_feed_token() returns the new one, stamp cleared
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  tok2 := public.reset_calendar_feed_token();
  IF tok2 IS NULL OR tok2 = tok THEN RAISE EXCEPTION 'D10 FAIL: reset returned the old token'; END IF;
  IF public.calendar_feed_token() IS DISTINCT FROM tok2 THEN RAISE EXCEPTION 'D10 FAIL: calendar_feed_token() after reset is not the new token'; END IF;
  RESET ROLE;
  IF (SELECT last_used_at FROM public.calendar_feed_tokens WHERE user_id = a) IS NOT NULL THEN RAISE EXCEPTION 'D10 FAIL: reset kept last_used_at'; END IF;
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);
  SET LOCAL ROLE anon;
  SELECT count(*) INTO n FROM public.calendar_feed_events(tok);
  RESET ROLE;
  IF n <> 0 THEN RAISE EXCEPTION 'D10 FAIL: old token still returns % rows after reset', n; END IF;
  SET LOCAL ROLE anon;
  SELECT count(*) INTO n FROM public.calendar_feed_events(tok2);
  RESET ROLE;
  IF n <> 3 THEN RAISE EXCEPTION 'D10 FAIL: new token returns % rows (expected 3)', n; END IF;
END $$;

-- ===== the feed is capped at 500 rows and keeps the latest-dated events =====
DO $$
DECLARE c uuid := (SELECT id FROM t_u WHERE tag='c'); tok uuid; n int; d date;
BEGIN
  INSERT INTO public.conferences (conference_name, source_url, start_date, archived, event_type)
  SELECT 'DRYRUN D bulk ' || g, 'dryrun://d/bulk-' || g, current_date + g, false, 'conference' FROM generate_series(1, 505) g;
  INSERT INTO public.saved_conferences (user_id, conference_id)
  SELECT c, id FROM public.conferences WHERE source_url LIKE 'dryrun://d/bulk-%';
  INSERT INTO public.calendar_feed_tokens (user_id) VALUES (c) RETURNING token INTO tok;
  SELECT count(*), min(f.start_date) INTO n, d FROM public.calendar_feed_events(tok) f;
  IF n <> 500 THEN RAISE EXCEPTION 'cap FAIL: % rows (expected 500)', n; END IF;
  IF d <> current_date + 6 THEN RAISE EXCEPTION 'cap FAIL: kept the wrong 500 (earliest start %)', d; END IF;
END $$;

-- ===== (g) archived / deleted event keeps the CPD entry, link removed on delete (D11) =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  eg integer := (SELECT id FROM t_ev WHERE tag='eg');
  r record; n int;
BEGIN
  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  INSERT INTO public.cpd_entries (conference_id, title, organiser, start_date, end_date, location, format, event_type, specialty,
                                  cpd_points, points_source, points_status, reflection)
  VALUES (eg, 'DRYRUN D eg snapshot', 'Dry Run Society', current_date - 30, current_date - 29, 'Ely', 'in_person', 'conference', 'Cardiology',
          4, 'event', 'confirmed', 'kept');
  INSERT INTO public.cpd_prompt_dismissals (conference_id) VALUES (eg);
  RESET ROLE;

  UPDATE public.conferences SET archived = true WHERE id = eg;
  SET LOCAL ROLE authenticated;
  SELECT * INTO r FROM public.cpd_entries WHERE title = 'DRYRUN D eg snapshot';
  RESET ROLE;
  IF r.id IS NULL OR r.conference_id IS DISTINCT FROM eg THEN RAISE EXCEPTION 'D11 FAIL: entry lost or unlinked by archiving'; END IF;

  DELETE FROM public.conferences WHERE id = eg;
  SET LOCAL ROLE authenticated;
  SELECT * INTO r FROM public.cpd_entries WHERE title = 'DRYRUN D eg snapshot';
  RESET ROLE;
  IF r.id IS NULL THEN RAISE EXCEPTION 'D11 FAIL: entry deleted with its event'; END IF;
  IF r.conference_id IS NOT NULL THEN RAISE EXCEPTION 'D11 FAIL: link not removed'; END IF;
  IF r.organiser <> 'Dry Run Society' OR r.start_date <> current_date - 30 OR r.location <> 'Ely' OR r.specialty <> 'Cardiology'
     OR r.cpd_points <> 4 OR r.points_status <> 'confirmed' OR r.reflection <> 'kept'
    THEN RAISE EXCEPTION 'D11 FAIL: snapshot changed: %', row_to_json(r); END IF;
  SELECT count(*) INTO n FROM public.cpd_prompt_dismissals WHERE conference_id = eg;
  IF n <> 0 THEN RAISE EXCEPTION 'D11 FAIL: dismissal for a deleted event survived'; END IF;
END $$;

-- ===== (f) account deletion removes the CPD log, dismissals and feed token (D9) =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  b uuid := (SELECT id FROM t_u WHERE tag='b');
  n_b_entries int; n_b_tokens int;
BEGIN
  IF (SELECT count(*) FROM public.cpd_entries WHERE user_id = a) = 0
     OR (SELECT count(*) FROM public.cpd_prompt_dismissals WHERE user_id = a) = 0
     OR (SELECT count(*) FROM public.calendar_feed_tokens WHERE user_id = a) = 0
    THEN RAISE EXCEPTION 'D9 FAIL: fixture rows for A missing'; END IF;
  SELECT count(*) INTO n_b_entries FROM public.cpd_entries WHERE user_id = b;
  SELECT count(*) INTO n_b_tokens FROM public.calendar_feed_tokens WHERE user_id = b;

  PERFORM set_config('request.jwt.claims', json_build_object('sub', a, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', a::text, true);
  SET LOCAL ROLE authenticated;
  PERFORM public.delete_my_account();
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);

  IF EXISTS (SELECT 1 FROM public.cpd_entries WHERE user_id = a) THEN RAISE EXCEPTION 'D9 FAIL: cpd_entries survived delete_my_account'; END IF;
  IF EXISTS (SELECT 1 FROM public.cpd_prompt_dismissals WHERE user_id = a) THEN RAISE EXCEPTION 'D9 FAIL: dismissals survived delete_my_account'; END IF;
  IF EXISTS (SELECT 1 FROM public.calendar_feed_tokens WHERE user_id = a) THEN RAISE EXCEPTION 'D9 FAIL: feed token survived delete_my_account'; END IF;
  IF EXISTS (SELECT 1 FROM auth.users WHERE id = a) OR EXISTS (SELECT 1 FROM public.user_profiles WHERE id = a)
    THEN RAISE EXCEPTION 'D9 FAIL: account rows survived'; END IF;
  IF (SELECT count(*) FROM public.cpd_entries WHERE user_id = b) <> n_b_entries
     OR (SELECT count(*) FROM public.calendar_feed_tokens WHERE user_id = b) <> n_b_tokens
    THEN RAISE EXCEPTION 'D9 FAIL: another user''s rows changed'; END IF;

  -- the other deletion path (dashboard / GoTrue: DELETE FROM auth.users) removes them too
  DELETE FROM auth.users WHERE id = b;
  IF EXISTS (SELECT 1 FROM public.cpd_entries WHERE user_id = b) OR EXISTS (SELECT 1 FROM public.calendar_feed_tokens WHERE user_id = b)
    THEN RAISE EXCEPTION 'D9 FAIL: direct auth.users delete left rows'; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;
