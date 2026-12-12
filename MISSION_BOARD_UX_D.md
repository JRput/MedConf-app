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
