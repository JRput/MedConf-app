# Contract pre-flight 20261219T135359Z

Read-only trial of the real scraper path (data contract ON, `--recheck-all`) for source(s) 42, 53, 69, 147, 159, 160, 164. Contract version `2026-12-12.2`. **Nothing was written to production**: ReadOnlyClient (writes and rpc raise WriteBlocked) + httpx GET/HEAD-only transport guard (installed: True) + RecordingClient (writes recorded, never sent).

## Prerequisites in production (read-only probes)
- data_quarantine_table: OK
- organiser_name_column: OK
- detail_columns (last_detail_attempt_at, last_detail_outcome, detail_hash): OK
- description_quality_column: OK
- conferences_country_column: OK
- The simulation ASSUMES migration 20261208000000 is applied (organiser_name, last_detail_*, detail_hash are written as they will be at trial time); `--production-schema` shows today's schema instead.

## Summary

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 42 ARVO Annual Meeting | success | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 24 | 0 |
| 53 Advance HE Events | success | 131 | 109 | 22 | 0 | 0 | 0 | 0 | 2 | 0 |
| 69 ERA Events (other events, Congress, Educ... | blocked | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| 147 AAP National Conference & Exhibition | success | 1 | 0 | 1 | 0 | 0 | 0 | 0 | 0 | 0 |
| 159 EANS Community Calendar | success | 18 | 16 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| 160 ABN Community Calendar | success | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 164 FACE – The Aesthetic Show UK | success | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Source 42 ARVO Annual Meeting

Status `success` in 30.9 s. https://www.arvo.org/annual-meeting/

### Reads
rows read 1 (new rows 0) / unchanged 0 / written 1 / blocked 0 / failed 0 / new rows refused 0 / deferred 0
Degraded own-page reads (stored row kept): thin_page 0, not_this_event 0, challenge 0. Outcome codes: {'written': 1}
Would-be writes: {'conferences.update': 1, 'conferences.update.bookkeeping': 2, 'contract_flags.update': 2, 'event_page_text.update': 1, 'event_page_text.upsert': 1, 'pricing_tiers.delete': 18, 'pricing_tiers.insert': 15, 'source_shape_runs.insert': 1}

### Per field (conferences)
no field would change

### Per reason code (quarantine copies: values removed / changed / kept / refused)
| reason | conferences | pricing_tiers | course_sessions |
|---|---|---|---|
| fee_side_charge |  | {'proposal_refused': 6} |  |
| replaced_by_contract |  | {'stored_tier_removed': 18} |  |

**fee_side_charge** - examples (conference id, title, field, old -> new, evidence / detail)
- [proposal_refused] #2053 ARVO Annual Meeting 2027 / tier: None -> {'label': 'CME Credit Fee · Member (Regular & Early Career) and nonmember · Early bird until March 10, 2027', 'price': 99.0, 'currency': 'USD', 'early_bird': True} | label names 'CME Credit Fee'
- [proposal_refused] #2053 ARVO Annual Meeting 2027 / tier: None -> {'label': 'CME Credit Fee · Member (Regular & Early Career) and nonmember · Standard until April 23, 2027', 'price': 119.0, 'currency': 'USD', 'early_bird': False} | label names 'CME Credit Fee'
- [proposal_refused] #2053 ARVO Annual Meeting 2027 / tier: None -> {'label': 'CME Credit Fee · Member (Regular & Early Career) and nonmember · Late', 'price': 119.0, 'currency': 'USD', 'early_bird': False} | label names 'CME Credit Fee'
- [proposal_refused] #2053 ARVO Annual Meeting 2027 / tier: None -> {'label': 'CME Credit Fee · Member-in-Training · Early bird until March 10, 2027', 'price': 79.0, 'currency': 'USD', 'early_bird': True} | label names 'CME Credit Fee'
- [proposal_refused] #2053 ARVO Annual Meeting 2027 / tier: None -> {'label': 'CME Credit Fee · Member-in-Training · Standard until April 23, 2027', 'price': 79.0, 'currency': 'USD', 'early_bird': False} | label names 'CME Credit Fee'
- [proposal_refused] #2053 ARVO Annual Meeting 2027 / tier: None -> {'label': 'CME Credit Fee · Member-in-Training · Late', 'price': 79.0, 'currency': 'USD', 'early_bird': False} | label names 'CME Credit Fee'

**replaced_by_contract** - examples (conference id, title, field, old -> new, evidence / detail)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Regular member · Early Bird until March 10, 2027', 'price': 385.0, 'currency': 'USD', 'early_bird': True} -> None | replaced by the new contract-kept set (complete read)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Regular member · Standard until April 23, 2027', 'price': 545.0, 'currency': 'USD', 'early_bird': False} -> None | replaced by the new contract-kept set (complete read)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Regular member · Late', 'price': 600.0, 'currency': 'USD', 'early_bird': False} -> None | replaced by the new contract-kept set (complete read)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Early Career member · Early Bird until March 10, 2027', 'price': 325.0, 'currency': 'USD', 'early_bird': True} -> None | replaced by the new contract-kept set (complete read)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Early Career member · Standard until April 23, 2027', 'price': 460.0, 'currency': 'USD', 'early_bird': False} -> None | replaced by the new contract-kept set (complete read)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Early Career member · Late', 'price': 500.0, 'currency': 'USD', 'early_bird': False} -> None | replaced by the new contract-kept set (complete read)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Member-in-Training · Early Bird until March 10, 2027', 'price': 270.0, 'currency': 'USD', 'early_bird': True} -> None | replaced by the new contract-kept set (complete read)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Member-in-Training · Standard until April 23, 2027', 'price': 380.0, 'currency': 'USD', 'early_bird': False} -> None | replaced by the new contract-kept set (complete read)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Member-in-Training · Late', 'price': 400.0, 'currency': 'USD', 'early_bird': False} -> None | replaced by the new contract-kept set (complete read)
- [stored_tier_removed] #2053 ARVO Annual Meeting 2027 / tier: {'label': 'Registration · Nonmember · Early Bird until March 10, 2027', 'price': 705.0, 'currency': 'USD', 'early_bird': True} -> None | replaced by the new contract-kept set (complete read)

