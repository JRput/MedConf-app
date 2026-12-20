# Haiku pricing dry run 2026-12-19 (nothing saved)

Candidates: 1410 ({'failing': 125, 'copied': 273, 'problem': 521, 'unpriced': 491}); read 100; cost $1.37; finished

| decision | events | meaning |
|---|---|---|
| keep_flag | 41 | stored prices stay; the event is flagged for a person |
| nothing | 41 | Haiku found no price: stored prices stay (never deleted) |
| same | 11 | Haiku's proven prices equal the stored amounts: nothing to change |
| free_read_complete | 4 | the free map read is complete now |
| would_replace | 2 | a different, fuller proven set replaces the stored prices |
| would_save | 1 | new prices on an event with none stored |

| first reason | free_read_complete | keep_flag | nothing | same | would_replace | would_save |
|---|---|---|---|---|---|---|
| failing | 0 | 15 | 7 | 2 | 1 | 0 |
| copied | 4 | 10 | 5 | 6 | 0 | 0 |
| problem | 0 | 11 | 10 | 3 | 1 | 0 |
| unpriced | 0 | 5 | 19 | 0 | 0 | 1 |

Average cost per event: {'browse': 0.01067, 'mapped_first': 0.01954}; projected for all 1410 candidates: $21.37

- 2068 [RCPCH] MRCPCH Clinical exam preparation (in-person) (2027-01-06): keep_flag haiku says the list may be incomplete
  stored [['Kingdom Spaces available Fee', 375.0, 'GBP']]
- 1953 [RSM] Applied Therapeutics in Palliative Medicine: A course for doctors (2027-01-12): keep_flag haiku says the list may be incomplete
  stored [['Member · RSM Member · Day 1', 0.0, 'GBP'], ['Member · RSM Member · Lunch (optional)', 35.75, 'GBP'], ['Member · RSM Member · Day 2', 0.0, 'GBP'], ['Member · RSM Member · Day 3', 0.0, 'GBP'], ['Member · RSM Member · Day 4', 0.0, 'GBP'], ['Member · RSM Member · Day 5', 0.0, 'GBP'], ['Member · RSM Member · Day 6', 0.0, 'GBP'], ['Non-Member · Day 1', 750.0, 'GBP'], ['Non-Member · Day 2', 0.0, 'GBP'], ['Non-Member · Day 3', 0.0, 'GBP'], ['Non-Member · Day 4', 0.0, 'GBP'], ['Non-Member · Day 5', 0.0, 'GBP'], ['Non-Member · Day 6', 0.0, 'GBP']]
- 948 [AACR] AACR Conference: Redefining Lung Cancer: From Mechanistic Biology to Emerging and AI‑Driven Therapies (2027-01-14): keep_flag 2 price(s) not proven on their page
  stored [['Member · Active and Affiliate · Upper Income', 1125.0, 'USD'], ['Member · Active and Affiliate · Middle Income', 1445.0, 'USD'], ['Member · Associate and Emeritus · Upper Income', 665.0, 'USD'], ['Member · Associate and Emeritus · Middle Income', 860.0, 'USD'], ['Member · Patient Advocate · Upper Income', 295.0, 'USD'], ['Member · Patient Advocate · Middle Income', 310.0, 'USD'], ['Member · Student (High School/ Undergraduate) · Upper Income', 295.0, 'USD'], ['Member · Student (High School/ Undergraduate) · Middle Income', 310.0, 'USD'], ['Member · Nonprofit · Upper Income', 1525.0, 'USD'], ['Member · Nonprofit · Middle Income', 1735.0, 'USD'], ['Member · Industry · Upper Income', 1825.0, 'USD'], ['Member · Industry · Middle Income', 2075.0, 'USD'], ['Member · Pre/Postdoctoral Student 1 · Upper Income', 865.0, 'USD'], ['Member · Pre/Postdoctoral Student 1 · Middle Income', 1025.0, 'USD'], ['Member · Patient Advocate 2 · Upper Income', 865.0, 'USD'], ['Member · Patient Advocate 2 · Middle Income', 1025.0, 'USD']]
