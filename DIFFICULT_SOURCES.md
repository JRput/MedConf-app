# Difficult sources — parked list (to tackle later)

Created 2026-12-02. Every conference source that MedConf cannot scrape reliably today, why, what has already been tried, and the options left. Source ids are `scraper_sources.id`. Event counts are live (non-archived) rows from `reports/coverage/2026-12-01.md`.

Background: GitHub's hosted-runner IP range is challenged by Cloudflare/Wordfence-type bot protection on several sites. Probe run 46736201827 (1 Dec 2026) showed the user agent makes no difference (default and honest `MedConfBot` agent both blocked). Paid/residential proxies are ruled out (circumvention). Owner decision 2026-12-02: no scraping that depends on the owner's Mac.

---

## Difficult sources — status table (2026-12-14)

One table, every registered source that is runner-blocked, read through the alternate browser profile (ALT_PROFILE), refused by robots.txt / site terms, or members-only. Sorted by id. Read-only audit; no workaround was added.

| id | source | difficulty | live events | last successful read (UTC date) | route used now | possible public replacement (feed/API/iCal/sitemap — or "none found") |
|---|---|---|---|---|---|---|
| 1 | RCGP | members-only (some fees behind member login) | 185 | 2026-12-14 | GitHub runner, public pages only; member-only fees stay absent | none found |
| 40 | RCoA | runner-blocked; ALT_PROFILE (Cloudflare) | 12 | 2026-09-28 (last run failed) | inactive (not scraped; events stay listed until their date passes) | none found (`/sitemap.xml` answered 403 to a plain request) |
| 41 | FICM | ALT_PROFILE | 5 | 2026-12-14 | GitHub runner, fresh ALT_PROFILE browser context per page | none found (`/sitemap.xml` 403; robots.txt only carries Cloudflare AI content-signal rules) |
| 42 | ARVO Annual Meeting | runner-blocked (12 of 20 runs in 14 days); ALT_PROFILE | 1 | 2026-12-14 (`partial`) | GitHub runner with ALT_PROFILE rotation; no local worker installed | robots.txt lists `/annual-meeting/sitemaps-1-sitemap.xml` (URL list only; `/sitemap.xml` itself 403); one event a year, manual yearly entry |
| 43 | IAS | ALT_PROFILE | 3 | 2026-12-14 | GitHub runner, ALT_PROFILE rotation | none found (`/sitemap.xml` 403) |
| 44 | MDDUS | ALT_PROFILE | 35 | 2026-12-14 | GitHub runner, ALT_PROFILE rotation | robots.txt names `/sitemap.xml` but it answered 403 to a plain request; none found |
| 53 | Advance HE | runner-blocked (HTML pages; 13 of 22 runs blocked in 14 days) | 103 | 2026-12-14 | GitHub runner via the site's public WordPress REST API (`/wp-json/wp/v2/events`); no browser, no ALT_PROFILE | Already the route in use; per-event ICS `/wp-json/advance-he/v1/events/<id>/ics` also exists |
| 69 | ERA (European Renal Association) | runner-blocked (20 of 20 runs; also a home IP) | 4 | 2026-11-20 | GitHub runner; blocked nightly, nothing read | none found (`/sitemap.xml` 403) |
| 71 | Derma Medical | ALT_PROFILE | 13 | 2026-12-14 | GitHub runner, ALT_PROFILE rotation | Public Yoast sitemap index (200) with `events-sitemap.xml` and `product-sitemap.xml` (URL lists only, no dates or prices) |
| 72 | BIASP (UK Stroke Forum) | runner-blocked | 2 | 2026-10-09 (last run failed) | inactive | sitemaps list posts/pages only, no events sitemap; manual yearly entry |
| 78 | ARRS | members-only (listing `upcoming_events.aspx` gated) | 3 | 2026-11-04 | GitHub runner; `failed` nightly (20 of 20 runs) | none found (`/Sitemap.aspx` disallowed in robots.txt, `/sitemap.xml` 404) |
| 106 | AAO Annual Meeting | runner-blocked (403 at the 2026 probe) | 0 | never run | inactive | `/sitemap.xml` (public, 200, URL list; robots allows) — would need a check for annual-meeting pages |
| 140 | AAN | robots-refused / terms (terms forbid automated access and AI use; robots blocks AI crawlers) | 0 | never run | inactive (owner excluded 2026-10-23) | none found (not fetched) |
| 141 | AAD | robots-refused / terms (terms forbid AI use) | 0 | never run | inactive (owner excluded 2026-10-23) | none found (not fetched) |
| 142 | CNS | robots-refused / terms (terms forbid AI use) | 0 | never run | inactive (owner excluded 2026-10-23) | none found (not fetched) |
| 147 | AAP National Conference | runner-blocked (8 of 20 runs; also a home IP on 11 Dec) | 1 | 2026-12-14 | GitHub runner | `/sitemap.xml` is public (pages and categories only, no events list); manual yearly entry |
| 150 | BSPED Annual Meeting | robots-refused (registration host disallowed; fees absent by design) | 1 | 2026-12-14 | GitHub runner, listing only | none found (`/sitemap.xml` 404) |
| 153 | ATS International Conference | runner-blocked (intermittent, 6 of 20 runs, tolerated as `blocked`) | 1 | 2026-12-14 | GitHub runner | public sitemap index (200) with `conference` and `events` section sitemaps (URL lists only, no dates) |
| 157 | IMCAS | robots-refused (registration host disallowed; fees absent by design) | 4 | 2026-12-14 | GitHub runner, listing only | `/sitemap.xml` (200, two sub-sitemaps) and a `/en/feed` link seen in a saved fixture (not checked for events) |
| 159 | EANS | runner-blocked (12 of 20 runs); ALT_PROFILE (YourMembership, Cloudflare) | 19 | 2026-12-14 | GitHub runner, browser fetch with ALT_PROFILE; Register.aspx read for fees | RSS `/resource/rss/events.rss` (matched 17/17 events on 2 Dec; no end date or venue; plain `robots.txt` and sitemap both 403) |
| 160 | ABN | runner-blocked (13 of 20 runs); ALT_PROFILE | 2 | 2026-12-14 | GitHub runner, browser fetch with ALT_PROFILE | RSS `/resource/rss/events.rss` (2/2 matched); manual entry also cheap |
| 164 | FACE – The Aesthetic Show UK | runner-blocked (15 of 20 runs) | 0 | 2026-12-14 (between editions, verified empty) | GitHub runner | none found (`/sitemap.xml` 403, robots.txt 404) |
| 165 | EHA Congress | robots-refused (congress.ehaweb.org `Disallow: /`; ehaweb.org read with the honest `MedConfBot` agent, owner-authorised 2026-11-14) | 1 | 2026-12-14 | GitHub runner, `MedConfBot` agent on ehaweb.org only | `/sitemap_index.xml` (200) with `congress` and `eha_meeting` sitemaps (URL lists only) |
| 166 | HIMSS | ALT_PROFILE (named as challenge-protected in `browser.py`) | 1 | 2026-12-14 | GitHub runner, ALT_PROFILE rotation | `/sitemap_index.xml` (200; pages/posts only, no events list) |
| 169 | Diabetes UK | robots-refused / terms (conference subsite dukpc.diabetes.org.uk barred by Haymarket terms, never fetched; `FORBIDDEN_HOSTS`) | 1 | 2026-12-14 (www listing only) | GitHub runner, www.diabetes.org.uk diary only; fees absent by design | none permitted for the subsite; www `sitemap.xml` is public but is not an events feed |

