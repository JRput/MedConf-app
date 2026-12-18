# Contract pre-flight digest 20261218T172548Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 25 Royal College of Physicians and Surgeons of Glasgow | success | 87 | 40 | 43 | 4 | 0 | 10 | 0 | 79 | 0 |
| 26 Royal College of Pathologists | success | 137 | 122 | 15 | 0 | 0 | 28 | 0 | 46 | 0 |
| 27 Royal College of Psychiatrists | success | 110 | 94 | 9 | 0 | 7 | 52 | 0 | 44 | 0 |
| 28 Royal College of Surgeons of Edinburgh | success | 93 | 28 | 36 | 0 | 29 | 0 | 0 | 47 | 1 |
| 29 Resuscitation Council UK (Courses) | success | 22 | 22 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 34 FOM Conferences & Events | success | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 38 ASGBI | success | 3 | 1 | 0 | 0 | 2 | 1 | 0 | 0 | 1 |
| 39 College of Sexual and Reproductive Healthcare (CoSRH) | success | 5 | 2 | 3 | 0 | 0 | 0 | 0 | 6 | 0 |
| 43 International AIDS Society (IAS) Conferences | blocked | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| 45 MDU Learn and Develop | failed | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |

## Source 25 Royal College of Physicians and Surgeons of Glasgow

Status `success`.
Reason codes: fee_no_evidence 2, fee_not_ticket_section 4, location_city_as_venue 1, replaced 4, replaced_by_contract 59, specialty_fill_only 9

| field | removed | replaced | added |
|---|---|---|---|
| cpd_accredited | 0 | 0 | 1 |
| city | 0 | 0 | 1 |
| venue_name | 0 | 0 | 1 |
| region | 0 | 0 | 1 |
| country | 0 | 0 | 1 |
| event_format | 0 | 0 | 1 |
| start_date | 0 | 1 | 1 |
| end_date | 0 | 1 | 1 |
| abstract_open | 0 | 0 | 1 |
| is_sold_out | 0 | 0 | 1 |
| booking_url | 0 | 0 | 1 |
| organiser_url | 0 | 0 | 1 |
| schedule_type | 0 | 0 | 1 |
| archived | 0 | 0 | 1 |
| pricing_tiers | 59 | 0 | 61 |

- #-1 GI Anastomosis Techniques Course (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - city added: (empty) -> Glasgow
  - venue_name added: (empty) -> Royal College of Physicians and Surgeons of Glasgow
  - region added: (empty) -> Scotland
  - country added: (empty) -> United Kingdom
  - event_format added: (empty) -> in_person
  - start_date added: (empty) -> 2027-02-18
  - end_date added: (empty) -> 2027-02-18
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://rcpsg.ac.uk/education/gi-anastomosis-techniques-course
  - organiser_url added: (empty) -> https://rcpsg.ac.uk/education/gi-anastomosis-techniques-course
  - archived added: (empty) -> False
  - tiers 0 -> 2
    - inserted: GI Anastomosis Techniques Course · Members · £225 225.0 GBP
    - inserted: GI Anastomosis Techniques Course · Non-members · £325 325.0 GBP
- #1344 The Clinical Learning Environment
  - tiers 2 -> 2
    - deleted: Member 65.0 GBP [replaced_by_contract]
    - deleted: Non-member 105.0 GBP [replaced_by_contract]
    - inserted: Members · standard 65.0 GBP
    - inserted: Non-members · standard 105.0 GBP
- #1346 MRCS Part B Preparation Course
  - tiers 2 -> 2
    - deleted: Member 499.0 GBP [replaced_by_contract]
    - deleted: Non-member 550.0 GBP [replaced_by_contract]
    - inserted: Members £499 · Member · standard 499.0 GBP
    - inserted: Non-members £550 · Non-member · standard 550.0 GBP
- #1351 Training the Clinical Trainer
  - tiers 2 -> 2
    - deleted: Member 395.0 GBP [replaced_by_contract]
    - deleted: Non-member 495.0 GBP [replaced_by_contract]
    - inserted: Members £395 · Member · standard 395.0 GBP
    - inserted: Non-members £495 · Non-member · standard 495.0 GBP