- 3200 [BOA] INTENSIVE COURSE IN BASIC SCIENCE IN ORTHOPAEDICS (2027-01-17): keep_flag haiku says the list may be incomplete
  stored [['BOA Future Leaders Programme window.dataLayer = window.dataLayer || []; function gtag() { dataLayer.push(arguments); } gtag("consent", "default", { ad_personalization: "denied", ad_storage: "denied", ', 3450.0, 'GBP']]
- 2937 [CRF] Complex Coronary Summit 2027 (2027-01-20): keep_flag haiku says the list may be incomplete
  stored [['Full Access · Physician · Early bird', 1199.0, 'USD'], ['Full Access · Physician · Standard', 1399.0, 'USD'], ['Full Access · Physician · Late', 1499.0, 'USD'], ['Full Access · Physician · One-Day Access', 699.0, 'USD'], ['Full Access · Allied Health Professional · Early bird', 299.0, 'USD'], ['Full Access · Allied Health Professional · Standard', 399.0, 'USD'], ['Full Access · Allied Health Professional · Late', 499.0, 'USD'], ['Full Access · Allied Health Professional · One-Day Access', 199.0, 'USD'], ['Full Access · Industry Professional · Early bird', 1499.0, 'USD'], ['Full Access · Industry Professional · Standard', 1699.0, 'USD'], ['Full Access · Industry Professional · Late', 1799.0, 'USD'], ['Full Access · Industry Professional · One-Day Access', 899.0, 'USD'], ['Full Access · Industry Professional Emerging Technology Company · Early bird', 999.0, 'USD'], ['Full Access · Industry Professional Emerging Technology Company · Standard', 1199.0, 'USD'], ['Full Access · Industry Professional Emerging Technology Company · Late', 1299.0, 'USD'], ['Full Access · Industry Professional Emerging Technology Company · One-Day Access', 499.0, 'USD']]
- 614 [RSM] Manchester Gut-Directed Hypnotherapy Course (2027-01-21): keep_flag 12 price(s) not proven on their page
  stored [['Member · RSM Member · Day 1 (Virtual)', 1190.0, 'GBP'], ['Member · RSM Member · Day 2 (Virtual)', 0.0, 'GBP'], ['Member · RSM Member · Day 3 (Virtual)', 0.0, 'GBP'], ['Member · RSM Member · Day 4 (Virtual)', 0.0, 'GBP'], ['Member · RSM Member · Day 5 (Virtual)', 0.0, 'GBP'], ['Member · RSM Member · Day 6 (In person)', 0.0, 'GBP'], ['Non-Member · Day 1 (Virtual)', 1700.0, 'GBP'], ['Non-Member · Day 2 (Virtual)', 0.0, 'GBP'], ['Non-Member · Day 3 (Virtual)', 0.0, 'GBP'], ['Non-Member · Day 4 (Virtual)', 0.0, 'GBP'], ['Non-Member · Day 5 (Virtual)', 0.0, 'GBP'], ['Non-Member · Day 6 (In person)', 0.0, 'GBP']]
- 2130 [RSM] General day 2: Right heart and pulmonary hypertension (2027-01-21): keep_flag 9 price(s) not proven on their page
  stored [['Member · RSM Associate · Meeting', 0.0, 'GBP'], ['Member · RSM Associate · Lunch (optional)', 35.75, 'GBP'], ['Member · RSM Fellow · Meeting', 0.0, 'GBP'], ['Member · RSM Fellow · Lunch (optional)', 35.75, 'GBP'], ['Member · RSM Resident Doctor · Meeting', 0.0, 'GBP'], ['Member · RSM Resident Doctor · Lunch (optional)', 35.75, 'GBP'], ['Member · RSM Retired Fellow · Meeting', 0.0, 'GBP'], ['Member · RSM Retired Fellow · Lunch (optional)', 35.75, 'GBP'], ['Member · RSM Student · Meeting', 0.0, 'GBP'], ['Member · RSM Student · Lunch (optional)', 35.75, 'GBP'], ['Non-Member · Consultant / GP / SAS Doctors', 141.0, 'GBP'], ['Non-Member · Other HCPs', 84.0, 'GBP'], ['Non-Member · Resident Doctor', 84.0, 'GBP'], ['Non-Member · Student', 44.0, 'GBP']]
