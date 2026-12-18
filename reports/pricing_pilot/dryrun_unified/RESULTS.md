# Pricing dry run: results (18 Dec 2026)

Read-only. Nothing was written to MedConf, no GitHub variable was changed and nothing was merged. Branch `pricing/dryrun-unified` (one pricing path for every source: `PRICING_MAP_SOURCES=all`, `PRICING_FALLBACK_SOURCES=all`, compare off).

Where each part comes from:
- 15 groups (A, B, C, E, F2, H, I, J, K, L, M, O, P, Q, R) from run 50336372197 (cd9c667). The brake held no pricing change in these groups.
- F, G, G2 from run 50345750942; S from run 50347599232; D, N from run 50349088552 (all at 3645829, brake off). In the first run these 6 groups crashed while writing their report (KeyError 'reasons', a report bug, now fixed).
- Sources 42, 53, 69, 147, 159, 160, 164 (blocked on GitHub) from the Mac, run twice (cd9c667, then 3645829 with the brake off), with identical results.

Every event whose price list would change was checked against the organiser's page (VAT added where the page shows +VAT). Verdicts: **better**, **same** (same amounts, label wording only), **worse**, **unclear** (could not be confirmed). Where a page blocked automated visits or was not opened, the note says so.

## Headline

- Sources: 160 (54 with a researched map, 106 on the basic standard map).
- Live events: 2033. With a price now: 1213. With a price on the branch: 1230.
- Events whose prices would change: **123**: **30 better, 74 same, 15 worse, 4 unclear.**
- AI picture-reader outage (NVIDIA vision, 503 'content safety screening is temporarily unavailable'): 25 events had a failed picture read just before their price read. All 25 ended with no new price and kept the stored one. No AI text-reader rate limit (429) appeared in any log. These are not counted as worse.

## Worse (all of them)

| Source | Event(s) | What went wrong | Which piece caused it |
|---|---|---|---|
| British Thoracic Oncology Group (14) | 25th BTOG Annual Conference 2027 [1628] | drops "Per day charge £220" and "Non-sponsors industry rate £360 +VAT per day"; keeps £330, £600, £330 | map read (page table): rows with "per day" and "+VAT" are dropped |
| Royal Society of Medicine (3) | Endourology Day 2027 [1011] | 12 member/non-member rows (non-members £141/£132, £84/£79, £44/£41) become one row "Show Virtual / In Person rates · £0.00" | map read (page): the ticket panel's hidden non-member tab is not read, and the "Show Virtual / In Person rates" toggle is taken as a price label |
| Royal Society of Medicine (3) | Dermatology clinical cases: February [1033] | non-member £84/£80/£50/£47 lost; 2 member £0 rows labelled with the button text | map read (page): the ticket panel's hidden non-member tab is not read, and the "Show Virtual / In Person rates" toggle is taken as a price label |
| Royal Society of Medicine (3) | Dermatology clinical cases: March [1034] | as 1011: only "Show Virtual / In Person rates £0" | map read (page): the ticket panel's hidden non-member tab is not read, and the "Show Virtual / In Person rates" toggle is taken as a price label |
| Royal Society of Medicine (3) | Dermatology clinical cases: April [1035] | as 1011 | map read (page): the ticket panel's hidden non-member tab is not read, and the "Show Virtual / In Person rates" toggle is taken as a price label |
| Royal Society of Medicine (3) | Liver-gut axis [3758] | non-member £84/£66/£50/£50/£26/£33 lost; 2 member £0 rows left | map read (page): the ticket panel's hidden non-member tab is not read, and the "Show Virtual / In Person rates" toggle is taken as a price label |
| Royal Society of Medicine (3) | Rethinking functional neurological disorder [3910] | non-member rows lost; 2 member £0 rows left | map read (page): the ticket panel's hidden non-member tab is not read, and the "Show Virtual / In Person rates" toggle is taken as a price label |
| Royal College of Surgeons (Courses) (5) | ATLS Provider course 11E [502] | every row appears twice (20 rows become 40); amounts unchanged | basic standard map read found nothing ("no prices parsed at the mapped page"); the society reader fallback then added its rows beside the stored ones, so every row appears twice |
| ARVO Annual Meeting (42) | ARVO Annual Meeting 2027 (Mac) [2053] | amounts right; drops the "Nonmember (includes 1 Year Regular Membership)" row (same prices as Nonmember) and the early-bird/standard deadline dates from labels | map read (page table): the "Nonmember (includes 1 Year Regular Membership)" row is merged into "Nonmember", and the period dates are cut from the labels |
| ESP Events (49) | EScoP Lung and Thymic Pathology [4328] | loses the 2 "incl. networking dinner" rows (EUR 435 / 485) the page shows; labels become "What is included in the fees?" | map read (page, plain table): the caption "What is included in the fees?" is taken as the label, and the dinner rows are dropped |
| ESP Events (49) | EScoP Neuroendocrine Pathology [4330] | as 4328 | map read (page, plain table): the caption "What is included in the fees?" is taken as the label, and the dinner rows are dropped |
| ESP Events (49) | EScoP Liver and Pancreas Pathology [4334] | as 4328 | map read (page, plain table): the caption "What is included in the fees?" is taken as the label, and the dinner rows are dropped |
| ERS - European Respiratory Society events (60) | Airway diseases: year in review 2026 (ERS) [3610] | "EUR 10 for non-members" becomes only "Free for ERS members"; the EUR 10 is lost | AI reader: on this run it returned only the member row (the run before returned both), so the result varies from run to run |
| Royal College of Pathologists (26) | 52nd Topics in Infection (RCPath) [5986] | loses the 3 RSTMH member rows (£130 / £100 / £90); keeps non-members £225, nurses £160, LMIC £85. The event page itself shows no fees, so the source of the full list could not be re-opened | map read (page): only part of the fee list is read; the RSTMH member rows are missed |
| BSSH (116) | BSSH Instructional Course, Nerve and Tendon [3661] | 19 rows become 9: loses the whole 2-day column (£475/£525, £575/£600, £400/£450, £150/£250, £100) and lecture recordings £130 (page has early and standard for 1 day and 2 days) | map read (page table): only the "1 Day" column is read; the "Full Meeting 2 Days" column and the recordings fee are dropped |

