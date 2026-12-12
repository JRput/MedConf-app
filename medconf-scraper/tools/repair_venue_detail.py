"""VP4 (owner 2026-12-11, BRIEF_F "Venue - full and clear", item 5): restore the fuller venues / cities that fresh reads replaced
with shorter ones, and fill every live venue that is less detailed than its own page. No new AI; every rule is the VP2 reader
(location.read_venue / split_venue / merge_venue / venue_context_items / city_reading_consistent) judged by the contract.

  --restore   every holding-table copy (data_quarantine, table conferences, field venue_name | venue_address | city, removed
              since --since, default 2026-12-11) whose OLD value is fuller than what the row holds now. The old value comes
              back ONLY while it is still in the event's own page venue context (VP2's definition: structured Event.location +
              labelled venue / address lines, never "anywhere on the page"); otherwise it is listed "venue moved - not
              restored". The restored value is the page's split form (venue name + address + city), never a sentence that the
              old value had swallowed. A short city comes back to its full official name when city_reading_consistent says the
              short form still means it ("Newcastle" -> "Newcastle upon Tyne", BSR #3272).
  --audit     every live in-person event whose stored venue is less detailed than the page's own venue (the VP2 dataset dry
              run: stored page text read by location.read_venue, merged with merge_venue). Fills only when the page's whole
              venue is the SAME place and strictly more detailed - never a different place, never shorter.
  (neither flag = both.)  --source N (repeatable), --run-id ID (repeatable: restrict --restore to those holding-table run ids),
  --since YYYY-MM-DD, --no-fetch, --fetch-limit N, --report PATH (markdown copy of the printout), --apply.

Never shorter: a proposal is judged by data_contract.check_conference on the stored row with the page as evidence; whatever
lands is compared with the stored value and dropped ("refused: would shorten") when it loses a place word the row does not keep
in venue_name / venue_address / city / region / country. The write itself is database.update_conference (the braked path; the tool re-reads each row
just before and skips it when a patched column changed since the plan: compare-and-swap in the tool; the contract takes the
holding-table copy of every replaced value). database.patch_conference has a CAS but is NOT staged by the brake.

DRY RUN by default: reads only (database selects, stored page text; the live own page is fetched through the production fetch
path - robots.txt respected, no identity change - only for a restore candidate whose stored page text is missing or does not
show the old venue; --no-fetch turns that off). --apply is REFUSED unless DATA_CONTRACT_SOURCES=all (the production value, so the
contract path with its holding-table copies is the one taken) and every source's writes run inside database.brake_begin(...,
include_tools=True) / brake_end() (owner rule R8): a source above the limit gets HELD rows (approve with tools/held_changes.py).

Run from medconf-scraper/:
    DATA_CONTRACT_SOURCES=all ./.venv/bin/python tools/repair_venue_detail.py [--restore] [--audit] [--source N] [--report FILE]
    DATA_CONTRACT_SOURCES=all ./.venv/bin/python tools/repair_venue_detail.py --apply
"""
from __future__ import annotations

import argparse
import logging
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import data_contract as dc  # noqa: E402
import evidence as ev  # noqa: E402
import location as L  # noqa: E402

logger = logging.getLogger("repair_venue_detail")

WRITER = "tool:repair_venue_detail"
TOOL = "repair_venue_detail"
SINCE_DEFAULT = "2026-12-11"
COPY_FIELDS = ("venue_name", "venue_address", "city")
PLACE_COLS = ("venue_name", "venue_address", "city", "region", "country")
SKIP_FORMATS = {"online"}


def no_single_venue(row: dict) -> bool:
    """Online events, local-centre / no-date course hubs (schedule_type) and multi-location parents carry no one venue."""
    return ((row.get("event_format") or "") in SKIP_FORMATS or bool(row.get("schedule_type"))
            or (row.get("location_count") or 0) > 1 or bool(row.get("is_on_demand")))

