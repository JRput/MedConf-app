-- Masterlist v2, main list, Europe, nineteen societies: 250-268, all active. Idempotent.
INSERT INTO public.scraper_sources (id, source_name, society, base_url, default_event_type, pagination_type, pagination_template, max_pages_hint, detail_is_multipage, active, extraction_instructions) VALUES
  (250, 'AEPC Annual Meeting and Courses', 'AEPC', 'https://www.aepc.org/events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each event.'),
  (251, 'EAPD Congress and Interim Seminar', 'EAPD', 'https://www.eapd.eu/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Meetings announced as posts.'),
  (252, 'EAHAD Annual Congress', 'EAHAD', 'https://eahadcongress.com/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress a year on its own site.'),
  (253, 'ECNP Congress and Meetings', 'ECNP', 'https://www.ecnp.eu/meetings/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Congress plus two smaller meetings; closed workshops are left out.'),
  (254, 'EFP EuroPerio and Master Clinic', 'EFP', 'https://www.efp.org/news-events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'EuroPerio and the Perio Master Clinic.'),
  (255, 'ESPEN Congress', 'ESPEN', 'https://espencongress.com/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress a year on its own site.'),
  (256, 'ESSO Congress and Courses', 'ESSO', 'https://www.essoweb.org/courses/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each course; the congress has its own site. Full courses are left out.'),
  (257, 'ESO Conference and Courses', 'ESO', 'https://eso-stroke.org/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each event; the conference has its own registration page.'),
  (258, 'E-AHPBA Congress', 'E-AHPBA', 'https://www.eahpbacongress.org/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress every two years on its own site.'),
  (259, 'European Congress of Clinical Neurophysiology', 'ECCN', 'https://eccn.ifcn.info/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress on its own site.'),
  (260, 'PReS Congress', 'PReS', 'https://www.pres.eu/pres2027/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress a year.'),
  (261, 'EAACI Congress and Skin Allergy Meeting', 'EAACI', 'https://eaaci.org/events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'A small site for each meeting; schools for chosen applicants are left out.'),
  (262, 'EAPC World Congress and Webinars', 'EAPC', 'https://eapcnet.eu/congress', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Booking site asks for a human check, so it is linked and never read.'),
  (263, 'EASO Congress on Obesity and Events', 'EASO', 'https://easo.org/courses-and-events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Congress on its own site; other events as posts.'),
  (264, 'European Congress of Cytology', 'EFCS', 'https://cytology2027.eu/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress a year on its own site.'),
  (265, 'EHS Congress and Hernia Courses', 'EHS', 'https://europeanherniasociety.eu/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each event; endorsed meetings of other societies are left out.'),
  (266, 'ESVS Workshops and Journal Clubs', 'ESVS', 'https://esvs.org/events-esvs/', 'course', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each event; the annual meeting is listed already.'),
  (267, 'ESH Annual Meeting', 'ESH', 'https://www.eshonline.org/meetingsevents/annual-meeting/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'This year''s meeting on its own site, the next on the society''s.'),
  (268, 'European Congress on Tropical Medicine and International Health', 'FESTMIH', 'https://ectmih2027.eu/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress every two years.')
ON CONFLICT (id) DO NOTHING;
