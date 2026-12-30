"""The one abstract-deadline reader (Dec 2026). Plan: https://claude.ai/artifact/5zA1YposKntpVYxB2bS93A

read_abstracts(event, pages, today) -> AbstractRead. Pure: the caller fetches the pages; nothing here touches the network
or the database.

How a date becomes the deadline:
  1. every date on the event's pages (main content only: menus, footers and side bars removed) is listed with its own words;
  2. those words give it ONE kind: deadline | opens | late_breaking | side_call | notification | registration | other;
  3. only a `deadline` whose words (or whose heading / page title) speak of abstracts, posters or papers can be the main
     deadline. An extension replaces the date it extends; the end of a range counts, not its start;
  4. it must fit this event (before the start, no more than MAX_LEAD_DAYS ahead of it, the printed weekday right, no other
     edition named beside it), otherwise it is HELD: nothing is stored and the reason is kept;
  5. the status follows from the dates: not_open_yet | open | closed | none.
Nothing proven -> status 'none', no date, no note. A blank is better than a wrong date."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import evidence as _ev

MAX_LEAD_DAYS = 345
OWN, LINKED = "own_page", "linked"

DEADLINE, OPENS, LATE, SIDE, NOTIFY, REGISTRATION, OTHER = (
    "deadline", "opens", "late_breaking", "side_call", "notification", "registration", "other")


@dataclass(frozen=True)
class Page:
    url: str
    html: str = ""
    identity: str = OWN
    text: Optional[str] = None      # plain text (a PDF); used when html is empty
    title: str = ""
    link_text: str = ""


@dataclass(frozen=True)
class DateMention:
    day: date
    kind: str
    line: str
    url: str
    extended: bool = False
    subject: bool = False           # the words beside it (or its heading / page title) speak of abstracts
    yearless: bool = False
    problem: str = ""               # why it cannot be stored ('' = fits this event)


@dataclass
class AbstractRead:
    status: str = "none"            # none | not_open_yet | open | closed
    deadline: Optional[date] = None
    opens: Optional[date] = None
    opens_line: str = ""
    opens_url: str = ""
    opens_text: str = ""            # no date, only words: "in early 2027", "soon", "later"
    late_breaking: Optional[date] = None
    extended: bool = False
    line: str = ""                  # the exact organiser line behind the result
    url: str = ""
    held: str = ""                  # a deadline was found but not trusted: why
    mentions: List[DateMention] = field(default_factory=list)

    def as_fields(self) -> Dict[str, Any]:
        """The status, deadline and note columns (the opening columns: abstract_step.decide_opens). A note is written only
        when it tells the visitor something."""
        note = None
        if self.status == "open" and not self.deadline:
            note = "Abstract submission is open; see the organiser's page for the deadline"
        elif self.status == "closed" and not self.deadline:
            note = "Abstract submission is closed"
        if self.late_breaking and (self.deadline or self.status in ("open", "closed")):
            late = f"Late-breaking abstracts close {_say(self.late_breaking)}"
            note = f"{note}. {late}" if note else late
        return {"abstract_open": self.status == "open",
                "abstract_deadline": self.deadline.isoformat() if self.deadline else None,
                "abstract_deadline_note": note}


def _say(d: date) -> str:
    return f"{d.day} {d.strftime('%B %Y')}"


# ---------------------------------------------------------------- words
_SUBJECT = re.compile(r"\babstracts?\b|\bcalls?\s+for\s+(?:papers|posters|contributions|submissions|cases)\b|"
                      r"\b(?:posters?|papers?|case\s+reports?|e-?posters?)\s+(?:submissions?|competition|deadline)|"
                      r"\bsubmi(?:t|ssion|ssions|tted|tting)\b[^.]{0,60}\b(?:posters?|papers?|case\s+reports?|research)\b", re.I)
_LATE = re.compile(r"\blate[\s-]*break|\bLBAs?\b|\blate\s+abstracts?\b|\bhot[\s-]*topics?\b|\bhotline\b|\bsecond\s+(?:round|call)\b", re.I)
_SIDE = re.compile(r"\bmanuscripts?\s+(?:submissions?|deadline)|\bvolunteer|\bmoderators?\b|\bcalls?\s+for\s+sessions?\b|\btrials?[\s-]+in[\s-]+progress\b|\bsymposi(?:a|um)\b|\bworkshops?\b|\bsession\s+(?:proposals?|submissions?)|"
                   r"\bproposals?\b|\bcourse\s+(?:proposals?|submissions?)|\bvideos?\b|\bawards?\b|\bprizes?\b|\bgrants?\b|"
                   r"\bbursar(?:y|ies)\b|\bfellowships?\b|\bscholarships?\b|\bspecial\s+interest\b|\bsub-?committees?\b|"
                   r"\bpre-?courses?\b|\bspeakers?\b|\bfaculty\b|\breviewers?\b|\bexhibit|\bsponsor", re.I)
# these name ANOTHER call even beside "abstract submission deadline"
_SIDE_CALL = re.compile(r"\bclinical[\s-]+trials?\s+abstracts?\b|\bspecial\s+interest\b|\bSIGs?\b|\bsub-?committees?\b|\bconcurrent\s+sessions?\b|\btrials?[\s-]+in[\s-]+progress\b|"
                        r"\bfor\s+(?:\w+\s+){0,2}members\b|\brandomi[sz]ed\s+controlled\s+trials?\b|\bRCTs?\b", re.I)
_REG_DEADLINE = re.compile(r"\bregist(?:er|ration)\b[^.]{0,40}\bdeadline\b|\bmust\s+(?:be\s+)?regist|\bpresenters?\s+registration\s+(?:clos|deadline)|"
                           r"\bregistered\s+(?:by|before)\b|\b(?:early|registration)\b[^.]{0,30}\brates?\b", re.I)
_EDIT = re.compile(r"\b(?:edit(?:ed)?|modif\w+|amend\w*|chang(?:e|es|ed)|correct(?:ed|ions?))\b|\bwill\s+be\s+complete\b|"
                   r"\bposters?\b[^.]{0,60}\bPDFs?\b", re.I)
_NOTIFY = re.compile(r"\bwill\s+be\s+available\b|\bembargo|\bnotif|\bacceptances?\b|\bdecisions?\b|\boutcomes?\b|\bresults?\b|\bwill\s+be\s+(?:informed|contacted|announced|provided|published|released)|"
                     r"\b(?:accepted|successful)\s+(?:abstracts?|authors?|posters?|presenters?)\b|\bwithdraw|\bupload(?![^.]{0,40}\babstracts?\b)|\bslides?\b|"
                     r"\bpublish|\bpublication\b|\bembargo|\bpresenters?\b|\brevis|\bconfirm\s+(?:\w+\s+){0,3}(?:presentations?|attendance|participation)\b", re.I)
_REG = re.compile(r"\bregist(?:er|ration)\b|\bearly[\s-]*bird\b|\bbook(?:ing)?s?\b|\bhotels?\b|\bhousing\b|\baccommodation\b|"
                  r"\btickets?\b|\bfees?\b|\brates?\b|\bcancel", re.I)
_CLOSE = re.compile(r"\bopen\s+(?:through|thru)\b|\bdeadlines?\b|\bclos(?:e|es|ed|ing)\b|\bdue\b|\buntil\b|\btill\b|\bno\s+later\s+than\b|\blast\s+day\b|"
                    r"\b(?:submit\w*|submissions?|sent|received|entries|uploaded?)\b[^.]{0,80}\b(?:by|before)\b|\bends?\b|\bcut-?off\b", re.I)
_OPEN = re.compile(r"\bopen(?:s|ed|ing)?\b(?!\s+(?:until|till|through|thru)\b)|\bstarts?\b|\blaunch|\bavailable\s+from\b|\bfrom\b\s*$", re.I)
_EXTEND = re.compile(r"\bextend|\bextension\b|\bnew\s+deadline\b|\bnow\s*:\s*$|\bdeadline\s+is\s+now\s*$", re.I)
_CLOSED_SAID = re.compile(
    r"\b(?:abstracts?|posters?|papers?|calls?)\b[^.?!]{0,80}\b(?:is|are|has|have)\b[^.?!]{0,12}\bclosed\b|"
    r"\babstract\s+(?:submissions?|calls?|portal)\s*(?:[:\-–—]\s*)?(?:now\s+)?closed\b|"
    r"\bsubmissions?\s+(?:is|are|have|has)\s+(?:now\s+|been\s+)?closed\b|"
    r"\babstract\s+(?:submission\s+)?deadline\s+has\s+(?:now\s+)?passed\b|\bno\s+longer\s+accepting\s+(?:abstracts|submissions)", re.I)
_OPEN_SAID = re.compile(
    r"\b(?:abstracts?|posters?|papers?|calls?\s+for)\b[^.?!]{0,80}\b(?:is|are)\b[^.?!]{0,8}\bopen\b|"
    r"\babstract\s+submissions?\s*(?:[:\-–—]\s*)?(?:now\s+)?open\b(?!\s*(?:s|ing)\b)|"
    r"\bnow\s+(?:open\s+for|accepting|inviting|welcoming)\s+(?:\w+\s+){0,2}?(?:abstracts?|posters?)", re.I)
_LATER_SAID = re.compile(r"\b(?:abstracts?|posters?|papers?)\b[^.?!]{0,80}\b(?:will\s+(?:be\s+)?open|opens?\s+(?:in|soon|from|on(?!\s+(?:your|a|any)\b))|opening\s+(?:in|soon)|coming\s+soon)\b|"
                         r"\bcall\s+for\s+abstracts?\b[^.?!]{0,60}\b(?:will|opens?\s+in|coming\s+soon)\b", re.I)
_QUESTION = re.compile(r"\?\s*$")
_PREVIOUS = re.compile(r"\b(?:last|previous|past)\s+(?:year|edition|congress|meeting|conference)", re.I)
_WEEKDAY = re.compile(r"\b(mon|tue|wed|thu|fri|sat|sun)(?:s|nes|rs|ur)?(?:day)?\b\.?,?\s*(?:the\s+)?$", re.I)
_WD = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}
_YEAR = re.compile(r"\b(20\d\d)\b")
_CONNECT = re.compile(r"^\W*(?:\d{1,2}[:.]\d{2}\s*(?:am|pm)?\s*)?(?:\(?[A-Z]{2,5}\)?\s*)?\W*(?:-|–|—|to|until|till|through|and)\s*(?:\w+day,?\s*)?$", re.I)
_FILLER = re.compile(r"(?i)\b(?:mon|tues?|wed|thur?s?|fri|sat|sun)\b|\b(?:\d{1,2}[:.]\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm)|midnight|noon|cet|cest|gmt|bst|utc|est|edt|et|pst|pt|hrs?|"
                     r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|the|at|on|time|local|central|european|eastern|pacific)\b")


_GENERIC = re.compile(r"(?i)\b(?:deadlines?|clos(?:e|es|ed|ing)|dates?|extended|extension|new|main|final|first|round|calls?|open(?:s|ing)?|"
                      r"due|until|till|by|end|ends|important|key|is|was|has|been|are|to|for|of|the|on|before|no|later|than|now|and|pm|am|h)\b")


_MONTH_COMMA = re.compile(r"(?i)\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)([a-z]*),(?=\s+\d)")


_TIME_COMMA = re.compile(r"(?i),(?=\s+\d{1,2}(?::\d\d|\.\d\d\s*[ap]\.?m\b|\s*[ap]\.?m\b))")
_BUTTON = re.compile(r"(?i)(?:submit (?:your |an )?)?abstracts?(?: submissions?)?")


def _scan(text: str):
    """evidence.scan_dates, also reading "January, 6th 2027" and "2026-12-31." (same positions in the text). In "October 5,
    11:59 pm" the 11 is an hour, not a second day."""
    text = _TIME_COMMA.sub(";", text)
    return _ev.scan_dates(re.sub(r"(\d{4}-\d\d-\d\d)\.(?!\d)", r"\1 ", _MONTH_COMMA.sub(r"\1\2 ", text)))