- #1353 Royal College Advanced Certificate in Clinical Education
  - tiers 2 -> 2
    - deleted: Member 995.0 GBP [replaced_by_contract]
    - deleted: Non-member 1200.0 GBP [replaced_by_contract]
    - inserted: Members £995 · Member · Standard 995.0 GBP
    - inserted: Non-members £1200 · Non-member · Standard 1200.0 GBP
- #1354 Focus on Neurology for PACES Candidates
  - tiers 2 -> 2
    - deleted: Member 99.0 GBP [replaced_by_contract]
    - deleted: Non-member 140.0 GBP [replaced_by_contract]
    - inserted: Members £99 · Member · standard 99.0 GBP
    - inserted: Non-members £140 · Non-member · standard 140.0 GBP
- #1358 (empty)
  - start_date replaced: 2027-03-16 -> 2027-01-19 [replaced]
  - end_date replaced: 2027-03-16 -> 2027-05-26 [replaced]
  - schedule_type added: (empty) -> sessions
- #1360 Professional Development Certificate (PDC) in Travel Medicine
  - tiers 2 -> 2
    - deleted: fees Medically qualified participant 1305.0 GBP [replaced_by_contract]
    - deleted: Non-medically qualified participant 1097.0 GBP [replaced_by_contract]
    - inserted: Medically qualified participant 1370.0 GBP
    - inserted: Non-medically qualified participant 1150.0 GBP
- #1367 Developing the Clinical Trainer: Teaching Skills for Early Stage Trainees
  - tiers 2 -> 2
    - deleted: Member 110.0 GBP [replaced_by_contract]
    - deleted: Non-member 180.0 GBP [replaced_by_contract]
    - inserted: Member · Standard 110.0 GBP
    - inserted: Non-member · Standard 180.0 GBP
- #1369 MFDS Part 2 Preparation Course
  - tiers 2 -> 2
    - deleted: Member 240.0 GBP [replaced_by_contract]
    - deleted: Non-member 295.0 GBP [replaced_by_contract]
    - inserted: Members · Standard 240.0 GBP
    - inserted: Non-members · Standard 295.0 GBP
- #1371 Endoscopic Ear Surgery Cadaver Course
  - tiers 2 -> 2
    - deleted: Member 1000.0 GBP [replaced_by_contract]
    - deleted: Non-member 1100.0 GBP [replaced_by_contract]
    - inserted: Members £1000 · Member · standard 1000.0 GBP
    - inserted: Non-members £1100 · Non-member · standard 1100.0 GBP
- #1375 IMPACT
  - tiers 2 -> 2
    - deleted: Member 545.0 GBP [replaced_by_contract]
    - deleted: Non-member 725.0 GBP [replaced_by_contract]
    - inserted: Member · Standard 545.0 GBP
    - inserted: Non-member · Standard 725.0 GBP
- #1377 Emergency Head and Neck Surgery Cadaver Course
  - tiers 2 -> 2
    - deleted: Member 455.0 GBP [replaced_by_contract]
    - deleted: Non-member 555.0 GBP [replaced_by_contract]
    - inserted: Members £455 · Member · Standard 455.0 GBP
    - inserted: Non-members £555 · Non-member · Standard 555.0 GBP
- #1385 Procedural Skills for Medical Trainees
  - tiers 2 -> 2
    - deleted: Member 200.0 GBP [replaced_by_contract]
    - deleted: Non-member 250.0 GBP [replaced_by_contract]
    - inserted: Members £200 · Member · standard 200.0 GBP
    - inserted: Non-members £250 · Non-member · standard 250.0 GBP
- #1403 Advanced Surgery Cadaver Skills (ASiCS)
  - tiers 2 -> 2
    - deleted: Member 655.0 GBP [replaced_by_contract]
    - deleted: Non-member 735.0 GBP [replaced_by_contract]
    - inserted: Member · Member 655.0 GBP
    - inserted: Non-Member · Non-Member 735.0 GBP
