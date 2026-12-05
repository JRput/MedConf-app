# Adversarial reviews — Resus display (TICKET_RESUS_DISPLAY, 2026-12-05)

Independence: fresh Claude agents (opus), intra-vendor; cross-vendor (Astra) not used.

## V1 — blind review of `fdfc0ea` → FAIL (RERUN + PUSH BLOCK)
- CRITICAL C1: `llm_agent._merge_shell_and_detail` dropped `schedule_type`, `country`, `_centres`, `_centres_complete`, `_specialty_authoritative`, `_location_authoritative`, `_invitation_only`, `_sessions_confirmed_empty`; the new tests bypassed the merge, so the root-cause fix was dead in production.
- HIGH H1: the shared classifier change (body cut + life-support rule) flipped 17 of 48 RCSEng course specialties on real page bodies; ECMO/shock moved ICM → EM.
- MEDIUM M1 failed availability fetch wrote schedule_type NULL; M2 trust/homonym session fills not on the nightly insert path (13 of 34 would revert). LOW L1 single junk city → "2 locations"; L2 stale summary when sessions run out.
- Solid: course_centres privacy (town/region/country only, service-only, website never reads it), region SQL + escaping, facet counts once, website wording/tap targets.

## FV1 `0a56ccf` → V1 re-check PASS (RERUN + PUSH APPROVE)
Live end-to-end harness (real resus.org.uk pages → real extractor → real merge → real scrape_source, writes captured): ILS 119 centres, ePILS 90, ALS Modular none_published, OH-ALS 9 locations; default classifier 0/1,911 stored rows and 0/48 live RCSEng pages differ from `c491baf`; only `resus.py` passes `v2=True`. Notes N1–N4 LOW (explicit-empty deletes stored sessions — Resus only; ALS Modular hybrid → in person to confirm; unmapped centre towns; L1 undercounts one-off cities).

## Foreman miss → D4 `0791a6c`
The contract kept the anon functions unchanged, but the ticket (line 28) requires the field to go through `event_preview()` / `home_preview()`; signed-out ILS still showed "Date TBC". Migration `20261205000005` adds `schedule_type`, `location_count`, `location_sample` (sessions only) to both previews; dry run passed; applied; checks 12/12.

## Proof-check of `b90242a` + `0791a6c` → PASS (0 CRITICAL, 0 HIGH)
- MEDIUM (backlog): Torrington (CT, WY) and Buckley (WA) are also US towns; a spelled-out US state in the address or a stored US `prior_country` still resolves them to the UK (pre-existing mechanism — Manchester/New Hampshire does the same). Live exposure 0 rows outside `course_centres`. Fix: evidence-homonym list or a US-state / prior-country veto.
- LOW (backlog): home rows cast without validation (`preview.ts:102-106`); `location_count` accepts floats/huge values and sample strings are uncapped; BLSi/Anaphylaxis teaser renders an empty notice `<li>`; teaser has no "Find a centre" button (preview carries no URL — accepted deviation, signed-in page has it); Isle of Man centres stored with country United Kingdom (service-only table).
- Solid: live function bodies == migration; rollback restores previous text exactly; grants unchanged (anon EXECUTE only on the three preview functions); no read of `course_centres`; local-centre previews carry no town.
