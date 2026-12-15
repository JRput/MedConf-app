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
