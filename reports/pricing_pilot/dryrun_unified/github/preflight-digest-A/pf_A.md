# Contract pre-flight digest 20261218T161925Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 RCGP Events | success | 113 | 75 | 37 | 0 | 1 | 916 | 0 | 16 | 0 |
| 6 Royal College of Emergency Medicine (Events) | success | 39 | 14 | 3 | 0 | 22 | 0 | 0 | 13 | 1 |
| 7 Royal College of Emergency Medicine (On-Demand) | success | 31 | 20 | 3 | 0 | 8 | 0 | 0 | 1 | 0 |
| 8 RCEM Annual Conference 2027 | success | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 13 British Oncology Pharmacy Association | success | 14 | 14 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 14 British Thoracic Oncology Group | success | 9 | 8 | 1 | 0 | 0 | 0 | 0 | 5 | 2 |
| 19 ESTRO Congresses | success | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 4 | 0 |
| 20 San Antonio Breast Cancer Symposium | success | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 44 MDDUS Training & CPD | success | 69 | 45 | 14 | 0 | 10 | 0 | 0 | 6 | 0 |

## Source 1 RCGP Events

Status `success`.
Reason codes: fee_no_evidence 1, location_marker_venue 1, location_notice_value 2, no_evidence 3, replaced 1, specialty_fill_only 8

| field | removed | replaced | added |
|---|---|---|---|
| cpd_accredited | 0 | 0 | 1 |
| venue_name | 0 | 0 | 1 |
| event_format | 0 | 0 | 1 |
| start_date | 0 | 0 | 1 |
| end_date | 0 | 0 | 1 |
| abstract_open | 0 | 0 | 1 |
| is_sold_out | 0 | 1 | 1 |
| booking_url | 0 | 0 | 1 |
| organiser_url | 0 | 0 | 1 |
| archived | 0 | 0 | 1 |

- #-1 Yorkshire CPD day - Bradford (NEW ROW)
  - cpd_accredited added: (empty) -> False
  - venue_name added: (empty) -> Hollins Hall Hotel, Spa & Golf, Hollins Hall, Shipley
  - event_format added: (empty) -> in_person
  - start_date added: (empty) -> 2027-03-19
  - end_date added: (empty) -> 2027-03-19
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://engage.rcgp.org.uk/event/a2kWS000000alej?recordId=a2kWS000000alej&utm_source=rcgpwebsite&utm_medium=listing&utm_campaign=events
  - organiser_url added: (empty) -> https://engage.rcgp.org.uk/event/a2kWS000000alej?recordId=a2kWS000000alej&utm_source=rcgpwebsite&utm_medium=listing&utm_campaign=events
  - archived added: (empty) -> False
- #3613 (empty)
  - is_sold_out replaced: False -> True [replaced]

Stored values kept unconfirmed (nothing removed):
- #3070 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, evidence_miss_refusal)

## Source 6 Royal College of Emergency Medicine (Events)

Status `success`.
- FLAG: 22/39 = 56% of the reads were blocked / failed / degraded (the stored rows were kept, but the source is mostly unreadable from here)
Reason codes: replaced_by_contract 12, specialty_fill_only 1

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 12 | 0 | 16 |

- #3606 EMTA conference 2027
  - tiers 4 -> 8
    - deleted: Non-member all grades except student / retired £280 560.0 GBP [replaced_by_contract]
    - deleted: Non-member student / retired £245 490.0 GBP [replaced_by_contract]
    - deleted: Member all grades except student / retired £155 310.0 GBP [replaced_by_contract]
    - deleted: Member student / retired £120 240.0 GBP [replaced_by_contract]
    - inserted: Non-member all grades except student / retired · 2 days 560.0 GBP
    - inserted: Non-member all grades except student / retired · 1 day 280.0 GBP
    - inserted: Non-member student / retired · 2 days 490.0 GBP
    - inserted: Non-member student / retired · 1 day 245.0 GBP
    - inserted: Member all grades except student / retired · 2 days 310.0 GBP
    - inserted: Member all grades except student / retired · 1 day 155.0 GBP
    - inserted: Member student / retired · 2 days 240.0 GBP
    - inserted: Member student / retired · 1 day 120.0 GBP