**Method.** Set = `ALT_PROFILE` in `browser.py` and extractor docstrings, `FORBIDDEN_HOSTS` / robots refusals in the extractors and CLAUDE.md, the sections of this file, `scraper_sources.active = false`, and `scraper_logs` rows with `blocked` / `unreachable` in the last 14 days. Live events = `conferences` with `archived = false` per `source_id` (14 Dec). Last successful read = latest `scraper_logs.run_started_at` with status `success`, `partial` or `verified_empty` (all-time, so inactive and failing sources show their last good run). Block counts are `blocked`/`unreachable` runs out of all runs since 30 Nov. Route = code plus `CLAUDE.md` / `MISSION_BOARD_CI_DEC.md`: no MedConf launchd agent exists in `~/Library/LaunchAgents` on this Mac, so the planned local worker is NOT in place and every active source above runs on the GitHub runner (success on 14 Dec for 42/147/159/160/164 means the block is intermittent, not gone). Replacement = one plain `curl` of `/robots.txt` and `/sitemap.xml` per host on 14 Dec plus a grep of saved fixtures; sitemaps are only URL lists, never counted as event feeds. ALT_PROFILE membership for 41/43/44/71/166 and EANS/ABN/ARVO/RCoA follows section 6 and the `browser.py` comment (not re-measured).

**Borderline calls (Level 2, owner may overrule).** Left OUT because blocked in at most 2 of ~20 runs and successful on 14 Dec: BTOG 14, UKIO 89 (`unreachable`), SIU 136, NHS England events 156, WFNS 161. Included though only partly affected: RCGP 1 (member-only fees on an otherwise readable site). ASTRO and AHA are blocked but have no registered source id, so they have no row (see section 3). Table dates supersede the 2026-12-08 section 6 "last read" column and the section 1 note that Advance HE (53) is read from blocked HTML pages (superseded 2026-12-14: it now reads the public REST API).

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

