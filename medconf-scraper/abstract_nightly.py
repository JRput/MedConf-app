"""The nightly abstract step: THE reader and writer of abstract status / deadline / note for every live conference and
workshop (courses have none; community entries keep what the contributor typed).

  read      opens the organiser pages of tonight's events (each event weekly; daily when new or near its deadline), labels
            every date on them (extractors/abstract_reader.py) and decides (extractors/abstract_step.py). Saves nothing.
  save      a new, changed or removed deadline is saved only when Claude Haiku reads the same from the same text
            (haiku_agrees); anything else stays as stored and is listed as held. Too many dates of one source changing in
            one night = none of them is saved (the brake) and the job goes red. Old values are copied to data_quarantine.
  approved  saves a reviewed list (abstract_approved.json) once: rows that no longer hold the listed old values are skipped.

  python abstract_nightly.py read --shard 0/4 --out parts/0.jsonl     # add --all for every event, --sources 60,86 for some
  python abstract_nightly.py save --parts parts [--dry-run]
  python abstract_nightly.py approved abstract_approved.json [--dry-run]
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
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from datetime import date

COLS = ("id,source_id,conference_name,start_date,end_date,event_type,source_url,booking_url,organiser_url,abstract_open,abstract_deadline,"
        "abstract_deadline_note,abstract_opens,abstract_opens_text,created_at")
OPENS = ("abstract_opens", "abstract_opens_text")
SKIP_SOURCES = {90, 105, 1000}          # AUA and DDW refuse automated readers (paused 22 Dec 2026); community entries are not scraped
SECONDS_PER_EVENT = 90
DATE_CHANGES = ("added", "changed", "removed")                 # need Haiku's agreement
QUIET_CHANGES = ("note", "note_removed", "kept_past")          # no date moves
OPENS_CHANGES = ("added", "changed")                           # an opening day or its wording: Haiku's agreement too
HAIKU_STOP_USD = 0.50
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
    from extractors import EXTRACTOR_REGISTRY
    courses = [str(i) for i, x in EXTRACTOR_REGISTRY.items() if getattr(x, "COURSE_ABSTRACTS", False)]   # societies whose courses take posters
    rows = _get("conferences", {"select": COLS, "archived": "eq.false", "order": "id",
                                "or": f"(event_type.in.(conference,workshop),and(event_type.eq.course,source_id.in.({','.join(courses) or 0})))"})
    by = defaultdict(list)
    for r in rows:
        if r["source_id"] in active and r["source_id"] not in SKIP_SOURCES:
            by[r["source_id"]].append({**r, "society": active[r["source_id"]].get("society")})
    return by


def due(ev, today):
    """Is this event read tonight? Everything once a week; nightly while it is new, within two weeks before (three days after)
    its deadline, or waiting for submission to open."""
    def days(v):
        try:
            return (date.fromisoformat(str(v)[:10]) - today).days
        except ValueError:
            return None
    made, left, opens = days(ev.get("created_at")), days(ev.get("abstract_deadline")), days(ev.get("abstract_opens"))
    return (ev["id"] % 7 == today.toordinal() % 7 or (made is not None and made >= -3) or (left is not None and -3 <= left <= 14)
            or (opens is not None and opens >= -14 and not ev.get("abstract_open")))


def run_source(sid, rows, stop_at):
    """Every event of one source, one page at a time (never two requests to one site at once)."""
    logging.disable(logging.CRITICAL)
    from playwright.sync_api import sync_playwright
    import robots_gate
    from extractors import EXTRACTOR_REGISTRY, abstract_reader as R, abstract_step, discovery, http_fetch
    from extractors.base import HUMAN_CHECK_HOSTS
    # hosts whose terms bar automated reading, and booking platforms that ask for a human check
    forbidden = (*getattr(EXTRACTOR_REGISTRY.get(sid), "FORBIDDEN_HOSTS", ()), *HUMAN_CHECK_HOSTS)
    own_part = getattr(EXTRACTOR_REGISTRY.get(sid), "abstract_page", None)              # one page of dates for every meeting of a society
    mapped = getattr(EXTRACTOR_REGISTRY.get(sid), "ABSTRACT_LINKS", None)               # the menu word its dates are kept under
    agent = None if getattr(EXTRACTOR_REGISTRY.get(sid), "OWN_NAME", False) else http_fetch.DEFAULT_USER_AGENT       # None = the browser's own name
    out, cache, misses = [], {}, 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()

        def words(html):
            return len(R._ev.text_from_html(R._ev.main_html(html)).split()) if html else 0

        def shown_page(url):
            """The page as a visitor sees it: opened in the browser until its text stops growing (esmo.org fills in its
            dates a second or two after loading). (final url, html) or None."""
            ctx = browser.new_context(user_agent=agent)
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
            if any(host == h or host.endswith("." + h) for h in forbidden) or not robots_gate.allowed(url):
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
            rec["stored"] = {k: ev.get(k) for k in ("abstract_open", "abstract_deadline", "abstract_deadline_note", *OPENS)}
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
                        if not g or g[0] == "refused":
                            return None
                        return (g[0], own_part(ev, g[0], g[1]), *g[2:]) if own_part and g[1] else g
                    mine = own_part(ev, own[0], own[1]) if own_part else own[1]      # several years on one page: only what is about this meeting
                    res, pages = abstract_step.find_and_read(ev, mine, own[0], fetch, **({"mapped": mapped} if mapped else {}))
                whole = not why and words(own[1]) >= 30
                what, fields = abstract_step.decide({**rec["stored"], "start_date": ev["start_date"]}, res, whole)
                opens, days = abstract_step.decide_opens(rec["stored"], res, whole)
                rec.update(what=what, new=fields, opens=opens, new_opens=days, opens_line=res.opens_line, opens_url=res.opens_url, status=res.status, line=res.line, line_url=res.url, held=res.held,
                           not_read=why or ("" if whole else "page almost empty"), pages=[p.url for p in pages],
                           mentions=[(m.day.isoformat(), m.kind, m.subject, m.problem, m.line[:160]) for m in res.mentions
                                     if m.subject or m.day.isoformat() == str(rec["stored"]["abstract_deadline"])][:25])
                if rec["what"] in DATE_CHANGES or opens in OPENS_CHANGES:
                    rec["excerpt"] = excerpt(R, pages)
            except Exception as e:  # noqa: BLE001
                rec.update(what="kept_unread", new=rec["stored"], not_read=f"{type(e).__name__}: {str(e)[:120]}", pages=[])
            rec["seconds"] = round(time.time() - t0, 1)
            out.append(_scrub(json.loads(json.dumps(rec, default=str))))
        browser.close()
    return sid, out


def excerpt(R, pages, limit=9000):
    """The lines around abstract words and dates of the pages read (what Haiku sees)."""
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


def read(a):
    k, n = map(int, a.shard.split("/"))
    today, by = date.today(), load_events()
    if a.sources:
        by = {s: r for s, r in by.items() if str(s) in a.sources.split(",")}
    live = {s: len(r) for s, r in by.items()}
    by = {s: [e for e in r if a.all or due(e, today)] for s, r in by.items()}
    order = sorted((s for s in by if by[s]), key=lambda s: -len(by[s]))
    load, mine = [0] * n, []
    for s in order:                                      # biggest source first, always to the emptiest part
        i = load.index(min(load))
        load[i] += len(by[s])
        if i == k:
            mine.append(s)
    print(f"part {a.shard}: {len(mine)} sources, {sum(len(by[s]) for s in mine)} events", flush=True)
    failed, stop_at = [], time.time() + a.minutes * 60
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
            fh.writelines(json.dumps({**r, "live": live[sid]}) + "\n" for r in recs)
            fh.flush()
            print(f"source {sid}: {dict(Counter(r['what'] for r in recs))} {sum(r['seconds'] for r in recs):.0f}s", flush=True)
    if failed:
        sys.exit(f"sources not read: {failed}")


def haiku_agrees(rec, h, today):
    """'' when Haiku's reading of the same text backs the change, else why it is held. `h`: extractors.abstract_haiku.ask().
      changed  the same new date
      added    the same date; for a date already past, "closed" is enough
      removed  any answer that is not the stored date"""
    if h.get("status") in ("error", "not_asked", None):
        return "Haiku did not answer"
    said, new = h.get("deadline") or h.get("said"), rec["new"].get("abstract_deadline")
    if rec["what"] == "removed":
        return "Haiku reads the stored date as the deadline" if said == rec["stored"]["abstract_deadline"] else ""
    if said == new or (rec["what"] == "added" and not said and h["status"] == "closed" and new < today.isoformat()):
        return ""
    return f"Haiku reads {said or h['status']}"


def haiku_agrees_opens(rec, h):
    """The same for the opening: the same day, or "not open yet, no day given" for the organiser's words."""
    if h.get("answer") in ("error", "not_asked", None):
        return "Haiku did not answer"
    want = rec["new_opens"]["abstract_opens"]
    if (h["opens"] == want) if want else (h["answer"] == "later"):
        return ""
    return f"Haiku reads {h['opens'] or h['answer']}"


