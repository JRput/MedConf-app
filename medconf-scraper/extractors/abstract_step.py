"""Finds the pages that can hold an event's abstract dates and hands them to the one reader (abstract_reader.py).

find_and_read(event, html, url, fetch, today) -> (AbstractRead, pages). `html` is the event's own page, already loaded.
`fetch(url)` -> (final_url, html), (final_url, "", text) for a PDF, or None; the caller's fetch keeps robots.txt, the source's forbidden hosts and the pace.

Links are taken best first: "abstracts" / "call for ..." pages, then key dates, then submission pages, then the event's own
web site (an outside link from the event page), then pages that carry the event's name. At most MAX_FETCHES pages, two steps
away from the event's page, and only pages that are this event's lead further."""
from __future__ import annotations

import html as _html
import re
import sys
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit

try:
    from extractors import abstract_reader as R
except ImportError:                      # offline tools load the reader without the extractors package (browser library)
    R = sys.modules["abstract_reader"]

MAX_FETCHES = 7
MAX_DEPTH = 2

_ANCHOR = re.compile(r"(?is)<a\b[^>]*?\bhref\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>")
_ABSTRACT = re.compile(r"\babstracts?\b|\bcall[\s_-]*for[\s_-]*(?:papers?|posters?|science|abstracts?|submissions?|cases|contributions)|"
                       r"\bposter[\s_-]*(?:competition|submission)", re.I)
_DATES = re.compile(r"\b(?:key|important)[\s_-]*(?:dates?|deadlines?)\b|\bdates?[\s_-]*(?:to[\s_-]*know|and[\s_-]*deadlines?)\b|\bdeadlines?\b", re.I)
_SUBMIT = re.compile(r"\bsubmissions?\b|\bsubmit\b|\bapply\s+here\b", re.I)
_SITE = re.compile(r"\b(?:web\s*site|further\s+(?:details|information)|more\s+(?:info(?:rmation)?|details)|find\s+out\s+more|register(?:\s+now)?|"
                   r"regist\w+|visit|here|event\s+page|congress|conference|programme|learn\s+more|read\s+more|book(?:\s+now)?)\b", re.I)
_NEVER = re.compile(r"(?i)^(?:mailto|tel|javascript|data):|\.(?:jpe?g|png|gif|svg|webp|ics|zip|docx?|pptx?|xlsx?|mp4)(?:$|\?)|"
                    r"/(?:login|LoginIDP|LoginMembers|logon|signin|sign-in|account|cart|basket|privacy|cookies?|terms)\b")
_NOT_AN_EVENT_SITE = re.compile(
    r"(?i)(?:^|\.)(?:facebook|twitter|x|linkedin|instagram|youtube|youtu|vimeo|tiktok|whatsapp|t|bsky|threads|flickr|google|goo|apple|"
    r"microsoft|office|outlook|yahoo|addtoany|addthis|sharethis|wikipedia|booking|hotels|airbnb|tripadvisor|trainline|nationalrail|"
    r"mailchi|cloudflare|list-manage|surveymonkey|issuu|zoom|doubleclick|onetrust|cookiebot|gov|nhs|spotify)\.")
_ARCHIVE = re.compile(r"(?i)\b(?:archives?|past|previous|book-?of-?abstracts|abstract-?book|proceedings|library|journals?|award[\s-]*winners?)\b")


_TRACKING = re.compile(r"(?i)(?<=[?&])(?:utm_\w+|intcmp|gclid|fbclid|mc_[ce]id)=[^&#]*&?")
_MAIN_CALL = re.compile(r"(?i)^\W*(?:call\s+for\s+)?abstracts?(?:\s+(?:submissions?|information|guidelines\s+submission))?\W*$")
_OTHER_CALL = re.compile(r"(?i)\blate[\s-]*break|\binnovation|\bcases?\b|\bfaculty\b|\brules\b|\btemplates?\b|\bawards?\b|\btracings?\b|\bpresent(?:er|ation)s?\b|"
                         r"\bfaqs?\b|\btopics?\b|\breviewers?\b|\bsessions?\b|\bsymposi")
_NOT_A_CALL = re.compile(r"(?i)\bsubmit\s+(?:an?\s+)?(?:event|job|vacancy|news|enquiry|question|feedback|review)|\bevents\s+submit\b")