### Tiers
stored 18 -> after 15 (events touched: 18 -> 15); rows removed 18, added 15; events with a different price list: 1
- #2053 ARVO Annual Meeting 2027: 18 -> 15 (removed because ['replaced_by_contract']) before ["Registration · Regular member · Early Bird until March 10, 2027 385.0 USD", "Registration · Regular member · Standard until April 23, 2027 545.0 USD", "Registration · Regular member · Late 600.0 USD", "Registration · Early Career member · Early Bird until March 10, 2027 325.0 USD", "Registration · Early Career member · Standard until April 23, 2027 460.0 USD", "Registration · Early Career member · Late 500.0 USD", "Registration · Member-in-Training · Early Bird until March ... after ["Registration · Regular member · Early Bird until March 10, 2027 385.0 USD", "Registration · Regular member · Standard until April 23, 2027 545.0 USD", "Registration · Regular member · Late 600.0 USD", "Registration · Early Career member · Early Bird until March 10, 2027 325.0 USD", "Registration · Early Career member · Standard until April 23, 2027 460.0 USD", "Registration · Early Career member · Late 500.0 USD", "Registration · Member-in-Training · Early Bird until March ...

Every removed / replaced stored price (18; all of them in the .json, the copies in the .jsonl):
- #2053 ARVO Annual Meeting 2027: Registration · Regular member · Early Bird until March 10, 2... 385.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Regular member · Standard until April 23, 202... 545.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Regular member · Late 600.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Early Career member · Early Bird until March ... 325.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Early Career member · Standard until April 23... 460.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Early Career member · Late 500.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Member-in-Training · Early Bird until March 1... 270.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Member-in-Training · Standard until April 23,... 380.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Member-in-Training · Late 400.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Nonmember · Early Bird until March 10, 2027 705.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Nonmember · Standard until April 23, 2027 865.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Nonmember · Late 920.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Nonmember (includes 1 Year Regular Membership... 705.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Nonmember (includes 1 Year Regular Membership... 865.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Nonmember (includes 1 Year Regular Membership... 920.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Nonmember-in-Training · Early Bird until Marc... 420.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Nonmember-in-Training · Standard until April ... 530.0 USD - replaced_by_contract
- #2053 ARVO Annual Meeting 2027: Registration · Nonmember-in-Training · Late 550.0 USD - replaced_by_contract

