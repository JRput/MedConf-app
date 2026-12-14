# Mission board — crash recovery 2026-12-14 (session cut ~13:15 UK)

Foreman: Opus (no Fable/Astra — not requested). Principles block arm=OFF (no flag file) → no record/complete.
Baseline: main 343538a (= origin/main after the §4 push at ~16:35 UK). Owner-dirty files untouched:
Conference_masterlist/wave1d/mddus.json, DIFFICULT_SOURCES.md, UX_ROADMAP/{BRIEF_C,DOMAIN_SWITCH,README}.md,
reports/remediation/learned_patterns.json (+ untracked reports).

## Step 1 — state found (read-only)
| item | state |
|---|---|
| origin/main before recovery | 1c02060 (Brief E §2 merge) — Vercel production READY on 1c02060 |
| local main | 343538a = +3 commits (E4 3c758c8, E4-FX1 f232ae0, merge 343538a) — never pushed before the crash |
| e4-fix worktree (../medconf-e4, 55a1067) | old pre-rebase stack; its 14 E4 files are byte-identical to 343538a except legal/privacy.md (main carries the merged E1–E4 wording). Nothing only-local. |
| other worktrees | no uncommitted tracked changes; their unpushed commits are pre-rebase copies of work already on main |
| migrations 20261213000008 / 20261214000000 / 000001 / 000010 | all APPLIED (objects present in production, read-only check) |
| ACPGBI reader FX2 fece4eb | on origin/main; final review ACP-R3 NOT run |
| main-tree node_modules | held x64-only native binaries (rollup / lightningcss) on an arm64 Mac → `npm ci` (untracked only) |

## Tickets
| id | tier | task | write set | status |
|---|---|---|---|---|
| R-E4 | foreman | §4 checks on main (vitest 1609/1609, tsc 0, lint 0 errors, build OK) → push 343538a | — | pushed; deploy check pending |
| R-T1 | opus | ACP-R3 blind final review of the ACPGBI price reader (ddfee48 + 5b3b83e + fece4eb) | none (read-only) | dispatched |
| R-T2 | opus | Q1 other likely-wrong prices: page checks, cause, repair dry run | worktree: tools/repair_nonticket_tiers.py, test, reports/pricing/q1_* | dispatched |
| R-T3 | sonnet | Q2 brake: drop the 20 % condition (> 3 only) | worktree: database.py brake constants/helper, main.py/scraper.py text, brake tests | dispatched |
| R-T4 | opus | Q3 tile counts + Q4 public pages = 10 events + count + blurred rows | worktree: website + new migration(s) (NOT applied) | dispatched |
| R-T5 | sonnet | Q5 red coverage gate on run 49125099514 — evidence | reports/coverage/q5_* only | dispatched |

## Log
- R-E4 DEPLOYED: Vercel production READY on 343538a; live /auth/login and /auth/signup carry no Google/LinkedIn/oauth markup (flags OFF proven from the served HTML — the Vercel env API is 403 for this token); / and /specialties/cardiology 200, /conferences 307. Screenshots from the crashed session were not found anywhere on disk → R-T6 (sonnet) re-takes them into reports/ux/E/e4/.
- Wave 1 dispatched in parallel (disjoint write sets): R-T1 opus (read-only main tree), R-T2 opus (worktree), R-T3 sonnet (worktree), R-T4 opus (worktree), R-T5 sonnet (report only), R-T6 sonnet (reports/ux/E/e4 only).
- R-T6 DONE (sonnet) verified: 13 PNGs + README in reports/ux/E/e4/ (flags OFF = live, flags ON = local build with value "on" — the flag expects exactly "on", not "1"); login-on-1440 viewed: Google + LinkedIn buttons above the terms notice, "or use your email" divider; main tree tracked files unchanged, scratch worktree removed.
- R-T5 DONE (sonnet) → reports/coverage/q5_run_49125099514.md. Foreman check: the coverage-check log (job 151126172200) lists ONLY freshness regressions (17 sources / 33 rows "not re-read for > 10 days", SCCM 52 = 11 rows max 70.7 d); no metric line red (metric drops turn red only on 2 consecutive reports; 13 Dec was the first). Venue −7.2 pp: quarantine copies on the nulled in-person rows (foreman query: location_city_as_venue 101 events, location_notice_value 7, …) → correct rule removals. Freshness is absolute → a baseline refresh does NOT clear it. Red G2 = ERA 69 blocked 3 runs; H = ARRS 78 member-gated (known).
  Decision (Level 2, foreman): refresh the baseline because the drops are correct removals — but AFTER the Q1 price repair is applied (so its correct removals are in it) and after the 14 Dec run (49333906461, in progress, already checked out the old baseline). Freshness tail (SCCM off-listing rows, ARRS/ERA blocked, CRF/BESS/BTS/ASGBI detail reads) = owner follow-up, not fixed tonight.
- R-T3 DONE_WITH_CONCERNS (sonnet) 0519ba0 + foreman 396b1d2 (3 stale "20 %" docstrings/comments: tools/held_changes.py, tools/unarchive_listing_drops.py, test fix3). Foreman diff review: trip = n > 3 only; cancel_brake_limit removed, meta limit = 3 (shape unchanged); no other caller. Suite 8032 passed; brake + single-writer 108 passed. Level 2 accepted: a failed LIVE-COUNT read no longer holds a lone label (the owner's rule no longer uses the live count); failed reads of stored/held labels still fail closed via bctx["error"]. Merge to main waits until R-T1 (read-only review of the main tree, HEAD must stay 343538a) returns; must be pushed before the 01:41 UTC scrape.
- R-T1 ACP-R3 **FAIL** (opus) → docs/reviews/acp-r3-2026-12-14-acpgbi-price-reader.md: HIGH-1 synonyms of the #2880 qualifier ("single day", "for the weekend", "daily rate", …) still store drifted pairs (same as pre-fix); MEDIUM-1 page-wide verdict refuses ordinary pages (fixtures with a result 44 → 28; ACEP/RCSEng genuine fees lost); MEDIUM-2 pre-existing; LOW-1/2. Retry rule 5 → STOP the ACPGBI track: no FX3, no ACPGBI re-read (owner instruction "if it fails, stop and report"). FX2 stays live: not worse than pre-fix on wrong data; over-refusal stores nothing (remediator insert-if-empty never deletes). Mutation backstop clean (HEAD 343538a, tracked dirty set unchanged).
- R-T3 MERGED cf48d88 (after R-T1 returned).
