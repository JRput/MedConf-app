"""The nightly self-check of the masterlist v2 readers: what does the page SHOW that was not saved?

A reader takes each value from a fixed place, so a detail the organiser prints anywhere else is silently missed (the pilot's
nine gaps were all of this kind). After every read the pages that were opened are searched again, loosely and without the
reader's rules, and the result is compared with what the reader returned. Nothing is stored from here: a difference is a
flag on the event (contract_flags, field "check:<detail>") for Claude to look at, and it clears itself once the read agrees.

The other half is `source_maps.py`: where each key detail of a source sits.
"""
import re
from datetime import date
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urljoin

import location

from .event_site import _DROP_RE, page_lines, plain
from .wordpress_generic import find_dates

FIELDS = ("check:prices", "check:full", "check:cpd", "check:venue", "check:abstracts", "check:events")

_COUNTRIES = {"UK", "United Kingdom", "England", "Scotland", "Wales", "Northern Ireland", "Ireland", "Austria", "Belgium", "Croatia", "Czech Republic", "Denmark", "Finland", "France", "Germany", "Greece",
              "Hungary", "Italy", "Malta", "Netherlands", "The Netherlands", "Norway", "Poland", "Portugal", "Romania", "Serbia", "Spain", "Sweden", "Switzerland", "Turkey", "USA", "United States", "Canada", "Australia"}
_NUM = r"(?:\d{1,3}(?: \d{3})+|\d+(?:[.,]\d{3})*)(?:[.,]\d\d)?(?!\d)"            # 1,050.00, 1.050,00 and 1 050
_MONEY = rf"(?:[\u00a3\u20ac$]\s*{_NUM}|\b(?:GBP|EUR|USD|AUD|CAD)\s?{_NUM}|\b{_NUM}\s?(?:\u20ac|EUR\b|GBP\b|USD\b|euros?\b))"
_MONEY_RE = re.compile(_MONEY)
# an amount on such a line is not the price of a ticket
_OTHER_MONEY_RE = re.compile(
    r"(?i)\b(?:dinner|lunch|gala|travel|networking event|reception|hotels?|rooms?|night|accommodation|parking|taxi|train|bus|refund|cancel\w*|admin\w*|deposit|"
    r"sponsor\w*|exhibit\w*|stand|prize|award|grants?|bursar\w*|scholarship|fund\w*|donat\w*|raise\w*|join|subscription|member(?:ship)? fees? (?:is|are|to be|of|for)|membership (?:fees?|includes)|substitut\w*|processing|"
    r"save|saving|discount|off|less|vat (?:number|no)|accompany\w*|guests?|certificate|charity|worth|budget|cost of living|cap\. soc|share capital)\b")
_FULL_RE = re.compile(r"(?i)\b(?:fully booked|sold out|no (?:more )?(?:places|spaces|tickets) (?:left|remaining|available)|waiting list|bookings? (?:is|are|has|have)(?: now)? closed)\b")
_NOT_FULL_RE = re.compile(r"(?i)\b(?:if|once|when|until|unless|before|should|may|workshops?|dinner|hotel|rooms?|early|last year|previous)\b")
_CPD_RE = re.compile(r"(?i)\b(\d{1,3}(?:\.\d+)?)\s*(?:external |internal |category \d )?(?:CPD|CME|ECMEC)\b|\b(?:CPD|CME)\s*(?:points?|credits?|hours?)\s*[:\-\u2013]\s*(\d{1,3}(?:\.\d+)?)")
_POSTCODE_RE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}\b")
_PLACE_RE = re.compile(r"(?i)^(?:venue|location|where|address)\s*[:\-\u2013]\s*(?!tb[ac]\b|to be|online|virtual|zoom|teams)\w")
_ABSTRACT_RE = re.compile(r"(?i)\b(?:abstracts?|posters?|e-?posters?)\b")
_CLOSES_RE = re.compile(r"(?i)\b(?:deadline|clos\w+|submi\w+|by|until|before|due)\b")
_DATED_RE = re.compile(r"(?i)\b\d{1,2}(?:st|nd|rd|th)?(?: of)? (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}\b")
_DAY_WORDS = set("monday tuesday wednesday thursday friday saturday sunday january february march april june july august september october "
                 "november december login available with from book more read welcome next".split())
