"""Nightly CODE-ONLY safety net for published descriptions (TICKET_DESCRIPTIONS owner update 3, ticket E4).

No AI and no page fetch. Every live (non-archived) row with a non-empty description is checked with
description_quality.describes_event, the SAME positive check the description writer (description_backup.write_with_backup) and the
health page (coverage_report.py `description_failing_positive_check`) use. A text that fails is removed at once, with a backup:

  * trim   description_quality.trim_for_publish(text, row, prices) returns a text (a fee / society / postcode / off-topic sentence
           came out and the rest describes the event): that text is written through description_backup.write_with_backup,
           code 'rewritten' (the code the writer uses for every text it publishes, so the nightly scrape keeps its hands off it),
           reason 'trimmed:<tags>; not_description:<why the old text failed>';
  * blank  nothing publishable is left: the row is FLAGGED for a rewrite first (description_store.flag_for_rewrite, desc_outcome
           'flagged:not_description', desc_fingerprint NULL) and then blanked through write_with_backup (new_text None, code
           'empty', reason 'not_description:<reason>').

Why the blank is coded 'empty' and not 'blanked' (Level 2, 2026-12-06): 'blanked' / 'blanked_wrong_info' mean "NULL on purpose, never
refill" (remediator/detector.py, fixers/description.is_deliberately_blank). 'empty' is the code of a row with no description yet;
the detector reports it as a description gap, so tonight's remediator fill (remediator/fixers/description.py) picks it up through
round C. The flag is what makes the fill really take it: without it a row whose page fingerprint was already decided
('remembered') would be skipped. The flag is written BEFORE the blank: if the flag cannot be written the text is left (retried the
next night); if the blank then loses a compare-and-swap the flag is a harmless extra rewrite request.

Circuit breaker (Level 2): more than --max-changes (default 600, about a third of the live rows) failing rows means the check
itself is broken, not the data: nothing is written, exit 2, and the health count stays red.

Dry run by default; --apply is what the nightly workflow job (remediator-daily.yml `description-safety-net`) runs. It prints
`failing positive check before: N, after: M` and, when GITHUB_STEP_SUMMARY is set, appends the same to the job summary. The repo
is public: logs and the summary carry counts, reason codes and ids only, never description text (--examples N prints N
redacted, truncated excerpts for a local dry run).

  ./.venv/bin/python tools/description_safety_net.py            # dry run
  ./.venv/bin/python tools/description_safety_net.py --apply    # the nightly job
"""
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

RUN_PREFIX = "safety-net-"
BLANK_QUALITY = "empty"            # NULL that stays a description gap for the fill (NOT 'blanked': never refilled)
FLAG_REASON = "not_description"    # desc_outcome 'flagged:not_description'
MAX_CHANGES_DEFAULT = 600
PROTECTED = ("blanked_wrong_info",)


class Plan:
    """What to do with one failing row."""
    __slots__ = ("row", "verdict", "action", "new_text", "removed", "reason")

    def __init__(self, row, verdict, action, new_text=None, removed=(), reason=""):
        self.row, self.verdict, self.action = row, verdict, action
        self.new_text, self.removed, self.reason = new_text, list(removed), reason


# ---------------------------------------------------------------- the scan

def failing_rows(rows):
    """([(row, verdict)], errors): live rows whose non-empty description fails describes_event. A crash of the check on one row is
    counted in `errors` (a list of ids) and the row is NOT judged failing: the safety net never blanks on a checker bug."""
    import description_quality as Q
    out, errors = [], []
    for r in rows:
        text = r.get("description")
        if not isinstance(text, str) or not text.strip() or r.get("description_quality") in PROTECTED:
            continue
        try:
            v = Q.describes_event_gated(text, r)         # strict (data_contract) for a source the contract is ON for
        except Exception:  # noqa: BLE001
            errors.append(r.get("id"))
            continue
        if not v.ok:
            out.append((r, v))
    return out, errors


def plan_for(row, verdict, prices=None) -> Plan:
    """trim when trim_for_publish leaves a text that differs from the stored one and passes the check; else blank."""
    import description_quality as Q
    import description_store as store_mod
    old = row.get("description") or ""
    try:
        tr = Q.trim_for_publish(old, row, prices)
    except Exception:  # noqa: BLE001 - cannot trim: the text still fails the check, so it is blanked
        tr = None
    why = f"not_description:{verdict.reason}"
    if tr is not None and tr.text and not store_mod.same_text(tr.text, old):
        try:
            ok = Q.describes_event_gated(tr.text, row).ok
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            return Plan(row, verdict, "trim", tr.text, tr.removed, f"trimmed:{','.join(tr.removed) or '-'}; {why}")
    return Plan(row, verdict, "blank", None, (), why)


# ---------------------------------------------------------------- the run

def _summary(lines, path=None):
    path = path or os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    except OSError:
        pass


def load_live(client):
    """(rows, prices): every live row (with _society) and the tier prices per conference. Read only."""
    from rewrite_descriptions import load_world
    rows, prices, _soc = load_world(client)
    return rows, prices


