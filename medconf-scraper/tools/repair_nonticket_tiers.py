"""Remove the reviewed non-ticket / wrong-event prices of 18 live events (ticket R-T2 / Q1, 2026-12-14).

Review: reports/pricing/q1_wrong_prices_20261214.md (one verdict per stored tier, with the page text or the reason no page
could be read). Every tier below was written before the data contract by the REMEDIATOR (written_by NULL, no
evidence_text); none is a ticket price of the event it sits on:

  fee_refund_admin   ACEP 2563/2564/2566/2567: "Full conference registration, less the $75 / $200 cancellation fee, is
                     refundable ..." (the event's FAQ / cancellation policy); CRF 2943/2944: "a nonrefundable fee of US $100"
  fee_deposit        CRF 2943/2944: "A preauthorization hold of US $100" (a card hold)
  fee_other_edition  ACEP 2565 (2028 edition) carries the 2027 edition's "2027 Registration Rates" (the 2027 row 2562 holds
                     them); Euretina 3007/3010/3011/3012/3014 carry the Vienna 2026 congress / EIS 2026 fees from
                     /vienna-2026/registration/; CRF 2943 (TCT 2027) / 2944 (THT 2028) carry the TCT 2026 register page's
                     Full Access / Hall Only prices (read with "A TCT 2026 Special Offer" in the same batch)
  fee_membership     FICM 2030/3068/3469: the FICM annual subscription rates (Member / Associate Member / ICM Affiliate
                     Trainee Member, /aboutusmembership/subscription-rates); 3068/3469 are free webinars
  fee_site_wide_set  ERA 2786/2787/2788 - UNVERIFIED (the ERA site is blocked from this laptop and from the runners): the
                     same six tiers on a 2028 congress, a 2027 congress and a 2027 education meeting, sentence-fragment labels.
                     Held unless --include-unverified (owner / foreman decision, Level 2).

No relabels: no tier on these events is a genuine price of that event under a wrong label (see the report).

The tier ids are HARD-CODED from the review; nothing is matched by free text at apply time.

Dry run (default): reads the 18 events and their tiers, prints before -> after per event, writes nothing. Exit 0; exit 1
when a reviewed tier is gone or no longer carries the reviewed label / amount / currency (re-review), or on any error.
--apply: per event, re-reads its tiers and refuses the event unless every reviewed id still carries the reviewed label,
         amount and currency and the event is still live under the same source (compare-and-swap); copies each tier to
         data_quarantine FIRST (run id `repair-nonticket-20261214`; restore with
         tools/restore_quarantine.py --run-id repair-nonticket-20261214 [--conference-id N] --apply), then deletes exactly
         those ids through database.delete_pricing_tiers_where (CAS on id + label). Exit non-zero when any event fails.

Run from medconf-scraper/:  ./.venv/bin/python tools/repair_nonticket_tiers.py [--conference-id N ...] [--include-unverified] [--apply]
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TOOL = "repair_nonticket_tiers"
RUN_ID = "repair-nonticket-20261214"

REFUND, DEPOSIT, OTHER_EDITION, MEMBERSHIP, SITE_WIDE = (
    "fee_refund_admin", "fee_deposit", "fee_other_edition", "fee_membership", "fee_site_wide_set")

_ACEP_LESS = "Full conference registration, less the"
_ACEP_FOR = "For these instances, the full conference registration fee, less the"
_CRF_HOLD = "A preauthorization hold of US"
_CRF_NONREF = "You will be charged a nonrefundable fee of US"


def _tiers(rows: List[Tuple[int, str, float, str, str]]) -> List[Dict[str, Any]]:
    return [{"id": i, "tier_label": lab, "price_gbp": amt, "currency": cur, "reason": why} for i, lab, amt, cur, why in rows]


def _era(ids: List[int]) -> List[Dict[str, Any]]:
    labels = [("ERA Member", 330.0), ("early ERA Member fee", 165.0), ("early ERA Member fee", 280.0),
              ("Free Free Non-Member", 550.0), ("the early non-Member fee", 275.0), ("the early non-Member fee", 468.0)]
    return _tiers([(i, lab, amt, "EUR", SITE_WIDE) for i, (lab, amt) in zip(ids, labels)])


def _ficm(ids: List[int]) -> List[Dict[str, Any]]:
    labels = [("Member", 185.0), ("Associate Member", 127.0), ("ICM Affiliate Trainee Member", 138.0)]
    return _tiers([(i, lab, amt, "GBP", MEMBERSHIP) for i, (lab, amt) in zip(ids, labels)])


def _euretina(ids: List[int]) -> List[Dict[str, Any]]:
    labels = [("Euretina Member", 330.0), ("Non-Member", 500.0), ("rate", 1200.0), ("Fee Euretina Member", 50.0),
              ("Non-Member", 50.0), ("rate", 450.0)]
    return _tiers([(i, lab, amt, "EUR", OTHER_EDITION) for i, (lab, amt) in zip(ids, labels)])


def _acep_cancel(ids: List[int], amt: float) -> List[Dict[str, Any]]:
    return _tiers([(ids[0], _ACEP_LESS, amt, "USD", REFUND), (ids[1], _ACEP_FOR, amt, "USD", REFUND)])


def _crf(ids: List[int]) -> List[Dict[str, Any]]:
    return _tiers([(ids[0], "Full Access", 1899.0, "USD", OTHER_EDITION), (ids[1], "Hall Only", 800.0, "USD", OTHER_EDITION),
                   (ids[2], _CRF_HOLD, 100.0, "USD", DEPOSIT), (ids[3], _CRF_NONREF, 100.0, "USD", REFUND)])


# conference id -> (source id, verified against a page read on 2026-12-14?, reviewed tiers)
REVIEWED: Dict[int, Tuple[int, bool, List[Dict[str, Any]]]] = {
    2786: (69, False, _era([66390, 66391, 66392, 66393, 66394, 66395])),
    2787: (69, False, _era([66396, 66397, 66398, 66399, 66400, 66401])),
    2788: (69, False, _era([66402, 66403, 66404, 66405, 66406, 66407])),
    3469: (41, True, _ficm([79977, 79978, 79979])),
    3068: (41, True, _ficm([79980, 79981, 79982])),
    2030: (41, True, _ficm([80090, 80091, 80092])),
    3007: (86, True, _euretina([70879, 70880, 70881, 70882, 70883, 70884])),
    3010: (86, True, _euretina([70885, 70886, 70887, 70888, 70889, 70890])),
    3011: (86, True, _euretina([70891, 70892, 70893, 70894, 70895, 70896])),
    3012: (86, True, _euretina([70897, 70898, 70899, 70900, 70901, 70902])),
    3014: (86, True, _euretina([70903, 70904, 70905, 70906, 70907, 70908])),
    2563: (59, True, _acep_cancel([65123, 65124], 75.0)),
    2566: (59, True, _acep_cancel([65534, 65535], 75.0)),
    2564: (59, True, _acep_cancel([69166, 69167], 200.0)),
    2567: (59, True, _acep_cancel([67767, 67768], 200.0)),
    2565: (59, True, _tiers([(68593, "Level Price ACEP Member", 1345.0, "USD", OTHER_EDITION),
                             (68594, "Non-Member", 1515.0, "USD", OTHER_EDITION)])),
    2943: (80, True, _crf([69429, 69430, 69432, 69433])),
    2944: (80, True, _crf([69435, 69436, 69438, 69439])),
}

TIER_COLS = "id,conference_id,tier_label,price_gbp,currency,created_at,written_by,evidence_text,session_id"


# ------------------------------------------------------------------------------------------------ pure rules

def _same(reviewed: Dict[str, Any], stored: Optional[Dict[str, Any]]) -> bool:
    """The stored tier still carries the reviewed label, amount and currency."""
    if stored is None:
        return False
    try:
        amt = round(float(stored.get("price_gbp")), 2)
    except (TypeError, ValueError):
        return False
    return (stored.get("tier_label") == reviewed["tier_label"] and amt == round(reviewed["price_gbp"], 2)
            and (stored.get("currency") or "").upper() == reviewed["currency"])


def plan_events(confs: Dict[int, Dict[str, Any]], tiers_by_conf: Dict[int, List[Dict[str, Any]]],
                include_unverified: bool = False, only: Optional[set] = None) -> List[Dict[str, Any]]:
    """One entry per reviewed event: {conference_id, source_id, verified, action, delete, keep, drift, note}.
    action: 'delete' | 'hold' (unverified, not included) | 'skip' (drift / not live / other source)."""
    out = []
    for cid in sorted(REVIEWED):
        if only and cid not in only:
            continue
        sid, verified, reviewed = REVIEWED[cid]
        conf = confs.get(cid)
        stored = {t["id"]: t for t in tiers_by_conf.get(cid, [])}
        drift = [r["id"] for r in reviewed if not _same(r, stored.get(r["id"]))]
        want = {r["id"] for r in reviewed} - set(drift)
        ev = {"conference_id": cid, "source_id": sid, "verified": verified, "conference": conf, "drift": drift,
              "delete": [r for r in reviewed if r["id"] in want],
              "keep": sorted((t for i, t in stored.items() if i not in want), key=lambda t: t["id"])}
        if conf is None or conf.get("archived"):
            ev.update(action="skip", note="event not live")
        elif conf.get("source_id") != sid:
            ev.update(action="skip", note=f"source changed ({conf.get('source_id')} != {sid})")
        elif drift:
            ev.update(action="skip", note=f"reviewed tiers gone or changed since the review: {drift}")
        elif not verified and not include_unverified:
            ev.update(action="hold", note="unverified page - held (pass --include-unverified to delete)")
        else:
            ev.update(action="delete", note="")
        if ev["action"] != "delete":
            ev["keep"] = sorted(stored.values(), key=lambda t: t["id"])
        out.append(ev)
    return out


# ------------------------------------------------------------------------------------------------ reads

def read_state(sb, ids: List[int]) -> Tuple[Dict[int, Dict[str, Any]], Dict[int, List[Dict[str, Any]]]]:
    confs = {c["id"]: c for c in (sb.table("conferences").select("id,source_id,conference_name,archived")
                                  .in_("id", ids).execute().data or [])}
    by: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for t in sb.table("pricing_tiers").select(TIER_COLS).in_("conference_id", ids).execute().data or []:
        by[t["conference_id"]].append(t)
    return confs, dict(by)


# ------------------------------------------------------------------------------------------------ apply

def apply_event(db, sb, ev: Dict[str, Any]) -> Tuple[int, str]:
    """Compare-and-swap re-read + holding copy + delete of one event's reviewed tiers. Returns (deleted, note)."""
    import quarantine
    cid, sid = ev["conference_id"], ev["source_id"]
    row = (sb.table("conferences").select("id,source_id,archived").eq("id", cid).execute().data or [None])[0]
    if not row or row.get("archived") or row.get("source_id") != sid:
        return 0, "skipped: event no longer live under the reviewed source"
    now = {t["id"]: t for t in (sb.table("pricing_tiers").select("*").eq("conference_id", cid).execute().data or [])}
    changed = [r["id"] for r in ev["delete"] if not _same(r, now.get(r["id"]))]
    if changed:
        return 0, f"skipped: tiers changed since the read ({changed})"
    ctx = db.tool_context(TOOL, sid)
    on, _sid = db._contract_on_for(cid, {"source_id": sid}, ctx=ctx)
    by_reason: Dict[str, List[int]] = defaultdict(list)
    for r in ev["delete"]:
        by_reason[r["reason"]].append(r["id"])
    n = 0
    for reason, ids in sorted(by_reason.items()):
        if not on:
            # database copies only while the contract is ON for the source: copy here, BEFORE the delete
            quarantine.record(sb, [db._qrow(ctx, sid, "pricing_tiers", reason, row_id=i, conference_id=cid, old=now[i])
                                   for i in ids])
        n += db.delete_pricing_tiers_where(cid, ids, ctx=ctx, reason=reason,
                                           expected_labels={i: now[i]["tier_label"] for i in ids})
    left = {r["id"] for r in (sb.table("pricing_tiers").select("id").eq("conference_id", cid).execute().data or [])}
    still = sorted(r["id"] for r in ev["delete"] if r["id"] in left)
    return n, ("ok" if not still else f"not deleted (changed during the write): {still}")


