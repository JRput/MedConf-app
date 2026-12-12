"""Shape fingerprint library (Brief F6): notice when a website changes instead of failing quietly.

Each scrape of a source should produce one fingerprint: shells found, detail pages parsed / failed, sessions parsed, the
table-header signatures its parsers saw, how many events had each field filled, plus free-form stats (freshness
due/done/deferred, ai_due/ai_done/ai_deferred, pager flags). `alarms()` compares the fingerprint with the source's
previous nights and names what looks like a layout change. Storage goes through `accuracy_store` (the only writer).

How scraper.py should wire it (a later ticket does this, nothing here imports scraper.py):

    from shape import ShapeRecorder, LayoutUnknown
    rec = ShapeRecorder(source_id)                      # once per source per run
    rec.add_shells(len(shells))                         # after the listing walk (Phase A)
    # per event, around the detail extraction (Phase B):
    try:
        row = extract_detail(...)
        rec.detail_parsed(row)                          # counts the parse + every non-empty field of `row`
    except LayoutUnknown as e:                          # a parser met a layout it does not know: it RAISES, not []
        rec.detail_failed(str(e))                       # counted + logged per row, the run continues
    rec.add_sessions(len(sessions))                     # course hubs: sessions parsed
    rec.note_header(" | ".join(th_texts))               # in a parser, for every table whose header it read
    rec.pager_seen_but_zero_rows(page_url)              # parser saw a pager (e.g. pager__item--last) but parsed 0 rows
    rec.set_stat("freshness_due", 40); rec.set_stat("ai_deferred", 3)   # budgets: due/done/deferred
    alarms = rec.store(run_id, client)                  # end of the source; returns the alarm list (and writes it)
    # alarms != [] means: log ERROR naming the page and turn this source's run red (the caller decides how).

Alarm codes (strings in source_shape_runs.alarms):
    shells_drop:<now>/<median>                  shells fell > 30 % below the 7-night median
    sessions_drop:<now>/<median>                sessions fell > 30 % below the median
    sessions_zero:<median>                      sessions went to 0 where the median was > 0
    new_header_signature:<signature>            a table-header signature never seen in the history
    pager_seen_but_zero_rows:<page>             a parser reported a pager with 0 rows parsed

Rationale for min_history=3: with fewer than 3 earlier nights a median is one or two data points (a single blocked
night would make the next good night look like a surge, or the reverse), so the DROP rules wait for 3 nights; the
never-seen-header and pager rules need no baseline apart from at least one earlier night for the header rule.
"""
from __future__ import annotations

import logging
import re
import statistics
from typing import Any, Iterable, Optional, Sequence

logger = logging.getLogger("shape")

DROP_FRACTION = 0.30     # shells / sessions fall that raises an alarm (> 30 %)
HISTORY_NIGHTS = 7
MIN_HISTORY = 3
MIN_MEDIAN_FOR_DROP = 3  # a median of 1-2 shells moving by one is not a layout change


class LayoutUnknown(Exception):
    """Raised by a parser that meets a page/table layout it does not recognise, instead of returning an empty
    result. The caller catches it per row, logs it and counts it (`ShapeRecorder.detail_failed`)."""


def normalise_header(signature: Any) -> str:
    """Canonical form of a header signature: lower-case, words only, joined by ' | ' cells when a list/tuple is given.
    `["Date", "Course", "Venue"]` and `"date | course | venue"` give the same string."""
    if isinstance(signature, (list, tuple)):
        cells = [re.sub(r"[^a-z0-9]+", " ", str(c).lower()).strip() for c in signature]
        return " | ".join(c for c in cells if c)
    parts = re.split(r"\s*\|\s*", str(signature))
    cells = [re.sub(r"[^a-z0-9]+", " ", p.lower()).strip() for p in parts]
    return " | ".join(c for c in cells if c)


