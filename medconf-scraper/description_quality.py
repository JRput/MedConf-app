"""The ONE shared event-description quality check (UX_ROADMAP/TICKET_DESCRIPTIONS.md, Fix 1).

Pure functions: no I/O, no LLM. Used (later) by the insert path, the remediator,
`coverage_report.py`, the rewrite tool and `tools/description_audit.py`.

    check_description(text, *, title, start_date=None, end_date=None, city=None,
                      venue_name=None, prices=None, edition=None, strict_style=True)
        -> QualityResult(ok, reason, detail, flags)

Reason codes (stable strings, also stored as `description_quality`). The first
rule that fires wins, in this order:

  empty             NULL / blank / punctuation only.
  junk_markup       menus / nav runs, JSON / JSON-LD / HTML, CSS, cookie or bot text,
                    placeholder text, raw URLs or e-mail addresses used as content.
  wrong_edition     a year older than the event's, "<ACRONYM> 2025" on a 2026 event,
                    "was held" / "took place" about the event, a different ordinal
                    ("38th" text on a "39th" event).
  template          title / date / place restated as filler ("X: an Advance HE Member
                    Benefit Event running ...", "... listed in the ESAIC events
                    calendar", "Programme ... not yet published"), or LLM hedging.
  fees_admin        fees / VAT / registration / bursary / deadline admin is the content.
  other_event       no overlap with the title's subject AND it names another
                    event / organisation.
  truncated         does not end a sentence (no terminal punctuation, trailing "..."
                    or a cut word / dangling "to", "and", "the").
  too_thin          fewer than 20 words, or just the title.
  contains_logistics a date, fee or venue is stated in the text. The owner's style
                    forbids it (they are shown elsewhere and go stale). It is the
                    only STYLE-only reason: with `strict_style=False` it is reported
                    in `flags` and the result stays ok.

`logistics_contradictions(...)` says which stated dates / prices / places CONTRADICT
the stored fields (the D4 signal). `passes_style(text)` / `style_issues(text)` are the
rewrite tool's output gate: 2-3 sentences, 30-90 words, no dates / fees / venue.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, List, Optional, Sequence

from description_boilerplate import is_boilerplate

REASONS = (
    "empty", "junk_markup", "wrong_edition", "template", "fees_admin",
    "other_event", "truncated", "too_thin", "contains_logistics",
)
# The "broken" reasons: everything except the style-only one.
BROKEN_REASONS = REASONS[:-1]
# Foreman decision (2026-12-05, Level 2): when no good text can be produced for a failing row, only these
# HARMFUL reasons justify blanking the stored text / refusing a new one. `too_thin` and `contains_logistics`
# are not harmful: the stored text is KEPT (coded). One constant, read by tools/rewrite_descriptions.py,
# the remediator rewrite batch and database._apply_description_quality.
NULL_ON_NO_GOOD = frozenset({"empty", "junk_markup", "wrong_edition", "template", "fees_admin",
                             "other_event", "truncated"})

# description_quality code for a NULL written ON PURPOSE (a harmful text refused / nulled by the gate, the
# boilerplate reject list, the rewrite tool or the remediator batch). A plain empty extraction stays 'empty'
# and remains eligible for the fill-empty fixer; only 'blanked' is never refilled.
BLANKED = "blanked"
# A NULL that must NEVER be refilled by the scrape: the stored text was wrong information (foreman-recoded rows).
BLANKED_WRONG_INFO = "blanked_wrong_info"
# A text written by the rewrite tool / trial / remediator batch: the scrape never replaces it (any quality);
# only the rewrite tool or a restore may change it.
REWRITTEN = "rewritten"

MIN_WORDS = 20
# Owner asked for "about 40-80" words (the rewrite prompt still asks for 40-80); the gate accepts 30-90.
STYLE_MIN_WORDS, STYLE_MAX_WORDS = 30, 90
STYLE_MIN_SENTENCES, STYLE_MAX_SENTENCES = 2, 3


@dataclass(frozen=True)
class QualityResult:
    ok: bool
    reason: Optional[str] = None
    detail: Optional[str] = None
    # Soft observations that did not fail the check (e.g. "contains_logistics"
    # when strict_style=False).
    flags: tuple = field(default_factory=tuple)


# ---------------------------------------------------------------- helpers

_MONTHS = ["january", "february", "march", "april", "may", "june", "july",
           "august", "september", "october", "november", "december"]
_MONTH_NUM = {m: i + 1 for i, m in enumerate(_MONTHS)}
_MONTH_NUM.update({m[:3]: i + 1 for i, m in enumerate(_MONTHS)})
_MONTH_NUM["sept"] = 9
_MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"

_STOP = set("""a an the and or of to in on at for with by from as is are was were be been this that these those
it its into about over under their our your you we they he she his her not no but if than then so such can will
may might should would could has have had do does did also more most all any each both other new""".split())
# Words that name a kind of event, not its subject.
_GENERIC = set("""conference congress meeting symposium course workshop webinar annual day days study session sessions
event events series school summit forum update training programme program virtual online national international
european british royal college society association academy joint masterclass seminar lecture live edition
introduction advanced essential essentials practical bootcamp the""".split())


def _norm(t) -> str:
    return re.sub(r"\s+", " ", (t if isinstance(t, str) else "").replace("’", "'")).strip()


def _words(t: str) -> List[str]:
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9'’&-]*", t)


def _sentences(t: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])[\"')\]”]*\s+(?=[A-Z0-9\"'(“])", _norm(t))
    return [p for p in parts if p.strip()]


def _subject_tokens(title: str) -> List[str]:
    toks = []
    for w in re.findall(r"[A-Za-z][A-Za-z'’]+", title or ""):
        lw = w.lower().strip("'’")
        if len(lw) < 3 or lw in _STOP or lw in _GENERIC:
            continue
        toks.append(lw)
    return toks


def _stem(w: str) -> str:
    return w[:5]


def _event_year(start_date, end_date, title) -> Optional[int]:
    for d in (start_date, end_date):
        if d:
            m = re.match(r"(\d{4})", str(d))
            if m:
                return int(m.group(1))
    ys = re.findall(r"\b(20\d\d)\b", title or "")
    return int(ys[-1]) if ys else None


# ---------------------------------------------------------------- junk_markup

_JSON_RX = re.compile(r"\{\s*\"|\"@(?:context|type)\"|\"[a-zA-Z_]+\"\s*:\s*[\"\[{0-9]|\\u[0-9a-f]{4}|\[\s*\{")
_HTML_RX = re.compile(r"</?[a-z][a-z0-9]*(?:\s[^>]*)?>|&(?:nbsp|amp|lt|gt|#\d+);", re.I)
_CODE_RX = re.compile(r"\bfunction\s*\(|\bvar\s+\w+\s*=|\bwindow\.|\bdocument\.|=>\s*\{|\bnull\b.*\bundefined\b|\bdataLayer\b")
_URL_RX = re.compile(r"(?:https?://|www\.)\S+|\b[\w.-]+\.(?:com|org|net|co\.uk|ac\.uk|org\.uk|nhs\.uk|eu|int|edu)(?:/\S*)?\b", re.I)
_EMAIL_RX = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
_COOKIE_RX = re.compile(r"\bcookies?\b.{0,60}\b(accept|consent|browsing|preferences|policy)\b|\baccept (?:all )?cookies\b|"
                        r"\bjavascript (?:is|must be) (?:disabled|enabled)\b|enable javascript|"
                        r"\bskip to (?:main )?content\b|\bprivacy policy\b.{0,40}\bterms\b|page not found|access denied|"
                        r"\bcookie blocking\b|\benable cookies\b|\b(?:MFA|2FA|multi-factor|two-factor) (?:token|code|authentication)\b|"
                        r"\b(?:log|sign)[- ]?in\b.{0,40}\b(?:token|password|credentials)\b|\bsession (?:has )?(?:timed out|expired)\b|"
                        r"\b(?:token|session)s? (?:reset|expire)", re.I)
_NAV_WORDS = set("""home about contact login log sign register registration bursaries bursary accreditation overview
programme program sponsors sponsor exhibitors exhibitor exhibition speakers speaker abstracts abstract venue travel
accommodation news faqs faq committee gallery menu search cart basket members membership donate privacy terms
sitemap events calendar resources downloads archive previous partners schedule agenda
submission submissions awards posters poster highlights""".split())


def _nav_run(raw: str) -> Optional[str]:
    """Menu / heading run: several short lines with no sentence punctuation, or a
    long run of nav vocabulary words."""
    lines = [l.strip() for l in re.split(r"[\r\n]+", raw or "") if l.strip()]
    short = [l for l in lines if len(l.split()) <= 6 and not re.search(r"[.!?]$", l)]
    if len(lines) >= 4 and len(short) >= 4 and len(short) >= 0.6 * len(lines):
        return "run of short heading/menu lines"
    toks = [w.lower() for w in _words(_norm(raw))]
    if len(toks) >= 4:
        run = best = 0
        for w in toks:
            run = run + 1 if w in _NAV_WORDS else 0
            best = max(best, run)
        if best >= 4:
            return "run of navigation words"
    return None


_MAINTENANCE_RX = re.compile(
    r"\bsystem (?:upgrade|maintenance|update)s?\b|\b(?:website|site|server|portal|database) (?:upgrade|maintenance|migration)\b|"
    r"\b(?:scheduled|planned|undergoing|undergo(?:ing)?) (?:site |system |website )?maintenance\b|"
    r"\bpassword (?:update|reset|change)s?\b|\b(?:reset|update|change) your password\b|"
    r"\byour (?:account|login|membership details) (?:will|may|has|have) (?:be|been|need)|"
    r"\bwe (?:are|will be) (?:upgrading|migrating|updating) (?:our|the) (?:system|website|site|database)\b", re.I)


def _check_junk(raw: str, t: str) -> Optional[str]:
    if is_boilerplate(raw):
        return "site-wide boilerplate (shared reject list)"
    if _JSON_RX.search(raw):
        return "JSON / JSON-LD in text"
    if _HTML_RX.search(raw):
        return "HTML markup in text"
    if _CODE_RX.search(raw):
        return "script / code in text"
    if _COOKIE_RX.search(t):
        return "cookie / error-page text"
    if re.search(r"\bmeeting id\b|\bpasscode\b|\bdial[- ]in (?:number|code)\b", t, re.I):
        return "meeting credentials in text"
    if _MAINTENANCE_RX.search(t):
        return "site maintenance / account notice"
    if re.search(r"lorem ipsum", t, re.I):
        return "placeholder text"
    if re.search(r"(.)\1{5,}|[|•·►»]{2,}|\s[|►»]\s", t):
        return "separator run / menu glyphs"
    if re.search(r"does not allow connection|content delivery network|enable cookies|checking your browser", t, re.I):
        return "network / error-page text"
    other = len(_words(_EMAIL_RX.sub(" ", _URL_RX.sub(" ", t))))
    if _URL_RX.search(t) and other < 15:
        return "raw URL is the content"
    if _EMAIL_RX.search(t) and other < 15:
        return "e-mail address is the content"
    return _nav_run(raw)


# ---------------------------------------------------------------- template

_TEMPLATE_PATTERNS = [
    r"\blisted (?:in|on) the \w+ events? calendar\b",
    r"\bthe event website has the programme and registration\b",
    r"\ban? (?:advance he )?[\w ]{0,30}(?:member (?:benefit|bundle)|aurora|elevate|programme) event running\b",
    r"\bsee the booking page for programme details\b",
    r"\bis an? \w+ educational meeting for [\w ]+ professionals running\b",
    r"\bregistration and full details on the \w+ (?:meeting )?calendar\b",
    r"\bonline event organised by \w+, \d",
    r"\b(?:programme|registration|booking|programme and booking|further|full)(?: and (?:registration|booking|programme))? "
    r"(?:details|information)? ?(?:have|has|are|is) not (?:yet |been )*(?:been )?(?:published|announced|confirmed|available)",
    r"\b(?:details|dates|fees|programme) (?:are|is) (?:yet )?to be (?:announced|confirmed)\b",
    r"\bbookings? opening soon\b",
    r"\bsave the date\b[!.]?\s*(?:read more)?",
    r"\bread more\b\s*$",
    r"\bdates are listed on the\b",
    r"\borganised by [\w ()&-]{2,60}\.?$",
    r"\blikely related to\b|\bappears to be (?:a|an|the)\b|\bit is unclear\b|\bno (?:further|additional) information\b|"
    r"\bas an ai\b|\bi (?:could not|cannot|can't) (?:find|determine)\b",
]
_TEMPLATE_RX = [re.compile(p, re.I) for p in _TEMPLATE_PATTERNS]

_FILLER_WORDS = set("""event meeting congress conference course webinar organised organized running held taking place
programme program registration booking details information website page calendar listed see full more available
published yet announced online delivered person site members member benefit bundle educational professionals
annual save date dates bookings opening soon read held hosted scheduled""".split())


def _residual_words(t: str, title: str, city=None, venue_name=None) -> int:
    """Content words left once the title, dates, places and filler vocabulary are removed."""
    s = t.lower()
    if title:
        s = s.replace(_norm(title).lower(), " ")
    for place in (city, venue_name):
        if place:
            s = s.replace(_norm(place).lower(), " ")
    s = re.sub(r"\b\d{1,4}(?:st|nd|rd|th)?\b|\b" + _MON + r"\b|\b(?:mon|tues?|wednes|thurs?|fri|satur|sun)day\b", " ", s)
    n = 0
    for w in re.findall(r"[a-z]{3,}", s):
        if w in _STOP or w in _FILLER_WORDS:
            continue
        n += 1
    return n


def _check_template(t: str, title: str, city, venue_name) -> Optional[str]:
    for rx in _TEMPLATE_RX:
        m = rx.search(t)
        if m:
            return f"template wording: '{m.group(0)[:60]}'"
    nt = _norm(title).lower()
    if nt and len(nt) >= 8 and nt in t.lower() and len(_words(t)) < 45:
        if _residual_words(t, title, city, venue_name) <= 5:
            return "restates title / date / place without further content"
    return None


# ---------------------------------------------------------------- fees_admin

_ADMIN_RX = re.compile(
    r"\b(?:vat|fees?|prices?|pricing|rates?|tickets?|discounts?|concessions?|early[- ]bird|super early|"
    r"bursar(?:y|ies)|deadlines?|payments?|invoices?|refunds?|cancellations?|booking|bookings|registration|register|"
    r"registrations|key dates|abstract submission|member(?:s|ship)? benefits?|reduced rates?|exempt)\b", re.I)
_ADMIN_START_RX = re.compile(
    r"^(?:all prices|prices?\b|fees?\b|key dates|registration (?:is |now )|booking (?:is |now )|early[- ]bird|"
    r"important dates|how to (?:register|book)|please (?:visit|register|book))", re.I)


def _check_admin(t: str) -> Optional[str]:
    if _ADMIN_START_RX.search(t):
        return "opens with fee / registration / date admin"
    n = len(_words(t))
    hits = len(_ADMIN_RX.findall(t))
    if n and hits >= 2 and hits / n >= 0.12:
        return f"{hits} fee/registration admin terms in {n} words"
    sents = _sentences(t)
    if len(sents) >= 2:
        admin = sum(1 for s in sents if len(_ADMIN_RX.findall(s)) >= 1)
        if admin == len(sents):
            return "every sentence is fee / registration admin"
    return None


# ---------------------------------------------------------------- wrong_edition

_PAST_RX = re.compile(r"\b(?:was|were|has been|had been) held\b|\btook place\b|\bwas attended\b|"
                      r"\battracted (?:over |more than |around )?\d+|\bwas a great success\b|\blast year'?s\b|"
                      r"\bwere (?:presented|delivered)\b", re.I)
_DEADLINE_CTX = re.compile(r"\b(?:abstracts?|submissions?|deadline|opens?|closes?|closing|closed|register|registration|"
                           r"early[- ]bird|until|before|by|applications?|apply)\b", re.I)
_OCCURS_RX = re.compile(r"\b(?:will (?:take place|be held|run)|(?:takes?|taking) place|is held|returns?|runs?|running)\b", re.I)
_ORD_RX = re.compile(r"\b(\d{1,3})(?:st|nd|rd|th)\b\s+((?:[A-Za-z'’-]+\s+){0,3}[A-Za-z'’-]+)")
_DATE_CTX_SKIP = re.compile(r"\b(?:since|founded|established|published|updated|revised|guideline|guidelines|launched|"
                            r"created|formed|first held in|in the \d{4}s)\b", re.I)


def _check_edition(t: str, title: str, start_date, end_date, edition) -> Optional[str]:
    m = _PAST_RX.search(t)
    if m:
        return f"past tense about the event: '{m.group(0)}'"
    year = _event_year(start_date, end_date, title)
    if year:
        for s in _sentences(t):
            if _DATE_CTX_SKIP.search(s):
                continue
            for ym in re.finditer(r"\b(20\d\d|19\d\d)\b", s):
                y = int(ym.group(1))
                if y >= year:
                    continue
                before = s[max(0, ym.start() - 28):ym.start()].lower()
                prev = re.findall(r"[a-z]+", before)[-1:] or [""]
                has_month = re.search(r"\b" + _MON + r"\b", before) is not None
                if _DEADLINE_CTX.search(s):
                    continue  # "abstracts open 1 December 2026": a date for THIS edition's admin
                # "<TITLE WORD> 2025 will take place": the older year sits next to a title word.
                near_title = (prev[0] in {w.lower() for w in re.findall(r"[A-Za-z]+", title or "")} and prev[0] not in _STOP
                              and _OCCURS_RX.search(s) is not None)
                if has_month and not near_title:
                    start = _to_date(start_date)
                    mon = _MONTH_NUM[re.findall(_MON, before, re.I)[-1].lower()] if has_month else 1
                    if start and (start.year - y) * 12 + (start.month - mon) < 11:
                        continue  # a pre-event admin date ("programme available December 2026")
                if has_month or near_title:
                    return f"year {y} older than the event's {year}"
    # Ordinal edition: "38th European Congress of Pathology" on a "39th ..." event.
    tm = _ORD_RX.search(title or "")
    own = int(edition) if isinstance(edition, int) else (int(tm.group(1)) if tm else None)
    if own is not None:
        subj = {_stem(w.lower()) for w in re.findall(r"[A-Za-z]{4,}", tm.group(2))} if tm else set()
        for om in _ORD_RX.finditer(t):
            n = int(om.group(1))
            words = {_stem(w.lower()) for w in re.findall(r"[A-Za-z]{4,}", om.group(2))}
            if n != own and (not subj or len(words & subj) >= 1):
                return f"edition {n}th stated for edition {own}"
    return None


# ---------------------------------------------------------------- other_event

_COMMON_ACRONYMS = set("""NHS CPD UK GP GPS USA EU ICU AI MRI CT PET DNA RNA HIV AIDS COVID SARS UKCA CCT FRCS FRCR MRCP MRCS MRCGP
MDT PDF BMA GMC NICE WHO USD GBP EUR VAT FAQ ECG ENT ARCP OSCE UTI COPD CPR ALS BLS ILS PILS CV EEG MD PHD MSC MBA""".split())
_CAPS_WORDS = set("STATE NOTE FREE OPEN NEW LIVE ONLINE VIRTUAL PLEASE CLOSED BOOK HOME NEWS MORE".split())
_ORG_RX = re.compile(
    r"\b(?:(?:[A-Z][A-Za-z&'-]+\s+){1,5}(?:Society|College|Association|Academy|Institute|Federation|Foundation|Network|"
    r"Trainees'? (?:Teaching )?Weekend)\b|(?:Society|College|Association|Academy|Institute|Federation|Foundation)\s+(?:of|for)\s+"
    r"(?:the\s+)?(?:[A-Z][a-z]+\s?){1,4})")
_ORG_CTX = re.compile(r"(?:organised|organized|run|hosted|delivered|led|joined|jointly|collaboration|collaborating|"
                      r"partnership|together|with|under|by|and)\s+(?:by\s+|with\s+|the\s+)?$", re.I)


_EVENT_NOUN_RX = re.compile(r"(?i)\b(?:congress|conference|meeting|symposium|course|summit|forum|convention|annual)\b")
_EVENT_EDITION_RX = re.compile(r"\b(?:19|20)\d\d\b|\b\d{1,3}(?:st|nd|rd|th)\b")
_ORG_STOP = {"of", "for", "and", "the", "in", "&"}


def _initials(name: str) -> str:
    return "".join(w[0] for w in re.findall(r"[A-Za-z][A-Za-z'’-]*", name) if w.lower() not in _ORG_STOP).lower()


def _is_own_org(name: str, own: Sequence[str]) -> bool:
    """True when the named organisation / acronym is the row's own society, organiser or event acronym:
    its initials (or the acronym itself) prefix-match one of `own` (society code, society name, title
    acronyms) in either direction, or it is the same phrase."""
    low = name.lower()
    ini = _initials(name) if " " in name.strip() else low
    for o in own:
        o = (o or "").strip()
        if not o:
            continue
        ol = o.lower()
        if ol == low or ol in low or low in ol:
            return True
        oi = _initials(o) if " " in o else ol
        for a, b in ((ini, ol), (ini, oi), (oi, low)):
            if len(a) >= 2 and len(b) >= 2 and (a.startswith(b) or b.startswith(a)):
                return True
    return False


def _names_an_event(t: str, start: int, end: int) -> bool:
    """The named organisation is part of an EVENT mention: a congress/conference/meeting/course word and a
    year or ordinal edition within a short window of it (an acronym in a list of assessment methods is not)."""
    w = t[max(0, start - 40):end + 60]
    return bool(_EVENT_NOUN_RX.search(w) and _EVENT_EDITION_RX.search(w))


def _check_other_event(t: str, title: str, organiser: Sequence[str] = ()) -> Optional[str]:
    subj = _subject_tokens(title)
    if not subj:
        return None
    stems = {_stem(s) for s in subj}
    low = t.lower()
    text_stems = {_stem(w) for w in re.findall(r"[a-z]{3,}", low)}
    if stems & text_stems:
        return None
    # Title acronyms ("ESOC") also match as a prefix of text words ("ESO's").
    for s in subj:
        if len(s) >= 3 and re.search(r"\b" + re.escape(s[:3]), low) and len(s) <= 5 and s.isalpha() and s.upper() in (title or ""):
            return None
    title_up = set(re.findall(r"\b[A-Z]{3,}\b", title or ""))
    own = list(organiser or ()) + sorted(title_up)
    acr = []
    for m in re.finditer(r"\b[A-Z]{4,}\b", t):
        a = m.group(0)
        if a in _COMMON_ACRONYMS or a in title_up or a in _CAPS_WORDS or _is_own_org(a, own):
            continue
        if _ORG_CTX.search(t[max(0, m.start() - 24):m.start()]) or re.match(r"\s*[,&]\s*[A-Z]{3,}|\s+and\s+[A-Z]{3,}", t[m.end():m.end() + 8]):
            if _names_an_event(t, m.start(), m.end()):
                acr.append(a)
    org = None
    for m in _ORG_RX.finditer(t):
        if not _is_own_org(m.group(0), own) and _names_an_event(t, m.start(), m.end()):
            org = m
            break
    if acr or org:
        return f"no overlap with title subject; names '{(acr[0] if acr else org.group(0))}'"
    return _lead_kind_mismatch(t, title, own, title_up)


_LEAD_KIND_RX = re.compile(r"(?i)^\s*(?:this|the|our)\s+(?:[a-z-]+\s+){0,2}?(webinar|course|workshop|masterclass|seminar|symposium)\b")
_TITLE_BIG_RX = re.compile(r"(?i)\b(?:congress|conference|annual meeting|summit|convention)\b")


def _lead_kind_mismatch(t: str, title: str, own: Sequence[str], title_up: set) -> Optional[str]:
    """The text opens by calling THIS event a webinar/course/workshop/... while the title is a congress or
    conference, and it names another organisation (acronym or society) not the row's own: a pasted description
    of a different event. (BOA Annual Congress carrying a BOTA / BESS / NJR webinar blurb.)"""
    m = _LEAD_KIND_RX.match(t)
    if not m or not _TITLE_BIG_RX.search(title or "") or re.search(r"(?i)\b" + m.group(1) + r"\b", title or ""):
        return None
    for a in re.finditer(r"\b[A-Z]{3,}\b", t):
        w = a.group(0)
        if w in _COMMON_ACRONYMS or w in title_up or w in _CAPS_WORDS or _is_own_org(w, own):
            continue
        return f"text describes a {m.group(1).lower()} run with '{w}', not this {_TITLE_BIG_RX.search(title).group(0).lower()}"
    return None


# ---------------------------------------------------------------- truncated

# Words a sentence cannot end on. Copulas ("...our other courses are."), demonstratives and "about"/"then"
# can close a real sentence, so they are not listed.
_DANGLING = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "at", "for", "with", "by", "from", "as",
             "invited", "including", "such", "into", "their", "our", "its", "your", "will", "can", "may",
             "also", "both", "between", "through", "than", "per", "via", "but", "if", "when", "while",
             "where", "which", "who", "that"}


def _check_truncated(t: str) -> Optional[str]:
    if re.search(r"(?:…|\.{3,}|\[\.\.\.\]|\[…\])\s*$", t):
        return "ends with an ellipsis"
    if not re.search(r"[.!?][\"')\]”’]*$", t):
        last = (_words(t) or [""])[-1]
        return f"does not end a sentence (ends '...{t[-25:]}')"
    last = (_words(t) or [""])[-1].lower()
    if last in _DANGLING and not t.endswith("etc."):
        return f"ends on dangling word '{last}'"
    return None


# ---------------------------------------------------------------- logistics

_DATE_PATTERNS = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b\d{1,2}(?:st|nd|rd|th)?(?:\s*(?:-|–|—|&|and|to)\s*\d{1,2}(?:st|nd|rd|th)?)?\s+(?:of\s+)?" + _MON + r"\b(?:\s+\d{4})?", re.I),
    re.compile(r"\b" + _MON + r"\s+\d{1,2}(?:st|nd|rd|th)?(?:\s*(?:-|–|—)\s*\d{1,2})?(?:,?\s+\d{4})?\b", re.I),
    re.compile(r"\b" + _MON + r"\s+\d{4}\b", re.I),
    re.compile(r"\b(?:mon|tues?|wednes|thurs?|fri|satur|sun)day\s+\d{1,2}\b", re.I),
    re.compile(r"\b\d{1,2}[/.]\d{1,2}[/.]\d{2,4}\b"),
    re.compile(r"\b\d{1,2}[:.]\d{2}\s*(?:am|pm)?\s*(?:-|–|to)\s*\d{1,2}[:.]\d{2}\b|\b\d{1,2}:\d{2}\b", re.I),
]
_PRICE_RX = re.compile(r"(?:[£$€]|\b(?:GBP|USD|EUR|CHF|HKD|SGD|BRL)\s?)\s?\d[\d,]*(?:\.\d{1,2})?|"
                       r"\b\d[\d,]*(?:\.\d{1,2})?\s?(?:GBP|USD|EUR|pounds|euros|dollars)\b", re.I)
_FEEWORD_RX = re.compile(r"\b(?:free of charge|free to attend|no charge|costs?|per (?:delegate|person)|early[- ]bird)\b|\bfees? (?:is|are|of|from|start)", re.I)
_VENUE_PHRASE_RX = re.compile(r"\b(?:held|taking place|takes place|take place|hosted|located|based)\s+(?:[^.]{0,60}?\s)?(?:at|in)\s+(?!the (?:UK|NHS)\b)[A-Z]")


_ORG_OF_PLACE_RX = r"(?:College|Faculty|Society|Association|Academy|Institute|University|Council|Federation|School|Hospital)s?\s+(?:of|for)\s+(?:[A-Za-z&'’-]+\s+){0,4}?"


def _place_is_not_venue(place: str, t: str, title: str) -> bool:
    """A place name that is part of the event's TITLE ("San Antonio Breast Cancer Symposium") or of an
    organiser's name ("Royal College of Surgeons of Edinburgh") is not a venue mention."""
    ep = re.escape(place)
    word = r"(?<![A-Za-z])" + ep + r"(?![A-Za-z])"
    if re.search(word, _norm(title), re.I):
        return True
    rest = re.sub(_ORG_OF_PLACE_RX + ep + r"(?![A-Za-z])", " ", t)
    return not re.search(word, rest, re.I)


