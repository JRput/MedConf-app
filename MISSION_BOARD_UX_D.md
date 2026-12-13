# Mission board — UX Brief D: CPD log + subscribable calendar (2026-12-12)

Brief: `UX_ROADMAP/BRIEF_D.md` (+ `UX_ROADMAP/README.md` standing checklist). Owner go 2026-12-12 evening, after wave OB (Brief F) closed with no CRITICAL/HIGH open. Constraints (owner): website and new tables only — no change to the scraper, remediator, data_contract.py, workflows or conferences/pricing_tiers data; the nightly monitoring week must not be disturbed. New personal data → privacy.md (+ cookies.md if anything stored) in the same change. Owner-only RLS; new tables in delete_my_account(). Feed exposes only the user's own saved events behind a revocable secret link — never fees or other users' data. Auth flows tested on `next build && next start`. One focused review → deploy → live check signed in (log an attended event, add a manual entry, export PDF + CSV, subscribe in one calendar app).

Planner: Opus. Principles arm=OFF. Baseline main `9f2b096`; owner files untouched (mddus.json, DIFFICULT_SOURCES.md, UX_ROADMAP/{BRIEF_C,DOMAIN_SWITCH,README}.md, learned_patterns.json).

## Standing checklist (README)
- [ ] Legal moves with the code (privacy.md / cookies.md, last_updated)
- [ ] Database: migration + rollback + dry run, applied with apply_migration.py, mirrored in supabase_schema.sql
- [ ] Access: RLS on every new table, owner-only via auth.uid(); anon only through a bounded SECURITY DEFINER function
- [ ] Account deletion covers the new tables (+ checks)
- [ ] Gate: /cpd classified in gate.ts with tests; robots.ts (/api disallowed)
- [ ] Auth-state changes tested on next build && next start
- [ ] Analytics: nothing personal to GA
- [ ] UI: light/dark, 390 px + desktop, focus visible, empty/loading/error states, plain UK English
- [ ] Tests: vitest + tsc + lint
- [ ] Workflows untouched
- [ ] Secrets never in files
- [ ] Screenshots reports/ux/D/
- [ ] Docs: CLAUDE.md + board closed

