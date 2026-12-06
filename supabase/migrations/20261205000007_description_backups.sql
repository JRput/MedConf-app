-- 20261205000007: 30-day backup of descriptions replaced by the description rewrite (restore tool: tools/restore_descriptions.py).
-- Service role only: RLS on, no policy, no grant to PUBLIC/anon/authenticated. No view or anon function changes.
SET LOCAL lock_timeout = '10s';
CREATE TABLE IF NOT EXISTS public.description_backups (
  id              bigserial PRIMARY KEY,
  conference_id   integer NOT NULL REFERENCES public.conferences(id) ON DELETE CASCADE,
  run_id          text NOT NULL,
  old_description text,
  old_quality     text,
  new_description text,
  new_quality     text,
  reason          text,
  created_at      timestamptz NOT NULL DEFAULT now(),
  expires_at      timestamptz NOT NULL DEFAULT now() + interval '30 days',
  restored_at     timestamptz
);
CREATE INDEX IF NOT EXISTS idx_description_backups_conference ON public.description_backups (conference_id);
CREATE INDEX IF NOT EXISTS idx_description_backups_run ON public.description_backups (run_id);
ALTER TABLE public.description_backups ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.description_backups FROM PUBLIC, anon, authenticated;
REVOKE ALL ON SEQUENCE public.description_backups_id_seq FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.description_backups TO service_role;
GRANT ALL ON SEQUENCE public.description_backups_id_seq TO service_role;