def _page_says_it(words: str) -> bool:
    """On an abstracts page a line counts as the abstract deadline only when it names nothing else ("Deadline: 4 March",
    "Submissions close ..."), never "Deadline to confirm attendance"."""
    if re.search(r"\bsubmi(?:t|ssion|ssions)\b", words, re.I):
        return True
    rest = words
    for *_x, s, e in sorted(_scan(words), key=lambda h: -h[3]):
        rest = rest[:s] + " " * (e - s) + rest[e:]
    return not re.findall(r"[A-Za-z]{3,}", _GENERIC.sub(" ", _FILLER.sub(" ", rest)))


def _pick_day(got, clause: str, start: Optional[date]):
    """One printed date may give several readings: a day list ("1-5 February": the last day) or a numeric date
    ("2/12/2027"). Dots are day first; a slash date that fits the event both ways round is not guessed (None)."""
    if len({g[1] for g in got}) == 1:
        return max(got, key=lambda g: g[2])
    txt = clause
    if "." in txt and "/" not in txt:
        return next((g for g in got if re.match(rf"0?{g[2]}\.", txt)), got[0])
    fits = []
    for g in got:
        try:
            d = date(g[0], g[1], g[2]) if g[0] else None
        except ValueError:
            d = None
        if d and (not start or 0 < (start - d).days <= MAX_LEAD_DAYS):
            fits.append(g)
    return fits[0] if len(fits) == 1 else None


