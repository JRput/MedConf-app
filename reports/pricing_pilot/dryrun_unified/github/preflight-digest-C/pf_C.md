# Contract pre-flight digest 20261218T161934Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 18 AACR Meetings & Workshops | success | 51 | 46 | 1 | 0 | 4 | 0 | 0 | 0 | 0 |
| 4 Royal College of Physicians | success | 154 | 124 | 13 | 0 | 17 | 0 | 0 | 1 | 0 |
| 5 Royal College of Surgeons (Courses) | success | 56 | 48 | 2 | 0 | 6 | 0 | 0 | 86 | 0 |
| 11 RCR Global AI Conference 2026 | partial | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 |
| 12 Royal College of Radiologists (Events Portal) | success | 46 | 45 | 1 | 0 | 0 | 64 | 0 | 0 | 0 |
| 15 ASCO Annual Meeting | partial | 1 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 1 |
| 16 ASCO Meetings-Education | partial | 4 | 0 | 0 | 0 | 4 | 0 | 0 | 0 | 1 |
| 24 Advanced Life Support Group (Courses) | success | 14 | 3 | 7 | 0 | 4 | 0 | 0 | 9 | 1 |

## Source 18 AACR Meetings & Workshops

Status `success`.


Stored values kept unconfirmed (nothing removed):
- #1575 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)

## Source 4 Royal College of Physicians

Status `success`.
Reason codes: specialty_fill_only 1

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 0 | 0 | 6 |

- #5971 Call the medical registrar 2027 - online
  - tiers 0 -> 6
    - inserted: RCP subscribing members (resident doctors ) 30.0 GBP
    - inserted: RCP subscribing member and fellows (consultant/SAS doctor) 40.0 GBP
    - inserted: Non-subscribing resident doctor or equivalent grade 80.0 GBP
    - inserted: Standard non-member (consultant/SAS doctor) 140.0 GBP
    - inserted: RCP subscribing member · Non-subscribing resident doctor or equivalent grade · Free 60.0 GBP
    - inserted: RCP subscribing member · Non-subscribing consultant / SAS doctor / allied healthcare practitioner · Free 120.0 GBP

Stored values kept unconfirmed (nothing removed):
- #5971 cpd_accredited: stored_value_kept_unconfirmed

## Source 5 Royal College of Surgeons (Courses)

Status `success`.
Reason codes: location_marker_venue 1, replaced 63, replaced_by_contract 2, session_replaced 20

| field | removed | replaced | added |
|---|---|---|---|
| venue_name | 1 | 0 | 0 |
| pricing_tiers | 0 | 0 | 21 |

- #502 Advanced Trauma Life Support (ATLS) Provider course 11E
  - tiers 20 -> 40
    - inserted: Full price 1075.0 GBP
    - inserted: Full price 925.0 GBP
    - inserted: Full price 900.0 GBP
    - inserted: Full price 1050.0 GBP
    - inserted: Full price 950.0 GBP
    - inserted: Full price 800.0 GBP
    - inserted: Full price 700.0 GBP
    - inserted: Full price 740.0 GBP
    - inserted: Full price 795.0 GBP
    - inserted: Full price 770.0 GBP
    - inserted: Full price 865.0 GBP
    - inserted: Full price 755.0 GBP
    - inserted: Full price 880.0 GBP
    - inserted: Full price 850.0 GBP
    - inserted: Full price 750.0 GBP
    - inserted: Full price 999.0 GBP
    - inserted: Fellow 899.0 GBP
    - inserted: Affiliate 899.0 GBP
    - inserted: Faculty 899.0 GBP
    - inserted: STM 899.0 GBP
- #536 Practice MRCS OSCE - Pathology course 02E
  - venue_name removed: Virtual - online meeting London -> (empty) [location_marker_venue]
  - tiers 2 -> 3
    - inserted: Affiliate 135.0 GBP

Stored values kept unconfirmed (nothing removed):
- #536 city: stored_value_kept_unconfirmed
- #536 event_format: stored_value_kept_unconfirmed

## Source 11 RCR Global AI Conference 2026

Status `partial`.
- FLAG: 1/1 = 100% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


## Source 12 Royal College of Radiologists (Events Portal)

Status `success`.


Stored values kept unconfirmed (nothing removed):
- #1700 city: stored_value_kept_unconfirmed
- #1700 venue_name: stored_value_kept_unconfirmed

## Source 15 ASCO Annual Meeting

Status `partial`.
- FLAG: 2/1 = 200% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


## Source 16 ASCO Meetings-Education

Status `partial`.
- FLAG: 8/4 = 200% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


## Source 24 Advanced Life Support Group (Courses)

Status `success`. Error: BRAKE course_sessions 7 held (live 14, limit 4)
- FLAG: 8/14 = 57% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)
Reason codes: replaced 7, session_start_after_end 2