def _find_logistics(t: str, city=None, venue_name=None, title: str = "") -> List[str]:
    out: List[str] = []
    for rx in _DATE_PATTERNS:
        for m in rx.finditer(t):
            out.append("date: " + m.group(0).strip())
    for m in _PRICE_RX.finditer(t):
        out.append("fee: " + m.group(0).strip())
    m = _FEEWORD_RX.search(t)
    if m:
        out.append("fee: " + m.group(0).strip())
    for place in (city, venue_name):
        p = _norm(place)
        if len(p) >= 4 and re.search(r"(?<![A-Za-z])" + re.escape(p) + r"(?![A-Za-z])", t, re.I) \
                and not _place_is_not_venue(p, t, title):
            out.append("venue: " + p[:60])
    m = _VENUE_PHRASE_RX.search(t)
    if m:
        out.append("venue: " + m.group(0)[-40:])
    m = _URL_RX.search(t) or _EMAIL_RX.search(t)
    if m:
        out.append("link: " + m.group(0)[:50])
    # de-duplicate, keep order
    seen, res = set(), []
    for o in out:
        if o.lower() not in seen:
            seen.add(o.lower())
            res.append(o)
    return res


# ---- parsing stated dates / prices / places and comparing to stored fields

def _to_date(s) -> Optional[date]:
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(s or ""))
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _stated_dates(t: str):
    """Yield (year|None, month, day|None, text) for each date the text states."""
    seen = set()
    for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})\b", t):
        yield (int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(0))
        seen.add(m.span())
    pat1 = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?(?:\s*(?:-|–|—|&|and|to)\s*(\d{1,2})(?:st|nd|rd|th)?)?\s+(?:of\s+)?(" + _MON + r")\b(?:\s+(\d{4}))?", re.I)
    for m in pat1.finditer(t):
        mon = _MONTH_NUM[m.group(3).lower()]
        yr = int(m.group(4)) if m.group(4) else None
        for d in {m.group(1), m.group(2)} - {None}:
            yield (yr, mon, int(d), m.group(0))
    pat2 = re.compile(r"\b(" + _MON + r")\s+(\d{1,2})(?:st|nd|rd|th)?(?:\s*(?:-|–|—)\s*(\d{1,2}))?(?:,?\s+(\d{4}))?\b", re.I)
    for m in pat2.finditer(t):
        mon = _MONTH_NUM[m.group(1).lower()]
        yr = int(m.group(4)) if m.group(4) else None
        for d in {m.group(2), m.group(3)} - {None}:
            yield (yr, mon, int(d), m.group(0))
    pat3 = re.compile(r"\b(" + _MON + r")\s+(\d{4})\b", re.I)
    for m in pat3.finditer(t):
        yield (int(m.group(2)), _MONTH_NUM[m.group(1).lower()], None, m.group(0))