- 4282 [BSGE] 2nd Annual HCA Healthcare UK Robotic Congress in Gynaecology 2027 (2027-01-22): keep_flag haiku says the list may be incomplete
  stored [['Price · Lowest rate', 100.0, 'GBP'], ['Price · Highest rate', 350.0, 'GBP']]
- 3646 [RCSEd] Course Details - Oncoplastic Breast Surgery Course (Ajman University UAE) (2027-01-23): keep_flag haiku says the list may be incomplete
  stored [['Course fee · From', 0.0, 'GBP']]
- 2822 [BIA] BIA Dilemmas Day 2027 - Virology & HIV (2027-01-26): keep_flag haiku says the list may be incomplete
  stored [['Non member', 160.0, 'GBP']]
- 1018 [AACR] AACR Special Conference in Cancer Research: Targeting RAS—Mechanisms, Novel Therapeutics, and Clinical Impact (2027-01-28): keep_flag 2 price(s) not proven on their page
  stored [['Member · Active and Affiliate · Upper Income', 1125.0, 'USD'], ['Member · Active and Affiliate · Middle Income', 1445.0, 'USD'], ['Member · Associate and Emeritus · Upper Income', 665.0, 'USD'], ['Member · Associate and Emeritus · Middle Income', 860.0, 'USD'], ['Member · Patient Advocate · Upper Income', 295.0, 'USD'], ['Member · Patient Advocate · Middle Income', 310.0, 'USD'], ['Member · Student (High School/Undergraduate) · Upper Income', 295.0, 'USD'], ['Member · Student (High School/Undergraduate) · Middle Income', 310.0, 'USD'], ['Member · Nonprofit · Upper Income', 1525.0, 'USD'], ['Member · Nonprofit · Middle Income', 1735.0, 'USD'], ['Member · Industry · Upper Income', 1825.0, 'USD'], ['Member · Industry · Middle Income', 2075.0, 'USD'], ['Member · Pre/Postdoctoral Student 1 · Upper Income', 865.0, 'USD'], ['Member · Pre/Postdoctoral Student 1 · Middle Income', 1025.0, 'USD'], ['Member · Patient Advocate 2 · Upper Income', 865.0, 'USD'], ['Member · Patient Advocate 2 · Middle Income', 1025.0, 'USD']]
- 3475 [SBNS] Vascular Neurosurgery Course 2027 (2027-01-29): would_replace 
  stored [['(external)', 100.0, 'GBP'], ['(internal NHNN)', 10.0, 'GBP']]
  haiku  [['External Fee · external · no rate period shown', 250.0, 'GBP'], ['Internal NHNN · internal NHNN · no rate period shown', 100.0, 'GBP'], ['Lectures only for NHNN Staff · NHNN staff · no rate period shown', 10.0, 'GBP']]
- 3708 [SBNS] Queen Square Vascular Neurosurgery Course 2027 (2027-01-29): keep_flag 3 price(s) not proven on their page
  stored [['(external)', 100.0, 'GBP'], ['(internal NHNN)', 10.0, 'GBP']]
- 593 [RCEM] Retaining ED staff: Policy, practice and research perspectives (2027-02-02): keep_flag 4 price(s) not proven on their page
  stored [['Non-member all grades except student / retired', 240.0, 'GBP'], ['Non-member student / retired', 215.0, 'GBP'], ['Member all grades except student / retired', 140.0, 'GBP'], ['Member student / retired', 95.0, 'GBP']]