def run(client, *, apply: bool, rows=None, prices=None, store=None, writer=None, run_id=None, max_changes=MAX_CHANGES_DEFAULT,
        reload=None, examples=0, out=print, summary_path=None) -> dict:
    """Scan, plan and (apply) write. Returns the result dict: before, after, trimmed, blanked, flagged, skipped, flag_failed,
    errors, reasons, ids, refused (circuit breaker). `reload()` -> rows again after the writes (default: load_live)."""
    if store is None:
        import description_store as store
    if writer is None:
        from description_backup import write_with_backup as writer
    if rows is None:
        rows, prices = load_live(client)
    prices = prices or {}
    run_id = run_id or f"{RUN_PREFIX}{datetime.now(timezone.utc).date().isoformat()}"
    fails, errors = failing_rows(rows)
    before = len(fails)
    reasons = Counter(v.reason for _, v in fails)
    res = {"live": len(rows), "scanned": sum(1 for r in rows if (r.get("description") or "").strip()), "before": before,
           "after": None, "trimmed": 0, "blanked": 0, "flagged": 0, "skipped": 0, "flag_failed": 0, "errors": len(errors),
           "would_trim": 0, "would_blank": 0, "reasons": dict(reasons), "ids": [r["id"] for r, _ in fails], "refused": False,
           "run_id": run_id, "apply": apply}
    if before > max_changes:
        res["refused"] = True
        out(f"REFUSED: {before} live descriptions fail the positive check (more than --max-changes {max_changes}); the check, not the data, "
            f"is the likely fault. Nothing was written.")
        _summary([f"description safety net: REFUSED, {before} failing (> {max_changes}); nothing written"], summary_path)
        return res
    plans = [plan_for(r, v, prices.get(r["id"])) for r, v in fails]
    res["would_trim"] = sum(1 for p in plans if p.action == "trim")
    res["would_blank"] = sum(1 for p in plans if p.action == "blank")
    for p in plans:
        r, cid, old = p.row, p.row["id"], p.row.get("description")
        if not apply:
            continue
        try:
            if p.action == "trim":
                if writer(client, cid, old_text=old, new_text=p.new_text, new_quality="rewritten", run_id=run_id,
                          reason=p.reason, row=r):
                    res["trimmed"] += 1
                else:
                    res["skipped"] += 1                 # compare-and-swap miss / protected row / refused
            else:
                if not store.flag_for_rewrite(client, cid, FLAG_REASON):
                    res["flag_failed"] += 1             # not blanked: the text stays and is retried tomorrow
                    continue
                res["flagged"] += 1
                if writer(client, cid, old_text=old, new_text=None, new_quality=BLANK_QUALITY, run_id=run_id, reason=p.reason, row=r):
                    res["blanked"] += 1
                else:
                    res["skipped"] += 1
        except Exception as e:  # noqa: BLE001 - one row never stops the net
            res["skipped"] += 1
            out(f"row {cid}: write failed ({type(e).__name__})")
    if apply:
        try:
            rows2 = reload() if reload else load_live(client)[0]
            res["after"] = len(failing_rows(rows2)[0])
        except Exception as e:  # noqa: BLE001
            out(f"re-scan after the writes failed ({type(e).__name__}); 'after' is not known")
    else:
        res["after"] = before - res["would_trim"] - res["would_blank"]          # projected: every failing row is handled
    mode = "" if apply else " (dry run: projected, nothing written)"
    out(f"live rows {res['live']}; descriptions scanned {res['scanned']}; checker errors {res['errors']}")
    out(f"failing positive check before: {before}, after: {res['after'] if res['after'] is not None else 'unknown'}{mode}")
    out("  by reason: " + (", ".join(f"{k} {v}" for k, v in reasons.most_common()) or "none"))
    if apply:
        out(f"  trimmed {res['trimmed']}, blanked {res['blanked']} (flagged for rewrite {res['flagged']}), "
            f"not written {res['skipped']}, flag failed {res['flag_failed']}  [run_id {run_id}]")
    else:
        out(f"  would trim {res['would_trim']}, would blank + queue {res['would_blank']}")
    if examples:
        from description_trial import redact
        for p in plans[:examples]:
            txt = redact((p.row.get("description") or "")[:120])
            out(f"  {p.row['id']} [{p.action}] {p.verdict.reason}: {txt!r}")
    ids = res["ids"]
    _summary([f"### Description safety net ({'apply' if apply else 'dry run'})", "",
              f"- live descriptions failing the positive check before: **{before}**, after: **{res['after']}**",
              f"- trimmed {res['trimmed']}, blanked and queued for rewrite {res['blanked']}, not written {res['skipped']}"
              if apply else f"- would trim {res['would_trim']}, would blank and queue {res['would_blank']}",
              "- reasons: " + (", ".join(f"{k} {v}" for k, v in reasons.most_common()) or "none"),
              "- ids: " + (", ".join(map(str, ids[:40])) + (" ..." if len(ids) > 40 else "") if ids else "none")], summary_path)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="write (default: dry run)")
    ap.add_argument("--max-changes", type=int, default=MAX_CHANGES_DEFAULT,
                    help="refuse to change anything when more rows than this fail (the check itself is then suspect)")
    ap.add_argument("--examples", type=int, default=0, help="print N redacted excerpts (local dry runs only; never in CI)")
    a = ap.parse_args(argv)
    from rewrite_descriptions import _client
    client = _client()
    res = run(client, apply=a.apply, max_changes=a.max_changes, examples=a.examples)
    if res["refused"]:
        return 2
    return 1 if a.apply and res["after"] else 0


if __name__ == "__main__":
    sys.exit(main())
