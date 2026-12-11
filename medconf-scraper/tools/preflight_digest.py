"""Redacted DIGEST of a contract pre-flight run (tools/contract_preflight.py), safe to upload from a PUBLIC repository.

    cd medconf-scraper && python -m tools.preflight_digest IN_PREFIX OUT_PREFIX

Reads `IN_PREFIX.jsonl` (one record per would-be write / quarantine copy) and `IN_PREFIX.json` (the per-source report) and
writes `OUT_PREFIX.json` + `OUT_PREFIX.md`. Nothing is written to a database; nothing is fetched.

WHAT THE DIGEST HOLDS (a WHITELIST - the digest is built from named fields only, nothing is copied "except" something):
  per source   id, name, status, a one-line error (<= 200 chars), the summary counts (read / unchanged / written / blocked /
               failed / deferred / new rows refused / quarantine copies / flags), reason-code counts;
  per event    id + title, and for the fields in FIELDS (below) every value that would be REMOVED (value -> empty), REPLACED
               (value -> a different value) or ADDED (empty -> value), with before / after and the reason code(s) of the matching
               quarantine copy; pricing tiers (label, amount, currency) that would be deleted / inserted, and "LOSES ALL TIERS"
               when an event had tiers and would have none; the stored_value_kept_unconfirmed / stored_tiers_kept_unconfirmed
               flags (event id, field, reason code).
WHAT IT NEVER COPIES: page text (source_text / main_text / event_page_text rows), descriptions, notes, evidence text, field
  evidence, organiser / contact names, emails, phone numbers, free-text `detail` strings. Every string that is written passes
  through scrub() as a backstop: emails -> [email], phone-number shapes -> [phone].

LEVEL-2 DECISION (recorded): the "before" tier set of an event. Primary source: the per-source report's `tiers.all` (the
  pre-flight's own baseline read of the stored tiers + the would-be result, only events whose price list differs). When the
  report has no entry for an event (older report, or the .json missing), the deleted rows in the .jsonl are taken as the
  stored set (a lower bound: replace_pricing_tiers deletes the whole stored set); such an event is marked
  `before_known: false`. A same-prices / new-evidence swap (the same label + amount + currency deleted and re-inserted) is not a
  change and is not listed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# the ONLY conference columns the digest reports (pricing tiers are handled separately)
FIELDS: Tuple[str, ...] = (
    "cpd_points", "cpd_accredited", "city", "venue_name", "region", "country", "event_format", "start_date", "end_date",
    "abstract_deadline", "abstract_open", "registration_deadline", "is_sold_out", "booking_url", "organiser_url",
    "schedule_type", "archived",
)
PRICING = "pricing_tiers"
FLAG_CODES = ("stored_value_kept_unconfirmed", "stored_tiers_kept_unconfirmed")
FLAGS_TABLE = "contract_flags"
OPS_TABLES = frozenset({"conferences", PRICING, "course_sessions", "course_centres", FLAGS_TABLE})   # others are counted as "other"
MAX_STR = 200
MAX_TITLE = 120

# ----------------------------------------------------------------------------------------------------------------------
# scrub: the backstop. Emails and phone-number shapes in ANY string that reaches the output.
# ----------------------------------------------------------------------------------------------------------------------
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
_PHONES = (
    re.compile(r"(?<![\w+])(?:\+|00)\d{1,3}[\s.\-]?\(?\d{1,5}\)?(?:[\s.\-]?\d{2,5}){2,4}(?!\d)"),          # +44 20 7946 0958 / 0044 ...
    re.compile(r"(?<![\w.])\(?0\d{2,5}\)?[\s.\-]?\d{3,4}[\s.\-]?\d{3,4}(?!\d)"),                           # UK 0207 946 0958 / (01632) 960 123
    re.compile(r"(?<![\w.])0\d{9,10}(?!\d)"),                                                              # 02079460958 / 07700900123
    re.compile(r"(?<![\w.])\(?\d{3}\)?[\s.\-]\d{3}[\s.\-]\d{4}(?!\d)"),                                    # (555) 123-4567 / 555.123.4567
)


def scrub(text: Any) -> Any:
    """Replace emails with [email] and phone-number shapes with [phone]. Non-strings pass through."""
    if not isinstance(text, str):
        return text
    out = _EMAIL.sub("[email]", text)
    for pat in _PHONES:
        out = pat.sub("[phone]", out)
    return out


def scrub_tree(obj: Any) -> Any:
    """scrub() every string (values and dict keys) of a JSON-like structure."""
    if isinstance(obj, str):
        return scrub(obj)
    if isinstance(obj, list):
        return [scrub_tree(x) for x in obj]
    if isinstance(obj, dict):
        return {scrub(k) if isinstance(k, str) else k: scrub_tree(v) for k, v in obj.items()}
    return obj


# ----------------------------------------------------------------------------------------------------------------------
# value helpers
# ----------------------------------------------------------------------------------------------------------------------
def _empty(v: Any) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _norm(v: Any) -> Any:
    """Comparable form: empty -> None, numbers -> float, strings stripped."""
    if _empty(v):
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip()
        return s or None
    return json.dumps(v, sort_keys=True, default=str)


def _short(s: Any, n: int = MAX_STR) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 3] + "..."


def _val(v: Any) -> Any:
    """A whitelisted value for output: scalars as they are, strings single-line / truncated / scrubbed."""
    if _empty(v):
        return None
    if isinstance(v, bool) or isinstance(v, (int, float)):
        return v
    return scrub(_short(v))


def _title(t: Any) -> Optional[str]:
    if _empty(t):
        return None
    return scrub(_short(t, MAX_TITLE))


_CODE = re.compile(r"[^a-z0-9_:.\-]")


def _code(c: Any) -> str:
    """A reason code is a short token; anything else is reduced to one."""
    return _CODE.sub("_", str(c or "").strip().lower())[:60] or "unknown"


def _one_line(s: Any, n: int = MAX_STR) -> Optional[str]:
    if _empty(s):
        return None
    first = str(s).strip().splitlines()[0] if str(s).strip() else ""
    return scrub(_short(first, n)) if first else None


def _num(v: Any) -> Optional[float]:
    try:
        return None if v is None else round(float(v), 2)
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------------------------------------------------------------
# tiers
# ----------------------------------------------------------------------------------------------------------------------
def _tier_key(label: Any, amount: Any, currency: Any) -> Tuple[str, Optional[float], str]:
    return (" ".join(str(label or "").split()).lower(), _num(amount), str(currency or "").upper())


def _tier_out(key: Tuple[str, Optional[float], str], label: Any, reason: Optional[str] = None) -> Dict[str, Any]:
    out: Dict[str, Any] = {"label": scrub(_short(label or key[0], 120)), "amount": key[1], "currency": key[2] or None}
    if reason is not None:
        out["reason"] = reason
    return out


def _tiers_of_json_view(views: Iterable[Dict[str, Any]]) -> List[Tuple[Tuple[str, Optional[float], str], Any]]:
    return [(_tier_key(v.get("label"), v.get("price"), v.get("currency")), v.get("label")) for v in views or []]


def _tiers_of_rows(rows: Iterable[Dict[str, Any]]) -> List[Tuple[Tuple[str, Optional[float], str], Any]]:
    return [(_tier_key(r.get("tier_label"), r.get("price_gbp"), r.get("currency")), r.get("tier_label")) for r in rows or []]


def _multiset_minus(a: List[Tuple[Any, Any]], b: List[Tuple[Any, Any]]) -> List[Tuple[Any, Any]]:
    """Items of a not matched one-for-one by an item of b (keys compared)."""
    remaining = Counter(k for k, _ in b)
    out = []
    for k, label in a:
        if remaining[k] > 0:
            remaining[k] -= 1
        else:
            out.append((k, label))
    return out


# ----------------------------------------------------------------------------------------------------------------------
# reading the pre-flight output
# ----------------------------------------------------------------------------------------------------------------------
def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                out.append(rec)
    return out


def _filter_value(op: Dict[str, Any], col: str) -> Any:
    for f in op.get("filters") or []:
        try:
            name, args = f[0], f[1]
        except (TypeError, IndexError):
            continue
        if name == "eq" and args and args[0] == col and len(args) > 1:
            return args[1]
    return None


class _Conf:
    """What one event does in this run: field before/after, tier lists, reasons."""

    def __init__(self, cid: Any):
        self.cid = cid
        self.title: Optional[str] = None
        self.new_row = False
        self.fields: Dict[str, List[Any]] = {}            # field -> [first old, last new]
        self.row_refused: List[str] = []

    def touch(self, f: str, old: Any, new: Any) -> None:
        if f in self.fields:
            self.fields[f][1] = new
        else:
            self.fields[f] = [old, new]


def digest_source(sid: Any, meta: Dict[str, Any], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    confs: Dict[Any, _Conf] = {}

    def conf(cid: Any) -> _Conf:
        if cid not in confs:
            confs[cid] = _Conf(cid)
        return confs[cid]

    ops_seen: Counter = Counter()
    quarantine_copies = 0
    reason_counts: Counter = Counter()
    field_reasons: Dict[Tuple[Any, str], List[str]] = defaultdict(list)
    tier_reason_by_id: Dict[str, str] = {}
    deleted: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    inserted: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    flags: Dict[Tuple[Any, str, str], Dict[str, Any]] = {}

    for rec in records:
        kind = rec.get("kind")
        if kind == "quarantine":
            quarantine_copies += 1
            code = _code(rec.get("reason_code"))
            reason_counts[code] += 1
            table, cid, field = rec.get("table_name"), rec.get("conference_id"), rec.get("field")
            if table == "conferences":
                if field is None:
                    nv = rec.get("new_value")
                    prop = nv.get("proposed_row") if isinstance(nv, dict) else None
                    c = conf(cid)
                    if prop and isinstance(prop, dict) and not c.title:
                        c.title = _title(prop.get("conference_name"))
                    if code not in c.row_refused:
                        c.row_refused.append(code)
                elif field in FIELDS and code not in field_reasons[(cid, field)]:
                    field_reasons[(cid, field)].append(code)
            elif table == PRICING and isinstance(rec.get("old_value"), dict):
                tier_reason_by_id[str(rec.get("row_id"))] = code
            continue
        if kind != "write":
            continue
        table, op = rec.get("table"), rec.get("op")
        ops_seen[f"{table}.{op}" if table in OPS_TABLES else f"other.{op}"] += 1
        row = rec.get("row") or {}
        if table == "conferences":
            if op in ("insert", "upsert"):
                for r in rec.get("rows") or []:
                    c = conf(r.get("id"))
                    c.new_row = True
                    c.title = c.title or _title(r.get("conference_name"))
                    for f in FIELDS:
                        if not _empty(r.get(f)):
                            c.touch(f, None, r.get(f))
            elif op == "update" and not rec.get("bookkeeping_only"):
                for tgt in rec.get("targets") or []:
                    cid = tgt.get("id")
                    c = conf(cid)
                    if row.get("id") == cid and not c.title:
                        c.title = _title(row.get("title"))
                    for f, pair in (tgt.get("diff") or {}).items():
                        if f in FIELDS and isinstance(pair, list) and len(pair) == 2:
                            c.touch(f, pair[0], pair[1])
        elif table == PRICING:
            if op == "delete":
                for t in rec.get("removed") or []:
                    deleted[t.get("conference_id")].append(t)
            elif op in ("insert", "upsert"):
                for t in rec.get("rows") or []:
                    inserted[t.get("conference_id")].append(t)
        elif table == FLAGS_TABLE and op in ("update", "insert", "upsert"):
            if op == "update":
                payload = rec.get("payload") or {}
                cid, field = _filter_value(rec, "conference_id"), _filter_value(rec, "field")
                items = [{"conference_id": cid, "field": field, "reason_code": payload.get("reason_code")}]
            else:
                items = [{"conference_id": r.get("conference_id"), "field": r.get("field"), "reason_code": r.get("reason_code")}
                         for r in rec.get("rows") or []]
            for it in items:
                if _code(it["reason_code"]) in FLAG_CODES and it["conference_id"] is not None and it["field"]:
                    flags[(it["conference_id"], _code(it["field"]), _code(it["reason_code"]))] = {}
        # every other table (event_page_text, description_backups, source_shape_runs, course_*): counted above, never read.

    # tiers from the report: stored set before, set after (only events whose list differs)
    tiers_all = {t.get("conference_id"): t for t in ((meta.get("tiers") or {}).get("all") or []) if isinstance(t, dict)}
    for t in tiers_all.values():
        c = conf(t.get("conference_id"))
        c.title = c.title or _title(t.get("title"))
    for ku in ((meta.get("stored_tiers_kept_unconfirmed") or {}).get("all") or []):
        if isinstance(ku, dict) and ku.get("conference_id") is not None:
            flags.setdefault((ku["conference_id"], PRICING, "stored_tiers_kept_unconfirmed"), {})
            flags[(ku["conference_id"], PRICING, "stored_tiers_kept_unconfirmed")]["conditions"] = [
                _code(x) for x in ku.get("conditions") or []]
            c = conf(ku["conference_id"])
            c.title = c.title or _title(ku.get("title"))

    field_counts: Dict[str, Counter] = defaultdict(Counter)
    out_confs: List[Dict[str, Any]] = []
    for cid in sorted(set(confs) | set(deleted) | set(inserted), key=lambda x: (x is None, str(type(x)), x if x is not None else 0)):
        c = confs.setdefault(cid, _Conf(cid))
        changes = []
        for f in FIELDS:
            if f not in c.fields:
                continue
            old, new = c.fields[f]
            o, n = _norm(old), _norm(new)
            if o == n:
                continue
            kind = "added" if o is None else ("removed" if n is None else "replaced")
            field_counts[f][kind] += 1
            changes.append({"field": f, "kind": kind, "before": _val(old), "after": _val(new),
                            "reasons": field_reasons.get((cid, f), [])})
        # tiers
        tiers_block = None
        if cid in tiers_all:
            before = _tiers_of_json_view(tiers_all[cid].get("before"))
            after = _tiers_of_json_view(tiers_all[cid].get("after"))
            before_known = True
        else:
            before = _tiers_of_rows(deleted.get(cid, []))
            after = _tiers_of_rows(inserted.get(cid, []))
            before_known = False
            if cid is not None and not (isinstance(cid, int) and cid > 0):
                before, before_known = [], True              # a new row has no stored tiers
        removed_net = _multiset_minus(before, after)
        added_net = _multiset_minus(after, before)
        if removed_net or added_net:
            reason_by_key: Dict[Any, str] = {}
            for t in deleted.get(cid, []):
                k = _tier_key(t.get("tier_label"), t.get("price_gbp"), t.get("currency"))
                reason_by_key.setdefault(k, tier_reason_by_id.get(str(t.get("id")), "no_copy"))
            field_counts[PRICING]["removed"] += len(removed_net)
            field_counts[PRICING]["added"] += len(added_net)
            tiers_block = {
                "removed": [_tier_out(k, lbl, reason_by_key.get(k, "no_copy")) for k, lbl in removed_net],
                "added": [_tier_out(k, lbl) for k, lbl in added_net],
                "before_count": len(before), "after_count": len(after), "before_known": before_known,
                "loses_all_tiers": bool(before) and not after,
            }
        if not (changes or tiers_block or c.row_refused):
            continue
        entry: Dict[str, Any] = {"conference_id": cid, "title": c.title}
        if c.new_row:
            entry["new_row"] = True
        if c.row_refused:
            entry["row_refused"] = c.row_refused
        if changes:
            entry["changes"] = changes
        if tiers_block:
            entry["tiers"] = tiers_block
        out_confs.append(entry)

    out_flags = []
    for (cid, field, code), extra in sorted(flags.items(), key=lambda kv: (str(kv[0][0]), kv[0][1], kv[0][2])):
        f = {"conference_id": cid, "field": field, "reason_code": code}
        if extra.get("conditions"):
            f["conditions"] = extra["conditions"]
        out_flags.append(f)

    reads = meta.get("reads") or {}
    kept_flags = [x for x in (meta.get("flags") or []) if isinstance(x, str)]
    summary = {
        "read": reads.get("rows_read"), "unchanged": reads.get("unchanged"), "written": reads.get("written"),
        "blocked": reads.get("blocked"), "failed": reads.get("failed"), "deferred": reads.get("deferred"),
        "new_rows_refused": reads.get("rejected_new_rows"),
        "quarantine_copies": meta.get("quarantine_copies", quarantine_copies), "flags": len(kept_flags),
    }
    return {
        "source_id": sid,
        "source_name": _title(meta.get("source_name")),
        "status": _code(meta.get("status")) if meta.get("status") else None,
        "error": _one_line(meta.get("error") or meta.get("error_details")),
        "summary": summary,
        "flags": [f for f in (_safe_flag(x) for x in kept_flags) if f],
        "reason_counts": dict(sorted(reason_counts.items())),
        "field_counts": {f: {k: field_counts[f].get(k, 0) for k in ("removed", "replaced", "added")}
                         for f in (*FIELDS, PRICING) if f in field_counts},
        "conferences": out_confs,
        "kept_unconfirmed": out_flags,
        "ops_seen": dict(sorted(ops_seen.items())),
    }


_FLAG_TEMPLATES = (re.compile(r"^would (?:lose|refuse|blank) \d+/\d+ = \d+% of [\w ()'\-]{1,60}$"),
                   re.compile(r"^\d+/\d+ = \d+% of the reads were blocked / failed / degraded"),)


def _safe_flag(text: str) -> Optional[str]:
    """Only the pre-flight's own numeric flag sentences pass (whitelist); the free-text tail of a status flag is dropped."""
    t = text.strip()
    if t.startswith("run status "):
        m = re.match(r"^run status ('[\w\-]{1,40}')", t)
        return f"run status {m.group(1)}" if m else "run status"
    for pat in _FLAG_TEMPLATES:
        if pat.match(t):
            return scrub(_short(t))
    return None