- #1419 Head and Neck Dissection Course
  - tiers 2 -> 2
    - deleted: Member 700.0 GBP [replaced_by_contract]
    - deleted: Non-member 785.0 GBP [replaced_by_contract]
    - inserted: Member: £700.00 700.0 GBP
    - inserted: Non-member: £785.00 785.0 GBP
- #1426 Principles of Casting for Orthopaedic Trainees Course
  - tiers 2 -> 2
    - deleted: Member 149.0 GBP [replaced_by_contract]
    - deleted: Non-member 199.0 GBP [replaced_by_contract]
    - inserted: Members £149.00 · Members · Standard 149.0 GBP
    - inserted: Non-members £199.00 · Non-members · Standard 199.0 GBP
- #1428 Essentials of Local Anaesthesia in Podiatry
  - tiers 2 -> 2
    - deleted: Member 149.0 GBP [replaced_by_contract]
    - deleted: Non-member 199.0 GBP [replaced_by_contract]
    - inserted: Members £149 · Member · Standard 149.0 GBP
    - inserted: Non-members £199 · Non-member · Standard 199.0 GBP
- #1433 Basic Orthopaedic Procedural Skills Course
  - tiers 2 -> 2
    - deleted: Member 149.0 GBP [replaced_by_contract]
    - deleted: Non-member 199.0 GBP [replaced_by_contract]
    - inserted: Members £149 · Member · standard 149.0 GBP
    - inserted: Non-members £199 · Non-member · standard 199.0 GBP
- #1455 MRCS PART B OSCE Exam Preparation
  - tiers 1 -> 1
    - deleted: Standard 80.0 GBP [replaced_by_contract]
    - inserted: All of this content for just £80 · Digital learning resource · Standard 80.0 GBP
- #1466 RCPSG Postgraduate Diploma in Travel Medicine
  - tiers 2 -> 2
    - deleted: Member 4545.0 GBP [replaced_by_contract]
    - deleted: Non-member 4545.0 GBP [replaced_by_contract]
    - inserted: Members · Postgraduate Diploma in Travel Medicine · Members 4545.0 GBP
    - inserted: Non-members · Postgraduate Diploma in Travel Medicine · Non-members 4545.0 GBP
- #1754 Ortho and Trauma ST Interview Preparation Course
  - tiers 2 -> 2
    - deleted: Member 95.0 GBP [replaced_by_contract]
    - deleted: Non-member 145.0 GBP [replaced_by_contract]
    - inserted: Members · Standard 95.0 GBP
    - inserted: Non-members · Standard 145.0 GBP
- #1756 Urology ST3 Interview Preparation Course
  - tiers 2 -> 2
    - deleted: Member 95.0 GBP [replaced_by_contract]
    - deleted: Non Member 145.0 GBP [replaced_by_contract]
    - inserted: Members · Member · Standard 95.0 GBP
    - inserted: Non Members · Non Member · Standard 145.0 GBP
- #1757 General Surgery ST3 Interview Preparation Course
  - tiers 2 -> 2
    - deleted: Member 95.0 GBP [replaced_by_contract]
    - deleted: Non-member 145.0 GBP [replaced_by_contract]
    - inserted: Members · standard 95.0 GBP
    - inserted: Non-members · standard 145.0 GBP
- #2093 Advanced Ear Surgery Dissection Course
  - tiers 2 -> 2
    - deleted: Member 600.0 GBP [replaced_by_contract]
    - deleted: Non-member 700.0 GBP [replaced_by_contract]
    - inserted: Members · Standard 600.0 GBP
    - inserted: Non-members · Standard 700.0 GBP
- #3132 Interactive Cardiology Conference
  - tiers 4 -> 4
    - deleted: Member 115.0 GBP [replaced_by_contract]
    - deleted: Non-member 220.0 GBP [replaced_by_contract]
    - deleted: Trainee 130.0 GBP [replaced_by_contract]
    - deleted: AHP 140.0 GBP [replaced_by_contract]
    - inserted: Member: £115 115.0 GBP
    - inserted: Non-member: £220 220.0 GBP
    - inserted: Trainee: £130 130.0 GBP
    - inserted: AHP: £140 140.0 GBP
