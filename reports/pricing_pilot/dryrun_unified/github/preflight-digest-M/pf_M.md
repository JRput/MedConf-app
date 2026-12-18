# Contract pre-flight digest 20261218T165809Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 124 BSIR Events | success | 9 | 7 | 1 | 0 | 1 | 1 | 0 | 8 | 0 |
| 125 BMFMS Events | success | 23 | 16 | 0 | 0 | 7 | 2 | 0 | 0 | 1 |
| 126 BTS Education and Events | success | 42 | 30 | 8 | 0 | 4 | 1 | 0 | 4 | 0 |
| 127 BSR Conferences, Courses and Webinars | success | 12 | 11 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| 128 BAPM Meetings and Events | success | 19 | 19 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 129 SBNS Event Calendar | success | 20 | 15 | 5 | 0 | 0 | 0 | 0 | 5 | 0 |

## Source 124 BSIR Events

Status `success`.
Reason codes: fee_no_evidence 8


Stored values kept unconfirmed (nothing removed):
- #3228 abstract_deadline: stored_value_kept_unconfirmed
- #3228 abstract_open: stored_value_kept_unconfirmed
- #3228 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)

## Source 125 BMFMS Events

Status `success`.
- FLAG: 14/23 = 61% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


## Source 126 BTS Education and Events

Status `success`.
Reason codes: fee_no_evidence 3, replaced_by_contract 1

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 1 | 0 | 2 |

- #3251 Interventional Bronchoscopy & Thoracoscopy
  - tiers 1 -> 2
    - deleted: BTS member standard rate 175.0 GBP [replaced_by_contract]
    - inserted: Delegate · BTS Members 520.0 GBP
    - inserted: Delegate · Non-members 900.0 GBP

Stored values kept unconfirmed (nothing removed):
- #3251 city: stored_value_kept_unconfirmed
- #3251 venue_name: stored_value_kept_unconfirmed
- #3550 abstract_deadline: stored_value_kept_unconfirmed
- #3550 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #4182 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #6006 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)

## Source 127 BSR Conferences, Courses and Webinars

Status `success`.


## Source 128 BAPM Meetings and Events

Status `success`.


## Source 129 SBNS Event Calendar

Status `success`.
Reason codes: location_kept_fuller 1, no_evidence 1, replaced 3

| field | removed | replaced | added |
|---|---|---|---|
| venue_name | 0 | 2 | 0 |

- #4021 (empty)
  - venue_name replaced: Addenbrooke’s Hospital -> Addenbrooke’s Hospital, Cambridge [replaced]
- #4436 (empty)
  - venue_name replaced: The Imperial War Museum North, The Quays -> The Imperial War Museum North, The Quays, Manchester [replaced]

Stored values kept unconfirmed (nothing removed):
- #3291 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #3291 venue_name: stored_value_kept_unconfirmed
- #3300 city: stored_value_kept_unconfirmed
- #3300 venue_name: stored_value_kept_unconfirmed
- #6024 city: stored_value_kept_unconfirmed
- #6024 venue_name: stored_value_kept_unconfirmed

