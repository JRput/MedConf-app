"""Delete expired rows from the data contract's holding table (`data_quarantine`; Brief F3 "kept 30 days").

A copy is deleted only when it is past its own `expires_at` (set when the copy is made: 30 days, QUARANTINE_DAYS when set,
90 days for a `trial-` run - quarantine.retention_days). Copies still inside their retention - restored or not - are never
touched (fix wave 3 LOW f: the restored-30-days rule is gone, so the owner's trial review is never pre-empted). RD4: a held
change of the mass-change brake that still waits for the owner's decision is never deleted, whatever its expires_at
(quarantine.expired skips it; purge() checks again); after the decision it is kept 30 days. D4-BRK: an APPROVED cancellation
label (reason cancel_notice_held) is kept for as long as its row still shows the approved sentence - it is the owner's
approval the label brake reads; a failed read of those rows keeps them all.

DRY RUN by default: prints what would be deleted (counts by reason and source) and deletes nothing. --apply deletes. Goes
through quarantine.py (data_quarantine is not one of the protected conference tables; database.py is not involved).

Run from medconf-scraper/:
    ./.venv/bin/python tools/purge_quarantine.py              # dry run
    ./.venv/bin/python tools/purge_quarantine.py --apply
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import quarantine  # noqa: E402


CANCEL_FIELD = "cancel_notice"
CANCEL_HOLD_REASON = "cancel_notice_held"            # == database.CANCEL_HOLD_REASON (database.py is not imported here)
CANCEL_NOTICE_MAX = 300                              # == database.CANCEL_NOTICE_MAX


def _label_norm(text: Any) -> Optional[str]:
    """database.cancel_notice_norm: whitespace collapsed, cut at 300 characters, case-folded (None when empty)."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()[:CANCEL_NOTICE_MAX]
    return t.casefold() if t else None


def _approved_label(r: Dict[str, Any]) -> bool:
    return (r.get("table_name") == "conferences" and r.get("field") == CANCEL_FIELD
            and r.get("reason_code") == CANCEL_HOLD_REASON and r.get("decision") == "approved")


def keep_standing_approvals(client, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """D4-BRK fix wave 2 (NEW-1, Level 2): an APPROVED cancellation label (data_quarantine entry, reason cancel_notice_held,
    decision approved) is the owner's approval that the label brake reads (database.cancel_brake_plan): it never expires while
    its row still shows the approved sentence - otherwise the next trip after day 30 would take the genuine labels down again.
    Returns `rows` without those entries. A failed read of the rows keeps every approved label entry (fail safe)."""
    labels = [r for r in rows if _approved_label(r)]
    if not labels:
        return rows
    ids = sorted({r.get("conference_id") for r in labels if r.get("conference_id") is not None}, key=str)
    shows: Dict[str, Optional[str]] = {}
    try:
        for k in range(0, len(ids), 200):
            for c in (client.table("conferences").select("id,cancel_notice").in_("id", ids[k:k + 200]).execute().data or []):
                shows[str(c.get("id"))] = _label_norm(c.get("cancel_notice"))
    except Exception as e:  # noqa: BLE001
        print(f"  approved cancellation labels kept (rows unreadable: {type(e).__name__})")
        drop = {id(r) for r in labels}
        return [r for r in rows if id(r) not in drop]
    drop = set()
    for r in labels:
        nv = r.get("new_value") if isinstance(r.get("new_value"), dict) else {}
        s = _label_norm(nv.get("written", nv.get("proposed")))
        if s and shows.get(str(r.get("conference_id"))) == s:
            drop.add(id(r))
    return [r for r in rows if id(r) not in drop]


def purge(client, apply: bool = False, now=None) -> Dict[str, Any]:
    """{'apply', 'selected', 'deleted', 'by_reason', 'by_source'}. With apply False nothing is written. An approved
    cancellation label whose row still shows its sentence is never selected (keep_standing_approvals)."""
    rows = keep_standing_approvals(client, [r for r in quarantine.expired(client, now=now) if not quarantine.held_open(r)])
    out = {"apply": apply, "selected": len(rows), "deleted": 0,
           "by_reason": dict(Counter(r.get("reason_code") for r in rows)),
           "by_source": dict(Counter(r.get("source_id") for r in rows))}
    if apply and rows:
        out["deleted"] = quarantine.delete_ids(client, [r["id"] for r in rows])
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="delete; default is a dry run")
    args = ap.parse_args(argv)
    import database as db            # lazy: importing it opens the Supabase client
    quarantine.require(db.supabase)
    res = purge(db.supabase, apply=args.apply)
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {res['selected']} expired quarantine copy(ies) selected")
    for k in ("by_reason", "by_source"):
        for name, n in sorted(res[k].items(), key=lambda kv: -kv[1]):
            print(f"  {k[3:]} {name}: {n}")
    print(f"deleted: {res['deleted']}" + ("" if args.apply else "  (dry run, nothing deleted)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