def own_section(html: str, url: str) -> str:
    """An address ending in #name points at one part of a page shared by many events (basl.org.uk): that part's HTML.
    The whole page when there is no such part, or it is only an anchor."""
    name = urlsplit(url or "").fragment
    m = re.search(rf"(?is)<(\w+)\b[^>]*\bid\s*=\s*[\"']{re.escape(name)}[\"'][^>]*>", html or "") if name else None
    if not m:
        return html
    depth = 1
    for t in re.finditer(rf"(?is)<(/?){m.group(1)}\b[^>]*>", html[m.end():]):
        depth += -1 if t.group(1) else 1
        if depth == 0:
            part = html[m.start():m.end() + t.end()]
            return part if len(R._ev.text_from_html(part).split()) >= 20 else html
    return html


def _links(html: str, base: str) -> List[Tuple[str, str]]:
    out, seen = [], set()
    for href, inner in _ANCHOR.findall(html or ""):
        raw = _html.unescape(href).strip()
        clean = raw.strip("\"'“”″‘’")
        if clean != raw and not re.match(r"(?i)\w+:|/", clean):
            clean = "/" + clean                                      # an editor's stray quotes around the address (ors.org)
        try:
            url = _TRACKING.sub("", urljoin(base, clean)).replace("?&", "?").rstrip("?&")
        except ValueError:                                           # an unfilled template ("https://[SERVER_NAME]/...", asrm.org)
            continue
        key = url.split("#")[0].rstrip("/")
        if key in seen or not url.lower().startswith("http") or _NEVER.search(href.strip()) or _NEVER.search(url):
            continue
        text = re.sub(r"\s+", " ", _html.unescape(re.sub(r"(?s)<[^>]+>", " ", inner))).strip()
        seen.add(key)
        out.append((url.split("#")[0], text[:200]))
    return out


def _score(url: str, text: str, event: Dict[str, Any], start: Optional[date], base: str) -> int:
    path = re.sub(r"[-_/.+]|%20", " ", urlsplit(url).path)
    years = {int(y) for y in re.findall(r"\b(20\d\d)\b", f"{path} {text}")}
    if start and years and not years & {start.year, start.year - 1}:
        return 0                                                    # another edition
    last = re.sub(r"[-_.+]", " ", urlsplit(url).path.rstrip("/").split("/")[-1])
    if _NOT_A_CALL.search(text) or _NOT_A_CALL.search(path):
        return 0
    if _ARCHIVE.search(path) or _ARCHIVE.search(text):
        return 0
    outside = R._host(url) != R._host(base)
    if outside and _NOT_AN_EVENT_SITE.search("." + R._host(url)):
        return 0
    under = not outside and len(R._path(base)) > 1 and R._path(url).startswith(R._path(base) + "/")
    near = 5 if under else 0
    said = f"{text} {path}"
    if _MAIN_CALL.match(text) or _MAIN_CALL.match(last):
        return 95 + near
    if _ABSTRACT.search(said):
        return (75 if _OTHER_CALL.search(f"{text} {last}") else 90) + near
    if _DATES.search(said):
        return 70 + near
    if _SUBMIT.search(said):
        return 60 + near
    if R._names_event(f"{text} {last}", event, start):
        return 50 + near
    if outside and _SITE.search(text):
        return 46 if len(R._path(url)) < 4 else 45
    return 20 if under else 0


def find_and_read(event: Dict[str, Any], html: str, url: str, fetch: Callable[[str], Optional[Tuple[str, ...]]],
                  today: Optional[date] = None, max_fetches: int = MAX_FETCHES,
                  mapped: Optional[re.Pattern] = None) -> Tuple[R.AbstractRead, List[R.Page]]:
    """`mapped` = the words of a link under which this source is known to keep its abstract dates (its reader's ABSTRACT_LINKS)."""
    start = R._ev._as_date(event.get("start_date"))
    pages = [R.Page(url, own_section(html, str(event.get("source_url") or "")))]
    queue: List[Tuple[int, int, int, str, str]] = []                 # (-score, order, depth, url, link text)
    seen = {url.split("#")[0].rstrip("/")}
    outside_sites: set = set()

    def add(page: R.Page, depth: int) -> None:
        for u, t in _links(page.html, page.url):
            key = u.rstrip("/")
            score = 90 if mapped and mapped.fullmatch(t.strip(" \u200b")) and R._host(u) == R._host(page.url) else _score(u, t, event, start, page.url)
            if key not in seen and score:
                seen.add(key)
                queue.append((-score, len(seen), depth, u, t))

    for u in (event.get("booking_url"), event.get("organiser_url")):   # the organiser's own page, when MedConf already knows it
        u = str(u or "").split("#")[0]
        if u.lower().startswith("http") and u.rstrip("/") not in seen and not _NEVER.search(u) \
                and not _NOT_AN_EVENT_SITE.search("." + R._host(u)):
            seen.add(u.rstrip("/"))
            queue.append((-88, len(seen), 1, u, ""))
    add(pages[0], 1)
    fetched = 0
    res = R.read_abstracts(event, pages, today)
    while queue and fetched < max_fetches:
        queue.sort()
        score, _n, depth, u, t = queue.pop(0)
        if res.deadline and not res.held and -score < 70:
            break                                                    # proven, and the abstracts / key-dates pages have been read
        if -score in (45, 46):
            if R._host(u) in outside_sites or len(outside_sites) >= 2:
                continue
            outside_sites.add(R._host(u))
        fetched += 1
        got = fetch(u)
        if not got or not any(got[1:]):
            continue
        if any(p.url == got[0] and p.html == got[1] for p in pages):
            continue
        page = R.Page(got[0] or u, got[1], identity=R.LINKED, link_text=t, text=got[2] if len(got) > 2 else None,
                      title=t if len(got) > 2 else "")
        pages.append(page)
        scope = R._belongs(pages, event, start)[-1][1]
        if depth < MAX_DEPTH and scope is None:
            add(page, depth + 1)
        res = R.read_abstracts(event, pages, today)
    return res, pages


