-- Masterlist v2, eleven more international societies: 200-210, all active. Idempotent.
INSERT INTO public.scraper_sources (id, source_name, society, base_url, default_event_type, pagination_type, pagination_template, max_pages_hint, detail_is_multipage, active, extraction_instructions) VALUES
  (200, 'ASSH Annual Meetings and Courses', 'ASSH', 'https://www.assh.org/annualmeeting/general-information/future-annual-meetings', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Pages drawn by scripts. This and later annual meetings, plus the societys own courses.'),
  (201, 'ASVS Congress', 'ASVS', 'https://asvs2027.pages.dev/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress; the sites address changes with every edition.'),
  (202, 'ESNR Courses and Annual Meeting', 'ESNR', 'https://www.esnr.org/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'The home page shows every upcoming event; pages drawn by scripts. Recordings and endorsed meetings are left out.'),
  (203, 'EuroTransplant Annual Meeting', 'Eurotransplant', 'https://annualmeeting.eurotransplant.org/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One meeting on a reused site.'),
  (204, 'IAPD Congress', 'IAPD', 'https://iapdworld.org/congress-3/upcoming-congress-events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Links the next congresss own site.'),
  (205, 'ISSHP World Congress', 'ISSHP', 'https://isshp.org/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Announced on the home page; its page is on the organising hospitals site.'),
  (206, 'ACOEM Conference and Webinars', 'ACOEM', 'https://acoem.org/American-Occupational-Health-Conference-(AOHC)/Future-Conferences', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'This and later annual conferences, plus live webinars. The conferences own site refuses automated readers: linked, not read.'),
  (207, 'UGSA Annual Scientific Meeting', 'UGSA', 'https://ugsa.com.au/event/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'The societys own meeting; prices in AUD with GST.'),
  (208, 'UENPS Congress (jENS)', 'UENPS', 'https://www.uenps.eu/events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Events organised by the society; the congress site answers a browser only.'),
  (209, 'European Knee Society Meetings', 'EKS', 'https://knee-society.com/meetings/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Open meetings and the World Arthroplasty Congress; closed and endorsed meetings are left out.'),
  (210, 'ASGE Courses and Events', 'ASGE', 'https://www.asge.org/home/education-meetings/education', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Upcoming Events cards of two pages. Pages may still show last years programme and prices: not read.')
ON CONFLICT (id) DO NOTHING;
