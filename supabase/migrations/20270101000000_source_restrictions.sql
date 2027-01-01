-- ============================================================
-- Source restrictions -- 2027-01-01
-- Sources that ARE read, but whose site rules limit copying or automated reading, or whose site blocks part of it.
-- The owner wants each of them marked for the moderator account only, with the reason kept for reference.
-- (Sources left out or read only in part stay in medconf-website/src/lib/admin/restricted-sources.ts.)
--   public.source_restrictions: one row per source. Admin-only: RLS on, the only policy needs public.is_admin();
--   no anon privilege. Written with the service role. New sources are tagged with an INSERT, no website release.
-- No existing table, policy or grant is changed. Idempotent. Rollback: 20270101000000_source_restrictions_rollback.sql.
-- ============================================================

SET LOCAL lock_timeout = '10s';

CREATE TABLE IF NOT EXISTS public.source_restrictions (
  source_id  integer     PRIMARY KEY REFERENCES public.scraper_sources(id) ON DELETE CASCADE,
  -- copying = terms limit copying or reuse; robots = terms ban automated reading or AI; blocked = the site turns automated visitors away
  kind       text        NOT NULL CONSTRAINT source_restrictions_kind_check CHECK (kind IN ('copying','robots','blocked')),
  reason     text        NOT NULL CONSTRAINT source_restrictions_reason_check CHECK (char_length(reason) BETWEEN 10 AND 500),
  decided    text        CONSTRAINT source_restrictions_decided_check CHECK (decided IS NULL OR char_length(decided) <= 200),
  checked_on date        NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.source_restrictions ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS source_restrictions_admin_select ON public.source_restrictions;
CREATE POLICY source_restrictions_admin_select ON public.source_restrictions FOR SELECT TO authenticated USING (public.is_admin());

REVOKE ALL ON public.source_restrictions FROM PUBLIC, anon, authenticated;
GRANT SELECT ON public.source_restrictions TO authenticated;
GRANT ALL ON public.source_restrictions TO service_role;