### Stored tiers kept unconfirmed (FW8: nothing removed, re-read next run): 0 events, 0 stored tiers

### Specialty from -> to (0)

### organiser_name set (0)

### Un-archive candidates (0)

### Descriptions: published 0, changed 0, blanked 0 (stored with a description: 1)
### Course sessions: removed 0, added 0; new events 0; events refused whole 0 of 1 live

## Source 53 Advance HE Events

Status `success` in 40.4 s. https://advance-he.ac.uk/events/

### Reads
rows read 131 (new rows 1) / unchanged 109 / written 22 / blocked 0 / failed 0 / new rows refused 0 / deferred 0
Degraded own-page reads (stored row kept): thin_page 0, not_this_event 0, challenge 0. Outcome codes: {'written': 22, 'unchanged': 81, 'archived_no_future': 28}
Would-be writes: {'conferences.insert': 1, 'conferences.update': 21, 'conferences.update.bookkeeping': 131, 'contract_flags.update': 8, 'event_page_text.update': 5, 'pricing_tiers.insert': 2, 'source_shape_runs.insert': 1}

### Per field (conferences)
| field | set | changed | removed |
|---|---|---|---|
| abstract_open | 1 | 0 | 0 |
| archived | 1 | 0 | 0 |
| booking_url | 1 | 0 | 0 |
| conference_name | 1 | 0 | 0 |
| cpd_accredited | 1 | 0 | 0 |
| event_format | 1 | 0 | 0 |
| event_type | 1 | 0 | 0 |
| is_flagship | 1 | 0 | 0 |
| is_non_clinical | 1 | 0 | 0 |
| is_on_demand | 1 | 0 | 0 |
| is_sold_out | 1 | 0 | 0 |
| organiser_url | 1 | 0 | 0 |
| source_id | 1 | 0 | 0 |
| source_url | 1 | 0 | 0 |
| specialty | 1 | 0 | 0 |
| start_date | 1 | 0 | 0 |
| start_time | 1 | 0 | 0 |

### Per reason code (quarantine copies: values removed / changed / kept / refused)
| reason | conferences | pricing_tiers | course_sessions |
|---|---|---|---|
| date_start_after_end | {'refused_new': 1} |  |  |
| specialty_fill_only | {'kept': 1} |  |  |

**date_start_after_end** - examples (conference id, title, field, old -> new, evidence / detail)
- [refused_new] #-1 Mental Wellbeing in Higher Education: Recharge eve... / end_date: None -> None (proposed 2026-06-18) | end 2026-06-18 before start 2027-06-17

**specialty_fill_only** - examples (conference id, title, field, old -> new, evidence / detail)
- [kept] #2412 Assessment and Feedback Symposium 2027 / specialty: Medical Education -> Medical Education (proposed Leadership & Management) | specialty is fill-only until the owner's specialty review: 'Medical Education' kept, 'Leadership & Management' refused

### Tiers
stored 175 -> after 175 (events touched: 0 -> 2); rows removed 0, added 2; events with a different price list: 1
- #-1 Mental Wellbeing in Higher Education: Recharge eve...: 0 -> 2 (removed because []) before [] after ['Registration · Member 305.0 GBP', 'Registration · Non-Member 305.0 GBP']