# ----------------------------------------------------------------------------------------------------------------------
# build + render
# ----------------------------------------------------------------------------------------------------------------------
def build_digest(report: Optional[Dict[str, Any]], records: List[Dict[str, Any]]) -> Dict[str, Any]:
    report = report or {}
    by_source: Dict[Any, List[Dict[str, Any]]] = defaultdict(list)
    for r in records:
        by_source[r.get("source_id")].append(r)
    metas = [s for s in report.get("sources") or [] if isinstance(s, dict)]
    seen = {m.get("source_id") for m in metas}
    for sid in by_source:                                           # records of a source the .json does not list
        if sid not in seen:
            metas.append({"source_id": sid})
    sources = [digest_source(m.get("source_id"), m, by_source.get(m.get("source_id"), [])) for m in metas]
    totals: Dict[str, Counter] = defaultdict(Counter)
    loses = 0
    for s in sources:
        for f, c in s["field_counts"].items():
            for k, v in c.items():
                totals[f][k] += v
        loses += sum(1 for c in s["conferences"] if (c.get("tiers") or {}).get("loses_all_tiers"))
    return {
        "stamp": re.sub(r"[^0-9A-Za-z_.:\-]", "", str(report.get("stamp")))[:40] if report.get("stamp") else None,
        "contract_version": scrub(_short(report.get("contract_version"), 40)) if report.get("contract_version") else None,
        "redaction": "whitelisted fields only; page content, free text and contacts are never copied; emails and phones scrubbed",
        "sources": sources,
        "totals": {"sources": len(sources), "events_losing_all_tiers": loses,
                   "field_counts": {f: dict(c) for f, c in sorted(totals.items())}},
    }


