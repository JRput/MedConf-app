# AI row-count rule: check (18 Dec 2026)

Read-only. Branch pricing-map/ai-row-count 8993799 (`_ai_amounts_overused`). For every live (not archived) event of sources 58, 60, 51, 122, 66, 74, 17, 86, 21, 30, 7 and 50 I ran read_prices(MAPS[sid]) with the live AI, one event at a time, browser-rendered page plus plain fetch. Each event was read twice with the same cached AI answer: once with the rule and once with it switched off. I kept only the events where the AI reader ran. No DB writes, no GitHub settings, nothing on main.

## Counts
- Events read: 287 (BSH 17, ERS 31, EANM 42, BASL 9, BAPRAS 9, SAM 27, ESMO 67, ESGO 6, EURETINA 1, RCPE 25, RCEM 23, EAU 30). None failed.
- AI reads (a note starting "ai reader:"): **99**. BSH 17, ERS 31, BASL 9, BAPRAS 9, SAM 11, RCEM 2, EAU 20. None for EANM, ESMO, ESGO, EURETINA or RCPE.
- AI returned no rows: 76.
- AI rows used, same as stored: 2.
- AI rows used, different from stored: 19.
- **Rule fired: 2. Both were made up, so the rule was right on both. It blocked no good read.**

## Where the rule fired
| id | source | event | page | AI rows (without rule) | stored | verdict |
|---|---|---|---|---|---|---|
| 4511 | BSH | Exercise Immunology in CLL | "Delegate £0.00 per Attendee" (once) | Delegate · Member £0, Delegate · Non-Member £0 | Delegate · Delegate £0 | made up, rule right |
| 4311 | BSH | ST3 Mini Induction Workshop | "Delegate £0.00 per Attendee" (once) | Delegate · BSH Member £0, Delegate · Non-Member £0 | Member £0, Non-Member £0 (wrong, from run 2) | made up, rule right |

Note: with the rule, 4311 keeps its stored rows, which are the invented split from run 2. The rule stops new made-up rows but does not clean the old ones.

## AI reads that were used (rule did not fire), checked on the live page
| id | source | page says | AI rows | verdict |
|---|---|---|---|---|
| 3528, 3555, 6009 | BSH | BSH members £70/£50, non-members £140/£100 | same amounts, event name added to label | right (labels longer) |
| 6007 | BSH | £40 members, £80 non-members | same | right |
| 2505, 2507 | BSH | 4-row consultant/trainee grids | same as stored | right |
| 4250, 3610, 4408 | ERS | "Free for ERS members / €10 for non-members" | Member Free £0 + Non-member €10 | **right, and better than stored** (stored has only €10) |
| 4406 | ERS | "Free for ERS members / €10 for non-members" | only Member Free £0 | **incomplete: €10 non-member row missing** |
| 4314, 2670 | ERS | (same wording expected; not opened) | only Member Free £0 | probably incomplete, as 4406 |
| 3385 | BASL | list page; this meeting £350 per person | Registration · delegate £350 | right amount (same as stored) |
| 2761 | BAPRAS | £500 early bird, £550 thereafter | Early Bird £500, Standard £550 | right |
| 4025 | BAPRAS | candidate £250, observer £100 | same | right |
| 2763 | BAPRAS | £500 early bird, £550 thereafter | only Early Bird £500 | **incomplete: £550 missing** (stored has none) |
| 4606 | SAM | £350 | Delegate £350 | right |
| 4270 | SAM | £200 per course or £500 for all 3 | £200, £500 | right |
| 5983 | SAM | £350 FAMUS course, £600 both courses | £350, £600 | **right, better than stored** (stored has only £600) |
| 4607 | SAM | £450 early, £500 standard | same | right |
| 2192 | EAU | ORSI booking page: €3,540 standard fee (incl. VAT), EAU member discount | Standard fee €3,540 | right amount; member discount not read |

No AI read that was used gave a wrong amount. The faults are rows left out: ERS member-only reads (1 checked, 2 likely) and BAPRAS 2763. The row-count rule cannot catch these, because it looks for too many rows, not too few.

## Conclusion
The rule is safe to merge on this evidence. It fired twice, both on made-up BSH rows, and blocked no correct read in 99. Separate follow-ups:
1. The AI reader sometimes drops the second price in "X for members / Y for non-members" (ERS 4406) or in "£A early, £B thereafter" (BAPRAS 2763).
2. BSH 4311 still stores the invented split from run 2.
