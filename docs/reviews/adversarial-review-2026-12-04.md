# Adversarial Review — UX Brief A (commits 5057240..762c140; migrations 20261204000000–0005 applied; location backfill applied) (2026-12-04)
Independence achieved: fresh-agent only (Lens B general skeptic + Lens C hq-security-reviewer, both opus; cross-vendor Astra unavailable: no Astra plan exists for this task). Blind verifier passes V1a/V1b/V1c (opus) preceded this review and are recorded on MISSION_BOARD_UX_A.md.
Archetype(s): state mutator / migration (insert-path hooks, repair tools, six migrations, alerts cron) + security gate (grants/RLS/anon posture) + parser/external input (location normaliser on scraped text, ECB XML, extractor hops) + outbound call (FX job, ACEP organiser hop) + responsive layout (phone audit) + any-archetype (regression tests, parallel-path equivalence).
Blast radius reviewed: `database.py` hooks on every nightly write (160 sources); `home_preview()` (public homepage); `directory_facets`/view (directory); `fire_specialty_alerts.py` cron; FX job + workflow; repair tools (already applied); remediator `_patch_row`; extractors acep/eanm/rcgp; website directory + notifications + onboarding/dashboard; legal pages.

## 🔴 CRITICAL
- none

## 🟠 HIGH
- **Insert hook turns an in-person event online when an online word appears anywhere in the venue** — `medconf-scraper/location.py` `_ONLINE_WORD` (~66) + format block (~795-808), called from `database.py:139/160` — "Teams Valley Conference Centre" + `in_person` → `online` (reproduced by the foreman; defeats the RCGP fix on the write path; drops the event out of UK scope) — Fix: a segment is an online marker only when the WHOLE segment is one; never downgrade explicit `in_person` unless venue/city is itself a marker. → FV4-py

## 🟡 MEDIUM
- **Dashboard feeds do not exclude non-clinical events (brief §2.5)** — `medconf-website/src/app/dashboard/page.tsx:76-90` — 20 live non-clinical rows sit under clinical specialties (e.g. 1007 festive lunch under General Practice) — Fix: `.eq('is_non_clinical', false)` unless the profile is leadership-management. → FV4-web
- **"City, ST" / "City, Province" city strings resolve as UK places** — `location.py` `_parse_region` + partial multi-token match — "Durham, NC" → North East/UK, "Newport Beach" → Wales (reproduced; latent — no such live rows today) — Fix: trailing state/province in the city segment = hint evidence; partial matches with unmatched tokens are ambiguous. → FV4-py
- **Real cities nulled as junk on every write** — `location.py` `_classify_unresolved` (~893): 'st'/'gardens' in `_ROAD_WORDS` checked before `_place_like` — "St. Gallen", "St Ives" → `city_nulled_junk` (reproduced); "Hilton Head" moved to venue — Fix: gazetteer lookup before road words, exempt leading St/Saint, unknown-but-place-like city kept. → FV4-py
- **Remediator city writes bypass the normaliser** — `remediator/runner.py` `_patch_row` writes `city` alone; the scraper's hash fast-skip never re-normalises — A4.1 decays nightly — Fix: normalise on city/venue patches and CAS-write city/region/country together. → FV4-py
- **ACEP organiser-root and travel-page fetches skip `robots_gate`** — `extractors/acep.py:647, :654` (pre-existing since 2026-10-05; the new hop at :691 is gated); `_get` has no body cap — Fix: gate + pace every `_get`, cap the body. → FV4-py

## 🟢 LOW
- Alert titles keep the stale count ("50 new Oncology conferences" when 1 is live) — bell + notifications page — Fix: render the live count. → FV4-web
- Bell counts from the newest 200 rows; per-poll live-id requery (up to 5 chunked requests/min for a 1,700-id alert) — Fix: cache per id-set for the poll interval. → FV4-web
- Price bands: Py/TS convert the raw-minimum tier, SQL takes MIN over converted tiers (differs on 2 live mixed-currency events); thresholds in three places with no shared fixture — follow-up (align semantics + one fixture).
- `privacy.md:35` still says "your name if you choose to add it" although the name is now required; `last_updated` not bumped (§5a) — Fix. → FV4-web
- FX job sent a custom User-Agent "MedConfFxJob/1.0" (identity rule: owner decision) — Fix: default UA; also cap the read, band EUR, add `permissions:`/`timeout-minutes` to the workflow. → FV4-py
- `database.py:94` caches "country unsupported" on any error containing "country", silently — Fix: match the undefined-column code only, log once. → FV4-py
- Silent fallbacks: `directory-query.ts:~406` (any RPC error → date sort), `live-filter.ts:~61` (null, rows shown unfiltered) — Fix: narrow + `console.warn`. → FV4-web
- `cleanup_stale_notifications.py:40` splits names on ", " (28 rows already deleted; a live alert naming an event with a comma could have been classed dead) — Fix for future runs: longest-first fragment joins. → FV4-py
- `user_profiles.full_name` length enforced client-side only — follow-up migration (CHECK ≤ 100).
- URL array params uncapped (authenticated only, RLS holds) — follow-up (slice 50 × 100 chars).
- Alerts: insert + watermark are two statements (pre-existing); scraper `update_conference` is read-then-write without CAS vs the remediator (pre-existing).

