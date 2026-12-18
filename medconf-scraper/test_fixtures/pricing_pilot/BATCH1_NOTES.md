# Batch 1 evidence (18 Dec 2026, read-only)

Pages saved on 18 Dec 2026 from branch pricing-map/batch1-fixtures (main 2710496). `*_event_render.html` is the event page in a browser and `*_event_fetch.html` is the plain fetch. `*_followedN_*` are the pages the test map followed. E-mail addresses are replaced with redacted@example.invalid. "Read" means read_prices(TEST_MAPS[sid]) with the live AI reader.

## RSM 3 (3/): fees in a ticket panel with member and non-member tabs, per-day rows and optional lunch rows
| id | live page (correct prices) | read | verdict |
|---|---|---|---|
| 1129 Neurology, London School of Paediatrics | Member: RSM Resident Doctor £0. Non-member: Resident Doctor £55, London School of Paediatrics £45 | Member £0, RSM Resident Doctor £0 | non-member £55 and £45 missing; "Member £0" is a tab heading |
| 1030 Dermatology clinical cases | Two panels (in person and virtual). Members (Fellow, Associate, Resident Doctor, Retired Fellow) £0. Non-members: Consultant/GP/SAS £84, Resident Doctor £50 (in person); £80 and £47 (virtual) | one row "Show Virtual / In Person rates · £0.00" | wrong: non-member prices missing, label is a button |
| 605 Human experimental model | Members (Student, Retired Fellow, Fellow, Resident Doctor, Associate) £0 per day, lunch £35.75 optional. Non-members: Consultant/GP/SAS £411 per day, PathSoc Ordinary £236 per day, and more. Dinner £85 (£35 discounted) | 16 rows, members only: Day 1 £0, "Day 2 £35.75" (that is lunch) | wrong: lunch read as a day fee; non-member rates missing |
| 1953 Applied Therapeutics in Palliative Medicine | Member £250 (6 days), lunch £35.75 per day optional. Non-member £750 (6 days) | Day 1 Member £250, Non-Member £35.75, other days £35.75 | wrong: lunch read as fees; £750 non-member missing |
| 2120 Sleep and ageing | Members (Associate, Fellow, Retired Fellow, Student, Resident Doctor) £0, lunch £35.75 optional. Non-member: Consultant/GP/SAS £176, Other HCPs £105, Resident Doctor £105, Student £55 | Members £0, "Non-Member £35.75" | wrong: lunch read as the non-member fee; the 4 non-member prices are missing |

Diagnosis: the non-member tab is hidden in the rendered page, and the "Lunch (optional) £35.75" cells sit beside the £0 day prices, so the reader takes lunch as a fee.

## RCSEd 28 (28/): fees in a "Costs" block lower down, after a "From £X" summary
| id | live page | read | verdict |
|---|---|---|---|
| 1528 MRCS OSCE Preparation | "From £450". Costs: Course fee £545; £500 if registered for MRCS Part B; RCSEd Affiliate fee £500 (more rows follow) | Delegates £450 | wrong: takes the "From" figure; the Costs rows are missing |
| 3644 Oncoplastic Breast Surgery | "From £980.00". Costs: Full Fee £1100, RCSEd Member Fee £980 | Delegates £980 | incomplete: £1100 full fee missing; label wrong |
| 1512 Mentor Development Programme | "£0.00 There is no charge to attend" | none | missed: should be free (£0) |

## RCPSG 25 (25/): fees in a "Fees" key-information box and a "Register and save" line
| id | live page | read | verdict |
|---|---|---|---|
| 1360 PDC in Travel Medicine | Course fees: medically qualified £1,370, non-medically qualified £1,150 | none | missed: fees in plain text under "Course fees" |
| 1354 Focus on Neurology for PACES | Member £99, Non-member £140 | Members £99, Non-members £140 | right (labels include the amount) |
| 1426 Principles of Casting | Members £149, Non-members £199 | same | right (labels include the amount) |

## BSSH 116 (116/)
| id | where | live page | read | verdict |
|---|---|---|---|---|
| 3661 Instructional Course, Nerve and Tendon | tables on the page: early (until 14 Dec) and standard (from 15 Dec), columns Full Meeting 2 Days / 1 Day | Early: Consultant member £475/£275, non-member £575/£325, Trainee £400/£215, Therapist £150/£100, STASH £100/£80. Standard: £525/£325, £600/£375, £450/£280, £250/£175, £100/£80. Lecture recordings £130 | 9 rows, 1-day column only, early and standard mixed with no period label | incomplete: 2-day column dropped, early/standard not labelled, recordings £130 missing |
| 3304 Pulvertaft Fracture Fixation | Bookwhen booking page | Wrist Fixation 1-day course £180 | Ticket £180 | right |
| 3306 Hand & Wrist Arthroplasty | booking site (followed1): early/standard tables for lectures, package and cadaveric masterclass | Lectures: member consultant £375/£400, member trainee £295/£320, member AHP £170/£195, non-member consultant £425/£450, non-member trainee £345/£370, ...; package £1,075/£1,100 etc.; masterclass £800 | none | missed: the tables are on the booking site, which the reader found but did not parse |

## BSCCP 79 (79/)
| id | live page | read | verdict |
|---|---|---|---|
| 2934 Online OSCE Preparation | "Course Fee £320 per delegate", Eventbrite link | Course Fee £320 | right |
| 3061 Basic Cervical Histopathology | no fee on the page (only "£20 processing charge" on refunds) and no booking link; a downloadable flyer image | none | correct to stop: no fee published on the page |

## ESP 49 (49/): fees in a "Registration Fees" list in EUR
| id | live page | read | verdict |
|---|---|---|---|
| 4328 Lung and Thymic Pathology | ESP members EUR 400, non-members EUR 440 (course only); with dinner EUR 435 / EUR 485 | ESP Member 400, Non-Member 440, labels start "What is included in the fees?" | incomplete: dinner rows missing; label wrong |
| 4331 Uropathology | same block, word for word | same | as 4328 |

Warning: both ESP pages carry the same fee block. It mentions a registration deadline of 23 February 2026, a networking dinner on 7 March 2026, and a haematopathology audience. The block looks copied from an older course, so its prices may not belong to these events.

## SCCM 52 (52/): **blocked**
- 2359 Airway and Mechanical Ventilation Management, 2414 2027 Critical Care Congress, 2361 Critical Care Ultrasound: Adult.
- The event pages (sccm.org) load and show only a banner ("save up to $473").
- The fees are on congress2027.eventscribe.net. That site returns **403 to the plain fetch and to the browser**: a Cloudflare page, "Sorry, you have been blocked". The `*_followed1_render.html` files are that block page.
- The reader notes "booking page ... could not be read". The browser does not get through.
