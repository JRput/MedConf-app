-- ============================================================
-- Admin flags for a whole society -- 2026-12-16 (extends 20261215000000_event_flags.sql)
-- The owner can flag a whole society (scraper_sources.society short code, e.g. 'RCEM'), not only one event. A society
-- can cover several scraped sources; the review checks each of them.
--   1. public.event_flags: conference_id becomes nullable; new column society (short code); exactly one of the two
--      is set (CHECK). Existing rows are all event flags and satisfy it. RLS, policies and grants are unchanged
--      (every policy requires public.is_admin(); anon has no privilege).
--   2. public.admin_event_flags(p_status): dropped and recreated with extra output columns
--      kind ('event'|'society'), flag_society, and society_sources (the sources a society flag covers, as
--      "id name" text). Event flags carry their source's society in `society`, so the page can group both by society.
--      Still SECURITY DEFINER with the is_admin() check; EXECUTE for authenticated only.
-- Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps). Rollback: 20261216000000_event_flags_society_rollback.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

ALTER TABLE public.event_flags ALTER COLUMN conference_id DROP NOT NULL;
ALTER TABLE public.event_flags ADD COLUMN IF NOT EXISTS society text;
ALTER TABLE public.event_flags DROP CONSTRAINT IF EXISTS event_flags_society_check;
ALTER TABLE public.event_flags ADD CONSTRAINT event_flags_society_check
  CHECK (society IS NULL OR char_length(btrim(society)) BETWEEN 1 AND 100);
ALTER TABLE public.event_flags DROP CONSTRAINT IF EXISTS event_flags_target_check;
ALTER TABLE public.event_flags ADD CONSTRAINT event_flags_target_check
  CHECK ((conference_id IS NULL) <> (society IS NULL));
CREATE INDEX IF NOT EXISTS idx_event_flags_society ON public.event_flags (society) WHERE society IS NOT NULL;

DROP FUNCTION IF EXISTS public.admin_event_flags(text);
CREATE FUNCTION public.admin_event_flags(p_status text DEFAULT 'open')
RETURNS TABLE (id bigint, kind text, conference_id integer, flag_society text, fields text[], note text, status text,
               resolution_note text, created_at timestamptz, resolved_at timestamptz,
               conference_name text, start_date date, archived boolean, source_url text,
               source_id integer, source_name text, society text, society_sources text[])
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF NOT public.is_admin() THEN
    RAISE EXCEPTION 'admin only' USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN QUERY
    SELECT f.id,
           CASE WHEN f.society IS NOT NULL THEN 'society' ELSE 'event' END,
           f.conference_id, f.society, f.fields, f.note, f.status, f.resolution_note, f.created_at, f.resolved_at,
           c.conference_name::text, c.start_date, c.archived, c.source_url::text,
           s.id, s.source_name::text,
           COALESCE(f.society, s.society)::text,
           CASE WHEN f.society IS NULL THEN NULL ELSE
             ARRAY(SELECT ss.id::text || ' ' || ss.source_name FROM public.scraper_sources ss
                   WHERE ss.society = f.society ORDER BY ss.id) END
    FROM public.event_flags f
    LEFT JOIN public.conferences c ON c.id = f.conference_id
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
    WHERE p_status IS NULL OR f.status = p_status
    ORDER BY f.created_at DESC
    LIMIT 1000;
END $$;
REVOKE EXECUTE ON FUNCTION public.admin_event_flags(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_event_flags(text) TO authenticated;