class ShapeRecorder:
    """Per-source, per-run counters. Cheap, no I/O until `store()`."""

    def __init__(self, source_id: int):
        self.source_id = int(source_id)
        self.shells = 0
        self.details_parsed = 0
        self.details_failed = 0
        self.sessions_parsed = 0
        self.fields_filled: dict[str, int] = {}
        self.header_signatures: set[str] = set()
        self.stats: dict[str, Any] = {}
        self.pager_pages: list[str] = []
        self.failures: list[str] = []          # first few failure messages (not stored; for logging)

    # ---- counters
    def add_shells(self, n: int) -> None:
        self.shells += max(0, int(n))

    def detail_parsed(self, row: Optional[dict] = None) -> None:
        """One detail page parsed. Pass the extracted row to count its non-empty fields."""
        self.details_parsed += 1
        if row:
            self.add_fields(row)

    def detail_failed(self, message: str = "") -> None:
        self.details_failed += 1
        if message and len(self.failures) < 5:
            self.failures.append(str(message)[:200])
        logger.error("shape: source %s detail failed: %s", self.source_id, str(message)[:200])

    def add_sessions(self, n: int) -> None:
        self.sessions_parsed += max(0, int(n))

    def add_fields(self, row: dict) -> None:
        for k, v in row.items():
            if v is None or v == "" or v == [] or v == {}:
                continue
            self.fields_filled[k] = self.fields_filled.get(k, 0) + 1

    def note_header(self, signature: Any) -> None:
        s = normalise_header(signature)
        if s:
            self.header_signatures.add(s)

    def pager_seen_but_zero_rows(self, page: str = "") -> None:
        """A parser saw a pager (e.g. `pager__item--last`) on `page` but parsed 0 rows from it."""
        self.pager_pages.append(str(page)[:200] or "?")
        logger.error("shape: source %s pager seen but 0 rows parsed on %s", self.source_id, page or "?")

    def set_stat(self, key: str, value: Any) -> None:
        self.stats[key] = value

    def add_stat(self, key: str, n: int = 1) -> None:
        self.stats[key] = self.stats.get(key, 0) + n

    # ---- output
    def snapshot(self) -> dict:
        stats = dict(self.stats)
        if self.pager_pages:
            stats["pager_seen_but_zero_rows"] = list(dict.fromkeys(self.pager_pages))[:10]
        return {"shells": self.shells, "details_parsed": self.details_parsed, "details_failed": self.details_failed,
                "sessions_parsed": self.sessions_parsed, "header_signatures": sorted(self.header_signatures),
                "fields_filled": dict(self.fields_filled), "stats": stats}

    def store(self, run_id: str, client=None, *, dry_run: bool = False, history: Optional[list] = None) -> list[str]:
        """Compute the alarms against the stored history and write the row (through accuracy_store). Returns the
        alarm list. `history` can be passed to skip the read (tests)."""
        from accuracy_store import Store, shape_history
        snap = self.snapshot()
        if history is None:
            history = shape_history(client, self.source_id, HISTORY_NIGHTS, exclude_run_id=run_id) if client else []
        found = alarms(snap, history)
        if found and is_unreachable_run(snap):
            # OB-T1: the site answered with server errors tonight - what changed is the site's availability, not its layout.
            # The would-be alarms are recorded in stats (`alarms_unreachable`), never raised as a layout change.
            snap["stats"]["alarms_unreachable"] = list(found)
            logger.warning("shape: source %s run unreachable (server errors); not a layout change: %s",
                           self.source_id, "; ".join(found))
            found = []
        for a in found:
            logger.error("shape alarm: source %s: %s", self.source_id, a)
        Store(client, dry_run=dry_run).insert_shape_run(Store.shape_row(run_id, self.source_id, snap, found))
        return found


# --------------------------------------------------------------------- the pure alarm function

def _median(values: Sequence[float]) -> float:
    return float(statistics.median(values)) if values else 0.0


def _num(row: dict, key: str) -> Optional[float]:
    v = row.get(key)
    return float(v) if isinstance(v, (int, float)) else None


def is_unreachable_run(row: dict) -> bool:
    """OB-T1: a fingerprint (snapshot / stored row) of a run whose status was 'unreachable' (server errors)."""
    return str(((row or {}).get("stats") or {}).get("status") or "") == "unreachable"