## Unclear

| Source | Event | Why |
|---|---|---|
| ESP Events (49) | EScoP Uropathology [4331] | amounts now match the page (EUR 400/440, stored had 360/410) but dinner rows lost; the page's fee block is word for word the same as the other courses and looks copied, so the true fee is uncertain |
| BAPRAS Courses, Meetings and Events (66) | National Microvascular Course, Newcastle (BAPRAS) [2762] | no price before; branch gives "Course Fees £625", but the event page shows no fee text, so I could not confirm it |
| Royal College of Psychiatrists (27) | EPSIG Trainee Engagement Event 2027 [5988] | non-member £70 becomes £65; the page blocks automated visits, so not confirmed |
| BASL (122) | BASL School of Hepatology Webinar [6080] | no price before; now "BASL Members and non-members £0"; the listing page shows no fee for this webinar |

## Per source: sources with a researched map

Verdict columns count events.

| Source | Group | Live events | Priced now | Priced on branch | Events changed | Better | Same | Worse | Unclear |
|---|---|---|---|---|---|---|---|---|---|
| Royal College of Surgeons of England (2) | B | 4 | 3 | 3 | 0 |  |  |  |  |
| Royal Society of Medicine (3) | B | 62 | 59 | 59 | 6 |  |  | 6 |  |
| Royal College of Emergency Medicine (On-Demand) (7) | A | 23 | 22 | 22 | 0 |  |  |  |  |
| British Thoracic Oncology Group (14) | A | 3 | 2 | 2 | 1 |  |  | 1 |  |
| ESMO Meeting Calendar (17) | B | 67 | 10 | 10 | 0 |  |  |  |  |
| ESGO Congress (21) | B | 1 | 1 | 1 | 0 |  |  |  |  |
| Advanced Life Support Group (Courses) (24) | C | 14 | 1 | 1 | 0 |  |  |  |  |
| Royal College of Physicians and Surgeons of Glasgow (25) | D | 65 | 59 | 60 | 29 | 2 | 27 |  |  |
| Royal College of Pathologists (26) | D | 50 | 9 | 10 | 2 | 1 |  | 1 |  |
| Royal College of Psychiatrists (27) | D | 52 | 38 | 40 | 5 | 2 | 2 |  | 1 |
| Royal College of Surgeons of Edinburgh (28) | D | 49 | 49 | 49 | 9 | 2 | 7 |  |  |
| Resuscitation Council UK (Courses) (29) | D | 22 | 2 | 2 | 0 |  |  |  |  |
| RCPE Events (30) | E | 25 | 24 | 24 | 0 |  |  |  |  |
| Faculty of Public Health (33) | E | 6 | 0 | 0 | 0 |  |  |  |  |
| FPM Events (35) | E | 2 | 0 | 0 | 0 |  |  |  |  |
| ACPGBI Events (37) | E | 20 | 3 | 3 | 0 |  |  |  |  |
| FICM Events (41) | E | 5 | 1 | 1 | 0 |  |  |  |  |
| ARVO Annual Meeting (42) | mac | 1 | 1 | 1 | 1 |  |  | 1 |  |
| ESP Events (49) | F | 7 | 4 | 4 | 4 |  |  | 3 | 1 |
| EAU (European Association of Urology) Events (50) | F | 31 | 11 | 11 | 9 |  | 9 |  |  |
| EANM Calendar of Events (51) | F | 42 | 4 | 4 | 0 |  |  |  |  |
| SCCM Conference Calendar (52) | F | 82 | 7 | 7 | 0 |  |  |  |  |
| IDWeek (55) | F2 | 1 | 1 | 1 | 0 |  |  |  |  |
| British Society for Haematology (BSH) (58) | F2 | 17 | 12 | 12 | 3 |  | 3 |  |  |
| ACEP Event Calendar (59) | F2 | 50 | 14 | 14 | 0 |  |  |  |  |
| ERS - European Respiratory Society events (60) | G | 31 | 21 | 21 | 6 | 4 | 1 | 1 |  |
| FDI World Dental Federation events (63) | G | 13 | 0 | 0 | 0 |  |  |  |  |
| BAPRAS Courses, Meetings and Events (66) | G | 9 | 3 | 4 | 1 |  |  |  | 1 |
| ESICM Congresses and Events (67) | G2 | 6 | 4 | 4 | 0 |  |  |  |  |
| SAM events (74) | G2 | 27 | 18 | 18 | 5 | 1 | 4 |  |  |
| ARRS Meetings & Courses (78) | H | 3 | 2 | 2 | 0 |  |  |  |  |
| BSCCP Events (79) | H | 5 | 4 | 4 | 1 |  | 1 |  |  |
| CRF Events Calendar (80) | H | 13 | 3 | 4 | 1 | 1 |  |  |  |
| EADV Events Calendar (81) | H | 10 | 6 | 6 | 0 |  |  |  |  |
| Interface Aesthetics Courses (83) | H | 9 | 5 | 5 | 0 |  |  |  |  |
| EURETINA future meetings (86) | I | 6 | 1 | 1 | 0 |  |  |  |  |
| BESS courses and events (88) | I | 4 | 1 | 1 | 0 |  |  |  |  |
| ECR (European Congress of Radiology) (99) | J | 1 | 1 | 1 | 0 |  |  |  |  |
| BPNA Conference (110) | K | 1 | 1 | 1 | 0 |  |  |  |  |
| ACC Scientific Session (111) | K | 1 | 1 | 1 | 0 |  |  |  |  |
| BAAPS Annual Conference (115) | L | 5 | 0 | 0 | 0 |  |  |  |  |
| BSSH (116) | N | 9 | 6 | 6 | 2 |  | 1 | 1 |  |
| Vascular Society (117) | N | 23 | 12 | 12 | 6 |  | 6 |  |  |
| HIS (119) | N | 13 | 8 | 8 | 3 |  | 3 |  |  |
| BASL (122) | N | 9 | 6 | 7 | 1 |  |  |  | 1 |
| BSIR Events (124) | M | 8 | 3 | 3 | 0 |  |  |  |  |
| SBNS Event Calendar (129) | M | 12 | 4 | 4 | 0 |  |  |  |  |
| PCR Courses (135) | O | 10 | 7 | 7 | 0 |  |  |  |  |
| ESHRE Campus and Annual Meeting (137) | O | 11 | 9 | 9 | 0 |  |  |  |  |
| Digital Health Rewired (151) | P | 1 | 1 | 1 | 0 |  |  |  |  |
| British Cardiovascular Society (BCS) (155) | Q | 6 | 3 | 3 | 0 |  |  |  |  |
| ESGE Days (162) | R | 1 | 1 | 1 | 0 |  |  |  |  |
| ESE Events & Key Dates (163) | R | 15 | 2 | 2 | 0 |  |  |  |  |
| HIMSS Global Health Conference & Exhibition (166) | R | 1 | 1 | 1 | 0 |  |  |  |  |