**Sites whose terms or robots.txt do not allow automated readers or AI tools are tracked in one list since 2026-12-22: `medconf-website/src/lib/admin/restricted-sources.ts`, shown to the owner at `/admin/sources` → "Not allowed". Add new ones there; the terms/robots rows below are history.**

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

## 6. Sources currently read by getting past a "verify you are human" check (added 2026-12-08)

The main scraper (`browser.py` `ALT_PROFILE` + fresh browser contexts) gets past Cloudflare challenges on these sites. The description reader was refused the same technique by the safety check on 2026-12-06. **Owner decision 2026-12-08:** keep getting this information through each site by an above-board route and keep it checked regularly; organiser permission requests come later; unchecked events are not hidden (dated events leave when their date passes). Brief F reviews each one.

| id | Source | Live events (8 Dec) | Last successful read | Above-board routes to try |
|---|---|---|---|---|
| 44 | MDDUS | 36 | 8 Dec | Public feed/API or iCal not behind the check; organiser permission later (owner) |
| 41 | FICM | 5 | 8 Dec | Same; FICM shares RCoA's web platform, so one request could cover both |
| 71 | Derma Medical | 12 | 8 Dec | Same (product/booking feed) |
| 43 | IAS | 1 | 8 Dec | Same; one flagship meeting, so a manual yearly entry is the fallback |
| 159 / 160 | EANS / ABN | 14 / 2 | 2 Dec / 26 Nov | Public RSS `/resource/rss/events.rss` already matched 17/17 and 2/2 events (section 1) |
| 42 | ARVO | 1 | 5 Oct | Public route; manual yearly entry; permission later (owner) |
| 40 | **RCoA (inactive)** | **12 still live** | **28 Sep** | Public route if one exists; organiser permission later (owner). Events stay listed until their date passes |
| 166 | HIMSS | check | check | Named in `browser.py` as challenge-protected; confirm in Brief F |

## Suggested order when this is picked up
1. Runner probe of the Advance HE API (`/wp-json/wp/v2/events`) and the EANS/ABN RSS feeds through the production fetch path (note: `probe_cloud_access.py` judges "ok" by HTML content shape, so a JSON/RSS reply needs its own check). If Advance HE's API clears, switch source 53 to it — biggest win (102 events).
2. Manual yearly entries (community submission path, source 1000) for the one-event-a-year sources: AAP, ARVO, FACE, ABN, ASTRO, AHA, plus ERA/ARRS if deactivated.
3. Emails asking for permission or a feed: Advance HE, ASTRO, ERA, EANS.
4. Re-probe section 3 sites every few months — blocks change.

---

## 7. Masterlist v2 candidates (provisional, added 2026-12-11)

Found during masterlist v2 research (`Conference_masterlist/masterlist_v2.csv`, batch T1-UKIE). Seen from Claude's web tools, not the GitHub runner — provisional until Claude Code runs the runner probe (`probe_cloud_access.py`) and confirms or clears each entry.

