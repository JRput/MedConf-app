# Follow-up on the 48-source pricing test (2026-12-16)

Read-only. Every one of the 417 events below was opened live this evening (plain fetch, then a browser if no amounts showed), together with up to 4 fee/booking/registration links from the page. Nothing was saved and nothing was changed.

Amounts count as ticket fees only when they sit next to ticket words (fee, member, delegate, registration, rate, consultant, trainee...) and not next to cancellation, refund, parking, hotel, discount/save, membership subscription, advertising or sponsorship. Membership and shop pages are ignored.

## A. Why the 351 events were not read

Categories:
- **fees elsewhere**: ticket fees are on the site (on the event page itself, or on a linked fee/booking page) and the new way missed them.
- **genuinely none**: the page says the event is free, not yet priced ("registration opens..."), or it is a sign-up/application form.
- **none visible**: no fee on the event page or its booking links; most likely none published, but a booking system that hides prices until you log in or pick a ticket cannot be ruled out.
- **unclear**: the page could not be read, the prices may be in a PDF, or the outside booking site shows no prices to a reader.

**Totals:** fees elsewhere 147, genuinely none 45, none visible 131, unclear 28 (of 351).

**Main cause:** in 225 of the 351 the AI back-up reader was refused for its usage limit (8 GitHub groups ran at once on one key). 114 of the 147 'fees elsewhere' events are among them: the fees are printed on the page but the plain reader could not parse the layout and the AI could not be asked. A serial re-run (one source at a time) is under way to measure this.

| test's reason | events | fees elsewhere | genuinely none | none visible | unclear |
|---|---|---|---|---|---|
| no prices parsed | 162 | 96 | 23 | 39 | 4 |
| booking link not found | 116 | 32 | 20 | 60 | 4 |
| booking page for another event | 18 | 4 | 1 | 11 | 2 |
| page unreadable | 18 | 3 | 0 | 0 | 15 |
| section not found | 15 | 9 | 0 | 5 | 1 |
| fee link not found (ACEP) | 15 | 0 | 0 | 15 | 0 |
| other | 6 | 3 | 1 | 1 | 1 |
| bot check | 1 | 0 | 0 | 0 | 1 |

Where the missed fees are: on the event page itself 114, on a linked fee/booking page 33.

### Examples per reason

**no prices parsed**
- fees elsewhere: SAS Conference 2027 (Royal College of Surgeons of England) https://www.rcseng.ac.uk/news-and-events/events/calendar/sas-conference-2027/: printed on the event page itself | 85.0 | ed Kingdom View in Google Maps From £85 TBC CPD Points From £85 TBC CPD Points
- fees elsewhere: Dental Research Symposium: unlocking clinical research: fund (Royal College of Surgeons of England) https://www.rcseng.ac.uk/news-and-events/events/calendar/dental-research-symposium/: printed on the event page itself | 45.0 | ited Kingdom View in Google Maps From £45 5 CPD Points From £45 5 CPD Points B
- genuinely none: Winter meeting 2027: Urology updates in Salen (Royal Society of Medicine) https://www.rsm.ac.uk/events/urology/2026-27/urv04/: free | free RSM members
- genuinely none: Care of the Critically Ill Surgical Patient (CCrISP) (Royal College of Physicians and Surgeo) https://rcpsg.ac.uk/education/care-of-the-critically-ill-surgical-patient-CCrISP: sign-up / application form | application form
- none visible: MRCS Part B Preparation Course (Royal College of Physicians and Surgeo) https://rcpsg.ac.uk/education/mrcs-part-b-preparation-course: no fee visible on the page or its booking links
- none visible: IMPACT (Royal College of Physicians and Surgeo) https://rcpsg.ac.uk/education/impact: no fee visible on the page or its booking links
- unclear: Interview Skills Masterclass Part 2: Building Strong Answers (Royal College of Surgeons of England) https://www.rcseng.ac.uk/news-and-events/events/calendar/interview-skills-masterclass-january-2027/: outside booking site shows no prices to a reader: https://rcseng.eventsair.com/interview-skills-masterclass---
- unclear: International Women's Day Reception 2027 (Royal College of Surgeons of England) https://www.rcseng.ac.uk/news-and-events/events/calendar/international-womens-day-reception-2027/: outside booking site shows no prices to a reader: https://rcseng.eventsair.com/iwd-2027/iwd2027/Site/Register