## Per source: sources on the basic standard map only

The last column is the 15 Dec booking survey: where prices were found (own page / own page + outside / outside / none found / blocked / no live future events). A source whose prices sit on its own page or an outside site, but which has few priced events here, is a candidate for a proper map.

| Source | Group | Live events | Priced now | Priced on branch | Events changed | Better | Same | Worse | Unclear | 15 Dec survey |
|---|---|---|---|---|---|---|---|---|---|---|
| RCGP Events (1) | A | 191 | 106 | 106 | 0 |  |  |  |  | none found |
| Royal College of Physicians (4) | C | 67 | 58 | 59 | 1 | 1 |  |  |  | own page |
| Royal College of Surgeons (Courses) (5) | C | 50 | 50 | 50 | 2 | 1 |  | 1 |  | own page |
| Royal College of Emergency Medicine (Events) (6) | A | 9 | 9 | 9 | 2 | 2 |  |  |  | own page |
| RCEM Annual Conference 2027 (8) | A | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| Royal College of Obstetricians and Gynaecologists (9) | B | 18 | 15 | 15 | 0 |  |  |  |  | none found |
| RCOG World Congress 2027 (10) | B | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| RCR Global AI Conference 2026 (11) | C | 0 | 0 | 0 | 0 |  |  |  |  | no live future events |
| Royal College of Radiologists (Events Portal) (12) | C | 42 | 24 | 24 | 0 |  |  |  |  | none found |
| British Oncology Pharmacy Association (13) | A | 3 | 0 | 0 | 0 |  |  |  |  | none found |
| ASCO Annual Meeting (15) | C | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| ASCO Meetings-Education (16) | C | 3 | 2 | 2 | 0 |  |  |  |  | none found |
| AACR Meetings & Workshops (18) | C | 40 | 28 | 28 | 0 |  |  |  |  | none found |
| ESTRO Congresses (19) | A | 2 | 1 | 1 | 1 | 1 |  |  |  | none found |
| San Antonio Breast Cancer Symposium (20) | A | 1 | 1 | 1 | 0 |  |  |  |  | no live future events |
| ESGO Courses (22) | B | 1 | 1 | 1 | 0 |  |  |  |  | no live future events |
| SITC 41st Annual Meeting (23) | B | 0 | 0 | 0 | 0 |  |  |  |  | no live future events |
| RCPCH Events & Courses (31) | E | 43 | 41 | 41 | 0 |  |  |  |  | own page |
| RCOphth Courses & Events (32) | E | 19 | 19 | 19 | 0 |  |  |  |  | own page |
| FOM Conferences & Events (34) | D | 0 | 0 | 0 | 0 |  |  |  |  | no live future events |
| ESC Congress Calendar (36) | E | 8 | 8 | 8 | 0 |  |  |  |  | none found |
| ASGBI (38) | D | 4 | 1 | 1 | 0 |  |  |  |  | blocked |
| College of Sexual and Reproductive Healthcare (CoSRH) (39) | D | 5 | 2 | 2 | 2 |  | 2 |  |  | own page |
| International AIDS Society (IAS) Conferences (43) | D | 3 | 1 | 1 | 0 |  |  |  |  | blocked |
| MDDUS Training & CPD (44) | A | 35 | 35 | 43 | 8 | 8 |  |  |  | outside |
| MDU Learn and Develop (45) | D | 0 | 0 | 0 | 0 |  |  |  |  | no live future events |
| BAETS Events (46) | F | 3 | 2 | 2 | 0 |  |  |  |  | own page |
| AANS Events (47) | F | 7 | 0 | 0 | 0 |  |  |  |  | none found |
| AAGL Events (48) | F | 6 | 1 | 1 | 0 |  |  |  |  | outside |
| Advance HE Events (53) | mac | 102 | 88 | 89 | 1 | 1 |  |  |  | blocked |
| IFOS (International Federation of ORL Societies) (54) | F2 | 11 | 3 | 3 | 0 |  |  |  |  | own page |
| ISUOG (56) | F2 | 13 | 10 | 10 | 4 |  | 4 |  |  | own page |
| IHI (57) | F2 | 17 | 15 | 15 | 0 |  |  |  |  | own page |
| BSGE events (61) | G | 19 | 12 | 12 | 0 |  |  |  |  | own page |
| BCIS events (62) | G | 3 | 0 | 0 | 0 |  |  |  |  | none found |
| ECCO event calendar (64) | G | 6 | 4 | 4 | 0 |  |  |  |  | own page |
| EASL Events (65) | G | 13 | 12 | 12 | 0 |  |  |  |  | own page |
| APM Events (68) | G2 | 3 | 3 | 3 | 0 |  |  |  |  | own page |
| ERA Events (other events, Congress, Education, CME) (69) | mac | 4 | 1 | 1 | 0 |  |  |  |  | blocked |
| EUSEM courses & events (70) | G2 | 4 | 4 | 4 | 0 |  |  |  |  | none found |
| Derma Medical courses (71) | G2 | 13 | 13 | 13 | 0 |  |  |  |  | own page |
| BIA infection events (73) | G2 | 6 | 3 | 3 | 0 |  |  |  |  | outside |
| AAOS Annual Meeting & Courses (75) | H | 7 | 5 | 5 | 0 |  |  |  |  | none found |
| The Ultrasound Site Courses (76) | H | 7 | 7 | 7 | 0 |  |  |  |  | own page |
| Endocrine Society Meetings (77) | H | 5 | 2 | 2 | 0 |  |  |  |  | none found |
| ATACC Group Courses (82) | H | 2 | 2 | 2 | 0 |  |  |  |  | own page |
| BDIAP Meetings (84) | H | 3 | 1 | 1 | 0 |  |  |  |  | outside |
| ESAIC events (85) | I | 7 | 4 | 4 | 0 |  |  |  |  | own page |
| AASLD events (87) | I | 10 | 3 | 3 | 0 |  |  |  |  | own page |
| UKIO Congress (89) | I | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| DDW (Digestive Disease Week) (90) | I | 1 | 1 | 1 | 0 |  |  |  |  | outside |
| ECTRIMS Congress (91) | I | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| EFORT Congress (92) | I | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| EAPS Congress (93) | I | 2 | 0 | 0 | 0 |  |  |  |  | none found |
| ESPID Meeting (94) | I | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| PAS Meeting (95) | J | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| ACOG Annual Clinical & Scientific Meeting (96) | J | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| ESCMID Global (97) | J | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| CROI (98) | J | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| CCR London (100) | J | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| NHS ConfedExpo (101) | J | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| ViVE (102) | J | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| EAN Congress (103) | K | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| AAIC (104) | K | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| AUA Annual Meeting (105) | K | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| RSNA Annual Meeting (107) | K | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| CHEST Annual Meeting (108) | K | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| BOFAS Annual Scientific Meeting (109) | K | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| ASN Kidney Week (112) | K | 1 | 1 | 1 | 0 |  |  |  |  | own page |
| ASA Annual Meeting (113) | K | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| UEG Week (114) | L | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| BAUS (118) | N | 27 | 5 | 5 | 1 |  | 1 |  |  | own page |
| BBTS (120) | N | 0 | 0 | 0 | 0 |  |  |  |  | no live future events |
| ABS (121) | N | 10 | 8 | 8 | 0 |  |  |  |  | own page |
| BMFMS Events (125) | M | 10 | 6 | 6 | 0 |  |  |  |  | outside |
| BTS Education and Events (126) | M | 34 | 24 | 24 | 1 | 1 |  |  |  | own page |
| BSR Conferences, Courses and Webinars (127) | M | 8 | 7 | 7 | 0 |  |  |  |  | own page |
| BAPM Meetings and Events (128) | M | 4 | 2 | 2 | 0 |  |  |  |  | outside |
| British Society of Gastroenterology (BSG) (130) | L | 14 | 9 | 9 | 0 |  |  |  |  | own page |
| British Orthopaedic Association (BOA) (131) | L | 10 | 9 | 9 | 0 |  |  |  |  | own page |
| ESCRS Meetings & Events (132) | L | 4 | 1 | 1 | 0 |  |  |  |  | none found |
| Intensive Care Society (ICS) (133) | L | 10 | 9 | 9 | 0 |  |  |  |  | own page |
| EULAR Events (134) | O | 12 | 11 | 11 | 0 |  |  |  |  | none found |
| SIU Events and Congress (136) | O | 0 | 0 | 0 | 0 |  |  |  |  | no live future events |
| ASH Meetings (139) | O | 7 | 7 | 7 | 0 |  |  |  |  | none found |
| AUGIS Events (143) | O | 3 | 0 | 0 | 0 |  |  |  |  | none found |
| AAP National Conference & Exhibition (147) | mac | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| AMWC (Aesthetic & Anti-Aging Medicine World Congress) (148) | P | 1 | 1 | 1 | 0 |  |  |  |  | outside |
| BAD Annual Meeting (149) | P | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| BSPED Annual Meeting (150) | P | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| ACR Convergence (152) | P | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| ATS International Conference (153) | P | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| EULAR European Congress of Rheumatology (154) | P | 1 | 1 | 1 | 0 |  |  |  |  | outside |
| NHS England Events (156) | Q | 16 | 15 | 15 | 0 |  |  |  |  | none found |
| IMCAS (157) | Q | 4 | 0 | 0 | 0 |  |  |  |  | none found |
| Orthopaedic Research Society (ORS) (158) | Q | 4 | 1 | 1 | 0 |  |  |  |  | none found |
| EANS Community Calendar (159) | mac | 18 | 1 | 1 | 0 |  |  |  |  | blocked |
| ABN Community Calendar (160) | mac | 2 | 0 | 0 | 0 |  |  |  |  | blocked |
| WFNS Events (161) | R | 5 | 2 | 2 | 0 |  |  |  |  | none found |
| FACE – The Aesthetic Show UK (164) | mac | 0 | 0 | 0 | 0 |  |  |  |  | no live future events |
| EHA Congress (165) | R | 1 | 1 | 1 | 0 |  |  |  |  | none found |
| ESSKA Congress (167) | R | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| ADA Professional Meetings (168) | S | 3 | 2 | 2 | 0 |  |  |  |  | none found |
| Diabetes UK Professional Events (169) | S | 1 | 0 | 0 | 0 |  |  |  |  | none found |
| ENT UK Events (171) | S | 11 | 7 | 7 | 5 | 2 | 3 |  |  | own page |
| British Hip Society Meetings (172) | S | 2 | 2 | 2 | 0 |  |  |  |  | none found |

