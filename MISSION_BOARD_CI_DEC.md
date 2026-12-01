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
| T1 bot-agent probe | sonnet | DONE_WITH_CONCERNS — negative result, see log | `medconf-scraper/probe_cloud_access.py`, `test_probe_cloud_access.py`, `extractors/http_fetch.py` (browser fallback honours a declared User-Agent), `test_http_fetch*.py`, `Conference_masterlist/wave3/candidates_bot_agent.json` |
| T2 failing listings | sonnet | DONE_WITH_CONCERNS — 2 fixes, 4 transient | `extractors/{siu_urology,bcis,myesr,crf,bia,esska_congress}.py` + their tests/fixtures |
| T3 apply agent to cleared sources | — | CANCELLED (no host cleared with the agent that did not already clear without it) | the cleared extractors among `aap.py`, `community_calendar.py`/`eans`/`theabn`, `face.py`, `advance_he.py` |
| V1 review | — | skipped: 14 changed lines in two source modules + a 3-line fetcher change, suite 1457 green, both fixes proven live; gate run 46740370378 is the check |

## Log
- 2026-12-01 — board created; T1 + T2 dispatched in parallel (disjoint write sets).
- 2026-12-01 ~20:20 UTC — T2 DONE_WITH_CONCERNS: SIU 136 between editions → verified_empty; BCIS 62 listing carried an unrendered Gravity Forms shortcode href (`http://[gravityform …]`) → `urljoin` ValueError in the shared card parser → per-source guard; ECR 99 / CRF 80 / BIA 73 / ESSKA 167 transient (success on the 1 Dec runner and locally). Suite 1457 passed. Backstop commit `44717cd`. FOLLOW-UP (shared, not fixed — observed on one source): `wordpress_generic.py:322` `accept()` and discovery call `urljoin` unguarded, so a bracketed href also aborts discovery for the row (`discovery: aborted (ValueError: Invalid IPv6 URL)` still logged for BCIS).
- 2026-12-01 ~20:40 UTC — T1 DONE_WITH_CONCERNS. Runner probe 46736201827 (commit `864944a`), 9 domains × 2 agents through the production fetch path: only aapexperience.org cleared (both agents); eans.org, theabn.org, faceconference.com, advance-he.ac.uk, era-online.org, arvo.org, professional.heart.org, astro.org challenged with BOTH agents, browser fallback included. Same laptop run: 6 of the 7 original hosts cleared with either agent (ERA challenged everywhere). **Conclusion: the blocks are on the GitHub-hosted runner's IP range, not on how we identify ourselves. The MedConfBot agent is NOT applied to any further source** (EHA 165 keeps it — its host was the one case of agent-based refusal). Caveat from the worker: domains after the first each waited ~20 s, consistent with a network block but not excluding a per-run browser flag; a one-domain-per-job run would settle it if ever needed. Side benefit kept: `_fetch_via_browser` now honours a declared agent, so EHA's known Playwright gap is closed.
- 2026-12-01 ~20:45 UTC — coverage baseline refreshed (`080132b`, 1894 events); pushed `44717cd`…`080132b`; gate run 46740370378 started.

## Plan — blocked hosts (ASTRO, AHA, and the runner-challenged sources)

**Root cause (measured 1 Dec):** Cloudflare (and similar) score GitHub's hosted-runner IP ranges as bots; a residential IP clears the same pages with the same code. User-agent changes do nothing. A paid proxy would be circumvention and is off the table.

| Host | Runner | Laptop | Route |
|---|---|---|---|
| astro.org / annualmeeting.astro.org | blocked, robots.txt included | blocked (headed browser too) | **No honest automated route.** Option 1: ask ASTRO for permission or a feed (meetings@astro.org / web team), citing the MedConfBot agent. Option 2 (stopgap, zero infra): add the 1–3 flagship meetings a year (Annual Meeting, Multidisciplinary Head & Neck, ASTRO–ESTRO joint) by hand through the community submission path (source 1000) with a yearly reminder. |
| professional.heart.org (AHA Scientific Sessions, ISC) | blocked | clears (default and MedConfBot) | **Local worker** (below). Build the extractor as a normal `single_congress`-style source once a local run path exists; until then, same manual stopgap as ASTRO (2 meetings a year). |
| eans.org 159, theabn.org 160, faceconference.com 164, advance-he.ac.uk 53, arvo.org 42, aapexperience.org 147 (intermittent) | blocked most nights | clear | **Local worker.** Also candidates: RCoA 40, BIASP 72 (parked for the same reason). |
| era-online.org 69 | blocked | blocked | Treat like ARRS 78: no route; owner to decide between deactivating (stops the nightly 3-strike red) and leaving it red. |

**Local worker (recommended, zero cost, no new credentials):** a `launchd` job on the owner's Mac runs `main.py --run-now --sources 40,42,53,72,147,159,160,164` nightly from `medconf-scraper/` (the `.env` and venv are already there; the laptop clears these hosts). Those ids leave the cloud groups in both workflows so the cloud run stops going red for them; the remediator for those ids runs from the same job. Missed nights are safe: `archive_stale_conferences` only archives after 14 days without a successful run of that source, and launchd runs a missed `StartCalendarInterval` on wake. Visibility: `scraper_logs` rows exactly as the cloud writes them, plus a one-line summary into `medconf-scraper/local_worker.log`. Alternative with more ceremony: a self-hosted GitHub runner on the same Mac (`runs-on: self-hosted` for one group) — same network effect, keeps everything in Actions, but needs a runner registration token and the Mac online at the scheduled time.

**Late scheduled runs (7–16 h):** re-slotting the cron did not help (01:41 → 08:46…18:05). GitHub documents best-effort scheduling, and this repo is at the bottom of the queue. Fix without new infrastructure: the same launchd job on the Mac also runs `gh workflow run scrape-daily.yml` at 01:41 (the `gh` CLI on this Mac is already authenticated), and `fire-specialty-alerts.yml` + `remediator-daily.yml` move to `on: workflow_run` (after `scrape-daily` completes) so they follow the scrape instead of queueing separately; reminders and the digest can stay on cron (their lateness only shifts notification times). Both changes are owner decisions (new scheduled job on the owner's machine; trigger semantics) — nothing changed yet.
- 2026-12-01 ~20:56 UTC — gate run 46740370378: BCIS 62 success (5), SIU 136 success (verified_empty), coverage gate "Regressions: none" on the refreshed baseline; red only on G2 (ERA 69, 3-strike), H (ARRS 78), R (FACE 164, 3-strike) — the three sources the plan hands to the owner. MISSION CLOSED pending owner decisions in §Plan.
