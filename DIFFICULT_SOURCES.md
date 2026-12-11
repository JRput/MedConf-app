# Difficult sources — parked list (to tackle later)

Created 2026-12-02. Every conference source that MedConf cannot scrape reliably today, why, what has already been tried, and the options left. Source ids are `scraper_sources.id`. Event counts are live (non-archived) rows from `reports/coverage/2026-12-01.md`.

Background: GitHub's hosted-runner IP range is challenged by Cloudflare/Wordfence-type bot protection on several sites. Probe run 46736201827 (1 Dec 2026) showed the user agent makes no difference (default and honest `MedConfBot` agent both blocked). Paid/residential proxies are ruled out (circumvention). Owner decision 2026-12-02: no scraping that depends on the owner's Mac.

---

## 1. Active sources blocked on the GitHub runner (laptop clears them)

| id | Source | Site | Events | Problem | Ideas for later |
|---|---|---|---|---|---|
| 53 | Advance HE | advance-he.ac.uk | 102 | Listing blocked on the runner every night since ~21 Nov (Wordfence site) | **Best lead:** public WordPress API `/wp-json/wp/v2/events` (139 events incl. past). Checked 2026-12-02 from a browser: price tables, session dates and booking links identical to the web pages on 20/20 events. Per-event ICS route `/wp-json/advance-he/v1/events/<id>/ics` also exists. **Untested from the runner** — next step is a runner probe of the API URL. Also: email Advance HE for permission / a feed. |
| 159 | EANS | eans.org (YourMembership, Cloudflare) | 16 | Blocked on the runner nightly since ~21 Nov; robots.txt itself is Cloudflare-challenged | RSS feed `/resource/rss/events.rss`: 17/17 events and start dates match the calendar (checked 2026-12-02). Feed has NO end date or venue (those are only on `EventDetails.aspx`, same host). Likely blocked on the runner too (whole host behind Cloudflare) — untested. |
| 160 | ABN | theabn.org (YourMembership, Cloudflare) | 2 | Same as EANS | Same RSS feed path; 2/2 events match. Small enough to enter by hand via community submissions. |
| 42 | ARVO Annual Meeting | arvo.org | 1 | Blocked on the runner (intermittent, then nightly) | One event a year — manual yearly entry. |
| 164 | FACE – The Aesthetic Show UK | faceconference.com | 0 | Blocked nightly; between editions (no 2027 dates yet) | Manual entry once the 2027 date is announced. Turns the nightly run red (3-strike rule). |

## 2. Active sources with no automated route at all

