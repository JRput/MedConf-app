"""DRY RUN of the abstract reader on every live conference and workshop. Reads the database with GET requests only, reads the
organiser pages, writes a results file. There is no save step in this tool.

  python -m tools.abstract_dryrun --shard 0/8 --out out/shard0.jsonl      # one part of the sources
  python -m tools.abstract_dryrun --merge out --out reports/abstracts/x   # one list of every change + summary
"""
import argparse
import glob
import json
import logging
import os
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
COLS = ("id,source_id,conference_name,start_date,end_date,event_type,source_url,booking_url,organiser_url,abstract_open,abstract_deadline,"
        "abstract_deadline_note")
SKIP_SOURCES = {90, 105, 1000}          # AUA and DDW refuse automated readers (paused 22 Dec 2026); community entries are not scraped
SECONDS_PER_EVENT = 90
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def _scrub(x):
    """No e-mail address leaves the run (the repository is public)."""
    if isinstance(x, str):
        return _EMAIL.sub("[email]", x)
    if isinstance(x, list):
        return [_scrub(v) for v in x]
    return {k: _scrub(v) for k, v in x.items()} if isinstance(x, dict) else x


def _get(table, params):
    import httpx
    base, key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_KEY"]
    out, step = [], 1000
    while True:
        r = httpx.get(f"{base}/rest/v1/{table}", params=params, timeout=60,
                      headers={"apikey": key, "Authorization": f"Bearer {key}", "Range": f"{len(out)}-{len(out) + step - 1}"})
        r.raise_for_status()
        got = r.json()
        out += got
        if len(got) < step:
            return out


def load_events():
    active = {s["id"]: s for s in _get("scraper_sources", {"select": "id,society,active", "active": "eq.true", "order": "id"})}
    rows = _get("conferences", {"select": COLS, "archived": "eq.false", "event_type": "in.(conference,workshop)", "order": "id"})
    by = defaultdict(list)
    for r in rows:
        if r["source_id"] in active and r["source_id"] not in SKIP_SOURCES:
            by[r["source_id"]].append({**r, "society": active[r["source_id"]].get("society")})
    return by


FORBIDDEN = {"dukpc.diabetes.org.uk"}    # diabetes_uk.py FORBIDDEN_HOSTS: its terms bar automated reading


def run_source(sid, rows, stop_at):
    """Every event of one source, one page at a time (never two requests to one site at once)."""
    logging.disable(logging.CRITICAL)
    from playwright.sync_api import sync_playwright
    import robots_gate
    from extractors import abstract_reader as R, abstract_step, discovery, http_fetch
    out, cache, misses = [], {}, 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()

        def words(html):
            return len(R._ev.text_from_html(R._ev.main_html(html)).split()) if html else 0

        def shown_page(url):
            """The page as a visitor sees it: opened in the browser until its text stops growing (esmo.org fills in its
            dates a second or two after loading). (final url, html) or None."""
            ctx = browser.new_context(user_agent=http_fetch.DEFAULT_USER_AGENT)
            try:
                tab = ctx.new_page()
                tab.goto(url, wait_until="load", timeout=30000)
                html, n = "", -1
                for _ in range(9):
                    tab.wait_for_timeout(1000)
                    html = tab.content()
                    if words(html) == n and n >= 60 and _ >= 2:
                        break
                    n = words(html)
                return None if http_fetch.looks_like_challenge(html) else (tab.url, html)
            except Exception:  # noqa: BLE001
                return None
            finally:
                ctx.close()

        def load(url, own=False):
            url = url.split("#")[0]
            if url in cache:
                return cache[url]
            host = R._host(url)
            if any(host == h or host.endswith("." + h) for h in FORBIDDEN) or not robots_gate.allowed(url):
                cache[url] = ("refused",)
                return cache[url]
            robots_gate.pace(url)
            got = None
            if re.search(r"(?i)\.pdf(?:$|\?)", url):
                data = discovery._fetch_bytes(url, 20.0)
                text = discovery._pdf_text(data) if data else ""
                got = (url, "", text) if text else None
            else:
                html = http_fetch.fetch_html(url, browser=page, timeout=20.0)
                final = http_fetch._attempt.get("landed_url") or http_fetch._attempt.get("final_url") or url
                if own or words(html) < 200:              # what the visitor sees: the page after its scripts have run
                    shown = shown_page(url)
                    if shown and words(shown[1]) > (0.8 if own else 1) * words(html):
                        final, html = shown
                got = (final, html) if html else None
            cache[url] = got
            return got

        for ev in rows:
            url = next((u for u in (ev.get("source_url"), ev.get("booking_url")) if str(u or "").startswith("http")), None)
            rec = {k: ev.get(k) for k in ("id", "source_id", "society", "conference_name", "start_date", "end_date")}
            rec["url"] = url
            rec["stored"] = {k: ev.get(k) for k in ("abstract_open", "abstract_deadline", "abstract_deadline_note")}
            t0 = time.time()
            try:
                if time.time() > stop_at:
                    raise TimeoutError("source time budget used up")
                if misses >= 3:
                    raise TimeoutError("site not answering (3 pages in a row)")
                own = load(url, own=True) if url else None
                misses = 0 if own else misses + 1
                why = "" if own and own[0] != "refused" else ("robots.txt or terms" if own else "page did not load")
                if why:
                    res, pages = R.AbstractRead(), []
                else:
                    def fetch(u):
                        if time.time() - t0 > SECONDS_PER_EVENT:
                            return None
                        g = load(u)
                        return None if not g or g[0] == "refused" else g
                    res, pages = abstract_step.find_and_read(ev, own[1], own[0], fetch)
                whole = not why and words(own[1]) >= 30
                what, fields = abstract_step.decide({**rec["stored"], "start_date": ev["start_date"]}, res, whole)
                rec.update(what=what, new=fields, status=res.status, line=res.line, line_url=res.url, held=res.held,
                           not_read=why or ("" if whole else "page almost empty"), pages=[p.url for p in pages],
                           mentions=[(m.day.isoformat(), m.kind, m.subject, m.problem, m.line[:160]) for m in res.mentions
                                     if m.subject or m.day.isoformat() == str(rec["stored"]["abstract_deadline"])][:25])
                if leftover(rec):
                    rec["excerpt"] = excerpt(R, pages)
            except Exception as e:  # noqa: BLE001
                rec.update(what="kept_unread", new=rec["stored"], not_read=f"{type(e).__name__}: {str(e)[:120]}", pages=[])
            rec["seconds"] = round(time.time() - t0, 1)
            out.append(_scrub(json.loads(json.dumps(rec, default=str))))
        browser.close()
    return sid, out


