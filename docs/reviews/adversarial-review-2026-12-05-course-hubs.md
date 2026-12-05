# Adversarial Review — Resus + course-hub sources (b3f444b..4b4a3d9) (2026-12-05)
Independence: fresh-agent only — blind verifier + skeptic (opus, resus-V1), three passes with a reproduction harness against the real scraper path; cross-vendor unavailable.
Archetype: state mutator (nightly re-detail, session sync, un-archive, archival, tier delete) + parser (Resus layouts, RCEM pages) + any-archetype.

## 🔴 CRITICAL — none
## 🟠 HIGH (all fixed and re-verified)
- H1 a failed/challenged detail on a course hub rewrote the stored row with nulls + validator defaults every night → now only `last_seen` is bumped; a hub that keeps stored sessions gets non-destructive writes with dates from the stored future sessions (`399b833`).
- H2 RCEM source 6 'Available until 2027' would un-archive past webinars as live 2027 events → access dates never used as event dates (`399b833`).
- D1 source-6 recording pages would have become on-demand DUPLICATES of source-7 recordings (2590/4040/978) → outside source 7 a recording page never becomes on-demand; source 8's annual-conference path is untouched (`4b4a3d9`).
## 🟡 MEDIUM (fixed)
- M1 an empty mid-walk Resus page published a partial session list → walk incomplete, sessions omitted.
- M2 calendar export / JSON-LD showed a course as a year-long event → next session.
- N1 kept-sessions path flipped True flags to False → never (test fails on `399b833`).
## 🟢 LOW
- Fixed: tiers of dropped past sessions written course-wide (RCSEng).
- Owner note: the ticket's 'ILS shows in-person sessions' cannot be met literally — ILS/PILS-family pages are centre directories with no dates (in person, no dated sessions published).
## ✅ Solid (verified)
- Archival never archives a course with a future session; read errors archive nothing; pagination past 1000.
- Centre charge: root cause discovery money sweep; blocked in every tier path + database boundary; exactly 10 rows (source 29) to delete; 0/50 random genuine labels match; delete tool CAS.
- Non-hub sources keep mirroring sessions (ESMO test unchanged). Coverage nets cannot go red on night 1.
Proof-check: PASSED (0 CRITICAL / 0 HIGH open).
