# Haiku pricing dry run 2026-12-20 (nothing saved)

Candidates: 586 ({'failing': 34, 'copied': 51, 'problem': 501}); read 586; cost $11.98; stopped: regate of reports/haiku_pricing/2026-12-19_wide/results.jsonl (no new Haiku calls; cost = the original run's)

| decision | events | meaning |
|---|---|---|
| nothing | 182 | Haiku found no price: stored prices stay (never deleted) |
| keep_flag | 180 | stored prices stay; the event is flagged for a person |
| same | 114 | Haiku's proven prices equal the stored amounts: nothing to change |
| would_save | 51 | new prices on an event with none stored |
| would_replace | 37 | a different, fuller proven set replaces the stored prices |
| would_remove | 22 | Haiku found no ticket price and none of the stored amounts is on the event's own page: the stored (copied / wrong) prices would be taken off (kept in quarantine, restorable) |

| first reason | keep_flag | nothing | same | would_remove | would_replace | would_save |
|---|---|---|---|---|---|---|
| failing | 12 | 7 | 6 | 7 | 2 | 0 |
| copied | 8 | 4 | 32 | 7 | 0 | 0 |
| problem | 160 | 171 | 76 | 8 | 35 | 51 |

Average cost per event: {'browse': 0.02045}; projected for all 586 candidates: $11.98

- 3717 [RCGP] Yorkshire IMG Social Dinner (2027-01-15): keep_flag 1 price(s) not proven on their page
  stored [['Member', 0.0, 'GBP'], ['Non-Member', 25.0, 'GBP']]
- 3200 [BOA] INTENSIVE COURSE IN BASIC SCIENCE IN ORTHOPAEDICS (2027-01-17): keep_flag haiku says the list may be incomplete
  stored [['BOA Future Leaders Programme window.dataLayer = window.dataLayer || []; function gtag() { dataLayer.push(arguments); } gtag("consent", "default", { ad_personalization: "denied", ad_storage: "denied", ', 3450.0, 'GBP']]
- 1699 [RCR] FRCR Part 1 (Radiology) Physics Exam Preparation Course (January 2027) (2027-01-19): would_replace 
  stored [['RCR members-', 235.0, 'GBP'], ['RCR LMIC members-', 60.0, 'GBP'], ['Non-members -', 295.0, 'GBP'], ['Registration fees\nRCR members', 235.0, 'GBP'], ['RCR LMIC members', 60.0, 'GBP'], ['Non-members', 295.0, 'GBP']]
  haiku  [['Registration fees · RCR members', 235.0, 'GBP'], ['Registration fees · RCR LMIC members', 60.0, 'GBP'], ['Registration fees · Non-members', 295.0, 'GBP']]
- 4037 [ACEP] 2027 Oncologic Emergency Medicine Conference (2027-02-05): keep_flag 11 price(s) not proven on their page
  stored [['Price', 500.0, 'USD']]
- 3202 [BOA] Trauma and orthopaedics ST3 interview course (2027-02-05): would_remove haiku: none_published: Neither the BOA event page (https://www.boa.ac.uk/learning-and-events/ems-event-calendar/trauma-and-orthopaedics-st3-interview.html) nor the linked event website (https://oruk.org/upcoming-events/trau; none of the 1 stored amount(s) is on the event's own page or the 3 fee / booking page(s) it links to
  stored [['BOA Future Leaders Programme window.dataLayer = window.dataLayer || []; function gtag() { dataLayer.push(arguments); } gtag("consent", "default", { ad_personalization: "denied", ad_storage: "denied", ', 3450.0, 'GBP']]
- 4219 [BASL] International Hepatology Ultrasound Course - Royal Free Hospital (2027-02-11): keep_flag fewer different amounts than stored
  stored [['Day Registration', 95.0, 'GBP'], ['One Day Registration', 75.0, 'GBP'], ['One Day Registration', 135.0, 'GBP'], ['Non- members', 70.0, 'GBP']]
- 3070 [RCGP] Online | Scottish practice staff - Mental health first aid (2027-02-11): keep_flag 1 price(s) not proven on their page
  stored [['Standard', 40.0, 'GBP']]
- 3384 [BASL] BLTG Webinar - Psychological support for patients and carers (2027-02-24): would_remove haiku: none_published: The event entry at https://www.basl.org.uk/index.cfm/events/list/cid/16/eid/999#eventContent805 gives the time, speakers and a Zoom registration link but no fee, and the Zoom registration page (https:; none of the 4 stored amount(s) is on the event's own page or the 5 fee / booking page(s) it links to
  stored [['Day Registration', 95.0, 'GBP'], ['One Day Registration', 75.0, 'GBP'], ['One Day Registration', 135.0, 'GBP'], ['Non- members', 70.0, 'GBP']]
- 3522 [BASL] HCC-UK Annual Meeting (2027-03-11): would_remove haiku: none_published: Both the BASL event listing (https://www.basl.org.uk/index.cfm/events/list/cid/16/eid/999#eventContent819) and the HCC-UK page (https://www.basl.org.uk/index.cfm/content/page/cid/34) say only that the; none of the 4 stored amount(s) is on the event's own page or the 5 fee / booking page(s) it links to
  stored [['Day Registration', 95.0, 'GBP'], ['One Day Registration', 75.0, 'GBP'], ['One Day Registration', 135.0, 'GBP'], ['Non- members', 70.0, 'GBP']]
- 3020 [ViVE] ViVE 2027 (2027-03-14): keep_flag 6 price(s) not proven on their page
  stored [['General Attendees · Healthcare Clinicians · Early rate', 1395.0, 'USD'], ['General Attendees · Healthcare Clinicians · Standard rate', 1595.0, 'USD'], ['General Attendees · Solution Providers & Vendors · Early rate', 1995.0, 'USD'], ['General Attendees · Solution Providers & Vendors · Standard rate', 2995.0, 'USD'], ['General Attendees · Healthcare Provider, Payer & Pharma Executives · Early rate', 1395.0, 'USD'], ['General Attendees · Healthcare Provider, Payer & Pharma Executives · Standard rate', 2395.0, 'USD'], ['Provider & Payer Connect · PROVIDER & PAYER CONNECT · Early rate', 0.0, 'USD'], ['Provider & Payer Connect · PROVIDER & PAYER CONNECT · Standard rate', 2395.0, 'USD'], ['Investors · Investors · Early rate', 1395.0, 'USD'], ['Investors · Investors · Standard rate', 2395.0, 'USD'], ['Startups · Startups · Early rate', 1395.0, 'USD'], ['Startups · Startups · Standard rate', 1595.0, 'USD'], ['Government & Non-Profit · Government · Standard rate', 995.0, 'USD'], ['Government & Non-Profit · NON-PROFIT · Early rate', 1395.0, 'USD'], ['Government & Non-Profit · NON-PROFIT · Standard rate', 1595.0, 'USD'], ['Media & Influencers · MEDIA · Early rate', 0.0, 'USD'], ['Media & Influencers · MEDIA · Standard rate', 2395.0, 'USD'], ['Media & Influencers · Influencers · Early rate', 0.0, 'USD'], ['Media & Influencers · Influencers · Standard rate', 2395.0, 'USD']]
- 3204 [BOA] Hand & Wrist Fracture Fixation (2027-03-17): would_replace 
  stored [['BOA Future Leaders Programme window.dataLayer = window.dataLayer || []; function gtag() { dataLayer.push(arguments); } gtag("consent", "default", { ad_personalization: "denied", ad_storage: "denied",', 3450.0, 'GBP']]
  haiku  [['2-day Hand Fracture Fixation Course · consultant/trainee (no category shown) · rate period not shown', 580.0, 'GBP'], ['3-day Hand & Wrist Fixation course COMBINED · rate period not shown', 740.0, 'GBP']]
- 3074 [RCGP] Online | Scottish practice staff - Emotional patient situations and complaint handling (2027-03-23): keep_flag 1 price(s) not proven on their page
  stored [['Standard', 40.0, 'GBP']]
- 3323 [Vascular Society] Charing Cross International Symposium (2027-04-06): keep_flag 21 price(s) not proven on their page
  stored [['Registration Rates · In Person Senior – 3 Day · Early Bird', 895.0, 'GBP'], ['Registration Rates · In Person Senior – 3 Day · Standard', 995.0, 'GBP'], ['Registration Rates · In Person Senior – 3 Day · Onsite', 1095.0, 'GBP'], ['Registration Rates · In Person Senior – 1 Day · Early Bird', 450.0, 'GBP'], ['Registration Rates · In Person Senior – 1 Day · Standard', 500.0, 'GBP'], ['Registration Rates · In Person Senior – 1 Day · Onsite', 550.0, 'GBP'], ['Registration Rates · In Person Junior – 3 Day · Early Bird', 415.0, 'GBP'], ['Registration Rates · In Person Junior – 3 Day · Standard', 470.0, 'GBP'], ['Registration Rates · In Person Junior – 3 Day · Onsite', 520.0, 'GBP'], ['Registration Rates · In Person Junior – 1 Day · Early Bird', 210.0, 'GBP'], ['Registration Rates · In Person Junior – 1 Day · Standard', 240.0, 'GBP'], ['Registration Rates · In Person Junior – 1 Day · Onsite', 265.0, 'GBP'], ['Registration Rates · In Person Nurse/Technologist – 3 Day · Early Bird', 175.0, 'GBP'], ['Registration Rates · In Person Nurse/Technologist – 3 Day · Standard', 205.0, 'GBP'], ['Registration Rates · In Person Nurse/Technologist – 3 Day · Onsite', 225.0, 'GBP'], ['Registration Rates · In Person Nurse/Technologist – 1 Day · Early Bird', 95.0, 'GBP'], ['Registration Rates · In Person Nurse/Technologist – 1 Day · Standard', 115.0, 'GBP'], ['Registration Rates · In Person Nurse/Technologist – 1 Day · Onsite', 125.0, 'GBP'], ['Registration Rates · On Demand Senior · Early Bird', 725.0, 'GBP'], ['Registration Rates · On Demand Senior · Standard', 835.0, 'GBP'], ['Registration Rates · On Demand Senior · Onsite', 950.0, 'GBP'], ['Registration Rates · On Demand Junior · Early Bird', 310.0, 'GBP'], ['Registration Rates · On Demand Junior · Standard', 360.0, 'GBP'], ['Registration Rates · On Demand Junior · Onsite', 415.0, 'GBP'], ['Registration Rates · On Demand Nurse/Technologist · Early Bird', 100.0, 'GBP'], ['Registration Rates · On Demand Nurse/Technologist · Standard', 125.0, 'GBP'], ['Registration Rates · On Demand Nurse/Technologist · Onsite', 135.0, 'GBP']]
- 3148 [ACC] ACC Scientific Session 2027 (2027-04-10): keep_flag 7 price(s) not proven on their page
  stored [['ACC.27-WCC@Home (Virtual) · ACC Fellow in Training Member', 399.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · ACC Resident Member', 349.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · ACC Student Member', 349.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · Nonmember Physician', 749.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · Nonmember Cardiovascular Team', 449.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · Nonmember Cardiovascular Administrator', 449.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · Nonmember Fellow in Training', 499.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · Nonmember Resident', 449.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · Nonmember Student', 449.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · Industry/Other', 799.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · Low Income Countries', 299.0, 'USD'], ['ACC.27-WCC Expo Only (In-Person) · ACC Member', 799.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Physician Member · Early Bird Until Dec. 2', 1399.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Physician Member · Advance Until Feb. 24', 1549.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Physician Member · Regular Until Apr. 12', 1649.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Cardiovascular Team Member · Early Bird Until Dec. 2', 849.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Cardiovascular Team Member · Advance Until Feb. 24', 899.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Cardiovascular Team Member · Regular Until Apr. 12', 949.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Cardiovascular Administrator Member · Early Bird Until Dec. 2', 849.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Cardiovascular Administrator Member · Advance Until Feb. 24', 899.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Cardiovascular Administrator Member · Regular Until Apr. 12', 949.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Fellow in Training Member · Early Bird Until Dec. 2', 899.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Fellow in Training Member · Advance Until Feb. 24', 949.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Fellow in Training Member · Regular Until Apr. 12', 999.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Resident Member · Early Bird Until Dec. 2', 799.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Resident Member · Advance Until Feb. 24', 849.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Resident Member · Regular Until Apr. 12', 899.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Student Member · Early Bird Until Dec. 2', 799.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Student Member · Advance Until Feb. 24', 849.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · ACC Student Member · Regular Until Apr. 12', 899.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Physician · Early Bird Until Dec. 2', 1899.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Physician · Advance Until Feb. 24', 2199.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Physician · Regular Until Apr. 12', 2399.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Cardiovascular Team · Early Bird Until Dec. 2', 1099.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Cardiovascular Team · Advance Until Feb. 24', 1199.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Cardiovascular Team · Regular Until Apr. 12', 1299.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Cardiovascular Administrator · Early Bird Until Dec. 2', 1099.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Cardiovascular Administrator · Advance Until Feb. 24', 1199.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Cardiovascular Administrator · Regular Until Apr. 12', 1299.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Fellow in Training · Early Bird Until Dec. 2', 1099.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Fellow in Training · Advance Until Feb. 24', 1199.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Fellow in Training · Regular Until Apr. 12', 1299.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Resident · Early Bird Until Dec. 2', 1099.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Resident · Advance Until Feb. 24', 1199.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Resident · Regular Until Apr. 12', 1299.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Student · Early Bird Until Dec. 2', 1099.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Student · Advance Until Feb. 24', 1199.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Nonmember Student · Regular Until Apr. 12', 1299.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Industry/Other · Early Bird Until Dec. 2', 1999.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Industry/Other · Advance Until Feb. 24', 2249.0, 'USD'], ['ACC.27-WCC PLUS (In-Person) · Industry/Other · Regular Until Apr. 12', 2499.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Physician Member · Early Bird Until Dec. 2', 999.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Physician Member · Advance Until Feb. 24', 1149.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Physician Member · Regular Until Apr. 12', 1249.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Cardiovascular Team Member · Early Bird Until Dec. 2', 449.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Cardiovascular Team Member · Advance Until Feb. 24', 499.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Cardiovascular Team Member · Regular Until Apr. 12', 549.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Cardiovascular Administrator Member · Early Bird Until Dec. 2', 449.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Cardiovascular Administrator Member · Advance Until Feb. 24', 499.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Cardiovascular Administrator Member · Regular Until Apr. 12', 549.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Fellow in Training Member · Early Bird Until Dec. 2', 499.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Fellow in Training Member · Advance Until Feb. 24', 549.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Fellow in Training Member · Regular Until Apr. 12', 599.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Resident Member · Early Bird Until Dec. 2', 399.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Resident Member · Advance Until Feb. 24', 449.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Resident Member · Regular Until Apr. 12', 499.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Student Member · Early Bird Until Dec. 2', 399.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Student Member · Advance Until Feb. 24', 449.0, 'USD'], ['ACC.27-WCC (In-Person) · ACC Student Member · Regular Until Apr. 12', 499.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Physician · Early Bird Until Dec. 2', 1499.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Physician · Advance Until Feb. 24', 1799.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Physician · Regular Until Apr. 12', 1999.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Cardiovascular Team · Early Bird Until Dec. 2', 699.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Cardiovascular Team · Advance Until Feb. 24', 799.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Cardiovascular Team · Regular Until Apr. 12', 899.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Cardiovascular Administrator · Early Bird Until Dec. 2', 699.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Cardiovascular Administrator · Advance Until Feb. 24', 799.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Cardiovascular Administrator · Regular Until Apr. 12', 899.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Fellow in Training · Early Bird Until Dec. 2', 699.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Fellow in Training · Advance Until Feb. 24', 799.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Fellow in Training · Regular Until Apr. 12', 899.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Resident · Early Bird Until Dec. 2', 699.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Resident · Advance Until Feb. 24', 799.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Resident · Regular Until Apr. 12', 899.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Student · Early Bird Until Dec. 2', 699.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Student · Advance Until Feb. 24', 799.0, 'USD'], ['ACC.27-WCC (In-Person) · Nonmember Student · Regular Until Apr. 12', 899.0, 'USD'], ['ACC.27-WCC (In-Person) · Industry/Other · Early Bird Until Dec. 2', 1599.0, 'USD'], ['ACC.27-WCC (In-Person) · Industry/Other · Advance Until Feb. 24', 1849.0, 'USD'], ['ACC.27-WCC (In-Person) · Industry/Other · Regular Until Apr. 12', 2099.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · ACC Physician Member', 649.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · ACC Cardiovascular Team Member', 349.0, 'USD'], ['ACC.27-WCC@Home (Virtual) · ACC Cardiovascular Administrator Member', 349.0, 'USD'], ['ACC.27-WCC Expo Only (In-Person) · Nonmember', 999.0, 'USD']]
- 3386 [BASL] BASL X-tra Online Conference (2027-04-27): would_remove haiku: none_published: The BASL events page for this conference (27–29 April 2027) is a 'Save the Date' listing that says 'Further information will be added when available' and shows no ticket prices; the only fees found we; none of the 4 stored amount(s) is on the event's own page or the 5 fee / booking page(s) it links to
  stored [['Day Registration', 95.0, 'GBP'], ['One Day Registration', 75.0, 'GBP'], ['One Day Registration', 135.0, 'GBP'], ['Non- members', 70.0, 'GBP']]
- 3496 [AASLD] Senescence in Chronic Liver Disease: Cause and Consequences (2027-05-15): would_remove haiku: none_published: The event page at https://www.aasld.org/senescence-chronic-liver-diseases-cause-or-consequence gives dates, location and a registration note but no fees. It says AASLD ticketed programming is register; none of the 4 stored amount(s) is on the event's own page or the 8 fee / booking page(s) it links to
  stored [['Courses Cost Member', 370.0, 'USD'], ['Non-Member', 570.0, 'USD'], ['Associate', 210.0, 'USD'], ['Student', 120.0, 'USD']]
- 2898 [RCOG] National Trainees Conference (2027-06-21): would_remove haiku: none_published: The event page at https://rcog.eventsair.com/ntc2027/ and its overview sub-page both say "Registration coming soon" and that bookings are not yet available, so no ticket prices are published.; none of the 8 stored amount(s) is on the event's own page or the 2 fee / booking page(s) it links to
  stored [['Early bird · Full Event · Standard', 359.0, 'GBP'], ['Early bird · Full Event · Medical Student', 180.0, 'GBP'], ['Early bird · One Day · Thursday 18 June', 252.0, 'GBP'], ['Early bird · One Day · Friday 19 June', 252.0, 'GBP'], ['Standard · Full Event · Standard', 395.0, 'GBP'], ['Standard · Full Event · Medical Student', 200.0, 'GBP'], ['Standard · One Day · Thursday 18 June', 277.0, 'GBP'], ['Standard · One Day · Friday 19 June', 277.0, 'GBP']]
- 2740 [EASL] EASL Bootcamp: bridging the gap between science & medicine in hepatology (2027-09-16): would_remove haiku: none_published: The event page (https://easl.eu/event/easl-bootcamp/) has a 'Register now' button but no fees or ticket prices, and the linked programme PDF (https://easl.eu/wp-content/uploads/2026/11/EASL-Bootcamp-P; none of the 8 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Onsite fees · Delegate – EASL Member', 715.0, 'EUR'], ['Onsite fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member', 220.0, 'EUR'], ['Onsite fees · Delegate, from low-income economies* – EASL Member', 100.0, 'EUR'], ['Onsite fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member', 100.0, 'EUR'], ['Online fees · Delegate – EASL Member', 715.0, 'EUR'], ['Online fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member', 220.0, 'EUR'], ['Online fees · Delegate, from low-income economies* – EASL Member', 100.0, 'EUR'], ['Online fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member', 100.0, 'EUR']]
- 2741 [EASL] 10th European Club for Liver Cell Biology Meeting (2027-09-22): keep_flag haiku says the list may be incomplete
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 3054 [ACEP] Ultrasound Guided Nerve Block (2027-11-05): keep_flag 5 price(s) not proven on their page
  stored [['Course Agenda Registration Fees', 999.0, 'USD'], ['Ohio ACEP Members', 1175.0, 'USD'], ['ACEP Members', 1325.0, 'USD'], ['Non-Members', 1050.0, 'USD'], ['Course Agenda Registration Fees', 695.0, 'USD'], ['Ohio ACEP Members', 795.0, 'USD'], ['ACEP Members', 850.0, 'USD'], ['Non-Members', 750.0, 'USD']]
- 1455 [RCPSG] MRCS PART B OSCE Exam Preparation (None): keep_flag 1 price(s) not proven on their page
  stored [['Standard', 80.0, 'GBP']]
- 4199 [ACEP] The Nuts and Bolts of Physician Reimbursement (2027-01-05): keep_flag 1 price(s) not proven on their page
  stored [['Reimbursement & Coding · ACEP Member', 1670.0, 'USD'], ['Reimbursement & Coding · ACEP Member Same Institution', 1520.0, 'USD'], ['Reimbursement & Coding · ACEP Member Resident', 1170.0, 'USD'], ['Reimbursement & Coding · Non-Member Physician', 2020.0, 'USD'], ['Reimbursement & Coding · Non-Member Physician Same Institution', 1980.0, 'USD'], ['Reimbursement & Coding · Non-Member Resident/Nurse/NP/PA', 1670.0, 'USD'], ['Reimbursement & Coding · Billing/Coding/Consultant', 1855.0, 'USD'], ['Reimbursement & Coding · Additional Billing/Coding/Consultant', 1665.0, 'USD'], ['Reimbursement & Coding · Nurse/Nurse Practitioner', 1670.0, 'USD'], ['Reimbursement & Coding · Physician Assistant', 1670.0, 'USD'], ['Coding Course ONLY · ACEP Member', 900.0, 'USD'], ['Coding Course ONLY · ACEP Member Same Institution', 790.0, 'USD'], ['Coding Course ONLY · ACEP Member Resident', 650.0, 'USD'], ['Coding Course ONLY · Non-Member Physician', 1095.0, 'USD'], ['Coding Course ONLY · Non-Member Physician Same Institution', 995.0, 'USD'], ['Coding Course ONLY · Non-Member Resident/Nurse/NP/PA', 900.0, 'USD'], ['Coding Course ONLY · Billing/Coding/Consultant', 985.0, 'USD'], ['Coding Course ONLY · Additional Billing/Coding/Consultant', 885.0, 'USD'], ['Coding Course ONLY · Nurse/Nurse Practitioner', 900.0, 'USD'], ['Coding Course ONLY · Physician Assistant', 900.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member', 770.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member Same Institution', 730.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member Resident', 520.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Physician', 925.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Physician Same Institution', 885.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Resident/Nurse/NP/PA', 770.0, 'USD'], ['Reimbursement Course ONLY · Billing/Coding/Consultant', 870.0, 'USD'], ['Reimbursement Course ONLY · Additional Billing/Coding/Consultant', 780.0, 'USD'], ['Reimbursement Course ONLY · Nurse/Nurse Practitioner', 770.0, 'USD'], ['Reimbursement Course ONLY · Physician Assistant', 770.0, 'USD']]
- 2735 [EASL] EASL Liver Cancer Summit 2027 (2027-01-14): keep_flag 48 price(s) not proven on their page
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 4069 [ACEP] ACEP Accelerate Coding Conference (2027-01-27): keep_flag fewer different amounts than stored
  stored [['Coding Course ONLY · Additional Billing/Coding/Consultant', 885.0, 'USD'], ['Coding Course ONLY · Nurse/Nurse Practitioner', 900.0, 'USD'], ['Coding Course ONLY · Physician Assistant', 900.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member', 770.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member Same Institution', 730.0, 'USD'], ['Reimbursement Course ONLY · ACEP Member Resident', 520.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Physician', 925.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Physician Same Institution', 885.0, 'USD'], ['Reimbursement Course ONLY · Non-Member Resident/Nurse/NP/PA', 770.0, 'USD'], ['Reimbursement Course ONLY · Billing/Coding/Consultant', 870.0, 'USD'], ['Reimbursement Course ONLY · Additional Billing/Coding/Consultant', 780.0, 'USD'], ['Reimbursement Course ONLY · Nurse/Nurse Practitioner', 770.0, 'USD'], ['Reimbursement Course ONLY · Physician Assistant', 770.0, 'USD'], ['Reimbursement & Coding · ACEP Member', 1670.0, 'USD'], ['Reimbursement & Coding · ACEP Member Same Institution', 1520.0, 'USD'], ['Reimbursement & Coding · ACEP Member Resident', 1170.0, 'USD'], ['Reimbursement & Coding · Non-Member Physician', 2020.0, 'USD'], ['Reimbursement & Coding · Non-Member Physician Same Institution', 1980.0, 'USD'], ['Reimbursement & Coding · Non-Member Resident/Nurse/NP/PA', 1670.0, 'USD'], ['Reimbursement & Coding · Billing/Coding/Consultant', 1855.0, 'USD'], ['Reimbursement & Coding · Additional Billing/Coding/Consultant', 1665.0, 'USD'], ['Reimbursement & Coding · Nurse/Nurse Practitioner', 1670.0, 'USD'], ['Reimbursement & Coding · Physician Assistant', 1670.0, 'USD'], ['Coding Course ONLY · ACEP Member', 900.0, 'USD'], ['Coding Course ONLY · ACEP Member Same Institution', 790.0, 'USD'], ['Coding Course ONLY · ACEP Member Resident', 650.0, 'USD'], ['Coding Course ONLY · Non-Member Physician', 1095.0, 'USD'], ['Coding Course ONLY · Non-Member Physician Same Institution', 995.0, 'USD'], ['Coding Course ONLY · Non-Member Resident/Nurse/NP/PA', 900.0, 'USD'], ['Coding Course ONLY · Billing/Coding/Consultant', 985.0, 'USD']]
- 2736 [EASL] EASL Steatotic Liver Disease Summit 2027 (2027-02-10): keep_flag 48 price(s) not proven on their page
  stored [['Onsite fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Online fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Online fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR']]
- 2971 [RCPSG] Diagnostics Conference: From Clues to Conclusions (2027-02-12): keep_flag 2 price(s) not proven on their page
  stored [['Member', 115.0, 'GBP'], ['Non-member', 220.0, 'GBP'], ['Trainee', 130.0, 'GBP'], ['AHP', 140.0, 'GBP']]
- 3086 [RCPSG] Frailty Conference (2027-03-11): keep_flag 4 price(s) not proven on their page
  stored [['Member', 115.0, 'GBP'], ['Non-member', 220.0, 'GBP'], ['Trainee', 130.0, 'GBP'], ['AHP', 140.0, 'GBP']]
- 3518 [RCPSG] Respiratory Conference (2027-03-12): keep_flag 2 price(s) not proven on their page
  stored [['Member', 115.0, 'GBP'], ['Non-member', 220.0, 'GBP'], ['Trainee', 130.0, 'GBP'], ['AHP', 140.0, 'GBP']]
- 2737 [EASL] Infections in advanced chronic liver diseases (2027-05-28): would_remove haiku: none_published: The event page at https://easl.eu/event/infections-in-advanced-chronic-liver-diseases/ (Zagreb, 28–29 May 2027) shows no registration fees, only a 'Register now' button with no price table, and the li; none of the 24 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 2738 [EASL] EASL Congress 2027 (2027-06-16): keep_flag 53 price(s) not proven on their page
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 2739 [EASL] Challenges in the treatment of hepatocelular carcinoma (2027-06-25): would_remove haiku: none_published: The event page (https://easl.eu/event/challenges-in-the-treatment-of-hepatocelular-carcinoma/) and its linked Madrid programme PDF show no fees, only an application period (29 Jul to 5 Oct 2026) and a; none of the 24 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 2742 [EASL] Portal Hypertension (2027-09-23): would_remove haiku: none_published: The EASL event page for Portal Hypertension (23-24 September 2027, Vienna) lists key dates, a programme PDF and a 'Register now' button but no fees, and the same page at the /portal-hypertension-2027/; none of the 24 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 2743 [EASL] EASL Viral HOPE Conference 2027 (2027-12-02): would_remove haiku: none_published: The event page https://easl.eu/event/viral-hope-conference-2027/ says registration details 'will be published closer to the event' and shows no fees; the only EASL fee tables I found belong to the sep; none of the 24 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 2744 [EASL] EASL – AASLD Masterclass 2027 (2027-12-10): would_remove haiku: none_published: The event page https://easl.eu/event/easl-aasld-masterclass-2027/ shows only "More information coming soon" with no registration fees, and the EASL masterclass pages I could reach show no 2027 Marseil; none of the 24 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 2745 [EASL] EASL Congress 2028 (2028-05-03): would_remove haiku: none_published: The official EASL event page (https://easl.eu/event/easl-congress-2028/) gives only dates (3 - 6 May, 2028) and location TBC, and says "More information to come"; no registration prices are published ; none of the 24 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 2746 [EASL] EASL Congress 2029 (2029-05-30): would_remove haiku: none_published: The event page https://easl.eu/event/easl-congress-2029/ says "More information to come" and shows Location TBC with no fees, so no 2029 prices are published; the fee pages found in search belong to o; none of the 24 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Onsite Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Onsite Fees · Delegate – EASL Member · Live fees', 715.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Live fees', 220.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Delegate, from low-income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Onsite Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Live fees', 100.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Early fees', 407.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Standard fees', 605.0, 'EUR'], ['Online Fees · Delegate – EASL Member · Late fees', 715.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Early fees', 110.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Standard fees', 187.0, 'EUR'], ['Online Fees · Trainees & Postdocs, Nurses, Allied Health Professionals, Patients – EASL Member · Late fees', 220.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Delegate, from low-income economies* – EASL Member · Late fees', 100.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Early fees', 50.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Standard fees', 75.0, 'EUR'], ['Online Fees · Trainees & Postdocs, from low-income and lower-middle income economies* – EASL Member · Late fees', 100.0, 'EUR']]
- 2959 [Interface Aesthetics] Skin Boosters Course (2026-12-19): keep_flag 15 price(s) not proven on their page
  stored [['Course fee · From', 949.0, 'GBP']]
- 4627 [Vascular Society] Series 2 - VS Monthly Webinar 4 - Workforce (2026-12-21): keep_flag 1 price(s) not proven on their page
  stored []
- 3711 [BAUS] Innovations Webinar (2027-01-01): keep_flag 1 price(s) not proven on their page
  stored []
- 2957 [Interface Aesthetics] Foundation Botox and Fillers Course for Healthcare Professionals (2027-01-09): keep_flag 2 price(s) not proven on their page
  stored []
- 2958 [Interface Aesthetics] Advanced Toxin & Cannula Skills Course (2027-01-10): keep_flag 2 price(s) not proven on their page
  stored [['Course fee · From', 1150.0, 'GBP']]
- 4336 [RCR] BSCI Session 8 - Congenital heart disease (2027-01-11): would_replace 
  stored [['Standard', 0.0, 'GBP']]
  haiku  [['Webinar · member · free attendance', 0.0, 'GBP'], ['Webinar · non-member · free attendance', 0.0, 'GBP']]
- 3487 [RCGP] Beyond the Front Door: Exploring the Home of the RCGP (2027-01-12): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Cost · Members · standard (no rate period shown)', 0.0, 'GBP']]
- 1641 [RCGP] Thames Valley Faculty - Taking time out from UK General Practice to work abroad: what you need to know (2027-01-12): keep_flag 2 price(s) not proven on their page
  stored [['Non-Member', 10.0, 'GBP']]
- 2890 [RCGP] Cognitive decline and dementia | Essentials Webinar Series (2027-01-12): would_replace 
  stored [['Member', 15.0, 'GBP'], ['Non-Member', 20.0, 'GBP']]
  haiku  [['Webinar · GP Registrar · rate not dated', 10.0, 'GBP'], ['Webinar · Member · rate not dated', 15.0, 'GBP'], ['Webinar · Non-member · rate not dated', 20.0, 'GBP']]
- 2135 [RCOG] RCOG Basic Practical Skills Course (2027-01-13): would_remove haiku: none_published: The event page (rcog.eventsair.com, the 9–10 December 2026 URL slug, which lists Wednesday 13 January 2027 as a one-day course) and its Further information and Learning objectives sub-pages show no fe; none of the 1 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['book Course fee', 550.0, 'GBP']]
- 4272 [RCOG] Ultrasound for the Diagnosis of Endometriosis (2027-01-13): would_replace 
  stored [['Medical student', 50.0, 'GBP']]
  haiku  [['Online · Standard rate · Early bird rates (until Wednesday 2 December 2026)', 305.0, 'GBP'], ['Online · RCOG/BSGE Fellow or Member · Early bird rates (until Wednesday 2 December 2026)', 258.0, 'GBP'], ['Online · Trainee rate · Early bird rates (until Wednesday 2 December 2026)', 206.0, 'GBP'], ['Online · Allied Healthcare Professional · Early bird rates (until Wednesday 2 December 2026)', 193.0, 'GBP'], ['Online · Band B and C · Early bird rates (until Wednesday 2 December 2026)', 153.0, 'GBP'], ['Online · Standard rate · Standard rates (from Thursday 3 December 2026)', 339.0, 'GBP'], ['Online · RCOG/BSGE Fellow or Member · Standard rates (from Thursday 3 December 2026)', 287.0, 'GBP'], ['Online · Trainee rate · Standard rates (from Thursday 3 December 2026)', 229.0, 'GBP'], ['Online · Allied Healthcare Professional · Standard rates (from Thursday 3 December 2026)', 215.0, 'GBP'], ['Online · Band B and C · Standard rates (from Thursday 3 December 2026)', 170.0, 'GBP'], ['Online · Medical student · rate period not stated', 50.0, 'GBP']]
- 6032 [RCR] BSTI Session 1 - CXR interpretation (2027-01-13): would_save 
  stored []
  haiku  [['Zoom webinar · members and non-members · standard (free attendance)', 0.0, 'GBP']]
- 1673 [RCGP] Learn and Connect: CPR Update/Refresher, Warrington, 1.30pm (2027-01-14): keep_flag 1 price(s) not proven on their page
  stored [['Non-Member', 40.0, 'GBP']]
- 1949 [RCGP] Learn and Connect: CPR Update/Refresher, Warrington, 11.30am (2027-01-14): keep_flag 1 price(s) not proven on their page
  stored [['Non-Member', 40.0, 'GBP']]
- 1109 [RCGP] Learn and Connect: CPR Update/Refresher, Warrington, 9.30am (2027-01-14): keep_flag haiku says the list may be incomplete
  stored [['Non-Member', 40.0, 'GBP']]
- 4078 [SAM] SONIC FAMUS Course, 14 January 2027, Nottinghamshire (2027-01-14): keep_flag 1 price(s) not proven on their page
  stored [['Cost · Standard', 250.0, 'GBP']]
- 833 [RCGP] Active Bystander Training (2027-01-14): would_replace 
  stored [['Non-Member', 25.0, 'GBP']]
  haiku  [['Online via Zoom · RCGP Member · Price', 0.0, 'GBP'], ['Online via Zoom · Non Member · Price', 25.0, 'GBP']]
- 4195 [RCGP] Chat to GP or ChatGPT? : how do we make the best use of AI? (2027-01-14): would_replace 
  stored [['Non-Member', 25.0, 'GBP']]
  haiku  [['Online webinar · RCGP members · standard', 0.0, 'GBP'], ['Online webinar · non-members · standard', 25.0, 'GBP']]
- 4338 [RCGP] South West Thames 25 Years Members Celebration and Fellowship Dinner (2027-01-15): would_replace 
  stored [['Member', 50.0, 'GBP']]
  haiku  [['Members · members · cost section (no rate period shown)', 0.0, 'GBP'], ['Non-members · non-members · cost section (no rate period shown)', 50.0, 'GBP']]
- 4354 [ACEP] The Art of Medicine Conference - 2027 (2027-01-17): keep_flag 3 price(s) not proven on their page
  stored []
- 2960 [Interface Aesthetics] Advanced Biostimulators Training (2027-01-17): keep_flag 11 price(s) not proven on their page
  stored []
- 3140 [RCGP] Padel and Pizza for Established GPs (2027-01-18): keep_flag 1 price(s) not proven on their page
  stored [['Non-Member', 24.0, 'GBP']]
- 3636 [BAUS] The London Spinal Injuries Centre FRCS (Urol) Preparation Series (2027-01-18): keep_flag 1 price(s) not proven on their page
  stored []
- 5982 [EASL] Preclinical Models of Vascular Liver Diseases (2027-01-18): would_save 
  stored []
  haiku  [['Participation · in person (free)', 0.0, 'EUR'], ['Participation · online (free)', 0.0, 'EUR']]
- 4080 [SAM] FAMUS Course, 18 January 2027, London (2027-01-18): keep_flag 1 price(s) not proven on their page
  stored [['Cost · Standard', 395.0, 'GBP']]
- 2868 [SAM] FAMUS Course, 19 January 2027, Bradford (2027-01-19): keep_flag 1 price(s) not proven on their page
  stored [['Cost · Standard', 300.0, 'GBP']]
- 1358 [RCPSG] Let's Talk Travel Health Webinars (2027-01-19): keep_flag 1 price(s) not proven on their page
  stored []
- 4290 [RCGP] Endometriosis | Essentials Webinar Series (2027-01-19): would_replace 
  stored [['Member', 15.0, 'GBP'], ['Non-Member', 20.0, 'GBP']]
  haiku  [['Webinar · GP Registrar rate', 10.0, 'GBP'], ['Webinar · Member rate', 15.0, 'GBP'], ['Webinar · Non-member rate', 20.0, 'GBP']]
- 6051 [SCCM] Discover the ICU Centers of Excellence Recognition Program (2027-01-20): keep_flag 1 price(s) not proven on their page
  stored []
- 2646 [RCOG] RCOG Basic Practical Skills Course (2027-01-21): keep_flag 1 price(s) not proven on their page
  stored [['book Course fee', 490.0, 'GBP']]
- 3560 [BASL] BASL School of Hepatology (face to face event) Registration now open (2027-01-22): keep_flag 2 price(s) not proven on their page
  stored [['Registration · BASL medically qualified members in training', 0.0, 'GBP'], ['Registration · Non-member', 72.0, 'GBP']]
- 1577 [RCOG] RCOG Basic Practical Skills Course (2027-01-22): would_remove haiku: none_published: The event's 'Fees and how to book' page (rcog.eventsair.com, Course fee section) is empty even when opened in a browser, showing only a contact for booking, so no ticket prices are published there.; none of the 4 stored amount(s) is on the event's own page or the 2 fee / booking page(s) it links to
  stored [['MRCOG Part 3: Upcoming dates and fees · UK and Republic of Ireland', 620.0, 'GBP'], ['MRCOG Part 3: Upcoming dates and fees · Band A', 994.0, 'GBP'], ['MRCOG Part 3: Upcoming dates and fees · Band B', 927.0, 'GBP'], ['MRCOG Part 3: Upcoming dates and fees · Band C', 680.0, 'GBP']]
- 3530 [ACEP] Emergency Medicine and Sports Medicine Conference (2027-01-22): keep_flag 1 price(s) not proven on their page
  stored []
- 4392 [ACEP] ACEP/CORD Teaching Fellowship Phase 1 2027 (2027-01-23): would_save 
  stored []
  haiku  [['Teaching Fellowship Phase 1 · ACEP and CORD Member · Price', 2050.0, 'USD'], ['Teaching Fellowship Phase 1 · ACEP Member · Price', 2350.0, 'USD'], ['Teaching Fellowship Phase 1 · CORD Member · Price', 2350.0, 'USD'], ['Teaching Fellowship Phase 1 · Non-Member · Price', 2585.0, 'USD']]
- 3960 [RCOG] RCOG Assisted Birth Simulation Training (ROBuST) (2027-01-23): keep_flag 1 price(s) not proven on their page
  stored [['RCOG Assisted Birth Simulation Training (ROBuST) | Corniche Hospital { "@context": "http://schema.org", "@type": "WebSite", "url": "https://rcog.eventsair.com/rcog-assisted-birth-simulation-training-r', 215.0, 'GBP'], ['book Course fee', 215.0, 'GBP']]
- 3906 [ACEP] Emergency Procedures One-Day Course 2027 (2027-01-23): keep_flag 1 price(s) not proven on their page
  stored []
- 3907 [ACEP] Emergency Procedures Two-Day Course 2027 (2027-01-23): keep_flag 1 price(s) not proven on their page
  stored []
- 1563 [RCOG] RCOG Assisted Birth Simulation Training (ROBuST) (2027-01-23): keep_flag fewer different amounts than stored
  stored [['MRCOG Part 3: Upcoming dates and fees · UK and Republic of Ireland', 620.0, 'GBP'], ['MRCOG Part 3: Upcoming dates and fees · Band A', 994.0, 'GBP'], ['MRCOG Part 3: Upcoming dates and fees · Band B', 927.0, 'GBP'], ['MRCOG Part 3: Upcoming dates and fees · Band C', 680.0, 'GBP']]
- 2561 [ACEP] ACEP Accelerate (2027-01-23): keep_flag 1 price(s) not proven on their page
  stored [['ED Directors Academy Pricing · Leadership Essentials · ACEP Member', 1380.0, 'USD'], ['ED Directors Academy Pricing · Leadership Essentials · ACEP Resident Member', 585.0, 'USD'], ['ED Directors Academy Pricing · Leadership Essentials · Non-Member', 1550.0, 'USD'], ['ED Directors Academy Pricing · Leadership Essentials · Non-Member Resident', 585.0, 'USD'], ['ED Directors Academy Pricing · Team Strategies and Applied Management · ACEP Member', 1380.0, 'USD'], ['ED Directors Academy Pricing · Team Strategies and Applied Management · ACEP Resident Member', 660.0, 'USD'], ['ED Directors Academy Pricing · Team Strategies and Applied Management · Non-Member', 1550.0, 'USD'], ['ED Directors Academy Pricing · Team Strategies and Applied Management · Non-Member Resident', 660.0, 'USD'], ['ED Directors Academy Pricing · Team Strategies and Applied Management · Nurse/Nurse Practitioner', 660.0, 'USD'], ['ED Directors Academy Pricing · Small Group Masterclass · ACEP Member', 1380.0, 'USD'], ['ED Directors Academy Pricing · Small Group Masterclass · ACEP Resident Member', 1380.0, 'USD'], ['ED Directors Academy Pricing · Small Group Masterclass · Non-Member', 1550.0, 'USD'], ['ED Directors Academy Pricing · Small Group Masterclass · Non-Member Resident', 1550.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · ACEP Member', 730.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · ACEP Resident Member', 500.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · PEM Fellow', 455.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · AAP Member', 730.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · AAP Resident', 500.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · Non-Member Physician', 835.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · Non-Member Resident', 560.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · Nurse/NP/PA', 730.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · Physician Assistant', 730.0, 'USD'], ['Pediatric EM Assembly Pricing · Pediatric EM Assembly · Other', 835.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · ACEP Member', 1670.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · ACEP Member Same Institution', 1520.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · ACEP Member Resident', 1170.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · Non-Member Physician', 2020.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · Non-Member Physician Same Institution', 1980.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · Non-Member Resident/Nurse/NP/PA', 1670.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · Billing/Coding/Consultant', 1855.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · Additional Billing/Coding/Consultant', 1665.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · Nurse/Nurse Practitioner', 1670.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement & Coding · Physician Assistant', 1670.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · ACEP Member', 900.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · ACEP Member Same Institution', 790.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · ACEP Member Resident', 650.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · Non-Member Physician', 1095.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · Non-Member Physician Same Institution', 995.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · Non-Member Resident/Nurse/NP/PA', 900.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · Billing/Coding/Consultant', 985.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · Additional Billing/Coding/Consultant', 885.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · Nurse/Nurse Practitioner', 900.0, 'USD'], ['Reimbursement & Coding Pricing · Reimbursement Course ONLY · Physician Assistant', 900.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · ACEP Member', 770.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · ACEP Member Same Institution', 730.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · ACEP Member Resident', 520.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · Non-Member Physician', 925.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · Non-Member Physician Same Institution', 885.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · Non-Member Resident/Nurse/NP/PA', 770.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · Billing/Coding/Consultant', 870.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · Additional Billing/Coding/Consultant', 780.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · Nurse/Nurse Practitioner', 770.0, 'USD'], ['Reimbursement & Coding Pricing · Coding Course ONLY · Physician Assistant', 770.0, 'USD'], ['Observation Medicine Pricing · Observation Medicine · ACEP Member', 955.0, 'USD'], ['Observation Medicine Pricing · Observation Medicine · ACEP Resident Member', 355.0, 'USD'], ['Observation Medicine Pricing · Observation Medicine · Non-Member', 1005.0, 'USD'], ['ACEP/CORD Teaching Fellowship Pricing · ACEP/CORD Teaching Fellowship · ACEP and CORD Member', 2050.0, 'USD'], ['ACEP/CORD Teaching Fellowship Pricing · ACEP/CORD Teaching Fellowship · ACEP Member', 2350.0, 'USD'], ['ACEP/CORD Teaching Fellowship Pricing · ACEP/CORD Teaching Fellowship · CORD Member', 2350.0, 'USD'], ['ACEP/CORD Teaching Fellowship Pricing · ACEP/CORD Teaching Fellowship · Non-Member', 2585.0, 'USD'], ['ACEP/CORD Teaching Fellowship Pricing · ACEP/CORD Resident Teaching Fellowship · ACEP and CORD Member', 730.0, 'USD'], ['ACEP/CORD Teaching Fellowship Pricing · ACEP/CORD Resident Teaching Fellowship · ACEP Member', 775.0, 'USD'], ['ACEP/CORD Teaching Fellowship Pricing · ACEP/CORD Resident Teaching Fellowship · CORD Member', 775.0, 'USD'], ['ACEP/CORD Teaching Fellowship Pricing · ACEP/CORD Resident Teaching Fellowship · Non-Member', 825.0, 'USD'], ['EM Biz Pricing · EM Biz · ACEP Member', 575.0, 'USD'], ['EM Biz Pricing · EM Biz · EMBC Member', 575.0, 'USD'], ['EM Biz Pricing · EM Biz · Non-Member', 775.0, 'USD'], ['EM Biz Pricing · EM Biz · ACEP Resident/Fellow Member', 475.0, 'USD'], ['EM Biz Pricing · EM Biz · Resident/Fellow Non-member', 675.0, 'USD']]
- 3892 [SAM] FAMUS Course, 23 January 2027, Birmingham (2027-01-23): keep_flag 1 price(s) not proven on their page
  stored [['Cost · Standard', 300.0, 'GBP']]
- 4396 [ACEP] ACEP/CORD Teaching Fellowship Phase 2 2027 (2027-01-24): keep_flag fewer different amounts than stored
  stored [['ACEP/CORD Teaching Fellowship · ACEP and CORD Member', 2050.0, 'USD'], ['ACEP/CORD Teaching Fellowship · ACEP Member', 2350.0, 'USD'], ['ACEP/CORD Teaching Fellowship · CORD Member', 2350.0, 'USD'], ['ACEP/CORD Teaching Fellowship · Non-Member', 2585.0, 'USD'], ['ACEP/CORD Resident Teaching Fellowship · ACEP and CORD Member', 730.0, 'USD'], ['ACEP/CORD Resident Teaching Fellowship · ACEP Member', 775.0, 'USD'], ['ACEP/CORD Resident Teaching Fellowship · CORD Member', 775.0, 'USD'], ['ACEP/CORD Resident Teaching Fellowship · Non-Member', 825.0, 'USD']]
- 2961 [Interface Aesthetics] Polynucleotides Masterclass (2027-01-24): keep_flag 1 price(s) not proven on their page
  stored []
- 4117 [ACEP] ACEP Accelerate EDDA: Leadership Essentials (2027-01-25): would_save 
  stored []
  haiku  [['Leadership Essentials · ACEP Member · no rate period shown (in person, full event)', 1380.0, 'USD'], ['Leadership Essentials · ACEP Resident Member · no rate period shown (in person, full event)', 585.0, 'USD'], ['Leadership Essentials · Non-Member · no rate period shown (in person, full event)', 1550.0, 'USD'], ['Leadership Essentials · Non-Member Resident · no rate period shown (in person, full event)', 585.0, 'USD']]
- 4355 [ACEP] EDDA: Small Group Masterclass (2027-01-25): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Small Group Masterclass · ACEP Member', 1380.0, 'USD'], ['Small Group Masterclass · ACEP Resident Member', 1380.0, 'USD'], ['Small Group Masterclass · Non-Member', 1550.0, 'USD'], ['Small Group Masterclass · Non-Member Resident', 1550.0, 'USD']]
- 6025 [RCGP] Fairer Practice: Caring for people facing disadvantage (2027-01-25): would_save 
  stored []
  haiku  [['webinar · GPs, practice managers, PCN and system leaders, others in general practice · single session (25 Jan 2027, 13:0', 0.0, 'GBP']]
- 4243 [RCGP] SE Thames Funding Social Care (2027-01-25): keep_flag 2 price(s) not proven on their page
  stored [['Non-Member', 10.0, 'GBP']]
- 3319 [Vascular Society] Leipzig Interventional Course (LINC) 2027 (2027-01-26): keep_flag 5 price(s) not proven on their page
  stored []
- 4310 [RCGP] RCGP Wales - BLS for Healthcare Professionals, January 2027 (2027-01-26): would_replace 
  stored [['Non-Member', 40.0, 'GBP']]
  haiku  [['Prices · Members', 0.0, 'GBP'], ['Prices · Non-member', 40.0, 'GBP']]
- 3688 [RCGP] Yoga at Plymouth Aquarium (2027-01-26): would_replace 
  stored [['Non-Member', 15.0, 'GBP']]
  haiku  [['Event ticket · RCGP Members', 0.0, 'GBP'], ['Event ticket · Non Members', 15.0, 'GBP']]
- 4118 [ACEP] ACEP Accelerate Team Strategies and Applied Management (2027-01-26): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Team Strategies and Applied Management · ACEP Member · rate period not stated (in person)', 1380.0, 'USD'], ['Team Strategies and Applied Management · ACEP Resident Member · rate period not stated (in person)', 660.0, 'USD'], ['Team Strategies and Applied Management · Non-Member · rate period not stated (in person)', 1550.0, 'USD'], ['Team Strategies and Applied Management · Non-Member Resident · rate period not stated (in person)', 660.0, 'USD'], ['Team Strategies and Applied Management · Nurse/Nurse Practitioner · rate period not stated (in person)', 660.0, 'USD']]
- 3663 [RCPSG] Microbiome, Sunlight and Nature (2027-01-26): would_save 
  stored []
  haiku  [['Webinar · standard', 0.0, 'GBP']]
- 2043 [RCGP] Child & adult safeguarding: level 3 (2027-01-26): would_replace 
  stored [['Member', 99.0, 'GBP'], ['Non-Member', 149.0, 'GBP']]
  haiku  [['Ticket · GP registrar', 75.0, 'GBP'], ['Ticket · Members rate', 99.0, 'GBP'], ['Ticket · Non-members rate', 149.0, 'GBP']]
- 469 [RCGP] Thames Valley Faculty : Managing change, Tricky Conversations and Perfectionism as a Mid-career GP (2027-01-26): keep_flag 2 price(s) not proven on their page
  stored [['Non-Member', 15.0, 'GBP']]
- 4302 [RCGP] GP as Health Content Creator: Trust, Time, and Tackling Misinformation (2027-01-26): would_replace 
  stored [['Non-Member', 25.0, 'GBP']]
  haiku  [['Online via Zoom · RCGP members', 0.0, 'GBP'], ['Online via Zoom · Non-members', 25.0, 'GBP']]
- 6019 [Vascular Society] SAS Conference 2027 (2027-01-27): keep_flag 2 price(s) not proven on their page
  stored []
- 4669 [SCCM] FCCS: Pediatrics-Seattle Children's Hospital (2027-01-28): would_save 
  stored []
  haiku  [["Seattle Children's Hospital Physicians · physicians (Seattle Children's) · available until Jan 09, 2027", 450.0, 'USD'], ["Seattle Children's Hospital Fellows, Residents, NPs and Staff · fellows, residents, NPs and staff (Seattle Children's) ·", 350.0, 'USD'], ["Non-Seattle Children's Physicians · physicians (non-Seattle Children's) · available until Jan 09, 2027", 500.0, 'USD']]
- 4081 [SAM] FAMUS Course, 28 January 2027, London (2027-01-28): keep_flag 1 price(s) not proven on their page
  stored [['Cost · Standard', 395.0, 'GBP']]
- 3908 [ACEP] 2027 Midwest Winter Symposium (2027-01-28): would_replace 
  stored [['MSIA charges', 30.0, 'TWD'], ['covers operating expenses', 8.0, 'TWD'], ['The cost to attend is', 60.0, 'TWD'], ['The fee is', 60.0, 'TWD']]
  haiku  [['Registration · ACEP Physician · Before 1/5/2027', 550.0, 'USD'], ['Registration · Physician, Non-Member · Before 1/5/2027', 650.0, 'USD'], ['Registration · Other/Patron · Before 1/5/2027', 600.0, 'USD'], ['Registration · PA/NP/Nurse/EMT · Before 1/5/2027', 400.0, 'USD'], ['Registration · Resident · Before 1/5/2027', 115.0, 'USD'], ['Registration · Medical Student · Before 1/5/2027', 60.0, 'USD'], ['Registration · ACEP Physician · After 1/5/2027', 575.0, 'USD'], ['Registration · Physician, Non-Member · After 1/5/2027', 675.0, 'USD'], ['Registration · Other/Patron · After 1/5/2027', 625.0, 'USD'], ['Registration · PA/NP/Nurse/EMT · After 1/5/2027', 425.0, 'USD'], ['Registration · Resident · After 1/5/2027', 140.0, 'USD'], ['Registration · Medical Student · After 1/5/2027', 60.0, 'USD']]
- 3348 [BAUS] 15th Techno-urology meeting (2027-01-28): keep_flag 6 price(s) not proven on their page
  stored []
- 3320 [Vascular Society] ASPIRE 8 - Preparation for Consultant Interviews & Practice (2027-01-28): keep_flag 1 price(s) not proven on their page
  stored [['Registration · ASPIRE 8 Jan 2027', 250.0, 'GBP']]
- 1755 [RCPSG] Scottish Orthodontic Conference (2027-01-29): keep_flag 3 price(s) not proven on their page
  stored [['Member', 115.0, 'GBP'], ['Non-member', 220.0, 'GBP'], ['Trainee', 130.0, 'GBP'], ['AHP', 140.0, 'GBP'], ['DCP', 140.0, 'GBP']]
- 349 [RCGP] Learn & Connect: 6-8 week baby check, Warrington, 11.30am (2027-01-29): would_replace 
  stored [['Non-Member', 10.0, 'GBP']]
  haiku  [['ticket · members · standard', 0.0, 'GBP'], ['ticket · non-members · standard', 10.0, 'GBP']]
- 348 [RCGP] Learn & Connect: 6-8 week baby check, Warrington, 9.00am (2027-01-29): would_replace 
  stored [['Non-Member', 10.0, 'GBP']]
  haiku  [['Cost · Members', 0.0, 'GBP'], ['Cost · Non-members', 10.0, 'GBP']]
- 1609 [RCGP] Human Factors in Primary Care (2027-01-29): keep_flag 2 price(s) not proven on their page
  stored [['Non-Member', 15.0, 'GBP']]
- 2623 [RCGP] Sharing the Joy of General Practice Between Generations (2027-01-29): would_save haiku says the list may be incomplete
  stored []
  haiku  [['conference · members', 0.0, 'GBP']]
- 6063 [AASLD] AASLD-TASL (Türkiye) Best of TLM (2027-01-29): keep_flag 2 price(s) not proven on their page
  stored []
- 4309 [BASL] BASL Wilson's Disease Special Interest Group Annual Meeting - Register Now (2027-01-29): keep_flag 1 price(s) not proven on their page
  stored []
- 5995 [Vascular Society] GAS Summit 2027 (2027-01-29): keep_flag 4 price(s) not proven on their page
  stored []
- 3732 [RCGP] Wessex Faculty First 5 Social - Escape Room (2027-01-30): keep_flag 2 price(s) not proven on their page
  stored [['Guest', 15.0, 'GBP']]
- 1767 [RCGP] Effective out of hours training | part 1 (2027-01-30): would_replace 
  stored [['Member', 65.0, 'GBP'], ['Non-Member', 79.0, 'GBP']]
  haiku  [['Online course · GP Registrars', 49.0, 'GBP'], ['Online course · RCGP Members', 65.0, 'GBP'], ['Online course · Non Members', 79.0, 'GBP']]
- 2923 [Endocrine Society] Reimagining Diabetes: From Molecular Mechanisms to Transformative Therapies (2027-02-01): keep_flag 3 price(s) not proven on their page
  stored [['In Person · Early rate', 1145.0, 'USD'], ['In Person · Student rate', 845.0, 'USD'], ['In Person · Regular rate', 1395.0, 'USD'], ['Livestream · Student rate', 400.0, 'USD'], ['Livestream · Regular rate', 550.0, 'USD'], ['On Demand · Student rate', 180.0, 'USD'], ['On Demand · Regular rate', 330.0, 'USD']]
- 4372 [BHS] Trauma Symposium 2027 (2027-02-01): keep_flag 18 price(s) not proven on their page
  stored [['Member · RSM Associate · Day 1 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Member · RSM Associate · Day 2 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Member · RSM Fellow · Day 1 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Member · RSM Fellow · Day 2 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Member · RSM Resident Doctor · Day 1 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Member · RSM Resident Doctor · Day 2 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Member · RSM Retired Fellow · Day 1 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Member · RSM Retired Fellow · Day 2 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Member · RSM Student · Day 1 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Member · RSM Student · Day 2 (early bird until 28 Dec 2026)', 0.0, 'GBP'], ['Non-member · Consultant / GP / SAS Doctors · Day 1 (early bird until 28 Dec 2026)', 141.0, 'GBP'], ['Non-member · Consultant / GP / SAS Doctors · Day 2 (early bird until 28 Dec 2026)', 141.0, 'GBP'], ['Non-member · Other HCPs · Day 1 (early bird until 28 Dec 2026)', 84.0, 'GBP'], ['Non-member · Other HCPs · Day 2 (early bird until 28 Dec 2026)', 84.0, 'GBP'], ['Non-member · Resident Doctor · Day 1 (early bird until 28 Dec 2026)', 50.0, 'GBP'], ['Non-member · Resident Doctor · Day 2 (early bird until 28 Dec 2026)', 50.0, 'GBP'], ['Non-member · Student · Day 1 (early bird until 28 Dec 2026)', 25.0, 'GBP'], ['Non-member · Student · Day 2 (early bird until 28 Dec 2026)', 25.0, 'GBP']]
- 6081 [SAM] FAMUS Course, 1 February 2027, Manchester (2027-02-01): keep_flag 1 price(s) not proven on their page
  stored []
- 4431 [RCGP] Musculoskeletal health | One Day Essentials (2027-02-01): would_save 
  stored []
  haiku  [['live ODE · RCGP member · standard', 0.0, 'GBP'], ['ODE REWIND · free to all · on demand', 0.0, 'GBP']]
- 6080 [BASL] BASL School of Hepatology Webinar - The Rise of Endohepatology: Innovation in Liver Disease Management (2027-02-03): keep_flag 2 price(s) not proven on their page
  stored []
- 4622 [RCGP] Private tour of The Box Plymouth‘s Exhibition “The Way We Live” (2027-02-04): would_save haiku says the list may be incomplete
  stored []
  haiku  [['ticket · RCGP Tamar Faculty members · booking', 0.0, 'GBP']]
- 4077 [RCGP] Introduction to the SCA (free preparation webinar) - part one (2027-02-04): would_replace 
  stored [['Member', 75.0, 'GBP']]
  haiku  [['Online webinar · RCGP member · standard', 0.0, 'GBP'], ['Online webinar · Non RCGP member · standard', 75.0, 'GBP']]
- 2931 [BSCCP] Online Cytology Course for Colposcopists (2027-02-04): keep_flag 1 price(s) not proven on their page
  stored [['Any other student', 1200.0, 'GBP'], ['charge Any other student', 400.0, 'GBP'], ['Any other participant', 110.0, 'GBP'], ['charge Any other participant', 200.0, 'GBP'], ['Course fee', 550.0, 'GBP'], ['Course Requirements Course fee', 200.0, 'GBP'], ['Course Requirements Course fee', 100.0, 'GBP']]
- 2629 [RCPSG] Prostate Cancer Training and Update Day (2027-02-05): keep_flag disagrees with a complete free read
  stored [['Member', 10.0, 'GBP'], ['Non-member', 10.0, 'GBP'], ['Trainee', 10.0, 'GBP']]
- 3350 [BAUS] BAUS philanthropy workshop (2027-02-05): would_save haiku says the list may be incomplete
  stored []
  haiku  [['BAUS members · member', 0.0, 'GBP']]
- 3864 [RCGP] Edinburgh | Thrive in First5 (Cohort 10) (2027-02-05): would_save 
  stored []
  haiku  [['Thrive in First5 coaching programme · First5 GP based in Scotland · full programme (both workshops, 5 and 12 February 20', 0.0, 'GBP']]
- 1768 [RCGP] Effective out of hours training | part 2 (2027-02-06): would_replace 
  stored [['Member', 65.0, 'GBP'], ['Non-Member', 79.0, 'GBP']]
  haiku  [['Pricing · GP Registrars · standard (no rate period shown)', 49.0, 'GBP'], ['Pricing · RCGP Members · standard (no rate period shown)', 65.0, 'GBP'], ['Pricing · Non Members · standard (no rate period shown)', 79.0, 'GBP']]
- 2562 [ACEP] Independent EM Group Master Class (2027-02-08): would_replace 
  stored [['2027 Registration Rates · ACEP Member', 1345.0, 'USD'], ['2027 Registration Rates · EMBC Regular Member', 1345.0, 'USD'], ['2027 Registration Rates · Non-Member', 1515.0, 'USD'], ['2027 Registration Rates · ACEP Residents/Fellowship', 550.0, 'USD'], ['2027 Registration Rates · Non-Member Resident/Fellowship', 700.0, 'USD']]
  haiku  [['Conference registration · ACEP Member', 1345.0, 'USD'], ['Conference registration · Non-Member', 1515.0, 'USD'], ['Conference registration · ACEP Residents/Fellowship (contingent on residency program confirmation)', 550.0, 'USD'], ['Conference registration · Non-Member Resident/Fellowship (contingent on residency program confirmation)', 700.0, 'USD']]
- 3846 [SCCM] FCCS-Geisinger Wyoming Valley (2027-02-08): keep_flag 1 price(s) not proven on their page
  stored []
- 3745 [SCCM] FCCS-Geisinger Wyoming Valley (2027-02-08): would_save 
  stored []
  haiku  [['Cost · full event (two days, 8-9 Feb 2027) · no category or rate period stated', 350.0, 'USD']]
- 4602 [RCGP] Severn Learn and Connect Conference 2027 (2027-02-10): keep_flag 2 price(s) not proven on their page
  stored []
- 4432 [RCGP] Mid-Career Momentum Cohort 3 (2027-02-10): would_save 
  stored []
  haiku  [['Mid-Career Momentum Cohort 3 · all mid-career GPs in Scotland (members and non-members)', 0.0, 'GBP']]
- 6047 [RCGP] 'Bronze in a day' on the new Green Impact for Health toolkit (2027-02-10): would_save 
  stored []
  haiku  [['Free event · all GPs and practice teams · standard', 0.0, 'GBP']]
- 4568 [RCGP] SE Thames Mission: Connect – GP Registrar & First5 LaserZone Social (2027-02-11): keep_flag 2 price(s) not proven on their page
  stored [['Non-Member', 10.0, 'GBP']]
- 4181 [WFNS] AIIMS MNSW 2027 (2027-02-11): keep_flag 9 price(s) not proven on their page
  stored [['Trainfare / Airfare up to', 5000.0, 'INR'], ['for Foreign delegates.', 10000.0, 'INR'], ['Indian Delegates', 12000.0, 'INR'], ['MCH/DNB Trainees/Fellows', 7500.0, 'INR'], ['Foreign Delegates', 400.0, 'USD'], ['+GST INR 32,000 +GST INR 35,000 +GST', 30000.0, 'INR']]
- 352 [RCGP] Financial Survival Guide for IMGs in the UK (2027-02-11): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Online webinar · members · free to members', 0.0, 'GBP']]
- 4079 [RCGP] SCA cases and panel discussion (free preparation webinar) - part two (2027-02-11): would_replace 
  stored [['Member', 75.0, 'GBP']]
  haiku  [['Pricing · RCGP member', 0.0, 'GBP'], ['Pricing · Non RCGP member', 75.0, 'GBP']]
- 4082 [SAM] FAMUS Course, 12 February 2027, London (2027-02-12): keep_flag 1 price(s) not proven on their page
  stored [['Cost · Standard', 395.0, 'GBP']]
- 4390 [SCCM] ICU Liberation-Geisinger Medical Center (2027-02-15): keep_flag 1 price(s) not proven on their page
  stored []
- 2924 [Endocrine Society] Cardiometabolism and Interorgan Crosstalk: Novel Mechanisms and Therapies (2027-02-16): keep_flag 3 price(s) not proven on their page
  stored [['In Person · Early rate', 1145.0, 'USD'], ['In Person · Student rate', 845.0, 'USD'], ['In Person · Regular rate', 1395.0, 'USD'], ['Livestream · Student rate', 400.0, 'USD'], ['Livestream · Regular rate', 550.0, 'USD'], ['On Demand · Student rate', 180.0, 'USD'], ['On Demand · Regular rate', 330.0, 'USD']]
- 6000 [RCGP] Edinburgh | RCGP Scotland's Certificate in the Management of Problem Drug Use Part One (2027-02-17): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Free place · GP in Scotland in first five years of qualifying', 0.0, 'GBP']]
- 2647 [RCOG] RCOG Assisted Birth Simulation Training (ROBuST) (2027-02-19): keep_flag 1 price(s) not proven on their page
  stored [['book Course fee', 300.0, 'GBP']]
- 4693 [RCGP] Neurology | One Day Essentials (2027-02-19): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Live ODE · RCGP members · standard', 0.0, 'GBP']]
- 3351 [BAUS] BAUS FRU & AGUS Section Meeting 2027 (2027-02-22): keep_flag 27 price(s) not proven on their page
  stored [['Day 1 Registration · Urology Trainee', 145.0, 'GBP'], ['Day 1 Registration · Allied Healthcare Professional (Nurses, Administrators, Radiographers, etc)', 145.0, 'GBP'], ['Day 1 Registration · Urologist / Others', 290.0, 'GBP'], ['Day 1 Registration · Member: Specialist Register', 205.0, 'GBP'], ['Day 1 Registration · Member: Urological Specialist', 205.0, 'GBP'], ['Day 1 Registration · International - High Income countries', 205.0, 'GBP'], ['Day 1 Registration · Semi-Retired', 205.0, 'GBP'], ['Day 1 Registration · Member: Trainee', 105.0, 'GBP'], ['Day 1 Registration · Member: Core Trainee', 105.0, 'GBP'], ['Day 2 Registration · Urology Trainee', 110.0, 'GBP'], ['Day 2 Registration · Allied Healthcare Professional (Nurses, Administrators, Radiographers, etc)', 110.0, 'GBP'], ['Day 2 Registration · Urologist / Others', 220.0, 'GBP'], ['Day 2 Registration · Member: Specialist Register', 160.0, 'GBP'], ['Day 2 Registration · Member: Urological Specialist', 160.0, 'GBP'], ['Day 2 Registration · International - High Income countries', 160.0, 'GBP'], ['Day 2 Registration · Semi-Retired', 160.0, 'GBP'], ['Day 2 Registration · Member: Trainee', 80.0, 'GBP'], ['Day 2 Registration · Member: Core Trainee', 80.0, 'GBP'], ['Whole Meeting Registration · Urology Trainee', 220.0, 'GBP'], ['Whole Meeting Registration · Allied Healthcare Professional (Nurses, Administrators, Radiographers, etc)', 220.0, 'GBP'], ['Whole Meeting Registration · Urologist / Others', 430.0, 'GBP'], ['Whole Meeting Registration · Member: Specialist Register', 310.0, 'GBP'], ['Whole Meeting Registration · Member: Urological Specialist', 310.0, 'GBP'], ['Whole Meeting Registration · International - High Income countries', 310.0, 'GBP'], ['Whole Meeting Registration · Semi-Retired', 310.0, 'GBP'], ['Whole Meeting Registration · Member: Trainee', 155.0, 'GBP'], ['Whole Meeting Registration · Member: Core Trainee', 155.0, 'GBP']]
- 3481 [SCCM] FCCS: Resource Limited-Geisinger Health System (2027-02-22): keep_flag 1 price(s) not proven on their page
  stored []
- 3848 [SCCM] FCCS-University of Hawaii (2027-02-23): keep_flag 5 price(s) not proven on their page
  stored []
- 4386 [RCGP] GP Out of Hours: What the Work Is Really Like (2027-02-23): would_replace 
  stored [['Non-Member', 25.0, 'GBP']]
  haiku  [['Cost · RCGP members · standard', 0.0, 'GBP'], ['Cost · Non-members · standard', 25.0, 'GBP']]
- 3746 [SCCM] FCCS-Healthcare Training Academy (Virtual) (2027-02-23): keep_flag 1 price(s) not proven on their page
  stored []
- 5990 [RCOG] RCOG Basic Practical Skills Course (2027-02-24): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Early bird rate · no category shown · Until 12 January 2027', 515.0, 'GBP'], ['Standard rate · no category shown · From 13 January 2027', 572.0, 'GBP']]
- 4097 [RCGP] Managing Palliative Care in General Practice (2027-02-25): would_replace 
  stored [['Member', 20.0, 'GBP'], ['Non-Member', 30.0, 'GBP']]
  haiku  [['Event · GP Registrar', 15.0, 'GBP'], ['Event · Member', 20.0, 'GBP'], ['Event · Non-member', 30.0, 'GBP']]
- 5969 [RCGP] Child health | One Day Essentials (2027-02-25): would_save 
  stored []
  haiku  [['Live ODE (online, Zoom, 25 February 2027) · RCGP members · free', 0.0, 'GBP'], ['ODE REWIND (on demand recording, nine months after the conference) · free', 0.0, 'GBP']]
- 3130 [RCPSG] Palliative Care Conference (2027-02-26): keep_flag 3 price(s) not proven on their page
  stored [['Member', 115.0, 'GBP'], ['Non-member', 220.0, 'GBP'], ['Trainee', 130.0, 'GBP'], ['AHP', 140.0, 'GBP'], ['DCP', 140.0, 'GBP']]
- 3454 [RCR] RadReach Engagement Day Finding your Confidence, Building your Future (Feb 2027) (2027-02-26): keep_flag 1 price(s) not proven on their page
  stored [['Standard', 0.0, 'GBP']]
- 3871 [RCGP] Glasgow | Thrive in First5 (Cohort 11) (2027-02-26): would_save 
  stored []
  haiku  [['Free · First5 GP in Scotland · standard', 0.0, 'GBP']]
- 2965 [Interface Aesthetics] Lower Face Contouring Course (2027-02-27): keep_flag 2 price(s) not proven on their page
  stored [['Course fee · From', 1200.0, 'GBP']]
- 3385 [BASL] BASL Basic Science Retreat Meeting (2027-03-01): keep_flag 1 price(s) not proven on their page
  stored [['Registration · Standard', 350.0, 'GBP']]
- 6002 [RCGP] Finding Your Voice, Finding Your Agency Empowerment and Agency in General Practice (2027-03-02): would_replace 
  stored [['Non-Member', 20.0, 'GBP']]
  haiku  [['event · members', 0.0, 'GBP'], ['event · non-members', 20.0, 'GBP']]
- 2977 [ACEP] Basic Emergency Medicine Ultrasound Course (2027-03-02): keep_flag 6 price(s) not proven on their page
  stored []
- 4603 [RCGP] Improving Equity in Palliative and End of Life Care (2027-03-03): would_replace 
  stored [['Member', 20.0, 'GBP'], ['Non-Member', 50.0, 'GBP']]
  haiku  [['Member Price · member', 20.0, 'GBP'], ['Non member price · non-member', 50.0, 'GBP'], ['Allied healthcare professionals · nurse or allied health', 20.0, 'GBP']]
- 4623 [RCGP] SE Thames Tour - The Museum of the Order of St John (2027-03-04): keep_flag 2 price(s) not proven on their page
  stored [['Non-Member', 10.0, 'GBP']]
- 3920 [RCGP] Humber & The Ridings Faculty Board Meeting - March 2027 (2027-03-04): would_save 
  stored []
  haiku  [['Event Cost · Member · not stated rate period (online Zoom event)', 0.0, 'GBP']]
- 3850 [SCCM] FCCS-University of Hawaii (2027-03-05): keep_flag 5 price(s) not proven on their page
  stored []
- 395 [RCGP] Learn to paint webinar - step by step! (2027-03-05): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Event ticket · RCGP members · rate period not stated (online webinar)', 0.0, 'GBP']]
- 2964 [Interface Aesthetics] Perioral Rejuvenation & Lip Filler Course (2027-03-06): keep_flag 3 price(s) not proven on their page
  stored [['Course fee · From', 1150.0, 'GBP']]
- 3352 [BAUS] Newcastle Ureteric Stricture Metal Stent Cadaveric Course (2027-03-08): would_save 
  stored []
  haiku  [['course fee · standard (no rate periods shown)', 950.0, 'GBP']]
- 3562 [RCGP] Retirement - What's next? Retiring with purpose (2027-03-08): would_replace 
  stored [['Non-Member', 10.0, 'GBP']]
  haiku  [['Webinar · RCGP member · standard (no rate period shown)', 0.0, 'GBP'], ['Webinar · non-member · standard (no rate period shown)', 10.0, 'GBP']]
- 4672 [SCCM] FCCS: Crisis Management-Geisinger Medical Center (2027-03-09): keep_flag 1 price(s) not proven on their page
  stored []
- 4435 [RCGP] South Yorkshire and North Trent (SYNT) Faculty Board Meeting - March 2027 (2027-03-09): would_save 
  stored []
  haiku  [['Event Cost · Member', 0.0, 'GBP']]
- 5973 [RCGP] Yorkshire Faculty Board Meeting - March 2027 (2027-03-09): would_save 
  stored []
  haiku  [['Online via Zoom · Member · Event Cost (single board meeting, 9 March 2027)', 0.0, 'GBP']]
- 4295 [SAM] FAMUS & FUSIC Heart Courses, 10 & 11 March 2027, Middlesbrough (2027-03-10): keep_flag 2 price(s) not proven on their page
  stored [['Cost · per course', 200.0, 'GBP']]
- 1655 [RCGP] RCGP BLS training 2027 - Exeter 9.15am (2027-03-10): would_save haiku says the list may be incomplete
  stored []
  haiku  [['ticket · RCGP Tamar Faculty member · standard', 0.0, 'GBP']]
- 4373 [BHS] BHS Annual Meeting 2027 (2027-03-10): keep_flag 75 price(s) not proven on their page
  stored [['In-person · 3-day meeting · Member consultant · Early bird, before 8 Jan 2027', 395.0, 'GBP'], ['In-person · 3-day meeting · Member consultant · Mid, before 19 Feb 2027', 460.0, 'GBP'], ['In-person · 3-day meeting · Member consultant · Late, after 20 Feb 2027', 495.0, 'GBP'], ['In-person · Single day · Member consultant · Early bird, before 8 Jan 2027', 300.0, 'GBP'], ['In-person · Single day · Member consultant · Mid, before 19 Feb 2027', 360.0, 'GBP'], ['In-person · Single day · Member consultant · Late, after 20 Feb 2027', 390.0, 'GBP'], ['In-person · Instructional course · Member consultant · Early bird, before 8 Jan 2027', 150.0, 'GBP'], ['In-person · Instructional course · Member consultant · Mid, before 19 Feb 2027', 180.0, 'GBP'], ['In-person · Instructional course · Member consultant · Late, after 20 Feb 2027', 200.0, 'GBP'], ['In-person · 3-day meeting · Member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 250.0, 'GBP'], ['In-person · 3-day meeting · Member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 285.0, 'GBP'], ['In-person · 3-day meeting · Member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 310.0, 'GBP'], ['In-person · Single day · Member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 175.0, 'GBP'], ['In-person · Single day · Member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 200.0, 'GBP'], ['In-person · Single day · Member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 215.0, 'GBP'], ['In-person · Instructional course · Member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 75.0, 'GBP'], ['In-person · Instructional course · Member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 90.0, 'GBP'], ['In-person · Instructional course · Member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 95.0, 'GBP'], ['In-person · 3-day meeting · Non-member consultant · Early bird, before 8 Jan 2027', 575.0, 'GBP'], ['In-person · 3-day meeting · Non-member consultant · Mid, before 19 Feb 2027', 650.0, 'GBP'], ['In-person · 3-day meeting · Non-member consultant · Late, after 20 Feb 2027', 710.0, 'GBP'], ['In-person · Single day · Non-member consultant · Early bird, before 8 Jan 2027', 450.0, 'GBP'], ['In-person · Single day · Non-member consultant · Mid, before 19 Feb 2027', 510.0, 'GBP'], ['In-person · Single day · Non-member consultant · Late, after 20 Feb 2027', 565.0, 'GBP'], ['In-person · Instructional course · Non-member consultant · Early bird, before 8 Jan 2027', 195.0, 'GBP'], ['In-person · Instructional course · Non-member consultant · Mid, before 19 Feb 2027', 220.0, 'GBP'], ['In-person · Instructional course · Non-member consultant · Late, after 20 Feb 2027', 245.0, 'GBP'], ['In-person · 3-day meeting · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 320.0, 'GBP'], ['In-person · 3-day meeting · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 355.0, 'GBP'], ['In-person · 3-day meeting · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 380.0, 'GBP'], ['In-person · Single day · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 250.0, 'GBP'], ['In-person · Single day · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 275.0, 'GBP'], ['In-person · Single day · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 295.0, 'GBP'], ['In-person · Instructional course · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 135.0, 'GBP'], ['In-person · Instructional course · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 155.0, 'GBP'], ['In-person · Instructional course · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 165.0, 'GBP'], ['In-person · 3-day meeting · Medical student / FY doctor · Early bird, before 8 Jan 2027', 95.0, 'GBP'], ['In-person · 3-day meeting · Medical student / FY doctor · Mid, before 19 Feb 2027', 110.0, 'GBP'], ['In-person · 3-day meeting · Medical student / FY doctor · Late, after 20 Feb 2027', 115.0, 'GBP'], ['In-person · Single day · Medical student / FY doctor · Early bird, before 8 Jan 2027', 40.0, 'GBP'], ['In-person · Single day · Medical student / FY doctor · Mid, before 19 Feb 2027', 55.0, 'GBP'], ['In-person · Single day · Medical student / FY doctor · Late, after 20 Feb 2027', 65.0, 'GBP'], ['In-person · Instructional course · Medical student / FY doctor · Early bird, before 8 Jan 2027', 50.0, 'GBP'], ['In-person · Instructional course · Medical student / FY doctor · Mid, before 19 Feb 2027', 60.0, 'GBP'], ['In-person · Instructional course · Medical student / FY doctor · Late, after 20 Feb 2027', 65.0, 'GBP'], ['Live-stream · 3-day meeting · Member consultant · Early bird, before 8 Jan 2027', 350.0, 'GBP'], ['Live-stream · 3-day meeting · Member consultant · Mid, before 19 Feb 2027', 415.0, 'GBP'], ['Live-stream · 3-day meeting · Member consultant · Late, after 20 Feb 2027', 440.0, 'GBP'], ['Live-stream · Instructional course · Member consultant · Early bird, before 8 Jan 2027', 100.0, 'GBP'], ['Live-stream · Instructional course · Member consultant · Mid, before 19 Feb 2027', 130.0, 'GBP'], ['Live-stream · Instructional course · Member consultant · Late, after 20 Feb 2027', 155.0, 'GBP'], ['Live-stream · 3-day meeting · Member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 225.0, 'GBP'], ['Live-stream · 3-day meeting · Member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 260.0, 'GBP'], ['Live-stream · 3-day meeting · Member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 285.0, 'GBP'], ['Live-stream · Instructional course · Member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 50.0, 'GBP'], ['Live-stream · Instructional course · Member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 80.0, 'GBP'], ['Live-stream · Instructional course · Member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 95.0, 'GBP'], ['Live-stream · 3-day meeting · Non-member consultant · Early bird, before 8 Jan 2027', 525.0, 'GBP'], ['Live-stream · 3-day meeting · Non-member consultant · Mid, before 19 Feb 2027', 595.0, 'GBP'], ['Live-stream · 3-day meeting · Non-member consultant · Late, after 20 Feb 2027', 625.0, 'GBP'], ['Live-stream · Instructional course · Non-member consultant · Early bird, before 8 Jan 2027', 150.0, 'GBP'], ['Live-stream · Instructional course · Non-member consultant · Mid, before 19 Feb 2027', 200.0, 'GBP'], ['Live-stream · Instructional course · Non-member consultant · Late, after 20 Feb 2027', 230.0, 'GBP'], ['Live-stream · 3-day meeting · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 250.0, 'GBP'], ['Live-stream · 3-day meeting · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 285.0, 'GBP'], ['Live-stream · 3-day meeting · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 300.0, 'GBP'], ['Live-stream · Instructional course · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Early bird, before 8 Jan 2027', 75.0, 'GBP'], ['Live-stream · Instructional course · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Mid, before 19 Feb 2027', 100.0, 'GBP'], ['Live-stream · Instructional course · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027', 110.0, 'GBP'], ['Live-stream · 3-day meeting · Medical student / FY doctor · Early bird, before 8 Jan 2027', 50.0, 'GBP'], ['Live-stream · 3-day meeting · Medical student / FY doctor · Mid, before 19 Feb 2027', 60.0, 'GBP'], ['Live-stream · 3-day meeting · Medical student / FY doctor · Late, after 20 Feb 2027', 65.0, 'GBP'], ['Live-stream · Instructional course · Medical student / FY doctor · Early bird, before 8 Jan 2027', 25.0, 'GBP'], ['Live-stream · Instructional course · Medical student / FY doctor · Mid, before 19 Feb 2027', 35.0, 'GBP'], ['Live-stream · Instructional course · Medical student / FY doctor · Late, after 20 Feb 2027', 40.0, 'GBP'], ['BOMFA x BHS parallel meeting (11 March) · Medical students', 20.0, 'GBP'], ['BOMFA x BHS parallel meeting (11 March) · FY / SHO / CT doctors', 30.0, 'GBP']]
- 1656 [RCGP] RCGP BLS training 2027 - Exeter 11.15am (2027-03-10): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Event · RCGP Members · free to RCGP Members', 0.0, 'GBP']]
- 4694 [RCGP] Cancer care | One Day Essentials (2027-03-11): would_save haiku says the list may be incomplete
  stored []
  haiku  [['live ticket · RCGP member · standard · online (Zoom)', 0.0, 'GBP']]
- 3851 [SCCM] Critical Care Ultrasound: Adult (2027-03-12): keep_flag 4 price(s) not proven on their page
  stored []
- 3853 [SCCM] ELSO Extracorporeal Membrane Oxygenation (ECMO) Simulation Course (2027-03-12): keep_flag 2 price(s) not proven on their page
  stored []
- 3988 [WFNS] Chicago's Advanced Training in Skull Base Surgery (2027-03-12): would_replace haiku says the list may be incomplete
  stored [['Trainee', 1500.0, 'USD']]
  haiku  [['Registration · Attending Physician', 2500.0, 'USD'], ['Registration · Neurosurgery/Otolaryngology Team', 4000.0, 'USD'], ['Registration · NUFSM Alumni', 1500.0, 'USD'], ['Registration · Trainees', 1500.0, 'USD']]
- 2361 [SCCM] Critical Care Ultrasound: Adult (2027-03-12): keep_flag 1 price(s) not proven on their page
  stored [['Price', 920.0, 'USD']]
- 2359 [SCCM] Airway and Mechanical Ventilation Management (2027-03-12): keep_flag 1 price(s) not proven on their page
  stored [['Price', 920.0, 'USD']]
- 3852 [SCCM] Critical Care Ultrasound: Pediatric and Neonatal (2027-03-12): keep_flag 4 price(s) not proven on their page
  stored []
- 3861 [SCCM] VitalTalk: Mastering Tough Conversations (2027-03-13): keep_flag 2 price(s) not proven on their page
  stored []
- 3857 [SCCM] Critical Care Ultrasound: Advanced Echocardiography (2027-03-13): keep_flag 1 price(s) not proven on their page
  stored []
- 3860 [SCCM] Discovery Critical Care Innovation Incubator (2027-03-13): keep_flag 1 price(s) not proven on their page
  stored []
- 3855 [SCCM] Critical Care Ultrasound: Pediatric and Neonatal (2027-03-13): keep_flag 4 price(s) not proven on their page
  stored []
- 3909 [ACEP] Emergency Procedures One-Day Course 2027 (2027-03-13): keep_flag 1 price(s) not proven on their page
  stored []
- 3911 [ACEP] Emergency Procedures Two-Day Course 2027 (2027-03-13): keep_flag 1 price(s) not proven on their page
  stored []
- 3859 [SCCM] Deep Dive: LLM Context Crafting and Safe AI in Critical Care (2027-03-13): keep_flag 4 price(s) not proven on their page
  stored []
- 2367 [SCCM] Airway and Mechanical Ventilation Management (2027-03-13): keep_flag 4 price(s) not proven on their page
  stored [['Price', 920.0, 'USD']]
- 3854 [SCCM] Critical Care Ultrasound: Adult (2027-03-13): keep_flag 4 price(s) not proven on their page
  stored []
- 4103 [SAM] FAMUS Course, 13 March 2027, Birmingham (2027-03-13): keep_flag 1 price(s) not proven on their page
  stored [['Cost · Standard', 250.0, 'GBP']]
- 3856 [SCCM] Critical Care Ultrasound: Advanced Echocardiography (2027-03-13): keep_flag 1 price(s) not proven on their page
  stored []
- 3858 [SCCM] Deep Dive: Advanced Care for Refractory Shock (2027-03-13): keep_flag 4 price(s) not proven on their page
  stored []
- 2414 [SCCM] 2027 Critical Care Congress (2027-03-14): keep_flag 96 price(s) not proven on their page
  stored [['Price', 920.0, 'USD'], ['Price', 460.0, 'USD']]
- 3862 [SCCM] Ultrasound-Guided Procedures for the Critically Ill Workshop (2027-03-15): keep_flag 1 price(s) not proven on their page
  stored []
- 6073 [RCGP] RCGP North Wales Faculty First5 Support Group Meeting - March 2027 (2027-03-16): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Event attendance · RCGP First5 members', 0.0, 'GBP']]
- 3863 [SCCM] Ultrasound-Guided Procedures for the Critically Ill Workshop (2027-03-16): keep_flag 1 price(s) not proven on their page
  stored []
- 6082 [SAM] FAMUS Course, 17 March 2027, Edinburgh (2027-03-17): would_save 
  stored []
  haiku  [['Cost', 200.0, 'GBP']]
- 6028 [BAUS] NextGen Surgery 2027: Global Medicine, Robotic Surgery, Digital Health & Minimally Invasive Techniques (2027-03-17): keep_flag 3 price(s) not proven on their page
  stored []
- 6003 [RCGP] Learn and Connect - BLS update course - March 2027 AM Sheffield (2027-03-17): would_replace 
  stored [['Non-Member', 30.0, 'GBP']]
  haiku  [['Course · RCGP members', 0.0, 'GBP'], ['Course · Non-members', 30.0, 'GBP']]
- 6004 [RCGP] Learn and Connect - BLS update course - March 2027 PM Sheffield (2027-03-17): would_replace 
  stored [['Non-Member', 30.0, 'GBP']]
  haiku  [['Ticket · RCGP members · not dated', 0.0, 'GBP'], ['Ticket · non-members · not dated', 30.0, 'GBP']]
- 3321 [Vascular Society] ASPIRE 7 - Vascular FRCS Part 2 Exam Preparation Course (2027-03-18): keep_flag 1 price(s) not proven on their page
  stored [['Registration · ASPIRE 7 - March 2027', 250.0, 'GBP']]
- 3322 [Vascular Society] Find Your Algorithm (2027-03-18): would_replace haiku says the list may be incomplete
  stored [['Physician', 360.0, 'EUR']]
  haiku  [['I pay for my registration · Physician · rate period not stated', 360.0, 'EUR'], ['I pay for my registration · Non-sponsor industry · rate period not stated', 720.0, 'EUR']]
- 4398 [BASL] HBP Surgery Week 2027 and 66th Annual Congress of the Korean Association of HBP Surgery (2027-03-18): keep_flag 16 price(s) not proven on their page
  stored []
- 4083 [SAM] FAMUS Course, 18 March 2027, London (2027-03-18): keep_flag 1 price(s) not proven on their page
  stored [['Cost · Standard', 395.0, 'GBP']]
- 3690 [RCGP] Returning to Work After Maternity Leave: Confidence, Identity and Guilt (2027-03-18): keep_flag 1 price(s) not proven on their page
  stored [['This event is free for members, however, a', 10.0, 'GBP']]
- 6097 [RCGP] Yorkshire CPD day - Bradford (2027-03-19): keep_flag 1 price(s) not proven on their page
  stored []
- 4270 [SAM] GM POCUS Ultrasound Course, 22-24 March 2027, Manchester (2027-03-22): keep_flag disagrees with a complete free read
  stored [['Cost · per course', 200.0, 'GBP'], ['Cost · all 3', 500.0, 'GBP']]
- 3658 [ACEP] 11th International Conference on Pediatric Emergency Medicine (2027-03-23): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Conference Fee · full event (in person, Jeddah) · rate period not shown', 100.0, 'USD']]
- 6074 [RCGP] Women's health | One Day Essentials (2027-03-23): keep_flag 1 price(s) not proven on their page
  stored []
- 4042 [RCPSG] Women in Health: The Power of Allyship (2027-03-25): keep_flag disagrees with a complete free read
  stored [['Member', 85.0, 'GBP'], ['Non-member', 135.0, 'GBP']]
- 4306 [SAM] ECIM 2027, 31 March – 3 April 2027, Paris (2027-03-31): would_save 
  stored []
  haiku  [['Registration Fees · EFIM Member · Early Rate Until 31.01.2027', 525.0, 'EUR'], ['Registration Fees · EFIM Member · Regular Rate From 01.02.2027', 575.0, 'EUR'], ['Registration Fees · Non-Member · Early Rate Until 31.01.2027', 575.0, 'EUR'], ['Registration Fees · Non-Member · Regular Rate From 01.02.2027', 625.0, 'EUR'], ['Registration Fees · Young Internist · Early Rate Until 31.01.2027', 300.0, 'EUR'], ['Registration Fees · Young Internist · Regular Rate From 01.02.2027', 350.0, 'EUR'], ['Registration Fees · Fellow · Early Rate Until 31.01.2027', 425.0, 'EUR'], ['Registration Fees · Fellow · Regular Rate From 01.02.2027', 475.0, 'EUR']]
- 6064 [AASLD] APASL 2027 (2027-04-01): keep_flag 48 price(s) not proven on their page
  stored []
- 2869 [SAM] FUSIC/FAMUS Course, 8 & 9 April 2027, Doncaster (2027-04-08): keep_flag 1 price(s) not proven on their page
  stored [['Cost · per day Or', 300.0, 'GBP'], ['Cost · attending both days', 500.0, 'GBP']]
- 3324 [Vascular Society] 9th International Conference Cardiology & Cardiovascular Diseases (2027-04-09): keep_flag 7 price(s) not proven on their page
  stored [['0 TOTAL AMOUNT DUE', 699.0, 'EUR']]
- 2388 [SCCM] REVIVE: Mastering the Art and Science of Resuscitation (2027-04-10): keep_flag 11 price(s) not proven on their page
  stored [['Standard', 0.0, 'GBP']]
- 2963 [Interface Aesthetics] Periorbital Rejuvenation Training (2027-04-10): keep_flag 1 price(s) not proven on their page
  stored []
- 2576 [SCCM] REVIVE: Mastering the Art and Science of Resuscitation (2027-04-10): keep_flag haiku says the list may be incomplete
  stored [['Save', 50.0, 'AUD'], ['IN-PERSON Physicians/Industry', 450.0, 'AUD'], ['NP/PA/APP', 300.0, 'AUD'], ['Nurse/Pharmacist/EMS', 250.0, 'AUD'], ['Resident/Fellow', 250.0, 'AUD'], ['Students', 150.0, 'AUD'], ['VIRTUAL Physicians/Industry', 400.0, 'AUD'], ['NP/PA/APP', 250.0, 'AUD'], ['Nurse/Pharmacist/EMS', 200.0, 'AUD'], ['Resident/Fellow', 200.0, 'AUD'], ['Students', 100.0, 'AUD'], ['Penn Medicine Attendees Penn Medicine employees and staff are eligible for a discount of', 75.0, 'AUD']]
- 4513 [RCGP] Dorchester Sculpture Park Visit (2027-04-10): keep_flag 2 price(s) not proven on their page
  stored []
- 2978 [ACEP] Basic Emergency Medicine Ultrasound Course (2027-04-13): keep_flag 6 price(s) not proven on their page
  stored []
- 1657 [RCGP] Southwest School of Primary Care - EESC April 2027 (2027-04-13): keep_flag 1 price(s) not proven on their page
  stored [['Standard', 175.0, 'GBP']]
- 6083 [SAM] FUSIC Heart Course, 13 April 2027, Manchester (2027-04-13): keep_flag 1 price(s) not proven on their page
  stored []
- 5974 [RCGP] What actually works for stress, impostor syndrome, and burnout in general practice? (2027-04-13): would_save 
  stored []
  haiku  [['free online event', 0.0, 'GBP']]
- 4673 [SCCM] ICU Liberation-Geisinger Medical Center (2027-04-15): would_save 
  stored []
  haiku  [['Cost · full event · no category or rate period stated', 250.0, 'USD']]
- 2979 [ACEP] Advanced Emergency Medicine Ultrasound Course (2027-04-15): keep_flag 5 price(s) not proven on their page
  stored []
- 6075 [RCGP] Respiratory health | One Day Essentials (2027-04-15): keep_flag 1 price(s) not proven on their page
  stored []
- 970 [RCOG] RCOG Assisted Birth Simulation Training (ROBuST) (2027-04-16): keep_flag 1 price(s) not proven on their page
  stored [['RCOG Assisted Birth Simulation Training (ROBuST) | Bishop Auckland General Hospital | 16 April 2027 { "@context": "http://schema.org", "@type": "WebSite", "url": "https://rcog.eventsair.com/robust-nhs', 225.0, 'GBP'], ['book Course fee', 225.0, 'GBP']]
- 3053 [ACEP] Ultrasound Guided Nerve Block (2027-04-16): keep_flag 5 price(s) not proven on their page
  stored [['Course Agenda Registration Fees', 999.0, 'USD'], ['Ohio ACEP Members', 1175.0, 'USD'], ['ACEP Members', 1325.0, 'USD'], ['Non-Members', 1050.0, 'USD'], ['Course Agenda Registration Fees', 695.0, 'USD'], ['Ohio ACEP Members', 795.0, 'USD'], ['ACEP Members', 850.0, 'USD'], ['Non-Members', 750.0, 'USD']]
- 4573 [RCGP] Appraisal Made Easy - April 2027 (2027-04-16): would_replace 
  stored [['Non-Member', 25.0, 'GBP']]
  haiku  [['Price · Member', 0.0, 'GBP'], ['Price · Non Member', 25.0, 'GBP']]
- 3618 [Vascular Society] Diabetic Foot Principles Course (2027-04-19): keep_flag 1 price(s) not proven on their page
  stored []
- 2935 [BSCCP] BSCCP 2027 Annual Scientific Meeting (2027-04-19): keep_flag 9 price(s) not proven on their page
  stored [['The BSCCP will now be charging an accreditation fee of Basic Course', 250.0, 'GBP'], ['Advanced Course', 500.0, 'GBP']]
- 6026 [RCGP] Severn GP Registrar Careers Fair 2027 (2027-04-21): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Ticket · Severn Deanery GP Registrars (RCGP Members)', 15.0, 'GBP'], ['Ticket · Non-member', 100.0, 'GBP']]
- 1770 [RCGP] RCGP BLS training 2027 - Cornwall 9.30am (2027-04-21): would_save haiku says the list may be incomplete
  stored []
  haiku  [['ticket · RCGP member · free to members', 0.0, 'GBP']]
- 5975 [RCGP] Online | Scottish practice staff - Care navigation at reception (2027-04-21): would_save 
  stored []
  haiku  [['All tickets', 45.0, 'GBP']]
- 3325 [Vascular Society] ASPIRE Early Years Consultant (EYC) Course (2027-04-22): keep_flag 1 price(s) not proven on their page
  stored [['Registration · Free (refundable deposit)', 0.0, 'GBP']]
- 2641 [RCGP] Learn & connect: 6-8 week baby check Liverpool, 9.30am (2027-04-23): keep_flag haiku says the list may be incomplete
  stored [['Non-Member', 30.0, 'GBP']]
- 2642 [RCGP] Learn & connect: 6-8 week baby check Liverpool, 11.30am (2027-04-23): keep_flag 1 price(s) not proven on their page
  stored [['Non-Member', 30.0, 'GBP']]
- 3912 [ACEP] Emergency Procedures One-Day Course 2027 (2027-04-24): keep_flag 1 price(s) not proven on their page
  stored []
- 3913 [ACEP] Emergency Procedures Two-Day Course 2027 (2027-04-24): keep_flag 1 price(s) not proven on their page
  stored []
- 4255 [Vascular Society] RCSEd Surgical Safety Summit: Operating as One for Safer Healthcare (2027-04-27): keep_flag 10 price(s) not proven on their page
  stored []
- 6061 [RCOG] RCOG Basic Practical Skills Course (2027-04-29): would_save haiku says the list may be incomplete
  stored []
  haiku  [['Early bird rate · Until 3 March 2027', 515.0, 'GBP'], ['Standard rate · From 4 March 2027', 572.0, 'GBP']]
- 4577 [SCCM] FCCS: Pediatrics-Geisinger Medical Center (2027-04-29): would_save 
  stored []
  haiku  [['Cost', 350.0, 'USD']]
- 4400 [SAM] 16th Ultrasound in Acute Care, 29 & 30 April 2027, Manchester (2027-04-29): keep_flag 3 price(s) not proven on their page
  stored []
- 4401 [SAM] 23rd Annual Critical Care Symposium, 29 & 30 April 2027, Manchester (2027-04-29): keep_flag 16 price(s) not proven on their page
  stored []
- 5996 [Vascular Society] ASPIRE 5 - Advanced Vascular Training Course (2027-05-06): keep_flag 1 price(s) not proven on their page
  stored [['Registration · ASPIRE 5 - Advanced Vascular Training Course - May 2027', 250.0, 'GBP']]
- 4575 [RCGP] Teaching Opportunities for GPs - May 2027 (2027-05-06): would_replace 
  stored [['Non-Member', 25.0, 'GBP']]
  haiku  [['Online webinar · RCGP Member', 0.0, 'GBP'], ['Online webinar · Non Member', 25.0, 'GBP']]
- 3866 [SCCM] FCCS-University of Hawaii (2027-05-07): keep_flag 5 price(s) not proven on their page
  stored []
- 3867 [SCCM] FCCS-Healthcare Training Academy (Virtual) (2027-05-07): keep_flag 1 price(s) not proven on their page
  stored []
- 3031 [DDW] DDW 2027 (2027-05-15): keep_flag 18 price(s) not proven on their page
  stored [['AGA/ASGE Member Associate (MA)', 199.0, 'USD'], ['AGA/ASGE Member Postdoctoral Fellow (MPD)', 149.0, 'USD'], ['AGA/ASGE Member Student (MS)', 149.0, 'USD'], ['AGA/ASGE Member Trainee (MT)', 149.0, 'USD'], ['AGA/ASGE Nonmember (NM)', 598.0, 'USD'], ['AGA/ASGE Nonmember Associate (NMA)', 299.0, 'USD'], ['AGA/ASGE Nonmember Postdoctoral Fellow (NMPD)', 219.0, 'USD'], ['AGA/ASGE Nonmember Student (NMS)', 219.0, 'USD'], ['AGA/ASGE Nonmember Trainee (NMT)', 219.0, 'USD'], ['AGA/ASGE Senior Member', 199.0, 'USD'], ['Price Tier Price AGA/ASGE Member', 429.0, 'USD'], ['AGA/ASGE Member Trainee/PostDoc/Student', 149.0, 'USD'], ['AGA/ASGE Member Associate/Affiliate', 192.0, 'USD'], ['AGA/ASGE Nonmember (all types)', 429.0, 'USD']]
- 3497 [AASLD] Digestive Disease Week® 2027 (2027-05-15): keep_flag 39 price(s) not proven on their page
  stored [['Courses Cost Member', 370.0, 'USD'], ['Non-Member', 570.0, 'USD'], ['Associate', 210.0, 'USD'], ['Student', 120.0, 'USD']]
- 2962 [Interface Aesthetics] Non-Surgical Rhinoplasty (NSR) Course (2027-05-15): keep_flag 2 price(s) not proven on their page
  stored [['Course fee · From', 1200.0, 'GBP']]
- 6110 [SCCM] FCCS-Memorial Sloan Kettering Cancer Center (2027-05-15): would_save 
  stored []
  haiku  [['Fundamental Critical Care (FCCS) course, 2 days (Sat 15 May and Sun 16 May 2027) · single rate (registration deadline Ma', 500.0, 'USD']]
- 4271 [SAM] POCUS Course, 22 May 2027, Wrexham (2027-05-22): keep_flag 1 price(s) not proven on their page
  stored [['Cost · Standard', 399.0, 'GBP']]
- 6005 [RCGP] Severn sustainability and wellbeing day 2027 (2027-05-24): keep_flag 1 price(s) not proven on their page
  stored []
- 4674 [SCCM] FCCS-Geisinger Medical Center (2027-05-25): keep_flag 1 price(s) not proven on their page
  stored []
- 6066 [AASLD] The Liver Week 2027 (KASL) (2027-06-03): keep_flag 15 price(s) not proven on their page
  stored []
- 3354 [BAUS] Challenges in Laparoscopy & Robotics (2027-06-03): keep_flag 9 price(s) not proven on their page
  stored [['Site Registration', 1.5, 'EUR'], ['Site Registration', 1.0, 'EUR'], ['Site Registration', 840.0, 'EUR']]
- 3916 [ACEP] Emergency Procedures Two-Day Course 2027 (2027-06-12): keep_flag 1 price(s) not proven on their page
  stored []
- 3914 [ACEP] Emergency Procedures One-Day Course 2027 (2027-06-12): keep_flag 1 price(s) not proven on their page
  stored []
- 4245 [RCOG] RCOG Careers Day (2027-06-12): keep_flag 1 price(s) not proven on their page
  stored []
- 4437 [RCGP] South Yorkshire and North Trent (SYNT) Faculty Board Meeting - June 2027 (2027-06-15): would_save 
  stored []
  haiku  [['Event Cost · Member · standard', 0.0, 'GBP']]
- 5977 [RCGP] Yorkshire Faculty Board Meeting - June 2027 (2027-06-15): would_save 
  stored []
  haiku  [['Event Cost · Member', 0.0, 'GBP']]
- 6067 [AASLD] EASL 2027 (2027-06-16): keep_flag 72 price(s) not proven on their page
  stored []
- 3561 [SCCM] Carolinas/Virginias Chapter of SCCM 45th Annual Scientific Symposium (2027-06-17): would_remove haiku: none_published: The event page at https://cvcsccm.wpcomstaging.com/cvcsccm-45th-annual-scientific-symposium/ says the registration link and 2027 Symposium rates will be added later ('check back early 2027'), and no t; none of the 2 stored amount(s) is on the event's own page or the 5 fee / booking page(s) it links to
  stored [['Symposium Reduced Rate', 209.0, 'USD'], ['Symposium Reduced Rate', 189.0, 'USD']]
- 5978 [RCGP] Online | Scottish practice staff - Data protection, confidentiality, GDPR and the new DUAA at the GP reception (2027-06-29): would_save 
  stored []
  haiku  [['All tickets', 45.0, 'GBP']]
- 3026 [BESS] BESS 2027 Manchester: Annual Scientific Meeting and Instructional Course (2027-06-30): would_remove haiku: none_published: Neither the organiser's event page (bess.ac.uk/bess-2027/) nor the official conference site (bess-conference.co.uk) shows any registration prices; the Registration section there says only 'Further upd; none of the 2 stored amount(s) is on the event's own page or the 2 fee / booking page(s) it links to
  stored [['Media Package Quantity Price', 400.0, 'GBP'], ['media posts Quantity Price', 75.0, 'GBP']]
- 3327 [Vascular Society] ASPIRE 6 - Advanced Vascular Operations (2027-07-01): keep_flag 1 price(s) not proven on their page
  stored [['Registration · ASPIRE 6 - July 27', 250.0, 'GBP']]
- 3563 [RCGP] Learn and Connect: CPR Update, Liverpool, 9.30am (2027-07-05): would_replace 
  stored [['Non-Member', 30.0, 'GBP']]
  haiku  [['Event · RCGP members · standard (cost)', 0.0, 'GBP'], ['Event · Non-members · standard (cost)', 30.0, 'GBP']]
- 3693 [RCOG] RCOG Fibroid Summit (2027-07-05): would_remove haiku: none_published: The event page at https://rcog.eventsair.com/rcog-fibroid-summit-2027-from-action-to-implementation/ says 'Registration coming soon' and that bookings are not yet available, with only a register-your-; none of the 18 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Band A including UK full event · Standard rate', 432.0, 'GBP'], ['Band A including UK full event · RCOG/BMS Fellow/Members rate', 388.0, 'GBP'], ['Band A including UK full event · Trainee rate', 348.0, 'GBP'], ['Band A including UK full event · Allied Healthcare rate', 290.0, 'GBP'], ['Band B and C · Standard rate', 216.0, 'GBP'], ['Band A including UK full event | One day rate · Standard rate', 273.0, 'GBP'], ['Band A including UK full event | One day rate · RCOG/BMS Fellow/Members rate', 231.0, 'GBP'], ['Band A including UK full event | One day rate · Trainee rate', 184.0, 'GBP'], ['Band A including UK full event | One day rate · Allied Healthcare rate', 173.0, 'GBP'], ['Band B and C | One day rate · Standard rate', 137.0, 'GBP'], ['Full event · Standard rate', 615.0, 'GBP'], ['Full event · RCOG/BMS Fellow/Members rate', 552.0, 'GBP'], ['Full event · Trainee rate', 495.0, 'GBP'], ['Full event · Allied Healthcare rate', 414.0, 'GBP'], ['One day rate · Standard rate', 384.0, 'GBP'], ['One day rate · RCOG/BMS Fellow/Members rate', 330.0, 'GBP'], ['One day rate · Trainee rate', 260.0, 'GBP'], ['One day rate · Allied Healthcare rate', 244.0, 'GBP']]
- 3564 [RCGP] Learn and Connect: CPR Update, Liverpool, 11.30am (2027-07-05): would_replace 
  stored [['Non-Member', 30.0, 'GBP']]
  haiku  [['ticket · RCGP members · standard (no rate period printed)', 0.0, 'GBP'], ['ticket · Non-members · standard (no rate period printed)', 30.0, 'GBP']]
- 3565 [RCGP] Learn and Connect: CPR Update, Liverpool, 1.30pm (2027-07-05): would_replace 
  stored [['Non-Member', 30.0, 'GBP']]
  haiku  [['Learn and Connect: CPR Update · RCGP members · not given (single rate)', 0.0, 'GBP'], ['Learn and Connect: CPR Update · Non-members · not given (single rate)', 30.0, 'GBP']]
- 3918 [ACEP] Emergency Procedures One-Day Course 2027 (2027-07-10): keep_flag 1 price(s) not proven on their page
  stored []
- 3921 [ACEP] Emergency Procedures Two-Day Course 2027 (2027-07-10): keep_flag 1 price(s) not proven on their page
  stored []
- 3876 [SCCM] FCCS-University of Hawaii (2027-08-12): keep_flag 5 price(s) not proven on their page
  stored []
- 5979 [RCGP] Yorkshire Faculty Board Meeting - September 2027 (2027-09-14): would_save 
  stored []
  haiku  [['Event Cost · Member', 0.0, 'GBP']]
- 3207 [BOA] BOA Annual Congress 2027 (2027-09-14): would_remove haiku: none_published: The BOA 2027 Congress pages (boa-annual-congress-2027.html and registration.html) describe the discounted member period and the late/onsite period but print no fee amounts, and the FAQ says registrati; none of the 1 stored amount(s) is on the event's own page or the 5 fee / booking page(s) it links to
  stored [['BOA Future Leaders Programme window.dataLayer = window.dataLayer || []; function gtag() { dataLayer.push(arguments); } gtag("consent", "default", { ad_personalization: "denied", ad_storage: "denied", ', 3450.0, 'GBP']]
- 4680 [SCCM] FCCS-Geisinger Medical Center (2027-09-14): keep_flag 1 price(s) not proven on their page
  stored []
- 4438 [RCGP] South Yorkshire and North Trent (SYNT) Faculty Board Meeting - September 2027 (2027-09-14): would_save 
  stored []
  haiku  [['Event Cost · Member', 0.0, 'GBP']]
- 3923 [ACEP] Emergency Procedures Two-Day Course 2027 (2027-09-18): keep_flag 1 price(s) not proven on their page
  stored []
- 3328 [Vascular Society] ASPIRE 4 - Essential Operative Techniques (2027-09-21): keep_flag 2 price(s) not proven on their page
  stored [['Registration · ASPIRE 4 - 21st/22nd September 2027', 250.0, 'GBP'], ['Registration · ASPIRE 4 - 23rd/24th September 2027', 250.0, 'GBP']]
- 2980 [ACEP] Basic Emergency Medicine Ultrasound Course (2027-09-21): keep_flag 6 price(s) not proven on their page
  stored []
- 4681 [SCCM] FCCS: Obstetrics-Geisinger Medical Center (2027-09-27): keep_flag 1 price(s) not proven on their page
  stored []
- 3879 [SCCM] FCCS-University of Hawaii (2027-09-27): keep_flag 5 price(s) not proven on their page
  stored []
- 3083 [RCOG] RCOG Annual Professional Development Conference (2027-09-29): would_remove haiku: none_published: The event page at https://rcog.eventsair.com/annual-professional-development2027/ says bookings are not yet available and shows no ticket prices; it only offers a register-your-interest link.; none of the 4 stored amount(s) is on the event's own page or the 1 fee / booking page(s) it links to
  stored [['Standard · Band A including UK · Standard', 613.0, 'GBP'], ['Standard · Band A including UK · RCOG Associate/Fellow/Member', 564.0, 'GBP'], ['Standard · Band A including UK · Trainee', 521.0, 'GBP'], ['Standard · Band B and C · Standard', 308.0, 'GBP']]
- 3880 [SCCM] FCCS-University of Hawaii (2027-10-01): keep_flag 5 price(s) not proven on their page
  stored []
- 3925 [ACEP] Emergency Procedures Two-Day Course 2027 (2027-10-16): keep_flag 1 price(s) not proven on their page
  stored []
- 1629 [RCOG] RCOG Assisted Birth Simulation Training (ROBuST) (2027-10-16): keep_flag 1 price(s) not proven on their page
  stored [['book Course fee', 300.0, 'GBP']]
- 3924 [ACEP] Emergency Procedures One-Day Course 2027 (2027-10-16): keep_flag 1 price(s) not proven on their page
  stored []
- 5980 [RCGP] Online | Scottish practice staff - Medical terminology for non-medical staff (2027-10-20): keep_flag 1 price(s) not proven on their page
  stored []
- 4682 [SCCM] FCCS: Pediatrics-Geisinger Medical Center (2027-10-26): keep_flag 1 price(s) not proven on their page
  stored []
- 3724 [Vascular Society] ASPIRE 3 - Introduction to Vascular Surgical Training Course (2027-10-28): keep_flag 1 price(s) not proven on their page
  stored [['Registration · ASPIRE 3 - October 2027', 250.0, 'GBP']]
- 2981 [ACEP] Basic Emergency Medicine Ultrasound Course (2027-11-03): would_remove haiku: none_published: The ACEP event page (https://www.acep.org/master-calendar/basic-emergency-medicine-ultrasound-course5) lists the 11/3/2027 to 11/4/2027 dates but shows no fees or registration prices. The Ohio ACEP co; none of the 8 stored amount(s) is on the event's own page or the 13 fee / booking page(s) it links to
  stored [['Course Agenda Registration Fees', 999.0, 'USD'], ['Ohio ACEP Members', 1175.0, 'USD'], ['ACEP Members', 1325.0, 'USD'], ['Non-Members', 1050.0, 'USD'], ['Course Agenda Registration Fees', 695.0, 'USD'], ['Ohio ACEP Members', 795.0, 'USD'], ['ACEP Members', 850.0, 'USD'], ['Non-Members', 750.0, 'USD']]
- 3882 [SCCM] FCCS-University of Hawaii (2027-11-04): keep_flag 5 price(s) not proven on their page
  stored []
- 3082 [RCGP] A trainer's guide to the SCA: an introduction - part one (2027-11-11): would_replace 
  stored [['Member', 75.0, 'GBP']]
  haiku  [['Pricing · RCGP member', 0.0, 'GBP'], ['Pricing · Non RCGP member', 75.0, 'GBP']]
- 3928 [ACEP] Emergency Procedures Two-Day Course 2027 (2027-11-13): keep_flag 1 price(s) not proven on their page
  stored []
- 3990 [WFNS] WFNS 2027 - The 20th World Congress of Neurosurgery (2027-11-16): keep_flag 12 price(s) not proven on their page
  stored []
- 5981 [RCGP] Yorkshire Faculty Board Meeting - November 2027 (2027-11-16): would_save 
  stored []
  haiku  [['Event Cost · Member', 0.0, 'GBP']]
- 4439 [RCGP] South Yorkshire and North Trent (SYNT) Faculty Board Meeting - November 2027 (2027-11-23): would_save 
  stored []
  haiku  [['Event Cost · Member', 0.0, 'GBP']]
- 3095 [RCGP] A trainer's guide to the SCA: case examples and exam preparation - part two (2027-11-25): would_replace 
  stored [['Member', 75.0, 'GBP']]
  haiku  [['Pricing · RCGP member · single rate', 0.0, 'GBP'], ['Pricing · Non RCGP member · single rate', 75.0, 'GBP']]
- 3885 [SCCM] FCCS-University of Hawaii (2027-12-10): keep_flag 5 price(s) not proven on their page
  stored []