def _bare(line: str) -> bool:
    """The line is a date and nothing else that carries meaning ("Friday, 15 January 2027, 23:59 CET")."""
    spans = [(s, e) for *_x, s, e in _scan(line)]
    if not spans:
        return False
    rest = line
    for s, e in sorted(set(spans), reverse=True):
        rest = rest[:s] + " " + rest[e:]
    return len(re.findall(r"[A-Za-z]{2,}", _FILLER.sub(" ", rest))) == 0


def _kind_of(words: str) -> Tuple[Optional[str], bool]:
    """(kind, extended) said by `words`; (None, False) when they say nothing about a date's meaning."""
    if not words.strip():
        return None, False
    ext = bool(_EXTEND.search(words))
    if _REG_DEADLINE.search(words) and not re.search(r"\b(?:submit|upload|send)\s+(?:your|an|the)\s+abstract", words, re.I):
        return REGISTRATION, ext
    if _EDIT.search(words) and not re.search(r"\babstract\s+(?:submission\s+)?(?:deadline|closes)", words, re.I):
        return NOTIFY, ext
    if _LATE.search(words) and _NOTIFY.search(words) and not _CLOSE.search(words):
        return NOTIFY, ext                                           # "Notifications for late-breaking abstracts will be sent on"
    if _LATE.search(words):
        return (OTHER if _OPEN.search(words) and not _CLOSE.search(words) else LATE), ext
    if _NOTIFY.search(words) and not re.search(r"\bsubmission\s+(?:deadline|clos)|\bdeadline\s+(?:for|to)\s+submi|"
                                               r"\babstract\s+(?:submission\s+)?deadline", words, re.I):
        return NOTIFY, ext
    words = re.sub(r"(?i)\babstracts?\s+and\s+(?:session|symposi\w+|workshop)\s+(?=submission)", "abstract ", words)   # one call for both
    if _SIDE_CALL.search(words):
        return SIDE, ext
    if _SIDE.search(words) and not re.search(
            r"\babstract\s+(?:submission\s+)?(?:deadline|clos)|\babstracts?\b[^.]{0,40}\bsubmission\s+deadline", words, re.I):
        return SIDE, ext
    subject = _SUBJECT.search(words)
    if _REG.search(words) and not subject:
        return REGISTRATION, ext
    if ext or _CLOSE.search(words):
        return DEADLINE, ext
    if _OPEN.search(words):
        return OPENS, ext
    return None, ext


def _resolve_year(month: int, day: int, start: Optional[date], today: date) -> Optional[date]:
    """A date printed without a year: the last such day before the event starts (no start known: the next one)."""
    base = start or today + timedelta(days=364)
    for y in (base.year, base.year - 1):
        try:
            d = date(y, month, day)
        except ValueError:
            continue
        if d <= base:
            return d
    return None


def _problem(d: date, words: str, before: str, event: Dict[str, Any], start: Optional[date], yearless: bool) -> str:
    if start:
        if d >= start:
            return "on or after the event's start"
        if (start - d).days > MAX_LEAD_DAYS:
            return "too long before the event (another edition?)"
        years = {start.year, start.year - 1, d.year} | {int(y) for y in _YEAR.findall(str(event.get("conference_name") or ""))}
        if any(int(y) not in years for y in _YEAR.findall(words)):
            return "another year is named beside it"
    if _PREVIOUS.search(words):
        return "speaks of an earlier edition"
    w = _WEEKDAY.search(before)
    if w and _WD[w.group(1).lower()[:3]] != d.weekday():
        return "the printed weekday does not match the date"
    return ""


def _clauses(line: str) -> List[Tuple[int, int]]:
    """Sentence spans of a line (a full stop inside a date or an abbreviation does not end one)."""
    out, a = [], 0
    for m in re.finditer(r"(?<=[a-z\d)])[.!?;]\s+(?=[A-Z(])", line):
        if re.search(r"(?i)\b(?:mon|tues?|wed(?:nes)?|thur?s?|fri|sat(?:ur)?|sun)(?:day)?$", line[a:m.start()]):
            continue                                                 # "Deadline: Monday. December 21, 2026"
        out.append((a, m.end()))
        a = m.end()
    out.append((a, len(line)))
    return out


_HEADING = re.compile(r"(?is)<h([1-6])\b[^>]*>(.*?)</h\1\s*>")


