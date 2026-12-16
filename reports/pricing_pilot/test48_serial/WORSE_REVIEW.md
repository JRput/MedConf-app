# Why the new pricing method did worse on 16 events (2026-12-16)

Read-only review. Source: the one-at-a-time test run (test48_serial) checked against the live pages (ACCURACY.md). Code read at main 73e1a39 (extractors/pricing_step.py, pricing_maps_test.py, pricing_maps_draft.py); the rules stages were re-run locally on each event without the AI to see which stage produced the rows. Nothing was saved, no code or settings were changed.

**Count correction.** The first ACCURACY.md said 17 events. My checking script misread amounts with a thousands comma ("1,150.00" as 150). After fixing that, EADV Congress 2027 moved to "new right" (the new way read the full rates table; MedConf's 80/400/700 are a partial set), IDWeek was hand-checked as "partly" (both hold all 42 registration rates; MedConf adds hotel-block discount rows, the new way adds 11 workshop rates), and Interface Aesthetics' £1,150/£1,200 courses are read correctly by both. The earlier "£ 1,200 read as £200" bug report was my checker's mistake, not the scraper's: `money.find_amounts("From £ 1,200.00")` returns 1200.

**None of the 16 is on the 11 sources switched on tonight** (ERS, EANM, BASL, BAPRAS, BSH, SAM, RCEM, ESMO, EURETINA, ESGO, RCPE). They are on RSM (3), RCS Edinburgh (5), ESP (3), RCPSG (1), BTOG (1), ESICM (1), BSSH (1), ACPGBI (1).

## The 16 events

| id | source | event | page shows | MedConf stores | new way read | cause |
|---|---|---|---|---|---|---|
| 1030 | RSM | Dermatology clinical cases: December | members £0; non-members £84/£80 (consultant), £50/£47 (resident) | all of these | one row "Show Virtual / In Person rates · £0.00" | C1 toggle read as a fee row |
| 1129 | RSM | Neurology - London School of Paediatrics day | member resident £0; non-member resident £55; LSP £45 | all 3 | member resident £0 only | B AI subset |
| 1032 | RSM | Dermatology 2027 and the future / clinical cases | members £0; non-members £23.50-£42 by day | all | 17 rows, all £0 | B AI subset |
| 1628 | BTOG | 25th BTOG Annual Conference 2027 | £330 concessionary, £600 full, £220 per day, £330 non-profit, £360 non-sponsor industry | all 5 | 3 (no per-day, no non-sponsor industry) | A ignore "sponsor" + per-day row lost (not pinned) |
| 1755 | RCPSG | Scottish Orthodontic Conference | members £115, non-members £220, trainee £130, AHP £140, DCP £140 | all 5 | members/non-members only | B AI subset |
| 1528 | RCS Edinburgh | Edinburgh MRCS OSCE Preparation Course | £545 course fee, £500 if registered for MRCS Part B, £500 affiliate, £450 affiliate + Part B | all 4 | £450 only | B AI subset; 2 rows dropped by on-page checks (long "please email to book" labels) |
| 2619 | RCS Edinburgh | Essentials in Robotic Surgery (afternoon) | full £75, member/affiliate £60 | both | "From £60" | B AI read the summary line |
| 2620 | RCS Edinburgh | Essentials in Robotic Surgery (morning) | full £75, member/affiliate £60 | both | "From £60" | B AI read the summary line |
| 1489 | RCS Edinburgh | Future Surgeons: Key Skills | £180 course fee, £162 member/affiliate | both | £162 four times (Standard/Early/Late/Onsite invented) | B AI subset + invented timeframes |
| 1465 | RCS Edinburgh | BAETS Thyroid Masterclass | £250 course fee, £225 member/affiliate | both | "From £225" | B AI read the summary line |
| 4569 | ACPGBI | Liverpool International Colorectal Meeting | two-day £150, one-day £100 (Thu or Fri); gala dinner £35 | £150 and three £100 one-day rows | "Both days £150" only | D booking-form options |
| 4328 | ESP | EScoP Lung and Thymic Pathology | €400/€440 programme only; €435/€485 incl. networking dinner | all 4 | €400/€440 | A ignore "dinner" + C2 table lost a cell |
| 4330 | ESP | EScoP Neuroendocrine Pathology | same grid | all 4 | €400/€440 | A + C2 |
| 4334 | ESP | EScoP Liver and Pancreas Pathology | same grid | all 4 | €400/€440 | A + C2 |
| 2765 | ESICM | Intensive Care Innovation | member €350, N&AHP €150, non-member €560, Datathon-participant rates €250/€50/€460, trainees €0 | the 6 paid rates | €350/€150/€560 + three €0 trainee rows; Datathon rates gone | A ignore "membership" + E AI tidy drops "required" |
| 3661 | BSSH | Instructional Course - Nerve and Tendon | 1-day and 2-day rates, early and standard, 17 amounts | the full grid | 9 rows (one column set) | C3 multi-column grid flattened |

## Causes

**A. The ignore list matches real ticket labels (pricing_step._finish).** `_finish` drops any row whose label contains an ignore word as a substring. The test starter maps use `_IGNORE` = `_NON_TICKET` ("dinner", "membership", "hotel", "accommodation", ...) + ("lunch", "exhibitor", "sponsor", "poster", ...). So "ESP Members (incl. networking dinner)" (a ticket that includes dinner), "ESICM Member (2027 membership required)" and BTOG's "Non-sponsors industry rate" are dropped. Events: ESP x3, ESICM, BTOG (5). Fix direction: whole-word matching with exceptions ("non-sponsor", "incl. ... dinner", "membership required"), or let the ignore words drop only rows that are nothing but that charge.

**B. The AI reader returns a subset, and nothing checks it against the page.** On RCS Edinburgh, RCPSG and two RSM pages the rules stage finds no fee table (fees are in lists or div grids, not `<table>`), so `_read_own_page` falls through to `_ai_tiers`. The AI then lists only the headline "From £X" line, or one member price, or only the £0 member rows. Its on-page checks only test that each kept amount is on the page; they never notice amounts the AI left out. On RCSEd 1528 two rows with long "please email to book this fee" labels were dropped by the on-page checks; on 1489 the AI invented four timeframes for one price. Events: RCSEd x5, RCPSG, RSM 1129, RSM 1032 (8). Fix direction: a completeness check (fee-like amounts on the page that the read did not cover means "incomplete, keep stored"), and prompt the AI to list every row with its full label.

**C. The table parser misreads some layouts (pricing_tables.parse_pricing_tables via _tables).**
- C1, RSM 1030: the "Show Virtual / In Person rates" toggle above the grid is read as a fee row at £0. Because the rules returned something, the AI fallback never runs, and the real grid is lost.
- C2, ESP: the 2x2 grid (member/non-member x programme only/with dinner) gives 3 cells with a wrong label on the first ("Registration Fees") and loses the 4th (non-member with dinner, €485).
- C3, BSSH 3661: a grid with 1-day/2-day and early/standard columns is flattened without its column headers; 9 of about 17 rates are kept.
Events: RSM 1030, ESP x3 (with A), BSSH (5, with overlap).

**D. Booking-form options (pricing_step._read_booking / _booking_body).** On the Liverpool meeting's own booking page the fees are radio options ("Both days — £150", "Thursday 1 April only — £100", "Friday 2 April only — £100"). Only the first option was kept. The exact line was not pinned without a debug run of the booking path. Event: ACPGBI 4569 (1).

**E. The AI tidy step drops whole labels that look like sentences (pricing_step._ai_tidy).** `_SENTENCE_RX` drops a label part containing "required", "include", "including", "please", "must", "will", or a full stop followed by a space. A label with one part is then dropped entirely. This removed ESICM's Datathon rates (with A) and contributed on RCSEd 1528.

## Exposure of the 11 sources switched on tonight

No worse events were found on them in the test. Rows stored today on those sources that these rules would touch if the new way read them:
- **Ignore list (A):** 15 stored labels. 12 are EANM speaker/poster packages and 3 are ESGO exhibition visitor badges, which are the rows the ignore list is meant to drop. No real ticket row on the 11 was found containing "dinner", "membership" or "sponsor".
- **AI tidy (E):** 10 stored labels contain a "sentence" word. EANM "Student Fee (ID card required)" x6, ESMO "ESMO Member from dev. Countries" x3 (". " counts as a sentence end) and RCPE "Standard Fee ... including 10% discount" x1. If the AI path reads these, the rows are dropped. ESMO reads payload tables, not the AI, so it is not affected; EANM and RCPE could be, on the events where the AI is used.
- **B, C, D:** not seen on the 11 in the test. If a read is incomplete in a way the step can detect, MedConf keeps its stored prices; B is the risk, because an AI subset looks complete to the step.

Backup of every stored price on the 11 sources: reports/pricing_pilot/switchon_2026-12-16 (and the 30-day quarantine table).
