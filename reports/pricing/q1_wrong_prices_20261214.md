# Q1 — other likely-wrong prices (ticket R-T2), 2026-12-14

Read-only review of 18 live events (the owner's list counts 16; ACEP 2563–2567 is five rows). Pages were fetched once each
through `extractors.http_fetch.fetch_html` (robots.txt first; Playwright fallback where httpx got 403). Only short quotes next
to a price are reproduced.

Every stored tier on these 18 events was written **before the data contract, by the remediator** (`written_by` NULL, no
`evidence_text`, `evidence_url` NULL). No scraper run wrote any of them: each `created_at` falls minutes or hours after
that source's scrape run in `scraper_logs` and inside a remediator run (report or job log quoted per event).

## Verdict summary

| events | source | tiers | verdict | reason | page checked |
|---|---|---|---|---|---|
| 2563, 2566 | ACEP 59 | 2 each (USD 75) | REMOVE | cancellation / admin fee | yes |
| 2564, 2567 | ACEP 59 | 2 each (USD 200) | REMOVE | cancellation fee | yes |
| 2565 | ACEP 59 | 2 (USD 1,345 / 1,515) | REMOVE | other edition (2027 rates on the 2028 row) | yes |
| 2943, 2944 | CRF 80 | 4 each | REMOVE | card hold, nonrefundable fee, TCT 2026 prices | yes (source page now 404, see below) |
| 3007, 3010, 3011, 3012, 3014 | Euretina 86 | 6 each | REMOVE | other edition (Vienna 2026 congress / EIS 2026 fees) | yes |
| 2030, 3068, 3469 | FICM 41 | 3 each | REMOVE | membership subscription rates | yes |
| 2786, 2787, 2788 | ERA 69 | 6 each | REMOVE proposed, **unverified-page**, held by default | same site-wide set on three different events | no (blocked) |

Relabels: **none**. No tier here is a genuine price of the event it sits on under a bad label (ACEP 2565's prices are genuine
but belong to the 2027 edition, row 2562, which already stores them correctly labelled).

## Per event

### ACEP 59 — cancellation-policy sentences (2563, 2564, 2566, 2567)

| event | page the tiers came from | reachable | tier ids | label | amount | created_at |
|---|---|---|---|---|---|---|
| 2563 LAC 2027 | https://www.acep.org/lac/general-info/frequently-asked-questions | yes | 65123 / 65124 | "Full conference registration, less the" / "For these instances, the full conference registration fee, less the" | USD 75 / 75 | 2026-10-07 11:52:41 |
| 2566 LAC 2028 | same | yes | 65534 / 65535 | same pair | USD 75 / 75 | 2026-10-08 12:00:01 |
| 2564 ACEP27 | https://www.acep.org/sa/general-information/frequently-asked-questions | yes | 69166 / 69167 | same pair | USD 200 / 200 | 2026-10-13 12:23:00 |
| 2567 ACEP28 | same | yes | 67767 / 67768 | same pair | USD 200 / 200 | 2026-10-10 11:17:39 |

Page text: "What is the cancellation policy for LAC25? Full conference registration, less the $75 cancellation fee, is
refundable only …" and "… the full conference registration fee, less the $75 admin fee, will be refunded." (ACEP27 FAQ:
"less the $200 cancellation fee"). Verdict per tier: **REMOVE — cancellation / admin charge** (Level 1).

Writer: remediator scheduled runs (group F) 37609161804 (2563: the FAQ page fetched 11:52:41, DELETE + POST of tiers the
same second), 38044316202 (2567) and 38389151350 (2564: the SA FAQ fetched 12:22:59, tiers 12:23:00); 2566 = run
37767437426 by time window (log not pulled). Learned pattern `external_subpage_text:www.acep.org`. Re-running today's
reader on the saved FAQ pages: `explorer._external_page_tiers` → method **flat** → the same two labels and amounts.

### ACEP 59 — 2565 Independent EM Group Master Class (2028-02-07)

https://www.acep.org/indyclass/pricing (reachable). Tiers 68593 "Level Price ACEP Member" USD 1,345, 68594 "Non-Member"
USD 1,515 (created 2026-10-12 12:30:11, run 38242830513, the pricing page fetched 12:30:05). Page: "2027 Registration Rates
… Level Price ACEP Member $1,345 … Non-Member $1,515"; the class page: "Future Dates February 8–11, 2027". These are the
2027 edition's rates; row 2562 (2027-02-08) stores all five correctly. **REMOVE — other edition** (Level 1). Today
`page_identity` rejects this page for the 2028 row (`other_year`) and `check_tiers` refuses both amounts.

