# Mission board — UX Brief A: quick fixes and data hygiene (2026-12-04)

Brief: `UX_ROADMAP/BRIEF_A.md` (owner approved 2026-12-04; binding decisions + standing checklist in `UX_ROADMAP/README.md`). Foreman = session model (no Fable/Astra consult: decomposition fixed by the brief). Workers `model: sonnet`; blind reviewer `model: opus`; then `/adversarial-review` + `/proof-check`. PRINCIPLES arm OFF (no flag file).

**Baseline:** main `0af8f67`; tree clean apart from the owner's files (`Conference_masterlist/wave1d/mddus.json`, `reports/remediation/learned_patterns.json`). Brief's "current state" claims were checked against `81b6827`; only fixture/test files changed since → still current.

## Grounding (CTDD step 0, as-built verbatim)
- Notifications: `supabase_schema.sql:268` table has `conference_id INTEGER` (single) and no array; `fire_specialty_alerts.py` inserts ONE batched row per user (`_format_title`, `_format_body`), ids not stored.
- Price buckets: `directory-query.ts:123` `classifyPriceBucket` free/<100/<300/over-300 on raw `price_from`; SQL twin in `20261002000000_directory_query_layer.sql:249-259`; `PriceFilter = 'free'|'under-100'|'under-300'|'any'`.
- Country: view already exposes a heuristic `country_guess` ('uk'|'international', `20261002000000:69-116`) and the UI has a UK/International radio (`FilterControls.tsx:213-233`) — Brief A §4.6 replaces the heuristic with canonical `conferences.country` + `region` and adds Online.
- Sort: `DirectorySort = 'date'|'newest'|'price'` (`directory-query.ts:31`, `SortMenu.tsx`); `search_vector` tsvector exists (`20261002000000:26`).
- Onboarding: two steps (specialty, grade) `onboarding/page.tsx:55`; dashboard greeting `page.tsx:116` uses first name or 'Your dashboard' — the "Welcome back, Dr" wording must be re-verified on the live build by T8.
- Society count: `DirectoryClient.tsx:125` `Object.keys(SOCIETIES).length` (static map) vs `home_preview()` distinct live societies.
- Degree-rule precedent: `extractors/degree_rule.py` ⇄ `public.is_degree_title` with `test_degree_type.py` loading the SQL file.
- Region: 29 extractor modules carry their own region tables; `database.py` passes `region` through untouched; no `country` column on `conferences`.

## Contracts fixed by the foreman (tickets implement, do not redesign)
- `conferences.is_non_clinical boolean NOT NULL DEFAULT false` maintained by a BEFORE INSERT/UPDATE trigger calling `public.is_non_clinical(p_title text, p_specialty text, p_event_type text)`; Python twin `extractors/non_clinical_rule.py`.
- `conferences.country text` (English short name) + canonical `conferences.region` (12 UK regions; elsewhere state/province only when certain); vocabulary file `medconf-scraper/data/location_vocab.json` mirrored by `medconf-website/src/lib/taxonomy/regions.ts`.
- `public.fx_rates(currency text primary key, rate_to_gbp numeric not null, fetched_at timestamptz not null, source text)`; bands free / under-100 / 100-300 / 300-500 / over-500 / unknown on GBP-equivalent of the lowest tier; Python `price_bands.py` ⇄ TS `src/lib/price-bands.ts`.
- `notifications.conference_ids integer[]` nullable.
- Shared SQL surfaces (`directory_events` view, `directory_facets`, `home_preview`) are edited ONLY by T5 after wave 1 lands. Workers in wave 1 write their own migration files and never touch `supabase_schema.sql` (foreman merges).

