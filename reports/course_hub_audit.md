# Course-hub audit (R5), 2026-12-05

Scope: every registered extractor (`EXTRACTOR_REGISTRY`, 166 ids) checked for the frozen-date / wrongly-archived bug. Production was read-only (service key, select only). Page checks used the default UA, robots.txt, 1 request per second, plain HTML only (no JS render).

## Method

- `scraper._compute_listing_hash` hashes title, start_date, end_date, start_time, is_sold_out, location_hint and the first 300 chars of description_hint. A shell with none of these changing never triggers a re-detail.
- Shell builders were read per extractor (AST scan of every dict that carries `booking_url`, then manual reading). A shell carries a changing date only if `start_date` is filled from the listing; `date_raw`, `_dates`, `_meta` and similar keys are NOT hashed.
- Production: live, archived, past-start-but-not-archived (0 for every source), archived-but-still-listed rows, `course_sessions` counts. Spot-checks fetched the stored `source_url` of archived rows and looked for dates after 2026-12-05.

## Per-source summary (requested sources + every source with an action)

| id | source | shell date fields in hash | hash-safe | live / archived | sessions (future) | wrongly archived (page shows later date) | action |
|---|---|---|---|---|---|---|---|
| 5 | RCSEng courses | none (start_date/end_date/location None) | NO | 36 / 21 | 216 (119) | A: 13 of 15 archived rows checked | ALWAYS_REDETAIL = True |
| 22 | ESGO courses | none hashed (shell has `date_raw`, not `start_date`) | NO (reschedule invisible) | 1 / 3 | 0 (0) | none seen (1 archived row checked, no later date) | ALWAYS_REDETAIL = True (cheap, 4 rows) |
| 24 | ALSG | none (start_date None, one shell per course type) | NO | 13 / 1 | 139 (108) | none seen (1 archived row, page shows no later date) | ALWAYS_REDETAIL = True (13 live rows each hold 100+ sessions) |
| 25 | RCPSG | none (description_hint only) | NO | 56 / 40 | 35 (24) | A: 23 of 35 archived rows checked | ALWAYS_REDETAIL = True |
| 28 | RCSEd | none hashed that changes (location/description only) | NO | 48 / 46 | 2 (0) | A: 7 of 25 archived rows checked | ALWAYS_REDETAIL = True |
| 29 | Resus (R2 ticket) | none (start_date None) | NO | 15 / 7 | 520 (370) | A: 6 of 7 archived rows | not edited here (resus.py is the R2 ticket) |
| 6 | RCEM events | none (title+URL+category) | NO | 8 / 33 | 0 (0) | B: 5 of 30 archived rows checked | ALWAYS_REDETAIL = True (shared RCEMExtractor, also 7, 8) |
| 7 | RCEM on-demand | none; start_date = access deadline, which moves | NO | 22 / 10 | 0 (0) | B: 2 of 10 (3753, 583) | same class as 6 |
| 8 | RCEM Annual Conf | none (single shell) | NO | 1 / 0 | 0 (0) | none | same class as 6 (1 shell) |
| 9 | RCOG events | none (title+URL+category) | NO | 14 / 45 | 0 (0) | B: 1 of 30 (701, rescheduled) | ALWAYS_REDETAIL = True (shared RCOGExtractor, also 10) |
| 10 | RCOG World Congress | none (single shell) | NO | 1 / 0 | 0 (0) | none | same class as 9 (1 shell) |
| 34 | FOM | start_date, end_date, description_hint from card | YES | 0 / 2 | 1 (0) | none (2 archived rows checked, no later date) | none |
| 44 | MDDUS | start_date per card; one row per dated event | YES | 32 / 25 | 0 (0) | not checkable (403 to default UA); rows are one-per-date | none |
| 45 | MDU | start_date = earliest upcoming date from API `dates` | YES for the date; later sessions beyond the first only refresh when the first passes | 0 / 5 | 5 (0) | none (3 checked; pages need JS, empty HTML) | none |
| 71 | Derma Medical | start_date = first session on the product page | YES for the date; later sessions refresh only when the first passes | 13 / 1 | 123 (122) | none (1 archived row, fetch refused) | none |
| 76 | Ultrasound Site | start_date/end_date per dated product (one row per date) | YES | 7 / 5 | 0 (0) | none (archived pages list other dates as separate rows) | none |
| 82 | ATACC | start_date = first dated product | YES for the date; later sessions as for 71 | 2 / 0 | 5 (5) | none (no archived rows) | none |
| 83 | Interface Aesthetics | start_date = first upcoming session | YES for the date; later sessions as for 71 | 10 / 0 | 107 (107) | none (no archived rows) | none |
| 155 | BCS | start_date per card (one row per dated course) | YES | 6 / 3 | 0 (0) | none (3 checked, no later date) | none |

