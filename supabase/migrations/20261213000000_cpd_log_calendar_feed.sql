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
