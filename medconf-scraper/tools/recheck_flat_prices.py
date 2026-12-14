"""Re-check the live prices the remediator's FLAT TEXT readers wrote (ticket EV-P1, 2026-12-14).

Since EV-P1 the remediator stores a price only from a markup fee table, a fee matrix, structured data (JSON-LD offers /
Eventbrite ticket data), a fee image or a LABELLED FEE LINE (remediator/fixers/pricing.labelled_fee_tiers). Prices it
wrote earlier with the two flat text readers (`_text_pricing_sweep`, `_flat_text_price_sweep`) stay stored (owner rule:
a stored value is never removed for missing evidence); this tool finds them and re-checks each once.

1. ATTRIBUTION (evidence, never guessed). A live tier (event not archived; written_by NULL or 'remediator') is attributed
   to a text-sweep reading when a remediator report (reports/remediation/<date>/source-N.json, or the downloaded
   `remediation-reports-*` artifacts of remediator-daily.yml) holds a pricing patch for the same event whose method is a
   text-sweep method (TEXT_SWEEP_METHOD_RE) and the tier's created_at falls inside that run's window
   [run_at - duration_sec - 10 min, run_at + 1 min] (run_at is written when the run ends). A tier matching a patch of
   another method is "other reader"; a tier matching no report is "unattributed" (split by whether its created_at sits
   inside one of the source's scraper runs, scraper_logs).
2. RE-CHECK. The page each attributed tier came from (rebuilt from the patch method: the event's own page, the same-site
   sub-page path, the guessed fees pages fix_pricing tries, or the organiser / booking link on the method's host) is
   fetched ONCE through extractors.http_fetch.fetch_html (robots.txt first via robots_gate; at most 1 request per 2 s per
   host, Crawl-delay honoured), and ONLY the kept readers run on it: markup fee tables (pricing_tables), the fee matrix,
   labelled fee lines, JSON-LD offers / Eventbrite ticket data. Verdict per tier:
     CONFIRMED    a kept reader shows the same amount and currency with a compatible label (one shared word of >= 3
                  letters outside generic fee words, or one label inside the other);
     UNCONFIRMED  the page was read and no kept reader shows it;
     UNREACHABLE  robots.txt disallows the page, the fetch failed / was challenged, or no page could be rebuilt (no_url).
   Never deletes or changes a tier.

Dry run (default): writes nothing; prints the attribution counts and the per-source verdict table. Exit 0 (1 on error).
--apply: FLAGS each event holding an UNCONFIRMED / UNREACHABLE tier through database.record_contract_flag (field
         'pricing_tiers', reason flat_reader_unconfirmed / flat_reader_unreachable, detail = tier ids + method + page);
         an event that already has an open pricing_tiers flag keeps it (not overwritten). Nothing else is written.

Run from medconf-scraper/:
  ./.venv/bin/python tools/recheck_flat_prices.py --reports ../reports/remediation --reports <artifacts dir> \
      [--source N ...] [--limit N] [--no-fetch] [--apply]
"""
from __future__ import annotations

import argparse
import glob
import html as _html
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TOOL = "recheck_flat_prices"
PAGE = 1000
FLAG_FIELD = "pricing_tiers"
REASON_UNCONFIRMED = "flat_reader_unconfirmed"
REASON_UNREACHABLE = "flat_reader_unreachable"
HOST_GAP_S = 2.0
WINDOW_BEFORE = timedelta(minutes=10)
WINDOW_AFTER = timedelta(minutes=1)

