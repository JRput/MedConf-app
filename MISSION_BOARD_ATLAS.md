# Mission board: Atlas + Near me, Phase 1

Plan: `UX_ROADMAP/ATLAS_PLAN.md` (§11–§12 binding; Play the year removed). Approved mockup (local only, real data, not in git): scratchpad `atlas-mockup/index.html` v2 (country filter, country pins zoomed out, teal-grey dark mode).
Owner go (2026-12-23): "amazing, proceed with phase 1 and building it into the localhost for review."
Owner decisions: OpenFreeMap tiles; public teaser (Phase 2); miles default + km; GeoNames download OK; database changes OK (dry run + undo each).

Baseline: branch `redesign/kinetic` HEAD `f471a06` (= origin/main + plan commits), clean except untracked `UX_ROADMAP/brand/`.

## Tickets

| id | tier | status | write set | evidence |
|---|---|---|---|---|
| A1 place data + map data function | foreman (DB) | DONE 2026-12-23 (APPLIED) | supabase/migrations/20261223000002_atlas_places(.sql, _rollback.sql), supabase_schema.sql; loader in scratch geo-scripts/load.py | dry runs: 279/281 places, 1,157/1,159 in-person events placed; sessions 111/125 places; atlas_data 2,101 events + 1,258 sessions (1.9 MB raw JSON → compact in the endpoint); anon refused, authenticated read-only |
| A2+A3 = ATLAS-B1 | opus | DONE `45048db` | medconf-website/src/app/atlas/**, src/components/atlas/** (shell), src/lib/atlas/** | |
| A4+A5 = ATLAS-B2 | opus | DONE `d5d51a2` | | |
| A4 popup / side panel / phone sheet + cards | | pending | src/components/atlas/** | |
| A5 filters, months, totals, online link, controls, Near me | | pending | src/components/atlas/**, src/lib/atlas/** | |
| R-ATLAS blind review | opus | FAIL (1 HIGH: Near me location reached the URL) + security bot 2 MEDIUM | none | rv-atlas/ in scratch |
| F-ATLAS fix wave 1 | opus | DONE `a8d203f` + `780671a`; re-check PASS_WITH_NOTES (MEDIUM reload-once fixed) | see ticket | rcheck in scratch |
| DB grant tidy | foreman | DONE (20261223000003 APPLIED) | | |

Owner review: localhost 3005 serves `780671a` (scratch owner-site14) — awaiting the owner.

## Phase 2 (owner go 2026-12-23: "proceed with phase 2")

Baseline: `redesign/kinetic` HEAD `b8fdc5f`, clean except untracked `UX_ROADMAP/brand/`. Also shipped before Phase 2 on the owner's asks: header/menu Atlas link (`1481c85`), "Back to Atlas" on event pages (`7c9b04d`).
Writers now: 2 Agent (T1, T2 in parallel; disjoint write sets).

| id | tier | status | write set | evidence |
|---|---|---|---|---|
| P2-DB atlas_preview() | foreman (DB) | DONE `b8fdc5f` (APPLIED 2026-12-24) | supabase/migrations/20261224000000_atlas_preview(.sql, _rollback.sql), supabase_schema.sql | dry run as anon: placed 1,192 / online 595 / unplaced 92 / 333 places / pin total 1,453 / 52 countries = signed-in Atlas default exactly; keys city,country,lat,lon,n only; 28 KB; anon atlas_data still 42501 |
| ATLAS-P2-T1 teaser + entry points | opus | DONE_WITH_CONCERNS (skill quotes grep-verified) | see ticket | tsc 0, vitest 2218, eslint 0 errors; leak check 0 event names in teaser HTML, /api/atlas 401; shots scratch p2t1-copy/shots |
| ATLAS-P2-T2 directory Map + Nearest + Atlas List | opus | DONE_WITH_CONCERNS `f46ee58` (skill quotes grep-verified) | see ticket | tsc 0, vitest 2218 pass, eslint 0 errors; headers checked on scratch :3012 |
| SEC-1 (security bot, MEDIUM) | — | queued for the P2 fix wave | NearestResults/ResultsList row links | Next Link prefetch of the Nearest rows would request /conferences/<id> of the visitor's nearest events (location inference): prefetch off for Nearest rows + guard test |
| R-P2 blind review | opus | PASS_WITH_NOTES (0 CRITICAL/HIGH; M1 cache, M2 teaser keyboard route, M3 course row date; L1–L9) | none | scratch rv-p2/REPORT.md |
| F-ATLAS-P2 fix wave | opus | DONE (items 2–12) + foreman applied the worker's domain patch for SEC-1 (EventRow/EventCardCompact opt-in privateLink; write set widened by the foreman, Level 2: in scope of the SEC-1 fix, default path unchanged) | see ticket + src/components/domain/EventRow.tsx, EventCardCompact.tsx | tsc 0, vitest 2245 pass, eslint 0 errors; teaser cached (2nd request ~10 ms vs 0.5 s); keyboard Places list walked; known gaps: sold-out flag not in atlas payload (Nearest can't show Sold out), client-nav Referer floor (L9 accepted) |

## Phase 3 (owner go 2026-12-24: "proceed with phase 3") — fullscreen only (Play the year removed, plan §12)

Baseline: `redesign/kinetic` HEAD `754802f`, clean except untracked `UX_ROADMAP/brand/`. Writers now: 1 Agent.

| id | tier | status | write set | evidence |
|---|---|---|---|---|
| ATLAS-P3-T1 fullscreen | sonnet | DONE `f17ad47` (skill quotes grep-verified) | see ticket | tsc 0, vitest 2261, eslint 0 errors; headless Chromium entered + left full screen; shots scratch p3t1-*.png |
| R-P3 blind review | opus | PASS_WITH_NOTES (M1 pending request after unmount; L1 toolbar shift after hydration — accepted, follows rule 3; L2 label + aria-pressed; L3 teaser layer names; L4 test gaps; L5 shot folder) DESIGN REVIEW: PASS_WITH_NOTES | none | scratch rv-p3/REPORT.md |
| F-ATLAS-P3 fixes (foreman, small) | foreman | DONE `423dd8d` (M1, L2, L3, L4) | fullscreen.ts, AtlasControls, AtlasTeaser, 3 tests | vitest 2262 pass, tsc 0, eslint 0 errors |

## A8 final review (owner go 2026-12-24: "run the final review and report back")

Baseline: HEAD after this commit; branch left main at `c2e3487`; main has since moved to `ae7aecf` (#32–#35 emails). Trial merge: one conflict, medconf-website/legal/privacy.md (to resolve at push time).

| id | tier | status | write set | evidence |
|---|---|---|---|---|
| A8-A acceptance / correctness / design | opus | FAIL: 3 HIGH (H1 Atlas card prefetch leaks area; H2 signed-in popup/panel/consent/search animate on keyboard; H3 western Europe pins overlap at 1440 — COUNTRY_CLUSTER_MAX_ZOOM 2), 4 MEDIUM (M1 pin sum vs total 22 % gap, note hidden on phones — owner call; M2 region lost on round trip; M3 month not carried to directory links + unplaced link opens whole list; M4 reload on every in-app entry), 6 LOW. Acceptance: 3,1 not met; 2,9,10 partly; 4–8 met. Foreman spot-checked H1–H3, M1, M4 in code: confirmed | report only | scratch rv-a8/A.md |
| A8-B security / privacy | opus (hq-security-reviewer) | FAIL: 1 HIGH (= A8-A H1), 1 MEDIUM (atlas_preview/atlas_data callable directly, uncached), 4 LOW (geo_norm grant + search_path, atlas_unplaced_cities granted to all signed-in, search_path pg_temp, fetch timeout) | report only | scratch rv-a8/B.md |

Status: HIGH findings reported to the owner. Owner go 2026-12-24: "proceed with fixing the issues you noticed and definitely fix any potential security issues. keep the note and show both numbers. use /hq-foreman". Planned on Opus (fix wave from an existing findings list; no planning consult).
Writers now: 1 Agent (F-A8) + foreman DB ticket (disjoint: supabase/** only; Level-2 deviation from "foreman never implements while workers work", same pattern as P2-DB).

| id | tier | status | write set | evidence |
|---|---|---|---|---|
| UK towns list (for L3) | foreman | DONE | medconf-website/src/lib/atlas/uk-towns.json | read-only export from geo_places: 1,924 GB towns ≥ 5,000 people, 55 KB |
| F-A8-DB2 UTC pin (automated security review of d7a16ad: caller time zone moved current_date → forced rebuilds / other-day copy) | foreman | DONE (APPLIED 2026-12-24) | supabase/migrations/20261224000002_atlas_cache_utc(.sql, _rollback.sql), supabase_schema.sql | dry run: before, Pacific/Kiritimati built generated=2026-12-25; after, every zone gets 2026-12-24 |
| F-A8 frontend fixes (H1–H3, M1–M4, L1–L6, sec L4) | opus | DONE_WITH_CONCERNS `d56f30c` (skill quotes grep-verified) | see ticket | tsc 0, vitest 2318 pass, eslint 0 errors; scratch build: /api/atlas 401, towns in own chunk; shots scratch fa8-copy/shots (1440 shows western Europe merged). Concerns: signed-in not browser-checked; 568-px-tall phones controls column vs top bar; /conferences carries the tiny towns loader via AtlasNearMe import |
| R-F-A8 blind re-review | opus | PASS_WITH_NOTES — every A/B finding FIXED; owner M1 met; SQL: no escalation, no poisoning, no deadlock. New LOW-1 stale route comment + LOW-4 rollback order → fixed by foreman (comments only). LOW-2 (back-to-back rebuild after try-lock; never concurrent) and LOW-3 (320×568: taller totals card meets the globe; fit uses fixed phone padding) → BACKLOG, told to the owner. DESIGN REVIEW: PASS_WITH_NOTES (filters drawer animates on keyboard: Radix/vaul, out of scope) | report only | scratch rv-a8/R2.md |
| F-A8-DB snapshot cache + grants (sec MEDIUM, L1–L3) | foreman | DONE (APPLIED 2026-12-24) | supabase/migrations/20261224000001_atlas_hardening(.sql, _rollback.sql), supabase_schema.sql | dry run (rolled back): atlas_data as authenticated and atlas_preview as anon byte-identical before/after; cached data 1.8 s → 0.16 s, preview 0.4 s → 0.03 s; stale rebuild under lock equal; anon refused atlas_data/cache_get/live builders/atlas_cache/geo_norm; authenticated refused cache_get/data_live/atlas_cache/atlas_unplaced_cities; undo script restores both outputs exactly. Live: anon read-write + read-only (GET path) both return 1,202/603/93/334 places; cache rows data 1.9 MB, preview 28 KB |

## Lessons Captured
