-- Masterlist v2, societies whose terms restrict reuse; the owner decided on 2026-12-29 to add them. Idempotent.
INSERT INTO public.scraper_sources (id, source_name, society, base_url, default_event_type, pagination_type, pagination_template, max_pages_hint, detail_is_multipage, active, extraction_instructions) VALUES
  (173, 'British Geriatrics Society Events', 'BGS', 'https://www.bgs.org.uk/events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Event cards; fees, abstracts and CPD from the event page.'),
  (174, 'Regional Anaesthesia UK Courses and Annual Meeting', 'RA-UK', 'https://www.ra-uk.org/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Courses table; the annual meeting has a page of its own.')
ON CONFLICT (id) DO NOTHING;