# plan statuses
FILL = "fill"                      # audit: the page's venue completes the stored one
RESTORE = "restore"                # restore: the holding-table value is back (page split form)
MOVED = "moved"                    # restore: the old value is no longer in the page's venue context
NO_PAGE = "no_page"                # restore: no page text to check the old value against
ALREADY = "already_full"           # restore: the row already holds it
NOT_FULLER = "not_fuller"          # restore: the old value is not fuller than the stored one
REFUSED = "refused"                # the contract takes nothing / the result would be shorter
SKIPPED = "skipped"                # online / course hubs / no venue field to compare


@dataclass
class Plan:
    id: int
    source_id: Any
    mode: str                                      # 'restore' | 'audit'
    status: str
    why: str
    patch: Dict[str, Any] = field(default_factory=dict)
    before: Dict[str, Any] = field(default_factory=dict)
    landed: Dict[str, Any] = field(default_factory=dict)       # what the contract lets through (dry run + apply report)
    name: str = ""
    codes: List[str] = field(default_factory=list)
    corpus: list = field(default_factory=list, repr=False)
    row: Dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def writes(self) -> bool:
        return self.status in (FILL, RESTORE) and bool(self.landed)


# ------------------------------------------------------------------------------------------------ pure planning
@dataclass
class PageView:
    corpus: list
    items: List[Tuple[str, str]]                   # the venue context (kind, whole text)
    reading: Optional[Any]                         # location.read_venue of the page, or None
    source: str = "stored"                         # 'stored' page text | 'live' fetch


def corpus_of(url: str, text: Optional[str] = None, html: Optional[str] = None) -> list:
    """The contract corpus of one own page: its text (+ main content) and, when the HTML is at hand, the page's schema.org
    Event.location as an own_page 'structured' text - the way llm_agent hands a scrape's page over."""
    out = []
    if html:
        out.append(ev.EvidenceText(url, "own_page", "page", ev.text_from_html(html), ev.main_headings(html), ev.main_text(html)))
        out += [ev.EvidenceText(url, "own_page", "structured", L.structured_text(p)) for p in L.structured_places(html)]
    elif text:
        out.append(ev.EvidenceText(url, "own_page", "page", text))
    return out


def page_view(url: str, text: Optional[str] = None, html: Optional[str] = None, source: str = "stored") -> Optional[PageView]:
    corpus = corpus_of(url, text, html)
    if not corpus:
        return None
    ctx = dc.ContractContext(None, WRITER, corpus=corpus)
    items = dc._vp2_context(ctx)                       # ONE definition of "the venue context" (data_contract)
    page = corpus[0]
    try:
        reading = L.read_venue(html=html) if html else L.read_venue(text=ev.venue_text(page))
    except Exception:  # noqa: BLE001
        reading = None
    return PageView(corpus, items, reading, source)


def _no_place(v) -> bool:
    return dc._vp2_no_place(v)


def _real_venue(v, row: dict) -> bool:
    """A stored venue that names a building / place (not empty, a marker, a town, or a bare street address)."""
    return not (not v or _no_place(v) or L.is_city_as_venue(v, city=row.get("city"), region=row.get("region"),
                                                           country=row.get("country")) or L.is_address_only(v))


def clean_old(raw) -> Optional[str]:
    """The place text of a held venue value: the sentence the old extractor swallowed it into is cut off
    ("the European Heart House in Sophia Antipolis, France, ACNAP 2027 brings together ..." -> the place part)."""
    if not raw:
        return None
    raw = re.split(r"\s+(?:dates?|time|when|date and time)\s*:", str(raw), maxsplit=1, flags=re.I)[0]   # a label that follows it
    return L.cut_place_value(raw)


def _context_hit(words: set, items) -> Optional[str]:
    """The venue-context item whose words contain every word of the old value (VP2: the old name is STILL in the venue context)."""
    for kind, whole in items:
        if kind == "venue" and words <= L.place_words(whole):
            return whole
    return None


