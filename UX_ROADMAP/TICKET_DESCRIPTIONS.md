# Ticket — Event description quality + AI model backups (saved 2026-12-05)

Status: **QUEUED — run after Brief C finishes.** May run at the same time as `TICKET_RESUS_COURSE_HUBS.md` (owner, 2026-12-05): use a separate git worktree, rebase on main before merging, and re-run the description check on the 7 Resus courses that ticket restores.

Paste into Claude Code:
```
Read UX_ROADMAP/README.md and UX_ROADMAP/TICKET_DESCRIPTIONS.md and run it as an HQ mission in its own git worktree. The owner has approved it.
```

## Owner update 3 (2026-12-06, evening) — after trial C; supersedes earlier rules where they differ
Trial C rewrites were accurate and fast (4 min / 50; facts verified on ESMO 2028, ESPID 2027, EAU masterclass); "rewrite only on change" works (second live run: 0 AI calls on RCGP/ESMO). Owner decisions:

1. **No sentence-count or length limit.** The priority is that an accurate description is present. One sentence is fine. Brief is preferred, but accuracy and presence come first. Remove the 2–3 sentence minimum (it caused 13 of the 20 "left" rows).

2. **Junk must never be published. Make this structural, not a list of patterns:**
   - **Only the description writer publishes a description.** Extractors, the remediator, the community path and any tool must no longer write `conferences.description` directly. Whatever text they find is stored as **source text** (input) only. The writer produces the published description from the cleaned event text, and the shared gate in `database.py` refuses any other writer (add a static test like the F3 writer test).
   - **A published description must positively describe the event:** it names the event or its subject and says what the event is or covers. Text that is about something else is refused as not a description: login or account prompts, hotel or travel booking, prices or promotions, venue-only or date-only lines, speaker name lists, menus, cookie or consent text, error pages, newsletter or social prompts.
   - **Full run:** every live description goes through the writer once, including the texts that were previously judged "already OK" (legacy copied text is how junk like ACR 3813 login text, RSNA 3144 hotel booking and AACR 947 name fragments got through). Keep the old text only where the writer can't produce one **and** the old text passes the positive check; otherwise blank it, with a reason code.
   - **Nightly safety net:** a code-only scan of every live description with the same positive check. Anything failing is removed at once (backed up) and queued for a rewrite, and the health page shows the count, which must be 0.
   - **Every junk type found is added as a test** from the real example, so it can't come back.

3. **Fees inside otherwise good text:** remove the fee sentence only, never blank the whole description. Restore RCGP 1949 and trim its fee.