def alarms(current: dict, history: Iterable[dict], *, min_history: int = MIN_HISTORY) -> list[str]:
    """Pure. `current` = a ShapeRecorder.snapshot() (or a source_shape_runs row); `history` = earlier nights (newest
    first or any order; only the first HISTORY_NIGHTS are used). Returns alarm codes (see module docstring).
    OB-T1 (Level 2): nights recorded as unreachable are no baseline; when some of tonight's detail reads met a server error
    (stats.details_unreachable) the sessions median is scaled to the share of reads that were parsed."""
    hist = [h for h in history if not is_unreachable_run(h)][:HISTORY_NIGHTS]
    out: list[str] = []
    cur_stats = current.get("stats") or {}
    unreach = cur_stats.get("details_unreachable") if isinstance(cur_stats.get("details_unreachable"), (int, float)) else 0
    parsed = _num(current, "details_parsed") or 0.0
    read_share = (parsed / (parsed + unreach)) if unreach and (parsed + unreach) > 0 else 1.0

    shells_hist = [x for x in (_num(h, "shells") for h in hist) if x is not None]
    if len(shells_hist) >= min_history:
        med = _median(shells_hist)
        now = _num(current, "shells") or 0.0
        if med >= MIN_MEDIAN_FOR_DROP and now < med * (1 - DROP_FRACTION):
            out.append(f"shells_drop:{int(now)}/{med:g}")

    sess_hist = [x for x in (_num(h, "sessions_parsed") for h in hist) if x is not None]
    if len(sess_hist) >= min_history:
        med = _median(sess_hist) * read_share
        now = _num(current, "sessions_parsed") or 0.0
        if med > 0 and now == 0:
            out.append(f"sessions_zero:{med:g}")
        elif med >= MIN_MEDIAN_FOR_DROP and now < med * (1 - DROP_FRACTION):
            out.append(f"sessions_drop:{int(now)}/{med:g}")

    if hist:
        seen: set[str] = set()
        for h in hist:
            seen.update(normalise_header(s) for s in (h.get("header_signatures") or []))
        for sig in sorted({normalise_header(s) for s in (current.get("header_signatures") or [])}):
            if sig and sig not in seen:
                out.append(f"new_header_signature:{sig[:120]}")

    pager = (current.get("stats") or {}).get("pager_seen_but_zero_rows")
    if pager:
        pages = pager if isinstance(pager, (list, tuple)) else [pager]
        out.append("pager_seen_but_zero_rows:" + ",".join(str(p)[:80] for p in pages[:3]))
    return out


# --------------------------------------------------------------------- VP4: venue specificity (owner 2026-12-11, item 5)
# "An alarm when a source's venues get shorter or lose building names." Two signals, both computed from the live rows /
# the holding table by source_health_report (no migration: the metric rides in the source_health payload as the optional
# `venue` object, its history is the previous nights' payloads):
#   * venue_metrics(): of a source's live in-person events with one venue (not online, on-demand, multi-location hubs):
#     named_pct = share whose venue_name is a building / place (not empty, a town, a bare street address, a marker) and
#     median_words = median word count of those names. The alarm compares tonight with the 7-night median.
#   * venue_shortenings(): holding-table copies of venue_name / city written since `since` whose NEW value is a shorter form
#     of the OLD one (a proper subset of its place words) - the direct sign of a shortened venue, per source.
# Level 2 thresholds (recorded in data/README.md "VP4"): rows >= 5; history >= 3 nights; named share down >= 10 points = amber,
# >= 20 = red; median words down >= 15 % = amber, >= 30 % = red; any shortened copy = amber, >= 3 = red.
VENUE_MIN_ROWS = 5
VENUE_NAMED_AMBER = 10.0
VENUE_NAMED_RED = 20.0
VENUE_WORDS_AMBER = 0.15
VENUE_WORDS_RED = 0.30
VENUE_SHORTENED_RED = 3
VENUE_DELIBERATE = {"course_multi_city_parent", "location_marker_venue", "location_online_with_venue", "location_notice_value",
                    "location_venue_moved", "location_city_as_venue", "nulled"}


def venue_population(row: dict) -> bool:
    """A live in-person event with ONE venue (the rows the metric is about)."""
    if row.get("archived") or row.get("is_on_demand") or row.get("schedule_type"):
        return False
    if (row.get("event_format") or "") == "online" or (row.get("location_count") or 0) > 1:
        return False
    return True