### Stored tiers kept unconfirmed (FW8: nothing removed, re-read next run): 5 events, 9 stored tiers
Conditions: {'purge_only': 5, 'page_not_read': 5, 'evidence_page_not_read': 5}
- #2377 Framework for Leading in Higher Education Launch e...: 1 kept, 0 new not written (purge_only, page_not_read, evidence_page_not_read)
- #2408 GCPD Leading the Board 26/27 – Session 2: 2 kept, 0 new not written (purge_only, page_not_read, evidence_page_not_read)
- #2415 Leadership Skills Workshop: Leading Collaborations...: 2 kept, 0 new not written (purge_only, page_not_read, evidence_page_not_read)
- #2420 Leadership Skills Workshop: Leading with Financial...: 2 kept, 0 new not written (purge_only, page_not_read, evidence_page_not_read)
- #2424 Leadership Skills Workshop: Leading and Preparing ...: 2 kept, 0 new not written (purge_only, page_not_read, evidence_page_not_read)

### Specialty from -> to (1)
- None -> Wellbeing: 1
  - #-1 Mental Wellbeing in Higher Education: Recharge eve...: None -> Wellbeing

### organiser_name set (0)

### Un-archive candidates (0)

### Descriptions: published 0, changed 0, blanked 0 (stored with a description: 50)
### Course sessions: removed 0, added 0; new events 1; events refused whole 0 of 102 live

## Source 69 ERA Events (other events, Congress, Education, CME)

