# Contract pre-flight digest 20261218T171833Z

Contract version `2026-12-12.2`. Redacted digest: whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed.

| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |
|---|---|---|---|---|---|---|---|---|---|---|
| 168 ADA Professional Meetings | success | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 169 Diabetes UK Professional Events | success | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| 171 ENT UK Events | success | 13 | 7 | 6 | 0 | 0 | 0 | 0 | 187 | 0 |
| 172 British Hip Society Meetings | success | 2 | 1 | 1 | 0 | 0 | 0 | 0 | 2 | 0 |

## Source 168 ADA Professional Meetings

Status `success`.


## Source 169 Diabetes UK Professional Events

Status `success`.


## Source 171 ENT UK Events

Status `success`.
Reason codes: grid_label_conflict 64, replaced 2, replaced_by_contract 121

| field | removed | replaced | added |
|---|---|---|---|
| cpd_points | 0 | 0 | 2 |
| cpd_accredited | 0 | 2 | 0 |
| pricing_tiers | 121 | 0 | 131 |

- #4362 SFO Webinar: Building a portfolio for a career in ENT
  - tiers 1 -> 1
    - deleted: Registration · ENT UK Members 0.0 GBP [replaced_by_contract]
    - inserted: Prices · ENT UK Members - SFO 2027 Webinar 0.0 GBP
- #4364 BSO (The British Society of Otology) Balance Course 2027
  - cpd_points added: (empty) -> 7
  - cpd_accredited replaced: False -> True [replaced]
  - tiers 2 -> 2
    - deleted: Registration · Member delegate fee (all grades) 250.0 GBP [replaced_by_contract]
    - deleted: Registration · Non-member delegate fee (all grades) 310.0 GBP [replaced_by_contract]
    - inserted: Prices · Member delegate fee (all grades) 250.0 GBP
    - inserted: Prices · Non-member delegate fee (all grades) 310.0 GBP