Sources 1-4 (generic DOM walker: the card carries `start_date`), 12, 14-21, 23, 26, 39 and the other single-flagship shells (RCR 11, ASCO 15, SABCS 20, ESGO 21, SITC 23) were sampled (3 archived rows each, 21 sources, 60 pages): no archived row showed a later date for the same event (RCP 4 and RCPath 26 matches were site-wide banners and menus, RCEM/RCOG matches are listed above). These are title+URL shells too, so they stay hash-blind to a reschedule; no evidence of harm, left unchanged. 14 BTOG, 16 ASCO, 11 RCR, 18 AACR and 6 returned non-200 to the default UA for some rows.

## Wrongly-archived suspects (page shows a later date; foreman re-runs these sources after the pipeline lands)

### Course hubs (sources 5, 25, 28, 29)

| source | row id | stored dates | stored sessions | later date on the page | evidence URL |
|---|---|---|---|---|---|
| 5 | 501 | 2026-10-21 to 2026-10-22 | 17 | 2026-12-08 (+27 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/advanced-trauma-life-support-atls-instructor-course-11e/ |
| 5 | 502 | 2026-10-10 to 2026-10-11 | 41 | 2026-12-12 (+104 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/advanced-trauma-life-support-atls-provider-course-11e/ |
| 5 | 503 | 2026-11-28 to 2026-11-28 | 7 | 2027-01-09 (+18 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/advanced-trauma-life-support-atls-reverification-course-11e/ |
| 5 | 512 | 2026-10-09 to 2026-10-10 | 45 | 2026-12-07 (+78 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/basic-surgical-skills-bss-course-07e/ |
| 5 | 513 | 2026-10-17 to 2026-10-18 | 36 | 2026-12-13 (+55 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/care-of-the-critically-ill-surgical-patient-ccrisp-provider-course-05e/ |
| 5 | 515 | 2026-12-01 to 2026-12-02 | 4 | 2027-01-25 (+5 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/core-skills-in-laparoscopic-surgery/ |
| 5 | 516 | 2026-11-02 to 2026-11-03 | 2 | 2027-01-27 (+3 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/definitive-surgical-trauma-skills-dsts/ |
| 5 | 524 | 2026-10-08 to 2026-10-09 | 5 | 2026-12-26 (+5 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/intermediate-skills-in-laparoscopic-surgery/ |
| 5 | 533 | 2026-10-19 to 2026-10-19 | 1 | 2026-12-11 (+3 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/pbas-online-learning-v2/ |
| 5 | 537 | 2026-10-21 to 2026-10-21 | 5 | 2027-01-28 (+6 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/prehospital-and-emergency-department-resuscitative-thoracotomy/ |
| 5 | 543 | 2026-10-31 to 2026-10-31 | 14 | 2027-01-07 (+17 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/surgical-skills-for-students-and-health-professionals/ |
| 5 | 544 | 2026-11-30 to 2026-11-30 | 1 | 2026-12-28 (+0 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/systematic-training-in-acute-illness-recognition-and-treatment-start/ |
| 5 | 547 | 2026-12-04 to 2026-12-04 | 3 | 2026-12-08 (+4 more) | https://www.rcseng.ac.uk/education-and-exams/courses/search/training-the-trainers-developing-teaching-skills/ |
| 25 | 1185 | 2026-09-11 to 2026-09-11 | 0 | 2027-01-27 (+1 more) | https://rcpsg.ac.uk/education/glasgow-gastro-conference |
| 25 | 1197 | 2026-10-08 to 2026-10-08 | 0 | 2027-09-20 (+1 more) | https://rcpsg.ac.uk/education/faculty-of-travel-medicine-annual-conference |
| 25 | 1203 | 2026-10-22 to 2026-10-23 | 0 | 2027-01-27 (+1 more) | https://rcpsg.ac.uk/education/medicine24conference |
| 25 | 1206 | 2026-10-30 to 2026-10-30 | 0 | 2027-03-04 (+1 more) | https://rcpsg.ac.uk/education/annual-dental-conference |
| 25 | 1349 | 2026-08-27 to 2026-08-27 | 0 | 2027-02-25 (+1 more) | https://rcpsg.ac.uk/education/renal-biopsy-cadaver-course |
| 25 | 1355 | 2026-09-09 to 2026-09-09 | 0 | 2027-01-27 (+0 more) | https://rcpsg.ac.uk/education/focus-on-cardiology-for-paces-candidates-course |
| 25 | 1363 | 2026-09-22 to 2026-09-22 | 0 | 2026-12-08 (+4 more) | https://rcpsg.ac.uk/education/emerging-leaders |
| 25 | 1364 | 2026-09-23 to 2026-09-23 | 0 | 2027-02-05 (+0 more) | https://rcpsg.ac.uk/education/surgical-approaches-to-the-upper-limb-for-trauma |
| 25 | 1368 | 2026-10-02 to 2026-10-02 | 0 | 2027-03-23 (+0 more) | https://rcpsg.ac.uk/education/practical-advice-for-new-consultants |
| 25 | 1369 | 2026-10-05 to 2026-10-05 | 0 | 2027-03-04 (+0 more) | https://rcpsg.ac.uk/education/mfds-part-two-preparation-course |
| 25 | 1380 | 2026-10-19 to 2026-10-19 | 3 | 2026-12-15 (+4 more) | https://rcpsg.ac.uk/education/basic-laparoscopic-skills-course |
| 25 | 1382 | 2026-10-21 to 2026-10-21 | 0 | 2027-06-08 (+0 more) | https://rcpsg.ac.uk/education/introduction-to-mentoring |
| 25 | 1383 | 2026-10-22 to 2026-10-23 | 2 | 2027-01-29 (+2 more) | https://rcpsg.ac.uk/education/basic-surgery-cadaver-skills |
| 25 | 1384 | 2026-10-22 to 2026-10-23 | 3 | 2026-12-15 (+4 more) | https://rcpsg.ac.uk/education/basic-surgical-skills-course |
| 25 | 1385 | 2026-10-27 to 2026-10-27 | 2 | 2027-02-25 (+2 more) | https://rcpsg.ac.uk/education/procedural-skills-for-medical-trainees |
| 25 | 1387 | 2026-10-28 to 2026-10-28 | 0 | 2027-03-23 (+0 more) | https://rcpsg.ac.uk/education/the-college-leadership-lectures |
| 25 | 1402 | 2026-11-06 to 2026-11-06 | 0 | 2026-12-08 (+4 more) | https://rcpsg.ac.uk/education/msk-podiatry-in-practice-case-stations-and-clinical-skills-course |
| 25 | 1403 | 2026-11-11 to 2026-11-12 | 2 | 2027-03-18 (+1 more) | https://rcpsg.ac.uk/education/advanced-surgery-cadaver-skills |
| 25 | 1404 | 2026-11-13 to 2026-11-13 | 0 | 2027-03-23 (+0 more) | https://rcpsg.ac.uk/education/shaping-the-future-nhs-leadership-for-an-ai-empowered-workforce |
| 25 | 1405 | 2026-11-18 to 2026-11-19 | 0 | 2027-01-28 (+2 more) | https://rcpsg.ac.uk/education/surgical-skills-for-the-emergency-department-resuscitation-room |
| 25 | 1409 | 2026-11-26 to 2026-11-27 | 0 | 2027-06-08 (+0 more) | https://rcpsg.ac.uk/education/breast-reconstruction-cadaveric-course |
| 25 | 1410 | 2026-12-03 to 2026-12-04 | 0 | 2027-03-04 (+0 more) | https://rcpsg.ac.uk/education/endodontic-microsurgery-masterclass |
| 25 | 1418 | 2026-11-16 to 2026-11-17 | 3 | 2027-01-12 (+1 more) | https://rcpsg.ac.uk/education/care-of-the-critically-ill-surgical-patient-CCrISP |
| 28 | 1457 | 2026-11-25 to 2026-11-25 | 0 | 2027-03-10 (+2 more) | https://services.rcsed.ac.uk/events-courses/advanced-trauma-life-support-atls/ |
| 28 | 1470 | 2026-12-01 to 2026-12-03 | 0 | 2027-01-14 (+11 more) | https://services.rcsed.ac.uk/events-courses/course-details-basic-surgical-skills/ |
| 28 | 1483 | 2026-11-10 to 2026-11-10 | 0 | 2027-03-01 (+7 more) | https://services.rcsed.ac.uk/events-courses/foundations-in-dental-leadership-fdl/ |
| 28 | 1484 | 2026-11-10 to 2026-11-10 | 0 | 2027-03-01 (+7 more) | https://services.rcsed.ac.uk/events-courses/foundations-in-surgical-leadership-fsl/ |
| 28 | 1494 | 2026-11-23 to 2026-11-23 | 0 | 2027-05-06 (+0 more) | https://services.rcsed.ac.uk/events-courses/laparoscopic-skills-in-emergency-surgery/ |
| 28 | 1501 | 2026-10-19 to 2026-10-23 | 0 | 2027-03-05 (+3 more) | https://services.rcsed.ac.uk/events-courses/course-details-non-technical-skills-for-surgeons-notss/ |
| 28 | 1531 | 2026-10-29 to 2026-10-29 | 0 | 2027-02-22 (+2 more) | https://services.rcsed.ac.uk/events-courses/training-the-trainers-trainer-development-course/ |
| 29 | 1535 | 2026-10-31 to 2026-11-01 | 49 | 2026-12-08 (+0 more) | https://www.resus.org.uk/training-courses/adult-life-support/als-2-day-course-advanced-life-support |
| 29 | 1537 | 2026-11-02 to 2026-11-02 | 31 | 2026-12-07 (+0 more) | https://www.resus.org.uk/training-courses/adult-life-support/als-recertification-advanced-life-support |
| 29 | 1539 | 2026-10-30 to 2026-10-30 | 199 | 2026-12-06 (+0 more) | https://www.resus.org.uk/training-courses/adult-life-support/e-als-advanced-life-support |
| 29 | 1544 | 2026-11-09 to 2026-11-10 | 14 | 2026-12-07 (+0 more) | https://www.resus.org.uk/training-courses/adult-life-support/oh-als-2-day-course-out-hospital-advanced-life-support-course |
| 29 | 1550 | 2026-11-03 to 2026-11-03 | 72 | 2026-12-08 (+0 more) | https://www.resus.org.uk/training-courses/newborn-life-support/nls-newborn-life-support |
| 29 | 1553 | 2026-10-31 to 2026-10-31 | 105 | 2026-12-09 (+0 more) | https://www.resus.org.uk/training-courses/paediatric-life-support/epals-european-paediatric-advanced-life-support |

Notes: for RCSEd (28) and RCPSG (25) a few hits may be dates of related courses; open the URL before repairing. Rows whose stored dates are already the last session (e.g. ALSG 1164, RCSEd 1517 and 1511) show no later date and are correctly archived.

### Reused / rescheduled single-event URLs (sources 6, 7, 9)

| source | row id | stored dates | stored sessions | later date on the page | evidence URL |
|---|---|---|---|---|---|
| 6 | 573 | 2026-06-26 to 2026-06-26 | 0 | 2027-02-05 (+0 more) | https://rcem.ac.uk/face-to-face-events/portfolio-pathway-applicants-training-day/ |
| 6 | 577 | 2026-07-09 to 2026-07-09 | 0 | 2027-04-09 (+0 more) | https://rcem.ac.uk/virtual-events/medical-humanities-in-em/ |
| 6 | 806 | 2025-09-24 to 2025-09-24 | 0 | 2027-07-01 (+0 more) | https://rcem.ac.uk/virtual-events/clinical-toxicology/ |
| 6 | 1045 | 2026-11-03 to 2026-11-03 | 0 | 2027-08-03 (+0 more) | https://rcem.ac.uk/virtual-events/leadership-in-the-ed/ |
| 6 | 1067 | 2026-11-11 to 2026-11-12 | 0 | 2027-08-11 (+0 more) | https://rcem.ac.uk/face-to-face-events/emsas-conference-2026/ |
| 7 | 583 | 2026-08-14 to 2026-08-14 | 0 | 2027-08-11 (+0 more) | https://rcem.ac.uk/on-demand/emsas-conference-2024-2/ |
| 7 | 3753 | 2026-08-14 to 2026-08-14 | 0 | 2027-08-05 (+0 more) | https://rcem.ac.uk/on-demand/em-educators-day-on-demand/ |
| 9 | 701 | 2026-10-15 to 2026-10-15 | 0 | 2026-12-10 (+0 more) | https://rcog.eventsair.com/chronic-pelvic-pain-2026/ |

Notes: RCEM 6 rows 1067, 1045, 806, 577 are on-demand pages whose access deadline now reads 2027 ("Available until ..."); row 573 is a re-run of an event at the same URL. RCOG 701 moved from 15 Oct to 10 Dec 2026.

## Extractors edited (one line each, comment cites this audit)

RCSEngCoursesExtractor (5), ESGOCoursesExtractor (22), ALSGExtractor (24), RCPSGExtractor (25), RCSEdExtractor (28), RCEMExtractor (6/7/8), RCOGExtractor (9/10). `resus.py` untouched.

Session sync applies to extractors whose detail returns `sessions`: 5, 24, 25, 28 (and 29). 6/7/8/9/10/22 return no sessions; only the parent dates refresh.

## Concerns

- Cost: RCPSG (96 rows, Playwright) and RCSEd (94 rows) now fetch every detail page nightly; expect several extra minutes in their CI groups.
- Sources 45, 71, 82, 83 refresh the parent date correctly but only refresh later sessions when the first session passes; opt in with the same one-line flag if nightly session sync is wanted (not done: the brief excludes sources with a changing shell date).
- Single-shell flagships (11, 15, 20, 21, 23) and BTOG/ESMO/AACR/ESTRO/CoSRH/RCPath are hash-blind to reschedules but showed no harm.
- Plain-HTML spot-checks cannot see JS-rendered dates (MDU 45, MDDUS 44 returned empty or 403), so those two are judged on code only.