### CRF 80 — 2943 TCT 2027, 2944 THT 2028

Tiers (created 2026-10-13 21:26:34 / 21:26:51, remediator manual run, `reports/remediation/2026-10-13/source-80.json`,
method `explorer:external_flat:www.tctconference.com`, promoted pattern, hits 3):

| tier (2943 / 2944) | label | amount | verdict |
|---|---|---|---|
| 69429 / 69435 | Full Access | USD 1,899 | REMOVE — other edition / other event |
| 69430 / 69436 | Hall Only | USD 800 | REMOVE — other edition / other event |
| 69432 / 69438 | A preauthorization hold of US | USD 100 | REMOVE — card hold (deposit) |
| 69433 / 69439 | You will be charged a nonrefundable fee of US | USD 100 | REMOVE — nonrefundable charge |

The source page https://www.tctconference.com/register answers **404 today**; the home page (reachable) says "If you attended
TCT 2026 in San Diego …" and "Get Ready for TCT 2027! October 18–21, 2027". The same reading stored "A TCT 2026 Special Offer
Take advantage of this" (ids 69431 / 69437, already quarantined 2026-12-11 as `fee_other_edition`), so the page read was
TCT 2026's register page: its Full Access / Hall Only prices are TCT 2026's. THT 2028 is a different meeting; THT 2027
(row 2939) has its own 16-tier grid. The hold and nonrefundable labels show the charge themselves. Level 2 for Full
Access / Hall Only (page gone; judged from the same-batch label and the home page).

### Euretina 86 — 3007, 3010, 3011, 3012, 3014

All five carry the same six tiers (ids 70879–70908, created 2026-10-14 19:16:32–19:17:13; manual remediator run,
`reports/remediation/2026-10-14/source-86.json`, method `explorer:subpage_text:/vienna-2026/registration/` — a promoted
pattern, hits 5, replayed on every Euretina row). Page https://euretina.org/vienna-2026/registration/ (reachable): "Early Fee
Available until 30 July 2026 … Euretina Member €330 … Non-Member €500 … Corporate €1200" and "Registration Fees Euretina
Innovation Spotlight (EIS) … Fee Euretina Member €50 Non-Member €50 … Corporate €450".

| label | amount | is on the 2026 page as |
|---|---|---|
| Euretina Member | EUR 330 | Vienna 2026 congress, early member fee |
| Non-Member | EUR 500 | Vienna 2026, early non-member |
| rate | EUR 1,200 | Vienna 2026, corporate |
| Fee Euretina Member | EUR 50 | EIS 2026, member |
| Non-Member | EUR 50 | EIS 2026, non-member |
| rate | EUR 450 | EIS 2026, corporate |

None of the five rows is the Vienna 2026 congress or EIS 2026 (SFM 2027, EIS 2027, 27th Copenhagen 2027, 28th 2028, 29th
2029). Their own pages (sfm-2027, copenhagen-27, future-meetings — reachable) publish no fee amounts. **REMOVE — other
edition** for all 30 (Level 1). Today `page_identity` rejects the page for these rows (`other_year_path`).

### FICM 41 — 2030, 3068, 3469

| event | tier ids | labels / amounts | created_at |
|---|---|---|---|
| 2030 ACRE exam preparation (2027-02-18) | 80090–80092 | Member GBP 185, Associate Member GBP 127, ICM Affiliate Trainee Member GBP 138 | 2026-10-23 09:20:45 |
| 3068 First ICM Consultant Job webinar | 79980–79982 | same three | 2026-10-23 09:18:59 |
| 3469 First ICM Consultant Job | 79977–79979 | same three | 2026-10-23 09:18:55 |