- #4365 BSO (The British Society of Otology) Juniors day and Annual Meeting 2027
  - cpd_points added: (empty) -> 2
  - cpd_accredited replaced: False -> True [replaced]
  - tiers 42 -> 46
    - deleted: Registration · Allied Professional Member Delegate fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Allied Professional Member Delegate fee · Late booking 240.0 GBP [replaced_by_contract]
    - deleted: Registration · Allied Professional Non-Member Delegate fee · Advance booking 260.0 GBP [replaced_by_contract]
    - deleted: Registration · Allied Professional Non-Member Delegate fee · Late booking 280.0 GBP [replaced_by_contract]
    - deleted: Registration · Associate (SAS) Member Delegate fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Associate (SAS) Member Delegate fee · Late booking 240.0 GBP [replaced_by_contract]
    - deleted: Registration · Associate (SAS) Non-Member Delegate fee · Advance booking 260.0 GBP [replaced_by_contract]
    - deleted: Registration · Associate (SAS) Non-Member Delegate fee · Late booking 280.0 GBP [replaced_by_contract]
    - deleted: Registration · Consultant Member Delegate fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Consultant Member Delegate fee · Late booking 240.0 GBP [replaced_by_contract]
    - deleted: Registration · Consultant Non-Member Delegate fee · Advance booking 260.0 GBP [replaced_by_contract]
    - deleted: Registration · Consultant Non-Member Delegate fee · Late booking 280.0 GBP [replaced_by_contract]
    - deleted: Registration · Honorary Member Delegate fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Honorary Member Delegate fee · Late booking 240.0 GBP [replaced_by_contract]
    - deleted: Registration · International Member Delegate fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · International Member Delegate fee · Late booking 240.0 GBP [replaced_by_contract]
    - deleted: Registration · Maternity/Paternity Grade Member Delegate fee · Advance booking 150.0 GBP [replaced_by_contract]
    - deleted: Registration · Maternity/Paternity Grade Member Delegate fee · Late booking 170.0 GBP [replaced_by_contract]
    - deleted: Registration · Retired Member Delegate fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Retired Member Delegate fee · Late booking 240.0 GBP [replaced_by_contract]
    - deleted: Registration · Retired Non-Member Delegate fee · Advance booking 260.0 GBP [replaced_by_contract]
    - deleted: Registration · Retired Non-Member Delegate fee · Late booking 280.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Foundation Doctors only) Member Delegate fee · Advance booking 150.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Foundation Doctors only) Member Delegate fee · Late booking 170.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Foundation Doctors only) Non-Member Delegate fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Foundation Doctors only) Non-Member Delegate fee · Late booking 210.0 GBP [replaced_by_contract]
    - deleted: Registration · ST1-3 Member Delegate fee · Advance booking 150.0 GBP [replaced_by_contract]
    - deleted: Registration · ST1-3 Member Delegate fee · Late booking 170.0 GBP [replaced_by_contract]
    - deleted: Registration · ST1-3 Non-Member Delegate fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · ST1-3 Non-Member Delegate fee · Late booking 210.0 GBP [replaced_by_contract]
    - deleted: Registration · ST4-6 Member Delegate fee · Advance booking 150.0 GBP [replaced_by_contract]
    - deleted: Registration · ST4-6 Member Delegate fee · Late booking 170.0 GBP [replaced_by_contract]
    - deleted: Registration · ST4-6 Non-Member Delegate fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · ST4-6 Non-Member Delegate fee · Late booking 210.0 GBP [replaced_by_contract]
    - deleted: Registration · ST7-8 Member Delegate fee · Advance booking 150.0 GBP [replaced_by_contract]
    - deleted: Registration · ST7-8 Member Delegate fee · Late booking 170.0 GBP [replaced_by_contract]
    - deleted: Registration · ST7-8 Non-Member Delegate fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · ST7-8 Non-Member Delegate fee · Late booking 210.0 GBP [replaced_by_contract]
    - deleted: Registration · Young Consultant Member Delegate fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Young Consultant Member Delegate fee · Late booking 240.0 GBP [replaced_by_contract]
    - deleted: Registration · Young Consultant Non-Member Delegate fee · Advance booking 260.0 GBP [replaced_by_contract]
    - deleted: Registration · Young Consultant Non-Member Delegate fee · Late booking 280.0 GBP [replaced_by_contract]
    - inserted: Prices · Allied Professional Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Allied Professional Member Delegate fee, BSO Annual Meeting 2027 · Late booking 240.0 GBP
    - inserted: Prices · Allied Professional Non-Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 260.0 GBP
    - inserted: Prices · Allied Professional Non-Member Delegate fee, BSO Annual Meeting 2027 · Late booking 280.0 GBP
    - inserted: Prices · Associate (SAS) Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Associate (SAS) Member Delegate fee, BSO Annual Meeting 2027 · Late booking 240.0 GBP
    - inserted: Prices · Associate (SAS) Non-Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 260.0 GBP
    - inserted: Prices · Associate (SAS) Non-Member Delegate fee, BSO Annual Meeting 2027 · Late booking 280.0 GBP
    - inserted: Prices · Consultant Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Consultant Member Delegate fee, BSO Annual Meeting 2027 · Late booking 240.0 GBP
    - inserted: Prices · Consultant Non-Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 260.0 GBP
    - inserted: Prices · Consultant Non-Member Delegate fee, BSO Annual Meeting 2027 · Late booking 280.0 GBP
    - inserted: Prices · Honorary Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Honorary Member Delegate fee, BSO Annual Meeting 2027 · Late booking 240.0 GBP
    - inserted: Prices · International Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · International Member Delegate fee, BSO Annual Meeting 2027 · Late booking 240.0 GBP
    - inserted: Prices · Maternity/Paternity Grade Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 150.0 GBP
    - inserted: Prices · Maternity/Paternity Grade Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 170.0 GBP
    - inserted: Prices · Retired Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Retired Member Delegate fee, BSO Annual Meeting 2027 · Late booking 240.0 GBP
    - inserted: Prices · Retired Non-Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 260.0 GBP
    - inserted: Prices · Retired Non-Member Delegate fee, BSO Annual Meeting 2027 · Late booking 280.0 GBP
    - inserted: Prices · SFO (Foundation Doctors only) Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 150.0 GBP
    - inserted: Prices · SFO (Foundation Doctors only) Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 170.0 GBP
    - inserted: Prices · SFO (Foundation Doctors only) Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · SFO (Foundation Doctors only) Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 210.0 GBP
    - inserted: Prices · SFO (Medical Students only) Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 20.0 GBP
    - inserted: Prices · SFO (Medical Students only) Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 20.0 GBP
    - inserted: Prices · SFO (Medical Students only) Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 40.0 GBP
    - inserted: Prices · SFO (Medical Students only) Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 40.0 GBP
    - inserted: Prices · ST1-3 Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 150.0 GBP
    - inserted: Prices · ST1-3 Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 170.0 GBP
    - inserted: Prices · ST1-3 Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · ST1-3 Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 210.0 GBP
    - inserted: Prices · ST4-6 Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 150.0 GBP
    - inserted: Prices · ST4-6 Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 170.0 GBP
    - inserted: Prices · ST4-6 Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · ST4-6 Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 210.0 GBP
    - inserted: Prices · ST7-8 Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 150.0 GBP
    - inserted: Prices · ST7-8 Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 170.0 GBP
    - inserted: Prices · ST7-8 Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · ST7-8 Non-Member Delegate fee, BSO Juniors Day & Annual Meeting 2027 · Late booking 210.0 GBP
    - inserted: Prices · Young Consultant Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Young Consultant Member Delegate fee, BSO Annual Meeting 2027 · Late booking 240.0 GBP
    - inserted: Prices · Young Consultant Non-Member Delegate fee, BSO Annual Meeting 2027 · Advance booking 260.0 GBP
    - inserted: Prices · Young Consultant Non-Member Delegate fee, BSO Annual Meeting 2027 · Late booking 280.0 GBP
