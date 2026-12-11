"""The owner's queue of changes held by the mass-change brake (RD4, owner rule R8 2026-12-11).

A run that would change the same field on more than 10 % of a source's live events (minimum 5 rows) does not apply those
changes: database.py records them in data_quarantine as HELD entries (held_at set) and the run report lists
"BRAKE source N <field>: K change(s) held (live L, limit T)". They apply only after the owner approves them, by source and
field, with this tool:

    ./.venv/bin/python tools/held_changes.py list [--run-id ID] [--source N]
    ./.venv/bin/python tools/held_changes.py approve --source N --field F [--run-id ID] [--apply]
    ./.venv/bin/python tools/held_changes.py reject  --source N --field F [--run-id ID] [--apply]

approve / reject are DRY RUNS unless --apply. approve writes each held value through database.apply_held_change: compare-and-swap
against the stored value the change was held over (a row changed since is skipped and stays open), the value it replaces is
copied to data_quarantine first (restorable with restore_quarantine.py), and the brake is bypassed (an owner approval). Then the
entry is marked decided ('approved'). reject only marks the entries decided ('rejected'): the stored values stay, and the same
change is not proposed into the site again while the rejected entry is kept. Companions held with their parent (region /
country with city / venue_name, the location summaries with course_sessions) are approved / rejected with it.

`list` prints values on YOUR terminal only - never run it inside a GitHub Actions job (the repo and its logs are public).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import quarantine  # noqa: E402

SET_FIELDS = ("pricing_tiers", "course_sessions")


def _short(v: Any, n: int = 70) -> str:
    if v is None:
        return "NULL"
    t = v if isinstance(v, str) else json.dumps(v, default=str, ensure_ascii=False)
    t = " ".join(t.split())
    return t if len(t) <= n else t[: n - 1] + "…"


def _nv(r: Dict[str, Any]) -> Dict[str, Any]:
    return r.get("new_value") if isinstance(r.get("new_value"), dict) else {}


def describe(r: Dict[str, Any]) -> str:
    """One line: conference id, old -> new, reason."""
    nv = _nv(r)
    if r.get("table_name") in SET_FIELDS:
        old = r.get("old_value") if isinstance(r.get("old_value"), list) else []
        new = nv.get("proposed") if isinstance(nv.get("proposed"), list) else []
        what = "tier(s)" if r.get("table_name") == "pricing_tiers" else "session(s)"
        change = f"{len(old)} {what} -> {len(new)} {what}" + (" (added beside the stored ones)" if nv.get("keep_old") else "")
        if nv.get("tiers"):
            change += f" + {len(nv['tiers'])} tier write(s) of the same course"
    else:
        change = f"{_short(r.get('old_value'))} -> {_short(nv.get('written', nv.get('proposed')))}"
    tied = f" (held with {nv['tied_to']})" if nv.get("tied_to") else ""
    return (f"  #{r.get('id')} run={r.get('run_id')} conf={r.get('conference_id')} {r.get('field')}{tied}: {change} "
            f"[{r.get('reason_code')}]")


def select(client, *, source: Optional[int] = None, field: Optional[str] = None, run_id: Optional[str] = None,
           decided: bool = False) -> List[Dict[str, Any]]:
    """Held entries of a source (and field: the field itself plus the companions held with it), oldest first."""
    rows = quarantine.fetch_held(client, source_id=source, run_id=run_id)
    if decided:
        rows = [r for r in rows if r.get("decided_at")]
    if field:
        rows = [r for r in rows if r.get("field") == field or _nv(r).get("tied_to") == field]
    return sorted(rows, key=lambda r: r.get("id") or 0)


def summary(rows: List[Dict[str, Any]]) -> Dict[tuple, int]:
    return dict(Counter((r.get("source_id"), r.get("field")) for r in rows))


def approve(db, client, rows: List[Dict[str, Any]], apply: bool = False) -> Dict[str, Any]:
    """Apply the held values (dry run unless `apply`). Returns {'apply', 'counts', 'rows': [{id, status}]}."""
    out, counts, done = [], Counter(), []
    for r in rows:
        if not apply:
            status = "would_apply"
        else:
            try:
                db.set_run_id(r.get("run_id") or "")
                status = db.apply_held_change(r)
            except Exception as e:  # noqa: BLE001
                status = f"error:{type(e).__name__}"
                print(f"  #{r.get('id')}: {type(e).__name__}: {str(e)[:160]}")
            finally:
                db.set_run_id("")
            if status == "applied":
                done.append(r["id"])
        counts[status] += 1
        out.append({"id": r.get("id"), "status": status})
    if apply and done:
        quarantine.mark_decided(client, done, "approved")
    return {"apply": apply, "counts": dict(counts), "rows": out}


def reject(client, rows: List[Dict[str, Any]], apply: bool = False) -> Dict[str, Any]:
    ids = [r["id"] for r in rows if r.get("id") is not None]
    if apply and ids:
        quarantine.mark_decided(client, ids, "rejected")
    return {"apply": apply, "counts": {("rejected" if apply else "would_reject"): len(ids)},
            "rows": [{"id": i, "status": "rejected" if apply else "would_reject"} for i in ids]}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    ls = sub.add_parser("list", help="held changes per source x field, then one line per change")
    ls.add_argument("--run-id", dest="run_id")
    ls.add_argument("--source", type=int)
    for name in ("approve", "reject"):
        p = sub.add_parser(name, help=f"{name} the held changes of one source and field")
        p.add_argument("--source", type=int, required=True)
        p.add_argument("--field", required=True, help="a conferences column, pricing_tiers or course_sessions")
        p.add_argument("--run-id", dest="run_id")
        p.add_argument("--apply", action="store_true", help="write; default is a dry run")
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    import database as db            # lazy: importing it opens the Supabase client
    client = db.supabase
    if not quarantine.held_available(client):
        print("data_quarantine has no held columns (migration 20261211000001 not applied): nothing can be held")
        return 1
    if args.cmd == "list":
        rows = select(client, source=args.source, run_id=args.run_id)
        print(f"{len(rows)} held change(s) waiting for a decision")
        for (sid, f), n in sorted(summary(rows).items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
            print(f"  source {sid} {f}: {n}")
        for r in rows:
            print(describe(r))
        return 0
    rows = select(client, source=args.source, field=args.field, run_id=args.run_id)
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {args.cmd} {len(rows)} held change(s) of source {args.source} "
          f"{args.field}" + (f" (run {args.run_id})" if args.run_id else ""))
    for r in rows:
        print(describe(r))
    res = approve(db, client, rows, apply=args.apply) if args.cmd == "approve" else reject(client, rows, apply=args.apply)
    for r in res["rows"]:
        if r["status"] not in ("applied", "rejected", "would_apply", "would_reject"):
            print(f"  #{r['id']} -> {r['status']}")
    print("summary:", res["counts"], "" if args.apply else " (dry run, nothing written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
