-- GENERATED dry run of 20261206000002 (rolled back): the migration text + behaviour asserts + the rollback text + asserts.
-- Nothing persists. Failed assertions RAISE EXCEPTION (run with psql -v ON_ERROR_STOP=1; exit code non-zero on failure).
-- Run as a role that can read every table (the applier / postgres). Synthetic rows only (dry-run.invalid addresses).
-- Proves: the three columns exist; moderate_contribution still publishes a community contribution, with conferences.description
-- NULL and the submitted text in event_page_text.source_text (source_text_from 'community', outcome 'not_read' on a new row);
-- a republish leaves the description NULL and an existing page row's outcome / main_text untouched; an empty description creates
-- no row; grants / SECURITY DEFINER / search_path are unchanged; the rollback restores the old behaviour and drops the columns.
BEGIN;

CREATE TEMP TABLE _before AS SELECT
  (SELECT count(*) FROM public.event_page_text) AS n_ept,
  (SELECT proacl::text FROM pg_proc WHERE oid = 'public.moderate_contribution(uuid,text,text,jsonb)'::regprocedure) AS acl,
  (SELECT prosecdef FROM pg_proc WHERE oid = 'public.moderate_contribution(uuid,text,text,jsonb)'::regprocedure) AS secdef,
  (SELECT proconfig::text FROM pg_proc WHERE oid = 'public.moderate_contribution(uuid,text,text,jsonb)'::regprocedure) AS cfg,
  md5((SELECT prosrc FROM pg_proc WHERE oid = 'public.moderate_contribution(uuid,text,text,jsonb)'::regprocedure)) AS m_old;