| candidate_id | Source | Site | Problem | What was tried | Date | Ideas for later |
|---|---|---|---|---|---|---|
| MC2-0009 | BASHH (British Association for Sexual Health and HIV) | bashh.org | robots.txt unreadable to Claude tools, so event pages could not be fetched (homepage did load) | Events page and robots.txt fetch | 2026-12-11 | Runner probe of /professionals/events/; year calendar view /professionals/events/calendar/date/YYYY/?view=year |
| MC2-0010 | BAAP (British Association of Audiovestibular Physicians) | baap.org.uk | Homepage returns a "Bot Verification" page; robots.txt itself allows all | Homepage fetch | 2026-12-11 | Runner probe; one annual conference (March) — manual yearly entry if blocked |
| MC2-0008 | BNMS (British Nuclear Medicine Society) | bnms.org.uk | /events and robots.txt refused to Claude tools as robots-disallowed; homepage loaded | Events page, robots.txt | 2026-12-11 | Check whether the rule is agent-specific; homepage lists Spring/Autumn meetings |
| MC2-0001 | ABCD (Association of British Clinical Diabetologists) | abcd.care | robots.txt allows all agents on /events but blocks ClaudeBot, GPTBot, CCBot, anthropic-ai site-wide | robots.txt read | 2026-12-11 | Owner decision: does an AI-crawler block exclude a source even when the fetcher is not one of those agents? |
| MC2-0011 | British Transplantation Society | bts.org.uk | Same AI-crawler block as ABCD; all-agent rules allow events | robots.txt read | 2026-12-11 | As above |
| MC2-0032 | BAOMS (British Association of Oral and Maxillofacial Surgeons) | baoms.org.uk | robots.txt (388 KB, LightMedia) appears to end its all-agent group with a bare `Disallow: /` — would block the whole site | robots.txt read (only first 100 KB visible to Claude tools) | 2026-12-11 | Read the full file through the production robots_gate; if confirmed, ask BAOMS or enter the ASM by hand |
| MC2-0047 | British Glaucoma Society | britishglaucomasociety.org | robots.txt unreadable to Claude tools, so no page could be fetched | Homepage fetch | 2026-12-11 | Runner probe; one annual meeting — manual yearly entry if blocked |
| MC2-0083 | Pathological Society of Great Britain and Ireland | pathsoc.org | robots.txt unreadable to Claude tools, so no page could be fetched | Homepage fetch | 2026-12-11 | Runner probe; find the events URL |
| MC2-0080 / MC2-0082 | BSTI / BMUS (Capability Cloud platform) | bsti.org.uk, bmus.org | robots.txt returns a client error (BSTI) or a 404 page (BMUS); pages themselves loaded | robots.txt read | 2026-12-11 | Confirm through the production robots_gate how a missing/erroring robots.txt is treated |
| MC2-0096 | BSPD (British Society of Paediatric Dentistry) | bspd.co.uk | Site footer carries many unrelated escort-site links — the site may be compromised | Homepage and conference page fetch | 2026-12-11 | Scraper must never follow footer links here; recheck before building; tell the society if it persists |
| MC2-0097 | British Endodontic Society | britishendodonticsociety.org.uk | robots.txt is ~177 KB of per-URL `/events/...` disallows (LightMedia style) | robots.txt read (first 100 KB) | 2026-12-11 | Check each event URL through robots_gate before fetching |
| MC2-R053 (was MC2-0119) | MedTribe (course booking marketplace) — owner 11 Dec: keep here for now | medtribe.com | /courses returned a client error; robots.txt blocks ClaudeBot, GPTBot, CCBot, anthropic-ai site-wide | /courses and robots.txt | 2026-12-11 | Owner call on scope (commercial platform carrying NHS-trust courses); runner probe |
| R (deferred) | ACTA, NACCS, Primary Care Diabetes Society, British Cytopathology, Med-Tech Innovation Expo | acta.org.uk, nacc.org.uk, pcdsociety.co.uk, britishcytopathology.org, medtechinnovationexpo.com | Empty client-side shell (ACTA) or robots.txt unreadable (others) | Homepage fetch | 2026-12-11 | Runner probe; see rejected.csv (reason deferred) |
| R (robots) | Academy of Medical Educators | medicaleducators.org | robots.txt disallows the homepage for Claude tools | Homepage fetch | 2026-12-11 | Check whether the rule is agent-specific |
| R (deferred) | BOSTAA, British Colorectal Oncology Group | bostaa.org.uk, bcog.org.uk | robots.txt unreadable to Claude tools, so no page fetched | Homepage fetch | 2026-12-11 | Runner probe |
| MC2-R061 | Haematology Association of Ireland | haematologyireland.ie | Served a "please wait while your request is being verified" bot check | Homepage fetch | 2026-12-11 | Runner probe; manual yearly entry if blocked |
| R (robots) | Scottish Perioperative Medicine Society (SPOMS) | spoms.org.uk | robots.txt disallows Claude tools | Homepage fetch | 2026-12-11 | Check whether the rule is agent-specific |
| R (deferred) | Primary Care Diabetes & Obesity Society | pcdosociety.org | Homepage renders as an empty shell (client-side) | Homepage fetch | 2026-12-11 | Browser read; conferences also run via OmniaMed (diabetesonthenet.com) |
| R (deferred) | British Association for Psychopharmacology | bap.org.uk | Claude tools received only a 2014 stored copy | Homepage fetch | 2026-12-11 | Browser read |
| R (deferred) | Northern Emergency Medicine Conference; Liverpool and North West Surgical Society | eventbrite.co.uk organiser pages | No own website — Eventbrite organiser page only | MedicMess lookup | 2026-12-11 | Manual yearly entry, or Eventbrite only if its terms allow |
| MC2 rows | BSER (British Society of Emergency Radiology); Welsh Orthopaedic Society | bser.org, welshorthopaedics.org.uk | Conference dates/details only inside an image | Page fetch | 2026-12-11 | Vision extraction (vision.py) or manual entry |
| MC2-0411 | ESVS (European Society for Vascular Surgery) | esvs.org | Events page body carries gambling/casino spam links (several languages) — site may be compromised; 2027 meeting dates (28 Sep–1 Oct, Lisbon) seen only on an aggregator, not on esvs.org | Events page fetch, re-checked by reviewer | 2026-12-11 | Do not follow off-site links from the events page; take dates from the 2027 annual-meeting page once it is published |
| MC2-R112 / MC2-R114 | EFLM (European Federation of Clinical Chemistry and Laboratory Medicine); ESNR (European Society of Neuroradiology) | eflm.eu, esnr.org | Homepage renders as an empty client-side shell; no congress page found | Homepage fetch + one web search each | 2026-12-11 | Browser read; EuroMedLab 2027 and ESNR congress sites |
| MC2-0444 | Fondazione IOR — ICML (International Conference on Malignant Lymphoma) | icml.ch → reg.icml.ch | Registration/abstract pages redirect to an empty app shell | Page fetch | 2026-12-11 | Browser read for fees and abstract dates |
| MC2-0447 / MC2-0458 / MC2-0426 | EDA (European Delirium Association); ESUR; ESNM | edaconference2027.be, esur.org, neurogastro2027.org | EDA 2027 congress site unreadable twice; ESUR events page not found from the homepage; ESNM congress robots.txt unreadable | Page fetches | 2026-12-11 | Runner probe; ESUR needs a browser check for the real events URL |
| R (T2-EU sweep) | EuGMS (European Geriatric Medicine Society) | eugms.org | www host failed; bare host served an old 2024 copy with injected spam links | Homepage fetch | 2026-12-11 | Browser read; main European geriatrics congress, worth a row |
| R (T2-EU sweep) | European VitreoRetinal Society; SECEC-ESSSE (shoulder/elbow); EFORT trauma (efost.org) | evrs.eu, secec.org, efost.org | Domains now serve unrelated content (EVRS: gambling) — society moved or lapsed | Homepage fetch | 2026-12-11 | Find the current official domain before building |
| R (T2-EU sweep, deferred ×39) | Browser-check list incl. EUSOMA, European Knee Society, EFAS (foot & ankle), MDS-ES, Fetal Medicine Foundation (UK-based), EMSA, European Junior Doctors, ESVM, EUVAS | see `Conference_masterlist/rejected_triage_v2/rejected_v2.csv` (reason deferred, region Europe) | Empty client-side shells, refused fetches, or guessed domains not confirmed | One fetch each, no retry | 2026-12-11 | Browser read; promote the ones with dated European congresses to rows |
| MC2-R275 | American College of Surgeons — Clinical Congress (owner 13 Dec: keep excluded) | facs.org | Site footer "RESTRICTED USE" notice bars using ACS content in third-party tools incl. AI / machine learning without written authorisation — same class as AAN, AAD, CNS, AAO-HNSF | Footer read by subagent and re-checked by reviewer | 2026-12-13 | Owner decision; default = do not build |
| R (T3-INTL sweep) | Lapsed or hijacked domains seen in the international sweep | alad (Latin American diabetes), iagg.info, fpconference.org (ICFP), slacip.org, iffs-reproduction.org (now casino; real: iffsreproduction.org), eapsa.org, apeg.org.au, cipp-meeting.org, wcpccs.org, paps.net, am.csaci.ca (stale + casino spam) | Domains now serve unrelated, gambling or spam content | Homepage fetch | 2026-12-13 | Never follow links from these; find the current official domain before building |
| R (T3-INTL sweep, deferred ×68) | Browser-check list incl. ACTRIMS, CNSF, Canadian Stroke Congress, Triological, Neurocritical Care Society, NCCN, WFH, ISAKOS, USANZ, ACR (radiology) events page, ACOEM, Stroke Society of Australasia | see `Conference_masterlist/rejected_triage_v2/rejected_v2.csv` (reason deferred, region International) | robots.txt unreadable to Claude tools, empty shells, stale stored copies only, guessed domains | One fetch each, no retry | 2026-12-13 | Runner probe / browser read; promote those with dated flagships |