- 4037 [ACEP] 2027 Oncologic Emergency Medicine Conference (2027-02-05): keep_flag 11 price(s) not proven on their page
  stored [['Price', 500.0, 'USD']]
- 4615 [RCPath] Autopsy webinar series – Industrial lung disease (2027-02-10): keep_flag 1 price(s) not proven on their page
  stored [['Standard', 0.0, 'GBP']]
- 590 [RCEM] Preparing for ACP credentialing (2026-12-19): keep_flag haiku says the list may be incomplete
  stored [['Non-member all grades except student / retired', 240.0, 'GBP'], ['Non-member student / retired', 215.0, 'GBP'], ['Member all grades except student / retired', 120.0, 'GBP'], ['Member student / retired', 95.0, 'GBP']]
- 4199 [ACEP] The Nuts and Bolts of Physician Reimbursement (2027-01-05): keep_flag 3 price(s) not proven on their page
  stored [['Reimbursement & Coding · ACEP Member', 1670.0, 'USD'], ['Reimbursement & Coding · ACEP Member Same Institution', 1520.0, 'USD'], ['Reimbursement & Coding · ACEP Member Resident', 1170.0, 'USD'], ['Reimbursement & Coding · Non-Member Physician', 2020.0, 'USD'], ['Reimbursement & Coding · Non-Member Physician Same Institution', 1980.0, 'USD'], ['Reimbursement & Coding · Non-Member Resident/Nurse/NP/PA', 1670.0, 'USD'], ['Reimbursement & Coding · Billing/Coding/Consultant', 1855.0, 'USD'], ['Reimbursement & Coding · Additional Billing/Coding/Consultant', 1665.0, 'USD'], ['Reimbursement & Coding · Nurse/Nurse Practitioner', 1670.0, 'USD'], ['Reimbursement & Coding · Physician Assistant', 1670.0, 'USD'], ['Coding Course ONLY · ACEP Member', 900.0, 'USD'], ['Coding Course ONLY · ACEP Member Same Institution', 790.0, 'USD'], ['Coding Course ONLY · ACEP Member Resident', 650.0, 'USD'], ['Coding Course ONLY · Non-Member Physician', 1095.0, 'USD'], ['Coding Course ONLY · Non-Member Physician Same Institution', 995.0, 'USD'], ['Coding Course ONLY · Non-Member Resident/Nurse/NP/PA', 900.0, 'USD'], ['Coding Course ONLY · Billing/Coding/Consultant', 985.0, 'USD'], ['Coding Course ONLY · Additional Billing/Coding/Consultant', 885.0, 'USD'], ['Coding Course ONLY · Nurse/Nurse Practitioner', 900.0, 'USD'], ['Coding Course ONLY · Physician Assistant', 900.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member', 770.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member Same Institution', 730.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member Resident', 520.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Physician', 925.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Physician Same Institution', 885.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Resident/Nurse/NP/PA', 770.0, 'USD'], ['Reimbursement Course ONLY · Billing/Coding/Consultant', 870.0, 'USD'], ['Reimbursement Course ONLY · Additional Billing/Coding/Consultant', 780.0, 'USD'], ['Reimbursement Course ONLY · Nurse/Nurse Practitioner', 770.0, 'USD'], ['Reimbursement Course ONLY · Physician Assistant', 770.0, 'USD']]
- 2366 [Advance HE] Aurora 26/27 – Wales & SW (2027-01-11): keep_flag 2 price(s) not proven on their page
  stored [['Registration · Member', 1130.0, 'GBP'], ['Registration · Non-Member', 1505.0, 'GBP']]
- 792 [RSM] Two revolutions in medicine: The history of open-heart surgery and beta cell therapy (2027-01-13): keep_flag 8 price(s) not proven on their page
  stored [['Member · RSM Member · Meeting', 0.0, 'GBP'], ['Member · RSM Student · Meeting', 0.0, 'GBP'], ['Non-Member · Meeting', 44.0, 'GBP'], ['Non-Member · Student · Meeting', 8.0, 'GBP'], ['Non-Member · Meeting', 25.0, 'GBP'], ['Non-Member · Student · Meeting', 6.0, 'GBP']]