def decide(stored: Dict[str, Any], res: R.AbstractRead, whole_read: bool, today: Optional[date] = None) -> Tuple[str, Dict[str, Any]]:
    """(what happens, the three columns). `stored`: abstract_open / abstract_deadline / abstract_deadline_note as saved now;
    `whole_read`: the event's own page loaded with its text.
      kept_unread     the page did not load: nothing changes
      kept_past       the stored deadline has passed and the organiser no longer shows it: it stays, as closed
      kept_conflict   the pages give several dates and the stored one is among them: it stays, for the weekly check
      kept_unproven   the reader found no deadline, but nothing on the pages shows the stored date is wrong: it stays, flagged
      removed         the stored date IS on the pages, as something else (early bird, notification, late-breaking, another event)
      same | note | added | changed | removed | note_removed"""
    today = today or date.today()
    old_day, start_day = R._ev._as_date(stored.get("abstract_deadline")), R._ev._as_date(stored.get("start_date"))
    old = {"abstract_open": bool(stored.get("abstract_open")), "abstract_deadline": old_day.isoformat() if old_day else None,
           "abstract_deadline_note": stored.get("abstract_deadline_note") or None}
    if not whole_read:
        return "kept_unread", old
    new = res.as_fields()
    if old_day and not res.deadline:
        if res.held and any(m.day == old_day and m.kind == R.DEADLINE and m.subject and not m.problem for m in res.mentions):
            return "kept_conflict", old
        if any(m.day == old_day and m.kind == R.DEADLINE and not m.problem for m in res.mentions):
            return "kept_unproven", old                              # a "Deadline: <that day>" that does not say of what
        elsewhere = [m for m in res.mentions if m.day == old_day and (m.kind not in (R.DEADLINE, R.OTHER) or m.problem)]
        if elsewhere or (start_day and old_day >= start_day) or res.status == "not_open_yet":
            if res.late_breaking == old_day and not new["abstract_deadline_note"]:
                new["abstract_deadline_note"] = f"Late-breaking abstracts close {R._say(old_day)}"
            return "removed", new
        return ("kept_past", {**old, "abstract_open": False}) if old_day < today else ("kept_unproven", old)
    if res.deadline and not old_day:
        return "added", new
    if res.deadline and old_day != res.deadline:
        return "changed", new
    if new == old:
        return "same", new
    if old["abstract_deadline_note"] and not new["abstract_deadline_note"] and not res.deadline:
        return "note_removed", new
    return "note", new


def decide_opens(stored: Dict[str, Any], res: "R.AbstractRead", whole_read: bool, today: Optional[date] = None) -> Tuple[str, Dict[str, Any]]:
    """(what happens, {abstract_opens, abstract_opens_text}): the day submissions open (or opened), or the organiser's words
    for it while no day is given.
      same     nothing new; a stored day also stays when the pages no longer name it (organisers take it down once open)
      added    a day or words where none were stored      changed  another day, or a day instead of words
      cleared  the words are out of date: submissions have opened or closed, or the pages no longer say it"""
    today = today or date.today()
    old = {"abstract_opens": str(stored.get("abstract_opens") or "")[:10] or None, "abstract_opens_text": stored.get("abstract_opens_text") or None}
    if not whole_read:
        return "same", old
    if res.opens:
        new = {"abstract_opens": res.opens.isoformat(), "abstract_opens_text": None}
    elif old["abstract_opens"]:
        return "same", old
    else:
        new = {"abstract_opens": None, "abstract_opens_text": res.opens_text or None}
    if new == old:
        return "same", old
    if not any(new.values()):
        return "cleared", new
    return ("changed" if any(old.values()) else "added"), new