**booking link not found**
- fees elsewhere: NSCLC Back to Basics: Getting ready for your first MDM (British Thoracic Oncology Group) https://btog.org/nsclc-back-to-basics-getting-ready-for-your-first-mdm/: printed on the event page itself | 75.0, 750.0 | do not attend on the day, then you will be charged a fee of £75 to cover the c / @btog.org Non-sponsor industry registration i
- fees elsewhere: EAU Talent Incubator Programme - Leadership & Communication (EAU (European Association of Urology) ) https://uroweb.org/education-events/eau-talent-incubator-programme: printed on the event page itself | 375.0, 480.0, 640.0, 805.0 | and inclusions Category EAU Member Non-EAU Member Urologist € 640 € 805 Resident / clusions Category EAU Member
- genuinely none: FPM Parliamentary Breakfast (FPM Events) https://www.fpm.org.uk/event/fpm-parliamentary-breakfast/: not yet published | TBC
- genuinely none: 42nd Annual EAU Congress (EAU (European Association of Urology) ) https://uroweb.org/education-events/42nd-annual-eau-congress: not yet published | Registration open 
- none visible: BTOG ESMO 2026 Update Webcast (British Thoracic Oncology Group) https://btog.org/btog-esmo-update-webinar/: no fee visible on the page or its booking links
- none visible: Beyond the Microscope: Skills that Strengthen Practice (Royal College of Pathologists) https://www.rcpath.org/event/beyond-the-microscope-skills-that-strengthen-practice-5.html: no fee visible on the page or its booking links
- unclear: Redefining sterilization for High tech Healthcare (Royal College of Pathologists) https://www.rcpath.org/event/redefining-sterilization-for-high-tech-healthcare.html: outside booking site shows no prices to a reader: https://qr1.me-qr.com/kivcnc6b
- unclear: Endometriosis Workshop - 11th February 2027 (ACPGBI Events) https://www.acpgbi.org.uk/events/1937/endometriosis_workshop_11th_february_2027: outside booking site shows no prices to a reader: https://forms.cloud.microsoft/Pages/ResponsePage.aspx?id=slT

**booking page for another event**
- fees elsewhere: Joint RSM Coloproctology Section President's Day & ACPGBI Ea (ACPGBI Events) https://www.acpgbi.org.uk/events/1914/joint_rsm_coloproctology_section_presidents_day_acpgbi_east_anglia_chapter_meeting: linked page 'Book online for this event' https://www.rsm.ac.uk/events/coloproctology/2026-27/cov03/ | 0.0, 44.0, 84.0, 141.0 | tor RSM Retired Fellow RSM Associate RSM Fellow RSM Student £0.00 £0.00 £0.00 £0 / M Retired Fellow RSM Associate R
- fees elsewhere: 17th International Conference on Pathology, Digital Patholog (EANM Calendar of Events) https://eanm.org/stec_event/17th-international-conference-on-pathology-digital-pathology-cancer/: linked page 'https://pathology.ucgconferenc' https://pathology.ucgconferences.com/registration | 30.0, 60.0, 100.0, 125.0, 300.0, 400.0 | ner Package — USD 150 Speaker/Poster/Delegate 1 Day Entry — USD 125 30 CME/CPD Cre / ate 1 Day Entr
- genuinely none: 2027 Trinational Congress of Nuclear Medicine (EANM Calendar of Events) https://eanm.org/stec_event/2027-trinational-congress-of-nuclear-medicine/: free | Free webinar
- none visible: CholeSafe 2 (ACPGBI Events) https://www.acpgbi.org.uk/events/1907/cholesafe_2: no fee visible on the page or its booking links
- none visible: 6th Caribbean Biomedical Research Days CBRD-2027 (EANM Calendar of Events) https://eanm.org/stec_event/6th-caribbean-biomedical-research-days-cbrd-2027/: no fee visible on the page or its booking links
- unclear: Chronic Lymphocytic Leukemia (CLL)  Basics Course 2027- From (Royal College of Pathologists) https://www.rcpath.org/event/chronic-lymphocytic-leukemia-cll-basics-course-2027-from-diagnosis-to-complex-management-day-1.html: outside booking site shows no prices to a reader: https://www.eventbrite.co.uk/e/the-complete-cll-course-basic
- unclear: Chronic Lymphocytic Leukemia (CLL) Basics Course 2027 From D (Royal College of Pathologists) https://www.rcpath.org/event/chronic-lymphocytic-leukemia-cll-basics-course-2027-from-diagnosis-to-complex-management-day-2.html: outside booking site shows no prices to a reader: https://www.eventbrite.co.uk/e/the-complete-cll-course-basic

