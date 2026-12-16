# Pricing test: 48 shortlisted sources (read-only)

New way = the pricing step with each source's test map (extractors/pricing_maps_test.py). Stored = what MedConf holds now (the old way). Nothing was saved.

Columns: events opened; read complete; same prices; new way found prices where MedConf has none; the two differ; neither has prices; new way could not finish (MedConf would keep its prices).

| id | source | events | complete | same | new on empty | differ | none either | not finished |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 3 | Royal Society of Medicine | 15 | 13 | 0 | 0 | 13 | 0 | 2 |
| 52 | SCCM Conference Calendar | 15 | 0 | 0 | 0 | 0 | 0 | 15 |
| 135 | PCR Courses | 10 | 0 | 0 | 0 | 0 | 0 | 10 |
| 122 | BASL | 8 | 3 | 0 | 1 | 2 | 0 | 5 |
| 49 | ESP Events | 7 | 5 | 0 | 1 | 4 | 0 | 2 |
| 60 | ERS - European Respiratory Society event | 15 | 7 | 0 | 0 | 7 | 0 | 8 |
| 117 | Vascular Society | 15 | 2 | 0 | 0 | 2 | 0 | 13 |
| 51 | EANM Calendar of Events | 15 | 3 | 0 | 3 | 0 | 0 | 12 |
| 28 | Royal College of Surgeons of Edinburgh | 15 | 6 | 0 | 0 | 6 | 0 | 9 |
| 37 | ACPGBI Events | 15 | 4 | 0 | 2 | 2 | 0 | 11 |
| 35 | FPM Events | 2 | 0 | 0 | 0 | 0 | 0 | 2 |
| 7 | Royal College of Emergency Medicine (On- | 15 | 14 | 1 | 0 | 13 | 0 | 1 |
| 14 | British Thoracic Oncology Group | 3 | 1 | 0 | 0 | 1 | 0 | 2 |
| 66 | BAPRAS Courses, Meetings and Events | 9 | 3 | 0 | 2 | 1 | 0 | 6 |
| 67 | ESICM Congresses and Events | 6 | 1 | 0 | 0 | 1 | 0 | 5 |
| 163 | ESE Events & Key Dates | 14 | 1 | 0 | 0 | 1 | 0 | 13 |
| 25 | Royal College of Physicians and Surgeons | 15 | 11 | 0 | 0 | 11 | 0 | 4 |
| 81 | EADV Events Calendar | 10 | 8 | 1 | 2 | 5 | 0 | 2 |
| 116 | BSSH | 9 | 5 | 1 | 0 | 4 | 0 | 4 |
| 79 | BSCCP Events | 5 | 1 | 0 | 0 | 1 | 0 | 4 |
| 27 | Royal College of Psychiatrists | 15 | 0 | 0 | 0 | 0 | 0 | 15 |
| 124 | BSIR Events | 8 | 1 | 0 | 0 | 1 | 0 | 7 |
| 21 | ESGO Congress | 1 | 1 | 0 | 0 | 1 | 0 | 0 |
| 55 | IDWeek | 1 | 1 | 0 | 0 | 1 | 0 | 0 |
| 74 | SAM events | 15 | 12 | 0 | 1 | 11 | 0 | 3 |
| 99 | ECR (European Congress of Radiology) | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 110 | BPNA Conference | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 111 | ACC Scientific Session | 1 | 1 | 0 | 0 | 1 | 0 | 0 |
| 151 | Digital Health Rewired | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 162 | ESGE Days | 1 | 1 | 0 | 0 | 1 | 0 | 0 |
| 166 | HIMSS Global Health Conference & Exhibit | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 42 | ARVO Annual Meeting | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| 119 | HIS | 13 | 3 | 0 | 0 | 3 | 0 | 10 |
| 29 | Resuscitation Council UK (Courses) | 15 | 0 | 0 | 0 | 0 | 0 | 15 |
| 83 | Interface Aesthetics Courses | 9 | 9 | 0 | 4 | 5 | 0 | 0 |
| 59 | ACEP Event Calendar | 15 | 0 | 0 | 0 | 0 | 0 | 15 |
| 26 | Royal College of Pathologists | 15 | 5 | 3 | 2 | 0 | 0 | 10 |
| 129 | SBNS Event Calendar | 12 | 3 | 1 | 0 | 2 | 0 | 9 |
| 2 | Royal College of Surgeons of England | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| 155 | British Cardiovascular Society (BCS) | 5 | 0 | 0 | 0 | 0 | 0 | 5 |
| 50 | EAU (European Association of Urology) Ev | 15 | 3 | 0 | 1 | 2 | 0 | 12 |
| 58 | British Society for Haematology (BSH) | 15 | 7 | 0 | 0 | 7 | 0 | 8 |
| 78 | ARRS Meetings & Courses | 3 | 0 | 0 | 0 | 0 | 0 | 3 |
| 137 | ESHRE Campus and Annual Meeting | 11 | 0 | 0 | 0 | 0 | 0 | 11 |
| 33 | Faculty of Public Health | 6 | 0 | 0 | 0 | 0 | 0 | 6 |
| 63 | FDI World Dental Federation events | 10 | 1 | 0 | 1 | 0 | 0 | 9 |
| 88 | BESS courses and events | 4 | 0 | 0 | 0 | 0 | 0 | 4 |
| 115 | BAAPS Annual Conference | 5 | 0 | 0 | 0 | 0 | 0 | 5 |
| | **total** | 422 | 136 | 7 | 20 | 109 | 0 | 286 |

## Examples (up to 3 per source where the two differ or the new way found new prices)

### 3 Royal Society of Medicine

**Dermatology clinical cases: December** (2026-12-17) [page](https://www.rsm.ac.uk/events/dermatology/2026-27/dev03/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Show Virtual / In Person rates · £0.00 |  | GBP 0.00 | new |
| Member · RSM Fellow | GBP 0.00 |  | gone |
| Member · RSM Associate | GBP 0.00 |  | gone |
| Member · RSM Resident Doctor | GBP 0.00 |  | gone |
| Member · RSM Retired Fellow | GBP 0.00 |  | gone |
| Non-Member · Consultant / GP / SAS Doctors | GBP 84.00 |  | gone |
| Non-Member · Consultant / GP / SAS Doctors | GBP 80.00 |  | gone |
| Non-Member · Resident Doctor | GBP 50.00 |  | gone |
| Non-Member · Resident Doctor | GBP 47.00 |  | gone |

**Christmas Carols Concert 2026** (2026-12-17) [page](https://www.rsm.ac.uk/events/club/2026-27/xcv01/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Member · Standard |  | GBP 149.00 | new |
| Member · RSM Member | GBP 149.00 |  | gone |
| Non-Member · Guest | GBP 149.00 |  | gone |

**Applied Therapeutics in Palliative Medicine: A course for doctors** (2027-01-12) [page](https://www.rsm.ac.uk/events/palliative-care/2026-2027/plv02/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Day 1 · Member · Standard |  | GBP 250.00 | new |
| Day 1 · Non-Member · Standard |  | GBP 35.75 | new |
| Day 2 · Member · Standard |  | GBP 250.00 | new |
| Day 2 · Non-Member · Standard |  | GBP 35.75 | new |
| Day 3 · Member · Standard |  | GBP 250.00 | new |
| Day 3 · Non-Member · Standard |  | GBP 35.75 | new |
| Day 4 · Member · Standard |  | GBP 250.00 | new |
| Day 4 · Non-Member · Standard |  | GBP 35.75 | new |
| Day 5 · Member · Standard |  | GBP 250.00 | new |
| Day 5 · Non-Member · Standard |  | GBP 35.75 | new |
| Day 6 · Member · Standard |  | GBP 250.00 | new |
| Day 6 · Non-Member · Standard |  | GBP 35.75 | new |
| ... 13 more | | | |

### 122 BASL

**BASL School of Hepatology (face to face event) Registration now open** (2027-01-22) [page](https://www.basl.org.uk/index.cfm/events/list/cid/16/eid/999#eventContent820)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| BASL School of Hepatology · Non-member · Standard |  | GBP 72.00 | new |
| BASL School of Hepatology · BASL member · Standard |  | GBP 55.00 | new |
| Registration · BASL medically qualified members in training | GBP 0.00 |  | gone |
| Registration · Non-member | GBP 72.00 |  | gone |

**BASL Wilson's Disease Special Interest Group Annual Meeting - Register Now** (2027-01-29) [page](https://www.basl.org.uk/index.cfm/events/list/cid/16/eid/999#eventContent824)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Annual BASL Wilson’s Disease SIG Meeting · BASL member · Standard |  | GBP 46.00 | new |
| Annual BASL Wilson’s Disease SIG Meeting · Non-member · Standard |  | GBP 46.00 | new |

**BASL Basic Science Retreat Meeting** (2027-03-01) [page](https://www.basl.org.uk/index.cfm/events/list/cid/16/eid/999#eventContent791)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Registration · delegate · £350 |  | GBP 350.00 | new |
| Registration · Standard | GBP 350.00 |  | gone |

### 49 ESP Events

**EScoP Course on Lung and Thymic Pathology** (2027-04-05) [page](https://www.esp-pathology.org/event/escop-course-on-lung-and-thymic-pathology/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| What is included in the fees? · ESP Members* (course programme only) |  | EUR 400.00 | new |
| What is included in the fees? · Non-Members (course programme only) |  | EUR 440.00 | new |
| Registration Fees · ESP Members* (course programme only) | EUR 400.00 |  | gone |
| Registration Fees · Non-Members (course programme only) | EUR 440.00 |  | gone |
| Registration Fees · ESP Members* (incl. networking dinner) | EUR 435.00 |  | gone |
| Registration Fees · Non-Members (incl. networking dinner) | EUR 485.00 |  | gone |

**EScoP Course on Neuroendocrine Pathology** (2027-05-09) [page](https://www.esp-pathology.org/event/escop-course-on-neuroendocrine-pathology/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| What is included in the fees? · ESP Members* (course programme only) |  | EUR 400.00 | new |
| What is included in the fees? · Non-Members (course programme only) |  | EUR 440.00 | new |
| Registration Fees · ESP Members* (course programme only) | EUR 400.00 |  | gone |
| Registration Fees · Non-Members (course programme only) | EUR 440.00 |  | gone |
| Registration Fees · ESP Members* (incl. networking dinner) | EUR 435.00 |  | gone |
| Registration Fees · Non-Members (incl. networking dinner) | EUR 485.00 |  | gone |

**EScoP Course on Uropathology** (2027-06-24) [page](https://www.esp-pathology.org/event/escop-course-on-uropathology/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| What is included in the fees? · ESP Members* (course programme only) |  | EUR 400.00 | new |
| What is included in the fees? · Non-Members (course programme only) |  | EUR 440.00 | new |
| Registration Fees · ESP Members* (course programme only) | EUR 360.00 |  | gone |
| Registration Fees · Non-Members (course programme only) | EUR 410.00 |  | gone |
| Registration Fees · ESP Members* (incl. networking dinner) | EUR 400.00 |  | gone |
| Registration Fees · Non-Members (incl. networking dinner) | EUR 460.00 |  | gone |

### 60 ERS - European Respiratory Society events

**Journal Club: Acute respiratory distress syndrome 60-year anniversary – are we there yet?** (2026-12-17) [page](https://channel.ersnet.org/media-122725-journal-club-acute-respiratory-distress-syndrome-60-year-anniversary-are-we-there-yet-17-december-2026)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Free for ERS members · Member · Free |  | EUR 10.00 | new |
| Fees · Free | EUR 0.00 |  | gone |

**Journal Club – Advances in bronchoscopic diagnosis of lung lesions** (2027-01-12) [page](https://channel.ersnet.org/media-122805-journal-club-advances-in-bronchoscopic-diagnosis-of-lung-lesions-12-january-2027)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Free for ERS members · Member · Free |  | EUR 10.00 | new |
| Fees · Free | EUR 0.00 |  | gone |

**Optimising patients for curative-intent therapy: prehabilitation, risk reduction, comorbidities, and shared decision making** (2027-01-14) [page](https://channel.ersnet.org/media-122798-optimising-patients-for-curative-intent-therapy-prehabilitation-risk-reduction-comorbidities-and-shared-decision-making-14-january-2027)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Free for ERS members · Member · Free |  | EUR 10.00 | new |
| €10 for non-members · Non-member · Standard |  | EUR 10.00 | new |
| Fees · Free | EUR 0.00 |  | gone |

### 117 Vascular Society

**ASPIRE 8 - Preparation for Consultant Interviews & Practice** (2027-01-28) [page](https://www.vascularsociety.org.uk/events/164/aspire-8--preparation-for-consultant-interviews-practice)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| ASPIRE 8 Jan 2027 - Registration |  | GBP 250.00 | new |
| Registration · ASPIRE 8 Jan 2027 | GBP 250.00 |  | gone |

**ASPIRE 7 - Vascular FRCS Part 2 Exam Preparation Course** (2027-03-18) [page](https://www.vascularsociety.org.uk/events/199/aspire-7--vascular-frcs-part-2-exam-preparation-course)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| ASPIRE 7 - March 2027 |  | GBP 250.00 | new |
| Registration · ASPIRE 7 - March 2027 | GBP 250.00 |  | gone |

### 51 EANM Calendar of Events

**ESMIT Live Webinar “Best Practices and Pitfalls of Using LLMs in Nuclear Medicine”** (2027-02-05) [page](https://eanm.org/stec_event/esmit-live-webinar-best-practices-and-pitfalls-of-using-llms-in-nuclear-medicine/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Ticket |  | EUR 0.00 | new |

**ESMIT Live Webinar “Lutetium-177 PSMA Therapy & Diagnostic Imaging: The Technologist’s Role in Theranostic Workflows”** (2027-02-26) [page](https://eanm.org/stec_event/esmit-live-webinar-lutetium-177-psma-therapy-diagnostic-imaging-the-technologists-role-in-theranostic-workflows/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Ticket |  | EUR 0.00 | new |

**ESMIT Live Webinar “Networks in Nuclear Medicine: What, Why, How?”** (2027-03-12) [page](https://eanm.org/stec_event/esmit-live-webinar-networks-in-nuclear-medicine-what-why-how/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Ticket |  | EUR 0.00 | new |

### 28 Royal College of Surgeons of Edinburgh

**Course Details | The Edinburgh MRCS OSCE Preparation Course** (2027-01-09) [page](https://services.rcsed.ac.uk/events-courses/course-details-the-edinburgh-mrcs-osce-preparation-course-edinburgh/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Edinburgh MRCS OSCE Preparation Course · Delegates · Standard |  | GBP 450.00 | new |
| Course fee | GBP 545.00 |  | gone |
| Course fee if registered for the MRCS Part B examination prior to booking this c | GBP 500.00 |  | gone |
| RCSEd Affiliate fee | GBP 500.00 |  | gone |
| RCSEd Affiliate Fee if registered for MRCS Part B Examination prior to booking t | GBP 450.00 |  | gone |

**Course Details - Essentials in Robotic Surgery (Medtronic Hugo RAS System) - Afternoon Session** (2027-02-02) [page](https://services.rcsed.ac.uk/events-courses/essentials-in-robotic-surgery-medtronic-hugo-ras-system-afternoon-session/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| From £60 · Standard |  | GBP 60.00 | new |
| Full Fee | GBP 75.00 |  | gone |
| RCSEd Member &amp; Affiliate Fee | GBP 60.00 |  | gone |

**Essentials in Robotic Surgery (Medtronic Hugo RAS System) - Morning Session** (2027-02-02) [page](https://services.rcsed.ac.uk/events-courses/essentials-in-robotic-surgery-medtronic-hugo-ras-system-morning-session/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Delegates · From £60 |  | GBP 60.00 | new |
| Full Fee | GBP 75.00 |  | gone |
| RCSEd Member &amp; Affiliate Fee | GBP 60.00 |  | gone |

### 37 ACPGBI Events

**From Priorities to Protocols: Diverticular Disease Sandpit** (2027-03-09) [page](https://www.acpgbi.org.uk/events/1919/from_priorities_to_protocols_diverticular_disease_sandpit)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Ticket |  | GBP 0.00 | new |

**Liverpool International Colorectal Meeting** (2027-04-01) [page](https://www.acpgbi.org.uk/events/1933/liverpool_international_colorectal_meeting)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Both days |  | GBP 150.00 | new |
| Two-day pass | GBP 150.00 |  | gone |
| Thursday 1 & Friday 2 April One-day pass | GBP 100.00 |  | gone |
| Thursday 1 April only | GBP 100.00 |  | gone |
| Friday 2 April only | GBP 100.00 |  | gone |

**World Congress on Nursing and Health Care** (2027-04-05) [page](https://www.acpgbi.org.uk/events/1848/world_congress_on_nursing_and_health_care)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Type of Participation & Pricing · Speaker (In-Person) | USD 899.00 | USD 899.00 | same |
| Type of Participation & Pricing · Poster Presentation (In-Person) | USD 829.00 | USD 829.00 | same |
| Type of Participation & Pricing · Speaker/Poster (Virtual) | USD 499.00 | USD 499.00 | same |
| Type of Participation & Pricing · Delegate / Listener (In-Person) | USD 999.00 | USD 999.00 | same |
| Type of Participation & Pricing · Delegate / Listener (Virtual) | USD 599.00 | USD 599.00 | same |
| Type of Participation & Pricing · Student (In-Person) | USD 699.00 | USD 699.00 | same |
| Type of Participation & Pricing · Student (Virtual) | USD 449.00 | USD 449.00 | same |
| Type of Participation & Pricing · Exhibitor |  | USD 1,699.00 | new |

### 7 Royal College of Emergency Medicine (On-Demand)

**Paediatric pearls and pitfalls** (2026-12-17) [page](https://rcem.ac.uk/on-demand/paediatric-pearls-and-pitfalls-2/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Non-member all grades except student / retired · £240 · standard |  | GBP 240.00 | new |
| Non-member student / retired · £215 · standard |  | GBP 215.00 | new |
| Member all grades except student / retired · £120 · standard |  | GBP 120.00 | new |
| Member student / retired · £95 · standard |  | GBP 95.00 | new |
| Non-member all grades except student / retired | GBP 240.00 |  | gone |
| Non-member student / retired | GBP 215.00 |  | gone |
| Member all grades except student / retired | GBP 120.00 |  | gone |
| Member student / retired | GBP 95.00 |  | gone |

**Preparing for ACP credentialing** (2026-12-19) [page](https://rcem.ac.uk/on-demand/preparing-for-acp-credentialing-od/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Non-member all grades except student / retired · Non-member · Standard |  | GBP 240.00 | new |
| Non-member student / retired · Non-member · Standard |  | GBP 215.00 | new |
| Member all grades except student / retired · Member · Standard |  | GBP 120.00 | new |
| Member student / retired · Member · Standard |  | GBP 95.00 | new |
| Non-member all grades except student / retired | GBP 240.00 |  | gone |
| Non-member student / retired | GBP 215.00 |  | gone |
| Member all grades except student / retired | GBP 120.00 |  | gone |
| Member student / retired | GBP 95.00 |  | gone |

**How to manage the transition from trainee to consultant: Small step not a giant leap** (2026-12-23) [page](https://rcem.ac.uk/on-demand/how-to-manage-the-transition-from-trainee-to-consultant-small-step-not-a-giant-leap-2/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Non-member all grades except student / retired · £235 |  | GBP 235.00 | new |
| Non-member student / retired · £210 |  | GBP 210.00 | new |
| Member all grades except student / retired · £115 |  | GBP 115.00 | new |
| Member student / retired · £90 |  | GBP 90.00 | new |
| Non-member all grades except student / retired | GBP 235.00 |  | gone |
| Non-member student / retired | GBP 210.00 |  | gone |
| Member all grades except student / retired | GBP 115.00 |  | gone |
| Member student / retired | GBP 90.00 |  | gone |

### 14 British Thoracic Oncology Group

**25th BTOG Annual Conference 2027** (2027-03-03) [page](https://btog.org/25th-btog-annual-conference-2027/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Registration · Concessionary rate for All Nurses, AHPs, Screening and Clinical T |  | GBP 330.00 | new |
| Registration · Full rate for Drs with CCT - Consultants, Academic Professors and |  | GBP 600.00 | new |
| Registration · Non-profit and patient group rate |  | GBP 330.00 | new |
| Concessionary rate for All Nurses, AHPs, Screening and Clinical Trial Personnel  | GBP 330.00 |  | gone |
| Full rate for Drs with CCT - Consultants, Academic Professors and other senior p | GBP 600.00 |  | gone |
| Per day charge for concessionary and full rate | GBP 220.00 |  | gone |
| Non-profit and patient group rate | GBP 330.00 |  | gone |
| Non-sponsors industry rate | GBP 360.00 |  | gone |

### 66 BAPRAS Courses, Meetings and Events

**My Plastic Surgery Course - January 2027** (2027-01-14) [page](https://www.bapras.org.uk/professionals/training-and-education/my-plastic-surgery-course-essential-plastic-surgery-skills-for-junior-doctors---january-2026)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Registration fees · Junior Doctors · Early Bird |  | GBP 500.00 | new |
| Registration fees · Junior Doctors · Standard |  | GBP 550.00 | new |
| Registration Fees · Jan 2027 Course · Early bird | GBP 500.00 |  | gone |
| Registration Fees · Jan 2027 Course · After early bird | GBP 550.00 |  | gone |

**National Microvascular Course - Newcastle** (2027-02-04) [page](https://www.bapras.org.uk/professionals/training-and-education/courses-meetings-and-events/national-microvascular-course---newcastle)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Course Fees |  | GBP 625.00 | new |

**MY Plastic Surgery Course Essential Plastic Surgery Skills for Resident Doctors - June 2027** (2027-06-17) [page](https://www.bapras.org.uk/professionals/training-and-education/my-plastic-surgery-course-essential-plastic-surgery-skills-for-junior-doctors---june-2027)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Registration fees · Junior Doctors · June 2025 Course |  | GBP 500.00 | new |

### 67 ESICM Congresses and Events

**Intensive Care Innovation** (2027-02-04) [page](https://www.esicm.org/events/intensive-care-innovation2027/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Member · Standard |  | EUR 350.00 | new |
| NON-Member · Non-member · Standard |  | EUR 560.00 | new |
| Member · Standard |  | EUR 150.00 | new |
| ESICM Member in Training · Member · Standard |  | EUR 0.00 | new |
| NON-Member in Training · Non-member · Standard |  | EUR 0.00 | new |
| Researcher/Scientist · Other · Standard |  | EUR 0.00 | new |
| ESICM Member (2027 membership required) | EUR 350.00 |  | gone |
| NON-Member | EUR 560.00 |  | gone |
| ESICM Member N&AHP (2027 membership required) | EUR 150.00 |  | gone |
| ESICM Member (2027 membership required) & Current Datathon Participant | EUR 250.00 |  | gone |
| NON-Member & Current Datathon Participant | EUR 460.00 |  | gone |
| ESICM Member N&AHP (2027 membership required) & Current Datathon Participant | EUR 50.00 |  | gone |

### 163 ESE Events & Key Dates

**41st ESE Postgraduate Training Course - Porto, Portugal 2027** (2027-01-28) [page](https://www.ese-hormones.org/education-and-training/events-key-dates/41st-ese-postgraduate-training-course-porto-portugal-2027/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Online · ESE member ​ |  | EUR 145.00 | new |
| Online · ESE member ​ |  | EUR 210.00 | new |
| Online · ESE member reduced rates |  | EUR 95.00 | new |
| Online · Non-member |  | EUR 250.00 | new |
| Online · Non-member |  | EUR 370.00 | new |
| In-person: no accommodation · ESE member · Before Early Bird deadline | EUR 265.00 |  | gone |
| In-person: no accommodation · ESE member · After Early Bird deadline | EUR 395.00 |  | gone |
| In-person: no accommodation · ESE member reduced rates · Before Early Bird deadl | EUR 180.00 |  | gone |
| In-person: no accommodation · ESE member reduced rates · After Early Bird deadli | EUR 265.00 |  | gone |
| In-person: no accommodation · Non-member · Before Early Bird deadline | EUR 465.00 |  | gone |
| In-person: no accommodation · Non-member · After Early Bird deadline | EUR 690.00 |  | gone |
| Online · ESE member · Before Early Bird deadline | EUR 145.00 |  | gone |
| ... 5 more | | | |

### 25 Royal College of Physicians and Surgeons of Glasgow

**MRCS Part B Preparation Course** (2027-01-14) [page](https://rcpsg.ac.uk/education/mrcs-part-b-preparation-course)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Members £499 · Member · Standard |  | GBP 499.00 | new |
| Non-members £550 · Non-member · Standard |  | GBP 550.00 | new |
| Member | GBP 499.00 |  | gone |
| Non-member | GBP 550.00 |  | gone |

**Training the Clinical Trainer** (2027-01-14) [page](https://rcpsg.ac.uk/education/training-the-clinical-trainer)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Members £395 · Member · standard |  | GBP 395.00 | new |
| Non-members £495 · Non-member · standard |  | GBP 495.00 | new |
| Member | GBP 395.00 |  | gone |
| Non-member | GBP 495.00 |  | gone |

**Head and Neck Dissection Course** (2027-01-27) [page](https://rcpsg.ac.uk/education/head-and-neck-dissection-course)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Member · Member |  | GBP 700.00 | new |
| Non-member · Non-member |  | GBP 785.00 | new |
| Member | GBP 700.00 |  | gone |
| Non-member | GBP 785.00 |  | gone |

### 81 EADV Events Calendar

**6th International Conference of the European Hidradenitis Suppurativa Foundation (EHSF) e.V.** (2027-02-03) [page](https://ehsf-conference.com/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| on site attendance · Member (EHSF/EADV) · Early Bird |  | EUR 200.00 | new |
| on site attendance · Member (EHSF/EADV) · Late/On-site Fee |  | EUR 320.00 | new |
| on site attendance + media library access · Member (EHSF/EADV) · Late/On-site Fe |  | EUR 380.00 | new |
| on site attendance · Non-Member · Early Bird |  | EUR 380.00 | new |
| on site attendance · Non-Member · Late/On-site Fee |  | EUR 540.00 | new |
| on site attendance + media library access · Non-Member · Late/On-site Fee |  | EUR 620.00 | new |
| on site attendance + media library access · Patient organisation representatives |  | EUR 100.00 | new |
| on site attendance · Patient organisation representatives · Late/On-site Fee |  | EUR 100.00 | new |
| on site attendance · PhD (non-physician) Students · Early Bird |  | EUR 100.00 | new |
| on site attendance · PhD (non-physician) Students · Late/On-site Fee |  | EUR 200.00 | new |
| on site attendance · PhD (non-physician) Students · Late/On-site Fee |  | EUR 250.00 | new |
| on site attendance + media library access · Undergraduate Students · Early Bird |  | EUR 75.00 | new |
| ... 7 more | | | |

**26th ESPD Congress** (2027-05-13) [page](https://www.espd.info/espd2027)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Registration Fees · ESPD Member* · Early Registration | EUR 480.00 | EUR 480.00 | same |
| Registration Fees · ESPD Member* · Standard Registration |  | EUR 580.00 | new |
| Registration Fees · ESPD Member* · Onsite Registration |  | EUR 630.00 | new |
| Registration Fees · Non-Member · Early Registration | EUR 590.00 | EUR 590.00 | same |
| Registration Fees · Non-Member · Standard Registration |  | EUR 700.00 | new |
| Registration Fees · Non-Member · Onsite Registration |  | EUR 750.00 | new |
| Registration Fees · ESPD Resident/Fellow** · Early Registration | EUR 250.00 | EUR 250.00 | same |
| Registration Fees · ESPD Resident/Fellow** · Standard Registration |  | EUR 300.00 | new |
| Registration Fees · ESPD Resident/Fellow** · Onsite Registration |  | EUR 350.00 | new |
| Registration Fees · Non-ESPD Resident/Fellow** · Early Registration | EUR 320.00 | EUR 320.00 | same |
| Registration Fees · Non-ESPD Resident/Fellow** · Standard Registration |  | EUR 370.00 | new |
| Registration Fees · Non-ESPD Resident/Fellow** · Onsite Registration |  | EUR 420.00 | new |
| ... 6 more | | | |

**EADV Symposium 2027** (2027-05-20) [page](https://eadv.org/symposium/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Symposium Ticket · EADV Member · EARLY BIRD |  | EUR 300.00 | new |
| Symposium Ticket · EADV Member · MID RATE |  | EUR 450.00 | new |
| Symposium Ticket · EADV Member · FULL RATE |  | EUR 500.00 | new |
| Symposium Ticket · EADV Junior Fellow Member / EADV Senior Member · EARLY BIRD |  | EUR 150.00 | new |
| Symposium Ticket · EADV Junior Fellow Member / EADV Senior Member · MID RATE |  | EUR 225.00 | new |
| Symposium Ticket · EADV Junior Fellow Member / EADV Senior Member · FULL RATE |  | EUR 250.00 | new |
| Symposium Ticket · EARLY BIRD |  | EUR 80.00 | new |
| Symposium Ticket · MID RATE |  | EUR 80.00 | new |
| Symposium Ticket · FULL RATE |  | EUR 80.00 | new |
| Symposium Ticket · Non Member (DELEGATE) · EARLY BIRD |  | EUR 900.00 | new |
| Symposium Ticket · Non Member (DELEGATE) · MID RATE |  | EUR 1,350.00 | new |
| Symposium Ticket · Non Member (DELEGATE) · FULL RATE |  | EUR 1,500.00 | new |
| ... 33 more | | | |

### 116 BSSH

**European Board of Hand Surgery (EBHS) Diploma Preparation Course** (2027-02-04) [page](https://www.bssh.ac.uk/about/events/4913/european_board_of_hand_surgery_ebhs_diploma_preparation_course)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Registration fee · Delegate · Standard |  | GBP 100.00 | new |
| Registration fee | GBP 100.00 |  | gone |

**BSSH Instructional Course - Nerve and Tendon** (2027-02-05) [page](https://www.bssh.ac.uk/about/events/4905/bssh_instructional_course__nerve_and_tendon)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Registration · Consultant (BSSH Member) |  | GBP 275.00 | new |
| Registration · Consultant (Non-Member) |  | GBP 325.00 | new |
| Registration · Trainee |  | GBP 215.00 | new |
| Registration · Therapist |  | GBP 100.00 | new |
| Registration · STASH - Student |  | GBP 80.00 | new |
| Registration · Consultant (BSSH Member) |  | GBP 325.00 | new |
| Registration · Consultant (Non-Member) |  | GBP 375.00 | new |
| Registration · Trainee |  | GBP 280.00 | new |
| Registration · Therapist |  | GBP 175.00 | new |
| Registration · Consultant (BSSH Member) · Full Meeting 2 Days | GBP 475.00 |  | gone |
| Registration · Consultant (BSSH Member) · Full Meeting 2 Days | GBP 525.00 |  | gone |
| Registration · Consultant (BSSH Member) · 1 Day | GBP 275.00 |  | gone |
| ... 16 more | | | |

**Pulvertaft Fracture Fixation Course 2027** (2027-03-17) [page](https://www.bssh.ac.uk/about/events/4855/pulvertaft_fracture_fixation_course_2027)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Ticket |  | GBP 180.00 | new |
| Registration · 2-day Hand Fracture Fixation Course | GBP 580.00 |  | gone |
| Registration · 3-day Hand & Wrist Fixation course COMBINED | GBP 740.00 |  | gone |

### 79 BSCCP Events

**BSCCP Online OSCE Preparation Course** (2027-02-23) [page](https://www.bsccp.org.uk/events/bsccp-virtual-osce-preparation-course)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Course Fee · delegate · standard |  | GBP 320.00 | new |
| Course Fee | GBP 320.00 |  | gone |

### 124 BSIR Events

**VITALS 2027: Vascular Innovations and Technological Advancements Learning Symposium** (2027-03-11) [page](https://www.bsir.org/events/VITALS/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| BSIR Consultant Member · Member · Standard |  | GBP 330.00 | new |
| BSIR Trainee Member · Member · Standard |  | GBP 230.00 | new |
| BSIR Nurses & Radiographers Member · Member · Standard |  | GBP 210.00 | new |
| Non-Member · Non-Member · Standard |  | GBP 750.00 | new |
| Trainee Accepted Abstract · Abstract · Standard |  | GBP 0.00 | new |
| AHP Accepted Abstract · Abstract · Standard |  | GBP 0.00 | new |
| BSIR Consultant Member Accepted Abstract · Abstract · Standard |  | GBP 170.00 | new |
| Non-BSIR Consultant Member Accepted Abstract · Non-Member · Standard |  | GBP 400.00 | new |
| BSIR Staff Member · Staff · Standard |  | GBP 0.00 | new |
| Registration · BSIR Consultant Member | GBP 330.00 |  | gone |
| Registration · BSIR Trainee Member | GBP 230.00 |  | gone |
| Registration · BSIR Nurses & Radiographers Member | GBP 210.00 |  | gone |
| ... 6 more | | | |

### 21 ESGO Congress

**ESGO 2027 Congress** (2027-02-25) [page](https://congress.esgo.org/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| ESGO members · ESGO Member - Individual professional · Early-bird rate |  | EUR 550.00 | new |
| ESGO members · ESGO Member - Individual professional · Standard rate |  | EUR 700.00 | new |
| ESGO members · ESGO Member - Individual professional · Onsite rate |  | EUR 950.00 | new |
| ESGO members · Student · Early-bird rate |  | EUR 125.00 | new |
| ESGO members · Student · Standard rate |  | EUR 225.00 | new |
| ESGO members · Student · Onsite rate |  | EUR 375.00 | new |
| ESGO members · Resident · Early-bird rate |  | EUR 175.00 | new |
| ESGO members · Resident · Standard rate |  | EUR 275.00 | new |
| ESGO members · Resident · Onsite rate |  | EUR 425.00 | new |
| ESGO members · Fellow · Early-bird rate |  | EUR 225.00 | new |
| ESGO members · Fellow · Standard rate |  | EUR 325.00 | new |
| ESGO members · Fellow · Onsite rate |  | EUR 475.00 | new |
| ... 95 more | | | |

### 55 IDWeek

**IDWeek 2027** (2027-10-06) [page](https://www.idweek.org/registration/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Registration Rates · Member · Advance |  | USD 900.00 | new |
| Registration Rates · Member · Regular |  | USD 1,050.00 | new |
| Registration Rates · Member · Onsite |  | USD 1,310.00 | new |
| Registration Rates · Member - DC · Advance |  | USD 425.00 | new |
| Registration Rates · Member - DC · Regular |  | USD 505.00 | new |
| Registration Rates · Member - DC · Onsite |  | USD 685.00 | new |
| Registration Rates · Member Trainee* · Advance |  | USD 455.00 | new |
| Registration Rates · Member Trainee* · Regular |  | USD 480.00 | new |
| Registration Rates · Member Trainee* · Onsite |  | USD 610.00 | new |
| Registration Rates · Member Trainee - DC · Advance |  | USD 215.00 | new |
| Registration Rates · Member Trainee - DC · Regular |  | USD 240.00 | new |
| Registration Rates · Member Trainee - DC · Onsite |  | USD 365.00 | new |
| ... 95 more | | | |

### 74 SAM events

**SONIC FAMUS Course, 14 January 2027, Nottinghamshire** (2027-01-14) [page](https://www.acutemedicine.org.uk/sam-events/sonic-famus-course-14-january-2027-nottinghamshire/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Cost |  | GBP 250.00 | new |
| Cost · Standard | GBP 250.00 |  | gone |

**FAMUS and RCEM POCUS, 18 & 19 January 2027, Cambridge & online** (2027-01-18) [page](https://www.acutemedicine.org.uk/sam-events/famus-and-rcem-pocus-18-19-january-2027-cambridge-online/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Course Cost |  | GBP 360.00 | new |
| Cost · Standard | GBP 360.00 |  | gone |

**FAMUS Course, 18 January 2027, London** (2027-01-18) [page](https://www.acutemedicine.org.uk/sam-events/famus-course-18-january-2027-london/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Cost |  | GBP 395.00 | new |
| Cost · Standard | GBP 395.00 |  | gone |

### 111 ACC Scientific Session

**ACC Scientific Session 2027** (2027-04-10) [page](https://accscientificsession.acc.org/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Student Registration · Member · Standard |  | USD 200.00 | new |
| Virtual Registration · Member · Standard |  | USD 200.00 | new |
| ACC.27-WCC@Home (Virtual) · ACC Fellow in Training Member | USD 399.00 |  | gone |
| ACC.27-WCC@Home (Virtual) · ACC Resident Member | USD 349.00 |  | gone |
| ACC.27-WCC@Home (Virtual) · ACC Student Member | USD 349.00 |  | gone |
| ACC.27-WCC@Home (Virtual) · Nonmember Physician | USD 749.00 |  | gone |
| ACC.27-WCC@Home (Virtual) · Nonmember Cardiovascular Team | USD 449.00 |  | gone |
| ACC.27-WCC@Home (Virtual) · Nonmember Cardiovascular Administrator | USD 449.00 |  | gone |
| ACC.27-WCC@Home (Virtual) · Nonmember Fellow in Training | USD 499.00 |  | gone |
| ACC.27-WCC@Home (Virtual) · Nonmember Resident | USD 449.00 |  | gone |
| ACC.27-WCC@Home (Virtual) · Nonmember Student | USD 449.00 |  | gone |
| ACC.27-WCC@Home (Virtual) · Industry/Other | USD 799.00 |  | gone |
| ... 84 more | | | |

### 162 ESGE Days

**ESGE Days 2027** (2027-04-29) [page](https://www.esgedays.org/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Early Bird (bookable until March 16, 2027) |  | EUR 580.00 | new |
| Standard (bookable from March 17, 2027) |  | EUR 730.00 | new |
| Late / On-Site Rate (walk-in registration) |  | EUR 835.00 | new |
| (bookable until May 1, 2027) |  | EUR 295.00 | new |
| Early Bird (bookable until March 16, 2027) |  | EUR 210.00 | new |
| Standard (bookable from March 17, 2027) |  | EUR 240.00 | new |
| Late / On-Site Rate (walk-in registration) |  | EUR 265.00 | new |
| (bookable until May 1, 2027) |  | EUR 85.00 | new |
| Early Bird (bookable until March 16, 2027) |  | EUR 290.00 | new |
| Standard (bookable from March 17, 2027) |  | EUR 440.00 | new |
| Late / On-Site Rate (walk-in registration) |  | EUR 495.00 | new |
| (bookable until May 1, 2027) |  | EUR 125.00 | new |
| ... 41 more | | | |

### 119 HIS

**Outbreaks training course** (2027-03-11) [page](https://www.his.org.uk/training-events/outbreaks-training-course/2027/outbreaks-training-course-11-march-2027/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Outbreaks training course · HIS Members · standard |  | GBP 125.00 | new |
| Outbreaks training course · Non-members · standard |  | GBP 225.00 | new |
| Delegate fees · HIS Members | GBP 125.00 |  | gone |
| Delegate fees · Non-members | GBP 225.00 |  | gone |

**HIS/UKHSA Foundation course in IPC (March 2027)** (2027-03-15) [page](https://www.his.org.uk/training-events/hisukhsa-foundation-course/2027/hisukhsa-foundation-course-in-ipc-mar-2027/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Delegate fees: HIS members · delegate · standard |  | GBP 600.00 | new |
| Delegate fees: Non-members · delegate · standard |  | GBP 750.00 | new |
| Delegate fees · HIS members | GBP 600.00 |  | gone |
| Delegate fees · Non-members | GBP 750.00 |  | gone |

**Water and wastewater safety in healthcare | Live online sessions** (2027-05-11) [page](https://www.his.org.uk/training-events/water-safety-in-healthcare/2027/water-safety-in-healthcare-may-2027/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Delegate fees: HIS members · delegate · standard |  | GBP 500.00 | new |
| Delegate fees: Non-members · delegate · standard |  | GBP 650.00 | new |
| Delegate fees · HIS members | GBP 500.00 |  | gone |
| Delegate fees · Non-members | GBP 650.00 |  | gone |

### 83 Interface Aesthetics Courses

**Skin Boosters Course** (2026-12-19) [page](https://interfaceaesthetics.co.uk/courses/skin-boosters-course/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Skin Boosters Course · Healthcare professional · From £ 949.00 |  | GBP 949.00 | new |
| Course fee · From | GBP 949.00 |  | gone |

**Foundation Botox and Fillers Course for Healthcare Professionals** (2027-01-09) [page](https://interfaceaesthetics.co.uk/courses/foundation-course-in-injectables/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Foundation Botox and Fillers Course for Healthcare Professionals · Healthcare Pr |  | GBP 990.00 | new |

**Advanced Toxin & Cannula Skills Course** (2027-01-10) [page](https://interfaceaesthetics.co.uk/courses/advanced-toxin-cannula-skills-course/)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Advanced Toxin & Cannula Skills Course · Healthcare professional · From £ 1,150. |  | GBP 1,150.00 | new |
| Course fee · From | GBP 1,150.00 |  | gone |

### 26 Royal College of Pathologists

**Post American Society of Haematology (ASH) Significant Highlights** (2027-01-19) [page](https://www.rcpath.org/event/post-american-society-of-haematology-ash-significant-highlights-4.html)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| 2-Day Attendance · Consultant · Early Bird |  | GBP 192.00 | new |
| 2-Day Attendance · Consultant · Standard |  | GBP 240.00 | new |
| 2-Day Attendance · Consultant · Late |  | GBP 240.00 | new |
| 2-Day Attendance · Consultant · Onsite |  | GBP 240.00 | new |
| 2-Day Attendance · Resident Doctor, Nurse, AHP · Early Bird |  | GBP 144.00 | new |
| 2-Day Attendance · Resident Doctor, Nurse, AHP · Standard |  | GBP 192.00 | new |
| 2-Day Attendance · Resident Doctor, Nurse, AHP · Late |  | GBP 192.00 | new |
| 2-Day Attendance · Resident Doctor, Nurse, AHP · Onsite |  | GBP 192.00 | new |
| Single Day Attendance · Consultant · Early Bird |  | GBP 132.00 | new |
| Single Day Attendance · Consultant · Standard |  | GBP 180.00 | new |
| Single Day Attendance · Consultant · Late |  | GBP 180.00 | new |
| Single Day Attendance · Consultant · Onsite |  | GBP 180.00 | new |
| ... 4 more | | | |

**British Association Of Urological Pathologists Virtual Advanced Bladder Pathology Course** (2027-01-25) [page](https://www.rcpath.org/event/british-association-of-urological-pathologists-virtual-advanced-bladder-pathology-course.html)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Individual Price · Delegate · Standard |  | GBP 160.00 | new |

### 129 SBNS Event Calendar

**Queen Square Vascular Neurosurgery Course 2027** (2027-01-29) [page](https://www.sbns.org.uk/event-calendar/queen-square-vascular-neurosurgery-course-2027.html)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Price |  | GBP 250.00 | new |
| (external) | GBP 100.00 |  | gone |
| (internal NHNN) | GBP 10.00 |  | gone |

**Vascular Neurosurgery Course 2027** (2027-01-29) [page](https://www.sbns.org.uk/event-calendar/vascular-neurosurgery-course-2027.html)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Price |  | GBP 250.00 | new |
| (external) | GBP 100.00 |  | gone |
| (internal NHNN) | GBP 10.00 |  | gone |

### 50 EAU (European Association of Urology) Events

**ORSI Academy: Basic Skills Course - Beginner Course** (2026-12-17) [page](https://uroweb.org/education-events/orsi-academy-basic-skills-course-2026-beginner-course)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Basic Skills Course - Urology · 2 days · €3.540,00 |  | EUR 3,540.00 | new |

**EAU Talent Incubator Programme - Leadership & Communication** (2027-01-14) [page](https://uroweb.org/education-events/eau-talent-incubator-programme)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Leadership & Communication module · Urologist · EAU Member · Standard |  | EUR 640.00 | new |
| Leadership & Communication module · Urologist · Non-EAU Member · Standard |  | EUR 805.00 | new |
| Leadership & Communication module · Resident · EAU Member · Standard |  | EUR 375.00 | new |
| Leadership & Communication module · Resident · Non-EAU Member · Standard |  | EUR 480.00 | new |
| Registration · Urologist · EAU Member | EUR 640.00 |  | gone |
| Registration · Urologist · Non-EAU Member | EUR 805.00 |  | gone |
| Registration · Resident · EAU Member | EUR 375.00 |  | gone |
| Registration · Resident · Non-EAU Member | EUR 480.00 |  | gone |

**EAU Talent Incubator Programme - Policy & Innovation** (2027-04-22) [page](https://uroweb.org/education-events/eau-talent-incubator-programme-4)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| EAU Talent Incubator Programme - Policy & Innovation · Urologist · EAU Member ·  |  | EUR 620.00 | new |
| EAU Talent Incubator Programme - Policy & Innovation · Urologist · Non-EAU Membe |  | EUR 780.00 | new |
| EAU Talent Incubator Programme - Policy & Innovation · Resident · EAU Member · S |  | EUR 365.00 | new |
| EAU Talent Incubator Programme - Policy & Innovation · Resident · Non-EAU Member |  | EUR 465.00 | new |
| Registration · Urologist · EAU Member | EUR 620.00 |  | gone |
| Registration · Urologist · Non-EAU Member | EUR 780.00 |  | gone |
| Registration · Resident · EAU Member | EUR 365.00 |  | gone |
| Registration · Resident · Non-EAU Member | EUR 465.00 |  | gone |

### 58 British Society for Haematology (BSH)

**Return to Work Day 2027** (2027-01-19) [page](https://b-s-h.org.uk/education/conference-and-events/events/return-to-work-day-2027)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Consultants · BSH member · Standard |  | GBP 40.00 | new |
| Consultants · non member · Standard |  | GBP 80.00 | new |
| Trainees · BSH member · Standard |  | GBP 20.00 | new |
| Trainees · non member · Standard |  | GBP 40.00 | new |
| Consultants · BSH members | GBP 40.00 |  | gone |
| Consultants · Non-members | GBP 80.00 |  | gone |
| Trainees · BSH members | GBP 20.00 |  | gone |
| Trainees · Non-members | GBP 40.00 |  | gone |

**2027 BSH Paediatric Special Interest Group Meeting** (2027-01-22) [page](https://b-s-h.org.uk/education/conference-and-events/events/2027-bsh-paediatric-special-interest-group-meeting)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Consultants · BSH members · Standard |  | GBP 80.00 | new |
| Consultants · non members · Standard |  | GBP 160.00 | new |
| Non-consultants · BSH members · Standard |  | GBP 45.00 | new |
| Non-consultants · non members · Standard |  | GBP 90.00 | new |
| Consultants · BSH members | GBP 80.00 |  | gone |
| Consultants · Non-members | GBP 160.00 |  | gone |
| Non-consultants · BSH members | GBP 45.00 |  | gone |
| Non-consultants · Non-members | GBP 90.00 |  | gone |

**Advancing understanding of Exercise Immunology in CLL** (2027-01-26) [page](https://b-s-h.org.uk/education/conference-and-events/events/advancing-understanding-of-exercise-immunology-in-cll)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Delegate · BSH Member · Standard |  | GBP 0.00 | new |
| Delegate · BSH Member · Early Bird |  | GBP 0.00 | new |
| Delegate · Non-Member · Standard |  | GBP 0.00 | new |
| Delegate · Non-Member · Early Bird |  | GBP 0.00 | new |
| Delegate · Standard | GBP 0.00 |  | gone |

### 63 FDI World Dental Federation events

**FDI World Dental Congress 2027** (2027-10-21) [page](https://www.fdiworlddental.org/fdi-world-dental-congress-2027)

| Price | Stored now | New way | |
| --- | --- | --- | --- |
| Congress Registrations · International · Non-Member · Dentists Delgates · EARLY  |  | USD 530.00 | new |
| Congress Registrations · International · Non-Member · Dentists Delgates · LATE F |  | USD 590.00 | new |
| Congress Registrations · International · Non-Member · Dentists Delgates · ONSITE |  | USD 650.00 | new |
| Congress Registrations · International · Non-Member · Young Dentist · EARLY BIRD |  | USD 295.00 | new |
| Congress Registrations · International · Non-Member · Young Dentist · LATE FEE |  | USD 325.00 | new |
| Congress Registrations · International · Non-Member · Young Dentist · ONSITE |  | USD 385.00 | new |
| Congress Registrations · Student Delegate · EARLY BIRD |  | USD 205.00 | new |
| Congress Registrations · Student Delegate · LATE FEE |  | USD 225.00 | new |
| Congress Registrations · Student Delegate · ONSITE |  | USD 255.00 | new |
| Congress Registrations · Dental Auxiliaries/ Dental technicians/ Dental Hygienis |  | USD 260.00 | new |
| Congress Registrations · Dental Auxiliaries/ Dental technicians/ Dental Hygienis |  | USD 295.00 | new |
| Congress Registrations · Dental Auxiliaries/ Dental technicians/ Dental Hygienis |  | USD 335.00 | new |