def _fuller_venue(cur: Optional[str], cand: str, row: dict) -> Optional[str]:
    """Why `cand` is a fuller venue than the stored `cur`, or None (the row already holds all of it / it is not fuller)."""
    cw, nw = L.place_words(cur), L.place_words(cand)
    if not nw:
        return None
    if not cur or not cw:
        return "the stored venue is empty"
    if cw >= nw:
        return None
    if _no_place(cur):
        return "the stored venue names no place"
    if L.is_city_as_venue(cur, city=row.get("city"), region=row.get("region"), country=row.get("country")):
        return "the stored venue is only a town"
    if L.is_address_only(cur) and not L.is_address_only(cand):
        return "the stored venue is only a street address"
    if cw < nw:
        return "the stored venue is a shorter form of the old one"
    return None


def _landed_words(vals: dict) -> set:
    w: set = set()
    for k in PLACE_COLS:
        w |= L.place_words(vals.get(k))
        if k == "country" and vals.get(k):
            w |= dc._country_words(vals.get(k))
    return w


def _cur(row: dict) -> Dict[str, Any]:
    return {k: row.get(k) for k in PLACE_COLS}


def plan_restore(row: dict, copies: List[dict], view: Optional[PageView]) -> Plan:
    """The restore plan of one conference. `copies` = its holding-table copies (any field) since the cut-off date, oldest first."""
    p = Plan(row["id"], row.get("source_id"), "restore", NOT_FULLER, "", before=_cur(row), name=str(row.get("conference_name") or "")[:50])
    if no_single_venue(row):
        p.status, p.why = SKIPPED, "online / on-demand event or course hub: no single venue to restore"
        return p
    cur_v, cur_c = row.get("venue_name"), row.get("city")
    best: Optional[Tuple[int, str, str]] = None             # (#words, why, old) of the best venue candidate
    city_old: Optional[Tuple[str, str]] = None
    seen_old = []
    for c in copies:
        old = c.get("old_value")
        if not isinstance(old, str) or not old.strip():
            continue
        if c.get("field") == "venue_name":
            cand = clean_old(old)
            if not cand:
                continue
            seen_old.append(old)
            why = _fuller_venue(cur_v, cand, row)
            if why and (best is None or len(L.place_words(cand)) > best[0]):
                best = (len(L.place_words(cand)), why, cand)
        elif c.get("field") == "city":
            ow, cw = L.place_words(old), L.place_words(cur_c)
            if cw and cw < ow:
                city_old = (old.strip(), "the stored city is a shorter form of the old one")
                seen_old.append(old)
    if best is None and city_old is None:
        if seen_old:
            p.status, p.why = ALREADY, "the row already holds the old value (or something as full)"
        else:
            p.why = "no fuller old value in the holding table"
        return p
    if view is None:
        p.status, p.why = NO_PAGE, "no page text stored for this event"
        return p
    patch: Dict[str, Any] = {}
    whys: List[str] = []
    notes: List[str] = []
    if best is not None:
        _n, why, cand = best
        words = L.place_words(cand)
        hit = _context_hit(words, view.items)
        if hit is None:
            notes.append(f"venue moved - not restored: {cand[:70]!r} is no longer in the page's venue context")
        else:
            rd = view.reading
            if rd is None or not words <= L.place_words(rd.whole):      # the page's whole reading (name + its address line) first
                rd = L.split_venue(hit)
            part = L.merge_venue(cur_v, cur_c, rd)
            patch.update(part)
            if not part:
                notes.append(f"{cand[:70]!r} is in the venue context but the page split adds nothing to the stored row")
            else:
                whys.append(f"{why}; {cand[:60]!r} is still in the page's venue context")
    if city_old is not None:
        old_city, why = city_old
        texts = [w for _k, w in view.items]
        if L.city_reading_consistent(cur_c, old_city, texts):
            patch["city"] = old_city
            whys.append(f"{why}; the short form still means {old_city!r} (no evidence of another reading)")
        else:
            notes.append(f"city {old_city!r} not restored: the page's venue text gives another reading")
    if not patch:
        p.status = MOVED if any(n.startswith("venue moved") for n in notes) else NOT_FULLER
        p.why = "; ".join(notes) or "nothing to restore"
        return p
    p.status, p.patch, p.why = RESTORE, patch, "; ".join(whys + notes)
    return p