-- ===== MIGRATION =====
-- 20261206000002: source text for the description writer + the community publish path stops writing conferences.description
-- (TICKET_DESCRIPTIONS owner update 3, item 2: only the description writer publishes a description). Additive columns on
-- event_page_text (source_text = what an extractor / the community path / a tool found, INPUT only; source_text_from =
-- 'extractor' | 'community' | ...; source_text_at) and moderate_contribution() redefined from 20261018000007 with the
-- description writes removed (approve of a new_event: insert AND republish no longer set conferences.description; the
-- submitted text is upserted into event_page_text.source_text, source_text_from 'community', outcome 'not_read' on a new row,
-- an existing row's outcome / main_text / decision untouched). Signature, SECURITY DEFINER, search_path and grants unchanged
-- (CREATE OR REPLACE keeps them: authenticated + service_role, admin / privileged caller only, from 20261018000002).
-- The community_facts 'description' overlay (add_info / merge) is a separate table and is not changed here.
-- Idempotent. Rollback: 20261206000002_rollback.sql.
SET LOCAL lock_timeout = '10s';

ALTER TABLE public.event_page_text ADD COLUMN IF NOT EXISTS source_text      text;
ALTER TABLE public.event_page_text ADD COLUMN IF NOT EXISTS source_text_from text;
ALTER TABLE public.event_page_text ADD COLUMN IF NOT EXISTS source_text_at   timestamptz;

CREATE OR REPLACE FUNCTION public.moderate_contribution(
  p_id UUID,
  p_action TEXT,
  p_note TEXT DEFAULT NULL,
  p_final JSONB DEFAULT NULL
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  c community_contributions%ROWTYPE;
  final JSONB;
  src_url TEXT;
  existing_id INTEGER;
  existing_archived BOOLEAN;
  existing_source INTEGER;
  new_conf_id INTEGER;
  target_id INTEGER;
  n_title TEXT;
  n_body TEXT;
  new_status TEXT;
BEGIN
  IF NOT (public.is_admin() OR public.is_privileged_caller()) THEN
    RAISE EXCEPTION 'admin only' USING ERRCODE = '42501';
  END IF;

  SELECT * INTO c FROM community_contributions WHERE id = p_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'contribution % not found', p_id;
  END IF;

  -- The enrichment job marks a submission 'skipped' when its URL failed the
  -- private-address / scheme check. Such an item can never be approved or
  -- merged, whatever the UI sends.
  IF p_action IN ('approve', 'merge') THEN
    -- Fail closed: the organiser URL must have passed the enrichment job's
    -- address check ('fetched', 'blocked' and 'failed' all happen after that
    -- check; 'skipped' means it failed; 'waiting' means not yet checked).
    IF c.enrichment_status = 'skipped' THEN
      RAISE EXCEPTION 'This submission''s URL was rejected as unsafe and cannot be published' USING ERRCODE = '22023';
    END IF;
    IF c.enrichment_status = 'waiting' AND COALESCE((p_final ->> 'approve_unchecked')::boolean, FALSE) IS NOT TRUE THEN
      RAISE EXCEPTION 'This submission''s URL has not been safety-checked yet (next check within 6 hours). Approve anyway requires an explicit override.' USING ERRCODE = '22023';
    END IF;
    -- The address check must have actually run: the enrichment job pre-marks a
    -- row 'failed' before fetching, so status alone is not proof.
    IF COALESCE((p_final ->> 'approve_unchecked')::boolean, FALSE) IS NOT TRUE
       AND NOT (c.enrichment IS NOT NULL AND c.enrichment ? '_submitted_url' AND c.enrichment ->> '_submitted_url' IS NOT NULL) THEN
      RAISE EXCEPTION 'This submission has no completed safety check yet. Approve anyway requires an explicit override.' USING ERRCODE = '22023';
    END IF;
    -- Bind the approval to the URL that was actually checked: if the moderator
    -- (or a resubmit) changed the organiser URL, it must be re-checked or
    -- explicitly overridden.
    IF c.enrichment ? '_checked_url'
       AND COALESCE(p_final ->> 'organiser_url', c.payload ->> 'organiser_url') IS DISTINCT FROM c.enrichment ->> '_checked_url'
       AND COALESCE(p_final ->> 'organiser_url', c.payload ->> 'organiser_url') IS DISTINCT FROM c.enrichment ->> '_submitted_url'
       AND COALESCE((p_final ->> 'approve_unchecked')::boolean, FALSE) IS NOT TRUE THEN
      RAISE EXCEPTION 'The organiser URL differs from the one that was safety-checked. Approve anyway requires an explicit override.' USING ERRCODE = '22023';
    END IF;
  END IF;

  IF p_action = 'approve' THEN
    IF c.status NOT IN ('pending', 'needs_info') THEN
      RAISE EXCEPTION 'only pending items can be approved (status is %)', c.status;
    END IF;
    final := COALESCE(p_final, c.payload) - 'approve_unchecked';
    IF (final ->> 'organiser_url') IS NOT NULL AND c.enrichment -> '_rejected_urls' ? (final ->> 'organiser_url') THEN
      RAISE EXCEPTION 'The organiser URL was rejected by the safety check and cannot be published' USING ERRCODE = '22023';
    END IF;
    final := public.community_strip_rejected(final, c.enrichment -> '_rejected_urls');
    PERFORM public.community_validate_payload(final);

    IF c.kind = 'new_event' THEN
      src_url := COALESCE(NULLIF(final ->> 'organiser_url', ''), 'community:' || p_id::text);
      SELECT id, archived, source_id INTO existing_id, existing_archived, existing_source
        FROM conferences WHERE source_url = src_url;
      IF existing_id IS NOT NULL AND NOT (existing_archived IS TRUE AND existing_source = 1000) THEN
        RETURN jsonb_build_object('ok', FALSE, 'code', 'duplicate', 'conference_id', existing_id, 'status', c.status);
      END IF;

      IF existing_id IS NOT NULL THEN
        -- republish: a hidden (archived) community event for the same organiser URL
        UPDATE conferences SET
             conference_name = final ->> 'conference_name',
             specialty = NULLIF(final ->> 'specialty', ''),
             event_type = COALESCE(NULLIF(final ->> 'event_type', ''), 'conference'),
             event_format = NULLIF(final ->> 'event_format', ''),
             is_flagship = COALESCE((final ->> 'is_flagship')::boolean, FALSE),
             start_date = NULLIF(final ->> 'start_date', '')::date,
             end_date = NULLIF(final ->> 'end_date', '')::date,
             start_time = NULLIF(final ->> 'start_time', '')::time,
             venue_name = NULLIF(final ->> 'venue_name', ''),
             city = NULLIF(final ->> 'city', ''),
             region = NULLIF(final ->> 'region', ''),
             cpd_accredited = COALESCE((final ->> 'cpd_accredited')::boolean, FALSE),
             cpd_points = NULLIF(final ->> 'cpd_points', '')::integer,
             abstract_open = COALESCE((final ->> 'abstract_open')::boolean, FALSE),
             abstract_deadline = NULLIF(final ->> 'abstract_deadline', '')::date,
             abstract_deadline_note = NULLIF(final ->> 'abstract_deadline_note', ''),
             organiser_url = NULLIF(final ->> 'organiser_url', ''),
             booking_url = NULLIF(final ->> 'booking_url', ''),
             source_id = 1000, archived = FALSE, last_seen_at = NOW(), updated_at = NOW()
         WHERE id = existing_id;
        DELETE FROM pricing_tiers WHERE conference_id = existing_id;
        new_conf_id := existing_id;
      ELSE
        INSERT INTO conferences (
          conference_name, specialty, event_type, event_format, is_flagship,
          start_date, end_date, start_time, venue_name, city, region,
          cpd_accredited, cpd_points, abstract_open, abstract_deadline, abstract_deadline_note,
          organiser_url, booking_url, source_id, source_url, last_seen_at, archived
        ) VALUES (
          final ->> 'conference_name',
          NULLIF(final ->> 'specialty', ''),
          COALESCE(NULLIF(final ->> 'event_type', ''), 'conference'),
          NULLIF(final ->> 'event_format', ''),
          COALESCE((final ->> 'is_flagship')::boolean, FALSE),
          NULLIF(final ->> 'start_date', '')::date,
          NULLIF(final ->> 'end_date', '')::date,
          NULLIF(final ->> 'start_time', '')::time,
          NULLIF(final ->> 'venue_name', ''),
          NULLIF(final ->> 'city', ''),
          NULLIF(final ->> 'region', ''),
          COALESCE((final ->> 'cpd_accredited')::boolean, FALSE),
          NULLIF(final ->> 'cpd_points', '')::integer,
          COALESCE((final ->> 'abstract_open')::boolean, FALSE),
          NULLIF(final ->> 'abstract_deadline', '')::date,
          NULLIF(final ->> 'abstract_deadline_note', ''),
          NULLIF(final ->> 'organiser_url', ''),
          NULLIF(final ->> 'booking_url', ''),
          1000, src_url, NOW(), FALSE
        ) RETURNING id INTO new_conf_id;
      END IF;

      -- The submitted description is SOURCE TEXT for the description writer, never the published text: conferences.description
      -- stays NULL here (republish keeps whatever the writer published). An existing event_page_text row keeps its outcome,
      -- main_text and decision; a new one is 'not_read'.
      IF NULLIF(btrim(final ->> 'description'), '') IS NOT NULL THEN
        INSERT INTO event_page_text (conference_id, outcome, source_text, source_text_from, source_text_at)
        VALUES (new_conf_id, 'not_read', left(btrim(regexp_replace(final ->> 'description', '\s+', ' ', 'g')), 8000), 'community', NOW())
        ON CONFLICT (conference_id) DO UPDATE
          SET source_text = EXCLUDED.source_text, source_text_from = 'community', source_text_at = NOW();
      END IF;

      PERFORM public.community_upsert_tiers(new_conf_id, final -> 'fees');

      target_id := new_conf_id;
      new_status := 'published';
      UPDATE community_contributions
         SET status = new_status, conference_id = new_conf_id, final_payload = final,
             moderator_id = auth.uid(), moderator_note = p_note, reviewed_at = NOW(), updated_at = NOW()
       WHERE id = p_id;
      n_title := 'Your event submission is live';
      n_body := COALESCE(final ->> 'conference_name', 'Your event') || ' is now listed on MedConf.';
    ELSE
      target_id := c.conference_id;
      PERFORM public.community_publish_facts(p_id, target_id, final);
      new_status := 'published';
      UPDATE community_contributions
         SET status = new_status, final_payload = final,
             moderator_id = auth.uid(), moderator_note = p_note, reviewed_at = NOW(), updated_at = NOW()
       WHERE id = p_id;
      n_title := 'Your added information is live';
      n_body := 'Thanks — a moderator approved the details you added.';
    END IF;

  ELSIF p_action IN ('needs_info', 'reject') THEN
    IF c.status NOT IN ('pending', 'needs_info') THEN
      RAISE EXCEPTION 'only pending items can be %ed (status is %)', p_action, c.status;
    END IF;
    target_id := c.conference_id;
    new_status := p_action;
    UPDATE community_contributions
       SET status = new_status, moderator_id = auth.uid(), moderator_note = p_note, reviewed_at = NOW(), updated_at = NOW()
     WHERE id = p_id;
    IF p_action = 'needs_info' THEN
      n_title := 'A moderator needs more information';
      n_body := COALESCE(p_note, 'Please check your contribution and resubmit.');
    ELSE
      n_title := 'Your contribution was not published';
      n_body := COALESCE(p_note, 'A moderator reviewed it and decided not to publish it.');
    END IF;

  ELSIF p_action = 'merge' THEN
    IF c.status NOT IN ('pending', 'needs_info') THEN
      RAISE EXCEPTION 'only pending items can be merged (status is %)', c.status;
    END IF;
    target_id := NULLIF(p_final ->> 'merge_into_conference_id', '')::integer;
    IF target_id IS NULL THEN
      RAISE EXCEPTION 'merge_into_conference_id is required';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM conferences WHERE id = target_id) THEN
      RAISE EXCEPTION 'conference % not found', target_id;
    END IF;
    final := COALESCE(p_final - 'merge_into_conference_id' - 'approve_unchecked', c.payload);
    IF final = '{}'::jsonb THEN
      final := c.payload;
    END IF;
    IF (final ->> 'organiser_url') IS NOT NULL AND c.enrichment -> '_rejected_urls' ? (final ->> 'organiser_url') THEN
      RAISE EXCEPTION 'The organiser URL was rejected by the safety check and cannot be published' USING ERRCODE = '22023';
    END IF;
    final := public.community_strip_rejected(final, c.enrichment -> '_rejected_urls');
    PERFORM public.community_validate_payload(final);
    PERFORM public.community_publish_facts(p_id, target_id, final);
    new_status := 'merged';
    UPDATE community_contributions
       SET status = new_status, conference_id = target_id, final_payload = final,
           moderator_id = auth.uid(), moderator_note = p_note, reviewed_at = NOW(), updated_at = NOW()
     WHERE id = p_id;
    n_title := 'Your contribution was merged into an existing listing';
    n_body := 'The event was already listed; the details you added now appear on it.';

  ELSIF p_action = 'hide' THEN
    IF c.status NOT IN ('published', 'merged') THEN
      RAISE EXCEPTION 'only published items can be hidden (status is %)', c.status;
    END IF;
    UPDATE community_facts SET is_published = FALSE WHERE contribution_id = p_id;
    UPDATE community_tiers SET is_published = FALSE WHERE contribution_id = p_id;
    IF c.kind = 'new_event' AND c.status = 'published' AND c.conference_id IS NOT NULL THEN
      -- only the event this contribution created: community source, and the
      -- source_url this contribution's approval would have used
      UPDATE conferences SET archived = TRUE, updated_at = NOW()
       WHERE id = c.conference_id AND source_id = 1000
         AND source_url = COALESCE(NULLIF(c.final_payload ->> 'organiser_url', ''), 'community:' || c.id::text);
    END IF;
    target_id := c.conference_id;
    new_status := 'hidden';
    UPDATE community_contributions
       SET status = new_status, moderator_id = auth.uid(), moderator_note = COALESCE(p_note, moderator_note),
           reviewed_at = NOW(), updated_at = NOW()
     WHERE id = p_id;
    n_title := 'Your contribution was unpublished';
    n_body := COALESCE(p_note, 'A moderator removed it from the listing.');

  ELSE
    RAISE EXCEPTION 'unknown action %', p_action;
  END IF;

  INSERT INTO notifications (user_id, type, title, body, conference_id)
  VALUES (c.user_id, 'contribution_update', n_title, n_body, target_id);

  RETURN jsonb_build_object('ok', TRUE, 'status', new_status, 'conference_id', target_id);
END $$;

-- ===== ASSERTS =====
DO $t$
DECLARE
  u UUID := gen_random_uuid();
  c1 UUID; c2 UUID; c3 UUID;
  r jsonb; cid integer; cid2 integer;
  url1 text := 'https://dry-run.invalid/src-text-' || gen_random_uuid()::text;
  d1 text := 'A synthetic   description of the dry run event.
  It spans two lines.';
  b record;
BEGIN
  IF (SELECT count(*) FROM information_schema.columns WHERE table_schema='public' AND table_name='event_page_text'
        AND column_name IN ('source_text','source_text_from','source_text_at')) <> 3 THEN RAISE EXCEPTION 'columns missing'; END IF;
  IF (SELECT count(*) FROM public.event_page_text) <> (SELECT n_ept FROM _before) THEN RAISE EXCEPTION 'event_page_text rows changed by the migration'; END IF;
  IF (SELECT proacl::text FROM pg_proc WHERE oid = 'public.moderate_contribution(uuid,text,text,jsonb)'::regprocedure) IS DISTINCT FROM (SELECT acl FROM _before)
     OR (SELECT prosecdef FROM pg_proc WHERE oid = 'public.moderate_contribution(uuid,text,text,jsonb)'::regprocedure) IS DISTINCT FROM (SELECT secdef FROM _before)
     OR (SELECT proconfig::text FROM pg_proc WHERE oid = 'public.moderate_contribution(uuid,text,text,jsonb)'::regprocedure) IS DISTINCT FROM (SELECT cfg FROM _before) THEN
    RAISE EXCEPTION 'grants / security definer / search_path changed';
  END IF;
  IF has_function_privilege('anon', 'public.moderate_contribution(uuid,text,text,jsonb)', 'EXECUTE') THEN RAISE EXCEPTION 'anon can execute'; END IF;

  INSERT INTO auth.users (id, email, aud, role) VALUES (u, 'dry-src@dry-run.invalid', 'authenticated', 'authenticated');
  INSERT INTO public.user_profiles (id, email, role, specialty) VALUES (u, 'dry-src@dry-run.invalid', 'consultant', 'cardiology');
  INSERT INTO public.notification_preferences (id) VALUES (u);

  -- 1. approve a new_event with a description
  INSERT INTO public.community_contributions (user_id, kind, payload) VALUES (u, 'new_event',
    jsonb_build_object('conference_name', 'Dry run source text event', 'organiser_url', url1, 'description', d1,
                       'start_date', '2099-05-01', 'city', 'Leeds')) RETURNING id INTO c1;
  UPDATE public.community_contributions SET enrichment_status = 'fetched',
         enrichment = jsonb_build_object('_submitted_url', url1, '_checked_url', url1) WHERE id = c1;
  r := public.moderate_contribution(c1, 'approve', NULL, NULL);
  IF (r ->> 'ok')::boolean IS NOT TRUE THEN RAISE EXCEPTION 'approve failed: %', r; END IF;
  cid := (r ->> 'conference_id')::integer;
  IF (SELECT description FROM public.conferences WHERE id = cid) IS NOT NULL THEN RAISE EXCEPTION 'conferences.description was written on insert'; END IF;
  SELECT * INTO b FROM public.event_page_text WHERE conference_id = cid;
  IF NOT FOUND THEN RAISE EXCEPTION 'no event_page_text row'; END IF;
  IF b.source_text IS DISTINCT FROM 'A synthetic description of the dry run event. It spans two lines.' THEN RAISE EXCEPTION 'source_text wrong: %', b.source_text; END IF;
  IF b.source_text_from <> 'community' OR b.source_text_at IS NULL OR b.outcome <> 'not_read' OR b.main_text IS NOT NULL THEN RAISE EXCEPTION 'source row fields wrong'; END IF;
  IF (SELECT count(*) FROM public.conferences WHERE id = cid AND source_id = 1000) <> 1 THEN RAISE EXCEPTION 'event not published as a community row'; END IF;

  -- 2. hide it, give its page row a stored page, republish with a different description: description stays NULL, page row kept
  r := public.moderate_contribution(c1, 'hide', NULL, NULL);
  IF (r ->> 'ok')::boolean IS NOT TRUE THEN RAISE EXCEPTION 'hide failed: %', r; END IF;
  UPDATE public.event_page_text SET outcome = 'ok', main_text = 'MAIN TEXT', fingerprint = 'fp' WHERE conference_id = cid;
  INSERT INTO public.community_contributions (user_id, kind, payload) VALUES (u, 'new_event',
    jsonb_build_object('conference_name', 'Dry run source text event', 'organiser_url', url1, 'description', 'Second version of the text.',
                       'start_date', '2099-05-01', 'city', 'Leeds')) RETURNING id INTO c2;
  UPDATE public.community_contributions SET enrichment_status = 'fetched',
         enrichment = jsonb_build_object('_submitted_url', url1, '_checked_url', url1) WHERE id = c2;
  r := public.moderate_contribution(c2, 'approve', NULL, NULL);
  IF (r ->> 'ok')::boolean IS NOT TRUE OR (r ->> 'conference_id')::integer <> cid THEN RAISE EXCEPTION 'republish failed: %', r; END IF;
  IF (SELECT description FROM public.conferences WHERE id = cid) IS NOT NULL THEN RAISE EXCEPTION 'conferences.description was written on republish'; END IF;
  SELECT * INTO b FROM public.event_page_text WHERE conference_id = cid;
  IF b.source_text <> 'Second version of the text.' OR b.source_text_from <> 'community' THEN RAISE EXCEPTION 'source_text not updated on republish'; END IF;
  IF b.outcome <> 'ok' OR b.main_text <> 'MAIN TEXT' OR b.fingerprint <> 'fp' THEN RAISE EXCEPTION 'republish overwrote the stored page row'; END IF;

  -- 3. no description: no page row
  INSERT INTO public.community_contributions (user_id, kind, payload) VALUES (u, 'new_event',
    jsonb_build_object('conference_name', 'Dry run no description', 'organiser_url', url1 || '-b', 'description', '   ',
                       'start_date', '2099-06-01', 'city', 'Leeds')) RETURNING id INTO c3;
  UPDATE public.community_contributions SET enrichment_status = 'fetched',
         enrichment = jsonb_build_object('_submitted_url', url1 || '-b', '_checked_url', url1 || '-b') WHERE id = c3;
  r := public.moderate_contribution(c3, 'approve', NULL, NULL);
  IF (r ->> 'ok')::boolean IS NOT TRUE THEN RAISE EXCEPTION 'approve (no description) failed: %', r; END IF;
  cid2 := (r ->> 'conference_id')::integer;
  IF EXISTS (SELECT 1 FROM public.event_page_text WHERE conference_id = cid2) THEN RAISE EXCEPTION 'a page row was created for an empty description'; END IF;
  IF (SELECT description FROM public.conferences WHERE id = cid2) IS NOT NULL THEN RAISE EXCEPTION 'description set for an empty submission'; END IF;

  RAISE NOTICE 'dry run asserts passed';
END $t$;

-- ===== ROLLBACK =====
-- Rollback of 20261206000002_event_page_text_source.sql: moderate_contribution() back to its 20261018000007 definition
-- (writes conferences.description again), then the source text columns are dropped (stored source texts are lost).
SET LOCAL lock_timeout = '10s';

CREATE OR REPLACE FUNCTION public.moderate_contribution(
  p_id UUID,
  p_action TEXT,
  p_note TEXT DEFAULT NULL,
  p_final JSONB DEFAULT NULL
) RETURNS JSONB LANGUAGE plpgsql SECURITY DEFINER SET search_path = public AS $$
DECLARE
  c community_contributions%ROWTYPE;
  final JSONB;
  src_url TEXT;
  existing_id INTEGER;
  existing_archived BOOLEAN;
  existing_source INTEGER;
  new_conf_id INTEGER;
  target_id INTEGER;
  n_title TEXT;
  n_body TEXT;
  new_status TEXT;
BEGIN
  IF NOT (public.is_admin() OR public.is_privileged_caller()) THEN
    RAISE EXCEPTION 'admin only' USING ERRCODE = '42501';
  END IF;

  SELECT * INTO c FROM community_contributions WHERE id = p_id FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'contribution % not found', p_id;
  END IF;

  -- The enrichment job marks a submission 'skipped' when its URL failed the
  -- private-address / scheme check. Such an item can never be approved or
  -- merged, whatever the UI sends.
  IF p_action IN ('approve', 'merge') THEN
    -- Fail closed: the organiser URL must have passed the enrichment job's
    -- address check ('fetched', 'blocked' and 'failed' all happen after that
    -- check; 'skipped' means it failed; 'waiting' means not yet checked).
    IF c.enrichment_status = 'skipped' THEN
      RAISE EXCEPTION 'This submission''s URL was rejected as unsafe and cannot be published' USING ERRCODE = '22023';
    END IF;
    IF c.enrichment_status = 'waiting' AND COALESCE((p_final ->> 'approve_unchecked')::boolean, FALSE) IS NOT TRUE THEN
      RAISE EXCEPTION 'This submission''s URL has not been safety-checked yet (next check within 6 hours). Approve anyway requires an explicit override.' USING ERRCODE = '22023';
    END IF;
    -- The address check must have actually run: the enrichment job pre-marks a
    -- row 'failed' before fetching, so status alone is not proof.
    IF COALESCE((p_final ->> 'approve_unchecked')::boolean, FALSE) IS NOT TRUE
       AND NOT (c.enrichment IS NOT NULL AND c.enrichment ? '_submitted_url' AND c.enrichment ->> '_submitted_url' IS NOT NULL) THEN
      RAISE EXCEPTION 'This submission has no completed safety check yet. Approve anyway requires an explicit override.' USING ERRCODE = '22023';
    END IF;
    -- Bind the approval to the URL that was actually checked: if the moderator
    -- (or a resubmit) changed the organiser URL, it must be re-checked or
    -- explicitly overridden.
    IF c.enrichment ? '_checked_url'
       AND COALESCE(p_final ->> 'organiser_url', c.payload ->> 'organiser_url') IS DISTINCT FROM c.enrichment ->> '_checked_url'
       AND COALESCE(p_final ->> 'organiser_url', c.payload ->> 'organiser_url') IS DISTINCT FROM c.enrichment ->> '_submitted_url'
       AND COALESCE((p_final ->> 'approve_unchecked')::boolean, FALSE) IS NOT TRUE THEN
      RAISE EXCEPTION 'The organiser URL differs from the one that was safety-checked. Approve anyway requires an explicit override.' USING ERRCODE = '22023';
    END IF;
  END IF;

  IF p_action = 'approve' THEN
    IF c.status NOT IN ('pending', 'needs_info') THEN
      RAISE EXCEPTION 'only pending items can be approved (status is %)', c.status;
    END IF;
    final := COALESCE(p_final, c.payload) - 'approve_unchecked';
    IF (final ->> 'organiser_url') IS NOT NULL AND c.enrichment -> '_rejected_urls' ? (final ->> 'organiser_url') THEN
      RAISE EXCEPTION 'The organiser URL was rejected by the safety check and cannot be published' USING ERRCODE = '22023';
    END IF;
    final := public.community_strip_rejected(final, c.enrichment -> '_rejected_urls');
    PERFORM public.community_validate_payload(final);

    IF c.kind = 'new_event' THEN
      src_url := COALESCE(NULLIF(final ->> 'organiser_url', ''), 'community:' || p_id::text);
      SELECT id, archived, source_id INTO existing_id, existing_archived, existing_source
        FROM conferences WHERE source_url = src_url;
      IF existing_id IS NOT NULL AND NOT (existing_archived IS TRUE AND existing_source = 1000) THEN
        RETURN jsonb_build_object('ok', FALSE, 'code', 'duplicate', 'conference_id', existing_id, 'status', c.status);
      END IF;

      IF existing_id IS NOT NULL THEN
        -- republish: a hidden (archived) community event for the same organiser URL
        UPDATE conferences SET
             conference_name = final ->> 'conference_name',
             specialty = NULLIF(final ->> 'specialty', ''),
             event_type = COALESCE(NULLIF(final ->> 'event_type', ''), 'conference'),
             event_format = NULLIF(final ->> 'event_format', ''),
             is_flagship = COALESCE((final ->> 'is_flagship')::boolean, FALSE),
             start_date = NULLIF(final ->> 'start_date', '')::date,
             end_date = NULLIF(final ->> 'end_date', '')::date,
             start_time = NULLIF(final ->> 'start_time', '')::time,
             venue_name = NULLIF(final ->> 'venue_name', ''),
             city = NULLIF(final ->> 'city', ''),
             region = NULLIF(final ->> 'region', ''),
             cpd_accredited = COALESCE((final ->> 'cpd_accredited')::boolean, FALSE),
             cpd_points = NULLIF(final ->> 'cpd_points', '')::integer,
             abstract_open = COALESCE((final ->> 'abstract_open')::boolean, FALSE),
             abstract_deadline = NULLIF(final ->> 'abstract_deadline', '')::date,
             abstract_deadline_note = NULLIF(final ->> 'abstract_deadline_note', ''),
             organiser_url = NULLIF(final ->> 'organiser_url', ''),
             booking_url = NULLIF(final ->> 'booking_url', ''),
             description = NULLIF(final ->> 'description', ''),
             source_id = 1000, archived = FALSE, last_seen_at = NOW(), updated_at = NOW()
         WHERE id = existing_id;
        DELETE FROM pricing_tiers WHERE conference_id = existing_id;
        new_conf_id := existing_id;
      ELSE
        INSERT INTO conferences (
          conference_name, specialty, event_type, event_format, is_flagship,
          start_date, end_date, start_time, venue_name, city, region,
          cpd_accredited, cpd_points, abstract_open, abstract_deadline, abstract_deadline_note,
          organiser_url, booking_url, description, source_id, source_url, last_seen_at, archived
        ) VALUES (
          final ->> 'conference_name',
          NULLIF(final ->> 'specialty', ''),
          COALESCE(NULLIF(final ->> 'event_type', ''), 'conference'),
          NULLIF(final ->> 'event_format', ''),
          COALESCE((final ->> 'is_flagship')::boolean, FALSE),
          NULLIF(final ->> 'start_date', '')::date,
          NULLIF(final ->> 'end_date', '')::date,
          NULLIF(final ->> 'start_time', '')::time,
          NULLIF(final ->> 'venue_name', ''),
          NULLIF(final ->> 'city', ''),
          NULLIF(final ->> 'region', ''),
          COALESCE((final ->> 'cpd_accredited')::boolean, FALSE),
          NULLIF(final ->> 'cpd_points', '')::integer,
          COALESCE((final ->> 'abstract_open')::boolean, FALSE),
          NULLIF(final ->> 'abstract_deadline', '')::date,
          NULLIF(final ->> 'abstract_deadline_note', ''),
          NULLIF(final ->> 'organiser_url', ''),
          NULLIF(final ->> 'booking_url', ''),
          NULLIF(final ->> 'description', ''),
          1000, src_url, NOW(), FALSE
        ) RETURNING id INTO new_conf_id;
      END IF;

      PERFORM public.community_upsert_tiers(new_conf_id, final -> 'fees');

      target_id := new_conf_id;
      new_status := 'published';
      UPDATE community_contributions
         SET status = new_status, conference_id = new_conf_id, final_payload = final,
             moderator_id = auth.uid(), moderator_note = p_note, reviewed_at = NOW(), updated_at = NOW()
       WHERE id = p_id;
      n_title := 'Your event submission is live';
      n_body := COALESCE(final ->> 'conference_name', 'Your event') || ' is now listed on MedConf.';
    ELSE
      target_id := c.conference_id;
      PERFORM public.community_publish_facts(p_id, target_id, final);
      new_status := 'published';
      UPDATE community_contributions
         SET status = new_status, final_payload = final,
             moderator_id = auth.uid(), moderator_note = p_note, reviewed_at = NOW(), updated_at = NOW()
       WHERE id = p_id;
      n_title := 'Your added information is live';
      n_body := 'Thanks — a moderator approved the details you added.';
    END IF;

  ELSIF p_action IN ('needs_info', 'reject') THEN
    IF c.status NOT IN ('pending', 'needs_info') THEN
      RAISE EXCEPTION 'only pending items can be %ed (status is %)', p_action, c.status;
    END IF;
    target_id := c.conference_id;
    new_status := p_action;
    UPDATE community_contributions
       SET status = new_status, moderator_id = auth.uid(), moderator_note = p_note, reviewed_at = NOW(), updated_at = NOW()
     WHERE id = p_id;
    IF p_action = 'needs_info' THEN
      n_title := 'A moderator needs more information';
      n_body := COALESCE(p_note, 'Please check your contribution and resubmit.');
    ELSE
      n_title := 'Your contribution was not published';
      n_body := COALESCE(p_note, 'A moderator reviewed it and decided not to publish it.');
    END IF;

  ELSIF p_action = 'merge' THEN
    IF c.status NOT IN ('pending', 'needs_info') THEN
      RAISE EXCEPTION 'only pending items can be merged (status is %)', c.status;
    END IF;
    target_id := NULLIF(p_final ->> 'merge_into_conference_id', '')::integer;
    IF target_id IS NULL THEN
      RAISE EXCEPTION 'merge_into_conference_id is required';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM conferences WHERE id = target_id) THEN
      RAISE EXCEPTION 'conference % not found', target_id;
    END IF;
    final := COALESCE(p_final - 'merge_into_conference_id' - 'approve_unchecked', c.payload);
    IF final = '{}'::jsonb THEN
      final := c.payload;
    END IF;
    IF (final ->> 'organiser_url') IS NOT NULL AND c.enrichment -> '_rejected_urls' ? (final ->> 'organiser_url') THEN
      RAISE EXCEPTION 'The organiser URL was rejected by the safety check and cannot be published' USING ERRCODE = '22023';
    END IF;
    final := public.community_strip_rejected(final, c.enrichment -> '_rejected_urls');
    PERFORM public.community_validate_payload(final);
    PERFORM public.community_publish_facts(p_id, target_id, final);
    new_status := 'merged';
    UPDATE community_contributions
       SET status = new_status, conference_id = target_id, final_payload = final,
           moderator_id = auth.uid(), moderator_note = p_note, reviewed_at = NOW(), updated_at = NOW()
     WHERE id = p_id;
    n_title := 'Your contribution was merged into an existing listing';
    n_body := 'The event was already listed; the details you added now appear on it.';

  ELSIF p_action = 'hide' THEN
    IF c.status NOT IN ('published', 'merged') THEN
      RAISE EXCEPTION 'only published items can be hidden (status is %)', c.status;
    END IF;
    UPDATE community_facts SET is_published = FALSE WHERE contribution_id = p_id;
    UPDATE community_tiers SET is_published = FALSE WHERE contribution_id = p_id;
    IF c.kind = 'new_event' AND c.status = 'published' AND c.conference_id IS NOT NULL THEN
      -- only the event this contribution created: community source, and the
      -- source_url this contribution's approval would have used
      UPDATE conferences SET archived = TRUE, updated_at = NOW()
       WHERE id = c.conference_id AND source_id = 1000
         AND source_url = COALESCE(NULLIF(c.final_payload ->> 'organiser_url', ''), 'community:' || c.id::text);
    END IF;
    target_id := c.conference_id;
    new_status := 'hidden';
    UPDATE community_contributions
       SET status = new_status, moderator_id = auth.uid(), moderator_note = COALESCE(p_note, moderator_note),
           reviewed_at = NOW(), updated_at = NOW()
     WHERE id = p_id;
    n_title := 'Your contribution was unpublished';
    n_body := COALESCE(p_note, 'A moderator removed it from the listing.');

  ELSE
    RAISE EXCEPTION 'unknown action %', p_action;
  END IF;

  INSERT INTO notifications (user_id, type, title, body, conference_id)
  VALUES (c.user_id, 'contribution_update', n_title, n_body, target_id);

  RETURN jsonb_build_object('ok', TRUE, 'status', new_status, 'conference_id', target_id);