**page unreadable**
- fees elsewhere: Post American Society of Haematology (ASH) Significant Highl (Royal College of Pathologists) https://www.rcpath.org/event/post-american-society-of-haematology-ash-significant-highlights-4.html: linked page 'Book Now' https://hartleytaylor.co.uk/ashj-registration/ | 90.0, 108.0, 110.0, 120.0, 132.0, 144.0 | ttendance 2-Day Attendance Single Day Attendance Consultant £160 + VAT (£192) £ / Day Attendance S
- fees elsewhere: Basic Science Research Skills in Surgery (Vascular Society) https://www.vascularsociety.org.uk/events/196/basic-science-research-skills-in-surgery: printed on the event page itself | 45.0, 90.0 | ity Medical School (afternoon; taxi transfer provided) Fee: £90 trainees / £45 / ool (afternoon; taxi transfer provided) Fee: £
- unclear: FCCS-Acute & Critical Care Physicians Foundation Bangladesh (SCCM Conference Calendar) https://sccm.org/education-center/conference-calendar#evt-1176cb981415: shared calendar page; the registration site shows no prices to a reader
- unclear: "From Trauma to Transformation: Insights on Ending the Epide (SCCM Conference Calendar) https://sccm.org/education-center/conference-calendar#evt-c9d0f1348967: shared calendar page; the registration site shows no prices to a reader

**section not found**
- fees elsewhere: EPALS (European Paediatric Advanced Life Support) Course (Resuscitation Council UK (Courses)) https://www.resus.org.uk/training-courses/paediatric-life-support/epals-european-paediatric-advanced-life-support: printed on the event page itself | 31.57, 35.89 | re; Resuscitation Council UK only charges the Course Centre £31.57 per Candidate / ges the Course Centre £31.57 per Candidate
- fees elsewhere: NLS (Newborn Life Support) Course (Resuscitation Council UK (Courses)) https://www.resus.org.uk/training-courses/newborn-life-support/nls-newborn-life-support: printed on the event page itself | 19.8, 31.57 | re; Resuscitation Council UK only charges the Course Centre £31.57 per Candidate / ges the Course Centre £31.57 per Candidate 
- none visible: ILSi (Immediate Life Support Instructor Course) (Resuscitation Council UK (Courses)) https://www.resus.org.uk/training-courses/instructor-courses/ilsi-immediate-life-support-instructor-course: no fee visible on the page or its booking links
- none visible: ILS (Immediate Life Support) Course (Resuscitation Council UK (Courses)) https://www.resus.org.uk/training-courses/adult-life-support/ils-immediate-life-support: no fee visible on the page or its booking links
- unclear: FEEL (Focused Echocardiography in Emergency Life Support) Co (Resuscitation Council UK (Courses)) https://www.resus.org.uk/training-courses/adult-life-support/feel-focused-echocardiography-emergency-life-support: maybe in a PDF: https://www.resus.org.uk/sites/default/files/2026-01/FEEL%20Programme%20final%20Jan%2014.pdf

