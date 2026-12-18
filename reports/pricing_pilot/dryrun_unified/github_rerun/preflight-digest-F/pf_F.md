# Contract pre-flight digest 20261218T170814Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 46 BAETS Events | success | 5 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 47 AANS Events | success | 10 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 48 AAGL Events | success | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 49 ESP Events | success | 20 | 15 | 5 | 0 | 0 | 0 | 0 | 30 | 2 |
| 50 EAU (European Association of Urology) Events | success | 87 | 34 | 11 | 0 | 42 | 0 | 0 | 41 | 1 |
| 51 EANM Calendar of Events | success | 51 | 45 | 6 | 0 | 0 | 0 | 0 | 8 | 0 |
| 52 SCCM Conference Calendar | success | 86 | 33 | 51 | 0 | 1 | 11 | 0 | 9 | 0 |

## Source 46 BAETS Events

Status `success`.


## Source 47 AANS Events

Status `success`.


## Source 48 AAGL Events

Status `success`.


## Source 49 ESP Events

Status `success`.
- FLAG: would lose 8/16 = 50% of prices (all stored tiers of the source)
- FLAG: would lose 8/16 = 50% of prices (of the events the run touched)
Reason codes: fee_no_evidence 14, replaced_by_contract 16

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 16 | 0 | 8 |

- #4328 EScoP Course on Lung and Thymic Pathology
  - tiers 4 -> 2
    - deleted: Registration Fees · ESP Members* (course programme only) 400.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · Non-Members (course programme only) 440.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · ESP Members* (incl. networking dinner) 435.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · Non-Members (incl. networking dinner) 485.0 EUR [replaced_by_contract]
    - inserted: What is included in the fees? · ESP Members* (course programme only) 400.0 EUR
    - inserted: What is included in the fees? · Non-Members (course programme only) 440.0 EUR
- #4330 EScoP Course on Neuroendocrine Pathology
  - tiers 4 -> 2
    - deleted: Registration Fees · ESP Members* (course programme only) 400.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · Non-Members (course programme only) 440.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · ESP Members* (incl. networking dinner) 435.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · Non-Members (incl. networking dinner) 485.0 EUR [replaced_by_contract]
    - inserted: What is included in the fees? · ESP Members* (course programme only) 400.0 EUR
    - inserted: What is included in the fees? · Non-Members (course programme only) 440.0 EUR
- #4331 EScoP Course on Uropathology
  - tiers 4 -> 2
    - deleted: Registration Fees · ESP Members* (course programme only) 360.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · Non-Members (course programme only) 410.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · ESP Members* (incl. networking dinner) 400.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · Non-Members (incl. networking dinner) 460.0 EUR [replaced_by_contract]
    - inserted: What is included in the fees? · ESP Members* (course programme only) 400.0 EUR
    - inserted: What is included in the fees? · Non-Members (course programme only) 440.0 EUR
- #4334 EScoP Course on Liver and Pancreas Pathology
  - tiers 4 -> 2
    - deleted: Registration Fees · ESP Members* (course programme only) 400.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · Non-Members (course programme only) 440.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · ESP Members* (incl. networking dinner) 435.0 EUR [replaced_by_contract]
    - deleted: Registration Fees · Non-Members (incl. networking dinner) 485.0 EUR [replaced_by_contract]
    - inserted: What is included in the fees? · ESP Members* (course programme only) 400.0 EUR
    - inserted: What is included in the fees? · Non-Members (course programme only) 440.0 EUR

Stored values kept unconfirmed (nothing removed):
- #4031 pricing_tiers: stored_tiers_kept_unconfirmed
- #4331 venue_name: stored_value_kept_unconfirmed

## Source 50 EAU (European Association of Urology) Events

Status `success`.
- FLAG: 84/87 = 97% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)
Reason codes: fee_no_evidence 1, fee_not_ticket_section 4, replaced_by_contract 36

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 36 | 0 | 36 |

- #2215 EAU Talent Incubator Programme - Leadership & Communication
  - tiers 4 -> 4
    - deleted: Registration · Urologist · EAU Member 640.0 EUR [replaced_by_contract]
    - deleted: Registration · Urologist · Non-EAU Member 805.0 EUR [replaced_by_contract]
    - deleted: Registration · Resident · EAU Member 375.0 EUR [replaced_by_contract]
    - deleted: Registration · Resident · Non-EAU Member 480.0 EUR [replaced_by_contract]
    - inserted: Urologist · EAU Member 640.0 EUR
    - inserted: Urologist · Non-EAU Member 805.0 EUR
    - inserted: Resident · EAU Member 375.0 EUR
    - inserted: Resident · Non-EAU Member 480.0 EUR