- #3723 Scottish Bile Duct Stone MDT Summit
  - tiers 4 -> 4
    - deleted: Member 50.0 GBP [replaced_by_contract]
    - deleted: Non Member 70.0 GBP [replaced_by_contract]
    - deleted: AHP 60.0 GBP [replaced_by_contract]
    - deleted: Trainee 55.0 GBP [replaced_by_contract]
    - inserted: Member · £50 · standard 50.0 GBP
    - inserted: Non Member · £70 · standard 70.0 GBP
    - inserted: AHP · £60 · standard 60.0 GBP
    - inserted: Trainees · £55 · standard 55.0 GBP
- #3725 Mentorship Training Programme
  - tiers 2 -> 2
    - deleted: Member 415.0 GBP [replaced_by_contract]
    - deleted: Non-member 520.0 GBP [replaced_by_contract]
    - inserted: Members £415.00 · Member · standard 415.0 GBP
    - inserted: Non-members £520.00 · Non-member · standard 520.0 GBP
- #4042 Women in Health: The Power of Allyship
  - tiers 2 -> 2
    - deleted: Member 85.0 GBP [replaced_by_contract]
    - deleted: Non-member 135.0 GBP [replaced_by_contract]
    - inserted: Members £85 · Member · standard 85.0 GBP
    - inserted: Non-members £135 · Non-member · standard 135.0 GBP
- #4106 Women in Health: The Power of Allyship
  - tiers 2 -> 2
    - deleted: Member 85.0 GBP [replaced_by_contract]
    - deleted: Non-member 135.0 GBP [replaced_by_contract]
    - inserted: Members £85 · Member · standard 85.0 GBP
    - inserted: Non-members £135 · Non-member · standard 135.0 GBP

Stored values kept unconfirmed (nothing removed):
- #1397 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #1424 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #1453 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #1462 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1755 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #2629 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #3130 pricing_tiers: stored_tiers_kept_unconfirmed (evidence_miss_refusal, map_ai_fewer)
- #3518 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #3723 abstract_open: stored_value_kept_unconfirmed

## Source 26 Royal College of Pathologists

Status `success`.
Reason codes: fee_no_evidence 31, location_kept_fuller 3, replaced 2, replaced_by_contract 6, specialty_fill_only 2, url_listing_page 2

| field | removed | replaced | added |
|---|---|---|---|
| cpd_points | 0 | 0 | 2 |
| cpd_accredited | 0 | 0 | 2 |
| city | 0 | 0 | 2 |
| venue_name | 0 | 2 | 2 |
| region | 0 | 0 | 2 |
| country | 0 | 0 | 2 |
| event_format | 0 | 0 | 2 |
| start_date | 0 | 0 | 2 |
| end_date | 0 | 0 | 2 |
| abstract_open | 0 | 0 | 2 |
| is_sold_out | 0 | 0 | 2 |
| booking_url | 0 | 0 | 2 |
| organiser_url | 0 | 0 | 2 |
| archived | 0 | 0 | 2 |
| pricing_tiers | 3 | 0 | 2 |

- #-3 Advances in Molecular Pathology (NEW ROW)
  - cpd_points added: (empty) -> 7
  - cpd_accredited added: (empty) -> True
  - city added: (empty) -> London
  - venue_name added: (empty) -> 10 Union Street
  - region added: (empty) -> London
  - country added: (empty) -> United Kingdom
  - event_format added: (empty) -> in_person
  - start_date added: (empty) -> 2027-03-02
  - end_date added: (empty) -> 2027-03-02
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.rcpath.org/event/advances-in-molecular-pathology.html
  - organiser_url added: (empty) -> https://www.rcpath.org/event/advances-in-molecular-pathology.html
  - archived added: (empty) -> False
- #-2 Basics of Molecular Pathology Study Day (NEW ROW)
  - cpd_points added: (empty) -> 7
  - cpd_accredited added: (empty) -> True
  - city added: (empty) -> London
  - venue_name added: (empty) -> 10 Union Street
  - region added: (empty) -> London
  - country added: (empty) -> United Kingdom
  - event_format added: (empty) -> in_person
  - start_date added: (empty) -> 2027-03-01
  - end_date added: (empty) -> 2027-03-01
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.rcpath.org/event/basics-of-molecular-pathology-study-day.html
  - organiser_url added: (empty) -> https://www.rcpath.org/event/basics-of-molecular-pathology-study-day.html
  - archived added: (empty) -> False