def _page_lines(page: Page) -> Tuple[List[str], Dict[str, int], str]:
    """(main-content lines, the headings among them with their level, the page's title words)"""
    if page.html:
        main = _ev.main_html(page.html)
        text = _ev.text_from_html(main)
        heads = {re.sub(r"\s+", " ", _ev.text_from_html(h)).strip(): int(lv) for lv, h in _HEADING.findall(main)}
        m = re.search(r"(?is)<title[^>]*>(.*?)</title>", page.html)
        title = " ".join([_ev.text_from_html(m.group(1)) if m else "", *_ev.h1_texts(page.html)])
    else:
        text, heads, title = page.text or "", {}, page.title
    lines = [_ev._clean(ln).strip() for ln in text.split("\n")]
    return [ln for ln in lines if re.search(r"\w", ln)], heads, title        # a lone "›" or "|" is not a line


# ---------------------------------------------------------------- which lines are about THIS event
_COMMON = set("""the and for with from into annual meeting meetings congress conference conferences symposium course courses event events
international national european british royal society association college world forum workshop seminar scientific day days study
online virtual hybrid live face webinar summit school academy medical medicine health training education update masterclass
abstract abstracts submission submissions call home""".split())


def _name_words(name: str) -> set:
    words = {w.lower() for w in re.findall(r"[^\W\d_]{3,}", name or "")}
    return (words - _COMMON) or words


def _names_event(text: str, event: Dict[str, Any], start: Optional[date]) -> bool:
    """`text` carries (nearly) all the telling words of the event's name, and no other edition's year."""
    name = str(event.get("conference_name") or "")
    long = re.sub(r"\s*\([A-Z][A-Z0-9]{2,}(?: 20\d\d)?\)", "", name)                    # "European Skull Base Society (ESBS 2027)": the site need not repeat ESBS
    long = long if len(_name_words(long)) > 1 else name
    want, have = _name_words(long), {w.lower() for w in re.findall(r"[^\W\d_]{3,}", text)}
    full = {w.lower() for w in re.findall(r"[^\W\d_]{3,}", long)} - {"and", "the", "for", "with"}

    def enough(words: set) -> bool:
        return bool(words) and len(words & have) >= math.ceil(0.75 * len(words))

    short = re.match(r"\s*([A-Z]{4,})(?:\s+20\d\d)?\s*[:\-–]", name)                   # "VITALS 2027: Vascular Innovations ..."
    # a name that is little more than an acronym ("EMTA conference 2027") is also met as "EMTA 2027"
    acronym = re.search(r"\b([A-Z]{3,})\b", name)
    short_form = bool(acronym and start and len(want) <= 1 and re.search(rf"\b{acronym.group(1)}\W{{0,3}}(?:20)?{start.year % 100}\b", text))
    if not (enough(want) and (len(want) > 2 or enough(full))) and not short_form and not (short and short.group(1) in text):
        return False
    years = {int(y) for y in _YEAR.findall(text)}
    return not years or not start or bool(years & {start.year, start.year - 1})


def _host(url: str) -> str:
    return re.sub(r"^www\.", "", re.sub(r"^\w+://", "", url).split("/")[0].lower())


def _path(url: str) -> str:
    return re.sub(r"^\w+://[^/]*", "", url).split("?")[0].split("#")[0].rstrip("/").lower()


def _own_site(page: Page, event: Dict[str, Any], start: Optional[date]) -> bool:
    """A site made for this event: its home page (or /en, /2027) names the event, or its address is the event's short name
    and year (pros2027.org for "PROS 2027 Congress", whose pages are all titled after the society)."""
    acronym = re.search(r"\b([A-Z]{3,})\b", str(event.get("conference_name") or ""))
    if acronym and start and not _path(page.url) and _host(page.url).split(".")[0] == f"{acronym.group(1)}{start.year}".lower():
        return True
    return bool(re.fullmatch(r"(?:/(?:[a-z]{2}|20\d\d|home|index\.\w+))*", _path(page.url))) \
        and _names_event(_page_lines(page)[2], event, start)


def _scope(page: Page, event: Dict[str, Any], start: Optional[date]) -> set:
    """Indexes of the lines of a page shared by several events that speak of THIS one: the section under a heading that names
    it, or the lines from its name down to the next event's date."""
    lines, heads, _t = _page_lines(page)
    end = _ev._as_date(event.get("end_date")) or start
    keep: set = set()
    hits = [i for i, line in enumerate(lines) if len(line) <= 250 and _names_event(line, event, start)]
    hits = [i for i in hits if lines[i] in heads] or hits
    for i in hits:
        line = lines[i]
        level = heads.get(line)
        for j in range(i, len(lines)):
            if j > i and level and heads.get(lines[j], 9) <= level:
                break
            if j > i and not level and start and _other_event_date(lines[j], start, end):
                break
            keep.add(j)
    return keep


def _dated_block(page: Page, event: Dict[str, Any], start: Optional[date]) -> Optional[set]:
    """A submission site that lists several meetings by place and dates ("Tallinn, Estonia / 14 - 15 May 2027 / Deadline /
    01 April 2027"): the lines from this event's own dates down to the next meeting's. None = not such a list."""
    lines = _page_lines(page)[0]
    ranges = {i: {(y, mo, d) for y, mo, d, *_ in _scan(ln)} for i, ln in enumerate(lines) if _bare(ln)}
    ranges = {i: days for i, days in ranges.items() if len(days) > 1}
    own = [i for i, days in ranges.items() if start and (start.year, start.month, start.day) in days]
    if not own or len(own) == len(ranges):
        return None
    return {j for i in own for j in range(i, min([k for k in ranges if k > i] or [len(lines)]))}


def _other_event_date(line: str, start: date, end: date) -> bool:
    if len(line) > 200 or _kind_of(line)[0]:
        return False
    days = [_resolve_year(mo, d, end, end) if y is None else date(y, mo, d) for y, mo, d, *_ in _scan(line)]
    days = [d for d in days if d]
    return bool(days) and not any(start - timedelta(days=1) <= d <= end + timedelta(days=1) for d in days)


def _other_edition(page: Page, start: Optional[date]) -> bool:
    """The page's title, heading or address names another year, and nothing on it names this event's."""
    if not start:
        return False
    named = {int(y) for y in _YEAR.findall(_page_lines(page)[2] + " " + re.sub(r"[-_/]", " ", _path(page.url)))}
    if not named or start.year in named:
        return False
    body = " ".join(_page_lines(page)[0])
    return str(start.year) not in body and not any(d.year == start.year for y, mo, dd, *_ in _scan(body) if y
                                                   for d in [date(y, mo, dd)])