- #2219 Masterclass on Metabolics in stone disease
  - tiers 4 -> 4
    - deleted: Registration · Urologist · EAU Member 160.0 EUR [replaced_by_contract]
    - deleted: Registration · Urologist · Non-EAU Member 400.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · EAU Member 110.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · Non-EAU Member 270.0 EUR [replaced_by_contract]
    - inserted: Urologist · EAU Member 160.0 EUR
    - inserted: Urologist · Non-EAU Member 400.0 EUR
    - inserted: Residents · EAU Member 110.0 EUR
    - inserted: Residents · Non-EAU Member 270.0 EUR
- #2220 Masterclass on Non-muscle-invasive bladder cancer
  - tiers 4 -> 4
    - deleted: Registration · Urologist · EAU Member 160.0 EUR [replaced_by_contract]
    - deleted: Registration · Urologist · Non-EAU Member 400.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · EAU Member 110.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · Non-EAU Member 270.0 EUR [replaced_by_contract]
    - inserted: Urologist · EAU Member 160.0 EUR
    - inserted: Urologist · Non-EAU Member 400.0 EUR
    - inserted: Residents · EAU Member 110.0 EUR
    - inserted: Residents · Non-EAU Member 270.0 EUR
- #2223 Masterclass on Muscle-invasive bladder cancer
  - tiers 4 -> 4
    - deleted: Registration · Urologist · EAU Member 160.0 EUR [replaced_by_contract]
    - deleted: Registration · Urologist · Non-EAU Member 400.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · EAU Member 110.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · Non-EAU Member 270.0 EUR [replaced_by_contract]
    - inserted: Urologist · EAU Member 160.0 EUR
    - inserted: Urologist · Non-EAU Member 400.0 EUR
    - inserted: Residents · EAU Member 110.0 EUR
    - inserted: Residents · Non-EAU Member 270.0 EUR
- #2224 EAU Talent Incubator Programme - Effective Performance & Personal Success
  - tiers 4 -> 4
    - deleted: Registration · Urologist · EAU Member 640.0 EUR [replaced_by_contract]
    - deleted: Registration · Urologist · Non-EAU Member 805.0 EUR [replaced_by_contract]
    - deleted: Registration · Resident · EAU Member 375.0 EUR [replaced_by_contract]
    - deleted: Registration · Resident · Non-EAU Member 480.0 EUR [replaced_by_contract]
    - inserted: Urologist · EAU Member 640.0 EUR
    - inserted: Urologist · Non-EAU Member 805.0 EUR
    - inserted: Resident · EAU Member 375.0 EUR
    - inserted: Resident · Non-EAU Member 480.0 EUR
- #2225 Masterclass on Operative management of benign prostatic obstruction
  - tiers 4 -> 4
    - deleted: Registration · Urologists · EAU Member 160.0 EUR [replaced_by_contract]
    - deleted: Registration · Urologists · Non-EAU Member 400.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · EAU Member 110.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · Non-EAU Member 270.0 EUR [replaced_by_contract]
    - inserted: Urologists · EAU Member 160.0 EUR
    - inserted: Urologists · Non-EAU Member 400.0 EUR
    - inserted: Residents · EAU Member 110.0 EUR
    - inserted: Residents · Non-EAU Member 270.0 EUR
- #2227 EAU Talent Incubator Programme - New technology & RWE
  - tiers 4 -> 4
    - deleted: Registration · Urologist · EAU Member 620.0 EUR [replaced_by_contract]
    - deleted: Registration · Urologist · Non-EAU Member 780.0 EUR [replaced_by_contract]
    - deleted: Registration · Resident · EAU Member 365.0 EUR [replaced_by_contract]
    - deleted: Registration · Resident · Non-EAU Member 465.0 EUR [replaced_by_contract]
    - inserted: Urologist · EAU Member 620.0 EUR
    - inserted: Urologist · Non-EAU Member 780.0 EUR
    - inserted: Resident · EAU Member 365.0 EUR
    - inserted: Resident · Non-EAU Member 465.0 EUR
