# Pricing test, 48 sources: one source at a time (Mac, 16 Dec 20:15-21:00) vs the parallel GitHub run

Read-only, same test maps (main 22e2d4f), same 15 events per source. Run one source at a time, waiting while the RCoA scrape ran. AI usage-limit refusals: 0 (parallel run: 225).

Totals: 422 events; read fully 136 (parallel 71); same 7; new on empty 20; differ 109; not finished 286 (parallel 351).
"Differ" here includes events where only labels or row layout changed; the 66 changed events of the parallel run were checked live in ../test48/FOLLOWUP.md, the extra ones from this run have not been checked live yet.

Not finished, by last note: no prices parsed 110, booking link not found 104, page unreadable 18, section not found 15, fee link not found 15 (ACEP), booking page for another event 9, other 15.

| id | source | events | read fully: parallel run | read fully: one at a time | same | new on empty | differ | not finished |
|---|---|---|---|---|---|---|---|---|
| 3 | Royal Society of Medicine | 15 | 2 | 13 | 0 | 0 | 13 | 2 |
| 25 | Royal College of Physicians and Surgeo | 15 | 0 | 11 | 0 | 0 | 11 | 4 |
| 83 | Interface Aesthetics Courses | 9 | 2 | 9 | 0 | 4 | 5 | 0 |
| 58 | British Society for Haematology (BSH) | 15 | 0 | 7 | 0 | 0 | 7 | 8 |
| 28 | Royal College of Surgeons of Edinburgh | 15 | 0 | 6 | 0 | 0 | 6 | 9 |
| 7 | Royal College of Emergency Medicine (O | 15 | 8 | 14 | 1 | 0 | 13 | 1 |
| 60 | ERS - European Respiratory Society eve | 15 | 4 | 7 | 0 | 0 | 7 | 8 |
| 119 | HIS | 13 | 0 | 3 | 0 | 0 | 3 | 10 |
| 50 | EAU (European Association of Urology)  | 15 | 1 | 3 | 0 | 1 | 2 | 12 |
| 81 | EADV Events Calendar | 10 | 6 | 8 | 1 | 2 | 5 | 2 |
| 111 | ACC Scientific Session | 1 | 0 | 1 | 0 | 0 | 1 | 0 |
| 26 | Royal College of Pathologists | 15 | 4 | 5 | 3 | 2 | 0 | 10 |
| 66 | BAPRAS Courses, Meetings and Events | 9 | 2 | 3 | 0 | 2 | 1 | 6 |
| 122 | BASL | 8 | 2 | 3 | 0 | 1 | 2 | 5 |
| 124 | BSIR Events | 8 | 0 | 1 | 0 | 0 | 1 | 7 |
| 63 | FDI World Dental Federation events | 10 | 0 | 1 | 0 | 1 | 0 | 9 |
| 74 | SAM events | 15 | 11 | 12 | 0 | 1 | 11 | 3 |
| 151 | Digital Health Rewired | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 110 | BPNA Conference | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 37 | ACPGBI Events | 15 | 4 | 4 | 0 | 2 | 2 | 11 |
| 99 | ECR (European Congress of Radiology) | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 166 | HIMSS Global Health Conference & Exhib | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 21 | ESGO Congress | 1 | 1 | 1 | 0 | 0 | 1 | 0 |
| 88 | BESS courses and events | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| 67 | ESICM Congresses and Events | 6 | 1 | 1 | 0 | 0 | 1 | 5 |
| 116 | BSSH | 9 | 5 | 5 | 1 | 0 | 4 | 4 |
| 51 | EANM Calendar of Events | 15 | 3 | 3 | 0 | 3 | 0 | 12 |
| 2 | Royal College of Surgeons of England | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| 117 | Vascular Society | 15 | 2 | 2 | 0 | 0 | 2 | 13 |
| 27 | Royal College of Psychiatrists | 15 | 0 | 0 | 0 | 0 | 0 | 15 |
| 137 | ESHRE Campus and Annual Meeting | 11 | 0 | 0 | 0 | 0 | 0 | 11 |
| 163 | ESE Events & Key Dates | 14 | 1 | 1 | 0 | 0 | 1 | 13 |
| 49 | ESP Events | 7 | 5 | 5 | 0 | 1 | 4 | 2 |
| 155 | British Cardiovascular Society (BCS) | 5 | 0 | 0 | 0 | 0 | 0 | 5 |
| 115 | BAAPS Annual Conference | 5 | 0 | 0 | 0 | 0 | 0 | 5 |
| 52 | SCCM Conference Calendar | 15 | 0 | 0 | 0 | 0 | 0 | 15 |
| 29 | Resuscitation Council UK (Courses) | 15 | 0 | 0 | 0 | 0 | 0 | 15 |
| 135 | PCR Courses | 10 | 0 | 0 | 0 | 0 | 0 | 10 |
| 162 | ESGE Days | 1 | 1 | 1 | 0 | 0 | 1 | 0 |
| 33 | Faculty of Public Health | 6 | 0 | 0 | 0 | 0 | 0 | 6 |
| 79 | BSCCP Events | 5 | 1 | 1 | 0 | 0 | 1 | 4 |
| 55 | IDWeek | 1 | 1 | 1 | 0 | 0 | 1 | 0 |
| 14 | British Thoracic Oncology Group | 3 | 1 | 1 | 0 | 0 | 1 | 2 |
| 59 | ACEP Event Calendar | 15 | 0 | 0 | 0 | 0 | 0 | 15 |
| 35 | FPM Events | 2 | 0 | 0 | 0 | 0 | 0 | 2 |
| 42 | ARVO Annual Meeting | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 78 | ARRS Meetings & Courses | 3 | 0 | 0 | 0 | 0 | 0 | 3 |
| 129 | SBNS Event Calendar | 12 | 3 | 3 | 1 | 0 | 2 | 9 |