def _date_contradiction(stated, start: Optional[date], end: Optional[date]) -> bool:
    yr, mon, day, _ = stated
    if not start:
        return False
    end = end or start
    if day is not None and yr is not None:
        try:
            d = date(yr, mon, day)
        except ValueError:
            return True
        return not (start <= d <= end)
    if day is None:  # month + year
        ym = (yr, mon)
        return not ((start.year, start.month) <= ym <= (end.year, end.month))
    # day + month, no year: compare against the stored dates ignoring the year
    for y in {start.year, end.year}:
        try:
            if start <= date(y, mon, day) <= end:
                return False
        except ValueError:
            pass
    return True


def _amount(s: str) -> Optional[float]:
    m = re.search(r"\d[\d,]*(?:\.\d{1,2})?", s)
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


_PLACE_AFTER_RX = re.compile(r"\b(?:at|in)\s+((?:the\s+)?[A-Z][\w'’&.-]*(?:\s+(?:of|and|the|de|du|von|&)?\s*[A-Z][\w'’&.-]*)*)")
_PLACE_VERB_RX = re.compile(r"\b(?:held|taking place|takes place|take place|hosted|located|based)\b")


def _stated_places(t: str) -> List[str]:
    places = []
    for s in _sentences(t):
        m = _PLACE_VERB_RX.search(s)
        if not m:
            continue
        for pm in _PLACE_AFTER_RX.finditer(s[m.end():]):
            p = pm.group(1).strip()
            if p.lower() in {"the uk", "the nhs", "uk", "nhs"} or p.lower().startswith("the uk"):
                continue
            places.append(p)
    return places