- #1325 Pathology Study Day
  - venue_name replaced: The Christie NHS FT , Education Centre (Dept 17), Wilmslow Road, Manchester, M20 4BX, United Kingdom Also of Interest 21st Annual Sickle Cell & Thalassaemia Conference 07 October 2026 London UK Comple -> The Christie NHS FT , Education Centre (Dept 17), Wilmslow Road [replaced]
- #4183 Haematological Malignancy Diagnostic Service (HMDS) Course
  - venue_name replaced: King's College London -> King's College [replaced]
- #5986 52nd Topics in Infection
  - tiers 6 -> 3
    - deleted: RSTMH members · General 130.0 GBP [replaced_by_contract]
    - deleted: RSTMH members · Early Career and Retired 100.0 GBP [replaced_by_contract]
    - deleted: RSTMH members · Student and Lifetime 90.0 GBP [replaced_by_contract]
- #6029 Post ASH Highlights for Scotland
  - tiers 0 -> 2
    - inserted: Post ASH Highlights for Scotland · Consultant · £50 + VAT 60.0 GBP
    - inserted: Post ASH Highlights for Scotland · Resident Doctor, Nurse, AHP · £35 + VAT 42.0 GBP

Stored values kept unconfirmed (nothing removed):
- #1325 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #2877 pricing_tiers: stored_tiers_kept_unconfirmed
- #4183 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #4227 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #4509 pricing_tiers: stored_tiers_kept_unconfirmed
- #4579 pricing_tiers: stored_tiers_kept_unconfirmed
- #5984 pricing_tiers: stored_tiers_kept_unconfirmed
- #5985 pricing_tiers: stored_tiers_kept_unconfirmed

## Source 27 Royal College of Psychiatrists

Status `success`.
Reason codes: grid_label_conflict 10, normaliser_refused 1, replaced 2, replaced_by_contract 29, specialty_fill_only 2

| field | removed | replaced | added |
|---|---|---|---|
| cpd_points | 0 | 0 | 1 |
| cpd_accredited | 0 | 0 | 1 |
| event_format | 0 | 0 | 1 |
| start_date | 0 | 0 | 1 |
| end_date | 0 | 0 | 1 |
| abstract_open | 0 | 0 | 1 |
| is_sold_out | 0 | 0 | 1 |
| booking_url | 0 | 0 | 1 |
| organiser_url | 0 | 0 | 1 |
| archived | 0 | 0 | 1 |
| pricing_tiers | 21 | 0 | 39 |

- #-4 Medico-Legal Teaching for Residents in Forensic Psychiatry: Fitness to plead (NEW ROW)
  - cpd_points added: (empty) -> 3
  - cpd_accredited added: (empty) -> True
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-02-25
  - end_date added: (empty) -> 2027-02-25
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.rcpsych.ac.uk/events/conferences/detail/2027/02/25/default-calendar/medico-legal-teaching-for-residents-in-forensic-psychiatry--fitness-to-plead
  - organiser_url added: (empty) -> https://www.rcpsych.ac.uk/events/conferences/detail/2027/02/25/default-calendar/medico-legal-teaching-for-residents-in-forensic-psychiatry--fitness-to-plead
  - archived added: (empty) -> False
  - tiers 0 -> 8
    - inserted: Non-Member Fee 98.0 GBP
    - inserted: Consultant Member Fee 74.0 GBP
    - inserted: Residents in Higher Training Member Fee 56.0 GBP
    - inserted: SAS Psychiatrist Member Fee 56.0 GBP
    - inserted: Subsidised/Retired Member Fee 56.0 GBP
    - inserted: Residents in Core Training Member Fee 38.0 GBP
    - inserted: Student and Foundation Doctor Associate Fee 38.0 GBP
    - inserted: Allied Healthcare Professional Fee 38.0 GBP