- #4394 ACP conference 2027
  - tiers 8 -> 8
    - deleted: Non-member all grades except student / retired 560.0 GBP [replaced_by_contract]
    - deleted: Non-member student / retired 490.0 GBP [replaced_by_contract]
    - deleted: Member all grades except student / retired 310.0 GBP [replaced_by_contract]
    - deleted: Member student / retired 240.0 GBP [replaced_by_contract]
    - deleted: Non-member all grades except student / retired 280.0 GBP [replaced_by_contract]
    - deleted: Non-member student / retired 245.0 GBP [replaced_by_contract]
    - deleted: Member all grades except student / retired 155.0 GBP [replaced_by_contract]
    - deleted: Member student / retired 120.0 GBP [replaced_by_contract]
    - inserted: Full conference face to face (Tuesday 8 and Wednesday 9 June) · Non-member all grades except student / retired · Fee 560.0 GBP
    - inserted: Full conference face to face (Tuesday 8 and Wednesday 9 June) · Non-member student / retired · Fee 490.0 GBP
    - inserted: Full conference face to face (Tuesday 8 and Wednesday 9 June) · Member all grades except student / retired · Fee 310.0 GBP
    - inserted: Full conference face to face (Tuesday 8 and Wednesday 9 June) · Member student / retired · Fee 240.0 GBP
    - inserted: 1 day face to face (Tuesday 8 OR Wednesday 9 June) · Non-member all grades except student / retired · Fee 280.0 GBP
    - inserted: 1 day face to face (Tuesday 8 OR Wednesday 9 June) · Non-member student / retired · Fee 245.0 GBP
    - inserted: 1 day face to face (Tuesday 8 OR Wednesday 9 June) · Member all grades except student / retired · Fee 155.0 GBP
    - inserted: 1 day face to face (Tuesday 8 OR Wednesday 9 June) · Member student / retired · Fee 120.0 GBP

## Source 7 Royal College of Emergency Medicine (On-Demand)

Status `success`.
Reason codes: specialty_fill_only 1


## Source 8 RCEM Annual Conference 2027

Status `success`.


## Source 13 British Oncology Pharmacy Association

Status `success`.


## Source 14 British Thoracic Oncology Group

Status `success`.
- FLAG: would lose 2/6 = 33% of prices (all stored tiers of the source)
- FLAG: would lose 2/5 = 40% of prices (of the events the run touched)
Reason codes: replaced_by_contract 5

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 5 | 0 | 3 |

- #1628 25th BTOG Annual Conference 2027
  - tiers 5 -> 3
    - deleted: Concessionary rate for All Nurses, AHPs, Screening and Clinical Trial Personnel and All Drs before CCT completion inc... 330.0 GBP [replaced_by_contract]
    - deleted: Full rate for Drs with CCT - Consultants, Academic Professors and other senior personnel 600.0 GBP [replaced_by_contract]
    - deleted: Per day charge for concessionary and full rate 220.0 GBP [replaced_by_contract]
    - deleted: Non-profit and patient group rate 330.0 GBP [replaced_by_contract]
    - deleted: Non-sponsors industry rate 360.0 GBP [replaced_by_contract]
    - inserted: Registration · Concessionary rate for All Nurses, AHPs, Screening and Clinical Trial Personnel and All Drs before CCT co 330.0 GBP
    - inserted: Registration · Full rate for Drs with CCT - Consultants, Academic Professors and other senior personnel 600.0 GBP
    - inserted: Registration · Non-profit and patient group rate 330.0 GBP

## Source 19 ESTRO Congresses

Status `success`.
Reason codes: replaced_by_contract 4

| field | removed | replaced | added |
|---|---|---|---|
| pricing_tiers | 4 | 0 | 12 |

- #4313 ESTRO IMPACT 2027
  - tiers 4 -> 12
    - deleted: ESTRO member 680.0 EUR [replaced_by_contract]
    - deleted: Non-member 1000.0 EUR [replaced_by_contract]
    - deleted: In training / RTT (flat rate) 390.0 EUR [replaced_by_contract]
    - deleted: All fees are in euros and include Danish VAT (25%). 490.0 EUR [replaced_by_contract]
    - inserted: ESTRO member · Early until 3 Sep 2027 680.0 EUR
    - inserted: ESTRO member · Late 4 Sep – 26 Nov 2027 850.0 EUR
    - inserted: ESTRO member · Desk 5–6 Dec 2027 1000.0 EUR
    - inserted: Non-member · Early until 3 Sep 2027 930.0 EUR
    - inserted: Non-member · Late 4 Sep – 26 Nov 2027 1160.0 EUR
    - inserted: Non-member · Desk 5–6 Dec 2027 1370.0 EUR
    - inserted: ESTRO member from an emerging country · Early until 3 Sep 2027 390.0 EUR
    - inserted: ESTRO member from an emerging country · Late 4 Sep – 26 Nov 2027 390.0 EUR
    - inserted: ESTRO member from an emerging country · Desk 5–6 Dec 2027 390.0 EUR
    - inserted: In training / RTT (flat rate) · Early until 3 Sep 2027 490.0 EUR
    - inserted: In training / RTT (flat rate) · Late 4 Sep – 26 Nov 2027 490.0 EUR
    - inserted: In training / RTT (flat rate) · Desk 5–6 Dec 2027 490.0 EUR

## Source 20 San Antonio Breast Cancer Symposium

Status `success`.


## Source 44 MDDUS Training & CPD

Status `success`.
Reason codes: specialty_fill_only 2, url_listing_page 4

