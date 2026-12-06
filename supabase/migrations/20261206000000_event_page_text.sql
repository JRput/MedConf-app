-- 20261206000000: cleaned main text + fingerprint of each event's own page, stored at scrape / rewrite time
-- (TICKET_DESCRIPTIONS round C item 4; reused by BRIEF_F). The description writer reads the stored text instead of
-- fetching again and rewrites only when the fingerprint moves. Service role only: RLS on, no policy, no client grant.
SET LOCAL lock_timeout = '10s';
CREATE TABLE IF NOT EXISTS public.event_page_text (
  conference_id    integer PRIMARY KEY REFERENCES public.conferences(id) ON DELETE CASCADE,
  url              text,
  how              text,                      -- scrape | httpx | browser | extractor:<Class> ...
  outcome          text NOT NULL,             -- last read: ok | no_usable_text | refused | fetch_failed
  detail           text,                      -- refusal / failure reason of the last read
  main_text        text,                      -- cleaned main content of the event's own page (last GOOD read)
  fingerprint      text,                      -- sha256 of the normalised main_text
  fetched_at       timestamptz NOT NULL DEFAULT now(),
  text_changed_at  timestamptz,               -- when the fingerprint last changed
  desc_fingerprint text,                      -- fingerprint the stored description was last decided against
  desc_outcome     text,                      -- rewritten | unchanged_ok | baseline_ok | blank | left:<code> | queued:<why> | flagged:<why>
  desc_decided_at  timestamptz
);
CREATE INDEX IF NOT EXISTS idx_event_page_text_desc_outcome ON public.event_page_text (desc_outcome);
ALTER TABLE public.event_page_text ENABLE ROW LEVEL SECURITY;   -- no policy: clients see nothing
REVOKE ALL ON TABLE public.event_page_text FROM PUBLIC, anon, authenticated;
GRANT ALL ON TABLE public.event_page_text TO service_role;