- #1432 Faculty of Forensic Psychiatry Conference 2027
  - tiers 20 -> 20
    - deleted: Medical Student/Foundation Doctor associate fee · Wed 265.0 GBP [replaced_by_contract]
    - deleted: Medical Student/Foundation Doctor associate fee · Thur 265.0 GBP [replaced_by_contract]
    - deleted: Medical Student/Foundation Doctor associate fee · Fri half day 240.0 GBP [replaced_by_contract]
    - deleted: Medical Student/Foundation Doctor associate fee · Whole conference 470.0 GBP [replaced_by_contract]
    - deleted: Resident in Core Training Fee · Wed 265.0 GBP [replaced_by_contract]
    - deleted: Resident in Core Training Fee · Thur 265.0 GBP [replaced_by_contract]
    - deleted: Resident in Core Training Fee · Fri half day 240.0 GBP [replaced_by_contract]
    - deleted: Resident in Core Training Fee · Whole conference 490.0 GBP [replaced_by_contract]
    - deleted: Resident in Higher Training/Subsidised/SAS Fee · Wed 385.0 GBP [replaced_by_contract]
    - deleted: Resident in Higher Training/Subsidised/SAS Fee · Thur 385.0 GBP [replaced_by_contract]
    - deleted: Resident in Higher Training/Subsidised/SAS Fee · Fri half day 345.0 GBP [replaced_by_contract]
    - deleted: Resident in Higher Training/Subsidised/SAS Fee · Whole conference 590.0 GBP [replaced_by_contract]
    - deleted: Consultant Member Fee · Wed 415.0 GBP [replaced_by_contract]
    - deleted: Consultant Member Fee · Thur 415.0 GBP [replaced_by_contract]
    - deleted: Consultant Member Fee · Fri half day 375.0 GBP [replaced_by_contract]
    - deleted: Consultant Member Fee · Whole conference 640.0 GBP [replaced_by_contract]
    - deleted: Non-Member Fee · Wed 470.0 GBP [replaced_by_contract]
    - deleted: Non-Member Fee · Thur 470.0 GBP [replaced_by_contract]
    - deleted: Non-Member Fee · Fri half day 420.0 GBP [replaced_by_contract]
    - deleted: Non-Member Fee · Whole conference 690.0 GBP [replaced_by_contract]
    - inserted: Medical Student/Foundation Doctor associate fee · Student · Whole conference 470.0 GBP
    - inserted: Medical Student/Foundation Doctor associate fee · Student · Wed 265.0 GBP
    - inserted: Medical Student/Foundation Doctor associate fee · Student · Thur 265.0 GBP
    - inserted: Medical Student/Foundation Doctor associate fee · Student · Fri half day 240.0 GBP
    - inserted: Resident in Core Training Fee · Trainee · Whole conference 490.0 GBP
    - inserted: Resident in Core Training Fee · Trainee · Wed 265.0 GBP
    - inserted: Resident in Core Training Fee · Trainee · Thur 265.0 GBP
    - inserted: Resident in Core Training Fee · Trainee · Fri half day 240.0 GBP
    - inserted: Resident in Higher Training/Subsidised/SAS Fee · Trainee · Whole conference 590.0 GBP
    - inserted: Resident in Higher Training/Subsidised/SAS Fee · Trainee · Wed 385.0 GBP
    - inserted: Resident in Higher Training/Subsidised/SAS Fee · Trainee · Thur 385.0 GBP
    - inserted: Resident in Higher Training/Subsidised/SAS Fee · Trainee · Fri half day 345.0 GBP
    - inserted: Consultant Member Fee · Member · Whole conference 640.0 GBP
    - inserted: Consultant Member Fee · Member · Wed 415.0 GBP
    - inserted: Consultant Member Fee · Member · Thur 415.0 GBP
    - inserted: Consultant Member Fee · Member · Fri half day 375.0 GBP
    - inserted: Non-Member Fee · Non-member · Whole conference 690.0 GBP
    - inserted: Non-Member Fee · Non-member · Wed 470.0 GBP
    - inserted: Non-Member Fee · Non-member · Thur 470.0 GBP
    - inserted: Non-Member Fee · Non-member · Fri half day 420.0 GBP