## 9. Masterlist v2, international priority 2: left out (added 2027-01-01)

Owner decision (2027-01-01): of 46 societies whose site rules restrict copying, 42 are added and the four strictest are left out and listed here with the reason, together with the other societies this round left out. Each site's rules and pages were read from GitHub on 31 December 2026 and 1 January 2027. The ones that do not allow it are also in `medconf-website/src/lib/admin/restricted-sources.ts` (admin page, "Not allowed"). Section 8 is kept free for the list of explicit bans of 29 December 2026 (pull request 48, on hold).

| Society | Site | Kind | Reason | What could be done |
|---|---|---|---|---|
| World Heart Federation (WHF) | world-heart-federation.org | Consent needed | The terms say nobody may use, copy or pass on any material from the site without its written permission. | Ask for permission. Its 2027 congress is held inside the American College of Cardiology's meeting. |
| ANZAOMS (Australian and New Zealand Association of Oral and Maxillofacial Surgeons) | anzaoms.org | Consent needed | The terms allow personal, non-commercial use only, and no links to the site without permission. | Ask for permission to link. |
| HGSA (Human Genetics Society of Australasia) | hgsa.org.au | Consent needed | The terms allow personal, non-commercial use only, and no links to the site without permission. | Ask for permission to link. |
| IMSANZ (Internal Medicine Society of Australia and New Zealand) | imsanz.org.au | Consent needed | The terms allow personal, non-commercial use only, and no links to the site without permission. | Ask for permission to link. |
| AAMC (Association of American Medical Colleges) | aamc.org | Automated reading banned | The terms bar collecting content or opening the site by automated means (bots, robots, spiders, scrapers). | Only with written permission. |
| WIP (World Institute of Pain) | worldinstituteofpain.org | Automated reading banned | The terms bar any robot, spider or other automatic means of opening the site for any purpose. | Only with written permission. |
| IFEM (International Federation for Emergency Medicine) | ifem.cc | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| ASTCT (American Society for Transplantation and Cellular Therapy) | tandemmeetings.com | Refuses automated visits | The site of its Tandem Meetings answers 403 ("the request has been blocked"), so dates, prices and abstracts can't be read. | Manual yearly entry, or ask for access. |
| AHSS (Australian Hand Surgery Society) | ahss.org.au | Refuses automated visits | The site answers 403 on every page. | Manual yearly entry, or ask for access. |
| CMSC (Consortium of Multiple Sclerosis Centers) | cmscscholar.org | Refuses automated visits | The site answers 403 on every page. | Manual yearly entry, or ask for access. |
| HFSA (Heart Failure Society of America) | hfsa.org | Refuses automated visits | The site answers 403 on every page. | Manual yearly entry, or ask for access. |
| American College of Prosthodontists | prosthodontics.org | Refuses automated visits | The site answers 403 on every page. | Manual yearly entry, or ask for access. |
| ASE (American Society of Echocardiography) | asecho.org | Refuses automated visits | The site answers 403 on every page. | Manual yearly entry, or ask for access. |
| ACG (American College of Gastroenterology) | gi.org | Refuses automated visits | The site refused all three trial reads of 1 January 2027 (403 or a browser check), although single pages opened earlier that day. | Manual yearly entry, or ask for access. |
| VEITHsymposium | veithsymposium.org | Refuses automated visits | The site answers 403, and some pages show a human check. | Manual yearly entry, or ask for access. |
| SCAI (Society for Cardiovascular Angiography & Interventions) | scai.org | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| RACS (Royal Australasian College of Surgeons) | surgeons.org | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| AsMA (Aerospace Medical Association) | asma.org | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| APSN (Asian Pacific Society of Nephrology) | apsneph.org | Did not open | The site gave an error on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ANZSVS (Australian and New Zealand Society for Vascular Surgery) | anzsvs.org.au | No 2027 date yet | The site lists only other bodies' meetings. | Look again in spring 2027; build the reader once a date is out. |
| IASSIDD (International Association for the Scientific Study of Intellectual and Developmental Disabilities) | iassidd.org | No 2027 date yet | No dated 2027 meeting of its own on the site. | Look again in spring 2027; build the reader once a date is out. |
| WOFAPS (World Federation of Associations of Pediatric Surgeons) | wofaps.org | No 2027 date yet | The next congress is Bangkok 2028, without days. | Look again in spring 2027; build the reader once a date is out. |
| SPP (Society for Pediatric Pathology) | spponline.org | No 2027 date yet | The 2027 autumn meeting (Phoenix) has no days yet. | Look again in spring 2027; build the reader once a date is out. |
| IGCA (International Gastric Cancer Association) | igca.info | No 2027 date yet | The congress site asks for a human check and the society's own site gives no days. | Look again in spring 2027; build the reader once a date is out. |
| iADH (International Association for Disability and Oral Health) | iadh.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| International Psychogeriatric Association | ipa-online.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| MOGA (Medical Oncology Group of Australia) | moga.org.au | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| RACP (Royal Australasian College of Physicians) | racp.edu.au | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ACSEP (Australasian College of Sport and Exercise Physicians) | acsep.org.au | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| WFO (World Federation of Orthodontists) | wfo.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| WGO (World Gastroenterology Organisation) | worldgastroenterology.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| APAAACI (Asia Pacific Association of Allergy, Asthma and Clinical Immunology) | apaaaci.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| CGS (Canadian Geriatrics Society) | canadiangeriatrics.ca | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| American College of Clinical Pharmacology | accp1.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| NKF (National Kidney Foundation) | kidney.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| APSC (Asian Pacific Society of Cardiology) | apscardio.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ISID (International Society for Infectious Diseases) | isidcongress.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| WFPHA (World Federation of Public Health Associations) | wfpha.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ANZCHOG (Australian and New Zealand Children's Haematology/Oncology Group) | anzchog.org | No 2027 date yet | No dated 2027 meeting of its own on the site on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |

Not difficult, left out because their congress is already on the site from another source: APASL, BreastSurgANZ, ASCRS (Tripartite meeting).

## 10. Masterlist v2, priority 3: left out (added 2027-01-01)

Owner decision (2027-01-01): of 23 societies whose site rules restrict copying, 20 are added and the three strictest (SIVA, NATA, AACB) are left out. They are listed here with the reason, together with the other societies this round left out. Each site's rules and pages were read from GitHub on 1 January 2027. The ones whose terms do not allow it are also in `medconf-website/src/lib/admin/restricted-sources.ts` (admin page, "Not allowed").

| Society | Site | Kind | Reason | What could be done |
|---|---|---|---|---|
| SIVA (Society for Intravenous Anaesthesia) | siva.ac.uk | Consent needed | The terms allow copying for personal use or study only, no commercial use and no links to the site, without written permission. | Ask for permission to list its meetings. |
| AACB (Australasian Association for Clinical Biochemistry and Laboratory Medicine) | aacb.asn.au | Consent needed | The terms prohibit reproduction, distribution and any use beyond viewing, and allow no links to the site without permission. | Ask for permission to link. |
| NATA (Network for the Advancement of Patient Blood Management, Haemostasis and Thrombosis) | nataonline.com | Consent needed | The terms allow personal, non-commercial use only, and no links to the site without permission. | Ask for permission to link. |
| SIRS (Schizophrenia International Research Society) | schizophreniaresearchsociety.org | Automated reading banned | The terms bar "systematic or automated data collection activities", scraping and data mining named, without written consent. | Only with written permission. |
| AWR Europe (Abdominal Wall Reconstruction Europe (MA Exhibitions / Mark Allen Group)) | awreurope.com | AI and data mining not allowed | Its organiser, Mark Allen Group, reserves all rights, including those for text and data mining and AI training, and bars commercial use. | Only with written permission. |
| Peer Review Congress (International Congress on Peer Review and Scientific Publication (JAMA Network / AMA)) | peerreviewcongress.org | AI and data mining not allowed | All rights are reserved, including those for text and data mining and AI training; its organiser, the American Medical Association, allows no copying without written consent. | Only with written permission. |
| BSI (British Society for Immunology) | immunology.org | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| BSPAD (British Society for Paediatric and Adolescent Dermatology) | bspad.co.uk | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| HC-UK (Healthcare Conferences UK) | healthcareconferencesuk.co.uk | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| BORS (British Orthopaedic Research Society) | borsoc.org.uk | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| UK-EGG (UK Eye Genetics Group) | ukegg.com | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| EHSF (European Hidradenitis Suppurativa Foundation) | ehsf-conference.com | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| ALEH (Asociacion Latinoamericana para el Estudio del Higado) | alehlatam.org | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| PAIRS (Pan Arab Interventional Radiology Society) | pairscongress.com | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| WHX (World Health Expo (WHX, Informa Markets)) | worldhealthexpo.com | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| AHAIC (Africa Health Agenda International Conference (Amref Health Africa)) | ahaic.org | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| MIPCC (Palliative Care McGill (McGill University)) | mcgill.ca | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| AACS (American Academy of Cosmetic Surgery) | cosmeticsurgery.org | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| LPF (London Pain Forum) | londonpainforum.co.uk | Asks for a human check | The site shows a check that the visitor is a person. Such checks are never worked around. | Manual yearly entry, or ask for a feed. |
| CASL (Canadian Association for the Study of the Liver) | hepatology.ca | Did not open | The site gave an error or no answer on 1 January 2027. | Look again in spring 2027; build the reader once it opens. |
| ASCEPT (Australasian Society of Clinical and Experimental Pharmacologists and Toxicologists) | ascept.org | Did not open | The site gave an error or no answer on 1 January 2027. | Look again in spring 2027; build the reader once it opens. |
| IDSOG (Infectious Diseases Society for Obstetrics and Gynecology) | idsog.org | Did not open | The site gave an error or no answer on 1 January 2027. | Look again in spring 2027; build the reader once it opens. |
| UICC (Union for International Cancer Control) | uicc.org | Refuses automated visits | The site answers 406 to the reader, although its rules were cleared on 1 January 2027. | Manual yearly entry, or ask for access. |
| Diabetes Canada | diabetes.ca | Refuses automated visits | The site answers the browser with "The URL you requested has been blocked" (1 January 2027), although its rules were cleared. | Manual yearly entry, or ask for access. |
| BAGP (British Association of General Paediatrics) | bagp.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| BIMDG (British Inherited Metabolic Disease Group) | bimdg.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ICHG (International Child Health Group) | internationalchildhealthgroup.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ARS (Anaesthetic Research Society) | ars.ac.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| BAPES (British Association of Paediatric Endoscopic Surgeons) | bapes.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| BNES (British Neuroendoscopy Society) | bnes.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| BOAS (British Ophthalmic Anaesthesia Society) | boas.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| Brit-PACT (British Psoriatic Arthritis Consortium) | britpact.co.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| BPOS (British Psychosocial Oncology Society) | bpos.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| BSD (British Society for Dermatopathology) | thebsd.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| BSOA (British Society of Orthopaedic Anaesthetists) | bsoa.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| HAS (History of Anaesthesia Society) | histansoc.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| PIER (PIER Network (Paediatric Innovation, Education and Research, Wessex and Thames Valley)) | piernetwork.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| RGPAS (Rural GP Association Scotland) | ruralgp.scot | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| Skin@Bath | skinatbath.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| SOBA UK (Society for Obesity and Bariatric Anaesthesia UK) | sobauk.co.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| UKFHD (UK Forum for Haemoglobin Disorders) | haemoglobin.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| SCOT (Scottish Committee for Orthopaedics and Trauma) | scotorth.com | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| SHS (Scottish Haematology Society) | scothaem.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| SSR (Scottish Society for Rheumatology) | scottishrheumatology.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| SHARP (SHARP (Scottish Heart and Arterial disease Risk Prevention) / Scottish Lipid Forum) | sharpscotland.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| SWLA (South Western Laryngological Association) | swla.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| USG (Ulster Society of Gastroenterology) | usge.co.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| WOS (Welsh Orthopaedic Society) | welshorthopaedics.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| BPPA (British Pakistani Psychiatrists Association) | thebppa.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| BAFPS (British Association of Filipino Physicians and Surgeons) | bafps.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| GBIHPBA (Great Britain and Ireland Hepato Pancreato Biliary Association) | gbihpba.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| EURLSSG (European Restless Legs Syndrome Study Group) | eurlssg.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ENTIS (European Network of Teratology Information Services) | entis-org.eu | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| EFPT (European Federation of Psychiatric Trainees) | efpt.eu | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ESAM (European Society of Aerospace Medicine) | esam.aero | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| EBMA (European Board of Medical Assessors) | ebma.eu | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| SIAC (Sociedad Interamericana de Cardiologia) | siacardio.com | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| LAHRS (Latin American Heart Rhythm Society) | lahrs.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| GHA (Gulf Heart Association) | gulfheart.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| PainSA (Pain Society of South Africa (PainSA)) | painsa.org.za | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| COSECSA (College of Surgeons of East, Central and Southern Africa) | cosecsa.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| CAU (Confederacion Americana de Urologia) | caunet.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| CAGP (Canadian Academy of Geriatric Psychiatry) | cagp.ca | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| SOMANZ (Society of Obstetric Medicine of Australia and New Zealand) | somanz.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| AOCNA (Asian and Oceanian Child Neurology Association) | aocna.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| APCA (African Palliative Care Association) | conference.africanpalliativecare.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| WCRI (World Conferences on Research Integrity Foundation) | wcrif.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ACTS (Association for Clinical and Translational Science) | hub.actscience.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| IEA (International Epidemiological Association) | ieaweb.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| APFCB (Asia-Pacific Federation for Clinical Biochemistry and Laboratory Medicine) | apfcb.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| PATS (Pan African Thoracic Society) | panafricanthoracic.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| APMEC (Asia Pacific Medical Education Conference (NUS Centre for Medical Education)) | medicine.nus.edu.sg | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| EAFPS (European Academy of Facial Plastic Surgery) | eafps.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| PASCAR (Pan-African Society of Cardiology) | pascar.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| ADPH (Association of Directors of Public Health) | adph.org.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| YAIRN (Yorkshire Anaesthesia and Intensive Care Regional Network) | yairn.co.uk | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| EDF (European Dermatology Forum) | edf-meeting.com | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| Lupus Academy (Lupus Academy (Stichting Lupus Academy Foundation)) | lupus-academy.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| Spine Society of Australia | spinesociety.org.au | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| Endocrine Society of Australia | endocrinesociety.org.au | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| SSA (Anaes) (Scottish Society of Anaesthetists) | ssa.scot | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| American Medical Student Association | amsa.org | No 2027 date yet | No dated 2027 meeting of its own on the pages that may be read on 1 January 2027. | Look again in spring 2027; build the reader once a date is out. |
| EM ODN (Clinical Networks: East Midlands (critical care, major trauma, spinal)) | eastmidlandsodn.org | Calendar may not be read | The robots file bars automated visits to the events calendar. | Ask for a feed, or manual yearly entry. |
| WM Perinatal (West Midlands Perinatal Network) | teamwmcn.nhs.uk | Calendar may not be read | The robots file bars automated visits to the events calendar. | Ask for a feed, or manual yearly entry. |

Not difficult, left out because their meetings are already on the site from another source: EuroMedLab (IFCC), Val d'Isère Vilgrain, UKPGS, BSOMP (from RCPath), BLRS, SBPR (at BritSpine).