# Methods whose tiers came from a flat text reader (fixers.pricing._text_pricing_sweep / explorer._flat_text_price_sweep):
#   text_regex / text_regex_fees_page            fix_pricing -> _text_pricing_sweep (own page / guessed fees page)
#   explorer:tab_text_regex                      own page -> _text_pricing_sweep
#   explorer:subpage_text:<path>                 same-site sub-page -> _text_pricing_sweep
#   explorer:external_text|external_flat:<host>  _external_page_tiers -> text / flat
#   explorer:external_subpage_text...            registration sub-page walk -> _text_pricing_sweep
#   explorer:*nav_text|*nav_flat, *rendered_text|*rendered_flat, ticketing_text_text|ticketing_text_flat
#   promoted:<m>:<sub> with m one of the above   the fixer re-run on the promoted page (step 1 = _text_pricing_sweep)
TEXT_SWEEP_METHOD_RE = re.compile(
    r"^(?:promoted:)?(?:explorer:)?(?:text_regex(?:_fees_page)?|tab_text_regex|"
    r"(?:external_|subpage_|nav_|external_subpage_|ticketing_)*(?:rendered_|nav_|text_)?(?:text|flat))(?::|$)")
DOCUMENT_METHOD_RE = re.compile(r"^(?:explorer:)?(?:.*_)?pdf:")     # labelled + plain-number lines: not separable
GENERIC_WORDS = frozenset({"fee", "fees", "rate", "rates", "price", "prices", "cost", "costs", "the", "and", "for",
                           "per", "ticket", "tickets", "registration"})
FEES_SUFFIXES = ("/fees", "/fees-and-how-to-book", "/registration-and-fees")   # fixers.pricing.fix_pricing step 3


def is_text_sweep_method(method: Optional[str]) -> bool:
    m = str(method or "")
    return bool(TEXT_SWEEP_METHOD_RE.match(m)) and not DOCUMENT_METHOD_RE.match(m)


# ------------------------------------------------------------------------------------------------ reports

