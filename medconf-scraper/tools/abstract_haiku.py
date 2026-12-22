"""TEST: can Claude Haiku settle what the abstract reader could not? It reads ONLY the text already fetched by the dry run
(no browsing) and saves nothing. Stops at --stop dollars.

  python -m tools.abstract_haiku --key --out out/key.jsonl                       # the hand-checked events: how good is it?
  python -m tools.abstract_haiku --results reports/abstracts/x/results.jsonl --out out/leftovers.jsonl
"""
import argparse
import gzip
import json
import os
import sys
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from tools.abstract_key_test import DIR, _judge, _module, _reader

MODEL, IN_USD, OUT_USD = "claude-haiku-5-5", 0.10 / 1e6, 0.50 / 1e6
PROMPT = """You read a medical event's web pages and report its MAIN abstract submission deadline.
Event: {name}
Event dates: {start} to {end}. Today: {today}.

Rules:
- Only this event and this edition. Pages may list other events or other years: ignore those.
- The main deadline is the one for ordinary abstracts / posters / papers. Late-breaking, trials in progress, symposium or session
  proposals, awards, videos, notification, registration, poster upload and editing dates are NOT the main deadline.
- An extended deadline replaces the earlier one.
- Copy `line` exactly from the text: the line that carries the date (or, with no date, the line that states the status).
- If the text does not say, answer "none". Never guess.

Status: "open" (submission is open now), "closed" (it has ended), "not_open_yet" (the text says it will open later), "none".
Answer with JSON only: {{"status": "...", "deadline": "YYYY-MM-DD" or null, "line": "..."}}

TEXT:
{text}"""


class Budget:
    def __init__(self, stop):
        self.stop, self.spent, self.lock = stop, 0.0, threading.Lock()

    def ok(self):
        return self.spent < self.stop - 0.02

    def add(self, u):
        with self.lock:
            self.spent += u.input_tokens * IN_USD + u.output_tokens * OUT_USD


def _norm(s):
    return " ".join(str(s or "").lower().split())


def ask(client, budget, R, ev, text, today):
    if not budget.ok():
        return {"status": "not_asked", "deadline": None, "line": ""}
    r = client.messages.create(model=MODEL, max_tokens=4000, output_config={"effort": "low"}, messages=[{"role": "user", "content": PROMPT.format(
        name=ev["conference_name"], start=ev["start_date"], end=ev.get("end_date"), today=today, text=text)}])
    budget.add(r.usage)
    raw = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    try:
        a = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
    except ValueError:
        return {"status": "none", "deadline": None, "line": "", "refused": "no answer"}
    # the same proof the reader needs: the line is on the page and carries that date, before the event
    line, day, why = a.get("line") or "", R._ev._as_date(a.get("deadline")), ""
    at = _norm(text).find(_norm(line)) if line else -1
    if a.get("status") != "none" and at < 0:
        why = "its line is not on the page"
    if day and not why:
        near = _norm(text)[max(0, at - 120):at + len(_norm(line)) + 120]
        start = R._ev._as_date(ev["start_date"])
        if not any((mo, d) == (day.month, day.day) and y in (None, day.year) for y, mo, d, *_ in R._scan(near)):
            why = "the date is not beside its line"
        elif start and not 0 < (start - day).days <= R.MAX_LEAD_DAYS:
            why = "the date does not fit the event"
    if why:
        return {"status": "none", "deadline": None, "line": line, "refused": why, "said": a.get("deadline")}
    status = a.get("status")
    if day:
        status = "closed" if day < today else ("open" if status in ("closed", "none") else status)
    return {"status": status, "deadline": day and day.isoformat(), "line": line}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", action="store_true")
    ap.add_argument("--results")
    ap.add_argument("--out", required=True)
    ap.add_argument("--stop", type=float, default=2.0)
    a = ap.parse_args()
    R = _reader()
    from tools.abstract_dryrun import excerpt
    jobs = []
    if a.key:
        today = date(2026, 12, 22)
        by = defaultdict(list)
        for p in json.load(open(os.path.join(DIR, "pages_index.json"))):
            if p.get("file"):
                with gzip.open(os.path.join(DIR, "pages", p["file"]), "rt", errors="replace") as fh:
                    by[p["event_id"]].append(R.Page(p.get("final_url") or p["url"], fh.read()))
        for e in json.load(open(os.path.join(DIR, "key.json")))["events"]:
            jobs.append(({**e, "conference_name": e["name"]}, excerpt(R, by[e["id"]])))
    else:
        today = date.today()
        jobs = [(r, r["excerpt"]) for r in map(json.loads, open(a.results)) if r.get("excerpt")]
    import anthropic
    client, budget = anthropic.Anthropic(max_retries=3), Budget(a.stop)

    def one(j):
        ev, text = j
        try:
            g = ask(client, budget, R, ev, text, today) if text.strip() else {"status": "none", "deadline": None, "line": ""}
        except Exception as e:  # noqa: BLE001
            g = {"status": "error", "deadline": None, "line": "", "refused": f"{type(e).__name__}"}
        return {"id": ev["id"], "conference_name": ev["conference_name"], "haiku": g, "judged": _judge(ev, g) if a.key else None,
                "truth": ev["truth"]["main_deadline"] if a.key else None, "reader": None if a.key else {k: ev.get(k) for k in ("what", "stored", "new", "held")}}

    with ThreadPoolExecutor(6) as ex:
        rows = list(ex.map(one, jobs))
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with open(a.out, "w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)
    print(f"{len(rows)} events, ${budget.spent:.3f}", dict(Counter(r["judged"] or r["haiku"]["status"] for r in rows)))


if __name__ == "__main__":
    sys.exit(main())
