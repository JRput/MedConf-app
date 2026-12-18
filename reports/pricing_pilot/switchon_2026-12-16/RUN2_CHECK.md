# Second live run of the new pricing method: check (18 Dec 2026)

Read-only. Run: scrape-daily 50246277426 (07:13 to 08:01 UTC, head 123b272, includes the free-label check). Sources: group job logs, the database read at about 11:20 UTC, compared with the state after run 1 (RUN1_CHECK.md) and with tiers_before_all_events.csv. Nothing was restored, approved or changed.

## Groups and why the run failed

All groups holding the 11 sources finished every source. Group results: A, B, F, G, I and N succeeded. E, F2 and G2 failed because of other sources: 37 ACPGBI, 53 and 45 (in D) found no event cards, and 69 ERA was blocked by anti-bot. The coverage gate failed on the same 16 stale-row regressions as yesterday, none of them on the 11.
RCEM's listing was reachable today: 22 events found.

## What the new method did, per source

| source | reads | complete | incomplete (stored kept) | main reason for incomplete |
|---|---|---|---|---|
| RCEM 7 | 22 | 21 | 1 | - |
| ESMO 17 | 48 | 6 | 42 | no prices parsed at the fee subpage (again) |
| ESGO 21 | 1 | 1 | 0 | - |
| RCPE 30 | 6 | 5 | 1 | - |
| EANM 51 | 23 | 0 | 23 | booking page esmit.eanm.org does not name the event (again) |
| BSH 58 | 8 | 3 | 5 | booking link not found |
| ERS 60 | 20 | 3 | 17 | AI found no prices |
| BAPRAS 66 | 3 | 1 | 2 | AI found no prices |
| SAM 74 | 12 | 9 | 3 | booking link not found |
| EURETINA 86 | 1 | 0 | 1 | - |
| BASL 122 | 7 | 0 | 7 | AI found no prices |

No AI rate-limit errors. The "AI found fewer" guard (map_ai_fewer) fired once: RCEM 593 (0 of 4), stored prices kept.
**Free-label check:** no row anywhere has a label saying free with a price above 0. On ERS the check removed the wrong row, but see problem 1.

## Events whose stored prices changed in run 2 (live on the site)

| id | source | event | before (after run 1) | after run 2 | live page | verdict |
|---|---|---|---|---|---|---|
| 3610, 4250, 4408 | ERS | Airway diseases; Optimising patients; Who is fit for surgery | "Fees · Free" €0 | only "€10 for non-members" €10 | "Free for ERS members / €10 for non-members" | **partly wrong**: the free member price is gone, so the site now shows only €10 |
| 4351 | SAM | SAM Ultrasound Course, 5 May 2027, Liverpool | SAM Members £100, non-SAM members £200 | only "SAM Members" £200 | £100 SAM Members, £200 non-SAM members | **wrong**: £100 lost and £200 given the members' label |
| 6062 | RCPE | Liver for the Generalist | none | 6 rows: Standard Fee £145, £95 member, £95 AHP, £45 retired, £0 LMIC fellow, £0 student | the same 6 | right (corrected 18 Dec: the £145 row was stored; my listing showed only the first 5 rows) |
| 4311 | BSH | ST3 Mini Induction Workshop | Delegate £0 | Member £0, Non-Member £0 | Delegate £0.00 | amounts right; the member split is invented |
| 4511 | BSH | Exercise Immunology in CLL | Delegate £0 | "Delegate · Delegate" £0 | Delegate £0.00 | right (label only) |
| 6007 | BSH | IMT Day London 2027 | £40 / £80 | same amounts, new labels | £40 members, £80 non-members | right |
| 3135 | SAM | FAMUS and RCEM POCUS, Cambridge | £360 | £360 "Course Cost" | £360 | right (label only) |
| 4607 | SAM | BSE Level 1 Echo Course | £450 / £500 "Clinician" | £450 early / £500 standard | £450, £500 | right, labels now say which is which |
| 4606 | SAM | Focused Heart and Lung Ultrasound | £350 | £350 (label tweak) | £350 | right |

The 8 changes from run 1 are still as they were (see RUN1_CHECK.md).

## Held by the brake (not live)

- **RCEM 7: 18 pricing changes held** (live 23, limit 4).
  - 16 are label-only changes with the same amounts, such as "Member student / retired · £95 · standard". Several labels now carry the amount or "Standard", so they are slightly worse.
  - Annual Conference 2026 Boxset and EMSAS Conference 2026 are regrouped as "On-demand fees · Member · …" and "Virtual Conference · …".
  - Nothing to gain by approving. Rejecting keeps today's correct prices.
- No other pricing changes for the 11 are waiting. The other 161 held changes are on other sources and fields (venue, city, course sessions).

## Problems for a decision

1. **ERS (live):** 3 webinars now show "€10 for non-members" only, and the free member price is gone. The free-label check drops the wrong row instead of keeping it at €0. A fix would keep "Free for ERS members" at €0 rather than drop it. Rows replaced in this run are in quarantine for 30 days.
2. **SAM 4351 (live, wrong):** this shows SAM Members at £200. The page says £100 for members and £200 for non-members. The previous rows are in quarantine (2 rows) and can be restored.
3. RCPE 6062: corrected 18 Dec. All 6 rows, including the £145 standard fee, are stored and right. My first version wrongly said £145 was missing.
4. **RCEM: 18 held label-only changes.** Suggest rejecting.
5. **ESMO 42/48 and EANM 23/23 incomplete again** (stored kept, so nothing is lost).
