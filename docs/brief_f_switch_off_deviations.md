# Brief F — behaviour that changed for data-contract-OFF sources

Board design 1 says a source the switch (`DATA_CONTRACT_SOURCES`) does not name keeps its old behaviour "byte-identical". The
scraper's own write loop honours that (the switch-off equivalence tests in `medconf-scraper/test_scraper_contract.py`
compare the new scraper against a frozen pre-Brief-F copy and stay green). A few fixes made during Brief F are NOT behind the
switch on purpose: they correct wrong data for every source and were ordered as fixes, not as contract rules. This file
records them as deviations from "byte-identical" so the owner can see exactly what an OFF source does differently.

Recorded 2026-12-09 (fix wave 5). Everything below is an intended fix; none of it writes through the contract, quarantines
or needs a ctx.

## 1. Remediator fixers (`medconf-scraper/remediator/fixers/`), every source

| fixer | change | why |
|---|---|---|
| `format.py` | A booking-button label ("Book online for this event", "Register online", "Pay online") is no longer read as "the event is online" (`_CTA_VERB ... online` is ignored). | LINC 3319 was turned `online` by its "Book online" button (T4c). |
| `venue.py` (venue LLM step) | The LLM sees only the event's MAIN content (`main_content(page_text)`: menus / site header / footer removed), not the page head. | It took the menu entry "ASM Liverpool" as LINC's city (T4c, FW1 fix 6). |
| `venue.py` (city step) | Same main-content rule for the city prompt and its location context. | Same incident. |

The remediator's contract discipline (fill only NULL / flagged fields, CAS through `database.remediator_*`) applies only to
contract-ON sources; for OFF sources the write path is the pre-Brief-F one apart from the two prompt inputs above.

## 2. Community-calendar family (`extractors/community_calendar.py`): EANS 159, ABN 160

The listing is read from the public YourMembership events RSS feed (`<root>/resource/rss/events.rss`, fetched through
`extractors/structured.Fetcher`: robots per hop, 1 req/s per host, DOCTYPE refused, private-address refusal per redirect hop)
before the challenged calendar HTML (T9, FW3b L3/L5). An event whose page stays behind the challenge takes its detail from the
feed item (`rss_detail`). Owner decision 2026-12-08: reading a public feed when the HTML is challenged is an approved route.

## 3. Shared readers

| module | change |
|---|---|
| `remediator/fixers/venue.py` `main_content` | see 1 (venue LLM sees main content only). |
| `fee_rules.py` | Used directly by the BTOG, ESMO, AACR and Advance HE extractors whatever the switch says. FW5 (H-3): a travel-distance band label ("Up to 100 km", "over 400 miles": ESMO preceptorship travel-support rows) is refused as `fee_travel_grant`. FW5 (LOW c): an inclusion note "Trainee - accommodation included", "Delegate (2 nights accommodation included)" is a ticket, not a hotel fee (it used to be refused as `fee_hotel`). Fix wave 3 M4 earlier: "Early / Late / Standard booking fee" is the ticket price of that window; "(meals included)" is an inclusion. FW6 (H-3): these extractors' tiers are also refused when the label is a sponsor / exhibitor level ("Bronze / Silver / Gold / Platinum Level Price", "Gold Package", "Platinum Sponsor"; not "Gold member"), a lunch / breakfast symposium or a symposium / speaking / presentation slot, a product theatre, a publication / paper / article processing charge, a stand-alone certificate ("Certificate (Mandatory)"; not a certificate course), CME / CPD credits sold as an add-on ("30 CME/CPD Credits", "CME Credit Fee · ..."), a stand-alone breakfast, or a basket line ("Subtotal", "Total", "VAT"). Census of the live labels these rules newly refuse: 37 tiers, all non-tickets, none from BTOG / ESMO / AACR / Advance HE (reports/accuracy/fw6_fee_rule_census.md). FW7 narrows those refusals (whatever the switch says): a breakfast seminar / meeting / session is a ticket ("Delegate - Breakfast Seminar"); a lunch / breakfast symposium with delegate / registration / ticket wording and no sponsor / slot wording is a ticket ("Lunch symposium delegate"); a metal-level package that names congress / delegate access is a ticket ("Gold package (full congress + workshop)"); "Silver Level · Member" is a member ticket; a non-clinical breakfast event is a social event. Fresh census: 0 live tiers change verdict in either direction (reports/accuracy/fw7_fee_rule_census.md). |
| `contradiction_scan.py` (measurement, every source) | Its `fee_label_denylist` check calls `fee_rules.deny_reason`, so the FW6 deny additions raise that advisory count (no write). |
| `extractors/http_fetch.py`, `browser.py`, `extractors/esmo.py`, `aacr.py`, `acep.py`, `eanm.py` page capture | `evidence.record_page` calls (FW3 C2; FW5 H-2 records the LANDED URL). A no-op outside `evidence.capture_pages()`, which only a contract-ON detail extraction opens: no OFF behaviour change. |
| `extractors/esmo.py`, `aacr.py`, `acep.py` `_walk_incomplete` (FW7) | Set only inside `evidence.capture_pages()` (a contract-ON detail extraction), when the fee page was not read; and `scraper.py` reads it for these non-ALWAYS_REDETAIL sources only as the contract tier write's `partial_read`. No OFF behaviour change (test_fw7_review_fixes.py checks the key is absent outside a capture). |
| `extractors/discovery.py` `fees_read_incomplete` marker (FW7) | Added to the evidence trail only when `discover(..., contract=True)`; scraper.py uses it only on the contract tier path. No OFF behaviour change. |
| `extractors/acep.py` `_evidence_texts` (FW5 M-2) | Emitted by the extractor, but `llm_agent` forwards `_evidence_texts` only for contract sources and `scraper.py` pops it unconditionally: no OFF behaviour change. |