Status `blocked` in 97.1 s. https://www.era-online.org/events/other-events/
Error details: blocked by anti-bot challenge (https://www.era-online.org/events/other-events/); No event cards extracted from listing

### FLAGS
- **run status 'blocked': blocked by anti-bot challenge (https://www.era-online.org/events/other-events/); No event cards extracted from listing**

### Reads
rows read 0 (new rows 0) / unchanged 0 / written 0 / blocked 0 / failed 0 / new rows refused 0 / deferred 0
Degraded own-page reads (stored row kept): thin_page 0, not_this_event 0, challenge 0. Outcome codes: {}
Would-be writes: {'source_shape_runs.insert': 1}

### Per field (conferences)
no field would change

### Per reason code (quarantine copies: values removed / changed / kept / refused)
no quarantine copy would be made

### Tiers
stored 1 -> after 1 (events touched: 0 -> 0); rows removed 0, added 0; events with a different price list: 0

### Stored tiers kept unconfirmed (FW8: nothing removed, re-read next run): 0 events, 0 stored tiers

### Specialty from -> to (0)

### organiser_name set (0)

### Un-archive candidates (0)

### Descriptions: published 0, changed 0, blanked 0 (stored with a description: 2)
### Course sessions: removed 0, added 0; new events 0; events refused whole 0 of 4 live

## Source 147 AAP National Conference & Exhibition

Status `success` in 73.3 s. https://aapexperience.org/future-dates/

### Reads
rows read 1 (new rows 0) / unchanged 0 / written 1 / blocked 0 / failed 0 / new rows refused 0 / deferred 0
Degraded own-page reads (stored row kept): thin_page 0, not_this_event 0, challenge 0. Outcome codes: {'written': 1}
Would-be writes: {'conferences.update': 1, 'conferences.update.bookkeeping': 1, 'contract_flags.delete': 1, 'contract_flags.insert': 1, 'contract_flags.update': 3, 'event_page_text.update': 1, 'source_shape_runs.insert': 1}

### Per field (conferences)
no field would change

### Per reason code (quarantine copies: values removed / changed / kept / refused)
no quarantine copy would be made

### Tiers
stored 0 -> after 0 (events touched: 0 -> 0); rows removed 0, added 0; events with a different price list: 0

### Stored tiers kept unconfirmed (FW8: nothing removed, re-read next run): 0 events, 0 stored tiers

### Specialty from -> to (0)

### organiser_name set (0)

### Un-archive candidates (0)

### Descriptions: published 0, changed 0, blanked 0 (stored with a description: 1)
### Course sessions: removed 0, added 0; new events 0; events refused whole 0 of 1 live

## Source 159 EANS Community Calendar

Status `success` in 158.2 s. https://www.eans.org/events/event_list.asp

### Reads
rows read 18 (new rows 0) / unchanged 16 / written 2 / blocked 0 / failed 0 / new rows refused 0 / deferred 0
Degraded own-page reads (stored row kept): thin_page 0, not_this_event 0, challenge 0. Outcome codes: {'unchanged': 16, 'written': 2}
Would-be writes: {'conferences.update': 18, 'conferences.update.bookkeeping': 18, 'contract_flags.update': 4, 'event_page_text.update': 1, 'event_page_text.upsert': 17, 'source_shape_runs.insert': 1}

### Per field (conferences)
no field would change

### Per reason code (quarantine copies: values removed / changed / kept / refused)
no quarantine copy would be made

### Tiers
stored 1 -> after 1 (events touched: 0 -> 0); rows removed 0, added 0; events with a different price list: 0

### Stored tiers kept unconfirmed (FW8: nothing removed, re-read next run): 0 events, 0 stored tiers

### Specialty from -> to (0)

### organiser_name set (0)

### Un-archive candidates (0)

### Descriptions: published 0, changed 0, blanked 0 (stored with a description: 11)
### Course sessions: removed 0, added 0; new events 0; events refused whole 0 of 18 live

## Source 160 ABN Community Calendar

Status `success` in 51.5 s. https://www.theabn.org/events/event_list.asp

### Reads
rows read 2 (new rows 0) / unchanged 2 / written 0 / blocked 0 / failed 0 / new rows refused 0 / deferred 0
Degraded own-page reads (stored row kept): thin_page 0, not_this_event 0, challenge 0. Outcome codes: {'unchanged': 2}
Would-be writes: {'conferences.update.bookkeeping': 2, 'event_page_text.upsert': 2, 'source_shape_runs.insert': 1}

### Per field (conferences)
no field would change

### Per reason code (quarantine copies: values removed / changed / kept / refused)
no quarantine copy would be made

### Tiers
stored 0 -> after 0 (events touched: 0 -> 0); rows removed 0, added 0; events with a different price list: 0

### Stored tiers kept unconfirmed (FW8: nothing removed, re-read next run): 0 events, 0 stored tiers

### Specialty from -> to (0)

### organiser_name set (0)

### Un-archive candidates (0)

### Descriptions: published 0, changed 0, blanked 0 (stored with a description: 0)
### Course sessions: removed 0, added 0; new events 0; events refused whole 0 of 2 live

## Source 164 FACE – The Aesthetic Show UK

Status `success` in 2.5 s. https://www.faceconference.com/
Error details: listing verified empty: The Aesthetic Show UK 2026 ended 2026-06-27; no later edition listed

### Reads
rows read 0 (new rows 0) / unchanged 0 / written 0 / blocked 0 / failed 0 / new rows refused 0 / deferred 0
Degraded own-page reads (stored row kept): thin_page 0, not_this_event 0, challenge 0. Outcome codes: {}
Would-be writes: {'source_shape_runs.insert': 1}

### Per field (conferences)
no field would change

### Per reason code (quarantine copies: values removed / changed / kept / refused)
no quarantine copy would be made

### Tiers
stored 0 -> after 0 (events touched: 0 -> 0); rows removed 0, added 0; events with a different price list: 0

### Stored tiers kept unconfirmed (FW8: nothing removed, re-read next run): 0 events, 0 stored tiers

### Specialty from -> to (0)

### organiser_name set (0)

### Un-archive candidates (0)

### Descriptions: published 0, changed 0, blanked 0 (stored with a description: 0)
### Course sessions: removed 0, added 0; new events 0; events refused whole 0 of 0 live