## ✅ What's solid (verified, not invented)
- Anon posture proven LIVE with the anon key: `fx_rates` and `directory_events` 42501; `directory_facets`, `directory_relevance_ids`, `is_non_clinical` denied; `home_preview` works and adds only one aggregate (`counts.non_clinical`); teaser functions untouched.
- Both RPCs `SECURITY INVOKER`, fixed search_path, limit clamped 0..200, `websearch_to_tsquery` parameterised (hostile inputs returned 0 rows without error).
- `fx_rates`: RLS on, authenticated SELECT only, writes revoked; job has a 30 s timeout, TLS verify, validates (GBP=1, USD band) and exits 1 before writing on any failure; secrets only via `secrets.*`.
- Non-clinical: Python rule == stored SQL result on all 4,163 production rows; raw leadership list tested against `specialties.json`; column NOT NULL DEFAULT false so `= false` filters never drop NULLs; function/trigger EXECUTE service-only.
- Notifications: every query scoped `.eq('user_id', user.id)`; liveness lookup under the user's RLS; no IDOR; `conference_ids` without FK safe; alerts watermark advances only after the insert; paging past 1000 tested; no email in logs.
- Location: no non-canonical region left in production; nine first-review conflict ids fail closed (1320 keeps Scotland); 29 verifier inputs → 0 wrong writes; normaliser bounded (20k-char venue 0.42 s, no catastrophic regex); repair tools dry-run default + CAS, refuse `--apply` without the `country` column; backfill idempotent (re-run = 0 changes).
- Website: URL enums allow-listed, dates ISO-validated, page/pageSize capped; API route 401 signed-out + private cache; names rendered as React text; `NamePrompt` stores a '1' flag only; `cookies.md` lists the key with today's date; no new GA events / `?q=` logging / personal data.
- Regression tests exercise the failure paths: Boston/Lincolnshire, Newcastle NSW, "Conference Dinner", live-filter all-dead row.

## Contract coverage
- [x] anon reaches directory data only via home_preview/event_preview/sitemap_events (live proof)
- [x] least privilege on new functions/tables   [x] SECURITY INVOKER + bound tsquery   [x] no service key in the website
- [x] migrations idempotent, rollback files present, dry runs executed on production (rolled back) before apply, checks files run after apply
- [x] watermark after commit (alerts)   [x] repair tools CAS + dry-run   [ ] CAS does not condition on the INPUT columns (venue/title) that drove the decision — LOW, idempotent backfill mitigates
- [x] hook failure logged at WARNING (fails open — acceptable for a non-gate normaliser; no metric) 
- [ ] parser misclassification: H1 / M2 / M3 OPEN until FV4-py verified
- [x] outbound timeouts (FX 30 s, acep, eanm)   [ ] default UA on the FX job (L5) OPEN until FV4-py
- [x] Python ⇄ SQL non-clinical   [x] vocabulary ⇄ regions.ts   [ ] Python ⇄ TS ⇄ SQL price band semantics (L3) OPEN — follow-up
- [ ] non-clinical hidden everywhere: dashboard feeds (M1) OPEN until FV4-web
- [x] never guess UK from the society   [x] online never "unspecified"   [x] unknown price never free
- [x] legal moves with the code: cookies.md ✓; privacy.md (L4) OPEN until FV4-web
## Loose ends / not interrogated: coverage_report.py metric math; course_sessions normalisation behaviour in production beyond the 30-row sample; rollback files executed (text-reviewed only); runner expat version for XML entity limits; EANM organiser fetch robots path inside `http_fetch`; signed-in UI screens (owner driver pending); the ~140 boilerplate descriptions awaiting the owner's batch approval.
Verdict covers: Brief A §1–§9 as delivered by tickets T1–T9, T3b, T5, T6, fix waves FV1/FV2/FV3; migrations 0000–0005; the applied location backfill and notification clean-up.

Coverage + limits: both lenses read code + migrations and ran read-only production checks (anon key, service key, SQL); neither executed the rollback files nor opened a signed-in browser session. Residual risk after FV4: the price-band semantic drift on mixed-currency events, and the pre-existing two-statement alert insert.

## Fix outcomes (appended after re-verification, same day)
- HIGH (in-person → online on the write path): FIXED `8eb8fa5` — marker only when the whole segment is one; title-only rule further restricted in `0fb5782` to empty stored format + empty venue/city, bare "zoom" dropped. Re-check PASS (Lens B).
- MEDIUM dashboard feeds: FIXED `8eb8fa5` → the fix itself regressed leadership users (`eq.undefined` → 22P02 → empty feeds), caught by the proof-check re-run; corrected in `0fb5782` with a recording-client test for both branches. Re-check PASS.
- MEDIUM "City, ST" hints / partial matches; MEDIUM St-prefixed cities; MEDIUM remediator normalises city/venue patches; MEDIUM ACEP robots gating + body cap: FIXED `8eb8fa5`, re-check PASS.
- LOW fixed: live-count alert titles; live-id cache; privacy.md wording + date; PGRST202-only fallback + warnings; country-probe cache narrowed + logged; FX default UA + read cap + EUR band + workflow permissions/timeout; cleanup tool comma-safe; St. Petersburg homonym (bare → nothing; "Hilton, FL 33701" fails closed rather than resolving Florida — LOW follow-up).
- Filed as follow-ups (not fixed): price-band semantics Py/TS vs SQL on mixed-currency events + shared fixture; `full_name` CHECK constraint; URL array caps; pre-existing two-statement alert insert; scraper update without CAS vs the remediator; RCGP venue line without a city line; EANM "Saint Petersburg".
Proof-check: PASSED after the re-run (0 CRITICAL / 0 HIGH open) — gate cleared, main pushed `0fb5782`.
