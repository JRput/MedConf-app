# First live run of the new pricing method: check (17 Dec 2026)

Read-only. Run: scrape-daily 50003704966 (started 07:46 UTC, head baefb5f, includes the AI guard 333b998 and remediator-pricing-off 6aeea51). Sources: logs of every group job, the database read at about 11:15 UTC, compared with the backup tiers_before_all_events.csv (taken 16 Dec, before switch-on). Nothing was saved or restored.

## 1. Groups

| source | group | group result |
|---|---|---|
| RCEM 7 | A | success (but RCEM listing unreachable, see below) |
| ESMO 17, ESGO 21 | B | success |
| RCPE 30 | E | success |
| EANM 51 | F | success |
| BSH 58 | F2 | success |
| ERS 60, BAPRAS 66 | G | success |
| SAM 74 | G2 | failure (not caused by SAM) |
| EURETINA 86 | I | success |
| BASL 122 | N | success |

Why the run failed overall:
- Group D: source 45 found no event cards (43 IAS blocked by anti-bot, tolerated). Not a pricing problem.
- Group G2: sources 69 (blocked), 71 and 73 (no event cards). SAM 74 itself finished normally.
- Coverage gate: rows not re-read for over 10 days on 16 other sources (RCGP, ASCO, RCPSG, SCCM, EAU and others). None of the 11.

## 2. What the new method did, per source (from the logs)

| source | reads | complete | incomplete (stored kept) | AI used | AI rate-limit | main reason for incomplete |
|---|---|---|---|---|---|---|
| ERS 60 | 20 | 6 | 14 | 20 | 0 | AI found no prices |
| EANM 51 | 23 | 0 | 23 | 0 | 0 | booking page esmit.eanm.org does not name the event (18) |
| BASL 122 | 6 | 0 | 6 | 6 | 0 | AI found no prices |
| BAPRAS 66 | 3 | 1 | 2 | 3 | 0 | AI found no prices |
| BSH 58 | 7 | 2 | 5 | 7 | 2 | booking link not found |
| SAM 74 | 9 | 3 | 6 | 6 | 0 | booking link not found; one picture read failed |
| RCEM 7 | 0 | 0 | 0 | 0 | 0 | listing page unreachable, no events read at all |
| ESMO 17 | 48 | 2 | 46 | 0 | 0 | no prices parsed at the fee subpage |
| EURETINA 86 | 1 | 1 | 0 | 0 | 0 | - |
| ESGO 21 | 1 | 1 | 0 | 0 | 0 | - |
| RCPE 30 | 6 | 5 | 1 | 0 | 0 | - |
| (compare only) RCPath 26 | 21 | 4 | 17 | 3 | 0 | - |
| (compare only) FICM 41 | 3 | 1 | 2 | 0 | 0 | - |

The AI guard fired once: BAPRAS 2761 (map_ai_fewer, AI found 0 of 2 stored), so stored prices were kept.

## 3. Database against the backup (events of the 11 sources)

| source | unchanged | replaced | added | removed | no prices before or after |
|---|---|---|---|---|---|
| ERS 60 | 44 | 0 | 0 | 0 | 14 |
| EANM 51 | 9 | 0 | 0 | 0 | 42 |
| BASL 122 | 15 | 0 | 0 | 0 | 2 |
| BAPRAS 66 | 15 | 0 | 0 | 0 | 8 |
| BSH 58 | 27 | 2 | 0 | 0 | 17 |
| SAM 74 | 43 | 0 | 2 | 0 | 9 |
| RCEM 7 | 30 | 0 | 0 | 0 | 3 |
| ESMO 17 | 35 | 1 | 1 | 0 | 84 |
| EURETINA 86 | 0 | 0 | 1 | 0 | 5 |
| ESGO 21 | 0 | 1 | 0 | 0 | 0 |
| RCPE 30 | 41 | 0 | 0 | 0 | 1 |

8 events changed in total; no event lost all its prices.