- #1441 Faculty of Liaison Psychiatry Annual Conference 2027
  - tiers 0 -> 10
    - inserted: Non-Member one day early discounted rate 220.0 GBP
    - inserted: Non-Member whole conference early discounted rate 595.0 GBP
    - inserted: Consultant one day early discounted rate 200.0 GBP
    - inserted: Consultant whole conference early discounted rate 540.0 GBP
    - inserted: Resident in Core Training/Subsidised/Retired one day early discounted rate 110.0 GBP
    - inserted: Resident in Core Training/Subsidised/Retired whole conference early discounted rate 300.0 GBP
    - inserted: Resident in Higher Training/SAS Psychiatrist one day early discounted rate 150.0 GBP
    - inserted: Resident in Higher Training/SAS Psychiatrist whole conference early discounted rate 405.0 GBP
    - inserted: Student and FY Doctor one day early discounted rate 67.0 GBP
    - inserted: Student and FY Doctor whole conference early discounted rate 150.0 GBP
- #5988 EPSIG Trainee Engagement Event 2027 - Evolutionary Psychiatry: From Theory to Pr
  - tiers 2 -> 2
    - deleted: Non-Member 70.0 GBP [replaced_by_contract]
    - inserted: Non-Member 65.0 GBP

Stored values kept unconfirmed (nothing removed):
- #1432 abstract_deadline: stored_value_kept_unconfirmed
- #1432 city: stored_value_kept_unconfirmed
- #1436 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, map_grid_refused, map_ai_fewer)
- #1752 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)

## Source 28 Royal College of Surgeons of Edinburgh

Status `success`.
- FLAG: 29/93 = 31% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)
Reason codes: fee_label_not_ticket 1, fee_no_evidence 15, no_evidence 2, normaliser_refused 1, replaced_by_contract 20, specialty_fill_only 8

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 13 | 0 | 9 |

- #1469 Basic Skills in Paediatric Surgery
  - tiers 2 -> 2
    - deleted: Course Fee: &nbsp; 325.0 GBP [replaced_by_contract]
    - inserted: Course Fee 325.0 GBP
- #1470 Course Details - Basic Surgical Skills
  - tiers 2 -> 2
    - deleted: Course Fee for RCSEd Members/Affiliates: &nbsp; .00 527.0 GBP [replaced_by_contract]
    - inserted: Course Fee for RCSEd Members/Affiliates: .00 527.0 GBP
- #1491 Informed Consent: Sharing the Decision (ICONS)
  - tiers 5 -> 5
    - deleted: Course Fee (Trainee): &nbsp; - Available on request- please contact [email] 150.0 GBP [replaced_by_contract]
    - inserted: Course Fee (Trainee): - Available on request- please contact [email] 150.0 GBP
- #1505 Preparation Course for the Tri-Collegiate Membership in Special Care Dentistry E
  - tiers 1 -> 1
    - deleted: Course Fee: &nbsp; (flat rate) 45.0 GBP [replaced_by_contract]
    - inserted: Course Fee: (flat rate) 45.0 GBP
- #1512 RCSEd Mentor Development Programme
  - tiers 5 -> 1
    - deleted: Member 358.0 GBP [replaced_by_contract]
    - deleted: Member 65.0 GBP [replaced_by_contract]
    - deleted: Member 160.0 GBP [replaced_by_contract]
    - deleted: Member 230.0 GBP [replaced_by_contract]
    - deleted: Member 118.0 GBP [replaced_by_contract]
    - inserted: Course fee · No charge to attend 0.0 GBP
- #1516 So You Want to be a Vascular Surgeon?
  - tiers 1 -> 1
    - deleted: Course fee · From 10.0 GBP [replaced_by_contract]
    - inserted: Student · Standard 10.0 GBP
- #1529 The International Edinburgh MRCS OSCE Preparation Course
  - tiers 1 -> 1
    - deleted: Costs begin for this course at and may vary on location 350.0 GBP [replaced_by_contract]
    - inserted: MRCS OSCE Preparation Course · Delegates · From £350.00 350.0 GBP
