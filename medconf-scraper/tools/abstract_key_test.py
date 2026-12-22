"""Score extractors/abstract_reader.py against hand-read events (test_fixtures/abstracts). No network, no database.

  python -m tools.abstract_key_test [-v] [--ids 890,899]
  python -m tools.abstract_key_test --holdout --out answers.json      # writes the reader's answers for the blind set
"""
import argparse, gzip, json, os, sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
DIR = os.path.join(ROOT, "test_fixtures", "abstracts")


def _reader():
    """The reader module without the extractors package (which needs a browser library)."""
    import importlib.util as u
    sp = u.spec_from_file_location("abstract_reader", os.path.join(ROOT, "extractors", "abstract_reader.py"))
    m = u.module_from_spec(sp)
    sys.modules["abstract_reader"] = m
    sp.loader.exec_module(m)
    return m


def _run(args):
    ev, idx, folder = args
    m = _reader()
    pages = []
    for p in idx:
        f = os.path.join(DIR, folder, os.path.basename(p["file"] or ""))
        if p.get("file") and os.path.exists(f):
            with gzip.open(f, "rt", errors="replace") as fh:
                pages.append(m.Page(p.get("final_url") or p["url"], fh.read(), link_text=p.get("link_text") or "",
                                    identity=m.LINKED if p.get("parent_file") else m.OWN))
    row = {**ev, "conference_name": ev.get("name") or ev.get("conference_name")}
    r = m.read_abstracts(row, pages, date(2026, 12, 22))
    return ev["id"], {"status": r.status, "deadline": r.deadline and r.deadline.isoformat(), "opens": r.opens and r.opens.isoformat(),
                      "late": r.late_breaking and r.late_breaking.isoformat(), "held": r.held, "line": r.line, "url": r.url,
                      "fields": r.as_fields(),
                      "mentions": [(x.day.isoformat(), x.kind, x.subject, x.problem, x.line[:150]) for x in r.mentions]}


def _load(holdout=False, ids=None):
    pre = "holdout_" if holdout else ""
    rows = json.load(open(os.path.join(DIR, "holdout_rows.json" if holdout else "key.json")))
    rows = rows if isinstance(rows, list) else rows["events"]
    index = json.load(open(os.path.join(DIR, "holdout_index.json" if holdout else "pages_index.json")))
    by = defaultdict(list)
    for p in index if isinstance(index, list) else index["pages"]:
        by[p["event_id"]].append(p)
    rows = [r for r in rows if not ids or r["id"] in ids]
    with ProcessPoolExecutor() as ex:
        return rows, dict(ex.map(_run, [(r, by[r["id"]], pre + "pages") for r in rows]))


def _judge(r, g):
    t = r["truth"]
    status = {"no_call": "none", "unknown": "none"}.get(t["status"], t["status"])
    if g["deadline"] and g["deadline"] != t["main_deadline"]:
        return "WRONG DATE"
    if t["main_deadline"] and r.get("main_deadline_on_saved_pages") is not False and not g["deadline"]:
        return "MISSED"
    if g["status"] != status:
        return "STATUS"
    return "ok date" if g["deadline"] else "ok blank"


def score(ids=None):
    """{event id: (verdict, the reader's answer)}"""
    rows, got = _load(ids=ids)
    return {r["id"]: (_judge(r, got[r["id"]]), got[r["id"]]) for r in rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--ids")
    ap.add_argument("--holdout", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    ids = {int(x) for x in a.ids.split(",")} if a.ids else None
    rows, got = _load(a.holdout, ids)
    if a.out:
        json.dump(got, open(a.out, "w"), indent=1)
    if a.holdout:
        print(len(got), "answers written; no truth here")
        return
    tally = defaultdict(int)
    for r in rows:
        g, t = got[r["id"]], r["truth"]
        res = _judge(r, g)
        tally[res] += 1
        if a.v or not res.startswith("ok"):
            print(f"\n{res}: {r['id']} {r['society']} | {r['name'][:60]} | start {r['start_date']} | was {r['verdict']}"
                  f"\n   truth {t['status']} {t['main_deadline']} ({(r.get('read_line') or '')[:160]!r})"
                  f"\n   got   {g['status']} {g['deadline']} opens={g['opens']} late={g['late']} held={g['held']!r}\n         {g['line'][:200]!r} {g['url'][:90]}")
            if a.ids:
                for x in g["mentions"]:
                    print("     ", x)
    print("\n", dict(tally))


if __name__ == "__main__":
    main()
