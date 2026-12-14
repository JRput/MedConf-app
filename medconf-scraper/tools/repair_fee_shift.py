"""Remove the fee tiers the remediator's flat text sweep mis-read (ticket D4-ACP, 2026-12-14).

Two defects of the same reader (remediator/explorer.py `_external_page_tiers` -> `_flat_text_price_sweep`, written before
the data contract, written_by NULL, no evidence_text):

  fee_shift       the page writes a qualifier AFTER each price ("£270 for 1 Day", "£210 (GBP)"); the label-before sweep glued
                  it onto the NEXT price, so labels and amounts drifted apart (ACPGBI #2880: "for 1 Day Student £500",
                  "Whole Event Consultant £80", "GBP Early Bird" x4). Detected on the stored labels with the same rule the
                  fixed reader now refuses (explorer._PRICE_TAIL_RE): a label that STARTS with such a qualifier.
  membership_fee  ACPGBI's own "Membership Categories and Fees" page (/about/membership/categories.aspx) was replayed as a
                  promoted sub-page for unrelated events, so annual membership subscriptions show as event prices.
                  Detected by EVIDENCE: the stored (label, amount) pairs equal the pairs the same reader takes from that
                  page today (fetched through extractors.http_fetch, robots.txt first). Needs the page: when it cannot be
                  read, this class finds nothing (never guessed).

Decision per event: DELETE the tiers of that one reading (the flagged tiers' write batch: same created_at, no evidence_text).
They are never replaced: the fixed reader returns nothing for a qualifier-after-price page (correct beats complete), and a
membership price is no ticket price. The event's other tiers are untouched.

Dry run (default): prints a before -> after table per event, writes nothing, exit 0 (non-zero on any error).
--apply: per event, re-reads the tiers and refuses the event unless the flagged ids still carry the labels / amounts read
         (compare-and-swap), copies them to data_quarantine (run id `repair-fee-shift-<YYYYMMDD>`; restore with
         tools/restore_quarantine.py --run-id ...), then deletes exactly those ids through
         database.delete_pricing_tiers_where (CAS on id + label). Exit non-zero when any event fails.

Run from medconf-scraper/:  ./.venv/bin/python tools/repair_fee_shift.py [--conference-id N ...] [--no-membership] [--apply]
"""
from __future__ import annotations

import argparse
import html as _html
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TOOL = "repair_fee_shift"
PAGE = 1000
MEMBERSHIP_URL = "https://www.acpgbi.org.uk/about/membership/categories.aspx"
MEMBERSHIP_MIN_MATCH = 2          # at least this many stored (label, amount) pairs must equal the page's pairs
TIER_COLS = "id,conference_id,tier_label,price_gbp,currency,is_early_bird,created_at,written_by,evidence_text,session_id"


# ------------------------------------------------------------------------------------------------ pure rules

def shifted_label(label: str) -> Optional[str]:
    """The qualifier a mis-read label starts with ("for 1 Day", "GBP"), else None. Same rule as the fixed reader."""
    from remediator.explorer import _PRICE_TAIL_RE
    m = _PRICE_TAIL_RE.match(label or "")
    if not m or not m.group(0).strip(" -–—:|,/*"):
        return None
    if not re.search(r"[A-Za-z]{3}", (label or "")[m.end():]):     # "GBP" alone is no glued label
        return None
    return m.group(0).strip(" -–—:|,/*")


def _key(t: Dict[str, Any]) -> Tuple[str, float]:
    return (re.sub(r"\s+", " ", t.get("tier_label") or "").strip(), round(float(t.get("price_gbp") or 0), 2))