- #4366 Head & Neck Spring Meeting 2027 - Update on the Management of Thyroid Cancer
  - tiers 30 -> 36
    - deleted: Registration · Member - Allied Professional · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Allied Professional · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Associate SAS · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Associate SAS · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Consultant · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Consultant · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Honorary · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Honorary · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - International · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - International · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - International Hinari · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - International Hinari · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Life · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Life · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Maternity/Paternity · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Maternity/Paternity · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Retired · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - Retired · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - SFO · Advance booking 79.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - SFO · Late booking 99.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - ST1-3 · Advance booking 79.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - ST1-3 · Late booking 99.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - ST4-6 · Advance booking 79.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - ST4-6 · Late booking 99.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - ST7-8 · Advance booking 79.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - ST7-8 · Late booking 99.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - YCOHNS · Advance booking 119.0 GBP [replaced_by_contract]
    - deleted: Registration · Member - YCOHNS · Late booking 139.0 GBP [replaced_by_contract]
    - deleted: Registration · Non-Member - All Grades · Advance booking 159.0 GBP [replaced_by_contract]
    - deleted: Registration · Non-Member - All Grades · Late booking 179.0 GBP [replaced_by_contract]
    - inserted: Prices · Non-Trainee Grades (Consultant, Associate SAS, YCOHNS, Allied Professionals, Retired) · Early Bird 119.0 GBP
    - inserted: Prices · Non-Trainee Grades (Consultant, Associate SAS, YCOHNS, Allied Professionals, Retired) · Standard 139.0 GBP
    - inserted: Prices · Trainee Grades (SFO, ST1-3, ST4-6, ST7-8) · Early Bird 79.0 GBP
    - inserted: Prices · Trainee Grades (SFO, ST1-3, ST4-6, ST7-8) · Standard 99.0 GBP
    - inserted: Prices · All Non-Members · Early Bird 159.0 GBP
    - inserted: Prices · All Non-Members · Standard 179.0 GBP
    - inserted: Prices · Member - Allied Professional (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - Allied Professional (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Member - Associate SAS (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - Associate SAS (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Member - Consultant (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - Consultant (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Member - Honorary (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - Honorary (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Member - International (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - International (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Member - International Hinari (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - International Hinari (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Member - Life (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - Life (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Member - Maternity/Paternity (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - Maternity/Paternity (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Member - Retired (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - Retired (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Member - SFO (Head & Neck Spring Meeting 2027) · Advance booking 79.0 GBP
    - inserted: Prices · Member - SFO (Head & Neck Spring Meeting 2027) · Late booking 99.0 GBP
    - inserted: Prices · Member - ST1-3 (Head & Neck Spring Meeting 2027) · Advance booking 79.0 GBP
    - inserted: Prices · Member - ST1-3 (Head & Neck Spring Meeting 2027) · Late booking 99.0 GBP
    - inserted: Prices · Member - ST4-6 (Head & Neck Spring Meeting 2027) · Advance booking 79.0 GBP
    - inserted: Prices · Member - ST4-6 (Head & Neck Spring Meeting 2027) · Late booking 99.0 GBP
    - inserted: Prices · Member - ST7-8 (Head & Neck Spring Meeting 2027) · Advance booking 79.0 GBP
    - inserted: Prices · Member - ST7-8 (Head & Neck Spring Meeting 2027) · Late booking 99.0 GBP
    - inserted: Prices · Member - YCOHNS (Head & Neck Spring Meeting 2027) · Advance booking 119.0 GBP
    - inserted: Prices · Member - YCOHNS (Head & Neck Spring Meeting 2027) · Late booking 139.0 GBP
    - inserted: Prices · Non-Member - All Grades (Head & Neck Spring Meeting 2027) · Advance booking 159.0 GBP
    - inserted: Prices · Non-Member - All Grades (Head & Neck Spring Meeting 2027) · Late booking 179.0 GBP
- #4368 BRS British Rhinological Society Juniors Day & Annual Meeting 2027
  - tiers 46 -> 46
    - deleted: Registration · Allied Professional Member fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · Allied Professional Member fee · Late booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Allied Professional Non-Member fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Allied Professional Non-Member fee · Late booking 250.0 GBP [replaced_by_contract]
    - deleted: Registration · Associate (SAS) Member fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · Associate (SAS) Member fee · Late booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Associate (SAS) Non-Member fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Associate (SAS) Non-Member fee · Late booking 250.0 GBP [replaced_by_contract]
    - deleted: Registration · Consultant Member fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · Consultant Member fee · Late booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Consultant Non-Member fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Consultant Non-Member fee · Late booking 250.0 GBP [replaced_by_contract]
    - deleted: Registration · Honorary Member fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · Honorary Member fee · Late booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · International Member fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · International Member fee · Late booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Life Member fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · Life Member fee · Late booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Retired Member fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · Retired Member fee · Late booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Retired Non-Member fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Retired Non-Member fee · Late booking 250.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Foundation Doctors Only) Member Trainee fee · Advance booking 90.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Foundation Doctors Only) Member Trainee fee · Late booking 120.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Foundation Doctors Only) Non-Member Trainee fee · Advance booking 120.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Foundation Doctors Only) Non-Member Trainee fee · Late booking 150.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Medical Students Only) Member Trainee fee · Advance booking 50.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Medical Students Only) Member Trainee fee · Late booking 50.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Medical Students Only) Non-Member Trainee fee · Advance booking 70.0 GBP [replaced_by_contract]
    - deleted: Registration · SFO (Medical Students Only) Non-Member Trainee fee · Late booking 70.0 GBP [replaced_by_contract]
    - deleted: Registration · ST1-3 Member Trainee fee · Advance booking 90.0 GBP [replaced_by_contract]
    - deleted: Registration · ST1-3 Member Trainee fee · Late booking 120.0 GBP [replaced_by_contract]
    - deleted: Registration · ST1-3 Non-Member Trainee fee · Advance booking 120.0 GBP [replaced_by_contract]
    - deleted: Registration · ST1-3 Non-Member Trainee fee · Late booking 150.0 GBP [replaced_by_contract]
    - deleted: Registration · ST4-6 Member Trainee fee · Advance booking 90.0 GBP [replaced_by_contract]
    - deleted: Registration · ST4-6 Member Trainee fee · Late booking 120.0 GBP [replaced_by_contract]
    - deleted: Registration · ST4-6 Non-Member Trainee fee · Advance booking 120.0 GBP [replaced_by_contract]
    - deleted: Registration · ST4-6 Non-Member Trainee fee · Late booking 150.0 GBP [replaced_by_contract]
    - deleted: Registration · ST7-8 Member Trainee fee · Advance booking 90.0 GBP [replaced_by_contract]
    - deleted: Registration · ST7-8 Member Trainee fee · Late booking 120.0 GBP [replaced_by_contract]
    - deleted: Registration · ST7-8 Non-Member Trainee fee · Advance booking 120.0 GBP [replaced_by_contract]
    - deleted: Registration · ST7-8 Non-Member Trainee fee · Late booking 150.0 GBP [replaced_by_contract]
    - deleted: Registration · Young Consultant Member fee · Advance booking 190.0 GBP [replaced_by_contract]
    - deleted: Registration · Young Consultant Member fee · Late booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Young Consultant Non-Member fee · Advance booking 220.0 GBP [replaced_by_contract]
    - deleted: Registration · Young Consultant Non-Member fee · Late booking 250.0 GBP [replaced_by_contract]
    - inserted: Prices · Allied Professional Member fee for Annual meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · Allied Professional Member fee for Annual meeting 2027 · Late booking 220.0 GBP
    - inserted: Prices · Allied Professional Non-Member fee for Annual meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Allied Professional Non-Member fee for Annual meeting 2027 · Late booking 250.0 GBP
    - inserted: Prices · Associate (SAS) Member fee for Annual meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · Associate (SAS) Member fee for Annual meeting 2027 · Late booking 220.0 GBP
    - inserted: Prices · Associate (SAS) Non-Member fee for Annual meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Associate (SAS) Non-Member fee for Annual meeting 2027 · Late booking 250.0 GBP
    - inserted: Prices · Consultant Member fee for Annual meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · Consultant Member fee for Annual meeting 2027 · Late booking 220.0 GBP
    - inserted: Prices · Consultant Non-Member fee for Annual meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Consultant Non-Member fee for Annual meeting 2027 · Late booking 250.0 GBP
    - inserted: Prices · Honorary Member fee for Annual meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · Honorary Member fee for Annual meeting 2027 · Late booking 220.0 GBP
    - inserted: Prices · International Member fee for Annual meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · International Member fee for Annual meeting 2027 · Late booking 220.0 GBP
    - inserted: Prices · Life Member fee for Annual meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · Life Member fee for Annual meeting 2027 · Late booking 220.0 GBP
    - inserted: Prices · Retired Member fee for Annual meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · Retired Member fee for Annual meeting 2027 · Late booking 220.0 GBP
    - inserted: Prices · Retired Non-Member fee for Annual meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Retired Non-Member fee for Annual meeting 2027 · Late booking 250.0 GBP
    - inserted: Prices · SFO (Foundation Doctors Only) Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 90.0 GBP
    - inserted: Prices · SFO (Foundation Doctors Only) Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 120.0 GBP
    - inserted: Prices · SFO (Foundation Doctors Only) Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 120.0 GBP
    - inserted: Prices · SFO (Foundation Doctors Only) Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 150.0 GBP
    - inserted: Prices · SFO (Medical Students Only) Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 50.0 GBP
    - inserted: Prices · SFO (Medical Students Only) Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 50.0 GBP
    - inserted: Prices · SFO (Medical Students Only) Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 70.0 GBP
    - inserted: Prices · SFO (Medical Students Only) Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 70.0 GBP
    - inserted: Prices · ST1-3 Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 90.0 GBP
    - inserted: Prices · ST1-3 Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 120.0 GBP
    - inserted: Prices · ST1-3 Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 120.0 GBP
    - inserted: Prices · ST1-3 Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 150.0 GBP
    - inserted: Prices · ST4-6 Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 90.0 GBP
    - inserted: Prices · ST4-6 Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 120.0 GBP
    - inserted: Prices · ST4-6 Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 120.0 GBP
    - inserted: Prices · ST4-6 Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 150.0 GBP
    - inserted: Prices · ST7-8 Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 90.0 GBP
    - inserted: Prices · ST7-8 Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 120.0 GBP
    - inserted: Prices · ST7-8 Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Advance booking 120.0 GBP
    - inserted: Prices · ST7-8 Non-Member Trainee fee for Juniors Day and Annual meeting 2027 · Late booking 150.0 GBP
    - inserted: Prices · Young Consultant Member fee for Annual meeting 2027 · Advance booking 190.0 GBP
    - inserted: Prices · Young Consultant Member fee for Annual meeting 2027 · Late booking 220.0 GBP
    - inserted: Prices · Young Consultant Non-Member fee for Annual meeting 2027 · Advance booking 220.0 GBP
    - inserted: Prices · Young Consultant Non-Member fee for Annual meeting 2027 · Late booking 250.0 GBP

Stored values kept unconfirmed (nothing removed):
- #4363 pricing_tiers: stored_tiers_kept_unconfirmed (empty_kept_set, map_grid_refused)
- #4365 abstract_deadline: stored_value_kept_unconfirmed

## Source 172 British Hip Society Meetings

Status `success`.
Reason codes: url_other_edition 2