| id | Source | Site | Events | Problem | Ideas for later |
|---|---|---|---|---|---|
| 69 | ERA (European Renal Association) | era-online.org | 4 | Blocked from the runner AND from a home IP (confirmed again from the owner's Mac 2026-12-11, Brief F switch-on) | Owner decision 2026-12-02: leave as is for now (turns `scrape-daily` group G2 red nightly). Options: deactivate + add the ERA Congress by hand yearly; ask ERA for a feed. |
| 147 | AAP National Conference | aapexperience.org | 1 | Blocked on the runner most nights since ~21 Nov AND from the owner's Mac (2026-12-11, Brief F switch-on; moved here from section 1) | One event a year — manual yearly entry (community submission path, source 1000) is the cheap option; or deactivate. |
| 78 | ARRS | arrs.org | 3 | Events listing (`upcoming_events.aspx`) became member-gated → `failed` every night (group H red) | Owner decision 2026-12-02: leave for now. Options: check whether the Annual Meeting has a public microsite and point the source there; else deactivate + manual entry. |

## 3. Parked / inactive — blocked by bot protection

| id | Source | Site | Problem | Ideas for later |
|---|---|---|---|---|
| — | ASTRO Annual Meeting (+ H&N, ASTRO–ESTRO) | astro.org / annualmeeting.astro.org | Blocked everywhere (runner, home IP, headed browser), robots.txt included | Ask ASTRO (meetings / web team) for permission or a feed; meanwhile add the 1–3 flagship meetings a year by hand. |
| — | AHA Scientific Sessions / ISC | professional.heart.org | Blocked on the runner; clears from a home IP | Not built. Manual entry of the 2 flagship meetings a year; revisit if a non-runner route appears. |
| 40 | RCoA (Royal College of Anaesthetists) | rcoa.ac.uk | Registered, inactive — Cloudflare blocks runner IPs | Re-probe; look for a feed/API route as with Advance HE. |
| 72 | BIASP (UK Stroke Forum) | biasp.org | Registered, inactive — "Security Verification" challenge on runner IPs | Re-probe; manual entry of the UK Stroke Forum. |
| 106 | AAO Annual Meeting | aao.org | Registered, inactive — 403 on the runner | Re-probe; manual yearly entry. |
| — | USCAP Annual Meeting | uscap.org | Not built — blocked on the 9 Nov probe | Re-probe. |
| — | BASK Annual Meeting | baskonline.com | Not built — blocked on the 9 Nov probe | Re-probe. |
| — | Faculty of Clinical Informatics | facultyofclinicalinformatics.org.uk | Not built — blocked on the 9 Nov probe | Re-probe. |
| — | Society for Endocrinology (SfE BES) | endocrinology.org | Not built — blocked on the 9 Nov probe | Re-probe; one flagship conference → manual entry. |
| — | NIHR Learn | learn.nihr.ac.uk | Not built — blocked on the 9 Nov probe | Re-probe. |
| — | Revise Radiology | reviseradiology.com | Not built — blocked on the 9 Nov probe | Exam-prep provider; low priority. |
| — | MATA Courses | matacourses.com | Not built — site broken at the 9 Nov probe | Re-check whether the site works. |

## 4. Parked by choice (terms / scope)

| id | Source | Reason | Revisit when |
|---|---|---|---|
| 140 | AAN (American Academy of Neurology) | Terms forbid automated access and AI use; robots blocks AI crawlers. Owner excluded 2026-10-23 | The society offers a listing route / permission |
| 141 | AAD (American Academy of Dermatology) | Terms forbid AI use. Excluded 2026-10-23 | As above |
| 142 | CNS (Congress of Neurological Surgeons) | Terms forbid AI use. Excluded 2026-10-23 | As above |
| 169 (pending) | Diabetes UK — dukpc.diabetes.org.uk conference subsite (fees, abstracts, venue) | Haymarket web terms cl. 3.2 ban scraping/bots/TDM/AI use without written consent (found 2026-12-02, wave 4). The parent site www.diabetes.org.uk is scraped for the listing; the subsite is never fetched, so fees stay absent | Diabetes UK / Haymarket grant written consent |
| — | AAO-HNSF (American Academy of Otolaryngology–Head and Neck Surgery Foundation, entnet.org) | Terms of Use forbid making site materials accessible to "any application, software, bot, or website" that indexes/copies/analyses them, incl. AI training; robots also names ClaudeBot/GPTBot. Runner cleared it (probe 46934757900) but terms rule — wave 4 Gate 0, 2026-12-02 | The society offers a listing route / permission |
| — | esge.com (ESGE society site) | Off-limits by its terms — ESGE Days 162 is scraped from esgedays.org instead | — |
| — | Doctors Academy | Commercial course shop — owner's call, not built | Owner decision |
| — | Harley Academy / SkinViva | Commercial aesthetics training — owner's call, not built | Owner decision |
| — | Medical Protection CPD | Login required — not built | A public listing appears |

## 5. Sources that scrape, but with known data gaps

| id | Source | Gap | Why |
|---|---|---|---|
| 1 | RCGP | Some fees missing | Fees behind a member login |
| 27 | RCPsych | Conference fees missing | Fees live on events.rcpsych.ac.uk (fail-closed, no tiers) — per-source follow-up |
| 157 | IMCAS | Fees absent | Registration host disallowed by robots.txt (owner default: respect robots) |
| 150 | BSPED | Fees absent | Registration host disallowed by robots.txt |
| 165 | EHA Congress | Depends on the `MedConfBot` agent (owner-authorised 2026-11-14); congress.ehaweb.org itself is robots `Disallow: /` | Watch for refusals |
| 153 | ATS | Intermittent runner challenge (tolerated as `blocked`) | Same runner-IP issue as section 1 |
| 60 | ERS | Member-free / non-member-paid tiers not modelled | Follow-up on the coverage board |

---

## Suggested order when this is picked up
1. Runner probe of the Advance HE API (`/wp-json/wp/v2/events`) and the EANS/ABN RSS feeds through the production fetch path (note: `probe_cloud_access.py` judges "ok" by HTML content shape, so a JSON/RSS reply needs its own check). If Advance HE's API clears, switch source 53 to it — biggest win (102 events).
2. Manual yearly entries (community submission path, source 1000) for the one-event-a-year sources: AAP, ARVO, FACE, ABN, ASTRO, AHA, plus ERA/ARRS if deactivated.
3. Emails asking for permission or a feed: Advance HE, ASTRO, ERA, EANS.
4. Re-probe section 3 sites every few months — blocks change.