def logistics_contradictions(text, *, start_date=None, end_date=None, city=None,
                             venue_name=None, prices: Optional[Iterable[float]] = None) -> List[str]:
    """Dates / prices / places stated in `text` that CONTRADICT the stored fields
    (D4). A field that is not stored cannot be contradicted, so it is skipped."""
    t = _norm(text)
    if not t:
        return []
    out: List[str] = []
    start, end = _to_date(start_date), _to_date(end_date)
    if start and not end:
        end = start
    for st in _stated_dates(t):
        if _date_contradiction(st, start, end):
            out.append("date contradicts stored dates: " + st[3])
    tier_prices = sorted({round(float(p), 2) for p in (prices or []) if p is not None})
    if tier_prices:
        for m in _PRICE_RX.finditer(t):
            a = _amount(m.group(0))
            if a is not None and not any(abs(a - p) < 0.51 for p in tier_prices):
                out.append("price contradicts stored tiers: " + m.group(0).strip())
    stored = [_norm(x).lower() for x in (city, venue_name) if _norm(x)]
    if stored:
        for p in _stated_places(t):
            pl = re.sub(r"^the\s+", "", p.lower())
            if not any(pl in s or s in pl for s in stored):
                out.append("place contradicts stored city/venue: " + p)
    return out


# ---------------------------------------------------------------- public API