| field | removed | replaced | added |
|---|---|---|---|
| cpd_points | 0 | 0 | 8 |
| cpd_accredited | 0 | 0 | 8 |
| event_format | 0 | 0 | 8 |
| start_date | 0 | 0 | 8 |
| end_date | 0 | 0 | 8 |
| abstract_open | 0 | 0 | 8 |
| is_sold_out | 0 | 0 | 8 |
| booking_url | 0 | 0 | 8 |
| organiser_url | 0 | 0 | 8 |
| archived | 0 | 0 | 8 |
| pricing_tiers | 0 | 0 | 16 |

- #-9 Professionalism: Fulfilling your duties as a dentist (NEW ROW)
  - cpd_points added: (empty) -> 5
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-11-09
  - end_date added: (empty) -> 2027-11-09
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/november/professionalism-fulfilling-your-duties-as-a-dentist
  - organiser_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/november/professionalism-fulfilling-your-duties-as-a-dentist
  - archived added: (empty) -> False
  - tiers 0 -> 2
    - inserted: MDDUS member 120.0 GBP
    - inserted: Non-member 175.0 GBP
- #-8 Professionalism: Fulfilling your duties as a doctor (NEW ROW)
  - cpd_points added: (empty) -> 5
  - cpd_accredited added: (empty) -> True
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-11-02
  - end_date added: (empty) -> 2027-11-02
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/november/professionalism-fulfilling-your-duties-as-a-doctor
  - organiser_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/november/professionalism-fulfilling-your-duties-as-a-doctor
  - archived added: (empty) -> False
  - tiers 0 -> 2
    - inserted: MDDUS member 120.0 GBP
    - inserted: Non-member 175.0 GBP
- #-7 Professionalism: Fulfilling your duties as a doctor (NEW ROW)
  - cpd_points added: (empty) -> 5
  - cpd_accredited added: (empty) -> True
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-09-02
  - end_date added: (empty) -> 2027-09-02
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/september/professionalism-fulfilling-your-duties-as-a-doctor
  - organiser_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/september/professionalism-fulfilling-your-duties-as-a-doctor
  - archived added: (empty) -> False
  - tiers 0 -> 2
    - inserted: MDDUS member 120.0 GBP
    - inserted: Non-member 175.0 GBP
- #-6 Professionalism: Fulfilling your duties as a dentist (NEW ROW)
  - cpd_points added: (empty) -> 5
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-08-25
  - end_date added: (empty) -> 2027-08-25
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/august/professionalism-fulfilling-your-duties-as-a-dentist
  - organiser_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/august/professionalism-fulfilling-your-duties-as-a-dentist
  - archived added: (empty) -> False
  - tiers 0 -> 2
    - inserted: MDDUS member 120.0 GBP
    - inserted: Non-member 175.0 GBP
- #-5 Professionalism: Fulfilling your duties as a doctor (NEW ROW)
  - cpd_points added: (empty) -> 5
  - cpd_accredited added: (empty) -> True
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-06-02
  - end_date added: (empty) -> 2027-06-02
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/june/professionalism-fulfilling-your-duties-as-a-doctor
  - organiser_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/june/professionalism-fulfilling-your-duties-as-a-doctor
  - archived added: (empty) -> False
  - tiers 0 -> 2
    - inserted: MDDUS member 120.0 GBP
    - inserted: Non-member 175.0 GBP
- #-4 Professionalism: Fulfilling your duties as a dentist (NEW ROW)
  - cpd_points added: (empty) -> 5
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-05-13
  - end_date added: (empty) -> 2027-05-13
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/may/professionalism-fulfilling-your-duties-as-a-dentist
  - organiser_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/may/professionalism-fulfilling-your-duties-as-a-dentist
  - archived added: (empty) -> False
  - tiers 0 -> 2
    - inserted: MDDUS member 120.0 GBP
    - inserted: Non-member 175.0 GBP
- #-3 Professionalism: Fulfilling your duties as a dentist (NEW ROW)
  - cpd_points added: (empty) -> 5
  - cpd_accredited added: (empty) -> False
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-02-10
  - end_date added: (empty) -> 2027-02-10
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/february/professionalism-fulfilling-your-duties-as-a-dentist
  - organiser_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/february/professionalism-fulfilling-your-duties-as-a-dentist
  - archived added: (empty) -> False
  - tiers 0 -> 2
    - inserted: MDDUS member 120.0 GBP
    - inserted: Non-member 175.0 GBP
- #-2 Professionalism: Fulfilling your duties as a doctor (NEW ROW)
  - cpd_points added: (empty) -> 5
  - cpd_accredited added: (empty) -> True
  - event_format added: (empty) -> online
  - start_date added: (empty) -> 2027-02-02
  - end_date added: (empty) -> 2027-02-02
  - abstract_open added: (empty) -> False
  - is_sold_out added: (empty) -> False
  - booking_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/february/professionalism-fulfilling-your-duties-as-a-doctor
  - organiser_url added: (empty) -> https://www.mddus.com/training-and-cpd/events/2027/february/professionalism-fulfilling-your-duties-as-a-doctor
  - archived added: (empty) -> False
  - tiers 0 -> 2
    - inserted: MDDUS member 120.0 GBP
    - inserted: Non-member 175.0 GBP

