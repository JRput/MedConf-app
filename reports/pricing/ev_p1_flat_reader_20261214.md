# EV-P1: flat text price reader switched off (2026-12-14)

Owner instruction: prices come only from fee tables, labelled fee lines ("Registration fee: £100") or the page's structured
data. Otherwise the event shows no price. Live prices the flat reader already wrote are re-checked once. They are kept,
and flagged if a kept reader cannot confirm them. Nothing is removed.

## 1. The rule (Level 2)

The rule is written once, in `medconf-scraper/remediator/fixers/pricing.py` above `labelled_fee_tiers`.

**Readers that stay:**
- markup fee tables (`pricing_tables`)
- the fee matrix (`fee_matrix`)
- fee images (vision)
- JSON-LD offers and Eventbrite ticket data
- **labelled fee lines**

**What counts as a labelled fee line.** An amount is read only when page structure, not sentence wording, bounds its label:

| form | example | read? |
|---|---|---|
| L1: the label ends in a colon and one amount follows it directly | `Registration fee: £100`, `Member: EUR 300. Non-member: EUR 450.` | yes |
| L2: a table-cell boundary (pipe or tab) sits right before the amount | `Member \| £300` | yes |
| L3: a whole line holds the label and one amount, nothing else (an optional "+ VAT" may follow) | `Early bird £200` on its own line | yes |
| running text | `Consultant £300 Trainee £200`, `Cost £1400 including lunch` | no |
| two amounts for one label | `Member: £300 £400`, `Fee: £100 (£120 after 1 May)` | no |
| a sentence or side charge | `Register now for £300`, `less the $75 cancellation fee`, `Cancellation fee: £50`, `Registration: £100 cancellation fee applies` | no |

Further conditions:
- The label is 1 to 8 words, contains no sentence punctuation, and does not end in a lower-case function word.
- The D4-ACP page verdict (`label_shift.text_readers_refused`) still runs first. A page it refuses yields nothing.

**Known gap:** a `<dt>` / `<dd>` pair, once flattened into running text, is not read. No markup reader for it exists yet.

## 2. Code paths switched off

The flat readers stay callable for:
- the label_shift verdict
- `tools/repair_fee_shift.py`
- `tools/recheck_flat_prices.py`

`test_ev_p1_flat_reader_off.py` fails on any other use inside `remediator/`. Every storing caller now uses `labelled_fee_tiers` or nothing:

| route | before | now (method name) |
|---|---|---|
| `fix_pricing`, own page | `_text_pricing_sweep` (`text_regex`) | `labelled_line` |
| `fix_pricing`, guessed fees page | `_text_pricing_sweep` (`text_regex_fees_page`) | `labelled_line_fees_page` |
| promoted-pattern replay | re-runs `fix_pricing` | the same as `fix_pricing` |
| explorer, own page | `tab_text_regex` | `labelled_main` |
| explorer, same-site sub-page | text, then table | table, then `subpage_labelled` |
| `_external_page_tiers` (external / organiser / two-hop / nav / rendered / ticketing pages) | matrix, text, table, flat | matrix, table, `labelled` |
| `_follow_registration_subpages` | text, then table | table, then `labelled` |
| documents (`_tiers_from_document_text`) | `_text_pricing_sweep` + plain-number fallback | labelled lines + plain-number fallback, which is now skipped too when the verdict refuses (closes ACP-R3 LOW-1) |

**Not changed:** `llm_full_context`, the LLM pass over the accumulated page text. It is also text-based, but it was not named in this ticket and it stays on. It needs an owner decision (see §5).

## 3. Measurement: live tiers written by the flat readers

**Method.** `tools/recheck_flat_prices.py` attributes tiers with evidence:

1. It reads every remediator report: local `reports/remediation/` plus all 571 unexpired `remediation-reports-*` artifacts of `remediator-daily.yml`, covering 2026-11-15 to 2026-12-13. That is 592 unique pricing patches over 49 report days.
2. A live tier is attributed to a patch when it was written by the remediator (or by an unknown writer, `written_by` NULL), the patch is for the same event, and the tier's `created_at` falls inside that run's window (`run_at - duration - 10 min` to `run_at + 1 min`).
3. The patch method decides the reader.
4. Unattributed tiers are split by whether `created_at` falls inside one of that source's scraper runs (`scraper_logs`).

**Results.** There are 6,241 live tiers. Of these, 3,970 were written by the scraper and are out of scope. The other 2,271 have `written_by` NULL or `remediator`:

| class | tiers |
|---|---|
| **flat / inline text readers (attributed)** | **99** |
| document reader (labelled and plain-number lines cannot be separated) | 39 |
| other readers (`subpage_table` 64, `free_event` 2) | 66 |
| inside a scraper run (scraper-written) | 1,436 |
| **unattributed: no report covers the write** | **631** |

**Attributed text-reader tiers by method:**

