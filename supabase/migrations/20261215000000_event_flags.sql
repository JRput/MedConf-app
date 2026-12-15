-- ============================================================
-- Admin event flags -- 2026-12-15
-- The owner flags a conference whose stored details look wrong (description, venue, pricing, abstracts, ...)
-- from its event page, with a short note. Flagged events are reviewed per source and the source's scraping is
-- fixed; the flag is then closed as fixed (or dismissed).
--   1. public.event_flags: one row per flag. Admin-only: RLS on, every policy requires public.is_admin();
--      no anon privilege at all. Nothing in the scraper reads or writes it.
--   2. public.admin_event_flags(p_status text): SECURITY DEFINER read path for /admin/flags. It joins the
--      conference (archived rows included -- plain RLS hides them from authenticated users) and its source.
--      Refuses non-admins (42501).
-- No existing table, policy or grant is changed. Idempotent to re-apply. No BEGIN/COMMIT (the applier wraps).
-- Rollback: 20261215000000_event_flags_rollback.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

CREATE TABLE IF NOT EXISTS public.event_flags (
  id              bigserial    PRIMARY KEY,
  conference_id   integer      NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  -- what is wrong; the list mirrors medconf-website/src/lib/admin/flags.ts FLAG_FIELDS
  fields          text[]       NOT NULL CONSTRAINT event_flags_fields_check CHECK (
                                 cardinality(fields) BETWEEN 1 AND 12
                                 AND fields <@ ARRAY['title','description','dates','venue','format','pricing',
                                                     'abstracts','cpd','links','specialty','other']::text[]),
  note            text         CONSTRAINT event_flags_note_check CHECK (note IS NULL OR char_length(note) <= 2000),
  status          text         NOT NULL DEFAULT 'open'
                                 CONSTRAINT event_flags_status_check CHECK (status IN ('open','fixed','dismissed')),
  resolution_note text         CONSTRAINT event_flags_resolution_note_check
                                 CHECK (resolution_note IS NULL OR char_length(resolution_note) <= 2000),
  created_by      uuid         DEFAULT auth.uid() REFERENCES auth.users(id) ON DELETE SET NULL,
  created_at      timestamptz  NOT NULL DEFAULT now(),
  resolved_at     timestamptz,
  CONSTRAINT event_flags_resolved_check CHECK ((status = 'open') = (resolved_at IS NULL))
);
CREATE INDEX IF NOT EXISTS idx_event_flags_status_created ON public.event_flags (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_event_flags_conference ON public.event_flags (conference_id);

ALTER TABLE public.event_flags ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS event_flags_admin_select ON public.event_flags;
CREATE POLICY event_flags_admin_select ON public.event_flags FOR SELECT TO authenticated USING (public.is_admin());
DROP POLICY IF EXISTS event_flags_admin_insert ON public.event_flags;
CREATE POLICY event_flags_admin_insert ON public.event_flags FOR INSERT TO authenticated WITH CHECK (public.is_admin());
DROP POLICY IF EXISTS event_flags_admin_update ON public.event_flags;
CREATE POLICY event_flags_admin_update ON public.event_flags FOR UPDATE TO authenticated
  USING (public.is_admin()) WITH CHECK (public.is_admin());
DROP POLICY IF EXISTS event_flags_admin_delete ON public.event_flags;
CREATE POLICY event_flags_admin_delete ON public.event_flags FOR DELETE TO authenticated USING (public.is_admin());

REVOKE ALL ON public.event_flags FROM PUBLIC, anon;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.event_flags TO authenticated;
GRANT ALL ON public.event_flags TO service_role;
REVOKE ALL ON SEQUENCE public.event_flags_id_seq FROM PUBLIC, anon;
GRANT USAGE, SELECT ON SEQUENCE public.event_flags_id_seq TO authenticated, service_role;

-- Read path for /admin/flags: flags with their event and source, newest first. p_status NULL = every status.
CREATE OR REPLACE FUNCTION public.admin_event_flags(p_status text DEFAULT 'open')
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