| id | tier | task | write set | status |
|---|---|---|---|---|
| D1 | opus | DB: cpd_entries, cpd_prompt_dismissals, user_profiles.cpd_year_start_month, calendar_feed_tokens, calendar_feed_events(), token RPCs, delete_my_account extension; migration + rollback + dry run + schema mirror | supabase/migrations/20261213000000_cpd_log_calendar_feed*.sql, supabase/migrations/dry_run_20261213_cpd.sql, supabase_schema.sql | dispatched |
| D2 | sonnet | /cpd page (year modes, totals, list, edit/delete, manual add form, reflection autosave), gate, CSV export | medconf-website (cpd lib + /cpd + tests) | pending (after D1) |
| D3 | sonnet | entry points: event page "I attended", /saved "Did you attend?", dashboard "Log your CPD", Navbar + footer | medconf-website (those components + tests) | pending (after D1) |
| D4 | sonnet | PDF export (lazy-loaded lib) + calendar feed route + /calendar subscribe panel + reset | medconf-website (pdf + api/calendar + calendar page + tests) | pending (after D1) |
| D5 | foreman | privacy.md (+ cookies.md check), CLAUDE.md, screenshots, review, deploy, live check | legal/*.md, CLAUDE.md, reports/ux/D/ | pending |
- D1 DONE (opus) → dry run on production rolled back OK → migration 20261213000000 APPLIED; committed 43c8050.
- D2 / D3 / D4 DONE (sonnet, parallel; shared src/lib/cpd/types.ts written by the foreman first). PDF library: jspdf 4.2.1 + jspdf-autotable 5.0.9 (MIT, maintained; ~133 KB gz, lazy chunk only on export). privacy.md (foreman). Suite: vitest 948, tsc clean, lint 0 errors, build OK. Committed 81799ae.
- E2E with throwaway QA accounts on production auth: BLOCKED by the auto-mode classifier (creating accounts in production) → not worked around; signed-out checks on the production build: /cpd + /calendar → 307 /auth/login?next=…; feed unknown / malformed / traversal → 404; robots Disallow /api.
- Focused review D-R1 (opus): **FAIL** — B1 attendance prompts never appear after an event (nightly archive + archived-hidden views/RLS; 40/51 saved events archived), B2 details save wiped prompt-entered points; M empty feed 404; L dates, paging. Fix wave D-FX1 (opus): `my_attendable_events()` (migration 20261213000001, dry run OK, APPLIED), EntryCard re-sync, `calendar_feed_token_exists()` → empty VCALENDAR, date bounds, paged reads. vitest 967. Committed e2b439c. Re-verify D-R2: **PASS_WITH_NOTES**.
- Automated security review ×2: archived rows readable by saving any id (saved_conferences INSERT accepts any conference id) → 20261213000002 (archived only when ended and saved while live) → saved_at client-settable → 20261213000003 BEFORE INSERT trigger stamps now() for non-service requests (dry runs with a back-dated insert OK). Both APPLIED; pushed 60b1ba5; production: /cpd → login redirect, unknown feed → 404.
- OPEN: signed-in live check on medconf.vercel.app (log attended, manual entry, PDF + CSV, subscribe in a calendar app) and D12 screenshots — need the owner's sign-in (or permission for throwaway QA accounts).

## Wave D2 — owner answers 2026-12-13
(1) signed-in check: owner's reviewer in the owner's browser (no accounts, no saved session). (2) feed keeps past saved events for 12 months. (3) "I attended" for a specific past session of a hub course (snapshot that session's date + place). (4) PDF covers ł / Greek / Chinese (embedded font; /cpd bundle size). (5) widen the whole-event cancellation match ("Unfortunately / We regret (that) / We are sorry (but/to announce) … this event/course/conference has been cancelled/postponed"; "If …" or refund/policy wording never); kept-live cancellation notices listed in the nightly report; tests both ways. (6) DB date check 1990–2100 on cpd_entries; page the logged/dismissed lookup. One focused review → deploy → report → STOP.
Evidence for (3): course_sessions past rows = 34 (latest 2026-12-12) vs 1248 today/future → the nightly hub sync drops past sessions (CLAUDE.md "course sessions are synced (past dropped …)"); history must be captured from now on.
Baseline main d55241c.

| id | tier | task | write set | status |
|---|---|---|---|---|
| D2-T1 | opus | migration 20261213000004: feed 12 months past (archived only if saved while live), cpd_entries date CHECK, course_session_history + BEFORE DELETE trigger (past sessions), RPC course_sessions_attendable(p_conference_id) + dry run | supabase/migrations/20261213000004*, dry_run_20261213e*, supabase_schema.sql | dispatched |
| D2-T2 | sonnet | PDF Unicode font (lazy) | medconf-website/src/lib/cpd/pdf.ts (+test), medconf-website/public/fonts/**, package files if needed | dispatched |
| D2-T3 | opus | cancellation wording + nightly report of kept-live notices | medconf-scraper (llm_agent.py cancel helpers, scraper.py flag, main.py / source_health_report.py reporting) + tests | dispatched |
| D2-T4 | sonnet | website: hub session picker "I attended a session", paged logged/dismissed lookup, feed copy | medconf-website src/lib/cpd/{from-event,use-attendance}.ts, src/components/event/AttendedButton.tsx (+ new picker), calendar SubscribePanel copy, tests | pending (after T1) |
- D2-T1..T4 DONE + committed (90e62ac data migration 20261213000004 APPLIED after a rolled-back production dry run; effc7ab PDF fonts; dd38708 session picker; 14a2ed3 cancellation wording + reporting). Focused review D2-R1 (opus): **FAIL** — B1 conditional / past-edition sentences ("… will be cancelled if insufficient bookings", "was cancelled last year") archived live events (wording widening; restore tool used the raw regex); B2 "This event has been cancelled. Refunds will be issued" kept live (refund test on the whole banner, not per sentence). HIGH: plain "postponed" archived; another event's notice archived this one. MEDIUM: cancelled events re-entering the feed / attendable lists after their end; flag field collision with archive_kept_unlisted. Not deployed (local commits only).
- Fix wave: D2-FXA (opus, scraper) + D2-FXB (sonnet, migration 20261213000005 + website LOWs). FXB migration: ⚠ foreman slip — the dry run FAILED on a test-harness grant (temp tables unreadable by the test roles) but `apply_migration … | tail -2 && apply_migration <migration>` applied the migration anyway (pipe hid the exit code). Dry run fixed (GRANT SELECT on its temp tables) and re-run against the applied state: exit 0, all asserts pass. Lesson: never chain `&&` after a pipe without `set -o pipefail`.
- D2-FXA (opus) + foreman sub-event title rule committed 415cbc1 (6575 passed; live scan 0 changes). Re-verify D2-R2 (opus): earlier findings CLOSED, but **FAIL** on new HIGHs in the same heuristic: real cancellations left live with NO flag ("… cancelled as the venue is no longer available", "… cancelled and will not go ahead", "CANCELLED - This event will no longer take place"); still-on events archived ("cancelled and will now take place online", "cancelled at the Leeds venue only", "cancelled for non-members"); restore tool disagreeing with the nightly rule (sub-event check missing). **Retry rule 5 → STOPPED on the cancellation wording:** reverted 14a2ed3 + 415cbc1 (c1426de, d05e332); the scraper is byte-identical to d55241c for llm_agent/scraper/main/source_health_report/unarchive tool (production behaviour unchanged). Recommendation for the owner in the report.
- Session picker: client dedupe now keys on date + time + venue + city (18caa67; multi-centre sessions never merge). vitest 993, tsc, lint 0 errors, build OK; scraper 6249 passed.
- DEPLOYED main 18caa67 (Vercel): /fonts/NotoSans-Regular.ttf 200, /cpd → login, unknown feed 404. Migrations 20261213000004 + 000005 applied. Signed-in check: owner's reviewer (owner answer 1).
