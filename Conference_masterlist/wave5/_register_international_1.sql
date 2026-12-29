-- Masterlist v2, main list, International, nine societies: 269-277, all active. Idempotent.
INSERT INTO public.scraper_sources (id, source_name, society, base_url, default_event_type, pagination_type, pagination_template, max_pages_hint, detail_is_multipage, active, extraction_instructions) VALUES
  (269, 'AACPDM Annual Meeting and eCourses', 'AACPDM', 'https://www.aacpdm.org/events/upcoming-events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Annual meetings on one list; the next has pages of its own.'),
  (270, 'AACAP Annual Meeting and Psychopharmacology Institute', 'AACAP', 'https://www.aacap.org/AACAP/CME_and_Meetings/Future_Annual_Meetings.aspx', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Future meetings on one page.'),
  (271, 'AANP Annual Meeting', 'AANP', 'https://www.neuropath.org/meetings', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One page for this and the coming meetings.'),
  (272, 'ASRM Congress and RISE', 'ASRM', 'https://www.asrm.org/news-and-events/upcoming-meetings/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Fellows-only meetings are left out.'),
  (273, 'ASTMH Annual Meeting', 'ASTMH', 'https://www.astmh.org/annual-meeting/past-meeting', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Past and future meetings on one page.'),
  (274, 'International Conference on Oral and Maxillofacial Surgery', 'IAOMS', 'https://icoms.joynconference.com/conference/home', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One conference every two years on its own site.'),
  (275, 'IFSSH Congress and Mid-Term Course', 'IFSSH', 'https://www.ifssh.info/triennial-congresses.php', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Congress sites ask for a human check, so they are linked and never read.'),
  (276, 'IHPBA World Congress', 'IHPBA', 'https://www.ihpba.org/education-resources/world-congress/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'ihpbacongress.org shuts AI readers out and is never read.'),
  (277, 'NAME Annual Meeting', 'NAME', 'https://www.thename.org/future-meetings', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Future meetings on one page.')
ON CONFLICT (id) DO NOTHING;