def _fmt(v: Any) -> str:
    return "(empty)" if v is None else str(v).replace("|", "\\|")


def render_markdown(d: Dict[str, Any]) -> str:
    L = [f"# Contract pre-flight digest {d.get('stamp') or ''}".rstrip(), ""]
    L.append(f"Contract version `{d.get('contract_version')}`. Redacted digest: {d['redaction']}.")
    L.append("")
    L.append("| source | status | read | unchanged | written | blocked | failed | deferred | new rows refused | quarantine copies | flags |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for s in d["sources"]:
        m = s["summary"]
        L.append(f"| {s['source_id']} {_fmt(s.get('source_name'))} | {s.get('status')} | " + " | ".join(
            _fmt(m.get(k)) for k in ("read", "unchanged", "written", "blocked", "failed", "deferred", "new_rows_refused",
                                     "quarantine_copies", "flags")) + " |")
    L.append("")
    for s in d["sources"]:
        L.append(f"## Source {s['source_id']} {s.get('source_name') or ''}".rstrip())
        L.append("")
        L.append(f"Status `{s.get('status')}`." + (f" Error: {s['error']}" if s.get("error") else ""))
        for f in s["flags"]:
            L.append(f"- FLAG: {f}")
        if s["reason_counts"]:
            L.append("Reason codes: " + ", ".join(f"{k} {v}" for k, v in s["reason_counts"].items()))
        L.append("")
        if s["field_counts"]:
            L.append("| field | removed | replaced | added |")
            L.append("|---|---|---|---|")
            for f, c in s["field_counts"].items():
                L.append(f"| {f} | {c['removed']} | {c['replaced']} | {c['added']} |")
            L.append("")
        for c in s["conferences"]:
            head = f"- #{c['conference_id']} {_fmt(c.get('title'))}" + (" (NEW ROW)" if c.get("new_row") else "")
            if (c.get("tiers") or {}).get("loses_all_tiers"):
                head += " - **LOSES ALL TIERS**"
            L.append(head)
            if c.get("row_refused"):
                L.append(f"  - row refused: {', '.join(c['row_refused'])}")
            for ch in c.get("changes") or []:
                why = f" [{', '.join(ch['reasons'])}]" if ch["reasons"] else ""
                L.append(f"  - {ch['field']} {ch['kind']}: {_fmt(ch['before'])} -> {_fmt(ch['after'])}{why}")
            t = c.get("tiers")
            if t:
                L.append(f"  - tiers {t['before_count']} -> {t['after_count']}" + ("" if t["before_known"] else " (before set from deletes only)"))
                for x in t["removed"]:
                    L.append(f"    - deleted: {_fmt(x['label'])} {_fmt(x['amount'])} {_fmt(x['currency'])} [{x['reason']}]")
                for x in t["added"]:
                    L.append(f"    - inserted: {_fmt(x['label'])} {_fmt(x['amount'])} {_fmt(x['currency'])}")
        if s["kept_unconfirmed"]:
            L.append("")
            L.append("Stored values kept unconfirmed (nothing removed):")
            for k in s["kept_unconfirmed"]:
                L.append(f"- #{k['conference_id']} {k['field']}: {k['reason_code']}"
                         + (f" ({', '.join(k['conditions'])})" if k.get("conditions") else ""))
        L.append("")
    return "\n".join(L) + "\n"


def write_digest(in_prefix: Path, out_prefix: Path) -> Dict[str, str]:
    jl, js = Path(f"{in_prefix}.jsonl"), Path(f"{in_prefix}.json")
    if not jl.exists() and not js.exists():
        raise FileNotFoundError(f"neither {jl} nor {js} exists")
    records = load_jsonl(jl) if jl.exists() else []
    report = None
    if js.exists():
        try:
            report = json.loads(js.read_text(encoding="utf-8"))
        except ValueError:
            report = None
    digest = scrub_tree(build_digest(report, records))
    out_prefix.parent.mkdir(parents=True, exist_ok=True)
    out_js, out_md = Path(f"{out_prefix}.json"), Path(f"{out_prefix}.md")
    out_js.write_text(json.dumps(digest, indent=1, ensure_ascii=False), encoding="utf-8")
    out_md.write_text(scrub(render_markdown(digest)), encoding="utf-8")
    return {"json": str(out_js), "md": str(out_md)}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Redacted digest of a contract pre-flight run (safe for a public artifact).")
    ap.add_argument("in_prefix", help="pre-flight output prefix (reads <prefix>.jsonl and <prefix>.json)")
    ap.add_argument("out_prefix", help="digest output prefix (writes <prefix>.json and <prefix>.md)")
    args = ap.parse_args(argv)
    try:
        paths = write_digest(Path(args.in_prefix), Path(args.out_prefix))
    except FileNotFoundError as e:
        print(f"preflight_digest: {e}", file=sys.stderr)
        return 2
    print("digest:", paths)
    return 0


if __name__ == "__main__":
    sys.exit(main())