- 2735 [EASL] EASL Liver Cancer Summit 2027 (2027-01-14): keep_flag 48 price(s) not proven on their page
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 2370 [Advance HE] Governance CPD: Whole System Governance (2027-01-14): keep_flag haiku says the list may be incomplete
  stored [['Registration · Member', 245.0, 'GBP'], ['Registration · Non-Member', 325.0, 'GBP']]
- 4289 [Advance HE] Governance CPD: Institutional Governance in HE – How the whole system enables the Board 2027 (2027-01-14): keep_flag 2 price(s) not proven on their page
  stored [['Registration · Member', 245.0, 'GBP'], ['Registration · Non-Member', 325.0, 'GBP']]
- 1692 [RCP] On-the-job teaching (2027-01-20): keep_flag 3 price(s) not proven on their page
  stored [['Non-member · (all grades)', 331.0, 'GBP'], ['Member · Consultant or equivalent SAS grades', 270.0, 'GBP'], ['Member · Resident doctor or equivalent SAS grades', 230.0, 'GBP']]
- 1693 [RCP] Clinical supervision (2027-01-21): keep_flag 3 price(s) not proven on their page
  stored [['Non-member · (all grades)', 331.0, 'GBP'], ['Member · Consultant or equivalent SAS grades', 270.0, 'GBP'], ['Member · Resident doctor or equivalent SAS grades', 230.0, 'GBP']]
- 4068 [ACEP] ACEP Accelerate Reimbursement Conference (2027-01-25): keep_flag 10 price(s) not proven on their page
  stored [['Reimbursement & Coding · ACEP Member', 1670.0, 'USD'], ['Reimbursement & Coding · ACEP Member Same Institution', 1520.0, 'USD'], ['Reimbursement & Coding · ACEP Member Resident', 1170.0, 'USD'], ['Reimbursement & Coding · Non-Member Physician', 2020.0, 'USD'], ['Reimbursement & Coding · Non-Member Physician Same Institution', 1980.0, 'USD'], ['Reimbursement & Coding · Non-Member Resident/Nurse/NP/PA', 1670.0, 'USD'], ['Reimbursement & Coding · Billing/Coding/Consultant', 1855.0, 'USD'], ['Reimbursement & Coding · Additional Billing/Coding/Consultant', 1665.0, 'USD'], ['Reimbursement & Coding · Nurse/Nurse Practitioner', 1670.0, 'USD'], ['Reimbursement & Coding · Physician Assistant', 1670.0, 'USD'], ['Coding Course ONLY · ACEP Member', 900.0, 'USD'], ['Coding Course ONLY · ACEP Member Same Institution', 790.0, 'USD'], ['Coding Course ONLY · ACEP Member Resident', 650.0, 'USD'], ['Coding Course ONLY · Non-Member Physician', 1095.0, 'USD'], ['Coding Course ONLY · Non-Member Physician Same Institution', 995.0, 'USD'], ['Coding Course ONLY · Non-Member Resident/Nurse/NP/PA', 900.0, 'USD'], ['Coding Course ONLY · Billing/Coding/Consultant', 985.0, 'USD'], ['Coding Course ONLY · Additional Billing/Coding/Consultant', 885.0, 'USD'], ['Coding Course ONLY · Nurse/Nurse Practitioner', 900.0, 'USD'], ['Coding Course ONLY · Physician Assistant', 900.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member', 770.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member Same Institution', 730.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member Resident', 520.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Physician', 925.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Physician Same Institution', 885.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Resident/Nurse/NP/PA', 770.0, 'USD'], ['Reimbursement Course ONLY · Billing/Coding/Consultant', 870.0, 'USD'], ['Reimbursement Course ONLY · Additional Billing/Coding/Consultant', 780.0, 'USD'], ['Reimbursement Course ONLY · Nurse/Nurse Practitioner', 770.0, 'USD'], ['Reimbursement Course ONLY · Physician Assistant', 770.0, 'USD']]
