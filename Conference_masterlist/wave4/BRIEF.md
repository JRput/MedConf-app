# Wave 4 build brief (delta over wave 3)

Read `Conference_masterlist/wave2c/BRIEF.md`, `wave2d/BRIEF.md` and `wave3/BRIEF.md`
IN FULL first (every rule applies). Then the owner brief `wave4/CLAUDE_CODE_PROMPT.md`.
This file only states what differs for wave 4.

## Differences
- **Today is 2026-12-02.** Only upcoming events.
- **Your batch** is the key `4 multi_event` in `wave4/plan.json` (ids 168–172).
  Deliverables: `Conference_masterlist/wave4/<slug>.json` + `medconf-scraper/extractors/<slug>.py`
  (+ a `test_<slug>.py` with a saved fixture under `medconf-scraper/test_fixtures/`). Harness:
  `PYTHONPATH=. ./.venv/bin/python ../Conference_masterlist/wave2c/harness.py <slug> <ClassName> ../Conference_masterlist/wave4/<slug>.json --details 5`
  then again with `--force-fallback`; shell counts must match.
- **Gate 0 comes first and is the foreman's:** terms/robots findings and the runner probe
  verdict for your domain are given to you in the ticket. If your domain is `blocked`,
  you do not build; if its terms forbid automated access / AI use, you do not build.
- **User agent:** the default fetcher only. Never set a custom User-Agent; the honest
  `MedConfBot` agent is authorised for EHA 165 only.
- **Robots:** never fetch a URL `robots_gate.allowed()` returns False for (fees stay absent
  if the registration host is disallowed — IMCAS/BSPED precedent).
- **Society codes:** `ADA`, `Diabetes UK`, `AAO-HNSF`, `ENT UK`, `BHS` (`AAO` is already the
  American Academy of Ophthalmology — do not reuse it). Specialty strings must map to
  `endocrinology-diabetes`, `ent-otolaryngology`, `msk-trauma-orthopaedics`.
- **Provenance / discovery / money / verified_empty / degree:** unchanged from wave 3.
  Try `pricing_tables.py` before any bespoke fee parser.
- **Relevance:** ENT UK "Third Party" events need a clinician-relevance gate; ADA public
  community events (Tour de Cure, Step Out) are out.
- Never spawn subagents. Never run git. Never touch files outside your write set.
  Never run `test_api.py`.

## Final message (5–10 lines per source)
status · shell count (normal / forced-fallback) · field coverage counts · 3 spot-checked
URLs · concerns (coverage checklist items verified, anything unproven, shared-file asks).
