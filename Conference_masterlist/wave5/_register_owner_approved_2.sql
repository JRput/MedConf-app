-- Masterlist v2, tenth set: societies whose terms restrict reuse; the owner decided on 2026-12-29 to add them. Idempotent.
INSERT INTO public.scraper_sources (id, source_name, society, base_url, default_event_type, pagination_type, pagination_template, max_pages_hint, detail_is_multipage, active, extraction_instructions) VALUES
  (278, 'ESPGHAN Annual Meeting', 'ESPGHAN', 'https://espghancongress.org/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress a year on a site of its own.'),
  (279, 'ESTS Annual Meeting', 'ESTS', 'https://estsmeeting.com/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress a year; three booking periods.'),
  (280, 'IFSO European Chapter Congress', 'IFSO-EC', 'https://ifso-ec2027.com/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress a year; three booking periods.'),
  (281, 'ASBrS Meetings and Courses', 'ASBrS', 'https://www.breastsurgeons.org/meeting/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Events page; each event has its own fees page.'),
  (282, 'SIR Meetings', 'SIR', 'https://www.sirweb.org/education/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Meetings page; fees from the event page.'),
  (283, 'CIS Annual Meeting', 'CIS', 'https://clinimmsoc.org/CIS/Meetings.htm', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One meeting a year on a site of its own.'),
  (284, 'NASS Annual Meeting and Spine Across the Sea', 'NASS', 'https://www.spine.org/AM', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Two meetings, a page each.'),
  (285, 'EUPHA Webinars and European Public Health Conference', 'EUPHA', 'https://eupha.org/events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Webinars on its events page; the conferences on ephconference.eu.'),
  (286, 'CIRSE Congresses and ESIR Courses', 'CIRSE', 'https://www.cirse.org/onsite/event-calendar/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each congress and course; UK rows of its calendar.'),
  (287, 'ESRA Congress and Workshops', 'ESRA', 'https://esraeurope.org/meetings/?meeting_type=esra-events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Events page and event pages.'),
  (288, 'ETA Annual Meeting', 'ETA', 'https://www.eurothyroid.com/event-list.html', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Event list; other societies left out.'),
  (289, 'NCCN Conferences and Tumor Boards', 'NCCN', 'https://www.nccn.org/education-research/educational-events-and-programs/calendar-of-events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Calendar lines that earn credit.'),
  (290, 'ACR Institute for Radiologic Pathology Courses', 'ACR Radiology', 'https://www.acr.org/Education-and-CME/ACR-Institute-for-Radiologic-Pathology/Categorical-Courses', 'course', 'single_page', NULL, 1, FALSE, TRUE, 'Six course pages, two rounds a year each.'),
  (292, 'IUSTI World Congresses', 'IUSTI', 'https://iusti.org/events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Events page; each congress has a site of its own.'),
  (293, 'ASiT Conference and Courses', 'ASiT', 'https://asit.org/events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Event cards; courses for members only left out.'),
  (294, 'PCRS Conference and Events', 'PCRS', 'https://www.pcrs-uk.org/events', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Events page and conference page.'),
  (295, 'RCPI CPD Events', 'RCPI', 'https://www.rcpi.ie/Calendar/calendar?Type=CPDEvents', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'CPD events calendar; booking pages on Cvent.'),
  (297, 'Irish Thoracic Society Events', 'ITS', 'https://irishthoracicsociety.com/events-list/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Event cards, own and external.'),
  (298, 'British Pain Society Events Calendar', 'British Pain Society', 'https://www.britishpainsociety.org/mediacentre/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Events of others in the UK and Ireland.'),
  (299, 'BASS Webinars', 'BASS', 'https://spinesurgeons.ac.uk/Events', 'webinar', 'single_page', NULL, 1, FALSE, TRUE, 'Upcoming events; BritSpine comes from its own site.'),
  (300, 'ACTACC Annual Meeting and Courses', 'ACTACC', 'https://actacc.org/education/meetings-calendar', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Meetings calendar and the annual meeting''s pages.')
ON CONFLICT (id) DO NOTHING;
