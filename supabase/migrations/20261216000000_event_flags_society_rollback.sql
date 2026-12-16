-- Rollback of 20261216000000_event_flags_society.sql: society flags are DELETED, the column and checks removed,
-- conference_id is NOT NULL again and admin_event_flags(text) returns its 20261215000000 shape.
SET LOCAL lock_timeout = '10s';
DELETE FROM public.event_flags WHERE society IS NOT NULL;
ALTER TABLE public.event_flags DROP CONSTRAINT IF EXISTS event_flags_target_check;
ALTER TABLE public.event_flags DROP CONSTRAINT IF EXISTS event_flags_society_check;
DROP INDEX IF EXISTS public.idx_event_flags_society;
ALTER TABLE public.event_flags DROP COLUMN IF EXISTS society;
ALTER TABLE public.event_flags ALTER COLUMN conference_id SET NOT NULL;

DROP FUNCTION IF EXISTS public.admin_event_flags(text);
CREATE FUNCTION public.admin_event_flags(p_status text DEFAULT 'open')
RETURNS TABLE (id bigint, conference_id integer, fields text[], note text, status text, resolution_note text,
               created_at timestamptz, resolved_at timestamptz,
               conference_name text, start_date date, archived boolean, source_url text,
               source_id integer, source_name text, society text)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $$
BEGIN
  IF NOT public.is_admin() THEN
    RAISE EXCEPTION 'admin only' USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN QUERY
    SELECT f.id, f.conference_id, f.fields, f.note, f.status, f.resolution_note, f.created_at, f.resolved_at,
           c.conference_name::text, c.start_date, c.archived, c.source_url::text,
           s.id, s.source_name::text, s.society::text
    FROM public.event_flags f
    JOIN public.conferences c ON c.id = f.conference_id
    LEFT JOIN public.scraper_sources s ON s.id = c.source_id
    WHERE p_status IS NULL OR f.status = p_status
    ORDER BY f.created_at DESC
    LIMIT 1000;
END $$;
REVOKE EXECUTE ON FUNCTION public.admin_event_flags(text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.admin_event_flags(text) TO authenticated;