def venue_metrics(rows: Iterable[dict]) -> dict:
    """{'n', 'named', 'named_pct', 'median_words'} of one source's live rows (see the block comment). Pure."""
    import location
    pop = [r for r in rows if venue_population(r)]
    named_words: list[int] = []
    for r in pop:
        v = r.get("venue_name")
        if not v or not isinstance(v, str):
            continue
        try:
            plain = (len(re.findall(r"[A-Za-z]", v)) < 3 or location.is_city_as_venue(
                v, city=r.get("city"), region=r.get("region"), country=r.get("country")) or location.is_address_only(v))
        except Exception:  # noqa: BLE001 - an unreadable value counts as not named
            plain = True
        if not plain:
            named_words.append(len(v.split()))
    n = len(pop)
    return {"n": n, "named": len(named_words), "named_pct": round(100.0 * len(named_words) / n, 1) if n else None,
            "median_words": _median(named_words) if named_words else None}


def venue_shortenings(copies: Iterable[dict]) -> dict:
    """{source_id: n} of holding-table copies whose written value is a shorter form of the old one. `copies` = data_quarantine
    rows of table conferences (field venue_name | city, restored_at null). A deliberate removal by a specific rule (online,
    multi-city parent, town-as-venue, a moved venue) is not a shortening. Pure."""
    import location
    out: dict = {}
    for c in copies:
        if c.get("field") not in ("venue_name", "city") or c.get("restored_at") or c.get("reason_code") in VENUE_DELIBERATE:
            continue
        old = c.get("old_value")
        nv = c.get("new_value")
        new = nv.get("written") if isinstance(nv, dict) else None
        if not isinstance(old, str) or not isinstance(new, str) or not old.strip() or not new.strip():
            continue
        ow, nw = location.place_words(old), location.place_words(new)
        shorter = bool(nw) and nw < ow
        if c.get("field") == "venue_name" and not shorter:
            shorter = location.is_address_only(new) and not location.is_address_only(old) and not (nw & ow)
        if shorter:
            out[c.get("source_id")] = out.get(c.get("source_id"), 0) + 1
    return out


def venue_alarms(current: Optional[dict], history: Iterable[dict], shortened: int = 0, *,
                 min_history: int = MIN_HISTORY) -> list[tuple[str, str]]:
    """[(level 'amber' | 'red', text)] for one source. `current` = venue_metrics of tonight; `history` = the metrics of earlier
    nights (any order, the first HISTORY_NIGHTS used; entries without rows are ignored); `shortened` = venue_shortenings count of
    the source. Quiet when there is too little history or too few rows. Pure."""
    out: list[tuple[str, str]] = []
    if shortened:
        out.append(("red" if shortened >= VENUE_SHORTENED_RED else "amber",
                    f"venue_shortened: {shortened} venue / city value(s) replaced by a shorter form in the last 2 days"))
    cur = current or {}
    hist = [h for h in list(history)[:HISTORY_NIGHTS] if (h or {}).get("n", 0) >= VENUE_MIN_ROWS]
    if (cur.get("n") or 0) < VENUE_MIN_ROWS or len(hist) < min_history:
        return out
    named = [h["named_pct"] for h in hist if h.get("named_pct") is not None]
    if len(named) >= min_history and cur.get("named_pct") is not None:
        med = _median(named)
        drop = med - cur["named_pct"]
        if drop >= VENUE_NAMED_AMBER:
            out.append(("red" if drop >= VENUE_NAMED_RED else "amber",
                        f"venue_named_drop: named venues {cur['named_pct']:.0f}% vs median {med:.0f}% (lost building names)"))
    words = [h["median_words"] for h in hist if h.get("median_words")]
    if len(words) >= min_history and cur.get("median_words"):
        med = _median(words)
        if med > 0 and cur["median_words"] < med * (1 - VENUE_WORDS_AMBER):
            out.append(("red" if cur["median_words"] < med * (1 - VENUE_WORDS_RED) else "amber",
                        f"venue_shorter: median venue {cur['median_words']:g} words vs {med:g}"))
    return out