## All checked changes

| Source | Event(s) | Verdict | Note |
|---|---|---|---|
| 6 | EMTA conference 2027 [3606] | better | labels now split 1 day / 2 days (page: 2 days £560/£490/£310/£240, 1 day £280/£245/£155/£120); before, the 2-day price carried the 1-day figure in its label |
| 6 | ACP conference 2027 [4394] | better | same 8 amounts, now labelled full conference / 1 day (before: duplicate labels with no period) |
| 14 | 25th BTOG Annual Conference 2027 [1628] | worse | drops "Per day charge £220" and "Non-sponsors industry rate £360 +VAT per day"; keeps £330, £600, £330 |
| 19 | ESTRO IMPACT 2027 [4313] | better | full 12-cell grid matching the page (early/late/desk x 4 categories), and the junk row "All fees are in euros... €490" is gone |
| 44 | MDDUS Professionalism (doctor x4, dentist x4), 2027 dates [(new x8)] | better (probably) | new events with member £120 / non-member £175, the same as the stored 2026 runs of the same course; the 2027 pages block automated visits, so not opened |
| 3 | Endourology Day 2027 [1011] | worse | 12 member/non-member rows (non-members £141/£132, £84/£79, £44/£41) become one row "Show Virtual / In Person rates · £0.00" |
| 3 | Dermatology clinical cases: February [1033] | worse | non-member £84/£80/£50/£47 lost; 2 member £0 rows labelled with the button text |
| 3 | Dermatology clinical cases: March [1034] | worse | as 1011: only "Show Virtual / In Person rates £0" |
| 3 | Dermatology clinical cases: April [1035] | worse | as 1011 |
| 3 | Liver-gut axis [3758] | worse | non-member £84/£66/£50/£50/£26/£33 lost; 2 member £0 rows left |
| 3 | Rethinking functional neurological disorder [3910] | worse | non-member rows lost; 2 member £0 rows left |
| 4 | Call the medical registrar 2027 - online [5971] | better (messy labels) | before no price; now in-person £30/£40/£80/£140 and online £60/£120 (right amounts), but online labels are garbled ("RCP subscribing member · Non-subscribing consultant ... · Free: £120") and the online "RCP subscribing member Free" row is missing |
| 5 | ATLS Provider course 11E [502] | worse (minor) | every row appears twice (20 rows become 40); amounts unchanged |
| 5 | Practice MRCS OSCE - Pathology [536] | better | adds Affiliate £135 (page: Full £225, Affiliate £135, Member £135) |
| 56 | Mastering Doppler (ISUOG) [2517] | same | "· Standard" dropped from labels; amounts unchanged |
| 56 | Sonography and surgery for endometriosis [2528] | same | period labels reworded (Early Bird Discount / Standard price); amounts unchanged |
| 56 | Emergency gynecology [4293] | same | as 2528 |
| 56 | First trimester ultrasound [4697] | same | as 2528 |
| 58 | New Consultant's Day [3528] | same | amounts right; labels now carry the amount text ("£140.00 (non members)") |
| 58 | New Consultant's Day 2027 [3555] | same | labels reworded; amounts right |
| 58 | IMT Day London 2027 [6007] | same | "Delegate ticket" becomes "Delegates"; amounts right |
| 79 | BSCCP Online OSCE Preparation [2934] | same | "Course Fee" becomes "Course Fee · delegate · standard"; £320 right |
| 80 | TCT Plus LATAM Valves 2027 [2940] | better (incomplete) | before no price; now 14 BRL rows, all right, but mainly early-bird: physician standard/late (R$1,040/R$1,450 member, R$3,645/R$4,250 non-member), one-day rates and most add-ons are missing |
| 126 | Interventional Bronchoscopy & Thoracoscopy [3251] | better | before "BTS member standard rate £175" (wrong); now BTS Members £520, Non-members £900, matching the page |
| 42 | ARVO Annual Meeting 2027 (Mac) [2053] | worse (minor) | amounts right; drops the "Nonmember (includes 1 Year Regular Membership)" row (same prices as Nonmember) and the early-bird/standard deadline dates from labels |
| 53 | Advance HE Mental Wellbeing Recharge 2027 (Mac) [(new)] | better (incomplete) | new event with ticket-only £305 member/non-member (right); accommodation packages £415/£355 and £97 extra night missing |
| 171 | SFO Webinar (ENT UK) [4362] | same | label reworded; £0 unchanged |
| 171 | BSO Balance Course 2027 [4364] | same | "Registration" becomes "Prices" in labels; £250/£310 unchanged |
| 171 | BSO Juniors day and Annual Meeting 2027 [4365] | better | adds the medical-student rows the page shows (member £20, non-member £40); all other amounts unchanged |
| 171 | Head & Neck Spring Meeting 2027 [4366] | better | adds the page's "All Non-Members £159 / £179" (missing before) plus the trainee £79/£99 and non-trainee £119/£139 summary rows; nothing lost |
| 171 | BRS Juniors Day & Annual Meeting 2027 [4368] | same | labels reworded; 46 amounts unchanged |
| 74 | GM POCUS Ultrasound Course [4270] | same | labels reworded (amount in label); £200 / £500 right |
| 74 | SAM Ultrasound Course, Liverpool [4351] | same | "Cost ·" dropped from labels; £100 / £200 right |
| 74 | Focused Heart and Lung Ultrasound Course [4606] | same | "Standard" becomes "£350" in the label; £350 right |
| 74 | BSE Level 1 Echocardiography Course [4607] | same | "Clinicians" becomes "Delegate"; £450 / £500 right |
| 74 | FAMUS & FUSIC Courses [5983] | better | adds the page's £350 FAMUS-only price (before only £600 for both) |
| 49 | EScoP Lung and Thymic Pathology [4328] | worse | loses the 2 "incl. networking dinner" rows (EUR 435 / 485) the page shows; labels become "What is included in the fees?" |
| 49 | EScoP Neuroendocrine Pathology [4330] | worse | as 4328 |
| 49 | EScoP Liver and Pancreas Pathology [4334] | worse | as 4328 |
| 49 | EScoP Uropathology [4331] | unclear | amounts now match the page (EUR 400/440, stored had 360/410) but dinner rows lost; the page's fee block is word for word the same as the other courses and looks copied, so the true fee is uncertain |
| 50 | EAU masterclasses and Talent Incubator (9 events) [2215,2219,2220,2223,2224,2225,2227,2615,3601] | same | "Registration ·" dropped from labels; all amounts unchanged |
| 60 | Beyond silicosis (ERS webinar) [2670] | better | "Fees · Free" becomes members free + non-members EUR 10, as the page says |
| 60 | When IPF meets lung cancer (ERS) [4314] | better | as 2670 |
| 60 | Optimising patients for curative-intent therapy (ERS) [4250] | better | adds the missing "Free for ERS members" row next to EUR 10 |
| 60 | Who is fit for surgery (ERS) [4408] | better | as 4250 |
| 60 | Airway diseases: year in review 2026 (ERS) [3610] | worse | "EUR 10 for non-members" becomes only "Free for ERS members"; the EUR 10 is lost |
| 60 | Journal Club, bronchoscopic diagnosis (ERS) [4406] | same | "Fees · Free" becomes "Free for ERS members"; the EUR 10 non-member price is still missing (page: free members / EUR 10 non-members) |
| 66 | National Microvascular Course, Newcastle (BAPRAS) [2762] | unclear | no price before; branch gives "Course Fees £625", but the event page shows no fee text, so I could not confirm it |
| 25 | GI Anastomosis Techniques Course (RCPSG, new event) [(new)] | better (probably) | new event with members £225 / non-members £325; page not opened |
| 25 | PDC in Travel Medicine [1360] | better | £1,305 / £1,097 become £1,370 / £1,150, which is what the page shows now |
| 25 | RCPSG courses (27 events) [1344,1346,1351,1353,1354,1367,1369,1371,1375,1377,1385,1403,1419,1426,1428,1433,1455,1466,1754,1756,1757,2093,3132,3723,3725,4042,4106] | same | labels reworded (amounts copied into labels, "· standard" added); all amounts unchanged |
| 26 | 52nd Topics in Infection (RCPath) [5986] | worse | loses the 3 RSTMH member rows (£130 / £100 / £90); keeps non-members £225, nurses £160, LMIC £85. The event page itself shows no fees, so the source of the full list could not be re-opened |
| 26 | Post ASH Highlights for Scotland (RCPath) [6029] | better (probably) | no price before; now Consultant £60 and Resident/Nurse/AHP £42 (£50 / £35 + VAT, VAT added as the rule says); page not opened |
| 27 | Medico-Legal Teaching: Fitness to plead (RCPsych, new event) [(new)] | better (probably) | new event with 8 fee rows £38 to £98; page not opened |
| 27 | Faculty of Liaison Psychiatry Annual Conference 2027 [1441] | better (probably) | no price before; now 10 early-rate rows (one day and whole conference); standard rates not shown; page not opened |
| 27 | Forensic Psychiatry Conference; Residents' UK Conference [1432,3495] | same | same amounts, labels only |
| 27 | EPSIG Trainee Engagement Event 2027 [5988] | unclear | non-member £70 becomes £65; the page blocks automated visits, so not confirmed |
| 28 | RCSEd courses (7 events) [1469,1470,1491,1505,1531,1516,1529] | same | stray "&nbsp;" removed from labels or labels reworded; amounts unchanged |
| 28 | RCSEd Mentor Development Programme [1512] | better | five junk "Member" rows (£358, £65, £160, £230, £118) become "No charge to attend £0", which is what the page says |
| 28 | Oncoplastic Breast Surgery Course (Ajman, UAE) [3646] | better | "From £0" becomes £1,115, matching the page ("From £1115.00"); label still contains "From ££1115.00" |
| 39 | DCSRH Assessment Half Day (CoSRH, 2 events) [4349,4618] | same | "Pricing ·" added to labels; £353 unchanged |
| 116 | Pulvertaft Wrist Fracture Fixation 2027 [3305] | same | label becomes "Ticket"; £180 unchanged |
| 116 | BSSH Instructional Course, Nerve and Tendon [3661] | worse | 19 rows become 9: loses the whole 2-day column (£475/£525, £575/£600, £400/£450, £150/£250, £100) and lecture recordings £130 (page has early and standard for 1 day and 2 days) |
| 117 | Vascular Society ASPIRE courses (6 events) [3320,3321,3327,3328,3724,5996] | same | "Registration ·" dropped from labels; £250 unchanged |
| 118 | FRCS Urol Revision Course Part 2 [3887] | same | "Registration" becomes "Prices" in labels; amounts unchanged |
| 119 | HIS courses (3 events) [3364,3888,4185] | same | "· standard" added to labels; amounts unchanged |
| 122 | BASL School of Hepatology Webinar [6080] | unclear | no price before; now "BASL Members and non-members £0"; the listing page shows no fee for this webinar |