| method | tiers |
|---|---|
| text_regex | 28 |
| external_flat | 27 |
| subpage_text | 16 |
| external_subpage_text | 8 |
| text_regex_fees_page | 8 |
| external_text | 6 |
| subpage_rendered_flat | 5 |
| ticketing_text_text | 1 |

For 54 of the 99, the tier's label also appears in the report's patch value. For the other 45, the report truncated the value, so the match rests on the same event plus the run window.

**Unattributed (631).**
- By writer and month: NULL Sep 3, NULL Oct 584, remediator Oct 4, remediator Nov 40.
- Not covered: remediator runs before 2026-11-15, except the local report days 09-21, 09-23, 09-26, 09-30, 10-03, 10-05, 10-06, 10-09, 10-13, 10-14, 10-21, 10-22, 10-24, 10-30, 11-09 and 11-14 (each keeps only that day's last run). The GitHub artifacts for those runs have expired. Every remediator-tagged tier from 2026-11-15 onwards is attributed.
- By source: 65 EASL 216 · 12 RCR 74 · 81 EADV 54 · 59 ACEP 32 · 117: 29 · 18 AACR 24 · 25 RCPSG 22 · 60 ERS 21 · 9: 15 · 52: 15 · 122: 12 · 28: 10 · 51: 10 · 56: 10 · 87: 8 · 37: 7 · 70: 6 · 20: 6 · 126: 6 · 149: 6 · 129: 5 · 131: 5 · 22: 4 · 79: 4 · 40: 3 · 118: 3 · 128: 3 · 26/38/58/72/130/134: 2 each · 6/14/31/57/73/74/104/125/159: 1 each.
- The share of these that the flat readers wrote **cannot be stated**.
- Caveat on the scraper-run split: a manual remediator run that overlapped a scraper run would be counted as scraper-written.

## 4. Re-check (dry run)

**Run:** 2026-12-14 on the laptop, alone, without `--limit`. Exit code **0**. Nothing was written.

**How it fetched:** each attributed reading's page once, through `extractors.http_fetch.fetch_html` with no browser fallback. robots.txt was read first, with at least 2 s between requests to one host.

**Verdicts:** CONFIRMED = a kept reader shows the same amount, currency and a compatible label. UNCONFIRMED = the page was read and no kept reader shows the price. UNREACHABLE = robots / fetch failure / no URL.

| source | confirmed | unconfirmed | unreachable |
|---|---|---|---|
| 5 | 1 | 1 | 0 |
| 9 | 0 | 2 | 0 |
| 12 | 0 | 10 | 0 |
| 32 | 0 | 0 | 4 |
| 35 | 2 | 0 | 0 |
| 37 | 1 | 0 | 4 |
| 52 | 4 | 1 | 0 |
| 66 | 0 | 1 | 0 |
| 73 | 0 | 1 | 0 |
| 79 | 0 | 7 | 0 |
| 84 | 0 | 2 | 0 |
| 88 | 2 | 0 | 0 |
| 90 | 0 | 14 | 0 |
| 96 | 0 | 5 | 0 |
| 121 | 0 | 1 | 0 |
| 122 | 0 | 4 | 0 |
| 125 | 0 | 9 | 0 |
| 126 | 1 | 5 | 0 |
| 129 | 0 | 1 | 0 |
| 130 | 0 | 0 | 4 |
| 133 | 8 | 0 | 0 |
| 163 | 4 | 0 | 0 |
| **total** | **23** | **64** | **12** |

**UNREACHABLE reasons:** 8 had no URL (an external method whose host matches no stored organiser or booking link), and 4 fetches failed.

**Spot checks:**
- **RCR 12 (10 tiers):** `my.rcr.ac.uk` is a JavaScript (Salesforce) portal. The static fetch carries no prices at all, so its 10 "unconfirmed" really mean "not readable without a browser".
- **DDW 90 (pgcourse.org):** a genuine UNCONFIRMED. The page has an early / advance / on-site three-column grid in running text, and each stored price has lost its column ("AGA/ASGE Member Associate (MA)" USD 199 is the early-bird price).

The tool now also prints how many UNCONFIRMED tiers have the amount absent from the static page altogether (added after this run; the run was not repeated, to keep to one fetch per page).

**Applying flags:** `--apply` (not run) flags each event that holds an UNCONFIRMED or UNREACHABLE tier. It writes `contract_flags`, field `pricing_tiers`, reason `flat_reader_unconfirmed` / `flat_reader_unreachable`, through `database.record_contract_flag`. An existing flag is left as it is. No tier is touched.

**To repeat on the GitHub runner:** download the artifacts with `gh run download <id> -p 'remediation*'`, then run `./.venv/bin/python tools/recheck_flat_prices.py --reports ../reports/remediation --reports <dir>`. Add `--source N` or `--limit N` to scope it.

## 5. Open for the owner

- **The 631 unattributed tiers.** Accept "unknown", or re-check them by page instead of by method. The latter needs a rule for which page to read, since `evidence_url` is NULL on every one.
- **`llm_full_context`.** This LLM-over-text pricing pass is still on. Should it be switched off too?
- **Effect on new prices.** Pages that previously got a price from running text ("Registration fees: Member £120, Non-member £180") now get none. The coverage gate may show fee coverage falling for remediator-filled events. Under the data contract this is the intended outcome.

## Fix wave EV-FX1 (review EV-R, 2026-12-14)

**MEDIUM-3 closed.** The colon form glued site chrome into the label on whitespace-collapsed text. Now:
- **Newline-preserving text on the routes this wave owns.** `fixers.pricing.fee_lines_text(html)` (a newline at every block
  boundary, inline tags as spaces) and `fee_reading_text(text, html)`: a text that already has line breaks is read as given;
  a collapsed text is replaced by the line text of its HTML only when re-deriving the collapsed text from that HTML gives the
  same string (a window of a shared page, a sub-page text or a stripped copy is read as given). Used by `fix_pricing` steps 1
  (row `_page_html`) and 3, `explorer._external_page_tiers`, the external / own-site registration sub-page walks, the main-page
  labelled read, and `_rendered_fee_tiers` (no longer joins innerText lines with spaces).
- **Colon-label rule (Level 2).** The label runs from the start of its line or the previous amount to the colon; an earlier
  ":" / "|" / TAB in that stretch refuses it; at most 6 words; a site-chrome word (home, about, contact, menu, login, search,
  news, cookies, privacy, basket, cart, account, skip, sitemap, newsletter, donate, careers, events, accessibility) refuses
  it; a digit refuses it unless it is a year (19xx/20xx), a day count ("Day 2", "2-day") or a date ("1 March", "March 1"); a
  leading section heading word (fees, prices, tickets, costs, rates, registration, ...) glued to a capitalised non-fee word is
  dropped ("Fees Member" -> "Member"). The pipe / TAB (L2) and whole-line (L3) forms are unchanged.
- **"surcharge"** joined the side-charge words (label and the words after the amount).

Reviewer probes now: "Home About Events Contact Fee: £300 Book now" -> no tier (with markup lines: "Fee" £300); "Charity no:
1234567 Fee: £100" -> no tier; "Fees Member: £300 Non-member: £400" -> Member £300 / Non-member £400; "Late booking surcharge:
£25" -> no tier; "Tickets Consultant: £300 ..." -> Consultant / Trainee / Nurse. Tests: `test_ev_fx1.py` MEDIUM-3 section (12,
the 8 storing-behaviour ones red on 5a9bcba, the 4 kept-label ones green on both). Residual (outside the write set): the remediator fetcher's own httpx text
(`remediator/fetcher.py`) and promoted-pattern sub-page texts are still whitespace-collapsed when no matching HTML is at hand;
the colon-label rule is the guard on those. Not changed (LOW-C, owner decisions): `fix_pricing` step 2's £0 "Standard" tier from
free wording, `_tiers_from_document_text`'s plain-number fallback, `llm_full_context` LLM pricing.

