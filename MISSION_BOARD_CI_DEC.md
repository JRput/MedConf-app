# Mission board — CI health Dec + MedConfBot trial + ASTRO/AHA plan (2026-12-01)

Owner ask (2026-12-01): "try the medconfbot agent on the five challenged sources and review the github action progress and ensure it is running properly. we need a plan for astro and aha to scrape these sources for the website."
Owner authorisation recorded: the honest `MedConfBot` agent may be TRIED on AAP 147, EANS 159, ABN 160, FACE 164, Advance HE 53 (this message). ERA 69 and ARVO 42 are probed for information only — switching them is a separate owner call.

**Baseline:** main `43683fe`, tree clean apart from the owner's untracked reports/JSON. Workers `model: sonnet`; reviewer `model: opus`. PRINCIPLES arm per status call.

## Findings (foreman, from run history + scraper_logs 21 Nov–1 Dec)
- Scheduled runs still start 7–16 h late after the 20 Nov re-slot (scrape 01:41 → actual 08:46…18:05 UTC; alerts/remediator/reminders/digest all late in the same proportion, order preserved). Re-slotting does not help → needs an external trigger (owner decision, needs a PAT).
- scrape-daily red every night. Persistent reds: ARRS 78 (member-gated, `failed`), ERA 69 + FACE 164 blocked 11/11 nights (3-strike red), SIU 136 `failed` 10/10 since 22 Nov, BCIS 62 `failed` since 27 Nov, ECR 99 3/5, CRF 80 2, BIA 73 2, ESSKA 167 2. Tolerated blocks: EANS 159 / ABN 160 10 nights, Advance HE 53 9, ARVO 42 9, AAP 147 6 — the "every second or third night" pattern became permanent around 21 Nov.
- Coverage gate red since 25 Nov: SCCM 52 abstracts 46→14 % (events 117→59), RCPath 26 venue 87→56 % (10 new rows, 5 without venue), RCPsych 27 / ERS 60 abstracts (new rows without abstracts) — growth/season drift vs the 20 Nov baseline, not a code regression (checked 1 Dec).

## Tickets
| id | tier | status | write set |
|---|---|---|---|
| T1 bot-agent probe | sonnet | DISPATCHED | `medconf-scraper/probe_cloud_access.py`, `test_probe_cloud_access.py`, `extractors/http_fetch.py` (browser fallback honours a declared User-Agent), `test_http_fetch*.py`, `Conference_masterlist/wave3/candidates_bot_agent.json` |
| T2 failing listings | sonnet | DISPATCHED | `extractors/{siu_urology,bcis,myesr,crf,bia,esska_congress}.py` + their tests/fixtures |
| T3 apply agent to cleared sources | sonnet | pending T1 | the cleared extractors among `aap.py`, `community_calendar.py`/`eans`/`theabn`, `face.py`, `advance_he.py` |
| V1 review | opus | pending | read-only |

## Log
- 2026-12-01 — board created; T1 + T2 dispatched in parallel (disjoint write sets).
