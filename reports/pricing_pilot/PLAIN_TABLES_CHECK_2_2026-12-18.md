# Plain-tables price reader, second check (branch pricing-map/plain-tables, aa55177), 18 Dec 2026

Read-only, the same method as PLAIN_TABLES_CHECK_2026-12-18.md (010a656). For every live event of the same 50 sources, SCCM 52 skipped, I read the event page in a browser and ran the price reader twice, with the AI and picture readers switched off: once with the plain-table reading switched off (= main) and once as on the branch. Branch prices were run through the data contract (check_tiers). Nothing was written.

Events read: 849 on 50 sources (the same set as the first check).

## Result

| source | events changed, first check (010a656) | events changed, now (aa55177) | now |
|---|---|---|---|
| RCEM 7 | 20 | 20 | the same reads as before: all 20 equal the live page and today's stored prices. The contract keeps 19 and refuses 593 (fee_not_ticket_section; stored kept) |
| EAU 50 | 10 | 10 | the same reads as before: right amounts, 'Registration ·' prefix dropped. The contract keeps 9 and refuses 2200 (stored kept) |
| RSM 3 | 22 (wrong: non-member tab missed) | **0** | the page is refused because hidden tabs hold price tables, so the reads are the same as main |
| EADV 81 | 2 (unclear labels, all refused) | **0** | refused because one label got two prices, so the reads are the same as main |
| other 46 sources | 0 | 0 | no change |

No wrong rows. Every branch read that differs from main is the same as in the first check, row for row, and was checked against the live pages there.

Not covered: SCCM 52 (its booking site refuses automated access, and the first check stalled on it). The AI and picture readers were off, so this checks the plain-table reading only.
