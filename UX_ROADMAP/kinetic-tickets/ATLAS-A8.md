# ATLAS-A8 — final independent review of the whole Atlas (before any push)

TASK: Review the whole Atlas as built on branch `redesign/kinetic` (Phases 1–3: the /atlas page, the public teaser, the directory Map button + Nearest sort, Back to Atlas, full screen, the three database migrations) against its plan, UX_ROADMAP/ATLAS_PLAN.md, and the owner's standing rules below. The change under review is `git diff c2e34873..HEAD` (c2e34873 = where the branch left main; saved as a file at /private/tmp/claude-501/s/775843319550/scratchpad/rv-a8/branch.diff, file list in files.txt beside it). Earlier tickets and review records for the Atlas are in UX_ROADMAP/kinetic-tickets/ (ATLAS-B1, ATLAS-B2, F-ATLAS, ATLAS-P2-T1, ATLAS-P2-T2, F-ATLAS-P2, ATLAS-P3-T1); read them for intent, but judge the code as it is now.

THE PLAN'S ACCEPTANCE CHECKS (ATLAS_PLAN.md §11), each graded MET / NOT MET / NOT CHECKABLE HERE with evidence:
1. pin numbers add up to the in-person + hybrid total on screen for every filter combination;
2. that total equals the directory list with the same filters (online and unplaced shown separately);
3. London and western Europe readable at start zoom;
4. a selected pin is never behind the panel;
5. a copied URL restores the same view;
6. Escape closes the top-most layer (one at a time);
7. nothing spins or flies under reduced motion;
8. the map library loads only on /atlas;
9. works on a real phone (390 px layout, 44 px targets, bottom sheet) — real-device checks are NOT CHECKABLE HERE, but the layout code is;
10. unmatched cities and online events are counted and visible.

OWNER'S STANDING RULES (any breach is at least HIGH):
- Signed-out visitors never see fees, CPD points, exact deadlines, venues, booking links, event names or ids. The teaser gets only places and counts from `public.atlas_preview()`; `atlas_data()` and `/api/atlas` refuse signed-out callers.
- A visitor's location (Near me, Nearest sort) never leaves the device: not in the URL, storage, requests, prefetches, Referer, logs or analytics.
- Admin-only flags stay admin-only; profiles are never visible to signed-out visitors or search engines.
- No glow, aurora, gradient text, glass or sparkles. Keyboard actions never animate; reduced motion is honoured.
- Legal pages: any new supplier (OpenFreeMap tiles, GeoNames data), data or storage is named in medconf-website/legal/privacy.md / cookies.md.
- The scraper, remediator and all pricing logic are untouched (only how prices are DISPLAYED may change).
- The repo is public: no secrets, keys or database URLs anywhere in the diff.

EXPECTED OUTCOME: a report at /private/tmp/claude-501/s/775843319550/scratchpad/rv-a8/<lens>.md. Line 1 `Verdict: PASS | FAIL | PASS_WITH_NOTES — ATLAS-A8 (<lens>)`. Then the acceptance table (lens A only), then findings ranked CRITICAL / HIGH / MEDIUM / LOW, each with file:line, a concrete failure scenario and a fix. Verify each finding before reporting it (no false alarms). Then "What's solid", then `NOT CHECKED: <list or none>`.

MUST NOT: never edit, write (except your own report), commit, push or run `next build` in the repo; never change the database (read-only SQL only, and only if your tools allow it); never print database URLs or keys; never sign in on anyone's behalf; never spawn subagents. At the end `git status --porcelain` must be unchanged and HEAD must be the commit you started on.

DECISION AUTHORITY: you grade; you never fix. Owner decisions recorded in ATLAS_PLAN.md §9–§12 are not findings unless the code breaks them.

Lenses:
- **A — acceptance, correctness, UX/design** (opus, general-purpose): the acceptance table; React/MapLibre correctness (effects, cleanup, stale closures, memory, WebGL context loss); filter/count parity with the directory; URL round-trip; keyboard and screen-reader paths; the review skills /Users/Sushil/.claude/skills/ui-ux-pro-max/SKILL.md and /Users/Sushil/.claude/skills/emil-design-eng/SKILL.md. You may run `cd medconf-website && npx tsc --noEmit -p . && npx vitest run && npx eslint .`, and look at the signed-out site already running at http://localhost:3005 (do not stop or restart it).
- **B — security and privacy** (opus, hq-security-reviewer, read-only): the standing rules above; the three migrations (SECURITY DEFINER functions, search_path, grants, what anon can execute and read); /api/atlas and /api/directory (auth, caching headers, what each returns); the teaser page and its cache; Permissions-Policy headers; location handling end to end; prefetch / Referer / link leaks; secrets in the diff.