# ------------------------------------------------------------------------------------------------ report

def _money(t: Dict[str, Any]) -> str:
    return f"{(t.get('currency') or '').upper()} {float(t.get('price_gbp') or 0):g}"


def print_plan(plan: List[Dict[str, Any]]) -> None:
    for ev in plan:
        c = ev["conference"] or {}
        print(f"\n=== conference {ev['conference_id']}  source {ev['source_id']}  {c.get('conference_name')!r}  "
              f"[{'page checked' if ev['verified'] else 'UNVERIFIED page'}]  action: {ev['action'].upper()}"
              + (f" - {ev['note']}" if ev["note"] else ""))
        print(f"    {'tier':>7}  {'label':<70}  {'amount':>11}  after")
        rows = ([(r, f"DELETE ({r['reason']}, quarantined)") for r in ev["delete"]] if ev["action"] == "delete" else [])
        rows += [(t, "keep" if ev["action"] == "delete" else ev["action"]) for t in ev["keep"]]
        for t, what in sorted(rows, key=lambda x: x[0]["id"]):
            print(f"    {t['id']:>7}  {(t.get('tier_label') or '')[:70]:<70}  {_money(t):>11}  {what}")
        n_before = len(ev["keep"]) + (len(ev["delete"]) if ev["action"] == "delete" else 0)
        n_after = len(ev["keep"]) if ev["action"] == "delete" else n_before
        print(f"    tiers: {n_before} -> {n_after}")