_EVENT_RE = re.compile(r"(?i)\b(?:conference|congress|annual (?:scientific )?meeting|symposium|spring meeting|autumn meeting|winter meeting|masterclass|study day|course)\b")
_NOT_EVENT_RE = re.compile(r"(?i)\b(?:past|previous|archive|report|gallery|photos?|abstract book|award|sponsor|exhibit|slides|recording|on.demand|watch now|proceedings|minutes)\b")


def body(html: str) -> List[str]:
    """The page's lines without its menus, header and footer."""
    return page_lines(re.sub(r"(?is)<(header|footer|nav)\b.*?</\1\s*>", " ", _DROP_RE.sub(" ", html or "")))


def _amount(text: str) -> float:
    m = re.search(r"([\d.,]*\d)", re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", text))
    whole, cents = re.fullmatch(r"(.*?)(?:[.,](\d\d))?", m[1]).groups() if m else ("0", None)
    return float(re.sub(r"\D", "", whole) or 0) + int(cents or 0) / 100


def ticket_amounts(lines: List[str]) -> Dict[float, str]:
    """{amount: its line} for every amount of 5 or more that is not plainly for something else."""
    out: Dict[float, str] = {}
    for i, ln in enumerate(lines):
        if _OTHER_MONEY_RE.search(ln) or (len(ln) < 25 and i and _OTHER_MONEY_RE.search(lines[i - 1])):
            continue
        for m in _MONEY_RE.findall(ln):
            if _amount(m) >= 5:
                out.setdefault(_amount(m), ln)
    return out


_FEE_PICTURE_RE = re.compile(r"""(?i)<img\b[^>]*\bsrc=["'][^"']*/([^"'/]*(?:\bfees?\b|[-_]fees?[-_.]|tarif|pricing|price[-_]?list)[^"'/]*\.(?:png|jpe?g|webp))""")


def missed(out: Dict[str, Any], pages: List[str], own: str = "", known: Optional[re.Pattern] = None,
           until: Optional[re.Pattern] = None, siblings: Iterable[float] = ()) -> List[Tuple[str, str]]:
    """[(field, what the page says)]: details printed on the pages the reader opened for one event and not in `out`.
    `own` = the event's own page. `known` = lines the reader leaves out on purpose, named by its class.
    `until` = the heading of a last part whose prices belong to something else (add-on sessions, a partner's meeting).
    `siblings` = prices the reader gave to another event sold on the same page."""
    lines = [ln for p in pages for ln in body(p) if not (known and known.search(ln))]
    mine = [ln for ln in (body(own) if own else lines) if not (known and known.search(ln))]
    found: List[Tuple[str, str]] = []

    def add(field: str, line: str) -> None:
        found.append(("check:" + field, line[:240]))

    stored = {float(t["price_gbp"]) for t in out.get("pricing_tiers") or []} | set(siblings)
    priced = []
    for p in pages:
        part = body(p)
        cut = max((i for i, ln in enumerate(part) if until and until.fullmatch(ln)), default=len(part))
        priced += [ln for ln in part[:cut] if not (known and known.search(ln))]
    extra = {a: ln for a, ln in ticket_amounts(priced).items()
             if a not in stored and not any(abs(a * 1.2 - s) < 0.02 or abs(a - s * 1.2) < 0.02 for s in stored)}      # net and with VAT
    if extra:
        some = ", ".join(f"{a:g}" for a in list(extra)[:8])
        add("prices", f"{len(extra)} amount(s) on the page are not among the {len(out.get('pricing_tiers') or [])} saved ({some}): " + next(iter(extra.values())))
    if not out.get("pricing_tiers"):
        pic = next((m for p in pages for m in _FEE_PICTURE_RE.findall(p) if not (known and known.search(m))), "")
        if pic:
            add("prices", f"the fees are a picture: {pic}")
    if not out.get("is_sold_out"):
        ln = next((x for x in lines if _FULL_RE.search(x) and not _NOT_FULL_RE.search(x)), "")
        if ln:
            add("full", ln)
    if out.get("cpd_points") in (None, "", 0):
        ln = next((x for x in mine if _CPD_RE.search(x) and not re.search(r"(?i)\b(?:per|each|a) day\b", x)), "")      # a daily rate is not the total
        if ln:
            add("cpd", ln)
    if not out.get("venue_name") and out.get("event_format") != "online":
        ln = next((x for x in mine if (_PLACE_RE.search(x) or (_POSTCODE_RE.search(x) and len(x) < 160)) and not _town_only(x)), "")
        if ln:
            add("venue", ln)
    return found


def _town_only(line: str) -> bool:
    """"Location: Liverpool", "Where: Dublin, Ireland": a town and its country, no hall."""
    label, colon, rest = line.partition(":")
    parts = [p.strip(" .") for p in _POSTCODE_RE.sub("", rest if colon and len(label) < 20 else line).split(",")]
    return all(not p or location.is_known_place(p) or p in _COUNTRIES for p in parts)


def abstract_line(own: str) -> str:
    """The first line of the event's own page that ties abstracts or posters to a date, else ""."""
    return next((x[:240] for x in body(own) if _ABSTRACT_RE.search(x) and _CLOSES_RE.search(x) and _DATED_RE.search(x)), "")


_BOOK_RE = re.compile(r"(?i)\bregist(?:er|ration)\b|\bbook(?:ing| now| here| online| your| a place| tickets?)?\b|\btickets?\b|\bfees?\b|\bpric(?:es?|ing)\b|\brates?\b|\bdelegates?\b")
_NOT_BOOK_RE = re.compile(r"(?i)hotel|accommod|sponsor|exhibit|abstract|submi|membership|become a|/join|/login|log.?in|sign.?in|my.?account|create.(?:an.)?account|register-new|register.your.interest|interest|newsletter|mailing|"
                          r"past|previous|recording|hand.?book|guide.?book|abstract.?book|book.?(?:shop|store|review)|bookmark|charity|privacy|terms|cookie|calendar|facebook|twitter|linkedin|instagram|youtube|"
                          r"zoom\.us|teams\.microsoft|gotowebinar|on24|mailto:|tel:|javascript:|\.(?:ics|docx?|jpe?g|png)(?:$|\?)")


_SITE_RE = re.compile(r"(?i)\bweb ?site\b(?! (?:design|by))|\blearn more\b|\bfurther details\b|\bmore (?:info|details)|\bfind out more\b")


def unopened_fees(own: str, base: str, opened: Iterable[str], known: Optional[re.Pattern] = None, year: str = "") -> List[str]:
    """Links in the body of an event's own page that promise registration, tickets or fees and were never opened: where no price was
    read, that is where it may stand (BOMSS, 30 December 2026: a full price table behind "Register here", on no map). The event's own site counts too (EAPD's stands behind a picture: eapdinterim2027.com)."""
    def key(u: str) -> str:
        return re.sub(r"^https?://(?:www\.)?", "", u.split("#")[0]).rstrip("/").lower()
    done, out = {key(u) for u in (base, *opened)}, {}
    part = re.sub(r"(?is)<(header|footer|nav)\b.*?</\1\s*>", " ", _DROP_RE.sub(" ", own or ""))
    for m in re.finditer(r"""(?is)<a\b[^>]*\bhref\s*=\s*["']([^"'#][^"']*)["'][^>]*>(.*?)</a\s*>""", part):
        text, url = plain(m[2]), urljoin(base, plain(m[1]).strip()).split("#")[0]
        host = re.sub(r"^https?://(?:www\.)?", "", url).split("/")[0]
        site = host not in key(base) and not _NOT_CALENDAR_RE.search(url) and bool((year and year in url) or _SITE_RE.search(text))
        if len(text) > 80 or not (site or _BOOK_RE.search(text) or _BOOK_RE.search(re.sub(r"[-_/]+", " ", url.split("?")[0].split("/", 3)[-1]))):
            continue
        if _NOT_BOOK_RE.search(text) or _NOT_BOOK_RE.search(url) or key(url) in done or (known and known.search(f"{text} {url}")):
            continue
        done.add(key(url))
        out[url] = f"no price saved, and {'the site of the event' if site else 'a registration link'} was not opened: {text or 'link'} ({url})"
    return list(out.values())


_COMMON = set("the and for annual meeting scientific conference congress symposium course workshop society association international world".split())


def own_page(listing: str, base: str, title: str, opened: Iterable[str]) -> str:
    """The link on a shared list that looks like this event's own page and was never opened, else "" (ANZSPM, 1 January 2027: the list
    gave the first day and the town; the last day, the venue, the country and 18 prices stood one click further)."""
    def words(text: str) -> List[str]:
        return [w for w in re.sub(r"[^a-z0-9]+", " ", text.lower()).split() if len(w) > 2]

    def key(u: str) -> str:
        return re.sub(r"^https?://(?:www\.)?", "", u.split("#")[0]).rstrip("/").lower()
    want, done, best = set(words(title)), {key(u) for u in (base, *opened)}, (0.0, "")
    for m in re.finditer(r"""(?is)<a\b[^>]*\bhref\s*=\s*["']([^"'#][^"']*)["'][^>]*>(.*?)</a\s*>""", _DROP_RE.sub(" ", listing or "")):
        text, url = plain(m[2]), urljoin(base, plain(m[1]).strip()).split("#")[0]
        have = set(words(text)) | set(words(url.split("://")[-1].split("/", 1)[-1]))
        hit = {w for w in want & have if not w.isdigit()}
        if not hit - _COMMON or _NOT_BOOK_RE.search(url) or (set(re.findall(r"\b20\d\d\b", url)) - want and not re.search(r"\b20\d\d\b", text)):
            continue
        named = {w for w in want if not w.isdigit()}
        if len(hit) / max(len(named), 1) > best[0]:
            best = (len(hit) / len(named), url)
    return best[1] if best[0] >= 0.75 and key(best[1]) not in done else ""


def on_this_day(page: str, start: str) -> bool:
    return any(d["start"] == start for ln in body(page) for d in find_dates(ln, date(2000, 1, 1)))


def last_day(page: str, start: str) -> str:
    """The last day of a range on this page that begins on `start`, at most ten days later, else ""."""
    runs = [d.get("end") or "" for ln in body(page) for d in find_dates(ln, date(2000, 1, 1)) if d["start"] == start]
    return max((e for e in runs if start < e and (date.fromisoformat(e) - date.fromisoformat(start)).days <= 10), default="")


_MONTH = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def prices_behind(page: str, start: str, saved: Iterable[float] = ()) -> List[float]:
    """The ticket amounts of a page nobody read, if it is about this event: it names the event's month and year, and no amount is one that
    another event of the society was given."""
    lines = body(page)
    when = re.compile(rf"(?i)\b{_MONTH[int(start[5:7]) - 1]}[a-z]*\b.*\b{start[:4]}\b|\b{start[8:10]}[./]{start[5:7]}[./](?:20)?{start[2:4]}\b") if start else None
    if not when or not any(when.search(ln) for ln in lines):            # another event's price page, or next year's
        return []
    known = {round(float(x), 2) for x in saved}
    return [a for a in ticket_amounts(lines) if round(a, 2) not in known]


def _title_words(text: str) -> set:
    return set(re.findall(r"[a-z]{4,}|20\d\d", text.lower())) - _DAY_WORDS


def off_the_list(html: str, base: str, titles: List[str], urls: List[str], today: date,
                 known: Optional[re.Pattern] = None) -> List[str]:
    """Links of a page (menus included) that name an event of this year or later and are not among the events read."""
    have = {u.split("#")[0].rstrip("/").lower() for u in urls}
    words = [_title_words(t) for t in titles]
    out: Dict[str, str] = {}
    for m in re.finditer(r"""(?is)<a\b[^>]*\bhref\s*=\s*["']([^"'#][^"']*)["'][^>]*>(.*?)</a\s*>""", _DROP_RE.sub(" ", html or "")):
        text, url = plain(m[2]), urljoin(base, m[1].strip()).split("#")[0]
        years = [int(y) for y in re.findall(r"\b20[2-4]\d\b", text)]
        days = [d.get("end") or d["start"] for d in find_dates(text, date(2000, 1, 1))]
        # an undated link to this year's meeting counts until June: later in the year the meeting has mostly been held
        if not years or max(years) < today.year + (not days and today.month > 6) or (days and max(days) < today.isoformat()) or len(text) > 160 or not _EVENT_RE.search(text) or _NOT_EVENT_RE.search(text):
            continue
        if url.rstrip("/").lower() in have or (known and known.search(text)):
            continue
        mine = _title_words(text)
        if any(len(mine & w) >= max(2, 0.8 * min(len(mine), len(w))) for w in words):          # a card's link holds more than the title
            continue
        out.setdefault(text.lower(), f"{text} ({url})")
    return list(out.values())


_CALENDAR_RE = re.compile(r"(?i)\b(?:events?|calendar|(?:future|upcoming|annual|our|scientific)?[ -]?meetings?|webinars?|courses?|congress(?:es)?|conferences?|lectures?|workshops?|what.?s[ -]on|diary)\b")
_NOT_CALENDAR_RE = re.compile(r"(?i)past|previous|endorsed|related.events|other.(?:organi[sz]ations|societies)|archive|record|on.?demand|replay|report|galler|photo|abstract|submi|register|registration|login|sign.?in|sponsor|exhibit|grant|award|"
                              r"privacy|policy|terms|e.?learning|library|20[01]\d|202[0-5]|\.(?:pdf|docx?|ics|jpe?g|png)$|mailto:|\?")
_NOT_ITS_DATE_RE = re.compile(r"(?i)\b(?:deadlines?|early|registration|register|abstracts?|submi\w+|clos\w+|open(?:s|ing|ed)?|until|by|before|from|since|updated|posted|published|"
                              r"grants?|awards?|fellowships?|bursar\w*|nominations?|applications?|apply|elections?|terms|membership|expires?|valid|notif\w+|copyright|dinner|copy)\b")


def calendar_pages(html: str, base: str, seen: Iterable[str], most: int = 3) -> List[str]:
    """Other pages of the same site that a menu calls events, meetings, webinars, courses ...: a society may list there what its
    home page or the reader's own list leaves out."""
    done = {u.split("#")[0].rstrip("/").lower() for u in seen}
    host = "/".join(base.split("/")[:3]).replace("://www.", "://")
    out: List[str] = []
    for m in re.finditer(r"""(?is)<a\b[^>]*\bhref\s*=\s*["']([^"'#][^"']*)["'][^>]*>(.*?)</a\s*>""", html or ""):
        text, url = plain(m[2]), urljoin(base, plain(m[1]).strip()).split("#")[0]
        last = re.sub(r"[-_]+", " ", url.rstrip("/").rsplit("/", 1)[-1])
        if not url.replace("://www.", "://").startswith(host + "/") or url.rstrip("/").lower() in done or _NOT_CALENDAR_RE.search(url + " " + text):
            continue
        if len(text) <= 40 and _CALENDAR_RE.search(text) and (_CALENDAR_RE.search(last) or len(text.split()) <= 3):
            done.add(url.rstrip("/").lower())
            out.append(url)
    return out[:most]


_PAGER_RE = re.compile(r"""(?is)<a\b[^>]*\bhref\s*=\s*["']([^"'#]*(?:[?&](?:amp;)?(?:page|paged)=|/page/)\d+/?)["']""")


def more_pages(opened: Dict[str, str]) -> List[str]:
    """Further pages of a list ("?page=2", "/page/2/") that were linked and not opened: a calendar that filled up overnight moves
    its later events there (BAOMS, 30 December 2026)."""
    def key(u: str) -> Tuple[str, str]:                                        # (the list, its page)
        u = u.split("#")[0].replace("&amp;", "&")
        n = re.search(r"(?:[?&](?:page|paged)=|/page/)(\d+)", u)
        return re.sub(r"[?&](?:page|paged)=\d+|/page/\d+", "", u).rstrip("/").lower(), n[1] if n else ""
    have = {key(u) for u in opened}
    first = {base: min(int(n or 0) for b, n in have if b == base) for base, _n in have}
    out: Dict[Tuple[str, str], str] = {}
    for url, html in opened.items():
        for m in _PAGER_RE.finditer(html or ""):
            at = key(urljoin(url, plain(m[1])))
            if at[0] == key(url)[0] and at not in have and int(at[1]) > max(1, first[at[0]]):
                out.setdefault(at, f"a further page of the list was not opened: {urljoin(url, plain(m[1]))}")
    return list(out.values())


def other_dates(html: str, url: str, events: List[Dict[str, Any]], today: date, known: Optional[re.Pattern] = None,
                left_out: Iterable[Tuple[str, str]] = ()) -> List[str]:
    """Lines of a page that carry a coming day on which none of the events read takes place, with the line above them, and
    lines that name a meeting of a later year that was not read. (More than four years off is further than the save step takes.)"""
    lines = body(html)
    spans = [(e["start_date"], e.get("end_date") or e["start_date"]) for e in events] + list(left_out)
    names = [_title_words(f"{e.get('title')} {e['start_date'][:4]}") for e in events]
    here = url.split("#")[0].rstrip("/").lower()                              # an event's own site: its slogans name it, single days before it are its milestones
    own = next((e["start_date"] for e in events if str(e.get("page_url") or "").split("#")[0].rstrip("/").lower() == here), "")
    out: Dict[str, str] = {}
    for i, ln in enumerate(lines):
        if len(ln) > 200 or not re.search(r"\b20[2-4]\d\b", ln) or not re.search(r"[A-Za-z]{3}", ln):
            continue
        above = lines[i - 1] if i and len(lines[i - 1]) < 160 else ""
        below = lines[i + 1] if i + 1 < len(lines) and len(lines[i + 1]) < 160 else ""
        if known and any(known.search(x) for x in (above, ln, below)):
            continue
        days = find_dates(ln, date(2000, 1, 1))
        if days:
            d = days[0]
            end = d.get("end") or d["start"]
            if end <= today.isoformat() or d["start"] > f"{today.year + 4}{today.isoformat()[4:]}" or _NOT_ITS_DATE_RE.search(ln) or _NOT_ITS_DATE_RE.search(above) or any(a <= end and d["start"] <= b for a, b in spans):
                continue
            if own and end == d["start"] < own:
                continue
            out.setdefault(end + d["start"], f"{' | '.join(x for x in (above, ln, below) if x)} ({url})")
        elif len(ln) < 100 and today.year + 4 > max(int(y) for y in re.findall(r"\b(20[2-4]\d)\b", ln)) > today.year and _EVENT_RE.search(ln) \
                and not _NOT_EVENT_RE.search(ln) and not _NOT_ITS_DATE_RE.search(ln) and (not own or own[:4] not in ln):
            mine = _title_words(ln)
            if not any(len(mine & w) >= max(2, 0.8 * min(len(mine), len(w))) for w in names):
                out.setdefault(ln.lower(), f"{ln} ({url})")
    return list(out.values())


def not_yet_held(missed_events: Iterable[str], past_titles: Iterable[str]) -> List[str]:
    """`off_the_list` results without the ones this source listed earlier and has since archived: their links stay on the site."""
    past = [w for w in map(_title_words, past_titles) if w]
    return [m for m in missed_events if not any(len(_title_words(m.rsplit(" (", 1)[0]) & w) >= max(2, 0.8 * len(w)) for w in past)]
