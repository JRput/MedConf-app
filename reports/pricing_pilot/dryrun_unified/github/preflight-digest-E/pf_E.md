# Contract pre-flight digest 20261218T161913Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 30 RCPE Events | success | 43 | 25 | 10 | 7 | 1 | 0 | 0 | 11 | 1 |
| 31 RCPCH Events & Courses | success | 72 | 49 | 11 | 0 | 12 | 1 | 0 | 15 | 1 |
| 32 RCOphth Courses & Events | success | 34 | 18 | 3 | 0 | 13 | 0 | 0 | 5 | 1 |
| 33 Faculty of Public Health | success | 30 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 35 FPM Events | success | 11 | 10 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 36 ESC Congress Calendar | success | 10 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 37 ACPGBI Events | failed | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| 41 FICM Events | success | 20 | 13 | 0 | 0 | 7 | 0 | 0 | 0 | 1 |

## Source 30 RCPE Events

Status `success`.
- FLAG: 15/43 = 35% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)
Reason codes: fee_no_evidence 5, fee_not_ticket_section 4, specialty_fill_only 2


Stored values kept unconfirmed (nothing removed):
- #1873 cpd_points: stored_value_kept_unconfirmed
- #1889 city: stored_value_kept_unconfirmed
- #1889 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #1889 venue_name: stored_value_kept_unconfirmed
- #1899 city: stored_value_kept_unconfirmed
- #1899 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #1899 venue_name: stored_value_kept_unconfirmed
- #1901 city: stored_value_kept_unconfirmed
- #1901 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #1901 venue_name: stored_value_kept_unconfirmed
- #1905 city: stored_value_kept_unconfirmed
- #1905 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #1905 venue_name: stored_value_kept_unconfirmed
- #1907 city: stored_value_kept_unconfirmed
- #1907 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #1907 venue_name: stored_value_kept_unconfirmed
- #2060 city: stored_value_kept_unconfirmed
- #2060 venue_name: stored_value_kept_unconfirmed
- #4246 cpd_points: stored_value_kept_unconfirmed
- #4563 cpd_points: stored_value_kept_unconfirmed

## Source 31 RCPCH Events & Courses

Status `success`. Error: BRAKE conference_name 5 held (live 43, limit 4); organiser_name 5 held (live 43, limit 4)
- FLAG: 22/72 = 31% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)
Reason codes: fee_no_evidence 1, filled 5, replaced 5, specialty_fill_only 2, url_listing_page 2


Stored values kept unconfirmed (nothing removed):
- #3739 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)

## Source 32 RCOphth Courses & Events

Status `success`.
- FLAG: 13/34 = 38% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)
Reason codes: location_city_as_venue 3, no_evidence 2


Stored values kept unconfirmed (nothing removed):
- #4022 city: stored_value_kept_unconfirmed
- #5757 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #6010 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)

## Source 33 Faculty of Public Health

Status `success`.


## Source 35 FPM Events

Status `success`.


## Source 36 ESC Congress Calendar

Status `success`.


## Source 37 ACPGBI Events

Status `failed`. Error: No event cards extracted from listing
- FLAG: run status 'failed'


## Source 41 FICM Events

Status `success`.
- FLAG: 14/20 = 70% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


