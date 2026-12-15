# Pricing sign-off review, 2026-12-15

Sheets made with `tools/pricing_signoff.py --source N --limit 40` on the live sites (read-only; nothing saved).

| Source | Events | same | new | changed | gone | incomplete | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 17 ESMO | 40 | 0 | 0 | 0 | 0 | 40 | Map reads nothing: fee tables sit in the page's script data and only appear after JavaScript runs; the step fetches fee pages without JavaScript. Stored prices kept everywhere. |
| 86 EURETINA | 6 | 0 | 3 | 0 | 0 | 5 | SFM 2027 read 3 real ticket prices (EUR 80 / 40 / 650) where nothing is stored. Two fee pages redirect to the old EIS 2023 page and were correctly refused. |
| 21 ESGO | 1 | 0 | 48 | 0 | 41 | 0 | New/gone is a label change, not a price change. New way splits member and non-member tables; stored set merged them (e.g. stored "Student" EUR 225 is the non-member rate). Gone rows not read on purpose: press, exhibition badge, congress-partner and add-on fees (ignore list). |
| 30 RCPE | 25 | 0 | 73 | 0 | 73 | 7 | Every new/gone pair has the same price; the new label only adds the prefix "Registration fees · ". Effectively 73 same. |
| 41 FICM | 5 | 0 | 0 | 0 | 0 | 5 | Prices are text lines, not tables: nothing read yet (known from research). |
| 26 RCPath | 40 | 3 | 0 | 0 | 0 | 37 | "Registration Fees" section not found on 37 pages (known from research). 3 matched. |

No price was read wrongly: there is no 'changed' row, and every 'new' price checked is a real ticket.

## Re-run after main 0ad452c, 919196b, 616ecd5 (19:10)

- RCPE (30): 73 same, 0 new, 0 changed, 0 gone, 7 incomplete (diploma ceremonies and two "Modern Medicine" pages with no Fees section). Clean.
- ESMO (17): 40 events, 8 read complete, 32 incomplete (no fee table on most smaller meetings). Raw verdicts 0 same / 164 new / 0 changed / 153 gone, but this is label order only ("ESMO Member · Early registration" vs stored "Early registration · ESMO Member"): per event the price sets are identical for 883, 884, 887, 890, 891, 893. Sarcoma 2027 (889): stored set is garbled (e.g. "registration fee - Early" EUR 50); the new 27 prices match the live table. Antibody-drug conjugates (1138): incomplete, kept.
- ESMO Summit Africa 2027 (886): WRONG. The rand table has two cells in the first column (deadline + date) and one price column shared by Nurses / Radiographers / Students, so columns shift. The new way read only 4 prices (ZAR 1,050 / 1,050 / 1,450 / 950, the last column) labelled by deadline. Live values: Members R 2200 / 2500 / 2650 / 1750, In training R 2000 / 2200 / 2500 / 1250, Non-members R 2650 / 2850 / 3000 / 1750, Nurses / Radiographers / Students R 1050 / 1050 / 1450 / 950. ESMO stays compare-only.

## Correction, ESGO (19:20)

The stored ESGO set is 59 prices and already holds BOTH the member and the non-member rates; only the label lacks "member" / "non-member", so the same label appears twice (e.g. "Student · Early-bird rate" EUR 125 and EUR 225). The sign-off tool matches by label and keeps one price per label, so it showed 41 stored rows and suggested the member rates were missing. They are not. Switching ESGO on changes: labels gain "ESGO members" / "non-members"; 11 rows drop: press 3, exhibition visitor badge 3, add-on fees 5 (congress partner and industry-other stay). Tool fix needed: compare by (label, price) or keep duplicate labels.

## Re-run on main f55a8a5 (19:25) and switch-on

- RCPE 30: 73 same, 7 incomplete. EURETINA 86: 3 new (SFM 2027), 5 incomplete. ESGO 21: 48 new / 59 gone = same 48 prices relabelled "ESGO members" / "Non-members", 11 non-ticket rows dropped (owner wants these dropped).
- ESMO 17: 90 same, 122 new, 115 gone, 29 incomplete. Summit Africa: all 16 ZAR prices in the right columns. Wrong: GU Asia "HKD 2, 230.00" (typo on ESMO's page) read as HKD 2.00 (twice); ADC course (1138) reads the travel reimbursement table (EUR 70 / 150) as tickets after the event-page fallback.
- Owner switched on 86, 21, 30 at 19:35 (PRICING_MAP_SOURCES=86,21,30). ESMO, FICM, RCPath stay compare-only.

## ESMO re-run on main eeed4f2 (19:50)

40 events: 123 same, 87 new, 0 changed, 52 gone, 30 incomplete. 11 events read, all checked against the live pages:
- Same prices: Immuno-Oncology, Targeted Therapies, Novel Therapies, Breast, Lung (Lung: 9 labels differ only in "ESMO/ IASLC" vs "ESMO / IASLC").
- GU Asia: Member in Training now HKD 2,230 / 2,500 (stored had one garbled row). Other 15 same.
- Summit Africa, HIV course Cape Town, Breast Preceptorship Cape Town: 16 ZAR prices each, all columns right (the two courses carry the Summit's fee table on their own pages). Nothing stored before.
- Sarcoma: 27 prices exactly as ESMO's table; replaces 42 stored rows with wrong categories and two prices not on the page (EUR 50, 300).
- ADC course: travel reimbursement no longer read; incomplete, stored kept.
No wrong price and no wrong category found.