**other**
- fees elsewhere: Taking the First Steps in Cardiovascular Research 2027 (British Cardiovascular Society (BCS)) https://bcs-taking-the-first-steps-in-cardiovascular-research-2027.eventsairsite.com/: printed on the event page itself | 56.0 | me a BCS member, you can do so on our website . BCS Members £56 Non BCS member / can do so on our website . BCS Members £56 Non BCS m
- fees elsewhere: BCS & Mayo Clinic Cardiology Review Course 2027 (British Cardiovascular Society (BCS)) https://bcs-bcs-mayo-clinic-cardiology-review-course-2027.eventsairsite.com: printed on the event page itself | 449.0, 499.0, 849.0, 898.0, 998.0, 1596.0 | cing ends: Monday 21st December 23:59 BCS Affiliate Members £499 Early Bird £44 / y 21st Decembe
- genuinely none: Virtual Town Hall Meeting with Dr Sheuli Porkess (FPM Events) https://www.fpm.org.uk/event/virtual-town-hall-meeting-with-dr-sheuli-porkess-3/: free | free members
- none visible: BCS Annual Conference 2027 (British Cardiovascular Society (BCS)) https://britishcardiovascularsociety.org.uk/annual-conference/: no fee visible on the page or its booking links
- unclear: From Recommendation to Routine: Implementing the New ESC Car (British Cardiovascular Society (BCS)) https://bcs-bcsbacpr-webinar.eventsairsite.com/: outside booking site shows no prices to a reader: https://bcs.eventsair.com/from-recommendation-to-routine-imp

**bot check**
- unclear: ARVO Annual Meeting 2027 (ARVO Annual Meeting) https://www.arvo.org/annual-meeting/registration: page could not be read (browser)

**fee link not found (ACEP)**
- none visible: The Nuts and Bolts of Physician Reimbursement (ACEP Event Calendar) https://www.acep.org/master-calendar/the-nuts-and-bolts-of-physician-reimbursement: no fee visible on the page or its booking links
- none visible: EMTALA 201 - Cruising the regulatory roads (ACEP Event Calendar) https://www.acep.org/master-calendar/emtala-201---cruising-the-regulatory-roads: no fee visible on the page or its booking links

### Per source