END $$;

ALTER TABLE public.event_page_text DROP COLUMN IF EXISTS source_text;
ALTER TABLE public.event_page_text DROP COLUMN IF EXISTS source_text_from;
ALTER TABLE public.event_page_text DROP COLUMN IF EXISTS source_text_at;

DO $t$
DECLARE
  u UUID; c UUID; r jsonb; cid integer;
  url text := 'https://dry-run.invalid/src-text-rb-' || gen_random_uuid()::text;
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='event_page_text'
        AND column_name IN ('source_text','source_text_from','source_text_at')) THEN RAISE EXCEPTION 'rollback left a column'; END IF;
  IF md5((SELECT prosrc FROM pg_proc WHERE oid = 'public.moderate_contribution(uuid,text,text,jsonb)'::regprocedure)) <> (SELECT m_old FROM _before) THEN
    RAISE EXCEPTION 'rollback did not restore the 20261018000007 function body';
  END IF;
  SELECT id INTO u FROM auth.users WHERE email = 'dry-src@dry-run.invalid';
  INSERT INTO public.community_contributions (user_id, kind, payload) VALUES (u, 'new_event',
    jsonb_build_object('conference_name', 'Dry run rolled back', 'organiser_url', url, 'description', 'Old behaviour text.',
                       'start_date', '2099-07-01', 'city', 'Leeds')) RETURNING id INTO c;
  UPDATE public.community_contributions SET enrichment_status = 'fetched',
         enrichment = jsonb_build_object('_submitted_url', url, '_checked_url', url) WHERE id = c;
  r := public.moderate_contribution(c, 'approve', NULL, NULL);
  cid := (r ->> 'conference_id')::integer;
  IF (SELECT description FROM public.conferences WHERE id = cid) IS DISTINCT FROM 'Old behaviour text.' THEN RAISE EXCEPTION 'rolled-back function does not write the description'; END IF;
  RAISE NOTICE 'rollback asserts passed';
END $t$;

ROLLBACK;