def _all_lines(page: Page) -> List[str]:
    text = _ev.text_from_html(page.html) if page.html else page.text or ""
    return [ln.strip() for ln in text.split("\n") if ln.strip()]


def _titled_otherwise(page: Page, event: Dict[str, Any]) -> bool:
    """For a very short name: the page's title carries two or more telling words the event's name lacks
    (TCT 2027 / "TCT Plus LATAM Valves 2027")."""
    want = _name_words(str(event.get("conference_name") or ""))
    title = _name_words(re.split(r"\s[|–—-]\s", _page_lines(page)[2])[0])
    return len(want) <= 1 and bool(want & title) and len(title - want) >= 2


def _belongs(pages: Sequence[Page], event: Dict[str, Any], start: Optional[date]) -> List[Tuple[Page, Optional[set]]]:
    """(page, None = all of it | the lines about this event). A page that is not this event's gives no lines.
    This event's: its own page, pages under that address, an event's own web site, a page whose title names the event, and
    another organiser's site that names the event or its dates."""
    if not pages:
        return []
    main, out = pages[0], []
    host, path = _host(main.url), _path(main.url)
    own_site = _own_site(main, event, start)
    named = own_site or _names_event(_page_lines(main)[2], event, start)
    scope = None if named else (_scope(main, event, start) or None)
    out.append((main, scope))
    good_hosts: Dict[str, bool] = {}
    for p in pages[1:]:
        h = _host(p.url)
        if _other_edition(p, start):
            out.append((p, set()))
            continue
        if h == host:
            under = named and len(path) > 1 and _path(p.url).startswith(path + "/")
            whole = own_site or under or _names_event(_page_lines(p)[2], event, start)
        else:
            if not good_hosts.get(h):
                # another organiser's site: one of its lines names the event, and its title is not another event's
                good_hosts[h] = any(_names_event(ln, event, start) for ln in [_page_lines(p)[2], *_all_lines(p)] if len(ln) <= 250) \
                    and not _titled_otherwise(p, event) and (
                    not start or str(start.year) in (p.html or p.text or ""))
            whole = good_hosts[h] or (start is not None and any((y, mo, d) == (start.year, start.month, start.day) for ln in
                                                                _page_lines(p)[0] for y, mo, d, *_ in _scan(ln)))
        block = _dated_block(p, event, start) if whole and h != host and not _names_event(_page_lines(p)[2], event, start) else None
        out.append((p, block if whole else _scope(p, event, start)))
    return out


def _prize_only(lines: Sequence[str], heads: Dict[str, int], i: int) -> bool:
    """The "Deadline:" line sits in the block of a prize or essay whose title is plain text, not a heading ("Norman Gamble
    research prize / ... / Deadline: 22 January"), and the text
    between them asks for no abstract, poster or case."""
    told = False
    for j in range(i - 1, max(-1, i - 16), -1):
        ln = lines[j]
        if re.search(r"\babstracts?\b|\bposters?\b|\bcase\s+(?:reports?|presentations?|studies)\b|\bcalls?\s+for\s+papers\b", ln, re.I):
            return False
        if len(ln) <= 80 and ":" not in ln and not ln.rstrip().endswith((".", ",", ";")) and re.search(r"\b(?:prizes?|awards?|essay|bursar(?:y|ies))\b", ln, re.I):
            return told
        if ln in heads:
            return False
        told = told or len(ln) >= 40
    return False


def _headed_dates(lines: Sequence[str], heads: Dict[str, int], i: int) -> Optional[bool]:
    """A run of bare dates whose labels are headings: True = each date stands above its label, False = below it, None = not
    such a run. The first date of the run tells: what stands right above it?"""
    if not (lines[i - 1] in heads if i else False) and not (i + 1 < len(lines) and lines[i + 1] in heads):
        return None
    j = i
    while True:
        k = next((k for k in range(j - 1, max(-1, j - 5), -1) if _bare(lines[k])), None)
        if k is None or not any(x in heads for x in lines[k + 1:j]):
            break
        j = k
    if j and lines[j - 1] in heads:
        # "IMPORTANT DATES / FEB 24 / Abstract Submission Deadline / MAR 29 / ...": the heading above names the list, not the date
        return bool(j + 1 < len(lines) and lines[j + 1] in heads and _kind_of(lines[j + 1])[0] and not _kind_of(lines[j - 1])[0])
    if j == i and j and _kind_of(lines[j - 1])[0]:
        return None                                                  # one date under a plain label; the next heading is a new topic
    return True if j + 1 < len(lines) and lines[j + 1] in heads else None


_VAGUE_DATE = re.compile(
    r"(?i)^\W*(?:(?:from|by|in|until|early|mid|late|beginning|start|end|middle|to|of|the|autumn|spring|summer|winter|q[1-4]|"
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"20\d\d|\d{1,2}(?:st|nd|rd|th)?)\b[\s.,/–-]*)+\W*$|^\W*(?:tb[acd]|to\s+be\s+(?:announced|confirmed))\W*$")