def check_description(text, *, title: str = "", start_date=None, end_date=None, city=None,
                      venue_name=None, prices: Optional[Iterable[float]] = None,
                      edition: Optional[int] = None, strict_style: bool = True,
                      organiser: Sequence[str] = ()) -> QualityResult:
    """Run every rule; return the first failing reason (see module docstring).
    `organiser`: the row's own society code / name (a text naming its own organiser is not "another event")."""
    raw = html.unescape(text) if isinstance(text, str) else ""     # "T&amp;O" is not markup
    t = _norm(raw)
    if not t or not re.search(r"[A-Za-z0-9]", t):
        return QualityResult(False, "empty")
    for reason, detail in (
        ("junk_markup", _check_junk(raw, t)),
        ("wrong_edition", _check_edition(t, title, start_date, end_date, edition)),
        ("template", _check_template(t, title, city, venue_name)),
        ("fees_admin", _check_admin(t)),
        ("other_event", _check_other_event(t, title, organiser)),
        ("truncated", _check_truncated(t)),
    ):
        if detail:
            return QualityResult(False, reason, detail)
    n = len(t.split())
    if n < MIN_WORDS:
        return QualityResult(False, "too_thin", f"{n} words")
    if _norm(title).lower().rstrip(".") == t.lower().rstrip("."):
        return QualityResult(False, "too_thin", "just the title")
    log = _find_logistics(t, city, venue_name, title)
    if log:
        detail = "; ".join(log[:4])
        if strict_style:
            return QualityResult(False, "contains_logistics", detail)
        return QualityResult(True, None, None, ("contains_logistics",))
    return QualityResult(True)


def style_issues(text, *, city=None, venue_name=None, title: str = "") -> List[str]:
    """Why `text` is not in the owner's style (empty list = it is): 2-3 sentences,
    40-80 words, no dates / fees / venue."""
    t = _norm(text)
    if not t:
        return ["empty"]
    issues = []
    ns, nw = len(_sentences(t)), len(_words(t))
    if not (STYLE_MIN_SENTENCES <= ns <= STYLE_MAX_SENTENCES):
        issues.append(f"{ns} sentences (want {STYLE_MIN_SENTENCES}-{STYLE_MAX_SENTENCES})")
    if not (STYLE_MIN_WORDS <= nw <= STYLE_MAX_WORDS):
        issues.append(f"{nw} words (want {STYLE_MIN_WORDS}-{STYLE_MAX_WORDS})")
    log = _find_logistics(t, city, venue_name, title)
    if log:
        issues.append("logistics: " + "; ".join(log[:3]))
    return issues


def passes_style(text, *, city=None, venue_name=None, title: str = "") -> bool:
    return not style_issues(text, city=city, venue_name=venue_name, title=title)