## Tickets
| id | tier | scope | status | write set | evidence |
|---|---|---|---|---|---|
| T1 notifications §1 | sonnet | `conference_ids` migration + alerts job writes ids + non-clinical exclusion contract + website hide-if-none-live + cleanup tool dry-run | DONE_WITH_CONCERNS — 7 py + 5 vitest; alerts now page past the old 50-row cap; cleanup dry run: 104 rows scanned, 28 stale (2 junk + 26 dead) across 2 users; A1.3 awaits `--apply` | listed in ticket | report |
| T2 non-clinical §2 | sonnet | Python rule ⇄ SQL fn/column/trigger/backfill migration; equivalence test; dry-run report (20+20 sample) | DONE — 70 tests; live: 1,892 events, 188 caught (173 specialty parent + 15 keyword-only), 0 clinical false positives in the keyword set; Postgres regex syntax unverified until the dry run | listed | report |
| T3 location §4.1–4.3,4.5,4.9 | sonnet | `location.py` + gazetteers + `country` migration + `database.py` hook + repair tool dry-run + coverage metrics + `regions.ts` equivalence | DISPATCHED | listed | report |
| T4 fx §5.1–5.2 | sonnet | `fx_rates` migration + ECB fetch script + weekly workflow + band functions (Py ⇄ TS) | DONE — 14 py + 14 ts tests; ECB dry run 2026-12-04 (USD 0.7723, EUR 0.8341, SGD 0.5957); cron Mon 05:37 UTC; vitest only picks up `src/**/__tests__/**` | listed | report |
| T7 descriptions §7 | sonnet | boilerplate reject list (shared) + duplicate-description scan report | DONE — root cause esmo.py:704 generic 'congress' keyword accepts the marketing paragraph when the title token is < 5 chars ('Asia'); 12 pattern families; scan 21 groups ≥ 5; repair dry run 142 rows incl. 881 | listed | report |
| T8 name §3 | sonnet | onboarding name step, dashboard prompt, greeting | DONE_WITH_CONCERNS — 3-step onboarding, NamePrompt card, `greetingFor` strips titles; 'Dr' root cause = settings placeholder 'Dr Jai Rajput' + first-word greeting; cookies.md key added, last_updated 4 Dec 2026; build/tsc blocked by T1's in-progress files (re-run after wave 1) | listed | report |
| T5 data layer | sonnet | view/facets/home_preview migration (is_non_clinical, country/region/online, GBP bands, relevance+deadline sort) + dry run + `supabase_schema.sql` | PENDING (after wave 1) | | |
| T6 website directory §2.3–2.4, §4.6, §5.3, §6, §8 | sonnet | filter toggle, All/UK/International/Online, 5 bands, Relevance/Deadline sort, live society count | PENDING (after T5) | | |
| T3b no-city extractors §4.4 | sonnet | RCGP/RCPCH/EANM/Resus venue parsing after the dry-run shows what remains | PENDING | | |
| T9 mobile §9 | sonnet | 390×844 Playwright screenshots (prod build), fixes/deferrals | PENDING (last) | | |
| V1 blind review | opus | original tickets verbatim | PENDING | read-only | |
| gates | — | `/adversarial-review` → `/proof-check`; legal check; CLAUDE.md; baseline refresh; workflow run ids | PENDING | | |

## Standing checklist (README) — tick at close
- [ ] Legal moves with the code (fx_rates: no personal data; ECB = new supplier? — a public data download, no personal data → privacy.md unchanged unless a reviewer disagrees; record)
- [ ] Migrations with rollback + dry run, applied via `apply_migration.py`, reflected in `supabase_schema.sql`
- [ ] RLS on `fx_rates`; anon nothing
- [ ] `delete_my_account()` — no new per-user table in A
- [ ] Gate/robots unchanged (no new routes in A)
- [ ] Auth-state changes tested on `next build && next start` (onboarding step)
- [ ] Analytics: nothing personal
- [ ] UI: light/dark, 390 px, focus, empty/loading/error, UK English
- [ ] Tests: vitest + tsc + lint; scraper suite
- [ ] Workflows: new fx cron off :00; scrape/remediator matrices untouched
- [ ] Secrets: none in files
- [ ] Screenshots under `reports/ux/A/`
- [ ] Docs: CLAUDE.md + board closed