## Events hit by the picture-reader outage

| Group | Event | Notes |
|---|---|---|
| P | BAD Annual Meeting 2027 | no prices parsed at the mapped page; stored prices kept |
| B | RCOG Careers Day | no prices parsed at the mapped page; stored prices kept |
| L | UEG Week 2028 | no prices parsed at the mapped page; stored prices kept |
| L | Residents Day with BAAPS Council 2027 | ai reader: 0 price(s) kept, 0 dropped by the on-page checks; no prices parsed at the mapped page; stored prices kept |
| L | Foundation for CCT: Non-Surgical Residents Day | ai reader: 0 price(s) kept, 0 dropped by the on-page checks; no prices parsed at the mapped page; stored prices kept |
| L | Using AI in Your Aesthetic Practice | ai reader: 0 price(s) kept, 0 dropped by the on-page checks; no prices parsed at the mapped page; stored prices kept |
| M | Supporting Women with Eating Disorders and Pregnan | no prices parsed at the mapped page; stored prices kept |
| M | ACPRC Respiratory Support Worker Study Day | no prices parsed at the mapped page; stored prices kept |
| M | Glasgow 2027 | ai reader: 0 price(s) kept, 0 dropped by the on-page checks; no prices parsed at the mapped page; stored prices kept; booking link not found on the event page |
| F2 | KSUOG Precongress course on Advanced Fetal US | no prices parsed at the mapped page; stored prices kept |
| H | AAOS 2027 Annual Meeting | no prices parsed at the mapped page; stored prices kept |
| H | 4th World Congress on Rare Skin Diseases | fee page https://www.wcrsd.com/en/registration/ could not be read; booking link not found on the event page |
| E | Virtual Town Hall Meeting with Dr Sheuli Porkess | ai reader: 0 price(s) kept, 0 dropped by the on-page checks; no prices parsed at the mapped page; stored prices kept; picture read failed (picture 1 of 1 gave no prices); stored prices kept |
| E | FPM Annual Conference 2026 | picture read failed (picture 1 of 2 gave no prices); stored prices kept |
| E | Festive FPM Gathering 2026 | picture read failed (picture 1 of 1 gave no prices); stored prices kept |
| G | UEG Week 2026 | no prices parsed at the mapped page; stored prices kept |
| G | Breast Surgery as Day Surgery - BADS Conference | ai reader: 0 price(s) kept, 0 dropped by the on-page checks; no prices parsed at the mapped page; stored prices kept; booking link not found on the event page |
| G | ICOPLAST Webinar - Global Perspectives in Sarcoma  | ai reader: 0 price(s) kept, 0 dropped by the on-page checks; no prices parsed at the mapped page; stored prices kept; booking link not found on the event page |
| F | FDA Medical Device User Fee Reauthorization and Wh | no prices parsed at the mapped page; stored prices kept |
| F | 40th Annual Meeting of the International Society o | booking link not found on the event page |
| G2 | FUSIC/FAMUS Course, 8 & 9 April 2027, Doncaster | picture read failed (picture 1 of 1 gave no prices); stored prices kept |
| G2 | 16th Ultrasound in Acute Care, 29 & 30 April 2027, | picture read failed (picture 1 of 1 gave no prices); stored prices kept |
| G2 | 23rd Annual Critical Care Symposium, 29 & 30 April | picture read failed (picture 1 of 1 gave no prices); stored prices kept |
| G2 | Level 1 Echocardiography, 5 December 2026, Peterbo | picture read failed (picture 1 of 1 gave no prices); stored prices kept |
| D | Enabling Patient-Centred Sampling: Total Laborator | section 'Registration Fees' not found on the page; booking link not found on the event page |

## Files

- `github/preflight-digest-<G>/pricing_<G>.md` and `pf_<G>.*`: the 15 groups from run 50336372197.
- `github_rerun/preflight-digest-<G>/`: D, F, G, G2, N and S from the re-runs.
- `mac_blocked_pricing.md`, `mac_blocked.md` / `.json`: the 7 Mac sources.
