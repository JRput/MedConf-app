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