## Owner night 2026-12-14 (NT-1): the clear-source rule covers the AI pass and the document plain-number fallback

Owner: "apply the clear-source rule to the AI pricing pass (llm_full_context) and the plain-number fallback for documents -
neither stores new prices. Keep £0 from explicit 'free' wording. Stored prices untouched."

- **`llm_full_context`** (`medconf-scraper/remediator/explorer.py`, end of `explore_for_pricing`): the AI pass still runs, but
  its result is always `not_found` with no value, so no writer receives its tiers. Level 2 - how its findings are surfaced: one
  audit-trail note (it lands in the remediator's JSON report) `not_stored_llm: N tier(s) seen by the AI pass, located on <url>
  (<identity>) | not locatable on any eligible page: <label amount currency; ...>` (first 10 tiers, 600 characters max).
  Nothing is written.
- **Documents** (`_tiers_from_document_text`): the plain-number fallback ("Member  450" under a currency word, made into a
  pseudo table for the shared parser) is removed with its `_PLAIN_FEE_LINE_RE`. PDFs / DOCX give labelled fee lines only; a
  document with none gives no price.
- **Kept:** `fix_pricing` step 2's £0 "Standard" tier from explicit free wording; fee tables, labelled lines, fee images,
  JSON-LD. Stored prices are untouched (no repair tool, no database write).
- Guard tests (`medconf-scraper/test_ev_p1_flat_reader_off.py`, the 7 `test_nt1_*`): on 5c0df98 **5 failed, 2 passed** (the
  2 are the kept behaviours: labelled document lines, free wording -> £0); after this change **7 passed**. Tests that
  expected the removed behaviour were flipped: `test_provenance.py` (llm_full_context now records, never stores),
  `test_pdf_fees.py` / `test_remediator_money.py` (plain-number documents give no tier; labelled-line documents still do).
