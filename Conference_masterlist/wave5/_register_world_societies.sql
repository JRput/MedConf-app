-- Masterlist v2, twelve international societies (2026-12-30): 188-199, all active. Idempotent.
INSERT INTO public.scraper_sources (id, source_name, society, base_url, default_event_type, pagination_type, pagination_template, max_pages_hint, detail_is_multipage, active, extraction_instructions) VALUES
  (188, 'ESBS Congress and Courses', 'ESBS', 'https://www.esbs.eu/new-page-7', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'The society''s Events page: its own congress (a site of its own per edition) and UK courses named there.'),
  (189, 'ISICEM Events', 'ISICEM', 'https://www.isicem.org/events', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Cards of the office''s smaller meetings plus the symposium itself. Prices come from an address robots.txt closes: linked, not read.'),
  (190, 'ACTRIMS Forum', 'ACTRIMS', 'https://www.forum.actrims.org/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One forum a year on a reused site.'),
  (191, 'GRAPPA Events', 'GRAPPA', 'https://www.grappanetwork.org/events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Cards; congresses of other bodies are left out. No prices published.'),
  (192, 'Fetal Medicine Foundation Congress', 'FMF', 'http://fetalmedicine.org/website/#/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Pages drawn by scripts, read in the browser.'),
  (193, 'APSA Annual Meeting', 'APSA', 'https://apsapedsurg.org/continuing-education/events/annual-meeting/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One meeting a year; the fee page is read only when it is headed with the meeting''s year.'),
  (194, 'CFAS Events', 'CFAS', 'https://cfas.ca/en-CA/education/events', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Rows labelled CFAS Events plus UK and Irish rows; members-only webinars and dinners are left out.'),
  (195, 'Sports Medicine Australia Events', 'SMA', 'https://sma.org.au/events/', 'workshop', 'single_page', NULL, 1, FALSE, TRUE, 'Dated entries, mostly evening webinars, prices in AUD with GST.'),
  (196, 'GA2LEN Events', 'GA2LEN', 'https://global-allergy.network/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Cards on the home page; fees from the event page, VAT added where the page gives net prices.'),
  (197, 'ANZSPED Events', 'ANZSPED', 'https://anzsped.org/Web/Events/Events_Calendar.aspx', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'The calendar''s own meetings and UK or Irish entries.'),
  (198, 'EVRS Events', 'EVRS', 'https://evrsglobal.com/events/list/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Full calendar; the annual meeting has a site of its own. Its fee table is last year''s until new fees are published: not read.'),
  (199, 'ICRE Conference', 'ICRE', 'https://icre.royalcollege.ca/en', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One conference a year on a reused site.')
ON CONFLICT (id) DO NOTHING;