Pricing contract flags written by this run on the 11 (all mean "stored prices kept, not confirmed"): 15. ERS 7, BASL 3, EANM 2, BSH 1, SAM 1 (empty_kept_set), BAPRAS 1 (map_ai_fewer). No map_grid_refused or fee_no_evidence.

Quarantine rows written by this run for the 11: ESGO 1097 59 (56 replaced, 3 exhibition-badge rows as fee_sponsor), ESMO 884 16, BSH 2505 and 2507 4 each, ERS 6 **held** (see 5). Replaced rows are kept 30 days.

**Held by the safety brake (not live):** ERS 6 events (3610, 4408, 4250, 2670, 4009, 4406). The brake held them because 6 changes exceeded the limit of 4 for a source with 32 live events. The website still shows the old "Fees · Free" price for these events.

## 4. Spot-check of the changed events against the live pages

| id | source | event | before | after | page | verdict |
|---|---|---|---|---|---|---|
| 2505 | BSH | Return to Work Day 2027 | £40/£80/£20/£40 | same amounts, labels "· Standard" added | £20, £40, £80 | right (labels only) |
| 2507 | BSH | Paediatric SIG Meeting 2027 | £80/£160/£45/£90 | same amounts, labels "· Standard" added | same | right (labels only) |
| 4606 | SAM | Focused Heart and Lung Ultrasound, 22 Feb | none | £350 | £350 | right (new price) |
| 4607 | SAM | BSE Level 1 Echo Course | none | £450, £500 | £450, £500 | right amounts; both labelled "Clinician", the difference between them is not in the label |
| 884 | ESMO | Genitourinary Cancers Asia 2027 | 16 rows incl. one garbled "Member in Training HKD 2, 230.00 HKD 2, 500.00" at 2,860 | 18 rows, Member in Training now 2,230 / 2,500 / 2,860 | same as after | right, and better than before |
| 886 | ESMO | Summit Africa 2027 | none | 16 rows ZAR 950 to 3,000 | R 950 to R 3,000 | right (new prices) |
| 3007 | EURETINA | SFM 2027 Inherited Retinal Disease | none | €80 / €40 / €650 | Ophthalmologist €80, Trainee €40, Corporate €650 | right (new prices) |
| 1097 | ESGO | ESGO 2027 Congress | 59 rows | 48 rows; every registration rate €125 to €1,600 kept | all on page | registration right; see 5 |

## 5. Things that look wrong or worth a decision

1. **ERS (held, not live): wrong member price.** On 6 ERS webinars and journal clubs the AI read "Free for ERS members" with a price of €10 (the non-member price), plus a correct "€10 for non-members" row. If someone approves these held changes, members would be shown €10 instead of free. These held changes should be rejected. This is the AI pairing the wrong amount with a label, which the on-page check misses because €10 is on the page. Before 3610, 4408 and the rest: "Fees · Free" €0 (also incomplete, since non-members pay €10).
2. **ESGO 1097: extras and press rates no longer stored.** Gone: workshops €50, networking event €55, awareness run €15, sustainability contribution €10, practice management €15, press registration €300 (×3) and exhibition visitor badge €400 (×3). The badge rows were meant to be dropped. The add-ons and press rates are arguably not delegate tickets. Rai decides whether that matches what MedConf should show. All are in quarantine for 30 days.
3. **ESMO: 46 of 48 reads did not finish** ("no prices parsed at the mapped subpage"). Stored prices were kept, so nothing was lost, but the new method adds little on ESMO so far.
4. **EANM: 0 of 23 finished.** The booking page esmit.eanm.org does not name the event, so the reads are refused. Stored prices were kept.
5. **RCEM: not read at all.** The listing page was unreachable during this run. Stored prices are unchanged.
6. **BSH: 2 AI rate-limit failures** (stored kept).
7. SAM 4607 labels do not say which of £450 and £500 is which (early or standard). The amounts are right.

Nothing was restored; nothing was changed.