def _date_first(lines: Sequence[str], i: int) -> bool:
    """In the list of bare dates and labels around line i, does each date stand ABOVE its label? Judged from how the list
    begins and ends: walk up and down while dates ("End of February 2027" counts as one) and short labels alternate."""
    def dated(k: int) -> bool:
        return bool(_bare(lines[k]) or (len(lines[k]) <= 40 and _VAGUE_DATE.match(lines[k])))

    j = i
    while j - 2 >= 0 and dated(j - 2) and not dated(j - 1) and len(lines[j - 1]) < 200:
        j -= 2
    above = lines[j - 1] if j else ""
    below = lines[i + 1] if i + 1 < len(lines) else ""
    if not below or dated(i + 1):
        return False
    k_above, k_below = _kind_of(above)[0] if len(above) <= 150 else None, _kind_of(below)[0]
    if k_above and not k_below:
        return False
    if k_below and not k_above:
        return True
    # both speak: the last date of the list decides (a label below it = date first; nothing below it = label first)
    if j == i and not (i + 2 < len(lines) and dated(i + 2)):
        # a date with several labels under it ("20 January 2027 / Abstract submissions close / Scholarship submissions close"):
        # walk up to the first date of the list; what stands above that one?
        top = i
        while True:
            k = next((k for k in range(top - 1, max(-1, top - 10), -1) if dated(k) or len(lines[k]) > 120), None)
            if k is None or not dated(k):
                break
            top = k
        return top < i and top > 0 and not _kind_of(lines[top - 1])[0]
    k = i
    while k + 2 < len(lines) and dated(k + 2) and not dated(k + 1):
        k += 2
    tail = lines[k + 1] if k + 1 < len(lines) else ""
    return bool(_kind_of(tail)[0]) and len(tail) < 120 and not tail.startswith(("*", "(")) and j < k


def _mentions(page: Page, event: Dict[str, Any], start: Optional[date], today: date,
              only: Optional[set] = None) -> List[DateMention]:
    lines, heads, title = _page_lines(page)
    page_subject = bool(_SUBJECT.search(title)) or bool(re.search(r"abstract|call-for-(?:papers|posters)", page.url.split("?")[0], re.I))
    # a page about the late-breaking call only
    page_late = bool(_LATE.search(title) or _LATE.search(re.sub(r"[-_]", " ", _path(page.url).split("/")[-1])))
    # "/application-submission/": a place on a course, not an abstract
    page_course = bool(re.search(r"\bapplications?\b", re.sub(r"[-_]", " ", _path(page.url)), re.I)) \
        and not any(re.search(r"\babstracts?\b", x, re.I) for x in (title, *lines))
    out: List[DateMention] = []
    heading = topic = ""
    for i, line in enumerate(lines):
        if line in heads:
            heading = line
        if not _scan(line):
            # "Late-breaking Abstract" on a line of its own rules the dated lines right under it
            topic = line if len(line) <= 60 and (_LATE.search(line) or _SIDE_CALL.search(line)) else ""
        if not re.search(r"\d", line) or (only is not None and i not in only):
            continue
        label, above = "", lines[i - 1] if i and not _scan(lines[i - 1]) else ""
        if _bare(line):
            first = _headed_dates(lines, heads, i)
            if (_date_first(lines, i) if first is None else first) and i + 1 < len(lines):
                label = lines[i + 1]
                k = i + 2
                while k + 1 < len(lines) and (lines[k], lines[k + 1]) == (line, label):
                    k += 2                                           # the same date and word printed twice (phone and desktop)
                if re.fullmatch(r"(?i)\W*(?:deadlines?|closes|due)\W*", label) and k < len(lines) and not _bare(lines[k]):
                    label = f"{label}: {lines[k]}"               # "10 February 2027 / Deadline / ... Early registration deadline"
            elif i and not _bare(lines[i - 1]):
                label = lines[i - 1]
                over = lines[i - 2] if i > 1 and not _scan(lines[i - 2]) else ""
                if len(label) > 90 and 0 < len(over) <= 60:
                    label = f"{over}: {label}"                       # a sentence of explanation between the label and its date
                elif _kind_of(label)[0] == SIDE and re.fullmatch(r"(?i)(?:regular\s+)?abstracts?(?:\s+submissions?)?", over):
                    label = over                                    # "Abstracts / Trial in Progress / <date>": one date for both
        elif len(above) <= 150 and above not in heads and _SUBJECT.search(above) and not _SUBJECT.search(line):
            label = above                                           # "Abstract submission for the main meeting / Submission deadline - ..."
        section = heading if heading != line else ""
        for a, b in _clauses(line):
            clause = line[a:b]
            groups: Dict[Tuple[int, int], List[Tuple[Optional[int], int, int]]] = {}
            for y, mo, d, s, e in _scan(clause):
                groups.setdefault((s, e), []).append((y, mo, d))
            spans = sorted(groups)
            prev_end, prev_kind, prev_ext = 0, None, False
            for n, (s, e) in enumerate(spans):
                got = groups[(s, e)]
                one = _pick_day(got, clause[s:e], start)
                if one is None:
                    prev_end, prev_kind, prev_ext = e, OTHER, False
                    continue
                y, mo, d = one
                nxt = spans[n + 1][0] if n + 1 < len(spans) else len(clause)
                before, after = clause[prev_end:s], clause[e:nxt]
                if n:
                    before = re.sub(r"(?i)^\W*deadlines?\b", " ", before)      # "(submitted by the November 10 deadline): Thursday, February 4"
                rng = n > 0 and bool(_CONNECT.match(before)) and prev_kind in (DEADLINE, OPENS, LATE, None)
                kind, ext = _kind_of(before)
                late_start = False
                if kind == OTHER and _LATE.search(before) and len(got) > 1:
                    kind = LATE                                                                # "LBA submission is open from 1-12 February"
                if rng and prev_kind != REGISTRATION:
                    kind = LATE if (prev_kind == LATE or _LATE.search(label + section)) else DEADLINE
                elif kind is None and n + 1 < len(spans) and _CONNECT.match(after):
                    kind = LATE if _LATE.search(" ".join((before, label, section, topic))) else OPENS     # start of a range
                if kind == LATE and n + 1 < len(spans) and _CONNECT.match(after):
                    late_start = True                                                          # a late-breaking window: its end counts
                if kind is None:
                    kind, ext2 = _kind_of(after)
                    ext = ext or ext2 or (kind == DEADLINE and _kind_of(label) == (DEADLINE, True))   # "DEADLINE EXTENDED / October 4 – CLOSED"
                elif not ext and re.match(r"\W{0,4}(?:\(?\s*(?:deadline\s+)?extended|extension)\b", after, re.I) and n + 1 == len(spans):
                    ext = True
                if ext and kind in (None, OPENS):
                    kind = DEADLINE
                if kind is None:
                    kind, ext3 = _kind_of(label)
                    ext = ext or ext3
                if kind is None and section:
                    kind = _kind_of(section)[0]
                kind = kind or OTHER
                # a side call / registration heading over a bare "Deadline" line decides what the deadline is for
                near = " ".join((clause, label))
                if kind == DEADLINE and page_late and not re.search(r"\b(?:regular|general|first|main)\b", near, re.I):
                    kind = LATE
                if kind == DEADLINE and page_course:
                    kind = SIDE
                if kind == DEADLINE and topic and not _SUBJECT.search(near):
                    kind = SIDE if _SIDE_CALL.search(topic) else LATE
                if kind == DEADLINE and label and (_SIDE_CALL.search(label) or _LATE.search(label)):
                    kind = SIDE if _SIDE_CALL.search(label) else LATE
                if kind == DEADLINE and not _SUBJECT.search(near):
                    over = _kind_of(section)[0]
                    if over in (LATE, SIDE, REGISTRATION, NOTIFY) and not _SUBJECT.search(section):
                        kind = over
                    elif re.search(r"\bapplications?\b", section, re.I) and not re.search(r"\babstract|\bposter|\bpaper", section, re.I):
                        kind = SIDE                                  # "Application submission: closes 1 February": a place on a course
                    elif re.search(r"\bapplication\s+(?:deadline|clos)", near, re.I) or _prize_only(lines, heads, i):
                        kind = SIDE                                  # a place on a course; a prize that asks for no abstract
                elif kind == DEADLINE and _LATE.search(section) and not _LATE.search(near):
                    kind = LATE
                subject = bool(_SUBJECT.search(near) or (kind == DEADLINE and i + 1 < len(lines) and _BUTTON.fullmatch(lines[i + 1].strip())) or _SUBJECT.search(topic) or _SUBJECT.search(section) or (page_subject and _page_says_it(near)))
                try:
                    day = date(y, mo, d) if y else _resolve_year(mo, d, start, today)
                except ValueError:
                    day = None
                if day:
                    words = " ".join(x for x in (label, clause) if x)
                    shown = line if len(line) <= 260 else line[max(0, a + s - 160):a + e + 100].strip()
                    out.append(DateMention(day, OTHER if late_start else kind, " | ".join(x for x in (label[-160:], shown) if x), page.url, ext, subject,
                                           not y, _problem(day, words, clause[:s], event, start, not y)))
                prev_end, prev_kind, prev_ext = e, kind, ext
    return out