def plan_audit(row: dict, view: Optional[PageView]) -> Plan:
    """The audit plan of one live event: its stored venue / city completed from the page's whole venue (same place only)."""
    p = Plan(row["id"], row.get("source_id"), "audit", SKIPPED, "", before=_cur(row), name=str(row.get("conference_name") or "")[:50])
    if no_single_venue(row):
        p.why = "online / on-demand event or course hub"
        return p
    if view is None or view.reading is None:
        p.status, p.why = NOT_FULLER, "no single venue read from the page"
        return p
    patch = L.merge_venue(row.get("venue_name"), row.get("city"), view.reading)
    # a column the page gives that the row already holds identically is no change
    patch = {k: v for k, v in patch.items() if (v or None) != (row.get(k) or None)}
    if not patch:
        p.status, p.why = NOT_FULLER, "the stored venue is as detailed as the page's"
        return p
    p.status, p.patch = FILL, patch
    p.why = "the page's whole venue completes the stored one: " + (view.reading.whole or "")[:100]
    return p


def judge(p: Plan, row: dict, view: PageView, today: Optional[date] = None) -> Plan:
    """Run the proposal through the data contract with the page as evidence and keep only what really lands; refuse anything
    that would lose a place word the row does not keep (never shorter)."""
    if p.status not in (FILL, RESTORE):
        return p
    existing = dict(row)
    ctx = dc.ContractContext(p.source_id, WRITER, today=today or date.today(), corpus=view.corpus)
    try:
        v = dc.check_conference(dict(p.patch), existing, ctx)
    except Exception as e:  # noqa: BLE001
        p.status, p.why = REFUSED, f"contract check failed ({type(e).__name__})"
        return p
    p.codes = sorted({f"{r.field}:{r.reason_code}" for r in v.rejections if r.field in PLACE_COLS})
    landed = {k: (v.row[k] if k in v.row else existing.get(k)) for k in PLACE_COLS}
    changed = {k: landed[k] for k in PLACE_COLS if (landed[k] or None) != (existing.get(k) or None)}
    if v.reject_row or not changed:
        p.status, p.why = REFUSED, "the contract takes nothing" + (f" ({', '.join(p.codes)})" if p.codes else "")
        if any(c.endswith(dc.NO_EVIDENCE) for c in p.codes):
            p.why += (": the page does not show the value; the owner can still put it back from the holding table with "
                      f"tools/restore_quarantine.py --conference-id {p.id}")
        return p
    lost = (L.place_words(existing.get("venue_name")) | L.place_words(existing.get("city"))) - _landed_words(landed)
    if lost or (existing.get("venue_name") and not landed.get("venue_name")):
        p.status, p.why = REFUSED, f"refused: would shorten (loses {sorted(lost)[:6]})"
        return p
    p.landed = changed
    p.row, p.corpus = existing, view.corpus
    return p


# ------------------------------------------------------------------------------------------------ database reads
def _paged(make_query, size: int = 1000) -> List[dict]:
    out: List[dict] = []
    start = 0
    while True:
        rows = make_query().range(start, start + size - 1).execute().data or []
        out += rows
        if len(rows) < size:
            return out
        start += size


def has_address_column(client) -> bool:
    try:
        client.table("conferences").select("venue_address").limit(1).execute()
        return True
    except Exception:  # noqa: BLE001
        return False


def load_live(client, source_ids: Optional[set]) -> List[dict]:
    rows = _paged(lambda: client.table("conferences").select("*").eq("archived", False).order("id"))
    return [r for r in rows if not source_ids or r.get("source_id") in source_ids]