def summary(plan: List[Dict[str, Any]]) -> Dict[str, int]:
    dele = [ev for ev in plan if ev["action"] == "delete"]
    return {"events": len(plan), "events_delete": len(dele),
            "events_held": sum(ev["action"] == "hold" for ev in plan),
            "events_skipped": sum(ev["action"] == "skip" for ev in plan),
            "tiers_removed": sum(len(ev["delete"]) for ev in dele), "tiers_relabelled": 0,
            "tiers_kept": sum(len(ev["keep"]) for ev in plan),
            "events_left_without_tiers": sum(1 for ev in dele if not ev["keep"])}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="delete the reviewed tiers (holding copy first, compare-and-swap)")
    ap.add_argument("--conference-id", type=int, action="append", help="limit to these reviewed events (repeatable)")
    ap.add_argument("--include-unverified", action="store_true",
                    help="also delete the ERA tiers judged without a readable page (owner / foreman decision)")
    args = ap.parse_args(argv)
    only = set(args.conference_id or []) or None
    if only and only - set(REVIEWED):
        print(f"ERROR: not reviewed: {sorted(only - set(REVIEWED))}", file=sys.stderr)
        return 1
    try:
        import database as db
        sb = db.supabase
        confs, tiers = read_state(sb, sorted(only or REVIEWED))
        plan = plan_events(confs, tiers, args.include_unverified, only)
        print_plan(plan)
        s = summary(plan)
        print(f"\nsummary: {s}")
        drifted = [ev["conference_id"] for ev in plan if ev["action"] == "skip"]
        if not args.apply:
            print("DRY RUN - nothing written. Re-run with --apply to delete (quarantined first, run id " + RUN_ID + ").")
            if drifted:
                print(f"RE-REVIEW: events {drifted} no longer match the review")
            return 1 if drifted else 0
        todo = [ev for ev in plan if ev["action"] == "delete"]
        if not todo:
            print("nothing to apply")
            return 1 if drifted else 0
        import quarantine
        quarantine.require(sb)                     # fails closed before any write
        db.set_run_id(RUN_ID)
        failed = len(drifted)
        for ev in todo:
            n, note = apply_event(db, sb, ev)
            failed += note != "ok"
            print(f"conference {ev['conference_id']}: deleted {n} - {note}")
        print(f"applied: {len(todo) - (failed - len(drifted))} events ok, {failed} not")
        return 1 if failed else 0
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: {type(e).__name__}: {str(e)[:300]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