| id | source | not read | fees elsewhere | genuinely none | none visible | unclear |
|---|---|---|---|---|---|---|
| 28 | Royal College of Surgeons of Edinburgh | 15 | 15 | 0 | 0 | 0 |
| 27 | Royal College of Psychiatrists | 15 | 14 | 1 | 0 | 0 |
| 3 | Royal Society of Medicine | 13 | 12 | 1 | 0 | 0 |
| 58 | British Society for Haematology (BSH) | 15 | 11 | 0 | 4 | 0 |
| 50 | EAU (European Association of Urology)  | 14 | 10 | 2 | 2 | 0 |
| 29 | Resuscitation Council UK (Courses) | 15 | 9 | 0 | 5 | 1 |
| 25 | Royal College of Physicians and Surgeo | 15 | 8 | 2 | 5 | 0 |
| 7 | Royal College of Emergency Medicine (O | 7 | 7 | 0 | 0 | 0 |
| 83 | Interface Aesthetics Courses | 7 | 7 | 0 | 0 | 0 |
| 119 | HIS | 13 | 7 | 2 | 4 | 0 |
| 122 | BASL | 6 | 6 | 0 | 0 | 0 |
| 60 | ERS - European Respiratory Society eve | 11 | 5 | 3 | 3 | 0 |
| 117 | Vascular Society | 13 | 5 | 1 | 6 | 1 |
| 51 | EANM Calendar of Events | 12 | 3 | 1 | 8 | 0 |
| 81 | EADV Events Calendar | 4 | 3 | 1 | 0 | 0 |
| 155 | British Cardiovascular Society (BCS) | 5 | 3 | 0 | 1 | 1 |
| 2 | Royal College of Surgeons of England | 4 | 2 | 0 | 0 | 2 |
| 66 | BAPRAS Courses, Meetings and Events | 7 | 2 | 0 | 5 | 0 |
| 88 | BESS courses and events | 4 | 2 | 0 | 2 | 0 |
| 163 | ESE Events & Key Dates | 13 | 2 | 5 | 6 | 0 |
| 14 | British Thoracic Oncology Group | 2 | 1 | 0 | 1 | 0 |
| 26 | Royal College of Pathologists | 11 | 1 | 0 | 6 | 4 |
| 37 | ACPGBI Events | 11 | 1 | 0 | 9 | 1 |
| 67 | ESICM Congresses and Events | 5 | 1 | 0 | 4 | 0 |
| 74 | SAM events | 4 | 1 | 0 | 2 | 1 |
| 78 | ARRS Meetings & Courses | 3 | 1 | 2 | 0 | 0 |
| 79 | BSCCP Events | 4 | 1 | 0 | 3 | 0 |
| 99 | ECR (European Congress of Radiology) | 1 | 1 | 0 | 0 | 0 |
| 110 | BPNA Conference | 1 | 1 | 0 | 0 | 0 |
| 111 | ACC Scientific Session | 1 | 1 | 0 | 0 | 0 |
| 116 | BSSH | 4 | 1 | 0 | 3 | 0 |
| 124 | BSIR Events | 8 | 1 | 4 | 3 | 0 |
| 151 | Digital Health Rewired | 1 | 1 | 0 | 0 | 0 |
| 166 | HIMSS Global Health Conference & Exhib | 1 | 1 | 0 | 0 | 0 |
| 33 | Faculty of Public Health | 6 | 0 | 6 | 0 | 0 |
| 35 | FPM Events | 2 | 0 | 2 | 0 | 0 |
| 42 | ARVO Annual Meeting | 1 | 0 | 0 | 0 | 1 |
| 49 | ESP Events | 2 | 0 | 0 | 2 | 0 |
| 52 | SCCM Conference Calendar | 15 | 0 | 0 | 0 | 15 |
| 59 | ACEP Event Calendar | 15 | 0 | 0 | 15 | 0 |
| 63 | FDI World Dental Federation events | 10 | 0 | 10 | 0 | 0 |
| 115 | BAAPS Annual Conference | 5 | 0 | 0 | 4 | 1 |
| 129 | SBNS Event Calendar | 9 | 0 | 2 | 7 | 0 |
| 135 | PCR Courses | 10 | 0 | 0 | 10 | 0 |
| 137 | ESHRE Campus and Annual Meeting | 11 | 0 | 0 | 11 | 0 |

## B. The 66 events where the new way changed prices

Correction (21:45): the first version of this section read amounts like '1,150.00' as 150 (a bug in my checking script, not in either scraper); the figures below are after the fix.

Each event's stored (old) and new amounts were compared with the amounts on the live page and its fee/booking links. Non-ticket rows (lunch, exhibitor, sponsorship, membership subscription, speaker/poster packages, PMST) count as wrong.

**Totals:** BOTH RIGHT (same amounts, labels differ) 26, NEW 23, OLD 9, BOTH PARTLY 4, NEITHER 4.

| id | source | event | verdict | stored (old) | new way | amounts on the page |
|---|---|---|---|---|---|---|
| 579 | Royal College of Emergency Medicine (O | Annual Conference 2026 Boxset | NEW | 60, 120, 215, 650, 725 | 60, 120, 215, 465, 650, 725, 900, 975 | 60, 120, 215, 444, 465, 502, 543, 630 |
| 1097 | ESGO Congress | ESGO 2027 Congress | NEW | 10, 15, 50, 55, 125, 160, 175, 225 | 125, 160, 175, 225, 240, 260, 275, 310 | 10, 20, 50, 55, 65, 125, 160, 175 |
| 5984 | Royal College of Pathologists | British Association Of Urological Pathologist | NEW | none | 160 | 160 |
| 4076 | ACPGBI Events | From Priorities to Protocols: Diverticular Di | NEW | none | 0 | none |
| 2879 | ACPGBI Events | Spotlight course | NEW | none | 0 | none |
| 4331 | ESP Events | EScoP Course on Uropathology | NEW | 360, 400, 410, 460 | 400, 440 | 400, 435, 440, 485 |
| 2192 | EAU (European Association of Urology)  | ORSI Academy: Basic Skills Course - Beginner  | NEW | none | 3540 | 3450, 3540 |
| 2266 | EANM Calendar of Events | ESMIT Live Webinar “Best Practices and Pitfal | NEW | none | 0 | none |
| 2268 | EANM Calendar of Events | ESMIT Live Webinar “Lutetium-177 PSMA Therapy | NEW | none | 0 | none |
| 2272 | EANM Calendar of Events | ESMIT Live Webinar “Networks in Nuclear Medic | NEW | none | 0 | none |
| 4406 | ERS - European Respiratory Society eve | Journal Club – Advances in bronchoscopic diag | NEW | 0 | 10 | 10 |
| 4250 | ERS - European Respiratory Society eve | Optimising patients for curative-intent thera | NEW | 0 | 10 | 10 |
| 4408 | ERS - European Respiratory Society eve | Who is fit for surgery, radiotherapy, or comb | NEW | 0 | 10 | 10 |
| 2670 | ERS - European Respiratory Society eve | Beyond silicosis: artificial stone dust as a  | NEW | 0 | 10 | 10 |
| 2762 | BAPRAS Courses, Meetings and Events | National Microvascular Course - Newcastle | NEW | none | 625 | 625 |
| 4283 | EADV Events Calendar | 26th ESPD Congress | NEW | 250, 320, 480, 590 | 60, 70, 250, 300, 320, 350, 370, 420 | 20, 60, 70, 250, 300, 320, 350, 370 |
| 4305 | EADV Events Calendar | 26th World Congress of Dermatology | NEW | none | 49, 60, 235, 395, 400, 525, 530, 725 | 49, 60, 70, 235, 395, 400, 525, 530 |
| 4335 | EADV Events Calendar | EADV Congress 2027 | NEW | 80, 400, 700 | 80, 125, 130, 200, 225, 250, 275, 300 | 80, 100, 125, 130, 200, 225, 250, 275 |
| 2951 | EADV Events Calendar | 11th International Congress: Psoriasis from G | NEW | 475, 695, 895, 995 | 325, 395, 475, 495, 595, 695, 795, 895 | 25, 325, 395, 475, 495, 595, 695 |
| 2963 | Interface Aesthetics Courses | Periorbital Rejuvenation Training | NEW | none | 1150 | 1150 |
| 3304 | BSSH | Pulvertaft Fracture Fixation Course 2027 | NEW | 580, 740 | 180 | none |
| 4309 | BASL | BASL Wilson's Disease Special Interest Group  | NEW | none | 46, 72 | 55, 350 |
| 4004 | ESGE Days | ESGE Days 2027 | NEW | 45, 65, 75, 85, 95, 125, 150, 185 | 45, 65, 75, 85, 95, 125, 150, 160 | 45, 65, 70, 75, 85, 95, 125, 150 |
| 1030 | Royal Society of Medicine | Dermatology clinical cases: December | OLD | 0, 47, 50, 80, 84 | 0 | 0, 47, 50, 80, 84 |
| 1628 | British Thoracic Oncology Group | 25th BTOG Annual Conference 2027 | OLD | 220, 330, 360, 600 | 330, 600 | 0, 2, 85, 220, 275, 300, 330, 600 |
| 4569 | ACPGBI Events | Liverpool International Colorectal Meeting | OLD | 100, 150 | 150 | 0, 35, 100, 150, 2027 |
| 4328 | ESP Events | EScoP Course on Lung and Thymic Pathology | OLD | 400, 435, 440, 485 | 400, 440 | 400, 435, 440, 485 |
| 4330 | ESP Events | EScoP Course on Neuroendocrine Pathology | OLD | 400, 435, 440, 485 | 400, 440 | 400, 435, 440, 485 |
| 4334 | ESP Events | EScoP Course on Liver and Pancreas Pathology | OLD | 400, 435, 440, 485 | 400, 440 | 400, 435, 440, 485 |
| 2228 | IDWeek | IDWeek 2027 | OLD | 0, 50, 100, 215, 240, 320, 340, 365 | 0, 50, 75, 85, 95, 100, 110, 215 | 0, 25, 50, 55, 75, 85, 100, 110 |
| 2765 | ESICM Congresses and Events | Intensive Care Innovation | OLD | 50, 150, 250, 350, 460, 560 | 460, 560 | 0, 50, 150, 250, 350, 460, 560 |
| 3661 | BSSH | BSSH Instructional Course - Nerve and Tendon | OLD | 80, 100, 130, 150, 175, 215, 250, 275 | 80, 100, 175, 215, 275, 280, 325, 375 | 80, 100, 130, 150, 175, 215, 250, 275 |
| 1970 | ACPGBI Events | World Congress on Nursing and Health Care | BOTH PARTLY | 449, 499, 599, 699, 829, 899, 999 | 449, 499, 599, 699, 829, 899, 999, 1699 | 0, 299, 399, 499, 599, 699, 799, 899 |
| 2950 | EADV Events Calendar | 26th World Congress of Dermatology | BOTH PARTLY | 85, 150, 200, 450, 800, 1000, 1110, 1300 | 60, 85, 150, 200, 250, 300, 450, 500 | 1, 2, 3, 25, 45, 60, 85, 150 |
| 3560 | BASL | BASL School of Hepatology (face to face event | BOTH PARTLY | 0, 72 | 72 | 55, 350 |
| 3994 | ESE Events & Key Dates | 41st ESE Postgraduate Training Course - Porto | BOTH PARTLY | 95, 145, 180, 210, 250, 265, 370, 395 | 95, 145, 210, 250, 370 | 20, 95, 145, 210, 250, 370 |
| 4031 | ESP Events | 39th European Congress of Pathology | NEITHER | none | 170, 200, 240, 255, 315, 415, 455, 495 | 12 |
| 3321 | Vascular Society | ASPIRE 7 - Vascular FRCS Part 2 Exam Preparat | NEITHER | 250 | 250 | 2027 |
| 3708 | SBNS Event Calendar | Queen Square Vascular Neurosurgery Course 202 | NEITHER | 10, 100 | 250 | none |
| 3475 | SBNS Event Calendar | Vascular Neurosurgery Course 2027 | NEITHER | 10, 100 | 250 | none |
| 1697 | Royal Society of Medicine | Christmas Carols Concert 2026 | BOTH RIGHT (same amounts, labels differ) | 149 | 149 | 149 |
| 588 | Royal College of Emergency Medicine (O | Paediatric pearls and pitfalls | BOTH RIGHT (same amounts, labels differ) | 95, 120, 215, 240 | 95, 120, 215, 240 | 95, 120, 215, 240, 444, 502, 543, 630 |
| 590 | Royal College of Emergency Medicine (O | Preparing for ACP credentialing | BOTH RIGHT (same amounts, labels differ) | 95, 120, 215, 240 | 95, 120, 215, 240 | 95, 120, 215, 240, 444, 502, 543, 630 |
| 589 | Royal College of Emergency Medicine (O | How to manage the transition from trainee to  | BOTH RIGHT (same amounts, labels differ) | 90, 115, 210, 235 | 90, 115, 210, 235 | 90, 115, 210, 235, 444, 502, 543, 630 |
| 592 | Royal College of Emergency Medicine (O | Excellence in minor injuries care | BOTH RIGHT (same amounts, labels differ) | 95, 140, 215, 240 | 95, 140, 215, 240 | 95, 140, 215, 240, 444, 502, 543, 630 |
| 591 | Royal College of Emergency Medicine (O | Obstetric medicine for the EM physician | BOTH RIGHT (same amounts, labels differ) | 95, 140, 215, 240 | 95, 140, 215, 240 | 95, 140, 215, 240, 444, 502, 543, 630 |
| 595 | Royal College of Emergency Medicine (O | Caring for patients with learning disability, | BOTH RIGHT (same amounts, labels differ) | 95, 120, 215, 240 | 95, 120, 215, 240 | 95, 120, 215, 240, 444, 502, 543, 630 |
| 1666 | Royal College of Emergency Medicine (O | Environmental sustainability in the ED | BOTH RIGHT (same amounts, labels differ) | 90, 115, 210, 235 | 90, 115, 210, 235 | 90, 115, 210, 235, 444, 502, 543, 630 |
| 2761 | BAPRAS Courses, Meetings and Events | My Plastic Surgery Course - January 2027 | BOTH RIGHT (same amounts, labels differ) | 500, 550 | 500, 550 | 500, 550 |
| 4078 | SAM events | SONIC FAMUS Course, 14 January 2027, Nottingh | BOTH RIGHT (same amounts, labels differ) | 250 | 250 | 120, 250, 300 |
| 3135 | SAM events | FAMUS and RCEM POCUS, 18 & 19 January 2027, C | BOTH RIGHT (same amounts, labels differ) | 360 | 360 | 2025, 2026, 2027 |
| 4080 | SAM events | FAMUS Course, 18 January 2027, London | BOTH RIGHT (same amounts, labels differ) | 395 | 395 | 395 |
| 2868 | SAM events | FAMUS Course, 19 January 2027, Bradford | BOTH RIGHT (same amounts, labels differ) | 300 | 300 | 300 |
| 3892 | SAM events | FAMUS Course, 23 January 2027, Birmingham | BOTH RIGHT (same amounts, labels differ) | 300 | 300 | 300 |
| 4081 | SAM events | FAMUS Course, 28 January 2027, London | BOTH RIGHT (same amounts, labels differ) | 395 | 395 | 395 |
| 4082 | SAM events | FAMUS Course, 12 February 2027, London | BOTH RIGHT (same amounts, labels differ) | 395 | 395 | 395 |
| 4295 | SAM events | FAMUS & FUSIC Heart Courses, 10 & 11 March 20 | BOTH RIGHT (same amounts, labels differ) | 200 | 200 | 200 |
| 4103 | SAM events | FAMUS Course, 13 March 2027, Birmingham | BOTH RIGHT (same amounts, labels differ) | 250 | 250 | 250 |
| 4083 | SAM events | FAMUS Course, 18 March 2027, London | BOTH RIGHT (same amounts, labels differ) | 395 | 395 | 395 |
| 4270 | SAM events | GM POCUS Ultrasound Course, 22-24 March 2027, | BOTH RIGHT (same amounts, labels differ) | 200, 500 | 200, 500 | 200, 500 |
| 2934 | BSCCP Events | BSCCP Online OSCE Preparation Course | BOTH RIGHT (same amounts, labels differ) | 320 | 320 | 320 |
| 2964 | Interface Aesthetics Courses | Perioral Rejuvenation & Lip Filler Course | BOTH RIGHT (same amounts, labels differ) | 1150 | 1150 | 1150 |
| 4586 | BSSH | The Edinburgh Hand Course | BOTH RIGHT (same amounts, labels differ) | 300, 325 | 300, 325 | 300, 325 |
| 4028 | BSSH | European Board of Hand Surgery (EBHS) Diploma | BOTH RIGHT (same amounts, labels differ) | 100 | 100 | 100 |
| 3305 | BSSH | Pulvertaft Wrist Fracture Fixation Course 202 | BOTH RIGHT (same amounts, labels differ) | 180 | 180 | none |
| 3320 | Vascular Society | ASPIRE 8 - Preparation for Consultant Intervi | BOTH RIGHT (same amounts, labels differ) | 250 | 250 | 250 |