def reading_batch(tiers: List[Dict[str, Any]], flagged: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The tiers written by the same reading as the flagged ones: same created_at, no evidence_text, not session-bound."""
    stamps = {t.get("created_at") for t in flagged}
    return [t for t in tiers if t.get("created_at") in stamps and not t.get("evidence_text") and not t.get("session_id")]


def page_text(html: str) -> str:
    """The explorer's text of a page (tags out, entities in, whitespace collapsed) - explorer.fetch_page_text_and_html."""
    t = re.sub(r"<[^>]+>", " ", html or "")
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()[:200000]


def plan_events(confs: Dict[int, Dict[str, Any]], tiers_by_conf: Dict[int, List[Dict[str, Any]]],
                membership_pairs: Optional[set], only: Optional[set] = None) -> List[Dict[str, Any]]:
    """[{conference, reason, qualifier, delete: [tiers], keep: [tiers]}] for the live events to repair."""
    out = []
    for cid in sorted(tiers_by_conf):
        if cid not in confs or (only and cid not in only):
            continue
        tiers = tiers_by_conf[cid]
        flagged = [t for t in tiers if shifted_label(t.get("tier_label"))]
        reason, qual = None, None
        if flagged:
            reason, qual = "fee_shift", shifted_label(flagged[0]["tier_label"])
        elif membership_pairs:
            hits = [t for t in tiers if _key(t) in membership_pairs]
            if len(hits) >= MEMBERSHIP_MIN_MATCH:
                flagged, reason = hits, "membership_fee"
        if not reason:
            continue
        delete = reading_batch(tiers, flagged)
        if not delete:
            continue
        ids = {t["id"] for t in delete}
        out.append({"conference": confs[cid], "reason": reason, "qualifier": qual,
                    "delete": sorted(delete, key=lambda t: t["id"]),
                    "keep": sorted((t for t in tiers if t["id"] not in ids), key=lambda t: t["id"])})
    return out


# ------------------------------------------------------------------------------------------------ reads

def _paged(sb, table: str, cols: str, filt=None) -> List[Dict[str, Any]]:
    out, start = [], 0
    while True:
        q = sb.table(table).select(cols).order("id").range(start, start + PAGE - 1)
        if filt is not None:
            q = filt(q)
        rows = q.execute().data or []
        out += rows
        if len(rows) < PAGE:
            return out
        start += PAGE


def read_state(sb) -> Tuple[Dict[int, Dict[str, Any]], Dict[int, List[Dict[str, Any]]]]:
    confs = {c["id"]: c for c in _paged(sb, "conferences", "id,source_id,conference_name,archived,source_url,organiser_url,"
                                        "booking_url", lambda q: q.eq("archived", False))}
    by: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for t in _paged(sb, "pricing_tiers", TIER_COLS):
        if t["conference_id"] in confs:
            by[t["conference_id"]].append(t)
    return confs, dict(by)


def read_page(url: str) -> Tuple[Optional[str], str]:
    """(html, status) through the production fetch path, robots.txt first."""
    import robots_gate
    from extractors.http_fetch import fetch_html
    try:
        if not robots_gate.allowed(url):
            return None, "robots.txt disallows"
        h = fetch_html(url, timeout=20)
        return (h, "ok") if h else (None, "unreachable")
    except Exception as e:  # noqa: BLE001
        return None, f"unreachable ({type(e).__name__})"


def membership_page_pairs() -> Tuple[Optional[set], str]:
    """The (label, amount) pairs the flat reader takes from ACPGBI's membership page today."""
    from remediator.explorer import _flat_text_price_sweep
    html, status = read_page(MEMBERSHIP_URL)
    if not html:
        return None, status
    pairs = {_key(t) for t in _flat_text_price_sweep(page_text(html))}
    return pairs, f"ok, {len(pairs)} priced lines"


def fixed_reading(url: Optional[str]) -> str:
    """What the FIXED explorer reader takes from the page the tiers came from (informational, never written)."""
    if not url:
        return "no external page"
    from remediator.explorer import _external_page_tiers, _price_tail_layout
    html, status = read_page(url)
    if not html:
        return f"{url}: {status}"
    txt = page_text(html)
    tiers, how = _external_page_tiers(txt, html)
    tail = _price_tail_layout(txt)
    return (f"{url}: fixed reader -> {len(tiers)} tiers" + (f" via {how}" if how else "")
            + (f" (prices followed by {tail!r}: refused)" if tail else ""))


def external_page(conf: Dict[str, Any]) -> Optional[str]:
    """The organiser link the remediator followed from the event's own page (ACPGBI: the 'Further details' button)."""
    if conf.get("source_id") == 37 and conf.get("source_url"):
        from extractors.acpgbi import _external_organiser_url
        html, _st = read_page(conf["source_url"])
        if html:
            return _external_organiser_url(html)
    for k in ("organiser_url", "booking_url"):
        if conf.get(k) and conf.get(k) != conf.get("source_url"):
            return conf[k]
    return None


# ------------------------------------------------------------------------------------------------ apply

def apply_event(db, sb, ev: Dict[str, Any]) -> Tuple[int, str]:
    """CAS + quarantine copy + delete of one event's planned tiers. Returns (deleted, note)."""
    import quarantine
    conf = ev["conference"]
    cid, sid = conf["id"], conf.get("source_id")
    want = {t["id"]: t for t in ev["delete"]}
    now = {t["id"]: t for t in (sb.table("pricing_tiers").select(TIER_COLS).eq("conference_id", cid).execute().data or [])}
    changed = [i for i, t in want.items() if i not in now or _key(now[i]) != _key(t) or now[i].get("currency") != t.get("currency")]
    if changed:
        return 0, f"skipped: tiers changed since the read ({changed[:5]})"
    ctx = db.tool_context(TOOL, sid)
    on, _sid = db._contract_on_for(cid, conf, ctx=ctx)
    if not on:
        # the helper copies only while the contract is ON for the source: copy here, BEFORE the delete
        quarantine.record(sb, [db._qrow(ctx, sid, "pricing_tiers", ev["reason"], row_id=i, conference_id=cid, old=now[i])
                               for i in sorted(want)])
    n = db.delete_pricing_tiers_where(cid, sorted(want), ctx=ctx, reason=ev["reason"],
                                      expected_labels={i: now[i]["tier_label"] for i in want})
    left = {r["id"] for r in (sb.table("pricing_tiers").select("id").eq("conference_id", cid).execute().data or [])}
    still = sorted(i for i in want if i in left)
    return n, ("ok" if not still else f"not deleted (changed during the write): {still}")


# ------------------------------------------------------------------------------------------------ report

def _money(t: Dict[str, Any]) -> str:
    return f"{t.get('currency')} {float(t.get('price_gbp') or 0):g}"


def print_plan(plan: List[Dict[str, Any]], pages: Dict[int, str]) -> None:
    for ev in plan:
        c = ev["conference"]
        why = (f"fee_shift: labels start with the previous price's qualifier ({ev['qualifier']!r})" if ev["reason"] == "fee_shift"
               else f"membership_fee: (label, amount) pairs equal ACPGBI's membership page ({MEMBERSHIP_URL})")
        print(f"\n=== conference {c['id']}  source {c.get('source_id')}  {c.get('conference_name')!r}")
        print(f"    reason: {why}")
        print(f"    page re-read: {pages.get(c['id'], 'not re-read')}")
        print(f"    {'tier':>7}  {'before':<70}  {'amount':>11}  after")
        for t in ev["delete"]:
            print(f"    {t['id']:>7}  {(t.get('tier_label') or '')[:70]:<70}  {_money(t):>11}  DELETE (quarantined)")
        for t in ev["keep"]:
            print(f"    {t['id']:>7}  {(t.get('tier_label') or '')[:70]:<70}  {_money(t):>11}  keep")
        print(f"    tiers: {len(ev['delete']) + len(ev['keep'])} -> {len(ev['keep'])}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="delete the planned tiers (quarantine copy + CAS)")
    ap.add_argument("--conference-id", type=int, action="append", help="limit to these events (repeatable)")
    ap.add_argument("--no-membership", action="store_true", help="skip the membership_fee class")
    ap.add_argument("--no-page-reads", action="store_true", help="dry run without re-reading the events' pages")
    args = ap.parse_args(argv)
    try:
        import database as db
        sb = db.supabase
        confs, tiers = read_state(sb)
        mpairs, mstatus = (None, "skipped") if args.no_membership else membership_page_pairs()
        print(f"live events {len(confs)}, with tiers {len(tiers)}; membership page: {mstatus}")
        plan = plan_events(confs, tiers, mpairs, set(args.conference_id or []) or None)
        pages: Dict[int, str] = {}
        if not args.no_page_reads:
            for ev in plan:
                c = ev["conference"]
                pages[c["id"]] = (fixed_reading(external_page(c)) if ev["reason"] == "fee_shift"
                                  else f"{MEMBERSHIP_URL}: {mstatus}")
        print_plan(plan, pages)
        n_tiers = sum(len(ev["delete"]) for ev in plan)
        by_reason = defaultdict(int)
        for ev in plan:
            by_reason[ev["reason"]] += 1
        print(f"\n{len(plan)} events, {n_tiers} tiers to delete; per reason: {dict(by_reason)}")
        if len(plan) > 25:
            print("REFUSED: more than 25 events - the owner must see this first (ticket D4-ACP, Level 3)")
            return 2
        if not args.apply:
            print("DRY RUN - nothing written. Re-run with --apply to delete (quarantined first).")
            return 0
        if not plan:
            print("nothing to apply")
            return 0
        import quarantine
        quarantine.require(sb)                     # fails closed before any write
        db.set_run_id(f"repair-fee-shift-{date.today().strftime('%Y%m%d')}")
        failed = 0
        for ev in plan:
            n, note = apply_event(db, sb, ev)
            ok = note == "ok"
            failed += not ok
            print(f"conference {ev['conference']['id']}: deleted {n} - {note}")
        print(f"applied: {len(plan) - failed} events ok, {failed} not")
        return 1 if failed else 0
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: {type(e).__name__}: {str(e)[:300]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