_NAMED_EDITION = re.compile(r"\b([A-Z]{3,}[A-Za-z]*)\W{0,3}20\d\d\b")


def _said(pages: Iterable[Tuple[Page, Optional[set]]], name: str = "") -> Tuple[str, str, str]:
    """('open' | 'closed' | 'later' | '', line, url) stated in words. A question, a late-breaking or side-call sentence and
    an earlier edition's sentence do not count; 'closed' and 'open' both said -> nothing."""
    found: Dict[str, Tuple[str, str]] = {}
    for p, only in pages:
        for i, line in enumerate(_page_lines(p)[0]):
            if only is not None and i not in only:
                continue
            for a, b in _clauses(line):
                c = line[a:b].strip()
                if len(c) > 400 or _QUESTION.search(c) or _LATE.search(c) or _PREVIOUS.search(c) \
                        or re.search(r"\b(?:once|when|if|after|before)\b[^.]{0,40}\b(?:open|closed)", c, re.I):
                    continue
                named = {n.lower() for n in _NAMED_EDITION.findall(c)}
                if named and name and not any(n in name.lower() for n in named):
                    continue                                         # "Abstract submission for ESHRE 2027 is now open" on a course page
                if _SIDE.search(c) and not re.search(r"\babstracts?\b", c, re.I):
                    continue
                if _CLOSED_SAID.search(c):
                    found.setdefault("closed", (c, p.url))
                elif _LATER_SAID.search(c):
                    found.setdefault("later", (c, p.url))
                elif _OPEN_SAID.search(c) and not _SIDE.search(c):
                    found.setdefault("open", (c, p.url))
    if len(found) != 1:
        return ("", "", "") if not ("closed" in found and "later" in found and "open" not in found) else ("later", *found["later"])
    k, (line, url) = next(iter(found.items()))
    return k, line[:300], url


def _closed_and_late(pages: Iterable[Tuple[Page, Optional[set]]], url: str) -> bool:
    """The page of the deadline says "submissions have now closed" and also describes a late-breaking call: the date still to
    come is most likely the late-breaking one."""
    for p, only in pages:
        if p.url == url:
            lines = [x for i, x in enumerate(_page_lines(p)[0]) if only is None or i in only]
            return any(_CLOSED_SAID.search(x) and not _LATE.search(x) and not _QUESTION.search(x) for x in lines) and any(_LATE.search(x) for x in lines)
    return False


_MONTH_NAMES = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
_SEASON_END = {"spring": 5, "summer": 8, "autumn": 11, "fall": 11, "winter": 2}
_WHEN = (r"(?P<part>early|mid|late|the\s+(?:beginning|start|middle|end)\s+of)?[\s-]*(?P<month>" + "|".join(_MONTH_NAMES)
         + r"|spring|summer|autumn|fall|winter|the\s+new\s+year|the\s+year)?,?\s*(?P<year>20\d\d)?")
_OPENS_WHEN = re.compile(r"\bopen(?:s|ing|ed)?\b(?:\s+up)?\s+(?:for\s+(?:abstract\s+)?submissions?\s+)?(?P<prep>in|from|during|at|by|towards?|around)?\s*" + _WHEN, re.I)