def _show_opens(tag, r, why=""):
    o, w = (d["abstract_opens"] or d["abstract_opens_text"] for d in (r["stored"], r["new_opens"]))
    print(f"{tag} opens {r['id']} {r.get('society')} | {r['conference_name']} | {o!r} -> {w!r}{' | ' + why if why else ''} | "
          f"{r.get('opens_line')!r} {r.get('opens_url') or r.get('url')}", flush=True)


def braked(recs):
    """Sources where too many stored dates would be replaced or removed in one run: a misread page layout, not news."""
    n = Counter(r["source_id"] for r in recs if r["what"] in ("changed", "removed"))
    live = {r["source_id"]: r.get("live") or 0 for r in recs}
    return {s for s, c in n.items() if c > max(4, live[s] // 10)}


def _show(tag, r, why=""):
    o, w = r["stored"], r["new"]
    print(f"{tag} {r['id']} {r.get('society')} | {r['conference_name']} | {o['abstract_deadline']} open={o['abstract_open']} "
          f"note={o['abstract_deadline_note']!r} -> {w['abstract_deadline']} open={w['abstract_open']} note={w['abstract_deadline_note']!r}"
          f"{' | ' + why if why else ''} | {r.get('line')!r} {r.get('line_url') or r.get('url')}", flush=True)


def save(a):
    import database
    from extractors import abstract_haiku, abstract_reader as R
    recs = [json.loads(ln) for f in sorted(glob.glob(os.path.join(a.parts, "**", "*.jsonl"), recursive=True)) for ln in open(f)]
    today, n = date.today(), Counter(r["what"] for r in recs)
    print(f"{len(recs)} events read: {dict(n)}")
    if not recs:
        sys.exit("nothing was read")
    ask = [(r, abstract_haiku.ask) for r in recs if r["what"] in DATE_CHANGES]
    ask += [(r, abstract_haiku.ask_opens) for r in recs if r.get("opens") in OPENS_CHANGES]
    answers, budget = {}, abstract_haiku.Budget(HAIKU_STOP_USD)
    if ask:
        import anthropic
        client = anthropic.Anthropic(max_retries=3)

        def one(job):
            r, fn = job
            try:
                return (r["id"], fn), fn(client, budget, R, r, r["excerpt"], today)
            except Exception as e:  # noqa: BLE001
                return (r["id"], fn), {"status": "error", "answer": "error", "refused": type(e).__name__}
        with ThreadPoolExecutor(6) as ex:
            answers = dict(ex.map(one, ask))
    stop, done = braked(recs), Counter()
    for r in recs:
        if not a.dry_run:            # open questions from the readers this step replaced
            for f in database.ABSTRACT_FIELDS:
                database.clear_contract_flag(r["id"], f, r["source_id"])
        new, said = {}, []
        late = haiku_agrees_opens(r, answers[r["id"], abstract_haiku.ask_opens]) if r.get("opens") in OPENS_CHANGES else ""
        if late and r["what"] in QUIET_CHANGES and "opens" in (r["stored"]["abstract_deadline_note"] or "").lower():
            r["what"] = "same"      # the opening day is not saved, so the note that gives it stays
        if r["what"] in DATE_CHANGES + QUIET_CHANGES:
            why = ""
            if r["what"] in DATE_CHANGES:
                why = "BRAKE" if r["source_id"] in stop and r["what"] != "added" else haiku_agrees(r, answers[r["id"], abstract_haiku.ask], today)
            if why:
                done["held"] += 1
                _show("HELD", r, why)
            else:
                new.update(r["new"])
                said.append((r["what"], _show))
        if r.get("opens") in (*OPENS_CHANGES, "cleared"):
            if late:
                done["opens held"] += 1
                _show_opens("HELD", r, late)
            else:
                new.update(r["new_opens"])
                said.append((f"opens {r['opens']}", _show_opens))
        if new and (a.dry_run or database.write_abstract_fields(r["id"], new, r["stored"], line=r.get("line") or "", url=r.get("line_url") or r["url"],
                                                                opens_line=r.get("opens_line") or "", opens_url=r.get("opens_url") or r["url"])):
            for what, show in said:
                done[what] += 1
                show(("WOULD SAVE " if a.dry_run else "SAVED ") + what.split()[-1], r)
    print(f"\n{dict(done)}; Haiku read {len(ask)} texts, ${budget.spent:.3f}")
    errors = sum("error" in h.values() or "not_asked" in h.values() for h in answers.values())
    if stop:
        sys.exit(f"BRAKE: too many deadlines would change in sources {sorted(stop)}; none of those was saved")
    if errors:
        sys.exit(f"Haiku did not answer for {errors} events; their stored dates stay")


def approved(a):
    import database
    n = Counter()
    for r in json.load(open(a.file)):
        row = database._read_conference(r["id"]) or {}
        stored = {**{k: row.get(k) for k in database.ABSTRACT_FIELDS}, **r["stored"]}
        ok = a.dry_run or database.write_abstract_fields(r["id"], r["new"], stored, line=r.get("line") or "", url=r.get("url") or "",
                                                         opens_line=r.get("opens_line") or "", opens_url=r.get("opens_url") or "")
        n["saved" if ok else "skipped (already done, or changed since the review)"] += 1
        print("SAVED" if ok else "SKIPPED", r["id"], {k: (stored.get(k), v) for k, v in r["new"].items() if stored.get(k) != v}, flush=True)
    print(dict(n))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("read")
    p.add_argument("--shard", default="0/1")
    p.add_argument("--sources")
    p.add_argument("--all", action="store_true")
    p.add_argument("--out", required=True)
    p.add_argument("--minutes", type=float, default=60)
    p.add_argument("--workers", type=int, default=4)
    p.set_defaults(run=read)
    p = sub.add_parser("save")
    p.add_argument("--parts", required=True)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(run=save)
    p = sub.add_parser("approved")
    p.add_argument("file")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(run=approved)
    a = ap.parse_args()
    a.run(a)


if __name__ == "__main__":
    main()