## Log
- 2026-12-04 — board opened; grounding read; wave 1 (T1, T2, T3, T4, T7, T8 — six sonnet workers, provably disjoint write sets) dispatched.
- 2026-12-04 — T4 DONE. Note for other tickets: vitest config includes only `src/**/__tests__/**` — T1/T3/T8 test paths must sit in a `__tests__` folder (foreman to check their reports). Legal: ECB public statistical data, no personal data → no privacy.md supplier line (foreman agrees; CLAUDE.md §5a is about personal data/suppliers processing it).
- 2026-12-04 — T7 DONE (80 tests). Foreman decision on the 142-row repair: the brief says 'do not mass-edit — report for the next mission unless the fix is a reject-list addition'. The reject list is in; the APPLY is scoped to A7.1 — row 881's ESMO-marketing family only (tool gets an `--ids`/`--pattern` restriction in the fix wave if missing). The other ~140 junk descriptions (RCEM nav text 41, ERS network-error 23, lorem ipsum, CSS leaks, sign-in repeats…) are reported for the OWNER to approve as a batch — they are unambiguous junk, so recommending approval.
- 2026-12-04 — T8 DONE_WITH_CONCERNS (7 vitest). Level 2 recorded: prompt is a card; /settings allows an empty name so nameless users can save other fields. Build/tsc/lint to be re-run by the foreman once T1 lands; lint error at `ReminderPanel.tsx:88` (`set-state-in-effect`) is NOT from this wave — check whether pre-existing on main.
- 2026-12-04 — T1 DONE_WITH_CONCERNS. ORDERING RULE: apply `20261204000000` (conference_ids) AND `20261204000001` (is_non_clinical) BEFORE pushing — the 02:29 UTC alerts cron queries `is_non_clinical`. Notes: bell/page compute counts from the newest 200 rows (was exact head count); 'dead' = none of the named events live (archived counts as dead, per brief); exact-name matching splits on ', '.
- 2026-12-04 — T2 DONE. OWNER NOTE: the specialty route hides a few clinical-looking titles tagged `leadership-management` by their source (MIMMS Team Provider 1172, 'Communication skills for PACES' 464, 'Update in medicine - Bristol 2027' 1571) — a source/taxonomy tagging question, not a rule bug; listed in the report.
- 2026-12-04 — T2 dry run EXECUTED on production (rolled back): check #3 FAILED; foreman probe → the only miss is 'Conference Dinner' (SQL exclusion on 'conference' beats the social keyword; Python/SQL drift). Ruling: a dinner/lunch/ball/reception/drinks title is non-clinical even when it names the conference. Fix sent to T2 (retry same tier, attempt 2).
- 2026-12-04 — T2 fix: 'conference|congress' moved out of the exclusion into an event-word rule (caught when a social noun is present); 74 tests; production dry run PASSED all checks and rolled back (column absent afterwards, verified).
- 2026-12-04 — APPLIED to production: 20261204000000 (notifications.conference_ids; 4/4 checks), 20261204000001 (is_non_clinical fn/column/trigger/backfill; 10/10 checks + informational count 188 live non-clinical of 1,892), 20261204000003 (fx_rates + RLS + GBP seed; 8/8 checks). Rollback files present. Pending: 20261204000002 (country, T3) then T5's view/facets/home_preview migration.
- 2026-12-04 — fetch_fx_rates.py REAL run locally: 30 rows upserted (ECB 2026-12-04; USD 0.7723). cleanup_stale_notifications.py: dry run re-checked with the column live, then --apply: deleted 28, skipped 0 (2 junk 'Events Search and Views Navigation' rows + 26 dead) → A1.3 done pending the owner's bell check. fire_specialty_alerts.py --dry-run now runs end-to-end against the live schema.
