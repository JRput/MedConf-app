# Contract pre-flight digest 20261218T170828Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 67 ESICM Congresses and Events | success | 7 | 6 | 1 | 0 | 0 | 0 | 0 | 6 | 0 |
| 68 APM Events | success | 8 | 6 | 2 | 0 | 0 | 0 | 0 | 3 | 0 |
| 70 EUSEM courses & events | success | 5 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 71 Derma Medical courses | success | 14 | 11 | 3 | 0 | 0 | 0 | 0 | 75 | 0 |
| 73 BIA infection events | success | 13 | 12 | 1 | 0 | 0 | 0 | 0 | 2 | 0 |
| 74 SAM events | success | 57 | 43 | 14 | 0 | 0 | 0 | 0 | 8 | 0 |

## Source 67 ESICM Congresses and Events

Status `success`.
Reason codes: grid_label_conflict 6


Stored values kept unconfirmed (nothing removed):
- #2765 abstract_deadline: stored_value_kept_unconfirmed
- #2765 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, map_grid_refused, map_ai_fewer)

## Source 68 APM Events

Status `success`.
Reason codes: location_notice_value 1, re-read_of_2774:_page_dates_it_2027-12-08 1, replaced 1

| field | removed | replaced | added |
|---|---|---|---|
| cpd_points | 0 | 0 | 1 |
| cpd_accredited | 0 | 1 | 0 |
| archived | 0 | 1 | 0 |

- #2774 Stuck for ideas? A practical guide to introducing new therapeutic options
  - archived replaced: True -> False [re-read_of_2774:_page_dates_it_2027-12-08]
- #2775 (empty)
  - cpd_points added: (empty) -> 8
  - cpd_accredited replaced: False -> True [replaced]

Stored values kept unconfirmed (nothing removed):
- #2774 cpd_accredited: stored_value_kept_unconfirmed
- #2774 cpd_points: stored_value_kept_unconfirmed

## Source 70 EUSEM courses & events

Status `success`.


## Source 71 Derma Medical courses

Status `success`.
Reason codes: replaced 75


## Source 73 BIA infection events

Status `success`.
Reason codes: fee_no_evidence 2


Stored values kept unconfirmed (nothing removed):
- #3704 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)

## Source 74 SAM events

Status `success`.
Reason codes: replaced_by_contract 8

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 8 | 0 | 9 |

- #4270 GM POCUS Ultrasound Course, 22-24 March 2027, Manchester
  - tiers 2 -> 2
    - deleted: Cost · per course 200.0 GBP [replaced_by_contract]
    - deleted: Cost · all 3 500.0 GBP [replaced_by_contract]
    - inserted: GM POCUS Ultrasound Course · Delegate · £200 per course 200.0 GBP
    - inserted: GM POCUS Ultrasound Course · Delegate · £500 for all 3 500.0 GBP
- #4351 SAM Ultrasound Course, 5 May 2027, Liverpool
  - tiers 2 -> 2
    - deleted: Cost · SAM Members 100.0 GBP [replaced_by_contract]
    - deleted: Cost · non-SAM members 200.0 GBP [replaced_by_contract]
    - inserted: SAM Members 100.0 GBP
    - inserted: non-SAM members 200.0 GBP
- #4606 Focused Heart and Lung Ultrasound Course, 22 February 2027, Peterborough
  - tiers 1 -> 1
    - deleted: Focused Heart and Lung Ultrasound Course · Clinician · Standard 350.0 GBP [replaced_by_contract]
    - inserted: Focused Heart and Lung Ultrasound Course · Clinician · £350 350.0 GBP
- #4607 BSE-endorsed Level 1 Echocardiography Course, 10 April 2027, Peterborough
  - tiers 2 -> 2
    - deleted: BSE-endorsed Level 1 Echocardiography Course · Clinicians · £450 · early 450.0 GBP [replaced_by_contract]
    - deleted: BSE-endorsed Level 1 Echocardiography Course · Clinicians · £500 · standard 500.0 GBP [replaced_by_contract]
    - inserted: BSE-endorsed Level 1 Echocardiography Course · Delegate · Early 450.0 GBP
    - inserted: BSE-endorsed Level 1 Echocardiography Course · Delegate · Standard 500.0 GBP
- #5983 FAMUS & FUSIC Courses, 3 & 4 April 2027, Lancashire
  - tiers 1 -> 2
    - deleted: Cost · signing up for both courses 600.0 GBP [replaced_by_contract]
    - inserted: FAMUS Course · Delegate · £350 350.0 GBP
    - inserted: FAMUS & FUSIC Courses · Delegate · £600 600.0 GBP

Stored values kept unconfirmed (nothing removed):
- #2869 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #3892 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set)
- #4080 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set)
- #4081 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set)
- #4082 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set)
- #4083 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set)
- #4103 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set)
- #4271 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set)
- #4295 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set)