Writer: remediator scheduled run 39928252095 (group E). For 3469 the log shows GET https://www.ficm.ac.uk/ then GET
`https://www.ficm.ac.uk/index.php/aboutusmembership/subscription-rates` and the tier DELETE + POST in the same second (own-site
nav walk, inferred from the request order — the run's artifact has expired); 3068 reused the cached page; for 2030 a
promoted replay concatenated that URL onto the event URL ("…acre-1https://www.ficm.ac.uk/index.php/…", 404).
Subscription page today (reachable via the browser fallback): "These subscription fees are effective from 06 August 2026
… Member £190 … Associate Member £130 … ICM Affiliate Trainee Member £142" — the same three categories at this year's
rates (the stored amounts are the previous year's). The event pages: "Join us for this free evening webinar" (3068, 3469);
no fee on 2030's page. **REMOVE — membership** (Level 1). Today `page_identity` gives the subscription page `weak` for the
event, so the explorer no longer prices from it.

### ERA 69 — 2786, 2787, 2788 (unverified-page)

| tier ids (2786 / 2787 / 2788) | label | amount |
|---|---|---|
| 66390 / 66396 / 66402 | ERA Member | EUR 330 |
| 66391 / 66397 / 66403 | early ERA Member fee | EUR 165 |
| 66392 / 66398 / 66404 | early ERA Member fee | EUR 280 |
| 66393 / 66399 / 66405 | Free Free Non-Member | EUR 550 |
| 66394 / 66400 / 66406 | the early non-Member fee | EUR 275 |
| 66395 / 66401 / 66407 | the early non-Member fee | EUR 468 |

Created 2026-10-09 16:07:36 / :42 / :49 by a manual remediator run (`reports/remediation/2026-10-09/source-69.json`,
methods `explorer:subpage_text:/events/<each event>/registration`); the scrape run 3500 had ended at 15:43. Page
https://www.era-online.org/events/berlin-2028/registration: **not reachable** (httpx 403; the Playwright fallback still showed
a challenge after 20 s). Rationale (Level 2): three different URLs gave the identical six-price set to a 2028 Berlin congress,
a 2027 Rotterdam congress and a 2027 Cairo education meeting; one label carries two prices twice; the labels are sentence
fragments ("the early non-Member fee", "Free Free Non-Member"). The set is site-wide text, not any one event's price list;
it cannot be attributed to one of them without the page. **REMOVE proposed, held by default** in the repair tool
(`--include-unverified` deletes them). No relabel (no page text).

## Reader causes

1. **Open — the flat text sweep reads a cancellation / card-hold sentence as a ticket (ACEP, CRF).**
   `remediator/explorer.py:702` `_flat_text_price_sweep_raw` labels each amount with the ≤120 characters before it
   (`:712`); its junk filter `_FLAT_LABEL_JUNK_RE` (`:665`, checked at `:729`) sees only that label. In "Full conference
   registration, less the $75 cancellation fee, is refundable …" the charge words come *after* the amount; "A preauthorization
   hold of US $100" and "a nonrefundable fee of US $100" are not on its list. `_external_page_tiers` (`:797`) returns them as
   `flat`. The shared gate let them through as well: `fee_rules.label_verdict` accepted both ACEP labels (fee nouns), the
   one-word "nonrefundable" escaped `\brefundable`, and a card hold was not on the deny list at all;
   `data_contract._ticket_evidence` (`data_contract.py:2229`) checks the deny list only on the text *before* the amount and
   skips it when the line has several amounts. Reproduced today: `check_tiers` on the saved ACEP FAQ page treated as a
   STRONG page **kept** both cancellation fees, and kept "You will be charged a nonrefundable fee of US" on a register-page
   layout.
   **Fixed in `fee_rules.py` (`:157`):** a label or text that ends in a deduction ("less the", "minus") and the word
   "nonrefundable" → `fee_refund_admin`; a card pre-authorisation / card hold / "hold of" → `fee_deposit`. That gate runs on
   every new tier (`check_tiers`, all writers) and on stored tiers (`tier_static_reason`). Tests `test_q1_reader.py`: 11
   failed before the change, all pass after (23 passed).
   **Proposed `explorer.py` diff (not applied — another review is open on that file; xfail tests in `test_q1_reader.py`):**

   ```diff
   @@ _FLAT_LABEL_JUNK_RE = re.compile(
   -    r"administrative|charge|deposit|subscription)\b", re.I)
   +    r"administrative|charge|deposit|subscription|non-?refundable|pre-?authori[sz]\w*|holds?\s+of)\b|"
   +    r"\b(?:less|minus)(?:\s+(?:the|an?))?\s*$", re.I)
   +# Q1: what the page writes straight AFTER an amount can say it is no ticket ("$75 cancellation fee", "$100 admin fee")
   +_FLAT_AFTER_JUNK_RE = re.compile(r"^\W{0,3}(?:\w+\s+){0,2}?(?:cancell?ation|admin\w*|processing|handling|refund\w*|"
   +                                 r"change|transfer|substitution)\s+(?:fees?|charges?)\b", re.I)
   @@ def _flat_text_price_sweep_raw(text: str, max_tiers: int = 40) -> list:
            if _FLAT_LABEL_JUNK_RE.search(label):
                continue
   +        if _FLAT_AFTER_JUNK_RE.search(text[m_end: m_end + 40]):
   +            continue
   ```
   Checked in-process (regex patched, file untouched): the `_FLAT_LABEL_JUNK_RE` part alone turns both xfail tests
   green; the after-amount check is defence in depth for wording outside the list.

2. **Closed since — a sub-page / promoted pattern of another event priced every row of the domain (Euretina, FICM, ACEP
   2565, CRF Full Access / Hall Only).** The October explorer priced from same-site pages with no identity check and replayed
   promoted patterns on every row. Since the PDF / sub-page mission (2026-10-30) and FV6 (`runner.replay_gate`), a page must be
   STRONG under `extractors.discovery.page_identity`. Checked today on the saved pages: Vienna 2026 page → `rejected
   other_year_path` (3007, 3011); indyclass/pricing → `rejected other_year` (2565); FICM subscription page → `weak
   no_strong_identity` (3469). No code change needed. (The ACEP FAQ pages are `strong own_path`, which is why cause 1 had to
   be closed in the label / deny rules.)

3. **ERA:** cannot be traced to text without the page; the per-event `/registration` URLs probably share one block.

## Scan (read-only, every live event, 6,306 live tiers)

- **The fee_rules change** (old vs new `label_verdict(in_fee_table=True)`, the stored-tier rule) newly refuses **12 tiers on
  6 events — all in this ticket** (ACEP 2563/2564/2566/2567, CRF 2943/2944). **Other live events: 0.**
- **FICM membership triple** (Member 185 / Associate Member 127 / ICM Affiliate Trainee Member 138): only 2030, 3068, 3469.
  Other FICM rows with tiers: 1991 (not this pattern).
- **Other ERA / Euretina / CRF rows:** ERA 2791 ("Registration · ERA members only" EUR 0, its own course); CRF 2937–2939 carry
  their own grids (2937 / 2938 scraper-written with evidence). Not affected.
- **Broader heuristic, information only:** live events of one source sharing an identical, evidence-less tier set across
  different names / years: 134 events in 41 groups (6 groups are this ticket's), 117 events outside this ticket. Most are legitimate shared fee structures (RSM 3,
  RCPCH 31, EASL 65, ASH 139, ACEP course bundles 4068/4069/4199). Two groups look like known problems: BMFMS 125 4087/4088/4091
  (") Virtual …" labels, the layout the fee-shift report lists as drifted) and RCPSG 25 1440/1443/1445 ("and diabetes control Price" GBP 50). This
  is not the cause pattern above and is not repaired here.

## Repair (dry run)

`medconf-scraper/tools/repair_nonticket_tiers.py`: tier ids hard-coded from this review; compare-and-swap on id + label +
amount + currency; holding copy first (run id `repair-nonticket-20261214`); deletes through
`database.delete_pricing_tiers_where`; ERA held unless `--include-unverified`.

Dry run 2026-12-14 (run alone): **exit 0**.

| event | source | before → after | action |
|---|---|---|---|
| 2030 | 41 | 3 → 0 | delete (fee_membership) |
| 2563 | 59 | 2 → 0 | delete (fee_refund_admin) |
| 2564 | 59 | 2 → 0 | delete (fee_refund_admin) |
| 2565 | 59 | 2 → 0 | delete (fee_other_edition) |
| 2566 | 59 | 2 → 0 | delete (fee_refund_admin) |
| 2567 | 59 | 2 → 0 | delete (fee_refund_admin) |
| 2786 | 69 | 6 → 6 | HOLD (unverified page) |
| 2787 | 69 | 6 → 6 | HOLD (unverified page) |
| 2788 | 69 | 6 → 6 | HOLD (unverified page) |
| 2943 | 80 | 4 → 0 | delete (2 other edition, 1 deposit, 1 refund/admin) |
| 2944 | 80 | 4 → 0 | delete (same) |
| 3007, 3010, 3011, 3012, 3014 | 86 | 6 → 0 each | delete (fee_other_edition) |
| 3068 | 41 | 3 → 0 | delete (fee_membership) |
| 3469 | 41 | 3 → 0 | delete (fee_membership) |

Totals: 57 tiers removed, 0 relabelled, 18 kept (the held ERA tiers); 15 events left with no tiers (18 with
`--include-unverified`, 75 tiers). Restore: `tools/restore_quarantine.py --run-id repair-nonticket-20261214 [--conference-id N] --apply`.
