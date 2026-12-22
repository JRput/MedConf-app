"""The owner's queue of changes held by the mass-change brake (RD4, owner rule R8 2026-12-11).

A run that would change the same field on more than 10 % of a source's live events (minimum 5 rows) does not apply those
changes: database.py records them in data_quarantine as HELD entries (held_at set) and the run report lists
"BRAKE source N <field>: K change(s) held (live L, limit T)". They apply only after the owner approves them, by source and
field, with this tool:

    ./.venv/bin/python tools/held_changes.py list [--run-id ID] [--source N]
    ./.venv/bin/python tools/held_changes.py approve --source N --field F [--run-id ID] [--apply]
    ./.venv/bin/python tools/held_changes.py reject  --source N --field F [--run-id ID] [--apply]
    (approve / reject also take --conference-id N or --except-conference-id N, repeatable: one event's whole group)

approve / reject are DRY RUNS unless --apply. approve writes each held value through database.apply_held_change: compare-and-swap
against the stored value the change was held over (a row changed since is skipped and stays open), the value it replaces is
copied to data_quarantine first (restorable with restore_quarantine.py), and the brake is bypassed (an owner approval). Then the
entry is marked decided ('approved'). reject only marks the entries decided ('rejected'): the stored values stay, and the same
change is not proposed into the site again while the rejected entry is kept. Companions held with their parent (region /
country with city / venue_name, the location summaries with course_sessions) are approved / rejected with it.

RD6: a row is held ALL-OR-NOTHING, so the unit of a decision is the row's GROUP (new_value.group = "<run>|<row>": every field
held from one row in one run). approve / reject of a field takes every group that holds that field (or a field tied to it)
WHOLE: approve writes the group in one compare-and-swap per row (nothing of it when any entry changed since); an entry whose
row changed since it was held (or a held archive whose archive rule no longer holds: the row came back to the listing / got
a future date) is closed as 'superseded', not left open; reject on such a row closes it as 'superseded' too. An open entry
identical to an older open one (parallel workers) is closed as 'superseded' by approve / reject --apply. `list` is read only.

D4-BRK (owner 2026-12-14): the cancellation-label brake holds a run's "may be cancelled" labels when one source would show
them on more than 3 events in one run (a possible site-wide notice). Each held label is
an entry of field cancel_notice (reason cancel_notice_held, its own group per row). Release them with
    ./.venv/bin/python tools/held_changes.py approve --source N --field cancel_notice [--apply]
which writes each label as the nightly read would have (the column + its 'cancel_notice_kept' flag), compare-and-swapped on
the value read and on archived = false (database._release_cancel_label): a row changed or archived since the hold is closed as
'superseded'; a write error leaves the entry open and is printed. An approved label is never counted nor taken down by a later
trip for as long as the row still shows that sentence: tools/purge_quarantine.py keeps the approved entry while that holds
(fix wave 2). reject keeps the label off the site while the rejected entry is kept (30 days after the decision): no run shows
or records it again in that time, and the rejected sentence counts against new labels of that source. An OPEN hold is closed
as 'superseded' by the first complete read of its row that finds no notice (the strip has gone). An approved held un-archive
whose label the brake does not show prints a "label of #N ... HELD" line; that label is then listed with --field cancel_notice.

`list` prints values on YOUR terminal only - never run it inside a GitHub Actions job (the repo and its logs are public).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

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


def _age(r: Dict[str, Any], now: Optional[_dt.datetime] = None) -> str:
    """RD6 (N4): how long ago the change was held ('3d', '5h', '?')."""
    try:
        t = _dt.datetime.fromisoformat(str(r.get("held_at")).replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=_dt.timezone.utc)
        secs = ((now or _dt.datetime.now(_dt.timezone.utc)) - t).total_seconds()
    except (TypeError, ValueError):
        return "?"
    return f"{int(secs // 86400)}d" if secs >= 86400 else f"{max(0, int(secs // 3600))}h"


def describe(r: Dict[str, Any], dup_of: Optional[Any] = None) -> str:
    """One line: conference id, old -> new, reason, age of the hold."""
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
    if nv.get("cancel_brake"):
        tied += " (possible site-wide notice" + (", shown label taken down" if nv.get("taken_down") else "") + ")"
    dup =f" DUPLICATE of #{dup_of}" if dup_of is not None else ""
    return (f"  #{r.get('id')} run={r.get('run_id')} conf={r.get('conference_id')} {r.get('field')}{tied}: {change} "
            f"[{r.get('reason_code')}] held {_age(r)} ago{dup}")


def group_of(r: Dict[str, Any]) -> Any:
    """RD6: the group key of a held entry (one row in one run); an entry recorded without one is a group of its own."""
    g = _nv(r).get("group")
    return ("group", str(g)) if g else ("entry", r.get("id"))


def select(client, *, source: Optional[int] = None, field: Optional[str] = None, run_id: Optional[str] = None,
           decided: bool = False) -> List[Dict[str, Any]]:
    """Held entries of a source (and field: the field itself plus the entries tied to it, then - RD6 - every other open
    entry of the same groups, so a row is decided whole), oldest first."""
    rows = quarantine.fetch_held(client, source_id=source, run_id=run_id)
    if decided:
        rows = [r for r in rows if r.get("decided_at")]
    if field:
        picked = [r for r in rows if r.get("field") == field or _nv(r).get("tied_to") == field]
        groups = {group_of(r) for r in picked}
        ids = {r.get("id") for r in picked}
        rows = picked + [r for r in rows if r.get("id") not in ids and group_of(r) in groups]
    return sorted(rows, key=lambda r: r.get("id") or 0)


def split_duplicates(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[Any, Any]]:
    """RD6 (N5): (entries to decide, {duplicate id: id of the older identical open entry}). Two open entries with the same
    quarantine.held_identity are the same change (parallel workers raced past record_held's check): the oldest is kept."""
    first: Dict[tuple, Any] = {}
    keep, dups = [], {}
    for r in sorted(rows, key=lambda x: x.get("id") or 0):
        if quarantine.held_open(r):
            k = quarantine.held_identity(r)
            if k in first:
                dups[r.get("id")] = first[k]
                continue
            first[k] = r.get("id")
        keep.append(r)
    return keep, dups


def _groups(rows: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    by: Dict[Any, List[Dict[str, Any]]] = {}
    for r in sorted(rows, key=lambda x: x.get("id") or 0):
        by.setdefault(group_of(r), []).append(r)
    return list(by.values())


def summary(rows: List[Dict[str, Any]]) -> Dict[tuple, int]:
    return dict(Counter((r.get("source_id"), r.get("field")) for r in rows))


CLOSED_AS_SUPERSEDED = ("changed_since", "missing", "superseded")


def approve(db, client, rows: List[Dict[str, Any]], apply: bool = False) -> Dict[str, Any]:
    """Apply the held values (dry run unless `apply`), ONE GROUP (row) AT A TIME. Returns {'apply', 'counts', 'rows':
    [{id, status}]}. Applied -> decision 'approved'; changed since / row gone / an earlier entry of the same field / a
    duplicate -> 'superseded' (closed, not applied); an error leaves the group open."""
    rows, dups = split_duplicates(rows)
    out, counts, done, closed = [], Counter(), [], []
    for group in _groups(rows):
        if not apply:
            res = {r.get("id"): "would_apply" for r in group}
        else:
            try:
                db.set_run_id(group[0].get("run_id") or "")
                res = db.apply_held_group(group)
            except Exception as e:  # noqa: BLE001
                res = {r.get("id"): f"error:{type(e).__name__}" for r in group}
                print(f"  group of #{group[0].get('id')}: {type(e).__name__}: {str(e)[:160]}")
            finally:
                db.set_run_id("")
        for r in group:
            status = res.get(r.get("id"), "unsupported")
            if status == "applied":
                done.append(r["id"])
            elif status in CLOSED_AS_SUPERSEDED:
                closed.append(r["id"])
            counts[status] += 1
            out.append({"id": r.get("id"), "status": status})
    for i, of in dups.items():
        counts["duplicate" if apply else "would_close_duplicate"] += 1
        out.append({"id": i, "status": "duplicate" if apply else "would_close_duplicate", "duplicate_of": of})
    if apply:
        if done:
            quarantine.mark_decided(client, done, "approved")
        if closed or dups:
            quarantine.mark_decided(client, closed + list(dups), quarantine.SUPERSEDED)
    # D4-BRK fix wave 2 (NEW-5): an approved un-archive whose cancellation label the label brake did not show
    notes = list(getattr(db, "LABEL_NOTES", None) or [])
    if notes:
        db.LABEL_NOTES.clear()
        for n in notes:
            print(label_note_line(n))
    return {"apply": apply, "counts": dict(counts), "rows": out, "label_notes": notes}


def label_note_line(n: Dict[str, Any]) -> str:
    """One line per restored row whose label was not shown (ids and counts only)."""
    if n.get("held"):
        why = (f"HELD by the cancellation-label brake (possible site-wide notice: {n.get('n')} events of {n.get('live')} "
               f"live" + (f"; {len(n['taken_down'])} shown label(s) taken down" if n.get("taken_down") else "") + ")")
        if n.get("error"):
            why += f" ERROR {n['error']}"
    else:
        why = "not shown: already held / rejected"
    return (f"  label of #{n.get('conference_id')} (source {n.get('source_id')}) {why} - see "
            f"tools/held_changes.py list --source {n.get('source_id')} / approve --field cancel_notice")


def reject(client, rows: List[Dict[str, Any]], apply: bool = False, db=None) -> Dict[str, Any]:
    """Mark held entries rejected (dry run unless `apply`), one group at a time. RD6 (N3): a group whose row changed since it
    was held (any entry no longer over the stored value) is closed as 'superseded' instead - the owner rejected a change that
    no longer stands, so it must not block a later identical proposal; duplicates are closed as 'superseded'."""
    if db is None:
        import database as db  # noqa: F811 - lazy: importing it opens the Supabase client
    rows, dups = split_duplicates(rows)
    out, counts, rej, closed = [], Counter(), [], []
    for group in _groups(rows):
        states = db.held_group_states(group)
        stale = any(states.get(r.get("id")) not in (db.HELD_STATE_CURRENT, db.HELD_SUPERSEDED) for r in group)
        for r in group:
            superseded = stale or states.get(r.get("id")) == db.HELD_SUPERSEDED
            status = ("superseded" if superseded else "rejected") if apply else (
                "would_supersede" if superseded else "would_reject")
            (closed if superseded else rej).append(r["id"])
            counts[status] += 1
            out.append({"id": r.get("id"), "status": status})
    for i, of in dups.items():
        counts["duplicate" if apply else "would_close_duplicate"] += 1
        out.append({"id": i, "status": "duplicate" if apply else "would_close_duplicate", "duplicate_of": of})
    if apply:
        if rej:
            quarantine.mark_decided(client, rej, "rejected")
        if closed or dups:
            quarantine.mark_decided(client, closed + list(dups), quarantine.SUPERSEDED)
    return {"apply": apply, "counts": dict(counts), "rows": out}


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
        only = p.add_mutually_exclusive_group()
        only.add_argument("--conference-id", dest="only_ids", type=int, action="append",
                          help="only these events (repeatable); each event's held group is still taken whole")
        only.add_argument("--except-conference-id", dest="except_ids", type=int, action="append",
                          help="every event but these (repeatable)")
    return ap


def filter_conferences(rows: List[Dict[str, Any]], only: Optional[List[int]] = None,
                       skip: Optional[List[int]] = None) -> List[Dict[str, Any]]:
    """Keep the held entries of some events only. The unit stays the event's whole group (every held field of the row)."""
    if only:
        return [r for r in rows if r.get("conference_id") in set(only)]
    if skip:
        return [r for r in rows if r.get("conference_id") not in set(skip)]
    return rows


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    import database as db            # lazy: importing it opens the Supabase client
    client = db.supabase
    if not quarantine.held_available(client):
        print("data_quarantine has no held columns (migration 20261211000001 not applied): nothing can be held")
        return 1
    if args.cmd == "list":
        rows = select(client, source=args.source, run_id=args.run_id)
        keep, dups = split_duplicates(rows)
        print(f"{len(keep)} held change(s) waiting for a decision"
              + (f" (+{len(dups)} duplicate(s), closed by the next approve / reject --apply)" if dups else ""))
        for (sid, f), n in sorted(summary(keep).items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
            print(f"  source {sid} {f}: {n}")
        for r in rows:
            print(describe(r, dups.get(r.get("id"))))
        return 0
    rows = select(client, source=args.source, field=args.field, run_id=args.run_id)
    rows = filter_conferences(rows, args.only_ids, args.except_ids)
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {args.cmd} {len(rows)} held change(s) of source {args.source} "
          f"{args.field}" + (f" (run {args.run_id})" if args.run_id else "")
          + (f" events {args.only_ids}" if args.only_ids else "")
          + (f" except events {args.except_ids}" if args.except_ids else ""))
    for r in rows:
        print(describe(r))
    res = (approve(db, client, rows, apply=args.apply) if args.cmd == "approve"
           else reject(client, rows, apply=args.apply, db=db))
    for r in res["rows"]:
        if r["status"] not in ("applied", "rejected", "would_apply", "would_reject"):
            print(f"  #{r['id']} -> {r['status']}")
    print("summary:", res["counts"], "" if args.apply else " (dry run, nothing written)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