def opens_words(line: str, start: Optional[date], today: date) -> str:
    """The organiser's own "when" of a call that is not open yet and has no date: "in early 2027", "in the New Year", "soon";
    "later" when the line gives none. '' when the time it names has passed (an old sentence nobody took down)."""
    for m in _OPENS_WHEN.finditer(line):
        part, month, year = (m.group(k) for k in ("part", "month", "year"))
        if not (month or year) or (not month and not part and not m.group("prep")):
            continue
        name = re.sub(r"\s+", " ", month or "").lower()
        if name in _MONTH_NAMES or name in _SEASON_END:
            mo = _MONTH_NAMES.index(name) + 1 if name in _MONTH_NAMES else _SEASON_END[name]
            years = [int(year)] if year else [y for y in ((start.year, start.year - 1) if start else (today.year, today.year + 1))
                                              if not start or 0 < (start - date(y, mo, 1)).days <= MAX_LEAD_DAYS]
            if not any((y, mo) >= (today.year, today.month) for y in years):
                return ""
        elif name == "the new year":
            if 4 <= today.month <= 9:
                return ""
        elif int(year or today.year) < today.year or (year and re.search(r"early|begin|start", part or "", re.I) and today > date(int(year), 6, 30)):
            return ""
        if name == "the year":   # "towards the end of the year": which year stops being true on 1 January
            return "later"
        words = " ".join(x for x in (m.group("prep") or "in", part, month, year) if x)
        words = re.sub(r"\s+", " ", words).lower()
        return re.sub(r"\b(" + "|".join(_MONTH_NAMES) + r"|new year)\b", lambda k: k.group(0).title(), words)
    return "soon" if re.search(r"\b(?:soon|shortly|in\s+due\s+course)\b", line, re.I) else "later"


def _names_other_edition(line: str, name: str) -> bool:
    """"Abstract submission for UEG Week 2027 opens ..." on the page of UEG Week 2028."""
    years = set(_YEAR.findall(name))
    for m in _YEAR.finditer(line):
        before = re.findall(r"\w+", line[:m.start()])[-2:]
        if years and m.group(1) not in years and len(before) == 2 and " ".join(before).lower() in name.lower():
            return True
    return False


def read_abstracts(event: Dict[str, Any], pages: Sequence[Page], today: Optional[date] = None) -> AbstractRead:
    """`event`: conference_name, start_date, end_date. `pages`: the event's own page first, then the pages linked from it
    (_belongs drops, or cuts down, those that are not this event's)."""
    today = today or date.today()
    start = _ev._as_date(event.get("start_date"))
    res = AbstractRead()
    mine = _belongs(pages, event, start)
    for p, only in mine:
        res.mentions += _mentions(p, event, start, today, only)
    good = [m for m in res.mentions if not m.problem]

    def pick(kind: str) -> List[DateMention]:
        return [m for m in good if m.kind == kind and m.subject]

    mains = pick(DEADLINE)
    if any(m.extended for m in mains):
        latest = max(m.day for m in mains if m.extended)
        mains = [m for m in mains if m.day == latest]
    days = sorted({m.day for m in mains})
    name = str(event.get("conference_name") or "")
    opens = sorted((m for m in pick(OPENS) if not _LATE.search(m.line) and not _names_other_edition(m.line, name)), key=lambda m: m.day)
    late = sorted((m for m in pick(LATE) if m.day >= today), key=lambda m: m.day)
    if len(days) > 1:
        # the abstracts page / the line that says "abstract ... deadline" itself beats a looser line; still two -> hold
        strict = {m.day for m in mains if re.search(
            r"\babstract\s+(?:submissions?\s+)?(?:deadline|clos)|\bdeadline\s+(?:for|to)\s+(?:\w+\s+){0,3}(?:abstract|submi)|"
            r"\babstracts?\b[^.]{0,80}\b(?:by|until|deadline|close)", m.line, re.I)}
        days = sorted(strict) if len(strict) == 1 else days
    if days and not start:
        res.held, days = "the event has no start date", []
    if len(days) == 1:
        res.deadline = days[0]
        best = next(m for m in mains if m.day == days[0])
        res.line, res.url, res.extended = best.line, best.url, best.extended
    elif days:
        res.held = "several different deadlines: " + ", ".join(d.isoformat() for d in days)
    else:
        bad = [m for m in res.mentions if m.kind == DEADLINE and m.subject and m.problem]
        if bad:
            res.held = f"{bad[0].day.isoformat()}: {bad[0].problem}"
    said, line, url = _said(mine, str(event.get("conference_name") or ""))
    if said == "closed" and res.deadline and res.deadline > today:
        # "submission is now closed" and a date still to come: that date is some other deadline (travel grants, awards)
        res.held = f"{res.deadline.isoformat()}: the page says submission is closed"
        res.deadline, res.line, res.url, res.extended = None, "", "", False
    if res.deadline and res.deadline > today and not res.extended and _closed_and_late(mine, res.url):
        res.held = f"{res.deadline.isoformat()}: the page says submissions have closed and has a late-breaking call"
        res.deadline, res.line, res.url = None, "", ""
    opened = [m for m in res.mentions if m.kind == OPENS and m.day <= today]
    if said == "later" and opened and not any(m.kind == OPENS and m.day > today and not m.problem for m in res.mentions):
        said = ""                                                    # "opens on 1 December", and that day has passed
    if opens and (not res.deadline or opens[0].day < res.deadline):
        res.opens, res.opens_line, res.opens_url = opens[0].day, opens[0].line, opens[0].url
    late_opens = {m.day for m in good if m.kind == OTHER and _LATE.search(m.line) and _OPEN.search(m.line) and not _CLOSE.search(m.line)}
    late = [m for m in late if m.day not in late_opens] or late      # "late-breaking submission opens 16 February", said twice
    late = [m for m in late if not res.deadline or m.day > res.deadline]      # "a placeholder is required by the January 26 deadline"
    if late:
        res.late_breaking = late[0].day
    if res.deadline and res.deadline < today:
        res.status = "closed"
    elif res.deadline:
        res.status = ("not_open_yet" if (res.opens and res.opens > today) or (said == "later" and not res.opens)
                      else "closed" if said == "closed" else "open")
    elif res.held:
        res.status = "none"
    elif res.opens and res.opens > today:
        res.status = "not_open_yet"
        res.line, res.url = opens[0].line, opens[0].url
    elif said in ("open", "closed"):
        res.status, res.line, res.url = said, line, url
    elif said == "later":
        res.status, res.line, res.url = "not_open_yet", line, url
    if res.status == "not_open_yet" and not res.opens:
        res.opens_text, res.opens_line, res.opens_url = opens_words(line, start, today), line, url
    return res

