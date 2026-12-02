# Wave 4 — the five masterlist sources that slipped through (owner brief, 2026-12-02)

Owner: "yes proceed with this" (2026-12-02). Run this as a normal HQ wave — load COMMANDER / LESSONS / registry first (CLAUDE.md §6), mirror the wave 3 structure, and follow `medconf-scraper/extractors/PLAYBOOK.md` for every source.

## Why this wave exists
A review of `Conference_masterlist/recon.json` against `medconf-scraper/extractors/` found five domains that recon marked **resolved** (buildable) and that sat on `wave2c/_remaining_wp.json`, but were never built and have no recorded decision. They fill two specialty gaps the directory has almost nothing for: **Endocrinology & Diabetes** and **ENT / Otolaryngology**. Everything else in the masterlist is built, excluded by the owner, or parked (see `DIFFICULT_SOURCES.md` in the project root).

## Scope — exactly these five, nothing else
| Proposed id | Organisation | Listing URL (from recon, re-verify) | Expected events | Recon notes | Likely family |
|---|---|---|---|---|---|
| 168 | American Diabetes Association (ADA) | https://professional.diabetes.org/meetings | ADA Scientific Sessions (June 2027, Washington DC) + 1–2 others | Drupal 10, server-rendered, no bot protection. Ignore the public diabetes.org community events (Tour de Cure, Step Out) — not CPD | `single_congress` or small multi-event |
| 169 | Diabetes UK | https://www.diabetes.org.uk/for-professionals/get-involved/conferences-and-events/events | Diabetes UK Professional Conference 2027, Diabetes in Pregnancy Conference | Drupal 11; the flagship conference detail lives on the subsite dukpc.diabetes.org.uk | small multi-event |
| 170 | AAO-HNSF (American Academy of Otolaryngology–Head and Neck Surgery Foundation) | https://www.entnet.org/events/ (calendar at /events/calendar/) | AAO-HNSF Annual Meeting & OTO EXPO + courses / simulation events | WordPress **behind Cloudflare** — runner access unknown; fees on sub-pages | `wordpress_generic` / `tribe_events` if it fits |
| 171 | ENT UK | https://www.entuk.org/events/ | National ENT Trauma Course, SAS Conference, BACO events | Month-based calendar pagination; filters for BACO / ENT UK / Third Party. Keep ENT UK + BACO events; treat Third Party with a relevance gate like BOA/BAAPS | multi-event |
| 172 | British Hip Society (BHS) | https://britishhipsociety.com/meetings/events | BHS Annual Meeting 2027 (10–12 Mar 2027, Manchester Central) + ~3 others | DotNetNuke + EasyDNNnews; some events link out to BOA / ORUK / Clockwork Medical registrars | small multi-event |

Next free id is 168 (wave 3 PLAN). Confirm against the live `scraper_sources` table before assigning.

## Order of work
1. **Wave folder:** `Conference_masterlist/wave4/` — `PLAN.md` (board + log), `BRIEF.md` (delta over `wave3/BRIEF.md`), `plan.json` (ids 168–172), `candidates.json`.
2. **Gate 0 — terms, robots, runner access (before any build):**
   - Read each site's robots.txt and terms of use. **Stop that source and report to the owner** if its terms forbid automated access or AI use (precedent: AAN 140 / AAD 141 / CNS 142 were excluded for this). Respect robots for every path, including registration/fee hosts (precedent: IMCAS, BSPED fees left absent).
   - Run `probe-cloud-access.yml` on `wave4/candidates.json` (production fetch path, default agent only — do NOT use the `MedConfBot` agent; it is authorised for EHA 165 only). Push the candidates file before dispatching (wave 3 lost a run to that).
   - A domain challenged/blocked on the runner is **not built**: record it in `DIFFICULT_SOURCES.md` (section 3) with the probe run id and move on. No Mac/local-worker route — the owner has ruled that out.
3. **Build** each cleared source as a per-source extractor (reuse a family where it fits; check `pricing_tables.py` before writing any fee parser). Society codes (short, unique — check `societies.ts` for collisions; note `AAO` is already the American Academy of Ophthalmology): `ADA`, `Diabetes UK`, `AAO-HNSF`, `ENT UK`, `BHS`. Specialties map to existing slugs `endocrinology-diabetes`, `ent-otolaryngology`, `msk-trauma-orthopaedics` — add raw specialty strings to `specialties.ts` so nothing lands in "Other".
4. **Per-source gate (unchanged from waves 2c–3):** harness ×2 → blind review → register rows (active, via `apply_migration.py`) → first live scrape `main.py --run-now --source N` + **stored-row diff against the live page (LESSON #95 — the harness reads static HTML, production reads the Playwright DOM)** → remediator → audit → null-audit < 10 % → society codes in `medconf-website/src/lib/taxonomy/societies.ts` (`check_taxonomy.py` green) → registry.
5. **CI:** group R already holds 9 sources; put the wave 4 ids in a **new group S** in BOTH `scrape-daily.yml` and `remediator-daily.yml` (keep the two matrices identical).
6. **Gate run:** dispatch `scrape-daily.yml`; wave 4 is done when group S is green and the coverage gate shows no regressions. The existing nightly reds (ERA 69 in G2, ARRS 78 in H, FACE 164 in R) are known owner items — not wave 4 failures.
7. **Docs:** update `CLAUDE.md` (production-state paragraph: wave 4 line, new active-source count from the database), `MISSION_BOARD.md` status ledger, and `wave4/PLAN.md` log.

## Out of scope for this wave
- The blocked/parked sources in `DIFFICULT_SOURCES.md`, the cron-delay fix, ERA 69 / ARRS 78 (owner: leave for now).
- The Advance HE API / EANS RSS idea (separate ticket, needs its own runner probe).
- Commercial providers (owner exclusion 2026-10-21).

## Report back (the owner's reviewer will check these)
- Per source: id, active or parked (+ reason), events inserted, % with fees / venue / abstract deadline, and the LESSON #95 stored-row diff result.
- Probe run id, gate run id, commit range on main.
- Anything deferred, and any terms/robots finding that needs an owner decision.
