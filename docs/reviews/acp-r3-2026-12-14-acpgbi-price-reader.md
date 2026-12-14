# ACP-R3 — final blind review of the ACPGBI price reader (ddfee48 + 5b3b83e + fece4eb) — 2026-12-14

Verdict: **FAIL** (opus, blind, read-only; HEAD 343538a unchanged; targeted 99 passed, full suite 8031 passed).
Retry rule 5 (two consecutive failed fix waves: R2 FAIL → FX2 → R3 FAIL) → STOP; no FX3, no ACPGBI re-read. FX2 stays live
(nothing it stores is wrong that the pre-fix code did not also store; its over-refusals store nothing).

## Findings
- **HIGH-1 vocabulary bypass** (remediator/label_shift.py:56-77): the #2880 shape written with synonyms still stores
  drifted pairs, byte-identical to the pre-fix code — "£270 single day £470 both days" → ('single day', 470);
  "for a single day", "for day one", "for the weekend", "Monday only", "daily rate" likewise; also via `_text_pricing_sweep`.
  Suggested direction: a wording-independent check (the same phrase appears right after two or more prices and is not
  used by the previous label as a scheme) instead of a vocabulary list.
- **MEDIUM-1 over-refusal** (label_shift.py:154-163, 190-206; explorer fetches are whitespace-collapsed at explorer.py:637,
  1031, 1722 so the line-form exemption never applies): ordinary label-before pages now yield nothing
  ("Consultant £300 Trainee £200 Virtual ticket £100", "Members £300 Non-member rate £400 Student rate £150", …).
  Over 70 repo fixtures with amounts: pages with any text/table result 44 → 28 (ACEP fw8 member/non-member fees lost to a
  cancellation sentence; RCSEng course "Full price £899 / Member £809.10" lost to a course card). Some refusals are right
  (BHS "Day 1", RCSEng "per course Members"); several pages now fall back to a markup table (better).
- **MEDIUM-2 (pre-existing)** price-before-category pages ("£270 Consultant Buy £210 Fellow Buy …") mislabel every amount.
- **LOW-1** explorer.py:955-975 — a refused document still runs the plain-number fallback → 2-of-5 subset.
- **LOW-2** flat reader on newline text not covered (no production caller passes newline text).

## R1/R2 closure
R1 bypass: closed · R1 unguarded callers: closed · R1 over-blocking: partly (MEDIUM-1) · R2 "Day Student £500": closed ·
R2 vocabulary gaps: NOT closed (HIGH-1) · R2 subset lock-in: mostly closed (LOW-1).
Probe inputs/outputs: session scratchpad acp_r3/ (cases1–5, fixtures old vs new) — not kept in the repo.
