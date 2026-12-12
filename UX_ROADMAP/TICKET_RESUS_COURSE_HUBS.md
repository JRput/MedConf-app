# Ticket — Resuscitation Council UK listings + course-hub sources (saved 2026-12-05)

Status: **QUEUED — run after Brief C finishes** (owner, 2026-12-05). Found in a live review on 2026-12-05.

Paste into Claude Code:
```
Read UX_ROADMAP/TICKET_RESUS_COURSE_HUBS.md and run it as an HQ mission. The owner has approved it.
```

## Ticket (owner-approved)
Resuscitation Council UK (source 29) is listed wrongly on the live site. Merge to main only after review and a green gate run.

1. Frozen dates → courses wrongly archived. `resus.py` shells carry only title+url, so the listing hash never changes and course pages are never re-detailed; each course's start_date stays at the session that was "next" when first read, and `archive_expired_conferences` archives the whole course when that date passes. 7 of 22 courses are archived despite many future sessions (ALS 2-day, ALS Recertification, ALS Recertification Short, OH-ALS 2-day, NLS, EPALS, e-ALS). Evidence: run 249 log "Source 29: found 22, inserted 0, updated 7, skipped (unchanged) 15"; /conferences/1537, 1538, 1539, 1544, 1550, 1553 → "Event not found".
   Fix so it stays correct every night, not just today:
   a) Course-hub sources (one page per course with a session table) must open every course page every night, or check each page's session table nightly and fully re-read any page that changed; never rely on the hub list hash alone.
   b) Each run syncs the session list with the website: add new sessions, drop past ones, update full/cancelled; the course's start_date = next upcoming session.
   c) Archive a course only when its LAST session has passed; a re-read that finds future sessions un-archives it.
   d) Repair the 7 archived courses and their sessions now.
2. ILS, PILS, e-ILS and the ILS/PILS/NLS recertification pages: the session table is not parsed (different layout) → no sessions, "Date TBC", and the location normaliser then marks them online (e.g. ILS 1542 shows "Date TBC · Online" while resus.org.uk lists ~24 pages of face-to-face sessions). Fix the parser for every table layout on resus.org.uk/training-courses. FEEL (1541) shows "online" with Poole — check.
3. £31.57 tiers on OH-NLS (1552), ALS Modular (1536), NLS Recertification (1551) are RCUK's per-candidate charge to centres (tier labels "Course fees are set locally… charges centres"), not a candidate fee; `resus.py` already refuses this figure, so another path (remediator / tier-less refresh hook) wrote them. Find it, block that wording everywhere, delete those tiers.
4. Safety nets: `coverage_report.py` tracks session counts per course-hub source (sudden drop → red); a check that flags any live course whose next date is already in the past; a one-off comparison of our session counts with each Resus course page's own page count (5 rows per page), reported on the board.
5. Audit every other source whose shells carry no dates (course hubs — e.g. RCSEng courses 5, ALSG 24, BCS 155 and any others) for the same frozen-date/archive bug and apply the same fix.

Acceptance: all 22 Resus courses live with correct next-session dates and session lists matching resus.org.uk (allowing sessions added since the scrape); no £31.57 centre-charge tiers anywhere; ILS shows in-person sessions; the nightly run re-reads course pages (visible in the log); safety-net checks in place; per-source audit results on the board. Report back with the commit range and gate run id.
