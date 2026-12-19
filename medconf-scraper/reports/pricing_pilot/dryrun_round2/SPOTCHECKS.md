# Dry run round 2: spot checks of UNCHANGED prices against organiser pages (19 Dec 2026)

Read-only. These are events whose price the round-2 branch would NOT change, so this checks what MedConf shows today (read from the live database, nothing written).

**Method.** Per active source I took up to 3 upcoming live events with a stored price and 2 without (upcoming first, skipping events already in CHECKS.md): 457 events in 160 sources. I rendered each organiser page in a real browser on the Mac, plus the booking link and up to 4 fee / registration links on it where the price was not on the event page. **Priced:** right = every stored amount appears on the organiser page; wrong = an amount that is not the event's ticket price (another event's table, a non-ticket row, an out-of-date price, page code); unclear = the amounts are not visible to a browser without logging in or going into a booking system. Labels were looked at only where amounts failed. **Unpriced:** right = the page publishes no ticket price (deposits, no-show fees, banners for other events and travel grants don't count); wrong = the page does show a price or says free and MedConf has none.

## Headline

**Sample: 457 events in 160 sources.** With a price: 207 right, 18 wrong, 43 unclear. Without a price: 178 right, 11 wrong (price on the page but missed).

22 sources had at least one wrong event, so I checked every live event of those 22 sources (the same way): see the second table.

What goes wrong, in order of how often:
1. **Price on the page but none stored** (41 events in the whole-source check): RCGP 11 (member-free events, £45 practice-staff webinars, £15 / £100 careers fair), ACEP 10 ("Starting at $1,545" course list), SCCM 6 ("Cost: $250"), Interface Aesthetics 4 ("From £990"), SAM 3, RCOG 3 and one each at RCR, RCPSG, EASL and the Vascular Society ("free" pages).
2. **One fee table stored on several different events** (copied from a shared list or a sibling page): EASL (€407 / €605 / €715 on 7 events incl. the 2028 and 2029 congresses), BASL ("Day Registration £95 …" on 3 events), AASLD ("Courses Cost" on 2), RCOG ("MRCOG Part 3" exam fees on 2 courses), SCCM ("Price $920" on 4).
3. **Rows that are not tickets:** BOA "…window.data" £3,450 (page code, 4 events), BESS media/sponsor packages, BSCCP accreditation charge, WFNS airfare reimbursement, BAUS "Site Registration £1.50", British Hip Society event with RSM labels.
4. **Out of date:** Keystone (student $845 vs $1,095 now), ViVE, DDW, ACC, BAUS Core Urology (£630 / £800 vs £200-£350 by day).

No wrong price came from an event the round-2 branch changes: every source named here would keep these values under round 2 too, so they need either a map fix or a clean-up, not a rollout decision.

## Whole-source check of the sources with a wrong spot check

| Source | Map | Live events | Priced: right | Priced: wrong | Priced: unclear | Unpriced: right | Unpriced: wrong (missed) |
|---|---|---|---|---|---|---|---|
| RCGP Events (1) | basic | 189 | 105 | 0 | 0 | 73 | 11 |
| SCCM Conference Calendar (52) | map | 90 | 2 | 4 | 1 | 77 | 6 |
| ACEP Event Calendar (59) | map | 50 | 3 | 0 | 11 | 26 | 10 |
| Royal College of Physicians and Surgeons of Glasgow (25) | map | 45 | 41 | 0 | 1 | 2 | 1 |
| Royal College of Radiologists (Events Portal) (12) | basic | 41 | 6 | 0 | 18 | 16 | 1 |
| BAUS (118) | map | 27 | 3 | 2 | 0 | 22 | 0 |
| SAM events (74) | map | 26 | 17 | 0 | 0 | 6 | 3 |
| Vascular Society (117) | map | 21 | 10 | 0 | 1 | 9 | 1 |
| Royal College of Obstetricians and Gynaecologists (9) | basic | 18 | 9 | 2 | 4 | 0 | 3 |
| EASL Events (65) | basic | 13 | 2 | 9 | 1 | 0 | 1 |
| British Orthopaedic Association (BOA) (131) | basic | 10 | 5 | 4 | 0 | 1 | 0 |
| AASLD events (87) | map | 10 | 1 | 2 | 0 | 7 | 0 |
| BASL (122) | map | 10 | 2 | 3 | 1 | 4 | 0 |
| Interface Aesthetics Courses (83) | map | 9 | 5 | 0 | 0 | 0 | 4 |
| Endocrine Society Meetings (77) | basic | 5 | 0 | 2 | 0 | 3 | 0 |
| BSCCP Events (79) | map | 5 | 1 | 2 | 1 | 1 | 0 |
| WFNS Events (161) | basic | 5 | 0 | 1 | 1 | 3 | 0 |
| BESS courses and events (88) | map | 4 | 0 | 1 | 0 | 3 | 0 |
| British Hip Society Meetings (172) | basic | 2 | 0 | 1 | 1 | 0 | 0 |
| DDW (Digestive Disease Week) (90) | basic | 1 | 0 | 1 | 0 | 0 | 0 |
| ViVE (102) | basic | 1 | 0 | 1 | 0 | 0 | 0 |
| ACC Scientific Session (111) | map | 1 | 0 | 1 | 0 | 0 | 0 |
| **Total** | | **583** | **212** | **36** | **41** | **253** | **41** |

## Every wrong event (sample and whole-source check)

| Source | Event | Stored now | Verdict | Reason |
|---|---|---|---|---|
| RCGP Events (1) | Learn to paint webinar - step by step! [395] | (no price) | **wrong** | price missed: page: free for all RCGP members |
| RCGP Events (1) | Beyond the Front Door: Exploring the Home of the RCGP [3487] | (no price) | **wrong** | page: "Cost Members Free*" with a refundable £10 deposit; nothing stored |
| RCGP Events (1) | Dorchester Sculpture Park Visit [4513] | (no price) | **wrong** | price missed: page: members free (£10 no-show deposit), £15 for guests |
| RCGP Events (1) | Severn Learn and Connect Conference 2027 [4602] | (no price) | **wrong** | price missed: page: free to RCGP members, £15 attendance deposit |
| RCGP Events (1) | Online / Scottish practice staff - Care navigation at reception [5975] | (no price) | **wrong** | price missed: page: £45.00 all tickets |
| RCGP Events (1) | Online / Scottish practice staff - Data protection, confidentiality, G [5978] | (no price) | **wrong** | price missed: page: £45.00 all tickets |
| RCGP Events (1) | Online / Scottish practice staff - Medical terminology for non-medical [5980] | (no price) | **wrong** | price missed: page: £45.00 all tickets |
| RCGP Events (1) | Severn sustainability and wellbeing day 2027 [6005] | (no price) | **wrong** | price missed: page: free to members (£15 deposit), £50 inc VAT non-members |
| RCGP Events (1) | Severn GP Registrar Careers Fair 2027 [6026] | (no price) | **wrong** | price missed: page: members £15, non-members £100 |
| RCGP Events (1) | RCGP North Wales Faculty First5 Support Group Meeting - March 2027 [6073] | (no price) | **wrong** | price missed: page: free for RCGP First5 members |
| RCGP Events (1) | Yorkshire CPD day - Bradford [6097] | (no price) | **wrong** | price missed: page: members £30 refundable deposit, non-members £30 |
| Royal College of Obstetricians and Gynaecologists (9) | RCOG Assisted Birth Simulation Training (ROBuST) [1563] | MRCOG Part 3: Upcoming dates and fees · UK and Rep: GBP 620.00; MRCOG Part 3: Upcoming dates and fees · Band A: GBP 994.00; MRCOG Part 3: Upcoming dates and fees · Band B: GBP 927.00; MRCOG Part 3: Upcoming dates and fees · Band C: GBP 680.00 | **wrong** | "MRCOG Part 3: Upcoming dates…" exam fees stored as course prices |
| Royal College of Obstetricians and Gynaecologists (9) | RCOG Basic Practical Skills Course [1577] | MRCOG Part 3: Upcoming dates and fees · UK and Rep: GBP 620.00; MRCOG Part 3: Upcoming dates and fees · Band A: GBP 994.00; MRCOG Part 3: Upcoming dates and fees · Band B: GBP 927.00; MRCOG Part 3: Upcoming dates and fees · Band C: GBP 680.00 | **wrong** | "MRCOG Part 3: Upcoming dates…" exam fees stored as course prices |
| Royal College of Obstetricians and Gynaecologists (9) | RCOG Careers Day [4245] | (no price) | **wrong** | price missed: page: "free to attend" |
| Royal College of Obstetricians and Gynaecologists (9) | RCOG Basic Practical Skills Course [5990] | (no price) | **wrong** | page: early bird £515, standard £572; nothing stored |
| Royal College of Obstetricians and Gynaecologists (9) | RCOG Basic Practical Skills Course [6061] | (no price) | **wrong** | page: early bird £515, standard £572; nothing stored |
| Royal College of Radiologists (Events Portal) (12) | BSTI Session 1 - CXR interpretation [6032] | (no price) | **wrong** | page: "free of charge for members and non-members"; nothing stored |
| Royal College of Physicians and Surgeons of Glasgow (25) | Let's Talk Travel Health Webinars [1358] | (no price) | **wrong** | page: webinar series "free to attend"; nothing stored |
| SCCM Conference Calendar (52) | Airway and Mechanical Ventilation Management [2359] | Price: USD 920.00 | **wrong** | stored single "Price $920"; page shows course rates $1,300 / $1,825 / $990 |
| SCCM Conference Calendar (52) | Critical Care Ultrasound: Adult [2361] | Price: USD 920.00 | **wrong** | stored single "Price $920"; page shows course rates $1,300 / $1,825 / $990 |
| SCCM Conference Calendar (52) | Airway and Mechanical Ventilation Management [2367] | Price: USD 920.00 | **wrong** | stored single "Price $920", not on the page |
| SCCM Conference Calendar (52) | 2027 Critical Care Congress [2414] | Price: USD 920.00; Price: USD 460.00 | **wrong** | single "Price $920 / $460", not on the congress page (same $920 stored on other SCCM courses) |
| SCCM Conference Calendar (52) | Critical Care Ultrasound: Adult [3851] | (no price) | **wrong** | price missed: page: rates $1,300 / $1,825 |
| SCCM Conference Calendar (52) | ICU Liberation-Geisinger Medical Center [4390] | (no price) | **wrong** | price missed: page: "Cost: $250.00" |
| SCCM Conference Calendar (52) | ICU Liberation-Geisinger Medical Center [4572] | (no price) | **wrong** | price missed: page: "Cost: $250.00" |
| SCCM Conference Calendar (52) | FCCS: Pediatrics-Seattle Children's Hospital [4669] | (no price) | **wrong** | price missed: page: $450 (+$13.75 fee) |
| SCCM Conference Calendar (52) | FCCS: Crisis Management-Geisinger Medical Center [4672] | (no price) | **wrong** | price missed: page: "Cost: $200.00" |
| SCCM Conference Calendar (52) | ICU Liberation-Geisinger Medical Center [4673] | (no price) | **wrong** | price missed: page: "Cost: $250.00" |
| ACEP Event Calendar (59) | 11th International Conference on Pediatric Emergency Medicine [3658] | (no price) | **wrong** | price missed: page: conference fee $100 |
| ACEP Event Calendar (59) | Emergency Procedures One-Day Course 2027 [3909] | (no price) | **wrong** | price missed: page: starting at $1,545 / $2,845 |
| ACEP Event Calendar (59) | Emergency Procedures Two-Day Course 2027 [3911] | (no price) | **wrong** | price missed: page: starting at $1,545 / $2,845 |
| ACEP Event Calendar (59) | Emergency Procedures One-Day Course 2027 [3912] | (no price) | **wrong** | price missed: page: starting at $1,545 / $2,845 |
| ACEP Event Calendar (59) | Emergency Procedures Two-Day Course 2027 [3913] | (no price) | **wrong** | price missed: page: starting at $1,545 / $2,845 |
| ACEP Event Calendar (59) | Emergency Procedures One-Day Course 2027 [3918] | (no price) | **wrong** | price missed: page: starting at $1,545 / $2,845 |
| ACEP Event Calendar (59) | Emergency Procedures One-Day Course 2027 [3924] | (no price) | **wrong** | price missed: page: starting at $1,545 / $2,845 |
| ACEP Event Calendar (59) | Emergency Procedures Two-Day Course 2027 [3925] | (no price) | **wrong** | price missed: page: starting at $1,545 / $2,845 |
| ACEP Event Calendar (59) | Emergency Procedures One-Day Course 2027 [3926] | (no price) | **wrong** | price missed: page: starting at $1,545 / $2,845 |
| ACEP Event Calendar (59) | The Art of Medicine Conference - 2027 [4354] | (no price) | **wrong** | page: General Admission $599, one day $249; nothing stored |
| EASL Events (65) | EASL Congress 2027 [2738] | Onsite Fees · Delegate – EASL Member · Early fees: EUR 407.00; Onsite Fees · Delegate – EASL Member · Standard fe: EUR 605.00; Onsite Fees · Delegate – EASL Member · Live fees: EUR 715.00; Onsite Fees · Trainees & Postdocs, Nurses, Allied : EUR 110.00 … | **wrong** | same EASL onsite fee table (€407 / €605 / €715 …) stored on 7 different events, including the 2028 and 2029 congresses |
| EASL Events (65) | Challenges in the treatment of hepatocelular carcinoma [2739] | Onsite Fees · Delegate – EASL Member · Early fees: EUR 407.00; Onsite Fees · Delegate – EASL Member · Standard fe: EUR 605.00; Onsite Fees · Delegate – EASL Member · Live fees: EUR 715.00; Onsite Fees · Trainees & Postdocs, Nurses, Allied : EUR 110.00 … | **wrong** | same EASL onsite fee table (€407 / €605 / €715 …) stored on 7 different events, including the 2028 and 2029 congresses |
| EASL Events (65) | EASL Bootcamp: bridging the gap between science & medicine in hepatolo [2740] | Onsite fees · Delegate – EASL Member: EUR 715.00; Onsite fees · Trainees & Postdocs, Nurses, Allied : EUR 220.00; Onsite fees · Delegate, from low-income economies*: EUR 100.00; Onsite fees · Trainees & Postdocs, from low-income: EUR 100.00 … | **wrong** | EASL onsite fee rows (€715 / €220) not on this event's page |
| EASL Events (65) | 10th European Club for Liver Cell Biology Meeting [2741] | Onsite Fees · Delegate – EASL Member · Early fees: EUR 407.00; Onsite Fees · Delegate – EASL Member · Standard fe: EUR 605.00; Onsite Fees · Delegate – EASL Member · Live fees: EUR 715.00; Onsite Fees · Trainees & Postdocs, Nurses, Allied : EUR 110.00 … | **wrong** | same EASL onsite fee table (€407 / €605 / €715 …) stored on 7 different events, including the 2028 and 2029 congresses |
| EASL Events (65) | Portal Hypertension [2742] | Onsite Fees · Delegate – EASL Member · Early fees: EUR 407.00; Onsite Fees · Delegate – EASL Member · Standard fe: EUR 605.00; Onsite Fees · Delegate – EASL Member · Live fees: EUR 715.00; Onsite Fees · Trainees & Postdocs, Nurses, Allied : EUR 110.00 … | **wrong** | same EASL onsite fee table (€407 / €605 / €715 …) stored on 7 different events, including the 2028 and 2029 congresses |
| EASL Events (65) | EASL Viral HOPE Conference 2027 [2743] | Onsite Fees · Delegate – EASL Member · Early fees: EUR 407.00; Onsite Fees · Delegate – EASL Member · Standard fe: EUR 605.00; Onsite Fees · Delegate – EASL Member · Live fees: EUR 715.00; Onsite Fees · Trainees & Postdocs, Nurses, Allied : EUR 110.00 … | **wrong** | same EASL onsite fee table (€407 / €605 / €715 …) stored on 7 different events, including the 2028 and 2029 congresses |
| EASL Events (65) | EASL – AASLD Masterclass 2027 [2744] | Onsite Fees · Delegate – EASL Member · Early fees: EUR 407.00; Onsite Fees · Delegate – EASL Member · Standard fe: EUR 605.00; Onsite Fees · Delegate – EASL Member · Live fees: EUR 715.00; Onsite Fees · Trainees & Postdocs, Nurses, Allied : EUR 110.00 … | **wrong** | same EASL onsite fee table (€407 / €605 / €715 …) stored on 7 different events, including the 2028 and 2029 congresses |
| EASL Events (65) | EASL Congress 2028 [2745] | Onsite Fees · Delegate – EASL Member · Early fees: EUR 407.00; Onsite Fees · Delegate – EASL Member · Standard fe: EUR 605.00; Onsite Fees · Delegate – EASL Member · Live fees: EUR 715.00; Onsite Fees · Trainees & Postdocs, Nurses, Allied : EUR 110.00 … | **wrong** | same EASL onsite fee table (€407 / €605 / €715 …) stored on 7 different events, including the 2028 and 2029 congresses |
| EASL Events (65) | EASL Congress 2029 [2746] | Onsite Fees · Delegate – EASL Member · Early fees: EUR 407.00; Onsite Fees · Delegate – EASL Member · Standard fe: EUR 605.00; Onsite Fees · Delegate – EASL Member · Live fees: EUR 715.00; Onsite Fees · Trainees & Postdocs, Nurses, Allied : EUR 110.00 … | **wrong** | same EASL onsite fee table (€407 / €605 / €715 …) stored on 7 different events, including the 2028 and 2029 congresses |
| EASL Events (65) | Preclinical Models of Vascular Liver Diseases [5982] | (no price) | **wrong** | page: "Participation is free of charge"; nothing stored |
| SAM events (74) | FAMUS Course, 1 February 2027, Manchester [6081] | (no price) | **wrong** | page: "Cost: £350"; nothing stored |
| SAM events (74) | FAMUS Course, 17 March 2027, Edinburgh [6082] | (no price) | **wrong** | price missed: page: "Cost: £200" |
| SAM events (74) | FUSIC Heart Course, 13 April 2027, Manchester [6083] | (no price) | **wrong** | price missed: page: "Cost: £350" |
| Endocrine Society Meetings (77) | Reimagining Diabetes: From Molecular Mechanisms to Transformative Ther [2923] | In Person · Early rate: USD 1,145.00; In Person · Student rate: USD 845.00; In Person · Regular rate: USD 1,395.00; Livestream · Student rate: USD 400.00 … | **wrong** | stored student $845 / early $1,145; page now shows student $1,095, regular $1,395 (out of date) |
| Endocrine Society Meetings (77) | Cardiometabolism and Interorgan Crosstalk: Novel Mechanisms and Therap [2924] | In Person · Early rate: USD 1,145.00; In Person · Student rate: USD 845.00; In Person · Regular rate: USD 1,395.00; Livestream · Student rate: USD 400.00 … | **wrong** | stored student $845 / early $1,145; page now shows student $1,095, regular $1,395 (out of date) |
| BSCCP Events (79) | BSCCP 2027 Annual Scientific Meeting [2935] | The BSCCP will now be charging an accreditation fe: GBP 250.00; Advanced Course: GBP 500.00 | **wrong** | stored "The BSCCP will now be charging an accred…" £250 and "Advanced Course" £500: not this meeting's tickets |
| BSCCP Events (79) | Basic Cervical Histopathology Virtual Course 2027 [3061] | The BSCCP will now be charging an accreditation fe: GBP 250.00; Advanced Course: GBP 500.00 | **wrong** | "Advanced Course £500" is another course; accreditation charge row is not a ticket |
| Interface Aesthetics Courses (83) | Foundation Botox and Fillers Course for Healthcare Professionals [2957] | (no price) | **wrong** | page: "From £990.00"; nothing stored |
| Interface Aesthetics Courses (83) | Advanced Biostimulators Training [2960] | (no price) | **wrong** | page: "From £1,150.00"; nothing stored |
| Interface Aesthetics Courses (83) | Polynucleotides Masterclass [2961] | (no price) | **wrong** | price missed: page: "From £549.00" |
| Interface Aesthetics Courses (83) | Periorbital Rejuvenation Training [2963] | (no price) | **wrong** | price missed: page: "From £1,150.00" |
| AASLD events (87) | Senescence in Chronic Liver Disease: Cause and Consequences [3496] | Courses Cost Member: USD 370.00; Non-Member: USD 570.00; Associate: USD 210.00; Student: USD 120.00 | **wrong** | same "Courses Cost" table (Member $370 …) stored for two different events; not on either page |
| AASLD events (87) | Digestive Disease Week® 2027 [3497] | Courses Cost Member: USD 370.00; Non-Member: USD 570.00; Associate: USD 210.00; Student: USD 120.00 | **wrong** | same "Courses Cost" table (Member $370 …) stored for two different events; not on either page |
| BESS courses and events (88) | BESS 2027 Manchester: Annual Scientific Meeting and Instructional Cour [3026] | Media Package Quantity Price: GBP 400.00; media posts Quantity Price: GBP 75.00 | **wrong** | stored "Media Package £400" and "media posts £75" are sponsor items, not tickets |
| DDW (Digestive Disease Week) (90) | DDW 2027 [3031] | AGA/ASGE Member Associate (MA): USD 199.00; AGA/ASGE Member Postdoctoral Fellow (MPD): USD 149.00; AGA/ASGE Member Student (MS): USD 149.00; AGA/ASGE Member Trainee (MT): USD 149.00 … | **wrong** | stored $149 / $199 / $598; page shows $252 / $378 / $431 member rates |
| ViVE (102) | ViVE 2027 [3020] | General Attendees · Healthcare Clinicians · Early : USD 1,395.00; General Attendees · Healthcare Clinicians · Standa: USD 1,595.00; General Attendees · Solution Providers & Vendors ·: USD 1,995.00; General Attendees · Solution Providers & Vendors ·: USD 2,995.00 … | **wrong** | stored $1,395 / $1,595 / $1,995; page shows clinicians $1,495 / $2,995 |
| ACC Scientific Session (111) | ACC Scientific Session 2027 [3148] | ACC.27-WCC@Home (Virtual) · ACC Fellow in Training: USD 399.00; ACC.27-WCC@Home (Virtual) · ACC Resident Member: USD 349.00; ACC.27-WCC@Home (Virtual) · ACC Student Member: USD 349.00; ACC.27-WCC@Home (Virtual) · Nonmember Physician: USD 749.00 … | **wrong** | several stored rates not on the page (page: physician member $1,549 / $1,649, team $899 / $949) |
| Vascular Society (117) | Series 2 - VS Monthly Webinar 4 - Workforce [4627] | (no price) | **wrong** | page: "This event is free for all delegates"; nothing stored |
| BAUS (118) | Challenges in Laparoscopy & Robotics [3354] | Site Registration: EUR 1.50; Site Registration: EUR 1.00; Site Registration: EUR 840.00 | **wrong** | "Site Registration" rows of £1.50 and £1.00 (not prices) |
| BAUS (118) | Core Urology Course 2027 [3886] | Registration · BAUS Member - Non Residential: GBP 630.00; Registration · Non-Member - Non Residential: GBP 800.00 | **wrong** | stored £630 / £800; page shows one day £200, two days £250, three days £350 |
| BASL (122) | BLTG Webinar - Psychological support for patients and carers [3384] | Day Registration: GBP 95.00; One Day Registration: GBP 75.00; One Day Registration: GBP 135.00; Non- members: GBP 70.00 | **wrong** | BLTG webinar given "Day Registration £95 / £75 / £135" from another event on the shared BASL list page |
| BASL (122) | BASL X-tra Online Conference [3386] | Day Registration: GBP 95.00; One Day Registration: GBP 75.00; One Day Registration: GBP 135.00; Non- members: GBP 70.00 | **wrong** | BASL "Day Registration £95 / £75 / £135, Non-members £70" copied from another event on the shared list page |
| BASL (122) | HCC-UK Annual Meeting [3522] | Day Registration: GBP 95.00; One Day Registration: GBP 75.00; One Day Registration: GBP 135.00; Non- members: GBP 70.00 | **wrong** | BASL "Day Registration £95 / £75 / £135, Non-members £70" copied from another event on the shared list page |
| British Orthopaedic Association (BOA) (131) | INTENSIVE COURSE IN BASIC SCIENCE IN ORTHOPAEDICS [3200] | BOA Future Leaders Programme window.dataLayer = wi: GBP 3,450.00 | **wrong** | stored label "BOA Future Leaders Programme window.data" £3,450: page code, not this course's fee |
| British Orthopaedic Association (BOA) (131) | Trauma and orthopaedics ST3 interview course [3202] | BOA Future Leaders Programme window.dataLayer = wi: GBP 3,450.00 | **wrong** | BOA junk row "BOA Future Leaders Programme window.data" £3,450 (same on 4 events) |
| British Orthopaedic Association (BOA) (131) | Hand & Wrist Fracture Fixation [3204] | BOA Future Leaders Programme window.dataLayer = wi: GBP 3,450.00 | **wrong** | BOA junk row "BOA Future Leaders Programme window.data" £3,450 (same on 4 events) |
| British Orthopaedic Association (BOA) (131) | BOA Annual Congress 2027 [3207] | BOA Future Leaders Programme window.dataLayer = wi: GBP 3,450.00 | **wrong** | BOA junk row "BOA Future Leaders Programme window.data" £3,450 (same on 4 events) |
| WFNS Events (161) | AIIMS MNSW 2027 [4181] | Trainfare / Airfare up to: INR 5,000.00; for Foreign delegates.: INR 10,000.00; Indian Delegates: INR 12,000.00; MCH/DNB Trainees/Fellows: INR 7,500.00 … | **wrong** | rows include "Trainfare / Airfare up to INR 5,000" (travel reimbursement), not a fee |
| British Hip Society Meetings (172) | Trauma Symposium 2027 [4372] | Member · RSM Associate · Day 1 (early bird until 2: GBP 0.00; Member · RSM Associate · Day 2 (early bird until 2: GBP 0.00; Member · RSM Fellow · Day 1 (early bird until 28 D: GBP 0.00; Member · RSM Fellow · Day 2 (early bird until 28 D: GBP 0.00 … | **wrong** | British Hip Society event stored with "Member · RSM Associate …" labels; amounts not on the page |

## Sample results by source (all 160 sources)

| Source | Map | Live | Priced right | Priced wrong | Priced unclear | Unpriced right | Unpriced wrong |
|---|---|---|---|---|---|---|---|
| AACR Meetings & Workshops (18) | basic | 40 | 3 | 0 | 0 | 2 | 0 |
| AAGL Events (48) | map | 6 | 0 | 0 | 1 | 2 | 0 |
| AAIC (104) | basic | 1 | 0 | 0 | 1 | 0 | 0 |
| AANS Events (47) | map | 7 | 0 | 0 | 0 | 2 | 0 |
| AAOS Annual Meeting & Courses (75) | basic | 7 | 3 | 0 | 0 | 2 | 0 |
| AAP National Conference & Exhibition (147) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| AASLD events (87) | map | 10 | 1 | 2 | 0 | 2 | 0 |
| ABN Community Calendar (160) | basic | 2 | 0 | 0 | 0 | 2 | 0 |
| ABS (121) | map | 10 | 3 | 0 | 0 | 2 | 0 |
| ACC Scientific Session (111) | map | 1 | 0 | 1 | 0 | 0 | 0 |
| ACEP Event Calendar (59) | map | 50 | 1 | 0 | 2 | 1 | 1 |
| ACOG Annual Clinical & Scientific Meeting (96) | basic | 1 | 0 | 0 | 1 | 0 | 0 |
| ACPGBI Events (37) | map | 20 | 3 | 0 | 0 | 2 | 0 |
| ACR Convergence (152) | basic | 1 | 0 | 0 | 1 | 0 | 0 |
| ADA Professional Meetings (168) | basic | 3 | 2 | 0 | 0 | 1 | 0 |
| Advance HE Events (53) | basic | 95 | 3 | 0 | 0 | 2 | 0 |
| Advanced Life Support Group (Courses) (24) | map | 14 | 1 | 0 | 0 | 2 | 0 |
| AMWC (Aesthetic & Anti-Aging Medicine World Congress) (148) | basic | 1 | 1 | 0 | 0 | 0 | 0 |
| APM Events (68) | basic | 3 | 2 | 0 | 1 | 0 | 0 |
| ARRS Meetings & Courses (78) | map | 3 | 2 | 0 | 0 | 1 | 0 |
| ASA Annual Meeting (113) | basic | 1 | 1 | 0 | 0 | 0 | 0 |
| ASCO Annual Meeting (15) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| ASCO Meetings-Education (16) | basic | 3 | 1 | 0 | 1 | 1 | 0 |
| ASGBI (38) | basic | 4 | 0 | 0 | 1 | 2 | 0 |
| ASH Meetings (139) | basic | 7 | 3 | 0 | 0 | 0 | 0 |
| ASN Kidney Week (112) | basic | 1 | 1 | 0 | 0 | 0 | 0 |
| ATACC Group Courses (82) | basic | 2 | 2 | 0 | 0 | 0 | 0 |
| ATS International Conference (153) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| AUA Annual Meeting (105) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| AUGIS Events (143) | basic | 3 | 0 | 0 | 0 | 2 | 0 |
| BAAPS Annual Conference (115) | map | 5 | 0 | 0 | 0 | 2 | 0 |
| BAD Annual Meeting (149) | basic | 1 | 1 | 0 | 0 | 0 | 0 |
| BAETS Events (46) | basic | 3 | 2 | 0 | 0 | 1 | 0 |
| BAPM Meetings and Events (128) | map | 4 | 2 | 0 | 0 | 2 | 0 |
| BAPRAS Courses, Meetings and Events (66) | map | 8 | 2 | 0 | 0 | 2 | 0 |
| BASL (122) | map | 7 | 1 | 1 | 1 | 2 | 0 |
| BAUS (118) | map | 24 | 2 | 1 | 0 | 2 | 0 |
| BCIS events (62) | basic | 3 | 0 | 0 | 0 | 2 | 0 |
| BDIAP Meetings (84) | map | 3 | 1 | 0 | 0 | 2 | 0 |
| BESS courses and events (88) | map | 4 | 0 | 1 | 0 | 2 | 0 |
| BIA infection events (73) | map | 6 | 3 | 0 | 0 | 2 | 0 |
| BMFMS Events (125) | map | 8 | 3 | 0 | 0 | 2 | 0 |
| BOFAS Annual Scientific Meeting (109) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| BPNA Conference (110) | map | 1 | 1 | 0 | 0 | 0 | 0 |
| British Cardiovascular Society (BCS) (155) | map | 6 | 3 | 0 | 0 | 2 | 0 |
| British Hip Society Meetings (172) | basic | 2 | 0 | 1 | 1 | 0 | 0 |
| British Oncology Pharmacy Association (13) | basic | 3 | 0 | 0 | 0 | 2 | 0 |
| British Orthopaedic Association (BOA) (131) | basic | 10 | 2 | 1 | 0 | 1 | 0 |
| British Society for Haematology (BSH) (58) | map | 7 | 1 | 0 | 1 | 2 | 0 |
| British Society of Gastroenterology (BSG) (130) | map | 9 | 3 | 0 | 0 | 2 | 0 |
| British Thoracic Oncology Group (14) | map | 1 | 0 | 0 | 1 | 0 | 0 |
| BSCCP Events (79) | map | 4 | 0 | 2 | 1 | 1 | 0 |
| BSGE events (61) | basic | 18 | 3 | 0 | 0 | 2 | 0 |
| BSIR Events (124) | map | 8 | 1 | 0 | 2 | 2 | 0 |
| BSPED Annual Meeting (150) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| BSR Conferences, Courses and Webinars (127) | basic | 8 | 3 | 0 | 0 | 1 | 0 |
| BSSH (116) | map | 9 | 3 | 0 | 0 | 2 | 0 |
| BTS Education and Events (126) | map | 32 | 3 | 0 | 0 | 2 | 0 |
| CCR London (100) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| CHEST Annual Meeting (108) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| College of Sexual and Reproductive Healthcare (CoSRH) (39) | basic | 3 | 0 | 0 | 0 | 2 | 0 |
| CRF Events Calendar (80) | map | 12 | 3 | 0 | 0 | 2 | 0 |
| CROI (98) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| DDW (Digestive Disease Week) (90) | basic | 1 | 0 | 1 | 0 | 0 | 0 |
| Derma Medical courses (71) | basic | 13 | 0 | 0 | 3 | 0 | 0 |
| Diabetes UK Professional Events (169) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| Digital Health Rewired (151) | map | 1 | 1 | 0 | 0 | 0 | 0 |
| EADV Events Calendar (81) | map | 10 | 3 | 0 | 0 | 2 | 0 |
| EAN Congress (103) | basic | 1 | 1 | 0 | 0 | 0 | 0 |
| EANM Calendar of Events (51) | map | 42 | 2 | 0 | 1 | 2 | 0 |
| EANS Community Calendar (159) | basic | 18 | 0 | 0 | 1 | 2 | 0 |
| EAPS Congress (93) | basic | 2 | 0 | 0 | 0 | 2 | 0 |
| EASL Events (65) | basic | 13 | 2 | 0 | 1 | 0 | 1 |
| EAU (European Association of Urology) Events (50) | map | 25 | 3 | 0 | 0 | 2 | 0 |
| ECCO event calendar (64) | basic | 6 | 2 | 0 | 1 | 2 | 0 |
| ECR (European Congress of Radiology) (99) | map | 1 | 1 | 0 | 0 | 0 | 0 |
| ECTRIMS Congress (91) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| EFORT Congress (92) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| EHA Congress (165) | basic | 1 | 0 | 0 | 1 | 0 | 0 |
| Endocrine Society Meetings (77) | basic | 5 | 0 | 2 | 0 | 2 | 0 |
| ENT UK Events (171) | basic | 6 | 2 | 0 | 0 | 2 | 0 |
| ERA Events (other events, Congress, Education, CME) (69) | basic | 4 | 1 | 0 | 0 | 2 | 0 |
| ERS - European Respiratory Society events (60) | map | 26 | 2 | 0 | 1 | 2 | 0 |
| ESAIC events (85) | basic | 7 | 1 | 0 | 2 | 2 | 0 |
| ESC Congress Calendar (36) | basic | 8 | 3 | 0 | 0 | 0 | 0 |
| ESCMID Global (97) | basic | 1 | 1 | 0 | 0 | 0 | 0 |
| ESCRS Meetings & Events (132) | basic | 4 | 1 | 0 | 0 | 2 | 0 |
| ESE Events & Key Dates (163) | map | 13 | 1 | 0 | 0 | 2 | 0 |
| ESGE Days (162) | map | 1 | 1 | 0 | 0 | 0 | 0 |
| ESGO Congress (21) | map | 1 | 1 | 0 | 0 | 0 | 0 |
| ESHRE Campus and Annual Meeting (137) | map | 11 | 3 | 0 | 0 | 2 | 0 |
| ESICM Congresses and Events (67) | map | 6 | 1 | 0 | 2 | 2 | 0 |
| ESMO Meeting Calendar (17) | map | 69 | 3 | 0 | 0 | 2 | 0 |
| ESP Events (49) | map | 6 | 3 | 0 | 0 | 2 | 0 |
| ESPID Meeting (94) | basic | 1 | 1 | 0 | 0 | 0 | 0 |
| ESSKA Congress (167) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| ESTRO Congresses (19) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| EULAR European Congress of Rheumatology (154) | basic | 1 | 1 | 0 | 0 | 0 | 0 |
| EULAR Events (134) | basic | 12 | 0 | 0 | 3 | 1 | 0 |
| EURETINA future meetings (86) | map | 6 | 1 | 0 | 0 | 2 | 0 |
| EUSEM courses & events (70) | basic | 4 | 1 | 0 | 2 | 0 | 0 |
| Faculty of Public Health (33) | map | 6 | 0 | 0 | 0 | 2 | 0 |
| FDI World Dental Federation events (63) | map | 9 | 0 | 0 | 0 | 2 | 0 |
| FICM Events (41) | map | 4 | 1 | 0 | 0 | 2 | 0 |
| FPM Events (35) | map | 2 | 1 | 0 | 0 | 1 | 0 |
| HIMSS Global Health Conference & Exhibition (166) | map | 1 | 1 | 0 | 0 | 0 | 0 |
| HIS (119) | map | 12 | 3 | 0 | 0 | 2 | 0 |
| IDWeek (55) | map | 1 | 1 | 0 | 0 | 0 | 0 |
| IFOS (International Federation of ORL Societies) (54) | map | 11 | 3 | 0 | 0 | 2 | 0 |
| IHI (57) | basic | 17 | 3 | 0 | 0 | 2 | 0 |
| IMCAS (157) | basic | 4 | 0 | 0 | 0 | 2 | 0 |
| Intensive Care Society (ICS) (133) | basic | 10 | 3 | 0 | 0 | 1 | 0 |
| Interface Aesthetics Courses (83) | map | 9 | 3 | 0 | 0 | 0 | 2 |
| International AIDS Society (IAS) Conferences (43) | basic | 3 | 1 | 0 | 0 | 2 | 0 |
| ISUOG (56) | basic | 8 | 2 | 0 | 1 | 2 | 0 |
| MDDUS Training & CPD (44) | basic | 43 | 2 | 0 | 1 | 0 | 0 |
| NHS ConfedExpo (101) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| NHS England Events (156) | basic | 16 | 3 | 0 | 0 | 1 | 0 |
| Orthopaedic Research Society (ORS) (158) | basic | 4 | 1 | 0 | 0 | 2 | 0 |
| PAS Meeting (95) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| PCR Courses (135) | map | 10 | 3 | 0 | 0 | 2 | 0 |
| RCEM Annual Conference 2027 (8) | basic | 1 | 0 | 0 | 1 | 0 | 0 |
| RCGP Events (1) | basic | 189 | 3 | 0 | 0 | 1 | 1 |
| RCOG World Congress 2027 (10) | basic | 1 | 0 | 0 | 1 | 0 | 0 |
| RCOphth Courses & Events (32) | basic | 20 | 3 | 0 | 0 | 0 | 0 |
| RCPCH Events & Courses (31) | basic | 43 | 3 | 0 | 0 | 2 | 0 |
| RCPE Events (30) | map | 25 | 3 | 0 | 0 | 1 | 0 |
| Resuscitation Council UK (Courses) (29) | map | 11 | 0 | 0 | 0 | 2 | 0 |
| Royal College of Emergency Medicine (Events) (6) | basic | 9 | 3 | 0 | 0 | 0 | 0 |
| Royal College of Emergency Medicine (On-Demand) (7) | map | 23 | 2 | 0 | 1 | 1 | 0 |
| Royal College of Obstetricians and Gynaecologists (9) | basic | 18 | 2 | 0 | 1 | 0 | 2 |
| Royal College of Pathologists (26) | map | 51 | 3 | 0 | 0 | 2 | 0 |
| Royal College of Physicians (4) | map | 66 | 3 | 0 | 0 | 2 | 0 |
| Royal College of Physicians and Surgeons of Glasgow (25) | map | 9 | 3 | 0 | 0 | 1 | 1 |
| Royal College of Psychiatrists (27) | map | 48 | 3 | 0 | 0 | 2 | 0 |
| Royal College of Radiologists (Events Portal) (12) | basic | 41 | 2 | 0 | 1 | 1 | 1 |
| Royal College of Surgeons (Courses) (5) | basic | 42 | 3 | 0 | 0 | 0 | 0 |
| Royal College of Surgeons of Edinburgh (28) | map | 25 | 3 | 0 | 0 | 0 | 0 |
| Royal College of Surgeons of England (2) | map | 4 | 3 | 0 | 0 | 1 | 0 |
| Royal Society of Medicine (3) | map | 36 | 3 | 0 | 0 | 2 | 0 |
| RSNA Annual Meeting (107) | basic | 1 | 0 | 0 | 1 | 0 | 0 |
| SAM events (74) | map | 21 | 3 | 0 | 0 | 1 | 1 |
| SBNS Event Calendar (129) | map | 11 | 3 | 0 | 0 | 2 | 0 |
| SCCM Conference Calendar (52) | map | 90 | 0 | 3 | 0 | 2 | 0 |
| The Ultrasound Site Courses (76) | basic | 7 | 3 | 0 | 0 | 0 | 0 |
| UEG Week (114) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| UKIO Congress (89) | basic | 1 | 0 | 0 | 0 | 1 | 0 |
| Vascular Society (117) | map | 15 | 3 | 0 | 0 | 1 | 1 |
| ViVE (102) | basic | 1 | 0 | 1 | 0 | 0 | 0 |
| WFNS Events (161) | basic | 5 | 0 | 1 | 1 | 2 | 0 |
| **Mapped total** | | | **120** | **11** | **14** | **100** | **6** |
| **Basic map total** | | | **87** | **7** | **29** | **78** | **5** |

## Unclear (sample)

| Source | Event | Reason |
|---|---|---|
| Royal College of Emergency Medicine (On-Demand) (7) | Preparing for ACP credentialing [590] | page shows only exam fees; course fees not visible |
| RCEM Annual Conference 2027 (8) | RCEM Annual Conference 2027 [599] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| Royal College of Obstetricians and Gynaecologists (9) | RCOG Basic Practical Skills Course [2135] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| RCOG World Congress 2027 (10) | RCOG World Congress 2027 [630] | 24 of 26 stored amounts on the page; £969 and £1,710 not found |
| Royal College of Radiologists (Events Portal) (12) | FRCR 2B (Radiology) Exam Preparation Course: Tips & Techniques (Januar [1698] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| British Thoracic Oncology Group (14) | 25th BTOG Annual Conference 2027 [1628] | page did not load |
| ASCO Meetings-Education (16) | 2027 ASCO Gastrointestinal Cancers Symposium [899] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ASGBI (38) | ASGBI International Surgical Congress 2028 [1780] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| MDDUS Training & CPD (44) | Professionalism: Fulfilling your duties as a doctor [6112] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| AAGL Events (48) | Minimally Invasive Gynecologic Surgery Course and Cadaver Lab [2161] | page shows Physician main course $2,999; stored early $2,699 / lab $3,299 not visible |
| EANM Calendar of Events (51) | Val d’Isère Vilgrain, the Essence of Imaging, 3rd edition [3084] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ISUOG (56) | First trimester fetal malformations [2974] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| British Society for Haematology (BSH) (58) | Multiple Myeloma Preceptorship 2027 [4055] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ACEP Event Calendar (59) | The Nuts and Bolts of Physician Reimbursement [4199] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ACEP Event Calendar (59) | ACEP Accelerate [2561] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ERS - European Respiratory Society events (60) | Putting pieces of the puzzle together: Multimodal personalised sleep a [2671] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ECCO event calendar (64) | ESGAR- IBUSXP Masterclass in Small Bowel Imaging 2027 [3672] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| EASL Events (65) | Infections in advanced chronic liver diseases [2737] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ESICM Congresses and Events (67) | Euro-Japan Forum [2767] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ESICM Congresses and Events (67) | LIVES Physiology – Transbiology [2768] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| APM Events (68) | Palliative Care Congress 2027 [2776] | labels say "Full Conference £120" but amount £140 (VAT?); several rates not visible |
| EUSEM courses & events (70) | Trauma 27 [2794] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| EUSEM courses & events (70) | 4th NON-INVASIVE VENTILATION (NIV) Certification course [3089] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| Derma Medical courses (71) | Advanced Botox & Dermal Filler Training Course [2796] | page did not load |
| Derma Medical courses (71) | Lip Filler Course & Masterclass [2798] | page did not load |
| Derma Medical courses (71) | Non-surgical Rhinoplasty Course & Masterclass [2799] | page did not load |
| BSCCP Events (79) | Online Cytology Course for Colposcopists [2931] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ESAIC events (85) | Train the Trainer Course: Part I 2027 [4026] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ESAIC events (85) | Masterclass in Statistics and Research Methodology 2027 [2986] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ACOG Annual Clinical & Scientific Meeting (96) | ACOG Annual Clinical & Scientific Meeting 2027 [2994] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| AAIC (104) | AAIC 2027 [3142] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| RSNA Annual Meeting (107) | RSNA Annual Meeting 2027 [3144] | page shows member-in-training $105; most stored rates not visible on the pages I opened |
| BASL (122) | International Hepatology Ultrasound Course - Royal Free Hospital [4219] | three of four stored rates on the page; £135 not found |
| BSIR Events (124) | Vascular Anomalies Annual Meeting 2027 [3737] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| BSIR Events (124) | BSIR Annual Scientific Meeting 2027 [3226] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| EULAR Events (134) | Systematic Autoimmune Rheumatic Disease-Associated Interstitial Lung D [3395] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| EULAR Events (134) | 9th EULAR Imaging Course 2027 [3397] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| EULAR Events (134) | 10th EULAR Course on Immunology 2027 [3399] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| ACR Convergence (152) | ACR Convergence 2027 [3813] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| EANS Community Calendar (159) | Hands-on Surgical Approaches to the Anterolateral Skull Base, Reconstr [3975] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| WFNS Events (161) | Chicago's Advanced Training in Skull Base Surgery [3988] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| EHA Congress (165) | EHA Congress 2027 [4220] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
| British Hip Society Meetings (172) | BHS Annual Meeting 2027 [4373] | stored amounts not visible on the event page or its fee/booking links (booking system or members-only) |