- #2615 Masterclass on Urolithiasis
  - tiers 4 -> 4
    - deleted: Registration · Urologists · EAU Member 160.0 EUR [replaced_by_contract]
    - deleted: Registration · Urologists · Non-EAU Member 400.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · EAU Member 110.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · Non-EAU Member 270.0 EUR [replaced_by_contract]
    - inserted: Urologists · EAU Member 160.0 EUR
    - inserted: Urologists · Non-EAU Member 400.0 EUR
    - inserted: Residents · EAU Member 110.0 EUR
    - inserted: Residents · Non-EAU Member 270.0 EUR
- #3601 Masterclass on Prostate biopsy
  - tiers 4 -> 4
    - deleted: Registration · Urologists · EAU Member 160.0 EUR [replaced_by_contract]
    - deleted: Registration · Urologists · Non-EAU Member 400.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · EAU Member 110.0 EUR [replaced_by_contract]
    - deleted: Registration · Residents · Non-EAU Member 270.0 EUR [replaced_by_contract]
    - inserted: Urologists · EAU Member 160.0 EUR
    - inserted: Urologists · Non-EAU Member 400.0 EUR
    - inserted: Residents · EAU Member 110.0 EUR
    - inserted: Residents · Non-EAU Member 270.0 EUR

Stored values kept unconfirmed (nothing removed):
- #2192 pricing_tiers: stored_tiers_kept_unconfirmed
- #2200 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)
- #2215 venue_name: stored_value_kept_unconfirmed
- #2227 venue_name: stored_value_kept_unconfirmed
- #2615 abstract_deadline: stored_value_kept_unconfirmed

## Source 51 EANM Calendar of Events

Status `success`.
Reason codes: fee_no_evidence 3, replaced 2, specialty_fill_only 1, url_listing_page 2

| field | removed | replaced | added |
|---|---|---|---|
| abstract_deadline | 0 | 1 | 0 |
| abstract_open | 0 | 1 | 0 |

- #2258 17th International Conference on Pathology, Digital Pathology & Cancer
  - abstract_deadline replaced: 2026-12-15 -> 2026-12-31 [replaced]
  - abstract_open replaced: False -> True [replaced]

Stored values kept unconfirmed (nothing removed):
- #2258 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read)
- #2266 pricing_tiers: stored_tiers_kept_unconfirmed
- #2268 pricing_tiers: stored_tiers_kept_unconfirmed
- #2272 pricing_tiers: stored_tiers_kept_unconfirmed
- #2280 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)

## Source 52 SCCM Conference Calendar

Status `success`.
Reason codes: normaliser_refused 1, replaced 2, url_not_http 6

| field | removed | replaced | added |
|---|---|---|---|
| cpd_accredited | 0 | 0 | 6 |
| event_format | 0 | 0 | 6 |
| start_date | 0 | 0 | 6 |
| end_date | 0 | 0 | 6 |
| abstract_open | 0 | 0 | 6 |
| is_sold_out | 0 | 0 | 6 |
| booking_url | 0 | 1 | 6 |
| organiser_url | 0 | 1 | 6 |
| archived | 0 | 0 | 6 |

- #-6 The Future of POCUS Education (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-02-12
  - end_date added: (empty) -> 2027-02-12
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_zJE0JX49RJyKbebLWPlJ3Q
  - organiser_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_zJE0JX49RJyKbebLWPlJ3Q
  - archived added: (empty) -> False
- #-5 Neuroscience section Roundtable (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-01-29
  - end_date added: (empty) -> 2027-01-29
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_kQcDgDZ8QTWNRor_xaCUmg
  - organiser_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_kQcDgDZ8QTWNRor_xaCUmg
  - archived added: (empty) -> False
- #-4 Sedation Off, Awake, Rehabilitate: Rethinking Recovery in the ICU (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-01-26
  - end_date added: (empty) -> 2027-01-26
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_7y37k1IfQUGWleb7RlUEOA
  - organiser_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_7y37k1IfQUGWleb7RlUEOA
  - archived added: (empty) -> False
- #-3 ARDS at 60: From a Global Definition to Personalized Care (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-01-22
  - end_date added: (empty) -> 2027-01-22
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_lzGADtUlRMScwXjqFxHIvg
  - organiser_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_lzGADtUlRMScwXjqFxHIvg
  - archived added: (empty) -> False
- #-2 Reflection and Staff Resilience in the ICU (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-01-19
  - end_date added: (empty) -> 2027-01-19
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_UzHGDwGaR7-6A-HasybyRQ
  - organiser_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_UzHGDwGaR7-6A-HasybyRQ
  - archived added: (empty) -> False
