# Contract pre-flight digest 20261218T164911Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 75 AAOS Annual Meeting & Courses | success | 11 | 10 | 0 | 0 | 1 | 0 | 0 | 0 | 0 |
| 76 The Ultrasound Site Courses | success | 12 | 7 | 0 | 0 | 5 | 0 | 0 | 0 | 1 |
| 77 Endocrine Society Meetings | success | 6 | 3 | 0 | 0 | 3 | 0 | 0 | 0 | 1 |
| 78 ARRS Meetings & Courses | success | 7 | 3 | 0 | 0 | 4 | 0 | 0 | 0 | 1 |
| 79 BSCCP Events | success | 7 | 5 | 1 | 0 | 1 | 0 | 0 | 1 | 0 |
| 80 CRF Events Calendar | success | 12 | 3 | 8 | 0 | 1 | 2 | 0 | 25 | 0 |
| 81 EADV Events Calendar | success | 13 | 2 | 6 | 0 | 5 | 0 | 0 | 94 | 1 |
| 82 ATACC Group Courses | success | 2 | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 1 |
| 83 Interface Aesthetics Courses | success | 10 | 1 | 9 | 0 | 0 | 0 | 0 | 11 | 0 |
| 84 BDIAP Meetings | success | 5 | 4 | 1 | 0 | 0 | 0 | 0 | 5 | 0 |

## Source 75 AAOS Annual Meeting & Courses

Status `success`.


## Source 76 The Ultrasound Site Courses

Status `success`.
- FLAG: 5/12 = 42% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


## Source 77 Endocrine Society Meetings

Status `success`.
- FLAG: 3/6 = 50% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


## Source 78 ARRS Meetings & Courses

Status `success`.
- FLAG: 4/7 = 57% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


## Source 79 BSCCP Events

Status `success`.
Reason codes: replaced_by_contract 1

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 1 | 0 | 1 |

- #2934 BSCCP Online OSCE Preparation Course
  - tiers 1 -> 1
    - deleted: Course Fee 320.0 GBP [replaced_by_contract]
    - inserted: Course Fee · delegate · standard 320.0 GBP

## Source 80 CRF Events Calendar

Status `success`.
Reason codes: fee_no_evidence 19, fee_not_ticket_section 4, url_listing_page 2

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 0 | 0 | 14 |

- #2940 TCT Plus LATAM Valves 2027
  - tiers 0 -> 14
    - inserted: Member · Physician · EARLY-BIRD Through Jan. 6, 2027 820.0 BRL
    - inserted: Member · Nurse* · – · EARLY-BIRD Through Jan. 6, 2027 490.0 BRL
    - inserted: Member · Nurse* · – · STANDARD Jan. 7–Feb. 16, 2027 490.0 BRL
    - inserted: Member · Nurse* · – · LATE Starting Feb. 17, 2027 490.0 BRL
    - inserted: Member · Echocardiographer (DIC Member) · – · EARLY-BIRD Through Jan. 6, 2027 750.0 BRL
    - inserted: Non-Member · Physician · EARLY-BIRD Through Jan. 6, 2027 3500.0 BRL
    - inserted: Non-Member · Nurse / Allied Health Professional · – · EARLY-BIRD Through Jan. 6, 2027 1100.0 BRL
    - inserted: Non-Member · Echocardiographer (Non-DIC Member) · – · EARLY-BIRD Through Jan. 6, 2027 980.0 BRL
    - inserted: Medical Student · Medical Student** · – · EARLY-BIRD Through Jan. 6, 2027 275.0 BRL
    - inserted: Medical Student · Medical Student** · – · STANDARD Jan. 7–Feb. 16, 2027 275.0 BRL
    - inserted: Medical Student · Medical Student** · – · LATE Starting Feb. 17, 2027 275.0 BRL
    - inserted: Option · DIC - Echo Practice Workstation Only (Available to Echocardiographers Only) · Echocardiographer (DIC Member)... 550.0 BRL
    - inserted: Option · DIC - Echo Practice Workstation Only (Available to Echocardiographers Only) · Echocardiographer (Non-DIC Mem... 1250.0 BRL
    - inserted: Option · Full Access + DIC Course · Echocardiographer (DIC Member) · EARLY-BIRD 1210.0 BRL

Stored values kept unconfirmed (nothing removed):
- #2941 venue_name: stored_value_kept_unconfirmed
- #3056 venue_name: stored_value_kept_unconfirmed
- #3057 city: stored_value_kept_unconfirmed
- #3057 venue_name: stored_value_kept_unconfirmed

## Source 81 EADV Events Calendar

Status `success`.
- FLAG: 7/13 = 54% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)
Reason codes: fee_no_evidence 59, fee_social 8, grid_label_conflict 12, grid_row_count_mismatch 15


Stored values kept unconfirmed (nothing removed):
- #2950 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #2951 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_grid_refused)
- #2953 pricing_tiers: stored_tiers_kept_unconfirmed (evidence_miss_refusal)
- #4283 abstract_deadline: stored_value_kept_unconfirmed
- #4283 abstract_open: stored_value_kept_unconfirmed
- #4283 city: stored_value_kept_unconfirmed
- #4283 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, map_grid_refused)
- #4335 abstract_deadline: stored_value_kept_unconfirmed
- #4335 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)

## Source 82 ATACC Group Courses

Status `success`.
- FLAG: 2/2 = 100% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)


## Source 83 Interface Aesthetics Courses

Status `success`.
Reason codes: fee_no_evidence 11


Stored values kept unconfirmed (nothing removed):
- #2957 pricing_tiers: stored_tiers_kept_unconfirmed
- #2958 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #2959 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #2960 pricing_tiers: stored_tiers_kept_unconfirmed
- #2961 pricing_tiers: stored_tiers_kept_unconfirmed
- #2962 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #2962 venue_name: stored_value_kept_unconfirmed
- #2963 pricing_tiers: stored_tiers_kept_unconfirmed
- #2964 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)
- #2965 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal, map_ai_fewer)

## Source 84 BDIAP Meetings

Status `success`.
Reason codes: fee_no_evidence 4, replaced 1

| field | removed | replaced | added |
|---|---|---|---|
| cpd_points | 0 | 0 | 1 |
| cpd_accredited | 0 | 1 | 0 |

- #2967 Molecular Pathology Study Days
  - cpd_points added: (empty) -> 7
  - cpd_accredited replaced: False -> True [replaced]

Stored values kept unconfirmed (nothing removed):
- #2967 city: stored_value_kept_unconfirmed
- #2967 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #2967 venue_name: stored_value_kept_unconfirmed

