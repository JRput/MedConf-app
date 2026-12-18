# Contract pre-flight digest 20261218T161915Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 17 ESMO Meeting Calendar | success | 39 | 36 | 3 | 0 | 0 | 142 | 0 | 0 | 0 |
| 2 Royal College of Surgeons of England | success | 17 | 17 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 3 Royal Society of Medicine | success | 51 | 3 | 48 | 0 | 0 | 218 | 0 | 74 | 1 |
| 9 Royal College of Obstetricians and Gynaecologists | success | 48 | 46 | 1 | 0 | 1 | 0 | 0 | 1 | 0 |
| 10 RCOG World Congress 2027 | success | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 21 ESGO Congress | success | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 22 ESGO Courses | success | 5 | 4 | 1 | 0 | 0 | 0 | 0 | 1 | 1 |
| 23 SITC 41st Annual Meeting | success | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Source 17 ESMO Meeting Calendar

Status `success`.

| field | removed | replaced | added |
|---|---|---|---|
| cpd_accredited | 0 | 0 | 2 |
| event_format | 0 | 0 | 2 |
| start_date | 0 | 0 | 2 |
| end_date | 0 | 0 | 2 |
| abstract_open | 0 | 0 | 2 |
| is_sold_out | 0 | 0 | 2 |
| booking_url | 0 | 0 | 2 |
| organiser_url | 0 | 0 | 2 |
| archived | 0 | 0 | 2 |

- #-2 ESMO Therapeutic Landscapes Webinar: Limits of Tumour-Agnostic Therapy: Tissue Context and Resistance 2027 (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-05-12
  - end_date added: (empty) -> 2027-05-12
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.esmo.org/meeting-calendar/esmo-therapeutic-landscapes-webinar-limits-of-tumour-agnostic-therapy-tissue-context-and-resistance-2027
  - organiser_url added: (empty) -> https://www.esmo.org/meeting-calendar/esmo-therapeutic-landscapes-webinar-limits-of-tumour-agnostic-therapy-tissue-context-and-resistance-2027
  - archived added: (empty) -> False
- #-1 ESMO Guidelines: Real World Cases Webinar: Prostate Cancer (Advanced/Metastatic) 2027 (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-02-24
  - end_date added: (empty) -> 2027-02-24
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.esmo.org/meeting-calendar/esmo-guidelines-real-world-cases-webinar-prostate-cancer-advanced-metastatic-2027
  - organiser_url added: (empty) -> https://www.esmo.org/meeting-calendar/esmo-guidelines-real-world-cases-webinar-prostate-cancer-advanced-metastatic-2027
  - archived added: (empty) -> False

## Source 2 Royal College of Surgeons of England

Status `success`.


## Source 3 Royal Society of Medicine

Status `success`.
- FLAG: would lose 51/60 = 85% of prices (of the events the run touched)
Reason codes: fee_no_evidence 1, replaced_by_contract 60, specialty_fill_only 13

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 60 | 0 | 9 |

- #1011 Endourology Day 2027
  - tiers 12 -> 1
    - deleted: Member · RSM Associate 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Retired Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Student 0.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 141.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Other HCPs 84.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 84.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Student 44.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 132.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Other HCPs 79.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 79.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Student 41.0 GBP [replaced_by_contract]
    - inserted: Show Virtual / In Person rates · £0.00 0.0 GBP
- #1033 Dermatology clinical cases: February and Michael Feiwel lecture
  - tiers 8 -> 2
    - deleted: Member · RSM Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Member 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Resident Doctor 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Retired Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 84.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 50.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 80.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 47.0 GBP [replaced_by_contract]
    - inserted: Show Virtual / In Person rates · £0.00 · RSM Member 0.0 GBP
    - inserted: Show Virtual / In Person rates · £0.00 · RSM Resident Doctor 0.0 GBP
- #1034 Dermatology clinical cases, March and Gerald Levene oration
  - tiers 8 -> 1
    - deleted: Member · RSM Resident Doctor 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Retired Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Associate 0.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 84.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 50.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 80.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 47.0 GBP [replaced_by_contract]
    - inserted: Show Virtual / In Person rates · £0.00 0.0 GBP
- #1035 Dermatology clinical cases: April and trainee research prize presentations
  - tiers 8 -> 1
    - deleted: Member · RSM Associate 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Retired Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Resident Doctor 0.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 84.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 50.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 80.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 47.0 GBP [replaced_by_contract]
    - inserted: Show Virtual / In Person rates · £0.00 0.0 GBP
- #3758 Liver-gut axis: Role in cardiometabolic health and disease
  - tiers 11 -> 2
    - deleted: Member · RSM Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Associate 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Retired Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Resident Doctor 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Student 0.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 84.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Other HCPs 50.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 50.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Student 26.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 66.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Student 33.0 GBP [replaced_by_contract]
    - inserted: Show Virtual / In Person rates · £0.00 · RSM Resident Doctor 0.0 GBP
    - inserted: Show Virtual / In Person rates · £0.00 · RSM Student 0.0 GBP
- #3910 Rethinking functional neurological disorder: A transdiagnostic debate
  - tiers 13 -> 2
    - deleted: Member · RSM Associate 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Retired Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Resident Doctor 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Fellow 0.0 GBP [replaced_by_contract]
    - deleted: Member · RSM Student 0.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 84.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 50.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Other HCPs 50.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Student 26.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Consultant / GP / SAS Doctors 80.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Other HCPs 47.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Resident Doctor 47.0 GBP [replaced_by_contract]
    - deleted: Non-Member · Student 25.0 GBP [replaced_by_contract]
    - inserted: Show Virtual / In Person rates · £0.00 · RSM Resident Doctor 0.0 GBP
    - inserted: Show Virtual / In Person rates · £0.00 · RSM Student 0.0 GBP

Stored values kept unconfirmed (nothing removed):
- #1012 abstract_deadline: stored_value_kept_unconfirmed
- #1012 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #1013 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1032 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1049 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #1059 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1060 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1129 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #1146 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1587 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #1588 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #1644 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1670 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #1685 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1686 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #1921 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1938 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1953 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #1992 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #2120 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #2130 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #2625 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #2627 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #3471 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #3510 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #3692 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #3825 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #3959 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #4035 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #4075 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #4101 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #4228 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #4402 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #4403 pricing_tiers: stored_tiers_kept_unconfirmed (evidence_miss_refusal, map_ai_fewer)
- #4426 pricing_tiers: stored_tiers_kept_unconfirmed (map_ai_fewer)
- #4581 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #4613 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #605 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #6090 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #614 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #792 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #794 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #795 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)

## Source 9 Royal College of Obstetricians and Gynaecologists

Status `success`.
Reason codes: fee_no_evidence 1


Stored values kept unconfirmed (nothing removed):
- #3945 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)

## Source 10 RCOG World Congress 2027

Status `success`.


## Source 21 ESGO Congress

Status `success`.


## Source 22 ESGO Courses

Status `success`.
- FLAG: would refuse 1/1 = 100% of its live events
Reason codes: title_navigation 1

- #2035 Events
  - row refused: title_navigation

Stored values kept unconfirmed (nothing removed):
- #2035 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)

## Source 23 SITC 41st Annual Meeting

Status `success`.


