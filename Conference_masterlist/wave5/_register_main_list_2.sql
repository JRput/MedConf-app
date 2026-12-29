-- Masterlist v2, main list, UK and Ireland, twelve societies: 225-236, all active. Idempotent.
INSERT INTO public.scraper_sources (id, source_name, society, base_url, default_event_type, pagination_type, pagination_template, max_pages_hint, detail_is_multipage, active, extraction_instructions) VALUES
  (225, 'BASO Conference and Courses', 'BASO', 'https://www.baso.org.uk/events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Year calendar, plus the association''s own conference from the home page. The breast surgeons'' conference is listed from their own page.'),
  (226, 'BASHH Courses and Meetings', 'BASHH', 'https://www.bashh.org/professionals/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Year calendar with ticket tables. Members-only online meetings are left out.'),
  (227, 'BAHNO Annual Meeting and Study Days', 'BAHNO', 'https://bahno.org.uk/news_and_events/events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'UK rows of the calendar, plus the annual meeting from the home page.'),
  (228, 'BAOMS Annual Meeting and Courses', 'BAOMS', 'https://www.baoms.org.uk/education/events_and_courses', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'UK rows of the calendar; events listed from their own organisers are left out.'),
  (229, 'PCCS Conferences', 'PCCS', 'https://pccsuk.org/events', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Free meetings. An event waits when its page names two different dates.'),
  (230, 'BCCA Annual Conference and Courses', 'BCCA', 'https://www.bcca-uk.org/events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'One page. Booking sites are linked, not read.'),
  (231, 'BMUS Study Days', 'BMUS', 'https://www.bmus.org/mediacentre/events/', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'A page for each study day, plus partners'' events.'),
  (232, 'BSH Heart Failure Meetings', 'BSH Heart Failure', 'https://members.bsh.org.uk/events', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Public calendar of the member site, drawn by scripts. BSH alone is the haematologists'' code.'),
  (233, 'BSP Conference, Webinars and Courses', 'BSP', 'https://www.bsperio.org.uk/events/bsp-event-calendar', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'The society''s calendar and its list of independent UK courses. Prices are stored with VAT.'),
  (234, 'ICO Meetings', 'ICO', 'https://www.eyedoctors.ie/news-events/', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'Irish and UK eye meetings; overseas congresses are left out.'),
  (235, 'PCDS Courses and Annual Conference', 'PCDS', 'https://www.pcds.org.uk/events/all-events', 'mixed', 'single_page', NULL, 1, FALSE, TRUE, 'Title, day and town. The booking site asks for a human check: linked, not read.'),
  (236, 'UKSMO Conference and Webinars', 'UKSMO', 'https://www.theacp.org.uk/calendar1', 'conference', 'single_page', NULL, 1, FALSE, TRUE, 'One calendar page with a table for each year.')
ON CONFLICT (id) DO NOTHING;
