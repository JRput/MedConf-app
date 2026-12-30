"""Claude Haiku's second reading of an event's abstract deadline, for abstract_nightly.py. It sees only the text the reader
already fetched (no browsing), and an answer counts only when its line is on the page and carries its date."""
import json
import threading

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


OPENS_PROMPT = """You read a medical event's web pages and report when its MAIN abstract submission opens (or opened).
Event: {name}
Event dates: {start} to {end}. Today: {today}.

Rules:
- Only this event and this edition. Pages may list other events or other years: ignore those.
- The main submission is the one for ordinary abstracts / posters / papers. The opening of late-breaking abstracts, awards,
  session proposals, registration or the congress itself is NOT it.
- Copy `line` exactly from the text: the line that carries the date (or, with no date, the line that says it will open).
- If the text does not say, answer "none". Never guess.

Answer: "date" (the text gives the day it opens or opened), "later" (it is not open yet and the text gives no exact day), "none".
Answer with JSON only: {{"answer": "...", "opens": "YYYY-MM-DD" or null, "line": "..."}}

TEXT:
{text}"""


def ask_opens(client, budget, R, ev, text, today):
    """{"answer": "date" | "later" | "none" | "error" | "not_asked", "opens": ISO day or None}"""
    if not budget.ok():
        return {"answer": "not_asked", "opens": None}
    r = client.messages.create(model=MODEL, max_tokens=4000, output_config={"effort": "low"}, messages=[{"role": "user", "content": OPENS_PROMPT.format(
        name=ev["conference_name"], start=ev["start_date"], end=ev.get("end_date"), today=today, text=text)}])
    budget.add(r.usage)
    raw = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
    try:
        a = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
    except ValueError:
        return {"answer": "none", "opens": None}
    day = R._ev._as_date(a.get("opens"))
    if a.get("answer") not in ("date", "later") or _norm(a.get("line")) not in _norm(text) or not a.get("line"):
        return {"answer": "none", "opens": None}
    return {"answer": "date" if day else "later", "opens": day and day.isoformat()}
