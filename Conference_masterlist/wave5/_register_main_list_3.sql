-- Masterlist v2, main list, UK and Ireland, thirteen more societies: 237-249, all active. Idempotent.
INSERT INTO public.scraper_sources (id, source_name, society, base_url, default_event_type, pagination_type, pagination_template, max_pages_hint, detail_is_multipage, active, extraction_instructions) VALUES
  (237, 'ACAMH Training Events', 'ACAMH', 'https://www.acamh.org/events/', 'course', 'single_page', NULL, 1, FALSE, TRUE, 'Everything online, several list pages, a ticket table on each event page.'),
  (238, 'BAPS Congress and Courses', 'BAPS', 'https://www.baps.org.uk/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Cards; UK events only. Events listed from their own organisers are left out.'),
  (239, 'BGCS Annual Meeting and Courses', 'BGCS', 'https://www.bgcs.org.uk/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'One block for each event. Hotel rooms on the annual meeting page are not tickets.'),
  (240, 'BOMSS Annual Scientific Meeting', 'BOMSS', 'https://bomss.org/events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each years meeting.'),
  (241, 'BSACI Conference and Training Days', 'BSACI', 'https://www.bsaci.org/education-and-events/calendar-of-events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Calendar table for each year, plus the next conference from its own site. Members-only webinars are left out.'),
  (242, 'BSCI/BSCCT Meetings and Courses', 'BSCI', 'https://bsci.org.uk/meetings-and-courses/meetings/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Five pages of boxes. Courses abroad are left out.'),
  (243, 'CGDent Events', 'CGDent', 'https://cgdent.uk/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each event. Places reserved for other groups are left out.'),
  (244, 'CPsychI Conferences', 'CPsychI', 'https://irishpsychiatry.ie/courses-events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Tables of events. Prices show after signing in only.'),
  (245, 'ILAE British Branch Meetings and Courses', 'ILAE British Branch', 'https://ilaebritish.org.uk/events-grid/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each event.'),
  (246, 'IAD Meetings', 'IAD', 'https://irishdermatologists.ie/events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Spring and autumn meetings.'),
  (247, 'IDA Annual Conference and Courses', 'IDA', 'https://dentist.ie/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Course cards, plus the annual conference from the home page.'),
  (248, 'Oxford Ophthalmological Congress', 'OOC', 'https://www.ooc.uk.com/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One congress a year; days of the next two are on the home page.'),
  (249, 'UKISCRS Congress and Cornea & Cataract Day', 'UKISCRS', 'https://www.ukiscrs.org.uk/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Two meetings a year, a page for each.')
ON CONFLICT (id) DO NOTHING;