def load_copies(client, since: str, run_ids: Optional[List[str]], source_ids: Optional[set]) -> Dict[int, List[dict]]:
    def q():
        qq = (client.table("data_quarantine").select("id,run_id,source_id,table_name,conference_id,field,old_value,new_value,"
                                                     "reason_code,restored_at,removed_at,held_at,decided_at")
              .eq("table_name", "conferences").is_("restored_at", "null").gte("removed_at", since + "T00:00:00Z"))
        if run_ids:
            qq = qq.in_("run_id", run_ids)
        return qq.order("id")
    out: Dict[int, List[dict]] = defaultdict(list)
    for r in _paged(q):
        if r.get("field") in COPY_FIELDS and r.get("conference_id") is not None and not r.get("held_at") \
                and (not source_ids or r.get("source_id") in source_ids):
            out[r["conference_id"]].append(r)
    return out


def load_texts(client, ids: List[int]) -> Dict[int, dict]:
    out: Dict[int, dict] = {}
    for i in range(0, len(ids), 150):
        for t in client.table("event_page_text").select("conference_id,url,outcome,main_text").in_(
                "conference_id", ids[i:i + 150]).execute().data or []:
            if t.get("main_text"):
                out[t["conference_id"]] = t
    return out


def fetch_live_html(url: str) -> Optional[str]:
    """The event's own page through the production fetch path (httpx, no browser, no identity change), robots.txt respected."""
    try:
        import robots_gate
        from extractors import http_fetch
        if not robots_gate.allowed(url):
            return None
        robots_gate.pace(url)
        return http_fetch.fetch_html(url)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"live fetch failed for {url[:80]} ({type(e).__name__})")
        return None


# ------------------------------------------------------------------------------------------------ the run
def run(client, *, restore: bool = True, audit: bool = True, source_ids: Optional[set] = None, run_ids: Optional[List[str]] = None,
        since: str = SINCE_DEFAULT, fetch: bool = True, fetch_limit: int = 80, apply: bool = False,
        fetcher: Callable[[str], Optional[str]] = fetch_live_html, db=None, today: Optional[date] = None,
        label: Optional[str] = None, out: Callable[[str], None] = print) -> dict:
    """Plan (and with `apply` write) the restore / audit changes. Returns {"plans": [...], "stats": {...}, "lines": [...]}."""
    today = today or datetime.now(timezone.utc).date()
    rows = load_live(client, source_ids)
    by_id = {r["id"]: r for r in rows}
    copies = load_copies(client, since, run_ids, source_ids) if restore else {}
    restore_ids = sorted(i for i in copies if i in by_id)
    texts = load_texts(client, sorted(set(by_id) if audit else set(restore_ids)))
    plans: List[Plan] = []
    done: set = set()
    fetched = 0

    def view_of(r: dict) -> Optional[PageView]:
        t = texts.get(r["id"])
        return page_view(t.get("url") or r.get("source_url") or "", text=t["main_text"]) if t else None

    for cid in restore_ids:
        r = by_id[cid]
        view = view_of(r)
        p = plan_restore(r, copies[cid], view)
        # the stored text does not show the old venue (or there is none): read the live own page, once, within the limit
        if fetch and p.status in (MOVED, NO_PAGE) and fetched < fetch_limit and r.get("source_url"):
            fetched += 1
            html = fetcher(r["source_url"])
            if html:
                live = page_view(r["source_url"], html=html, source="live")
                if live is not None:
                    p2 = plan_restore(r, copies[cid], live)
                    if p2.status in (RESTORE,) or p.status == NO_PAGE:
                        p, view = p2, live
                        if p.status == RESTORE:
                            p.why += " [live page]"
        if p.status == RESTORE and view is not None:
            p = judge(p, r, view, today)
        plans.append(p)
        if p.status == RESTORE:
            done.add(cid)
    if audit:
        for r in rows:
            if r["id"] in done:
                continue
            view = view_of(r)
            if view is None or no_single_venue(r):
                continue
            p = plan_audit(r, view)
            if p.status == FILL:
                p = judge(p, r, view, today)
                plans.append(p)

    lines: List[str] = []
    stats = summarise(plans)
    lines += report_lines(plans, stats, apply=apply)
    result: Dict[str, Any] = {"plans": plans, "stats": stats, "lines": lines, "applied": {}}
    if apply:
        result["applied"] = apply_plans(plans, db=db, label=label, out=lines.append)
        lines.append("")
        lines += applied_lines(result["applied"])
    else:
        lines.append("")
        lines.append("dry run: nothing changed. Add --apply (with DATA_CONTRACT_SOURCES=all) to write; the mass-change brake "
                     "holds a source above the limit.")
    for ln in lines:
        out(ln)
    return result


