# Wave 4 — plan + board (2026-12-02)

Owner brief: `CLAUDE_CODE_PROMPT.md` (owner: "yes proceed with this", 2026-12-02). Source of truth: `plan.json` (ids 168–172). Probe input: `candidates.json`. Build brief: `BRIEF.md`.

**Baseline:** main `6a636b3`; tree clean apart from the owner's files (`wave1d/mddus.json`, `reports/remediation/learned_patterns.json`). DB: next free id 168, 156 active sources. Foreman = session model; workers `model: sonnet`; blind reviewer `model: opus`. No Fable/Astra consult (wave shape fixed by the brief). Rules carried: default agent only; respect robots; blocked on the runner → `DIFFICULT_SOURCES.md` §3, not built; no Mac/local-worker route.

## Tickets
| id | tier | scope | status | write set | evidence |
|---|---|---|---|---|---|
| G0-probe | — (workflow) | `probe-cloud-access.yml` on `wave4/candidates.json` | DONE — all 5 domains `cleared` on the production path | — | run 46934757900 |
| G0-terms | sonnet | robots.txt + terms of use for the 5 domains (+ dukpc subsite) → `wave4/gate0.md` | DONE — 4 BUILD, entnet.org STOP (terms ban bots/AI; foreman re-read the clause) | `wave4/gate0.md` | report |
| B-168 ada_meetings | sonnet | professional.diabetes.org | DISPATCHED 2026-12-02 18:05 UTC | `extractors/ada_meetings.py`, `test_ada_meetings.py`, fixture, `wave4/ada_meetings.json` | harness |
| B-169 diabetes_uk | sonnet | diabetes.org.uk (+ dukpc) | DISPATCHED 2026-12-02 18:05 UTC | `extractors/diabetes_uk.py`, test, fixture, `wave4/diabetes_uk.json` | harness |
| B-170 aao_hnsf | — | entnet.org | NOT BUILT — Terms of Use forbid making materials accessible to bots/software incl. AI (AAN/AAD/CNS precedent); parked in `DIFFICULT_SOURCES.md` §4; id 170 left unused | `extractors/aao_hnsf.py`, test, fixture, `wave4/aao_hnsf.json` | harness |
| B-171 ent_uk | sonnet | entuk.org | DISPATCHED 2026-12-02 18:05 UTC | `extractors/ent_uk.py`, test, fixture, `wave4/ent_uk.json` | harness |
| B-172 british_hip_society | sonnet | britishhipsociety.com | DISPATCHED 2026-12-02 18:05 UTC | `extractors/british_hip_society.py`, test, fixture, `wave4/british_hip_society.json` | harness |
| V1 blind review | opus | original build tickets verbatim; harness JSONs; extractors | PENDING | read-only | verdict |
| F-register | foreman | `_register_4.sql` via `apply_migration.py`; registry; `societies.ts` + `specialties.ts`; CI group S in both workflows; live `--run-now --source N` + LESSON #95 stored-row diff; remediator; audit | PENDING | listed | gate run |

## Log
- 2026-12-02 — board created; scaffolding (plan.json, candidates.json, BRIEF.md) written; next: push candidates, dispatch probe + G0-terms.
- 2026-12-02 17:58 UTC — probe run 46934757900: professional.diabetes.org, diabetes.org.uk, entnet.org, entuk.org, britishhipsociety.com all cleared (first candidate URL each). G0-terms scout running.
- 2026-12-02 18:05 UTC — G0-terms DONE (`gate0.md`, 182 lines). entnet.org Terms of Use: materials may not be made accessible to "any application, software, bot, or website which may result in the indexing, copying, analysis … including … to train artificial intelligence-based technologies" — foreman re-fetched https://www.entnet.org/terms-of-use/ and confirmed. AAO-HNSF 170 NOT BUILT (owner may overrule). Four builders dispatched (sonnet, parallel, disjoint write sets).
