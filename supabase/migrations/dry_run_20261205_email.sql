-- GENERATED from 20261205000003_email.sql + behaviour asserts. Rolled-back dry run: nothing persists.
-- Regenerate rather than hand-edit if the migration changes.
-- Run as a role that can read every table and write auth.users (the applier / postgres).
-- Test users: TEMPORARY rows inserted into auth.users INSIDE this transaction (rolled back with it).
-- No real row is read or changed. Covers: defaults + token (distinct, not null, unique), email_unsubscribe
-- (digest / reminders / all, idempotent without a write, unknown token, bad kind, NULLs, as anon and as
-- authenticated), outbox privileges (anon / authenticated cannot SELECT or INSERT), unique key, check
-- constraints, account deletion (delete_my_account and a direct auth.users delete) removing outbox rows, grants.

BEGIN;

-- ===== 20261205000003_email.sql =====
-- ============================================================
-- Email data layer (UX Brief C, section 2 and 5) -- 2026-12-05
--   1. notification_preferences: email_digest / email_reminders (default false, opt-in),
--      email_token uuid (UNIQUE, NOT NULL, the unsubscribe secret), digest_last_sent_at
--   2. public.email_outbox: queue + audit of every email the senders build. NO recipient address is
--      stored (resolved from auth.users at send time). Service-role only: RLS on, no policies,
--      all table privileges revoked from PUBLIC / anon / authenticated.
--   3. public.email_unsubscribe(p_token uuid, p_kind text) RETURNS text ('ok' | 'invalid'),
--      SECURITY DEFINER, fixed search_path, kind in digest | reminders | all, idempotent,
--      EXECUTE for anon + authenticated (the website calls it with the anon key). Returns text only.
--   4. public._erase_user_contributions(uid) (account deletion, internal) also deletes the user's
--      email_outbox rows explicitly (ON DELETE CASCADE covers the same rows).
-- Access: anon gets exactly one new thing, EXECUTE on email_unsubscribe. No service key on Vercel.
-- Layout choices: kind / mode / status are CHECK-constrained text (as the contract says), kind and
-- period_key are NOT NULL because they are part of the idempotency key.
-- No BEGIN/COMMIT (the applier wraps). Rollback: 20261205000003_rollback.sql.
-- Checks: 20261205000003_checks.txt.
-- ============================================================

SET LOCAL lock_timeout = '10s';

-- ------------------------------------------------------------
-- 1. preferences
-- ------------------------------------------------------------
-- A volatile default (gen_random_uuid) is evaluated per row, so every existing row gets its own token.
ALTER TABLE public.notification_preferences
  ADD COLUMN IF NOT EXISTS email_digest         boolean     NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS email_reminders      boolean     NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS email_token          uuid        NOT NULL DEFAULT gen_random_uuid(),
  ADD COLUMN IF NOT EXISTS digest_last_sent_at  timestamptz;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint
                 WHERE conname = 'notification_preferences_email_token_key'
                   AND conrelid = 'public.notification_preferences'::regclass) THEN
    ALTER TABLE public.notification_preferences
      ADD CONSTRAINT notification_preferences_email_token_key UNIQUE (email_token);
  END IF;
END $$;

-- ------------------------------------------------------------
-- 2. email_outbox (service-role only)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.email_outbox (
  id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id             uuid        NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  kind                text        NOT NULL CHECK (kind IN ('digest','reminder')),
  period_key          text        NOT NULL,   -- ISO week for digests, reminder id for reminders
  subject             text        NOT NULL,
  payload             jsonb       NOT NULL,   -- {html, text, unsubscribe_url}; never an address
  status              text        NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','sent','failed','skipped')),
  mode                text        NOT NULL CHECK (mode IN ('test','live')),
  attempts            integer     NOT NULL DEFAULT 0,
  provider_message_id text,
  error               text,
  created_at          timestamptz DEFAULT now(),
  sent_at             timestamptz,
  UNIQUE (user_id, kind, period_key)
);