def summarise(plans: List[Plan]) -> Dict[Any, Counter]:
    stats: Dict[Any, Counter] = defaultdict(Counter)
    for p in plans:
        stats[p.source_id][f"{p.mode}_{p.status}"] += 1
    return stats


def _fmt(v) -> str:
    return "-" if v in (None, "") else str(v)[:90]


def report_lines(plans: List[Plan], stats: Dict[Any, Counter], apply: bool) -> List[str]:
    ls = ["## per source (before -> after counts)", "",
          "| source | restore: will restore | restore: venue moved / no page | audit: will fill | refused (contract / never shorter) |",
          "|---|---|---|---|---|"]
    tot: Counter = Counter()
    for sid in sorted(stats, key=lambda x: (x is None, x)):
        s = stats[sid]
        restore = s["restore_restore"]
        moved = s["restore_moved"] + s["restore_no_page"]
        fill = s["audit_fill"]
        ref = s["restore_refused"] + s["audit_refused"]
        if not (restore or moved or fill or ref):
            continue
        ls.append(f"| {sid} | {restore} | {moved} | {fill} | {ref} |")
        tot.update({"r": restore, "m": moved, "f": fill, "x": ref})
    ls.append(f"| TOTAL | {tot['r']} | {tot['m']} | {tot['f']} | {tot['x']} |")
    ls += ["", "## rows (id, source, field, before -> after, why)", ""]
    for p in sorted(plans, key=lambda p: (p.source_id is None, p.source_id, p.id)):
        if p.status in (FILL, RESTORE) and p.landed:
            for k in PLACE_COLS:
                if k in p.landed:
                    ls.append(f"- [{p.mode}] #{p.id} src {p.source_id} {p.name!r} {k}: {_fmt(p.before.get(k))} "
                              f"-> {_fmt(p.landed[k])} :: {p.why}")
        elif p.status in (MOVED, NO_PAGE, REFUSED):
            tag = {"moved": "venue moved - not restored", "no_page": "no page text - not restored",
                   "refused": "refused"}[p.status]
            ls.append(f"- [{p.mode}] #{p.id} src {p.source_id} {p.name!r} {tag}: stored venue {_fmt(p.before.get('venue_name'))!r} "
                      f"city {_fmt(p.before.get('city'))!r} :: {p.why}")
    return ls


def _read_row(db, cid: int) -> Optional[dict]:
    rows = db.supabase.table("conferences").select("*").eq("id", cid).limit(1).execute().data or []
    return dict(rows[0]) if rows else None