- 2959 [Interface Aesthetics] Skin Boosters Course (2026-12-19): keep_flag haiku says the list may be incomplete
  stored [['Course fee · From', 949.0, 'GBP']]
- 4627 [Vascular Society] Series 2 - VS Monthly Webinar 4 - Workforce (2026-12-21): keep_flag 1 price(s) not proven on their page
  stored []
- 3711 [BAUS] Innovations Webinar (2027-01-01): keep_flag 1 price(s) not proven on their page
  stored []
- 1675 [RCGP] Mindfulness for Life Course - 8 weeks (2027-01-04): would_replace 
  stored [['Member', 60.0, 'GBP'], ['Non-Member', 100.0, 'GBP']]
  haiku  [['Mindfulness for Life Course · RCGP Members · course price', 60.0, 'GBP'], ['Mindfulness for Life Course · Non Members · course price', 100.0, 'GBP'], ['Mindfulness for Life Course · usual price · full rate', 160.0, 'GBP']]
- 3199 [BOA] Ortho Update 2027 (2027-01-09): keep_flag haiku says the list may be incomplete
  stored [['Registration · BOA members', 200.0, 'GBP'], ['Registration · non-BOA members', 300.0, 'GBP']]
- 2957 [Interface Aesthetics] Foundation Botox and Fillers Course for Healthcare Professionals (2027-01-09): keep_flag haiku says the list may be incomplete
  stored []
- 2958 [Interface Aesthetics] Advanced Toxin & Cannula Skills Course (2027-01-10): keep_flag haiku says the list may be incomplete
  stored [['Course fee · From', 1150.0, 'GBP']]
- 1418 [RCPSG] Care of the Critically Ill Surgical Patient (CCrISP) (2027-01-11): keep_flag haiku says the list may be incomplete
  stored [['Member', 610.0, 'GBP'], ['Non-member', 690.0, 'GBP']]
- 3347 [BAUS] Urogynaecology, Urology, Urodynamics & Colorectal Procedures (2027-01-12): keep_flag haiku says the list may be incomplete
  stored [['One day', 200.0, 'GBP'], ['Two Days', 250.0, 'GBP'], ['Three Days', 350.0, 'GBP']]
- 3714 [SAM] Patient Focused Photography course, multiple dates/locations (2027-01-13): keep_flag haiku says the list may be incomplete
  stored []
- 4272 [RCOG] Ultrasound for the Diagnosis of Endometriosis (2027-01-13): keep_flag haiku says the list may be incomplete
  stored [['Medical student', 50.0, 'GBP']]
- 1346 [RCPSG] MRCS Part B Preparation Course (2027-01-14): keep_flag haiku says the list may be incomplete
  stored [['Member', 499.0, 'GBP'], ['Non-member', 550.0, 'GBP']]
- 4312 [BSH] Haematological Malignancy Diagnostic Service (HMDS) Course (6) (2027-01-07): keep_flag haiku says the list may be incomplete
  stored []
- 3660 [ESICM] 9th Digital Critical Care Datathon (2027-01-08): keep_flag 1 price(s) not proven on their page
  stored []
- 1793 [RCPCH] Grand Round webinars 2026-27 (2027-01-08): would_save 
  stored []
  haiku  [['Free webinar series registration · all attendees · register at any time for the 2026-27 series', 0.0, 'GBP']]
- 4237 [BCIS] BCIS Education Forum — CORONARY SINUS REDUCERS & MANAGEMENT OF REFRACTORY ANGINA (2027-01-12): keep_flag haiku says the list may be incomplete
  stored []
- 2254 [EANM] 6th Caribbean Biomedical Research Days CBRD-2027 (2027-01-13): keep_flag 7 price(s) not proven on their page
  stored []
- 3957 [BIA] ESCV ENNGS Workshop Clinical Genomics and Metagenomics in Transplantation (2027-01-14): keep_flag 3 price(s) not proven on their page
  stored []
