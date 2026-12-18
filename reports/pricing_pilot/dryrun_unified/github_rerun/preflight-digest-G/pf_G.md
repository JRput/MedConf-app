# Contract pre-flight digest 20261218T170818Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 60 ERS - European Respiratory Society events | success | 58 | 51 | 7 | 0 | 0 | 0 | 0 | 7 | 0 |
| 61 BSGE events | success | 41 | 36 | 4 | 0 | 1 | 0 | 0 | 0 | 0 |
| 62 BCIS events | success | 9 | 9 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 63 FDI World Dental Federation events | success | 20 | 16 | 4 | 0 | 0 | 0 | 0 | 12 | 0 |
| 64 ECCO event calendar | success | 15 | 11 | 2 | 0 | 2 | 0 | 0 | 0 | 0 |
| 65 EASL Events | success | 27 | 27 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 66 BAPRAS Courses, Meetings and Events | success | 23 | 22 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |

## Source 60 ERS - European Respiratory Society events

Status `success`.
Reason codes: fee_no_evidence 1, replaced_by_contract 6

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 4 | 0 | 8 |

- #2670 Beyond silicosis: artificial stone dust as a new global clinical emergency
  - tiers 1 -> 2
    - deleted: Fees · Free 0.0 EUR [replaced_by_contract]
    - inserted: Free for ERS members · Member · Free 0.0 EUR
    - inserted: €10 for non-members · Non-member · Standard 10.0 EUR
- #3610 Airway diseases: year in review 2026
  - tiers 1 -> 1
    - deleted: €10 for non-members · Non-member · Standard 10.0 EUR [replaced_by_contract]
    - inserted: Free for ERS members · Member · Free 0.0 EUR
- #4250 Optimising patients for curative-intent therapy: prehabilitation, risk reduction
  - tiers 1 -> 2
    - inserted: Free for ERS members · Member · Free 0.0 EUR
- #4314 When IPF meets lung cancer: translating the new ERS clinical practice guideline
  - tiers 1 -> 2
    - deleted: Fees · Free 0.0 EUR [replaced_by_contract]
    - inserted: Free for ERS members · Member · Free 0.0 EUR
    - inserted: €10 for non-members · Non-member · Standard 10.0 EUR
- #4406 Journal Club – Advances in bronchoscopic diagnosis of lung lesions
  - tiers 1 -> 1
    - deleted: Fees · Free 0.0 EUR [replaced_by_contract]
    - inserted: Free for ERS members · Member · Free 0.0 EUR
- #4408 Who is fit for surgery, radiotherapy, or combined modality? Evidence-based pathw
  - tiers 1 -> 2
    - inserted: Free for ERS members · Member · Free 0.0 EUR

Stored values kept unconfirmed (nothing removed):
- #4322 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)

## Source 61 BSGE events

Status `success`.


Stored values kept unconfirmed (nothing removed):
- #2699 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #2700 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #2703 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #3013 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)

## Source 62 BCIS events

Status `success`.


## Source 63 FDI World Dental Federation events

Status `success`.
Reason codes: fee_no_evidence 12

| field | removed | replaced | added |
|---|---|---|---|
| city | 0 | 0 | 3 |

- #6076 (empty)
  - city added: (empty) -> Ouagadougou
- #6077 (empty)
  - city added: (empty) -> Ouagadougou
- #6078 (empty)
  - city added: (empty) -> Ouagadougou

Stored values kept unconfirmed (nothing removed):
- #2712 pricing_tiers: stored_tiers_kept_unconfirmed
- #6076 event_format: stored_value_kept_unconfirmed
- #6077 event_format: stored_value_kept_unconfirmed
- #6078 event_format: stored_value_kept_unconfirmed

## Source 64 ECCO event calendar

Status `success`.


Stored values kept unconfirmed (nothing removed):
- #2728 abstract_deadline: stored_value_kept_unconfirmed
- #2728 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #4646 pricing_tiers: stored_tiers_kept_unconfirmed (stored_price_still_on_page)

## Source 65 EASL Events

Status `success`.


## Source 66 BAPRAS Courses, Meetings and Events

Status `success`.

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 0 | 0 | 1 |

- #2762 National Microvascular Course - Newcastle
  - tiers 0 -> 1
    - inserted: Course Fees 625.0 GBP