ALTER TABLE public.email_outbox ENABLE ROW LEVEL SECURITY;   -- and no policy: clients see nothing
REVOKE ALL ON TABLE public.email_outbox FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.email_outbox TO service_role;

-- ------------------------------------------------------------
-- 3. email_unsubscribe
-- ------------------------------------------------------------
-- Returns 'ok' when the token exists and the kind is valid (also when nothing needed changing),
-- 'invalid' otherwise. Never returns row data. A row is written only when a switch is still on.
CREATE OR REPLACE FUNCTION public.email_unsubscribe(p_token uuid, p_kind text)
RETURNS text
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_id       uuid;
  v_digest   boolean;
  v_reminders boolean;
BEGIN
  IF p_token IS NULL OR p_kind IS NULL OR p_kind NOT IN ('digest', 'reminders', 'all') THEN
    RETURN 'invalid';
  END IF;

  SELECT np.id, np.email_digest, np.email_reminders
    INTO v_id, v_digest, v_reminders
    FROM public.notification_preferences np
   WHERE np.email_token = p_token;
  IF v_id IS NULL THEN
    RETURN 'invalid';
  END IF;

  IF (p_kind IN ('digest', 'all') AND v_digest) OR (p_kind IN ('reminders', 'all') AND v_reminders) THEN
    UPDATE public.notification_preferences
       SET email_digest    = CASE WHEN p_kind IN ('digest', 'all')    THEN false ELSE email_digest END,
           email_reminders = CASE WHEN p_kind IN ('reminders', 'all') THEN false ELSE email_reminders END
     WHERE id = v_id;
  END IF;
  RETURN 'ok';
END $$;