def _ts(v: Any) -> Optional[datetime]:
    if not v:
        return None
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def load_patches(dirs: Iterable[str]) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Pricing patches of every remediator report under `dirs`: [{conference_id, method, start, end, report, value}],
    plus coverage stats {files, days}."""
    out, seen, days, files = [], set(), set(), 0
    for d in dirs:
        for f in glob.glob(os.path.join(d, "**", "source-*.json"), recursive=True):
            try:
                rep = json.loads(Path(f).read_text())
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(rep, dict) or "patches_applied" not in rep:
                continue
            end = _ts(rep.get("run_at"))
            if end is None:
                continue
            files += 1
            days.add(end.date().isoformat())
            start = end - timedelta(seconds=float(rep.get("duration_sec") or 0)) - WINDOW_BEFORE
            for p in rep.get("patches_applied") or []:
                if p.get("field") != "pricing" or p.get("conference_id") is None:
                    continue
                key = (p["conference_id"], p.get("method"), end.isoformat())
                if key in seen:
                    continue
                seen.add(key)
                out.append({"conference_id": int(p["conference_id"]), "method": str(p.get("method") or ""),
                            "start": start, "end": end + WINDOW_AFTER, "report": f, "value": p.get("value_after") or ""})
    return out, {"files": files, "days": sorted(days)}


def attribute(tiers: List[Dict[str, Any]], patches: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    """{tier id: patch} for every tier whose created_at sits in a pricing patch's run window for its event. When two
    patches of one event match, a text-sweep one wins only if every match is a text-sweep method (else 'ambiguous')."""
    by_conf: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for p in patches:
        by_conf[p["conference_id"]].append(p)
    out: Dict[int, Dict[str, Any]] = {}
    for t in tiers:
        at = _ts(t.get("created_at"))
        if at is None:
            continue
        hits = [p for p in by_conf.get(t["conference_id"], ()) if p["start"] <= at <= p["end"]]
        if not hits:
            continue
        kinds = {is_text_sweep_method(p["method"]) for p in hits}
        if len(kinds) > 1:
            out[t["id"]] = {**hits[0], "method": "ambiguous:" + "|".join(sorted({p["method"] for p in hits}))}
        else:
            out[t["id"]] = max(hits, key=lambda p: p["end"])
    return out


# ------------------------------------------------------------------------------------------------ page of a reading

def _host(u: Optional[str]) -> str:
    return urlparse(u or "").netloc.lower().removeprefix("www.")


def candidate_urls(method: str, conf: Dict[str, Any]) -> Tuple[List[str], str]:
    """The page(s) a text-sweep reading came from, rebuilt from its method: ([url, ...], how). [] = no_url."""
    src = (conf.get("source_url") or "").split("#")[0]
    m = re.sub(r"^promoted:", "", method)
    m = re.sub(r"^explorer:", "", m)
    kind, _, rest = m.partition(":")
    if method.startswith("promoted:"):
        sub = method.split(":")[-1]
        return ([urljoin(src, sub)] if src and sub.startswith("/") else []), "promoted_subpage"
    if kind in ("text_regex", "tab_text_regex"):
        return ([src] if src else []), "own_page"
    if kind == "text_regex_fees_page":
        if not src:
            return [], "fees_page"
        base = src.split("?")[0].rstrip("/")
        if "rcraiconference.com" in src:
            return [base + "/pages/fees"], "fees_page"
        if "rcgpac" in src:
            return [src.rstrip("/") + "/tickets"], "fees_page"
        return [base + s for s in FEES_SUFFIXES], "fees_page"
    if rest.startswith("/"):
        return ([urljoin(src, rest)] if src else []), "subpage_path"
    if rest:                                             # a host: the organiser / booking link on that host
        urls = [conf[k] for k in ("organiser_url", "booking_url") if conf.get(k) and _host(conf[k]) == _host("//" + rest)]
        if not urls and _host(src) == _host("//" + rest):
            urls = [src]
        return urls[:1], "external_host"
    return [], "unknown"


# ------------------------------------------------------------------------------------------------ fetch

_last_hit: Dict[str, float] = {}


def read_page(url: str) -> Tuple[Optional[str], str]:
    """(html, status) through the production fetch path; robots.txt first; >= HOST_GAP_S between requests to a host."""
    import robots_gate
    from extractors.http_fetch import fetch_html
    try:
        if not robots_gate.allowed(url):
            return None, "robots"
        host = _host(url)
        wait = HOST_GAP_S - (time.monotonic() - _last_hit.get(host, -1e9))
        if wait > 0:
            time.sleep(wait)
        robots_gate.pace(url)
        _last_hit[host] = time.monotonic()
        h = fetch_html(url, timeout=20)
        return (h, "ok") if h else (None, "unreachable")
    except Exception as e:  # noqa: BLE001
        return None, f"unreachable:{type(e).__name__}"


def page_text(html: str) -> str:
    """The explorer's text of a page (scripts/styles out except JSON-LD, tags out, entities in, whitespace collapsed)."""
    t = re.sub(r"<(script|style|noscript)\b(?![^>]*ld\+json)[^>]*>.*?</\1\s*>", " ", html or "", flags=re.S | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", _html.unescape(t)).strip()[:200000]


def kept_reader_tiers(html: str) -> List[Dict[str, Any]]:
    """Every tier the KEPT readers take from a page: markup fee tables, fee matrix, labelled fee lines (collapsed text and
    line text), JSON-LD offers, Eventbrite ticket data. Read-only."""
    from remediator import explorer as ex
    from remediator.fee_matrix import html_to_lines, parse_fee_matrix
    from remediator.fixers.pricing import labelled_fee_tiers
    out: List[Dict[str, Any]] = []
    lines = ""
    try:
        lines = html_to_lines(html)
    except Exception:  # noqa: BLE001
        pass
    for fn in (lambda: ex._plain_table_tiers(html), lambda: parse_fee_matrix(lines),
               lambda: labelled_fee_tiers(page_text(html)), lambda: labelled_fee_tiers(lines),
               lambda: [t for n in ex._ld_event_nodes(html) for t in ex._offer_tiers(n.get("offers"), "Ticket")],
               lambda: ex._eventbrite_inline_tiers(html)):
        try:
            out += [t for t in (fn() or []) if isinstance(t, dict)]
        except Exception:  # noqa: BLE001 - one reader failing never sinks the page
            continue
    return out


def _words(label: str) -> set:
    return {w for w in re.findall(r"[a-z]{3,}", (label or "").lower()) if w not in GENERIC_WORDS}


def labels_compatible(a: str, b: str) -> bool:
    la, lb = re.sub(r"\s+", " ", (a or "").lower()).strip(), re.sub(r"\s+", " ", (b or "").lower()).strip()
    if la and lb and (la in lb or lb in la):
        return True
    return bool(_words(a) & _words(b))


def amount_in_text(price: Any, text: str) -> bool:
    """The stored amount written anywhere in the page text (1,200 / 1200 / 1200.00). False = the static page does not show
    it at all: a JavaScript-rendered page, or a price the page no longer carries."""
    try:
        whole = str(int(round(float(price))))
    except (TypeError, ValueError):
        return False
    flat = re.sub(r"(?<=\d)[,\u202f\u00a0 ](?=\d{3}\b)", "", text or "")
    return re.search(rf"(?<![\d.]){whole}(?![\d])", flat) is not None


def judge(tier: Dict[str, Any], kept: List[Dict[str, Any]]) -> bool:
    """CONFIRMED when a kept-reader tier has the same amount (2 dp) and currency and a compatible label."""
    try:
        amt = round(float(tier.get("price_gbp")), 2)
    except (TypeError, ValueError):
        return False
    cur = (tier.get("currency") or "").upper()
    for k in kept:
        try:
            if round(float(k.get("price_gbp")), 2) != amt:
                continue
        except (TypeError, ValueError):
            continue
        if (k.get("currency") or "").upper() == cur and labels_compatible(tier.get("tier_label"), k.get("tier_label")):
            return True
    return False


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


def read_state(sb):
    confs = {c["id"]: c for c in _paged(sb, "conferences", "id,source_id,conference_name,source_url,organiser_url,booking_url",
                                        lambda q: q.eq("archived", False))}
    tiers = [t for t in _paged(sb, "pricing_tiers", "id,conference_id,tier_label,price_gbp,currency,created_at,written_by")
             if t["conference_id"] in confs]
    runs = defaultdict(list)
    for r in _paged(sb, "scraper_logs", "id,source_id,run_started_at,run_ended_at"):
        a, b = _ts(r.get("run_started_at")), _ts(r.get("run_ended_at"))
        if a and b:
            runs[r.get("source_id")].append((a - timedelta(minutes=1), b + timedelta(minutes=1)))
    return confs, tiers, runs


def open_flags(sb) -> Dict[int, str]:
    try:
        rows = _paged(sb, "contract_flags", "conference_id,field,reason_code", lambda q: q.eq("field", FLAG_FIELD))
    except Exception:  # noqa: BLE001
        return {}
    return {r["conference_id"]: r.get("reason_code") or "" for r in rows}


# ------------------------------------------------------------------------------------------------ main

def build_plan(confs, tiers, runs, patches, sources: Optional[set]) -> Dict[str, Any]:
    cand = [t for t in tiers if t.get("written_by") in (None, "remediator")
            and (not sources or confs[t["conference_id"]].get("source_id") in sources)]
    att = attribute(cand, patches)
    plan = {"candidates": len(cand), "text": [], "document": [], "other": Counter(), "ambiguous": [],
            "unattributed_in_scrape": 0, "unattributed": [], "scraper_written": 0}
    for t in cand:
        conf = confs[t["conference_id"]]
        p = att.get(t["id"])
        if p is None:
            at = _ts(t.get("created_at"))
            in_scrape = t.get("written_by") is None and at is not None and any(
                a <= at <= b for a, b in runs.get(conf.get("source_id"), ()))
            if in_scrape:
                plan["unattributed_in_scrape"] += 1
            else:
                plan["unattributed"].append(t)
            continue
        if p["method"].startswith("ambiguous:"):
            plan["ambiguous"].append((t, p))
        elif is_text_sweep_method(p["method"]):
            plan["text"].append((t, p))
        elif DOCUMENT_METHOD_RE.match(p["method"]):
            plan["document"].append((t, p))
        else:
            plan["other"][re.sub(r":.*", "", re.sub(r"^explorer:", "", p["method"]))] += 1
    return plan


def recheck(plan, confs, limit: Optional[int], fetch: bool) -> List[Dict[str, Any]]:
    """[{tier, patch, conf, verdict, url, why}] for the attributed text-sweep tiers (first `limit` pages)."""
    groups: Dict[Tuple[int, str], List] = defaultdict(list)
    for t, p in plan["text"]:
        groups[(t["conference_id"], p["method"])].append((t, p))
    results, pages_cache, n_pages = [], {}, 0
    for (cid, method), items in sorted(groups.items()):
        conf = confs[cid]
        urls, how = candidate_urls(method, conf)
        kept, url, why, text = None, None, "no_url" if not urls else "", ""
        for u in urls:
            if limit is not None and n_pages >= limit and u not in pages_cache:
                why = "over_limit"
                break
            if u not in pages_cache:
                if not fetch:
                    pages_cache[u] = (None, "not_fetched")
                else:
                    n_pages += 1
                    pages_cache[u] = read_page(u)
            html, st = pages_cache[u]
            url, why = u, st
            if html:
                kept = kept_reader_tiers(html)
                text = page_text(html)
                break
        for t, p in items:
            if why in ("over_limit", "not_fetched"):
                verdict = "NOT_CHECKED"
            elif kept is None:
                verdict = "UNREACHABLE"
            else:
                verdict = "CONFIRMED" if judge(t, kept) else "UNCONFIRMED"
            absent = verdict == "UNCONFIRMED" and not amount_in_text(t.get("price_gbp"), text)
            results.append({"tier": t, "patch": p, "conf": conf, "verdict": verdict, "url": url, "why": why or how,
                            "amount_absent": absent})
    return results


def apply_flags(results: List[Dict[str, Any]], flags: Dict[int, str]) -> Tuple[int, int]:
    """Flag (never change) each event holding an UNCONFIRMED / UNREACHABLE tier. Returns (flagged, kept_existing)."""
    import database as db
    by: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for r in results:
        if r["verdict"] in ("UNCONFIRMED", "UNREACHABLE"):
            by[r["tier"]["conference_id"]].append(r)
    done = kept = 0
    for cid, rs in sorted(by.items()):
        if cid in flags:
            kept += 1
            continue
        sid = rs[0]["conf"].get("source_id")
        reason = REASON_UNCONFIRMED if any(r["verdict"] == "UNCONFIRMED" for r in rs) else REASON_UNREACHABLE
        detail = (f"EV-P1 flat text reader; tiers {sorted(r['tier']['id'] for r in rs)}; method {rs[0]['patch']['method']}; "
                  f"page {rs[0]['url'] or rs[0]['why']}")
        stored = "; ".join(f"{r['tier']['tier_label']} {r['tier']['currency']} {r['tier']['price_gbp']}" for r in rs)
        if db.record_contract_flag(db.tool_context(TOOL, sid), cid, FLAG_FIELD, reason, detail=detail,
                                   stored_value=stored, source_id=sid):
            done += 1
    return done, kept


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--reports", action="append", default=[], help="directory of remediator reports (repeatable)")
    ap.add_argument("--source", type=int, action="append", help="only these source ids")
    ap.add_argument("--limit", type=int, help="fetch at most N pages")
    ap.add_argument("--no-fetch", action="store_true", help="attribution only")
    ap.add_argument("--apply", action="store_true", help="flag unconfirmed / unreachable events (contract_flags)")
    a = ap.parse_args(argv)
    try:
        dirs = a.reports or [str(ROOT.parent / "reports" / "remediation")]
        patches, cov = load_patches(dirs)
        import database as db
        sb = db.supabase
        confs, tiers, runs = read_state(sb)
        plan = build_plan(confs, tiers, runs, patches, set(a.source or ()))
        print(f"reports: {cov['files']} files, {len(cov['days'])} days ({cov['days'][:1]}..{cov['days'][-1:]}), "
              f"{len(patches)} pricing patches")
        print(f"live tiers written_by NULL/'remediator': {plan['candidates']}")
        print(f"  text-sweep (flat reader) attributed: {len(plan['text'])}")
        meth = Counter(re.sub(r"^(?:explorer:)?([a-z_]+).*$", r"\1", p["method"]) for _t, p in plan["text"])
        print(f"    by method: {dict(meth.most_common())}")
        print(f"  document (pdf) reader, not separable: {len(plan['document'])}")
        print(f"  ambiguous (two methods in one window): {len(plan['ambiguous'])}")
        print(f"  other readers: {sum(plan['other'].values())} {dict(plan['other'].most_common())}")
        print(f"  unattributed, inside a scraper run (scraper-written): {plan['unattributed_in_scrape']}")
        print(f"  unattributed, no report covers it: {len(plan['unattributed'])}")
        per_src = Counter(confs[t["conference_id"]].get("source_id") for t, _p in plan["text"])
        print("attributed per source: " + ", ".join(f"{s}:{n}" for s, n in sorted(per_src.items())))
        in_rep = sum(1 for t, p in plan["text"] if (t.get("tier_label") or "")[:40] in (p.get("value") or ""))
        print(f"  of the attributed: label found in the report's patch value: {in_rep} "
              f"(the rest: value truncated in the report, matched by event + run window)")
        un_month = Counter((t.get("written_by") or "NULL", str(t.get("created_at") or "")[:7]) for t in plan["unattributed"])
        print("unattributed by writer/month: " + ", ".join(f"{w} {m}:{n}" for (w, m), n in sorted(un_month.items())))
        un_src = Counter(confs[t["conference_id"]].get("source_id") for t in plan["unattributed"])
        print("unattributed per source: " + ", ".join(f"{s}:{n}" for s, n in sorted(un_src.items())))
        results = recheck(plan, confs, a.limit, not a.no_fetch)
        table: Dict[Any, Counter] = defaultdict(Counter)
        for r in results:
            table[r["conf"].get("source_id")][r["verdict"]] += 1
        cols = ("CONFIRMED", "UNCONFIRMED", "UNREACHABLE", "NOT_CHECKED")
        print("\nsource | " + " | ".join(c.lower() for c in cols))
        tot = Counter()
        for s in sorted(table, key=lambda x: (x is None, x)):
            tot.update(table[s])
            print(f"{s} | " + " | ".join(str(table[s][c]) for c in cols))
        print("total | " + " | ".join(str(tot[c]) for c in cols))
        absent = Counter(r["conf"].get("source_id") for r in results if r.get("amount_absent"))
        if absent:
            print("unconfirmed with the amount absent from the static page (JS-rendered or price changed): "
                  + ", ".join(f"{k}:{v}" for k, v in sorted(absent.items())))
        why = Counter(r["why"] for r in results if r["verdict"] == "UNREACHABLE")
        if why:
            print("unreachable reasons: " + ", ".join(f"{k}:{v}" for k, v in why.most_common()))
        if a.apply:
            done, kept = apply_flags(results, open_flags(sb))
            print(f"\napplied: {done} events flagged ({FLAG_FIELD}); {kept} already flagged, left as they were")
        else:
            print("\ndry run: nothing written")
        return 0
    except Exception as e:  # noqa: BLE001
        print(f"error: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