## 4. Extractor fixes (all sources of that extractor, switch on or off)

| source | change (ticket) |
|---|---|
| AACR 18 | `_parse_registration_tables` labels each table with its own banner and column headers (in-person / virtual income bands no longer mislabelled; 66 tiers on the Annual Meeting 2027) (FW4). |
| EANM 51 | Microsite venue / city from "will take place ... in Hamburg" (gazetteer + normaliser) (FW4). |
| ESMO 17 | Legacy `_pricing_from_esmo_fee_table` (shifted labels, rows 883 / 887 / 889 / 890 / 1138) deleted; registration fees from the Nuxt payload's tables (table-driven), grid metadata for `fee_rules.check_grid` (T9). |
| BTOG 14 | Fees only from the registration slice via `fee_rules.scan_ticket_amounts` (exactly 3 delegate rates; sponsor / industry / hotel / per-day rows refused) (T9). |
| ACEP 59 | `_bad_venue` (streets / states / "City, State" are not venues), microsite venue wins, organiser URL check, `_evidence`, `Sponsor` -> `organiser_name`; a failed organiser fetch no longer nulls a stored venue (T7 / T9). |
| RCR 11/12 | Own "Location of the event" block (ATOM -> Bristol), not the footer address (T9). |
| Vascular Society | Site chrome stripped before the venue read (LINC -> Leipzig) (T9). |
| Advance HE 53 | Listing + detail from `/wp-json/wp/v2/events` (+ pages API), `DETAIL_NAVIGATION = False` (T11, FW1). |
| `extractors/organiser.py` + emitters | `organiser_name` emitted (BSGE 2705 -> RCOG, Tribe, ACEP, ENT UK, community calendars); written only when the column exists and the value is non-empty (FW1). |
| `specialty_or_default` / SPECIALTY_V2 | Specialty v2 runs only when the class opts in AND the contract is on (`specialty_v2_active()`); OFF sources keep the old classifier byte-for-byte (FW3 M2). Not a deviation; listed because it was reviewed. |

## 5. Not deviations (checked)

* `scraper.py` contract loop, freshness plan, detail hash, degraded-read rule, tier / session replace: only when
  `data_contract.contract_on(source_id)`; the OFF branch makes exactly the pre-Brief-F database calls (equivalence tests).
* `database.py` write functions: OFF = the old delete + insert / update (no ctx needed, nothing quarantined).
* FW5 contract changes (place evidence, identity tokens, stored-tier evidence rule, note rule, listing-URL rule, start_time
  normalisation, twin sessions, restore re-attachment): contract-ON paths and the restore tool only.
* FW6 changes other than `fee_rules` (empty-parse stored-tier evidence, `evidence.main_text` chrome rule and the linear
  matchers, logo-only `<h1>`, quarantine copy dedupe, twin-session pairing by time, EANM landed-URL capture): contract-ON
  paths only (`evidence` page reads run inside the contract loop; `record_page` is a no-op outside `capture_pages()`).