def leftover(rec):
    """Events the reader could not settle: a conflict or an untrusted date, a stored date it cannot find, or abstract dates
    on the page without a result. These, and only these, go to the Haiku test."""
    return bool(rec.get("held")) or rec["what"] in ("added", "changed", "removed", "kept_conflict", "kept_past", "kept_unproven") \
        or (rec["status"] in ("none", "open") and not rec["new"].get("abstract_deadline")
            and (rec["status"] == "open" or any(m[1] in ("deadline", "other", "notification") for m in rec["mentions"])))


def excerpt(R, pages, limit=9000):
    """The lines around abstract words and dates of the pages read (what Haiku would see)."""
    parts = []
    for p in pages:
        lines, _h, title = R._page_lines(p)
        keep = set()
        for i, ln in enumerate(lines):
            if re.search(r"abstract|submi|call for|deadline|poster", ln, re.I):
                keep.update(range(max(0, i - 2), min(len(lines), i + 4)))
        body = "\n".join(lines[i][:300] for i in sorted(keep))[:limit // 2]
        if body:
            parts.append(f"PAGE {p.url}\nTITLE {title[:150]}\n{body}")
    return "\n\n".join(parts)[:limit]


def merge(folder, out):
    recs = [json.loads(ln) for f in sorted(glob.glob(os.path.join(folder, "**", "*.jsonl"), recursive=True)) for ln in open(f)]
    recs.sort(key=lambda r: (r["source_id"], r["id"]))
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "results.jsonl"), "w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in recs)
    n = Counter(r["what"] for r in recs)
    md = [f"# Abstract reader dry run\n\n{len(recs)} events, nothing saved.\n", "| result | events |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in n.most_common()]
    md.append(f"\nLeft for Haiku: {sum('excerpt' in r for r in recs)}\n\nNot read: " + ", ".join(
        f"{k} {v}" for k, v in Counter(str(r["source_id"]) for r in recs if r["what"] == "kept_unread").most_common()))
    for k in ("changed", "removed", "added", "kept_unproven", "kept_conflict", "kept_past", "note", "note_removed"):
        md.append(f"\n## {k}\n")
        for r in recs:
            if r["what"] == k:
                o, w = r["stored"], r["new"]
                md.append(f"- {r['id']} {r['society']} | {r['conference_name']} | starts {r['start_date']}\n"
                          f"  - now: {o['abstract_deadline']} open={o['abstract_open']} note={o['abstract_deadline_note']!r}\n"
                          f"  - new: {w['abstract_deadline']} open={w['abstract_open']} note={w['abstract_deadline_note']!r}\n"
                          f"  - line: {r.get('line')!r} {r.get('held') or ''}\n  - {r.get('line_url') or r['url']}")
    open(os.path.join(out, "report.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md[:16]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", default="0/1")
    ap.add_argument("--sources")
    ap.add_argument("--out", required=True)
    ap.add_argument("--merge")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.merge:
        return merge(a.merge, a.out)
    k, n = map(int, a.shard.split("/"))
    by = load_events()
    if a.sources:
        by = {s: r for s, r in by.items() if str(s) in a.sources.split(",")}
    order = sorted(by, key=lambda s: -len(by[s]))
    load, mine = [0] * n, []
    for s in order:                                      # biggest source first, always to the emptiest part
        i = load.index(min(load))
        load[i] += len(by[s])
        if i == k:
            mine.append(s)
    print(f"part {a.shard}: {len(mine)} sources, {sum(len(by[s]) for s in mine)} events", flush=True)
    failed = []
    stop_at = time.time() + a.minutes * 60
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as fh, ProcessPoolExecutor(a.workers) as ex:
        jobs = {ex.submit(run_source, s, by[s], stop_at): s for s in mine}
        for f in as_completed(jobs):
            try:
                sid, recs = f.result()
            except Exception as e:  # noqa: BLE001
                failed.append(jobs[f])
                print(f"source {jobs[f]} FAILED: {type(e).__name__}: {str(e)[:300]}", flush=True)
                continue
            fh.writelines(json.dumps(r) + "\n" for r in recs)
            fh.flush()
            print(f"source {sid}: {dict(Counter(r['what'] for r in recs))} {sum(r['seconds'] for r in recs):.0f}s", flush=True)
    if failed:
        sys.exit(f"sources not read: {failed}")


if __name__ == "__main__":
    main()