- #-1 Pediatric Procedural Sedation: Safety, Science and the Sedation Team (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-01-08
  - end_date added: (empty) -> 2027-01-08
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_sbm-jXO7QEC4wASzkCrPxg
  - organiser_url added: (empty) -> https://us06web.zoom.us/webinar/register/WN_sbm-jXO7QEC4wASzkCrPxg
  - archived added: (empty) -> False
- #4577 (empty)
  - booking_url replaced: https://cce.geisinger.edu/content/fundamentals-critical-care-medicine-pediatric-april-29-30-2027 -> https://cce.geisinger.edu/content/fundamentals-critical-care-medicine-pediatric-april-29-30-2027#group-tabs-node-course-default3 [replaced]
  - organiser_url replaced: https://cce.geisinger.edu/content/fundamentals-critical-care-medicine-pediatric-april-29-30-2027 -> https://cce.geisinger.edu/content/fundamentals-critical-care-medicine-pediatric-april-29-30-2027#group-tabs-node-course-default3 [replaced]

Stored values kept unconfirmed (nothing removed):
- #2352 venue_name: stored_value_kept_unconfirmed
- #2359 city: stored_value_kept_unconfirmed
- #2359 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #2359 venue_name: stored_value_kept_unconfirmed
- #2367 city: stored_value_kept_unconfirmed
- #2367 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #2367 venue_name: stored_value_kept_unconfirmed
- #2388 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #2388 venue_name: stored_value_kept_unconfirmed
- #2414 abstract_deadline: stored_value_kept_unconfirmed
- #2414 pricing_tiers: stored_tiers_kept_unconfirmed (purge_only, partial_read, evidence_page_not_read)
- #3481 venue_name: stored_value_kept_unconfirmed
- #3845 venue_name: stored_value_kept_unconfirmed
- #3846 venue_name: stored_value_kept_unconfirmed
- #3847 venue_name: stored_value_kept_unconfirmed
- #3848 venue_name: stored_value_kept_unconfirmed
- #3855 city: stored_value_kept_unconfirmed
- #3855 venue_name: stored_value_kept_unconfirmed
- #3856 city: stored_value_kept_unconfirmed
- #3856 venue_name: stored_value_kept_unconfirmed
- #3857 city: stored_value_kept_unconfirmed
- #3857 venue_name: stored_value_kept_unconfirmed
- #3858 city: stored_value_kept_unconfirmed
- #3858 venue_name: stored_value_kept_unconfirmed
- #3859 city: stored_value_kept_unconfirmed
- #3859 venue_name: stored_value_kept_unconfirmed
- #3860 city: stored_value_kept_unconfirmed
- #3860 venue_name: stored_value_kept_unconfirmed
- #3861 city: stored_value_kept_unconfirmed
- #3861 venue_name: stored_value_kept_unconfirmed
- #3862 city: stored_value_kept_unconfirmed
- #3862 venue_name: stored_value_kept_unconfirmed
- #3863 city: stored_value_kept_unconfirmed
- #3863 venue_name: stored_value_kept_unconfirmed
- #3866 venue_name: stored_value_kept_unconfirmed
- #3868 venue_name: stored_value_kept_unconfirmed
- #3869 venue_name: stored_value_kept_unconfirmed
- #3870 venue_name: stored_value_kept_unconfirmed
- #3872 venue_name: stored_value_kept_unconfirmed
- #3874 venue_name: stored_value_kept_unconfirmed
- #3876 venue_name: stored_value_kept_unconfirmed
- #3877 venue_name: stored_value_kept_unconfirmed
- #3879 venue_name: stored_value_kept_unconfirmed
- #3880 venue_name: stored_value_kept_unconfirmed
- #3881 venue_name: stored_value_kept_unconfirmed
- #3882 venue_name: stored_value_kept_unconfirmed
- #3883 venue_name: stored_value_kept_unconfirmed
- #3885 venue_name: stored_value_kept_unconfirmed
- #4115 city: stored_value_kept_unconfirmed
- #4115 venue_name: stored_value_kept_unconfirmed
- #4391 venue_name: stored_value_kept_unconfirmed
- #4572 city: stored_value_kept_unconfirmed
- #4572 venue_name: stored_value_kept_unconfirmed
- #4576 venue_name: stored_value_kept_unconfirmed
- #4577 venue_name: stored_value_kept_unconfirmed