4. **Every site the scraper reads must be readable for descriptions, no "list for later".** The trial failures were not unreadable sites; most were our own page-identity check refusing the page, or reading before the content had loaded:
   - **ESMO at scrape time** read about 190 characters because it captured the page before its content loaded. Wait for the event content (as the trial's browser read does).
   - **SBNS 4436 and AAGL 2166:** the browser read got 188 and 32 characters, the same loading problem. Wait for the content, or use the extractor's own detail read.
   - **RCR 1674 and 968** (`own_page_names_other_shell`), **ESGE 4004 and RSNA 3144** (`weak:acronym_row`), **BTOG 1627** (`weak:subject_absent`): the identity check is refusing the event's own page. Fix the check so the event's own URL from the scraper is accepted as its page.
   - **CHEST 3145** (`rejected:other_year`): the 2028 row points at a page about another edition. That is a refusal of the right kind, but the row needs the correct page; report it.
   - Use the same page the scraper reads for that event (same fetch path, render waits and extractor hooks). Report any site that still fails, with the exact reason, and fix it before the full run.

5. **Polish:** no postcodes; sentences describe the event, not the organising society.

Then: one quick review (proportionate bar), merge, a realistic time estimate including first page reads (about 1,840 events), the **full run** with backups, and a report (per-source outcomes, failure codes, the count of live descriptions failing the positive check, which must be 0, and total time). Stop for the owner.

## Owner update 2 (2026-12-06) — round C, supersedes earlier rules where they differ
Trial `trial-2026-12-06-20261206` reviewed by the owner's reviewer: about 38 of 50 good. **Not approved for the full run.** Keep the trial rows except **3149 (ASN Kidney Week)**: its topics came from the site menu, so restore it or rewrite it. Then do round C, run a **fresh random 50-event trial** (new seed, real writes with backups) and **stop for the owner**.

**Rule changes (owner):**
- **Dates and venue are allowed** in a description. Do not reject or retry because a draft mentions them. **Fees stay out**: if a draft mentions a price, the code removes that sentence; it does not reject the draft.
- **Rewrite only when needed:** a new event, a broken/junk/wrong description, or a real change to the event's own page content (e.g. new venue, programme, dates). Good existing descriptions are left alone.
- **Keep NVIDIA** (current chain).

**Speed and consistency (the trial's "llm_failed" rows were mostly our own checks rejecting drafts, plus a few empty answers, not timeouts):**
1. **Fix drafts in code instead of rejecting them.** Remove an offending sentence (fees, contact details, links) or a marketing word ("leading", "largest", "cutting-edge") and keep the rest; re-ask the AI only if what remains is too short. No rejection for a single word.
2. **One AI call per event.** The reply contains the description plus the page lines that support each sentence. Check those lines in code (exact match against the event's own text). Drop the separate fact-check AI call.
3. **Give the AI only the event's own main content.** Strip menus, navigation, footers, cookie banners, related-events blocks and fee or date tables. The same clean text is used for the check, so menu words can never support a claim (ASN 3149).
4. **Reuse the page the scraper already read.** Store each event's cleaned main text plus a **fingerprint** (hash) at scrape time; the rewrite uses the stored text and does not fetch the page again. Build this storage here; Brief F reuses it.
5. **Rewrite only when the fingerprint changes** (or the description is broken or missing). Write **new events' descriptions in the same pass that first scrapes them**, so listing pages that gain events only cost AI work for those events.
6. **Run 5–8 events at once** within NVIDIA's rate limits, with a **nightly AI budget and a queue**: new and upcoming events first, the rest carried to the next night.
7. **Model use:** fix the setting that makes the fast model return empty answers. Remove the 1T model from this job (keep it in the chain for other uses if needed). Use low temperature and a fixed length.
8. **Few-shot style:** show the AI 3–4 example descriptions in house style (2–3 sentences, own words, what the event is and covers), so output is consistent across sources.
9. **Remember answers:** if the same fingerprint was already processed, reuse the result.
10. **Label failures honestly:** timeout, empty answer, rejected by check, fetch failed, page refused — separate codes, reported separately.
11. **Date and venue check:** a nightly code-only check (no AI) compares any date or venue in a description with the event's stored fields. A mismatch flags the description for rewrite on the next run.

**Trial fixes still required:**
- **Junk never stays, even when the AI fails:** cookie or consent text (PAS 2990), joining instructions (RCR 1706/1707) and menu-heading lists (SABCS 1096) are blanked.
- **Stricter "already OK":** copied text that doesn't introduce the event (ESMO 3446, 3016), app/CME logistics text (DDW 3031) and text about the organisation instead of the event (ESR 3008 for ECR 2027) are rewritten.
- **No wrong blanks:** don't blank accurate text because a page couldn't be read (ASCO 848). Check why BTOG 1628 was refused.

**Trial report:** per-outcome counts, failure reasons by code, AI calls and tokens per event, minutes for the 50, and the **estimated time for the full run**. The target is a full run inside one night.

## Owner update (2026-12-05, evening) — supersedes the decisions below where they differ
Status: the first run is built on branch `feat/descriptions` (worktree `medconf-desc`), sample reviewed by the owner's reviewer. Changes:
- **Merge the code now** (quality check, insert-path gate, fixed nightly fixer, template removals, model chains, website), so tonight's remediator cannot refill the 5 blanked rows. The migration dry-run script must exit non-zero when an assertion fails.
- **Format (owner, unchanged in spirit):** one simple, brief, accurate description per event — 2–3 sentences in our own words on what the event is and what it covers, written only from the event's own page. **No separate "Who it's for" / "Why go" sections.** Not copied organiser text and not blank. No dates, fees, venue, emails or links. The goal is that what is there now becomes accurate, not a new layout.
- **Read pages exactly as the scraper does** (same fetch path incl. browser fallback; Advance HE via its `/wp-json/wp/v2/events` feed). `no_source_text` / `page_refused` is a fault to fix per source, not a reason to blank (the sample had every ESMO, AACR and EANM row at no_source_text). Re-check `own_page_names_other_shell` refusals for false positives.
- **Every claim supported by the page:** an automatic check compares the brief with the page text and rejects anything not found there (sample failures: venue/hotel names in 4400; "hybrid with face-to-face sessions" for the on-demand recording 4040).
- **Rewrite accurate-but-copied or thin text into the brief format** (e.g. 2579, 1467, 2287, 2438) rather than keeping or blanking it. Descriptions that already pass the check and are accurate stay as they are. Junk is never kept (1620 travel-reimbursement table, 3843 personal email addresses, 4513/4261 fees in the text).
- **Blank only when the page has no usable text** (title-only or error page); list every blank with its reason.
- **Trial run straight after the fixes (owner, 2026-12-05), then everything:** as soon as the fixes are built, reviewed and merged, immediately apply them to a **random 50 live events** (spread across sources, incl. ESMO, AACR, EANM, Advance HE, RCGP, RCR, SAM, SCCM). This is a real write, with the old text backed up. Write `reports/descriptions/trial_50.md` (id, title, page URL, old text, new text, outcome) and **STOP for the owner's review**. If the trial is approved, apply to all remaining live events in one run, then report per-source counts (rewritten / unchanged-OK / blank + reason), a random 50 before/after, and NVIDIA tokens and time. If the trial shows a problem, fix it, restore the 50 trial rows from the backup, and re-run the trial. Old text is kept for 30 days (backup column or the holding table), with a restore tool.

## Owner decisions (2026-12-05) — binding
1. Description style: **2–3 sentences, about 40–80 words, facts only from the event's own organiser page** — what the event is, who it is for, main topics/format. **No dates, fees or venue** in the description (shown elsewhere on the page; they go stale).
2. The project's AI model may rewrite every description that fails the quality check (~540 today); a **50-event before/after sample** is shown to the owner before the rewrites are applied in bulk.
3. When no good description can be produced: leave it **blank** and show "The organiser hasn't published a summary — see the organiser's site" on the event page (no template filler).

## Audit evidence (2026-12-05, all 1,875 live events incl. non-clinical; ~1,330 OK)
| Problem | Count | Main sources | Examples (id) |
|---|---|---|---|
| Wrong information | ≥ 10 confirmed (only the 236 descriptions containing a date could be checked automatically) | various | 2814 ESOC 2027 → describes a BIASP trainees' weekend in March 2021 + a Ukraine statement; 3195 UKITE 2026 → "UKITE 2025 will take place … 5th–12th December 2025"; 2728 39th European Congress of Pathology → describes the 38th (Stockholm, Sept 2026); 2705 RCOG World Congress 2027 → a list of past key dates; 4023 RCOphth Portfolio Pathway → Feb 2026 date |
| Generic template (title/date/place restated) | 105 | Advance HE 46, ESMO 25, EANM 21, EADV 6, ESAIC 4, SCCM 3 | ESAIC "EEG Bootcamp: an anaesthesiology and intensive care meeting listed in the ESAIC events calendar. The event website has the programme and registration."; Advance HE "…: an Advance HE Member Benefit Event running …, delivered online. See the booking page for programme details." |
| Wrong text picked up (fees/admin, menus, page code, cookie text, raw URLs) | 29 | BSGE 5, ERS 2, RCEM 2, SAM 2, BIA, BDIAP, BSIR, BAPM, BASL, BTS, AUGIS, ACEP … | 4111 BIA/ICS Joint Study Day "All prices are VAT exempt. Members benefit…"; 2668/2669 ERS "Registration Bursaries Accreditation Overview … {"@context"…"; 590 RCEM ends in raw JSON; 2698 BSGE "Registration now OPEN Please visit https://…" |
| Cut off mid-sentence | 96 | RCR 41, SAM 14, AACR 4, BSGE 4 | 968 RCR "…delegates are invited to"; 1096 SABCS "…breast cancer and prem"; 540 RCSEng "…navigated the r…" |
| Empty | 90 | RCEM 11, ERS 11, BTS 9, ESMO 7, AACR 7 | — |
| Too thin (< ~20 words) | 223 | RCGP 54, RCPsych 14, RCEM 11, BAUS 11 | 206 RCGP "Informative session on financial matters for mid-career GPs." |
**Not problems (checked):** repeated sessions sharing one description (e.g. 13 × "RCR Portfolio Pathway Drop-in") are fine; Advance HE "Personal Development Course 4/5" = external-examiners course is accurate (checked on advance-he.ac.uk).

## Root causes (checked in code)
- Template sentences generated deliberately when a page has no obvious summary: `extractors/advance_he.py:423`, `extractors/eadv.py:191`, `extractors/esmo.py:1250`, plus the EANM/ESAIC/SCCM equivalents.
- Character caps that cut mid-sentence: e.g. `extractors/rcr.py:291` (320 chars + "…"); SAM and others similar.
- "First paragraph" extraction picks up fee notes, menus and JSON-LD.
- Nothing compares a description's year/edition with the event's own year (previous-edition text survives).
- `remediator/fixers/description.py` only fills EMPTY descriptions; it never improves templates, thin or cut-off text.

## Step 0 — AI model backups (do first)
NVIDIA key works, but the model check (`probe_models.py`, run 249, 2026-12-05) shows only ONE live model per chain: text `nvidia/nemotron-3.5-lightning-30b-a3b` LIVE, `meta/muse-glimmer-30b` and `openai/gpt-oss-20b` DEAD (410); vision `meta/muse-glimmer-30b` DEAD (still primary), `nvidia/nemotron-3.5-super-vl-120b-a12b` LIVE, `meta/llama-3.2-11b-vision-instruct` DEAD.
- Find currently live NVIDIA-hosted models (real completions, not `/v1/models`), give each chain ≥ 2 live backups, put a live model first in the vision chain; update `config.py` defaults AND every workflow's `KIMI_MODEL_CHAIN` / `KIMI_VISION_MODEL_CHAIN` (scrape-daily, remediator-daily incl. the community job, enrich-submissions, any others); log the rotation in `vision.py` / the runbook.
- `probe_models.py`: a chain with only one live model → **warning annotation + non-zero "degraded" signal visible in the run summary** (still not red); whole chain dead → red as now.

## Fixes
1. **Shared description quality check** (one module used by every extractor, the insert path, the remediator and the audit): reject empty; template/filler wording; fees/admin as the main content; menus, code/JSON, cookie text, URLs/emails; text not ending a sentence; fewer than ~20 words or just the title; a year/edition that doesn't match the event (year older than the event's year, "UKITE 2025" on a 2026 event, "was held", "38th" on a "39th" event); text about a different event (no overlap with the event's subject AND names another event/organisation). Store a `description_quality` reason code.
2. **Rewrite tool** (dry-run default, `--apply` with compare-and-swap): for every live row failing the check, fetch the event's own page (robots_gate + identity gate as discovery does), clean it, and have the text chain write a description to the owner's style using ONLY that page text (prompt forbids dates, fees, venue, invented facts). Every output must pass the quality check AND mention the event's subject; otherwise write NULL. Log source text hash + model used.
3. ~~Owner sample first~~ — superseded by the owner update above: apply in one go with old text backed up, then report a random 50 before/after.
4. **Per-source fixes:** remove the template generators (Advance HE, ESMO, EANM, EADV, ESAIC, SCCM) — pages without a summary go through the rewrite path or stay NULL; cut at sentence boundaries, never mid-sentence (RCR, SAM, any other caps); fix the junk pick-ups (ERS nav/JSON-LD, RCEM JSON, BSGE URL text, BIA/ICS fee note, RCOG "Key dates"); fix the confirmed wrong-information rows straight away (2814, 3195, 2728, 2705, 4023 and any others the check finds).
5. **Ongoing:** the nightly remediator runs the check on new/changed rows and rewrites a capped batch per source within its existing time budget; `coverage_report.py` gains a `description_ok_pct` per source (drop → red like fees/venue); a one-off duplicate-text report is not needed (repeats of the same session are allowed).
6. **Website:** when the description is NULL, show "The organiser hasn't published a summary — see the organiser's site" (link to organiser/booking URL); no "About this event" filler.
7. **Small extra (owner, 2026-12-05) — fee wording for local-centre courses:** for events with `schedule_type = 'local_centres'` (Resus ILS, ILS Recert, e-ILS, PILS, PILS Recert, ePILS), the Fees box says "**Fees are set by each course centre** — contact a centre for the price.", and its link goes to the same course page as the "Find a centre near you" button. This replaces "Registration fees are listed on the organiser's site", which is wrong for these courses: Resus says the cost of a place varies by centre. Website-only; every other event keeps its current fees wording.

## Acceptance
- D0 every model chain has ≥ 2 live models (probe log), vision chain starts with a live model; single-live-model warning tested.
- D1 quality-check unit tests cover each rejection reason with the real examples above (and keep 10 good descriptions passing, incl. the Advance HE external-examiners one and an RCR drop-in).
- D2 trial_50 reviewed by the owner before the full run; after-run report: counts per source (rewritten / unchanged-OK / blank + reason); random 50 before/after; old text backed up and restore tested.
- D3 after apply: no live description fails the check except NULLs; the 5 named wrong-information rows fixed; template generators gone.
- D4 no description contains a fee, date or venue that contradicts the event's stored fields (automated check).
- D5 website NULL state shown on a production build (screenshot desktop + 390 px).
- D6 coverage report shows `description_ok_pct`; baseline refreshed.
- D8 the 6 local-centre courses show the "Fees are set by each course centre" wording (signed-in + public teaser where fees appear); other events unchanged.
- D7 NVIDIA token use and wall time for the backlog run recorded on the board (estimate: ~1–1.5 M tokens, ~1 h).

Report back: commit range, gate run id, the before/after counts, the sample file, model chains now in use.