REVOKE ALL ON FUNCTION public.email_unsubscribe(uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.email_unsubscribe(uuid, text) TO anon, authenticated;

-- ------------------------------------------------------------
-- 4. account deletion: the internal erase function also removes the outbox rows
-- ------------------------------------------------------------
-- Same text as 20261101000000_account_deletion.sql plus the email_outbox DELETE. Runs from the BEFORE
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

  -- Unpublished contributions go (their facts / tiers cascade).
  DELETE FROM public.community_contributions
   WHERE user_id = uid AND status NOT IN ('published', 'merged');

  -- Published / merged contributions stay, anonymised.
  UPDATE public.community_contributions
     SET user_id = NULL, note = NULL, evidence_url = NULL
   WHERE user_id = uid;
END $$;

REVOKE ALL ON FUNCTION public._erase_user_contributions(UUID) FROM PUBLIC, anon, authenticated;

-- ===== existing rows: opted out, every token present and distinct =====
DO $$
DECLARE n int; n_all int;
BEGIN
  SELECT count(*) INTO n FROM public.notification_preferences WHERE email_digest OR email_reminders;
  IF n <> 0 THEN RAISE EXCEPTION 'C-sql FAIL: % existing rows opted in by the migration', n; END IF;
  SELECT count(*) INTO n_all FROM public.notification_preferences;
  SELECT count(DISTINCT email_token) INTO n FROM public.notification_preferences WHERE email_token IS NOT NULL;
  IF n <> n_all THEN RAISE EXCEPTION 'C-sql FAIL: existing rows lack distinct tokens (% of %)', n, n_all; END IF;
END $$;

-- ===== fixtures: two temporary auth users inside this transaction =====
CREATE TEMP TABLE t_u (tag text PRIMARY KEY, id uuid);
INSERT INTO t_u VALUES ('a', gen_random_uuid()), ('b', gen_random_uuid());
INSERT INTO auth.users (id, email) SELECT id, 'dryrun-' || id || '@example.invalid' FROM t_u;
INSERT INTO public.notification_preferences (id) SELECT id FROM t_u ON CONFLICT (id) DO NOTHING;

-- ===== defaults and token =====
DO $$
DECLARE r record; a uuid := (SELECT id FROM t_u WHERE tag='a'); b uuid := (SELECT id FROM t_u WHERE tag='b'); caught boolean := FALSE;
BEGIN
  SELECT * INTO r FROM public.notification_preferences WHERE id = a;
  IF r.email_digest IS NOT FALSE OR r.email_reminders IS NOT FALSE THEN RAISE EXCEPTION 'defaults FAIL: digest/reminders not false'; END IF;
  IF r.email_token IS NULL OR r.digest_last_sent_at IS NOT NULL THEN RAISE EXCEPTION 'defaults FAIL: token missing or digest_last_sent_at set'; END IF;
  IF r.email_token = (SELECT email_token FROM public.notification_preferences WHERE id = b) THEN RAISE EXCEPTION 'defaults FAIL: tokens not distinct'; END IF;
  BEGIN
    UPDATE public.notification_preferences SET email_token = r.email_token WHERE id = b;
  EXCEPTION WHEN unique_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'defaults FAIL: duplicate token accepted'; END IF;
  caught := FALSE;
  BEGIN
    UPDATE public.notification_preferences SET email_token = NULL WHERE id = b;
  EXCEPTION WHEN not_null_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'defaults FAIL: NULL token accepted'; END IF;
END $$;

-- ===== email_unsubscribe behaviour =====
DO $$
DECLARE
  a uuid := (SELECT id FROM t_u WHERE tag='a');
  b uuid := (SELECT id FROM t_u WHERE tag='b');
  tok uuid; res text; r record; x1 text; x2 text; others_before text; others_after text;
BEGIN
  SELECT email_token INTO tok FROM public.notification_preferences WHERE id = a;

  -- 'digest' flips only email_digest
  UPDATE public.notification_preferences SET email_digest = true, email_reminders = true WHERE id = a;
  res := public.email_unsubscribe(tok, 'digest');
  SELECT * INTO r FROM public.notification_preferences WHERE id = a;
  IF res <> 'ok' OR r.email_digest OR NOT r.email_reminders THEN RAISE EXCEPTION 'unsub FAIL digest: % % %', res, r.email_digest, r.email_reminders; END IF;

  -- 'reminders' flips only email_reminders
  UPDATE public.notification_preferences SET email_digest = true, email_reminders = true WHERE id = a;
  res := public.email_unsubscribe(tok, 'reminders');
  SELECT * INTO r FROM public.notification_preferences WHERE id = a;
  IF res <> 'ok' OR NOT r.email_digest OR r.email_reminders THEN RAISE EXCEPTION 'unsub FAIL reminders: % % %', res, r.email_digest, r.email_reminders; END IF;

  -- 'all' flips both
  UPDATE public.notification_preferences SET email_digest = true, email_reminders = true WHERE id = a;
  res := public.email_unsubscribe(tok, 'all');
  SELECT * INTO r FROM public.notification_preferences WHERE id = a;
  IF res <> 'ok' OR r.email_digest OR r.email_reminders THEN RAISE EXCEPTION 'unsub FAIL all: % % %', res, r.email_digest, r.email_reminders; END IF;

  -- only the token's row changes: user b stays as it was
  UPDATE public.notification_preferences SET email_digest = true, email_reminders = true WHERE id IN (a, b);
  SELECT md5(string_agg(id::text || email_digest::text || email_reminders::text, ',' ORDER BY id)) INTO others_before
    FROM public.notification_preferences WHERE id <> a;
  res := public.email_unsubscribe(tok, 'all');
  SELECT md5(string_agg(id::text || email_digest::text || email_reminders::text, ',' ORDER BY id)) INTO others_after
    FROM public.notification_preferences WHERE id <> a;
  IF others_before IS DISTINCT FROM others_after THEN RAISE EXCEPTION 'unsub FAIL: another user''s row changed'; END IF;

  -- second call is idempotent: 'ok' and the row is not written again (xmin unchanged)
  SELECT xmin::text INTO x1 FROM public.notification_preferences WHERE id = a;
  res := public.email_unsubscribe(tok, 'all');
  SELECT xmin::text INTO x2 FROM public.notification_preferences WHERE id = a;
  SELECT * INTO r FROM public.notification_preferences WHERE id = a;
  IF res <> 'ok' OR x1 <> x2 OR r.email_digest OR r.email_reminders THEN RAISE EXCEPTION 'unsub FAIL idempotent: % % %', res, x1, x2; END IF;
  res := public.email_unsubscribe(tok, 'digest');
  IF res <> 'ok' THEN RAISE EXCEPTION 'unsub FAIL idempotent digest: %', res; END IF;

  -- unknown token -> invalid, nothing changes
  UPDATE public.notification_preferences SET email_digest = true, email_reminders = true WHERE id = a;
  SELECT md5(string_agg(id::text || email_digest::text || email_reminders::text || email_token::text, ',' ORDER BY id)) INTO others_before
    FROM public.notification_preferences;
  res := public.email_unsubscribe(gen_random_uuid(), 'all');
  SELECT md5(string_agg(id::text || email_digest::text || email_reminders::text || email_token::text, ',' ORDER BY id)) INTO others_after
    FROM public.notification_preferences;
  IF res <> 'invalid' OR others_before IS DISTINCT FROM others_after THEN RAISE EXCEPTION 'unsub FAIL unknown token: % (changed=%)', res, others_before IS DISTINCT FROM others_after; END IF;

  -- invalid kinds / NULLs -> invalid, nothing changes
  IF public.email_unsubscribe(tok, 'weekly') <> 'invalid' THEN RAISE EXCEPTION 'unsub FAIL: bad kind accepted'; END IF;
  IF public.email_unsubscribe(tok, '') <> 'invalid' THEN RAISE EXCEPTION 'unsub FAIL: empty kind accepted'; END IF;
  IF public.email_unsubscribe(tok, 'DIGEST') <> 'invalid' THEN RAISE EXCEPTION 'unsub FAIL: upper-case kind accepted'; END IF;
  IF public.email_unsubscribe(tok, NULL) <> 'invalid' THEN RAISE EXCEPTION 'unsub FAIL: NULL kind accepted'; END IF;
  IF public.email_unsubscribe(NULL, 'all') <> 'invalid' THEN RAISE EXCEPTION 'unsub FAIL: NULL token accepted'; END IF;
  SELECT * INTO r FROM public.notification_preferences WHERE id = a;
  IF NOT r.email_digest OR NOT r.email_reminders THEN RAISE EXCEPTION 'unsub FAIL: an invalid call changed the row'; END IF;
  IF pg_typeof(public.email_unsubscribe(tok, 'bogus')) <> 'text'::regtype THEN RAISE EXCEPTION 'unsub FAIL: not text'; END IF;
END $$;

-- ===== the function works AS anon and AS authenticated (no jwt needed) =====
DO $$
DECLARE a uuid := (SELECT id FROM t_u WHERE tag='a'); tok uuid; res text; r record;
BEGIN
  SELECT email_token INTO tok FROM public.notification_preferences WHERE id = a;
  UPDATE public.notification_preferences SET email_digest = true, email_reminders = true WHERE id = a;

  SET LOCAL ROLE anon;
  res := public.email_unsubscribe(tok, 'digest');
  RESET ROLE;
  SELECT * INTO r FROM public.notification_preferences WHERE id = a;
  IF res <> 'ok' OR r.email_digest OR NOT r.email_reminders THEN RAISE EXCEPTION 'anon FAIL: % % %', res, r.email_digest, r.email_reminders; END IF;

  SET LOCAL ROLE anon;
  res := public.email_unsubscribe(gen_random_uuid(), 'all');
  RESET ROLE;
  IF res <> 'invalid' THEN RAISE EXCEPTION 'anon FAIL: unknown token returned %', res; END IF;

  SET LOCAL ROLE authenticated;
  res := public.email_unsubscribe(tok, 'reminders');
  RESET ROLE;
  SELECT * INTO r FROM public.notification_preferences WHERE id = a;
  IF res <> 'ok' OR r.email_reminders THEN RAISE EXCEPTION 'authenticated FAIL: % %', res, r.email_reminders; END IF;
END $$;

-- ===== anon / authenticated cannot touch the outbox or the preference tokens =====
DO $$
DECLARE a uuid := (SELECT id FROM t_u WHERE tag='a'); who text; caught boolean; n int;
BEGIN
  FOREACH who IN ARRAY ARRAY['anon', 'authenticated'] LOOP
    caught := FALSE;
    EXECUTE format('SET LOCAL ROLE %I', who);
    BEGIN PERFORM 1 FROM public.email_outbox; EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
    RESET ROLE;
    IF NOT caught THEN RAISE EXCEPTION 'outbox FAIL: % could SELECT', who; END IF;

    caught := FALSE;
    EXECUTE format('SET LOCAL ROLE %I', who);
    BEGIN
      INSERT INTO public.email_outbox (user_id, kind, period_key, subject, payload, mode) VALUES (a, 'digest', 'x', 's', '{}', 'test');
    EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
    RESET ROLE;
    IF NOT caught THEN RAISE EXCEPTION 'outbox FAIL: % could INSERT', who; END IF;
  END LOOP;
  -- anon has no read on preferences either (token not enumerable)
  caught := FALSE; n := 0;
  SET LOCAL ROLE anon;
  BEGIN SELECT count(email_token) INTO n FROM public.notification_preferences; EXCEPTION WHEN insufficient_privilege THEN caught := TRUE; END;
  RESET ROLE;
  IF NOT caught AND n <> 0 THEN RAISE EXCEPTION 'prefs FAIL: anon can see % notification_preferences rows (tokens enumerable)', n; END IF;
  SELECT count(*) INTO n FROM public.email_outbox WHERE user_id = a;
  IF n <> 0 THEN RAISE EXCEPTION 'outbox FAIL: a client write got through'; END IF;
END $$;

-- ===== unique key =====
DO $$
DECLARE a uuid := (SELECT id FROM t_u WHERE tag='a'); caught boolean := FALSE; n int;
BEGIN
  INSERT INTO public.email_outbox (user_id, kind, period_key, subject, payload, mode) VALUES (a, 'digest', '2026-W50', 's', '{"html":"x"}', 'test');
  -- defaults
  SELECT count(*) INTO n FROM public.email_outbox WHERE user_id = a AND status = 'queued' AND attempts = 0 AND created_at IS NOT NULL AND sent_at IS NULL;
  IF n <> 1 THEN RAISE EXCEPTION 'outbox FAIL: defaults'; END IF;
  BEGIN
    INSERT INTO public.email_outbox (user_id, kind, period_key, subject, payload, mode) VALUES (a, 'digest', '2026-W50', 's2', '{}', 'live');
  EXCEPTION WHEN unique_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'outbox FAIL: duplicate (user, kind, period_key) accepted'; END IF;
  -- same period, different kind / different period are fine
  INSERT INTO public.email_outbox (user_id, kind, period_key, subject, payload, mode) VALUES (a, 'reminder', '2026-W50', 's', '{}', 'test');
  INSERT INTO public.email_outbox (user_id, kind, period_key, subject, payload, mode) VALUES (a, 'digest', '2026-W51', 's', '{}', 'test');
  -- check constraints
  caught := FALSE;
  BEGIN INSERT INTO public.email_outbox (user_id, kind, period_key, subject, payload, mode) VALUES (a, 'newsletter', 'k', 's', '{}', 'test');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'outbox FAIL: bad kind accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.email_outbox (user_id, kind, period_key, subject, payload, mode) VALUES (a, 'digest', 'k2', 's', '{}', 'off');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'outbox FAIL: bad mode accepted'; END IF;
  caught := FALSE;
  BEGIN INSERT INTO public.email_outbox (user_id, kind, period_key, subject, payload, mode, status) VALUES (a, 'digest', 'k3', 's', '{}', 'test', 'done');
  EXCEPTION WHEN check_violation THEN caught := TRUE; END;
  IF NOT caught THEN RAISE EXCEPTION 'outbox FAIL: bad status accepted'; END IF;
END $$;

-- ===== account deletion removes the outbox rows (through delete_my_account) =====
DO $$
DECLARE a uuid := (SELECT id FROM t_u WHERE tag='a'); b uuid := (SELECT id FROM t_u WHERE tag='b'); n int; n_a_before int; n_a_after int;
BEGIN
  INSERT INTO public.email_outbox (user_id, kind, period_key, subject, payload, mode) VALUES
    (b, 'digest', '2026-W50', 's', '{}', 'test'), (b, 'reminder', 'r1', 's', '{}', 'test'), (b, 'reminder', 'r2', 's', '{}', 'live');
  SELECT count(*) INTO n_a_before FROM public.email_outbox WHERE user_id = a;
  IF (SELECT count(*) FROM public.email_outbox WHERE user_id = b) <> 3 THEN RAISE EXCEPTION 'delete FAIL: fixture rows missing'; END IF;

  PERFORM set_config('request.jwt.claims', json_build_object('sub', b, 'role', 'authenticated')::text, true);
  PERFORM set_config('request.jwt.claim.sub', b::text, true);
  SET LOCAL ROLE authenticated;
  PERFORM public.delete_my_account();
  RESET ROLE;
  PERFORM set_config('request.jwt.claims', '', true);
  PERFORM set_config('request.jwt.claim.sub', '', true);

  SELECT count(*) INTO n FROM public.email_outbox WHERE user_id = b;
  IF n <> 0 THEN RAISE EXCEPTION 'delete FAIL: % outbox rows survived delete_my_account', n; END IF;
  IF EXISTS (SELECT 1 FROM public.notification_preferences WHERE id = b) OR EXISTS (SELECT 1 FROM auth.users WHERE id = b)
    THEN RAISE EXCEPTION 'delete FAIL: account rows survived'; END IF;
  SELECT count(*) INTO n_a_after FROM public.email_outbox WHERE user_id = a;
  IF n_a_after <> n_a_before THEN RAISE EXCEPTION 'delete FAIL: another user''s outbox rows changed'; END IF;

  -- the other deletion path (dashboard / GoTrue: DELETE FROM auth.users) removes them too
  DELETE FROM auth.users WHERE id = a;
  IF EXISTS (SELECT 1 FROM public.email_outbox WHERE user_id = a) THEN RAISE EXCEPTION 'delete FAIL: direct auth.users delete left outbox rows'; END IF;
END $$;

-- ===== grants / structure =====
DO $$
BEGIN
  IF NOT has_function_privilege('anon','public.email_unsubscribe(uuid,text)','EXECUTE')
     OR NOT has_function_privilege('authenticated','public.email_unsubscribe(uuid,text)','EXECUTE')
     OR has_function_privilege('public','public.email_unsubscribe(uuid,text)','EXECUTE')
    THEN RAISE EXCEPTION 'GRANT FAIL: email_unsubscribe'; END IF;
  IF has_function_privilege('anon','public._erase_user_contributions(uuid)','EXECUTE')
     OR has_function_privilege('authenticated','public._erase_user_contributions(uuid)','EXECUTE')
    THEN RAISE EXCEPTION 'GRANT FAIL: internal erase function exposed'; END IF;
  IF (SELECT count(*) FROM pg_policies WHERE schemaname='public' AND tablename='email_outbox') <> 0
    THEN RAISE EXCEPTION 'RLS FAIL: outbox has a policy'; END IF;
  IF NOT (SELECT relrowsecurity FROM pg_class WHERE oid = 'public.email_outbox'::regclass)
    THEN RAISE EXCEPTION 'RLS FAIL: outbox RLS off'; END IF;
  IF (SELECT prosrc FROM pg_proc WHERE oid='public._erase_user_contributions(uuid)'::regprocedure) NOT LIKE '%email_outbox%'
    THEN RAISE EXCEPTION 'deletion FAIL: erase function does not mention email_outbox'; END IF;
END $$;

SELECT 'DRY RUN OK' AS result;
ROLLBACK;