def apply_plans(plans: List[Plan], db=None, label: Optional[str] = None, out: Callable[[str], None] = print) -> Dict[Any, dict]:
    """Write the plans source by source inside the mass-change brake (R8). Each row is re-read right before its write and
    skipped when a column of the patch no longer holds the value the plan read (compare-and-swap in the tool: the braked write
    path, database.update_conference, takes no `expected`; database.patch_conference has the CAS but is not staged by the
    brake). The contract judges the write again and takes the holding-table copy of every replaced value."""
    if db is None:
        import database as db
    run_id = label or f"repair-venue-detail-{datetime.now(timezone.utc):%Y%m%d}"
    res: Dict[Any, dict] = {}
    by_source: Dict[Any, List[Plan]] = defaultdict(list)
    for p in plans:
        if p.writes:
            by_source[p.source_id].append(p)
    for sid in sorted(by_source, key=lambda x: (x is None, x)):
        todo = by_source[sid]
        r = res.setdefault(sid, {"staged": 0, "skipped": 0, "held": 0, "written": 0, "braked": []})
        db.brake_begin(sid, writer=WRITER, run_id=run_id, include_tools=True)
        try:
            for p in todo:
                try:
                    fresh = _read_row(db, p.id)
                    if fresh is None or any((fresh.get(k) or None) != (p.row.get(k) or None) for k in p.patch):
                        r["skipped"] += 1
                        out(f"  #{p.id}: row changed since read - skipped")
                        continue
                    db.update_conference(p.id, dict(p.patch), ctx=db.tool_context(TOOL, sid, corpus=p.corpus), existing=fresh)
                    r["staged"] += 1
                except Exception as e:  # noqa: BLE001 - one row never stops the source
                    logger.error(f"#{p.id}: write failed ({type(e).__name__})")
                    r["skipped"] += 1
        finally:
            rep = db.brake_end() or {}
        r["braked"] = [b for b in rep.get("braked") or []]
        r["held"] = sum(b.get("held", 0) for b in r["braked"])
        for ln in rep.get("lines") or []:
            out("  " + ln)
        for p in todo:                                             # what really landed (staged rows are written at brake_end)
            now = _read_row(db, p.id) or {}
            if p.landed and all((now.get(k) or None) == (v or None) for k, v in p.landed.items()):
                r["written"] += 1
    return res


def applied_lines(applied: Dict[Any, dict]) -> List[str]:
    ls = ["## applied (per source, inside the brake)", "", "| source | written (verified by re-read) | held by the brake (field changes) | skipped |",
          "|---|---|---|---|"]
    for sid, r in sorted(applied.items(), key=lambda kv: (kv[0] is None, kv[0])):
        ls.append(f"| {sid} | {r['written']} | {r['held']} | {r['skipped']} |")
    if any(r["held"] for r in applied.values()):
        ls.append("held rows: approve per source and field with tools/held_changes.py")
    return ls


# ------------------------------------------------------------------------------------------------ cli
def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--restore", action="store_true", help="restore fuller venues / cities from the holding table")
    ap.add_argument("--audit", action="store_true", help="fill live venues that are less detailed than their own page")
    ap.add_argument("--source", type=int, action="append", help="restrict to a source id (repeatable)")
    ap.add_argument("--run-id", action="append", help="restrict --restore to holding-table copies of this run id (repeatable)")
    ap.add_argument("--since", default=SINCE_DEFAULT, help="holding-table copies removed on / after this date (default 2026-12-11)")
    ap.add_argument("--no-fetch", action="store_true", help="never fetch a live page (stored page text only)")
    ap.add_argument("--fetch-limit", type=int, default=80)
    ap.add_argument("--report", default=None, help="also write the printout to this markdown file")
    ap.add_argument("--apply", action="store_true", help="write (needs DATA_CONTRACT_SOURCES=all); dry run otherwise")
    args = ap.parse_args(argv)
    if args.apply and (os.environ.get(dc.ENV_SWITCH) or "").strip().lower() != "all":
        print(f"refused: --apply needs {dc.ENV_SWITCH}=all (the production value: the contract path with its holding-table "
              f"copies must be the one taken); it is {(os.environ.get(dc.ENV_SWITCH) or '(unset)')!r}", file=sys.stderr)
        return 2
    both = not args.restore and not args.audit
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    import database
    buf: List[str] = []

    def out(s: str) -> None:
        print(s)
        buf.append(s)

    out(f"# VP4 repair_venue_detail ({'APPLY' if args.apply else 'dry run'}) {datetime.now(timezone.utc):%Y-%m-%d %H:%M}Z  "
        f"modes: {'restore' if args.restore or both else ''}{' + ' if both else ''}{'audit' if args.audit or both else ''}")
    run(database.supabase, restore=args.restore or both, audit=args.audit or both, source_ids=set(args.source) if args.source else None,
        run_ids=args.run_id, since=args.since, fetch=not args.no_fetch, fetch_limit=args.fetch_limit, apply=args.apply, db=database,
        out=out)
    if args.report:
        Path(args.report).write_text("\n".join(buf) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