- #1531 Training the Trainers: Trainer Development Course
  - tiers 2 -> 2
    - deleted: Course Fee for RCSEd Member/Fellow&nbsp; 446.0 GBP [replaced_by_contract]
    - inserted: Course Fee for RCSEd Member/Fellow 446.0 GBP
- #3646 Course Details - Oncoplastic Breast Surgery Course (Ajman University UAE)
  - tiers 1 -> 1
    - deleted: Course fee · From 0.0 GBP [replaced_by_contract]
    - inserted: Oncoplastic Breast Surgery Course · Delegate · Standard · From ££1115.00 1115.0 GBP

Stored values kept unconfirmed (nothing removed):
- #1447 city: stored_value_kept_unconfirmed
- #1447 event_format: stored_value_kept_unconfirmed
- #1447 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #1468 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #1469 venue_name: stored_value_kept_unconfirmed
- #1470 venue_name: stored_value_kept_unconfirmed
- #1471 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1483 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1484 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1486 city: stored_value_kept_unconfirmed
- #1486 event_format: stored_value_kept_unconfirmed
- #1486 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #1489 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1489 venue_name: stored_value_kept_unconfirmed
- #1490 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1490 venue_name: stored_value_kept_unconfirmed
- #1494 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1494 venue_name: stored_value_kept_unconfirmed
- #1496 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1497 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1501 city: stored_value_kept_unconfirmed
- #1501 venue_name: stored_value_kept_unconfirmed
- #1515 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1516 venue_name: stored_value_kept_unconfirmed
- #1518 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #1522 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #1522 venue_name: stored_value_kept_unconfirmed
- #1525 venue_name: stored_value_kept_unconfirmed
- #1526 venue_name: stored_value_kept_unconfirmed
- #1528 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #1528 venue_name: stored_value_kept_unconfirmed
- #1529 city: stored_value_kept_unconfirmed
- #1531 venue_name: stored_value_kept_unconfirmed
- #1932 city: stored_value_kept_unconfirmed
- #1932 event_format: stored_value_kept_unconfirmed
- #1932 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #2617 venue_name: stored_value_kept_unconfirmed
- #2618 city: stored_value_kept_unconfirmed
- #2618 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #2619 city: stored_value_kept_unconfirmed
- #2619 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #2619 venue_name: stored_value_kept_unconfirmed
- #2620 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #2620 venue_name: stored_value_kept_unconfirmed
- #2621 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #2621 venue_name: stored_value_kept_unconfirmed
- #3641 city: stored_value_kept_unconfirmed
- #3641 event_format: stored_value_kept_unconfirmed
- #3641 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #3644 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #4065 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set)

## Source 29 Resuscitation Council UK (Courses)

Status `success`.


## Source 34 FOM Conferences & Events

Status `success`. Error: listing verified empty: FOM listing page shows no upcoming events


## Source 38 ASGBI

Status `success`.
- FLAG: 4/3 = 133% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


## Source 39 College of Sexual and Reproductive Healthcare (CoSRH)

Status `success`.
Reason codes: replaced_by_contract 4, specialty_fill_only 2

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 4 | 0 | 4 |

- #4349 DCSRH Assessment Half Day Virtual
  - tiers 2 -> 2
    - deleted: CoSRH members 353.0 GBP [replaced_by_contract]
    - deleted: Non-members 353.0 GBP [replaced_by_contract]
    - inserted: Pricing · CoSRH members 353.0 GBP
    - inserted: Pricing · Non-members 353.0 GBP
- #4618 DCSRH Assessment Half Day Virtual
  - tiers 2 -> 2
    - deleted: CoSRH members 353.0 GBP [replaced_by_contract]
    - deleted: Non-members 353.0 GBP [replaced_by_contract]
    - inserted: Pricing · CoSRH members 353.0 GBP
    - inserted: Pricing · Non-members 353.0 GBP

## Source 43 International AIDS Society (IAS) Conferences

Status `blocked`. Error: blocked by anti-bot challenge (https://www.iasociety.org); No event cards extracted from listing
- FLAG: run status 'blocked'


## Source 45 MDU Learn and Develop

Status `failed`. Error: No event cards extracted from listing
- FLAG: run status 'failed'


