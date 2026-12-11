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
  contains_logistics a fee word or price (early bird, per delegate, free of charge, GBP 250), a link /
                    e-mail or a registration instruction is stated in the text. Round C
                    (owner, 2026-12-06): dates, months, years, city and venue are ALLOWED and
                    no longer count. It is the only STYLE-only reason: with
                    `strict_style=False` it is reported in `flags` and the result stays ok.

Round C additions: cookie / consent-widget text, joining instructions (meeting ID, passcode, "join the meeting
here") and pasted menu-heading runs are `junk_markup`; a short text that ONLY says when / where the event is, or
invites to it, is `template`.

`logistics_contradictions(...)` says which stated dates / prices / places CONTRADICT
the stored fields (the D4 signal). PLACES FAIL CLOSED (FV-F, owner 2026-12-06): any known city / country / region the text
names that is not the stored city / region / country (or a container of it) or part of the title / venue conflicts - see
`place_conflicts`. `passes_style(text)` / `style_issues(text)` are the
rewrite tool's output gate: no fees / links (no sentence-count or length limit since owner update 3).

Owner update 3 (2026-12-06): `describes_event(text, row)` is the code-only POSITIVE check (the text names the event or its
subject AND says what it is or covers; login prompts, hotel / travel booking, prices, venue-only lines, name lists, menus,
consent text, error pages and newsletter / social prompts are "about something else"), and `trim_for_publish(text, row)`
removes fee sentences, society sentences, conflicting place / date sentences, off-topic sentences and postcodes, and
returns the remainder only when it passes `describes_event`.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable, List, Optional, Sequence, Tuple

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


def _sentences(t: str, keep_quotes: bool = False) -> List[str]:
    """Split on sentence ends. `keep_quotes`: only collapse whitespace (trim_for_publish must not turn ’ into ')."""
    base = re.sub(r"\s+", " ", t if isinstance(t, str) else "").strip() if keep_quotes else _norm(t)
    parts = re.split(r"(?<=[.!?])[\"')\]”]*\s+(?=[A-Z0-9\"'(“])", base)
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


# Round C (owner, 2026-12-06): cookie / consent widget text (PAS 2990), joining instructions (RCR 1706/1707) and
# runs of Title-Case menu headings (SABCS 1096) are hard junk.
# Anchored to consent-WIDGET context (FV-A M2, 2026-12-06): ordinary prose such as "patients who accept or decline
# treatment", "when imaging is strictly necessary" or "how to manage consent" is never junk. A text is a consent widget
# when it has an unfilled template placeholder, cookie wording, an Accept/Deny BUTTON RUN, "strictly necessary" next to
# cookies / "always active", two or more widget labels, or a single widget label in a very short text.
_CONSENT_RX = re.compile(
    r"\{title\}|\{\{[^}]{0,40}\}\}|"
    r"\bcookie (?:preferences|settings|banner|policy|notice|consent)\b|"
    r"\b(?:accept|reject|decline|deny)(?: all| optional| non-essential)? cookies\b|"
    r"\bstrictly necessary(?:\W{1,3}(?:cookies?|always active)\b|(?=.{0,40}\bcookies?\b))|"
    r"(?-i:\bStrictly [Nn]ecessary [Oo]nly\b)|"
    r"\b(?:cookies?|consent)\b.{0,40}\bstrictly necessary\b|"
    r"\bfunctional cookies\b|\bthird[- ]party cookies\b|"
    r"\b(?:performance|targeting|advertising|analytics|necessary|essential|marketing) cookies\b|\bcookies are used\b|"
    r"\bthis (?:site|website) uses cookies\b", re.I)
# FV-C1 N7: a BUTTON RUN is capitalised labels set side by side with no sentence punctuation between them ("Accept
# Deny", "Accept all Reject all", "Reject | Accept"); lower-case "patients who accept, refuse or withdraw" is prose.
# The lower-case form counts only with the word "cookie(s)" close by.
_CONSENT_BUTTONS_RX = re.compile(
    r"(?-i:\b(?:Accept|Allow)(?: [Aa]ll)?[ \t|/·•-]{1,3}(?:Deny|Reject|Decline|Refuse)(?: [Aa]ll)?\b|"
    r"\b(?:Deny|Reject|Decline|Refuse)(?: [Aa]ll)?[ \t|/·•-]{1,3}(?:Accept|Allow)(?: [Aa]ll)?\b)")
_CONSENT_BUTTONS_LOWER_RX = re.compile(
    r"\b(?:accept|allow)(?: all)?\W{0,3}(?:deny|reject|decline|refuse)(?: all)?\b|"
    r"\b(?:deny|reject|decline|refuse)(?: all)?\W{0,3}(?:accept|allow)(?: all)?\b", re.I)
_CONSENT_LABEL_RX = re.compile(
    r"\b(?:manage consent|view preferences|save preferences|consent preferences|consent manager)\b", re.I)


def _consent_widget(t: str) -> bool:
    if _CONSENT_RX.search(t) or _CONSENT_BUTTONS_RX.search(t):
        return True
    for m in _CONSENT_BUTTONS_LOWER_RX.finditer(t):
        if re.search(r"(?i)\bcookies?\b", t[max(0, m.start() - 80):m.end() + 80]):
            return True
    labels = {m.group(0).lower() for m in _CONSENT_LABEL_RX.finditer(t)}
    return len(labels) >= 2 or (len(labels) == 1 and len(t.split()) <= 10)


_JOINING_RX = re.compile(
    r"\bmeeting id\b|\bpasscode\b|\bpassword:|\bdial[- ]in (?:number|code|details|link|instructions)\b|"
    r"\bjoin (?:the|this) (?:meeting|webinar|session|call) (?:here|via|using|by|at|online)\b|\bjoining instructions\b|"
    r"\bclick (?:here|the link) to join\b|\b(?:zoom|teams|webex) (?:link|meeting id|details)\b", re.I)
_TC_CONNECTORS = {"of", "the", "and", "for", "in", "to", "&", "on", "with", "a", "an", "at", "by"}


_MENU_LEXICON = _NAV_WORDS | {"goals", "audience", "target", "committee", "planning", "executive", "location", "objectives",
                              "aims", "faculty", "organisers", "organizers", "board", "welcome", "topics", "themes"}


def _heading_run(t: str) -> Optional[str]:
    """A pasted menu / section-heading list with the newlines lost ("Goals of the Symposium Target Audience Symposium
    Location Executive Committee ..."): >= 10 consecutive Title-Case words / connectors with no sentence punctuation
    that hold >= 4 DISTINCT menu words (goals, audience, committee, programme, venue, ...). A long organiser name in a real
    sentence has no menu words and is not flagged."""
    run: List[str] = []
    for tok in t.split():
        bare = re.sub(r"[^\w&]+$", "", tok)
        is_cap = bool(bare) and (bare[0].isupper())
        if is_cap or bare.lower() in _TC_CONNECTORS:
            run.append(bare.lower())
            if len(run) >= 10 and len({w for w in run if w in _MENU_LEXICON}) >= 4:
                return "run of Title-Case menu headings"
            if re.search(r"[.!?,;:]$", tok):
                run = []
        else:
            run = []
    return None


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
    if _JOINING_RX.search(t):
        return "meeting credentials / joining instructions in text"
    if _consent_widget(t):
        return "cookie / consent widget text"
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
    return _nav_run(raw) or _heading_run(t)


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


_TAKE_PLACE_RX = re.compile(r"\b(?:will )?(?:take|takes|taking) place\b|\bwill be held\b|\bis (?:being )?held\b|\bis (?:being )?hosted (?:at|in)\b", re.I)
_DATEPLACE_FILLER = set("""take takes taking place held will from with also through dedicated platform sessions session available
hybrid virtual online face person attendance options option hosted event events congress conference meeting symposium
united kingdom states republic city centre center join invite invited invitation pleased delighted announce announced
welcome welcoming look forward returning returns return once again mark third annual next series delegates attendees
details follow soon further more information thank everyone participated""".split())


# Row 1654 (data contract ON only): "The course takes place at Bedruthan Hotel & Spa in Mawgan Porth, Cornwall, on 12 and 13
# January 2027." The WHOLE "takes place at X in Y, Z, on <dates>" clause is filler - not just the words a gazetteer knows.
_PLACE_CLAUSE_RX = re.compile(
    r"(?i)\b(?:(?:will\s+)?(?:take|takes|taking)\s+place|(?:will\s+be\s+|is\s+|being\s+)?held|hosted|located|based)\s+"
    r"(?:at|in|near|outside)\b[^.!?]*")


def _contract_on_for_row(row) -> bool:
    """True when the data contract is ON for the row's source (env DATA_CONTRACT_SOURCES). Never raises."""
    try:
        import data_contract
        return bool(data_contract.contract_on((row or {}).get("source_id")))
    except Exception:  # noqa: BLE001
        return False


def _uninformative(t: str, title: str, city, venue_name, min_words: int = MIN_WORDS, max_left: int = 4,
                   strip_place_clause: bool = False) -> bool:
    """Round C: dates and places are allowed in a description, but a short text that ONLY says when and where the event
    happens, or invites to it ("The ESMO ... Congress 2027 will take place from 16 to 18 June 2027 in Vienna, Austria.",
    "Join us on 16 March at the studio, Birmingham, for the BSG ... event") describes nothing. True when the text is
    <= 40 words and <= 4 topical words are left after removing the title's words, dates, months, place names and
    invitation / location filler."""
    if not (min_words <= len(_words(t)) <= 40):       # shorter texts are `too_thin`
        return False
    skip = {w.lower() for w in re.findall(r"[A-Za-z]{3,}", _norm(title))}
    pskip = set()
    for place in (city, venue_name):
        pskip |= {w.lower() for w in re.findall(r"[A-Za-z]{3,}", _norm(place))}
    try:
        import location
        d = location._get()
        known = lambda w: (location._key(w) in d.uk_idx or location._key(w) in d.world_idx)  # noqa: E731
    except Exception:  # noqa: BLE001
        known = lambda w: False  # noqa: E731
    dated = re.search(r"\b" + _MON + r"\b|\b(?:mon|tues?|wednes|thurs?|fri|satur|sun)day\b|\b20\d\d\b", t, re.I) is not None
    t_words = _PLACE_CLAUSE_RX.sub(" ", t) if strip_place_clause else t
    s = re.sub(r"\b\d{1,4}(?:st|nd|rd|th)?\b|\b" + _MON + r"\b|\b(?:mon|tues?|wednes|thurs?|fri|satur|sun)day\b", " ", t_words.lower())
    left, placed = 0, False
    for w in re.findall(r"[a-z]{3,}", s):
        if w in _STOP or w in _FILLER_WORDS or w in _DATEPLACE_FILLER or w in skip or w in pskip or known(w):
            placed = placed or w in pskip or (known(w) and w not in skip)
            continue
        left += 1
    # only a text that states a date / place / invitation can be "only when and where" (a short topical sentence is not)
    return left <= max_left and (dated or placed or bool(_TAKE_PLACE_RX.search(t)) or bool(re.search(r"(?i)\bjoin us\b", t)))


def _check_template(t: str, title: str, city, venue_name) -> Optional[str]:
    for rx in _TEMPLATE_RX:
        m = rx.search(t)
        if m:
            return f"template wording: '{m.group(0)[:60]}'"
    if _uninformative(t, title, city, venue_name):
        return "states only when / where the event is, or invites to it, without saying what it covers"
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
_CLOCK_AFTER_RX = re.compile(r"\d{4}\s*(?:(?:-|–|to)\s*\d{4}\s*)?(?:hrs?|h)\b", re.I)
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
                if y >= year or _CLOCK_AFTER_RX.match(s, ym.start()):
                    continue                    # "1900-2100hrs" / "1830 hrs" is a clock time, not a year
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
_FEEWORD_RX = re.compile(r"\b(?:free of charge|free to attend|no charge|costs?|per (?:delegate|person)|early[- ]bird|discounts?)\b|"
                         r"\bfees? (?:is|are|of|from|start)|\b\d+\s?% (?:off|discount)\b", re.I)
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


_REGISTER_RX = re.compile(
    r"\b(?:register|book|sign up|enrol|enroll)\s+(?:now|here|online|today|your place|early|at|via|through)\b|"
    r"\bto (?:register|book)\b.{0,30}\b(?:visit|click|go to|email|contact)\b|\bclick here\b|\bbook(?:ing)? (?:is )?now open\b|"
    r"\bregistrations? (?:is |are |now |currently )*(?:open|opens|closes?|closed)\b|\bbookings? (?:is |are |now |currently )*(?:open|opens|close|closes)\b|"
    r"\bopen for (?:booking|registration)s?\b|\bbook now\b|\bbook your\b", re.I)


def _find_logistics(t: str, city=None, venue_name=None, title: str = "") -> List[str]:
    """What the text states that does NOT belong in a description (round C): prices, fee words, links /
    e-mails and registration instructions. Dates, months, years, city and venue are allowed (owner,
    2026-12-06) and are no longer reported; `city` / `venue_name` / `title` stay in the signature for callers."""
    out: List[str] = []
    for m in _PRICE_RX.finditer(t):
        out.append("fee: " + m.group(0).strip())
    m = _FEEWORD_RX.search(t)
    if m:
        out.append("fee: " + m.group(0).strip())
    m = _REGISTER_RX.search(t)
    if m:
        out.append("registration: " + m.group(0).strip())
    m = _URL_RX.search(t) or _EMAIL_RX.search(t)
    if m:
        out.append("link: " + m.group(0)[:50])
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


class _Stated(tuple):
    """(year|None, month, day|None, text) of one stated date. `.alt` = the other reading of an ambiguous numeric date
    (05/03/2027 is 5 March day-first, 3 May month-first): the stated date contradicts only when NO reading fits."""
    alt = None


def _mk_stated(yr, mon, day, text, alt=None):
    s = _Stated((yr, mon, day, text))
    s.alt = alt
    return s


def _valid_ymd(y, m, d) -> bool:
    try:
        date(y, m, d)
        return True
    except ValueError:
        return False


# dd/mm/yyyy, dd.mm.yyyy, dd-mm-yyyy, dd / mm / yyyy (UK day-first), dd/mm/yy ('/' only), optionally with a day range in front (5-7/03/2027)
_NUM_DATE_RX = re.compile(r"(?<![\d./])(\d{1,2})(?:\s*(?:-|–|—|&|and|to)\s*(\d{1,2}))?\s*([/.-])\s*(\d{1,2})\s*\3\s*(\d{4}|\d{2})(?![\d/]|-\d)")
_NUM_DATE_YMD_RX = re.compile(r"(?<![\d./])(\d{4})\s*([/.])\s*(\d{1,2})\s*\2\s*(\d{1,2})(?![\d/])")
# "Version 1.2.2027", "v2.1.2027", "release 3.4.2026": a dotted version / reference number, not a date
_VERSION_BEFORE_RX = re.compile(r"(?i)(?:\b(?:version|ver|v|release|build|rev|revision|edition|section|clause|para|paragraph|article|chapter|"
                                r"guideline|standard|iso|nice|ng|cg)\.?\s*|\bv)$")


def _numeric_dates(t: str):
    """Numeric dates. Day-first (UK) unless the day > 12 makes the order unambiguous; when both readings are
    possible the month-first one is kept as `.alt` (a US-style text is not a contradiction when it fits)."""
    for m in _NUM_DATE_RX.finditer(t):
        a, a2, b, y = int(m.group(1)), m.group(2), int(m.group(4)), int(m.group(5))
        if len(m.group(5)) == 2 and m.group(3) != "/":      # a 2-digit year only with '/' (10.06.27 is not read as a date)
            continue
        if m.group(3) == "." and _VERSION_BEFORE_RX.search(t[max(0, m.start() - 14):m.start()]):
            continue
        y = y + 2000 if y < 100 else y
        if a2 is not None:                                  # "5-7/03/2027": day range, day-first
            if 1 <= b <= 12:
                for d in {a, int(a2)}:
                    if _valid_ymd(y, b, d):
                        yield _mk_stated(y, b, d, m.group(0))
            continue
        if a > 12 and 1 <= b <= 12:
            day, mon, alt = a, b, None
        elif b > 12 and 1 <= a <= 12:
            day, mon, alt = b, a, None                      # 03/25/2027: only month-first is a date
        elif 1 <= a <= 12 and 1 <= b <= 12:
            day, mon = a, b
            alt = _mk_stated(y, a, b, m.group(0)) if a != b else None
        else:
            continue
        if _valid_ymd(y, mon, day):
            yield _mk_stated(y, mon, day, m.group(0), alt if alt is not None and _valid_ymd(y, alt[1], alt[2]) else None)
    for m in _NUM_DATE_YMD_RX.finditer(t):
        y, mon, day = int(m.group(1)), int(m.group(3)), int(m.group(4))
        if _valid_ymd(y, mon, day):
            yield _mk_stated(y, mon, day, m.group(0))


def _stated_dates(t: str):
    """Yield (year|None, month, day|None, text) for each date the text states: ISO, numeric dd/mm/yyyy | dd.mm.yyyy
    (UK day-first, see `_numeric_dates`), day-month(-year), month-day(-year) and month-year."""
    for m in re.finditer(r"\b(\d{4})-(\d{2})-(\d{2})\b", t):
        yield (int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(0))
    yield from _numeric_dates(t)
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
    alt = getattr(stated, "alt", None)
    if alt is not None and start and not _date_contradiction(alt, start, end):
        return False                                   # an ambiguous numeric date that fits under its other reading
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


# ---- stated places (FV-E1: every "in / at / to <Place>" phrase, not only the ones after "held ...")

_HISTORY_RX = re.compile(
    r"(?i)\b(?:since|founded|established|previous(?:ly)?|last year|past|first held|inaugural|anniversary|originally|history|"
    r"was held|were held|took place|launched in|began in|started in|formerly|archive|recordings? from)\b")
_NOT_PLACE_WORDS = set(_MONTH_NUM) | {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
                                      "spring", "summer", "autumn", "winter"}
_UK = "United Kingdom"
_COUNTRY_GROUPS = ({"China", "Hong Kong"},)       # "Hong Kong SAR, China": a country name that CONTAINS the stored one is fine


def _country_fits(value: str, countries: set) -> bool:
    return value in countries or any(value in g and g & countries for g in _COUNTRY_GROUPS)
_UK_NATIONS = {"england": "England", "scotland": "Scotland", "wales": "Wales", "northern ireland": "Northern Ireland"}


def _gaz():
    try:
        import location
        return location, location._get()
    except Exception:  # noqa: BLE001 - an unreadable gazetteer: no place verdicts
        return None, None


class _City:
    __slots__ = ("countries", "regions", "states", "canon")

    def __init__(self):
        self.countries, self.regions, self.states, self.canon = set(), set(), set(), set()


def _resolve_city(name: str) -> Optional[_City]:
    """The gazetteer entry of a city name (UK gazetteer, world cities, UK/US/AU homonyms), or None when unknown."""
    loc, d = _gaz()
    if d is None or not name:
        return None
    k = loc._key(name)
    uk, wd, alts = d.uk_idx.get(k), d.world_idx.get(k), d.alts.get(k, [])
    if not (k and (uk or wd or alts)):
        return None
    c = _City()
    c.canon.add(k)
    if uk:
        c.countries.add(_UK)
        c.canon.add(loc._key(uk[0]))
        if uk[1]:
            c.regions.add(uk[1])
    if wd:
        c.countries.add(wd[1])
        c.canon.add(loc._key(wd[0]))
        if wd[2]:
            c.states.add(wd[2])
    for nm, co, st in alts:
        c.countries.add(co)
        c.canon.add(loc._key(nm))
        if st:
            c.states.add(st)
    return c


def _resolve_area(name: str):
    """('country', canonical) | ('nation', England|Scotland|Wales|Northern Ireland) | ('state', name) | ('ukregion', name)
    for a country / UK nation / US state / UK region name, else None."""
    loc, d = _gaz()
    if d is None or not name:
        return None
    k = loc._key(name)
    if k in _UK_NATIONS:
        return ("nation", _UK_NATIONS[k])
    if k in ("britain", "great britain", "united kingdom", "uk", "u k"):
        return ("country", _UK)
    if k in d.country_idx:
        return ("country", d.country_idx[k])
    if k in d.state_name:
        return ("state", d.state_name[k])
    if k in d.uk_region_alias:
        return ("ukregion", d.uk_region_alias[k])
    return None


def _wb_in(needle: str, hay: str) -> bool:
    return bool(needle) and bool(re.search(r"(?<![a-z0-9])" + re.escape(needle) + r"(?![a-z0-9])", hay))


_GENERIC_VENUE_WORDS = {"centre", "center", "hotel", "hall", "conference", "convention", "congress", "suite", "building", "house",
                        "campus", "room", "venue", "and", "the", "of", "at", "in", "college", "university", "hospital",
                        "institute", "school", "academy", "international", "national", "royal", "new", "old", "great",
                        "grand", "city", "centre's", "exhibition", "meeting", "rooms", "complex"}


def _venue_tokens(text: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]{3,}", (text or "").lower()) if w not in _GENERIC_VENUE_WORDS}


def _venue_initials(phrase: str) -> set:
    words = re.findall(r"[A-Za-z]+", phrase)
    small = ("of", "the", "and", "for", "at")
    return {"".join(w[0] for w in words).lower(), "".join(w[0] for w in words if w.lower() not in small).lower()}


# ---- places: FAIL CLOSED (FV-F, owner decision 2026-12-06)
# "Drop any sentence naming a known city or country, even inside an organisation or venue name, unless it's the event's stored
# city / region / country or in its title. Some accurate sentences get dropped, but none can slip through."

_PLACE_TOKEN_RX = re.compile(r"[^\W\d_][\w'’]*")
_PLACE_GAP_RX = re.compile(r"^(?:\.?[ \t]+|-)$")           # a name's words are separated by blanks, ". " or one hyphen
_PLACE_JOIN = {"of", "upon", "under", "am", "an", "de", "du", "la", "le", "von", "van", "del", "der", "den", "di", "da", "do",
               "dos", "des", "les", "sur", "en", "on", "super", "and", "the", "y", "e"}
_PLACE_MAX_WORDS = 6
_LOWER_PLACE_PREP = {"in", "at", "to", "near", "outside", "from", "across", "around", "into"}
# "Glasgow Coma Scale", "Manchester Triage System", "Edinburgh Postnatal Depression Scale", "Ottawa Ankle Rules": a medical eponym
_EPONYM_TAIL_RX = re.compile(
    r"(?i)((?:(?:[ \t]+|-)[A-Za-z'’]+){0,3}?)(?:[ \t]+|-)(?:scales?|scores?|criteria|classifications?|triage|systems?|protocols?|"
    r"questionnaires?|rules?|algorithms?)\b")
_PLACE_LOG = {"unavailable": False}
PLACE_UNAVAILABLE = "place check unavailable"


def place_check_available() -> bool:
    """True when the location gazetteer loads. Callers that must not publish place-bearing text unchecked (the fact-check
    tool) refuse to run without it; `place_conflicts` itself then fails closed (see `_unavailable_conflicts`)."""
    return _gaz()[1] is not None


def _edge_ok(w: str) -> bool:
    """A word that can start or end a place name: Capitalised or ALL-CAPS, and a 1-2 letter word only in capitals (UK, US:
    never 'Us' / 'In')."""
    return w[:1].isupper() and (len(w) > 2 or w.isupper())


def _place_mentions(sentence: str, loc) -> List[tuple]:
    """[(text, offset)] of every known city / country / UK nation / UK region / US state the sentence NAMES, anywhere in it
    (no preposition, no event cue: inside an organisation or venue name, in a list, in a history or negation clause).
    Matching is on Capitalised tokens (a lowercase 'reading' / 'bath' is never a place; a common-word town counts only when it
    is not the first word of the sentence); month and weekday names are never places; a medical eponym (Glasgow Coma Scale,
    Manchester Triage System) is not a place. A lowercase city right after a place preposition ('in madrid') counts."""
    toks = [(m.group(0), m.start(), m.end()) for m in _PLACE_TOKEN_RX.finditer(sentence)]
    n, i, out = len(toks), 0, []
    while i < n:
        w = toks[i][0]
        if not w[:1].isupper():
            if (len(w) >= 4 and i and toks[i - 1][0].lower() in _LOWER_PLACE_PREP and loc._key(w) not in loc._NO_SUBSTRING
                    and _resolve_city(w) is not None):
                out.append((w, toks[i][1]))
            i += 1
            continue
        if not _edge_ok(w) or w.lower() in _NOT_PLACE_WORDS:
            i += 1
            continue
        j = i
        while j + 1 < n and j - i + 1 < _PLACE_MAX_WORDS and _PLACE_GAP_RX.match(sentence[toks[j][2]:toks[j + 1][1]]):
            j += 1
        hit_end = None
        for e in range(j, i - 1, -1):
            ws = [t[0] for t in toks[i:e + 1]]
            if not _edge_ok(ws[-1]) or any(not (x[:1].isupper() or x.lower() in _PLACE_JOIN) for x in ws[1:-1]):
                continue
            name = re.sub(r"['’]s?$", "", " ".join(ws))
            if _resolve_city(name) is None and _resolve_area(name) is None:
                continue
            if e == i and i == 0 and loc._key(name) in loc._NO_SUBSTRING:
                continue                                  # "Reading about ...", "Bath ..." opening a sentence
            tail = _EPONYM_TAIL_RX.match(sentence, toks[e][2])
            if tail and not any(x.lower() in _STOP for x in re.split(r"[ \t-]+", tail.group(1)) if x):
                hit_end = e                               # an eponym: consumed, not a place
                name = None
            if name:
                out.append((name, toks[i][1]))
            hit_end = e
            break
        i = (hit_end + 1) if hit_end is not None else i + 1
    return out


class _PlaceCtx:
    """What the row says about where it is, and the fail-closed test 'may the text name this place?'."""

    def __init__(self, loc, d, city, venue_name, region, country, title):
        self.loc = loc
        self.city_s, self.venue_s = _norm(city), _norm(venue_name)
        reg_s, ctry_s, title_s = _norm(region), _norm(country), _norm(title)
        self.city_key = loc._key(self.city_s) if self.city_s else ""
        self.city_info = _resolve_city(self.city_s) if self.city_s else None
        self.ctx_key = loc._key(" ".join(x for x in (self.venue_s, reg_s, ctry_s, title_s) if x))
        self.uk_regions = set(d.uk_regions)
        countries, regions, states = set(), set(), set()
        if ctry_s:
            ar = _resolve_area(ctry_s)
            if ar and ar[0] == "country":
                countries.add(ar[1])
            elif ar and ar[0] == "nation":
                countries.add(_UK)
                regions.add(ar[1])
            else:
                countries.add(ctry_s)
        if reg_s:
            ar = _resolve_area(reg_s)
            if ar and ar[0] == "state":
                states.add(ar[1])
            elif ar and ar[0] in ("ukregion", "nation"):
                regions.add(ar[1])
            else:
                regions.add(reg_s)
        if self.city_info:
            regions |= self.city_info.regions
            states |= self.city_info.states
            if not countries:
                countries |= self.city_info.countries
        if not countries:
            if regions & self.uk_regions:
                countries.add(_UK)
            elif states:
                countries.add("United States")
        self.countries, self.regions, self.states = countries, regions, states

    def _city_ok(self, pk: str, info: _City) -> bool:
        if not self.city_s:
            return False
        if pk == self.city_key or (self.city_info and info.canon & self.city_info.canon):
            return True
        if _wb_in(pk, self.city_key):                       # "Newcastle" in "Newcastle upon Tyne", "Frankfurt" in "Frankfurt am Main"
            return not (self.city_info and info.countries and self.city_info.countries and not (info.countries & self.city_info.countries))
        return bool(self.city_info and info.countries == {_UK} == self.city_info.countries
                    and info.regions == self.city_info.regions == {"London"})     # Westminster / London: one metropolis

    def _area_ok(self, ar) -> bool:
        akind, aval = ar
        if akind == "country":
            return _country_fits(aval, self.countries)
        if akind == "nation":
            if aval == "England":
                return "England" in self.regions or (bool(self.regions & self.uk_regions)
                                                     and not (self.regions & {"Scotland", "Wales", "Northern Ireland"}))
            return aval in self.regions
        if akind == "ukregion":
            return aval in self.regions
        if akind == "state":
            return aval in self.states
        return False

    def allows(self, name: str) -> bool:
        pk = self.loc._key(name)
        if not pk or _wb_in(pk, self.ctx_key):              # a word-for-word part of the title / stored venue / region / country
            return True
        info, ar = _resolve_city(name), _resolve_area(name)
        if info is None and ar is None:
            return True                                     # not a place
        return bool((info is not None and self._city_ok(pk, info)) or (ar is not None and self._area_ok(ar)))


def _unavailable_conflicts(t: str, city, venue_name, region, country, title) -> List[str]:
    """The gazetteer cannot be loaded: nothing can be checked, so every sentence with a Capitalised word that is not part of the
    title or the stored fields (and not a month / weekday or a first-word function word) conflicts. Logged once."""
    if not _PLACE_LOG["unavailable"]:
        _PLACE_LOG["unavailable"] = True
        import logging
        logging.getLogger(__name__).error("description place check: the location gazetteer cannot be loaded; any sentence "
                                          "naming a Capitalised word outside the title / stored fields is refused")
    known = {w.lower() for w in re.findall(r"[^\W\d_][\w'’]*", " ".join(str(x) for x in (title, city, venue_name, region, country) if x))}
    out: List[str] = []
    for sent in _sentences(t):
        for k, m in enumerate(_PLACE_TOKEN_RX.finditer(sent)):
            w = m.group(0)
            lw = w.lower()
            if not w[:1].isupper() or lw in known or lw in _NOT_PLACE_WORDS or (k == 0 and lw in _STOP):
                continue
            out.append(f"{PLACE_UNAVAILABLE}: {w}")
            break
    return list(dict.fromkeys(out))


def place_conflicts(text, *, city=None, venue_name=None, region=None, country=None, title: str = "",
                    event_format=None, is_on_demand: bool = False) -> List[str]:
    """Places `text` names that the row does not own. FAIL CLOSED (owner, 2026-12-06): a sentence conflicts when it mentions ANY
    known place (UK gazetteer city, world city, homonym list, country, UK nation / region, US state) anywhere in it, with or
    without a preposition, inside an organisation name ('Royal College of Surgeons of Edinburgh'), a venue name ('ExCeL London'),
    a list, a history or negation clause ... UNLESS that place is

    * the stored city (alias / homonym canonical form: Wien = Vienna, Newcastle = Newcastle upon Tyne, Westminster = London),
    * the stored region or country, or a nation / region / country that CONTAINS the stored city (England for an English city,
      the UK, the US ...); Europe / Asia / Africa are not gazetteer places and never conflict,
    * a word-for-word part of the event's title or stored venue name.

    A row with no stored city / region / country has nothing to own: every place mention conflicts. Some accurate sentences are
    dropped by design. Matching is on Capitalised tokens (see `_place_mentions`). When the gazetteer cannot be loaded the check
    fails closed too (see `_unavailable_conflicts`). `event_format` / `is_on_demand` are accepted for older callers and ignored.
    A venue-like phrase after 'held / takes place / hosted at|in' also conflicts when a venue_name is stored and the phrase
    shares no distinctive word / acronym with the stored venue and city."""
    t = _norm(text)
    if not t:
        return []
    loc, d = _gaz()
    if d is None:
        return _unavailable_conflicts(t, city, venue_name, region, country, title)
    ctx = _PlaceCtx(loc, d, city, venue_name, region, country, title)
    city_s, venue_s, title_s = ctx.city_s, ctx.venue_s, _norm(title)
    out: List[str] = []
    for sent in _sentences(t):
        for name, _pos in _place_mentions(sent, loc):
            if not ctx.allows(name):
                out.append(name)
    # a venue-like phrase after "held / takes place / hosted at|in ..." versus the stored venue
    if venue_s:
        for sent in _sentences(t):
            vm = _PLACE_VERB_RX.search(sent)
            if not vm or _HISTORY_RX.search(sent):
                continue
            for pm in _PLACE_AFTER_RX.finditer(sent[vm.end():]):
                p = re.sub(r"^(?:the|The)\s+", "", pm.group(1)).strip(" .,;")
                if not p or not loc._is_venue_like(p):
                    continue
                ptoks = _venue_tokens(p)
                if not ptoks or ptoks & _venue_tokens(venue_s + " " + city_s):
                    continue
                if _venue_tokens(venue_s) & _venue_tokens(sent):
                    continue
                if {i for i in _venue_initials(p) if len(i) >= 2} & {x.lower() for x in re.findall(r"[A-Za-z]{2,6}", venue_s)}:
                    continue
                if _wb_in(loc._key(p), loc._key(title_s)):
                    continue
                out.append(p)
    return list(dict.fromkeys(out))


def logistics_contradictions(text, *, start_date=None, end_date=None, city=None,
                             venue_name=None, prices: Optional[Iterable[float]] = None,
                             region=None, country=None, title: str = "", event_format=None,
                             is_on_demand: bool = False) -> List[str]:
    """Dates / prices / places stated in `text` that CONTRADICT the stored fields
    (D4). A field that is not stored cannot be contradicted, so it is skipped. Places: see `place_conflicts`
    (region / country / title / event_format sharpen the verdict; callers that pass only city / venue_name keep working)."""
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
    for p in place_conflicts(t, city=city, venue_name=venue_name, region=region, country=country, title=title,
                             event_format=event_format, is_on_demand=is_on_demand):
        out.append("place contradicts stored city/venue: " + p)
    return out


# ---------------------------------------------------------------- public API

def check_description(text, *, title: str = "", start_date=None, end_date=None, city=None,
                      venue_name=None, prices: Optional[Iterable[float]] = None,
                      edition: Optional[int] = None, strict_style: bool = True,
                      organiser: Sequence[str] = (), min_words: int = MIN_WORDS) -> QualityResult:
    """Run every rule; return the first failing reason (see module docstring).
    `organiser`: the row's own society code / name (a text naming its own organiser is not "another event").
    `min_words`: the `too_thin` threshold (the description writer passes 1: one sentence is fine, owner 2026-12-06)."""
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
    if n < min_words:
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
    """Why `text` is not in the owner's style (empty list = it is): no fees / links / registration wording (dates and
    venue are allowed, round C). There is NO sentence-count or length limit (owner update 3, 2026-12-06: one sentence is
    fine; brief is preferred, accuracy and presence come first)."""
    t = _norm(text)
    if not t:
        return ["empty"]
    issues = []
    log = _find_logistics(t, city, venue_name, title)
    if log:
        issues.append("logistics: " + "; ".join(log[:3]))
    return issues


def passes_style(text, *, city=None, venue_name=None, title: str = "") -> bool:
    return not style_issues(text, city=city, venue_name=venue_name, title=title)


# ================================================================ positive check + trim (owner update 3, 2026-12-06)
#
# `describes_event(text, row)`: the code-only POSITIVE check. A published description must name the event (or its subject)
# AND say what the event is or covers. It fails, with a reason code, for text that is about something else.
# `trim_for_publish(text, row)`: removes whole sentences that state fees, describe the organising society or an
# off-topic matter (login, hotel booking, newsletter ...), whose place / date conflicts with the stored fields, and
# strips postcodes; returns the remainder only when it passes `describes_event`. Fees are TRIMMED, never a reason to
# blank an otherwise good text (RCGP 1949).
# Both reuse the junk detectors above (`_check_junk`, `_nav_run`, `_heading_run`, `_consent_widget`, the fee / link
# patterns, `_uninformative`, `place_conflicts` / `logistics_contradictions`); only the classification is new.

DESCRIBES_REASONS = (
    "empty", "account_prompt", "travel_booking", "price_promo", "venue_or_date_only", "person_names", "menu_nav",
    "consent_text", "error_page", "newsletter_social", "joining_instructions", "junk_markup", "not_about_event",
    "no_event_kind",
)


@dataclass(frozen=True)
class DescribesResult:
    ok: bool
    reason: Optional[str] = None
    detail: str = ""


@dataclass(frozen=True)
class TrimResult:
    text: Optional[str]
    removed: List[str] = field(default_factory=list)
    reason: Optional[str] = None


# Event-kind nouns shared with description_rewrite (its intro / org-line rules).
EVENT_NOUNS = (r"event|events|course|courses|conference|congress|congresses|meeting|meetings|symposium|workshop|"
               r"workshops|webinar|webinars|masterclass|masterclasses|summit|forum|programme|program|day|days|seminar|"
               r"school|bootcamp|training|session|sessions|convention|week|assembly|series|lecture|update|clinic|"
               r"module|modules|package|e-?learning")
_KIND_RX = re.compile(r"(?i)\b(?:" + EVENT_NOUNS + r"|conventions?|exams?|examinations?|assessments?|symposia|talks|"
                      r"presentations?|teaching|curricul(?:um|a)|colloquium|retreat|hackathon|webcasts?|lectures?|awards?|"
                      r"resources?|guides?|discussions?|education(?:al)?|learning|credentialing|panels?|debates?|showcase|"
                      r"exhibitions?|competitions?|prizes?|fellowships?|schemes?|pathways?|drop-?ins?|town halls?|"
                      r"classes|clinics?|rounds|journal clubs?|network(?:ing)?|tours?|visits?|receptions?|dinners?|lunch(?:es)?|socials?|"
                      r"meet-?ups?|breakfasts?|evenings?|walks?|trips?|overviews?|introductions?|roadshows?|concerts?|carol services?|"
                      r"celebrations?|festivals?|open days?|grand rounds?|yoga|workshops?|this campus)\b")
_IMPERATIVE_RX = re.compile(
    r"(?i)^\W*(?:advance|improve|enhance|master|deepen|strengthen|refresh|understand|apply|practi[sz]e|hear|meet|review|examine|"
    r"address|connect|share|develop|update|focus|get|dive|take|see|discover|experience|enjoy|boost|sharpen|refine|use|build|"
    r"gain|learn|explore|train|prepare|advocate|network)\b")
INTRO_RX = re.compile(
    r"(?i)^\W*(?:(?:[\w'’-]+,?\s+){0,6}?(?:" + EVENT_NOUNS + r")\b|"
    r"join|welcome|designed|aimed|created|developed|delivered|run\b|organi[sz]ed|hosted|held|learn|explore|discover|gain|"
    r"prepare|dial|train|develop|build|an? )|\b(?:this|these|our)\s+(?:[\w'’-]+,?\s+){0,4}?(?:" + EVENT_NOUNS + r")\b")
CONTINUATION_RX = re.compile(
    r"(?i)^\W*(?:the\s+)?(?:presentations?|sessions?|talks?|speakers?|faculty|panel(?:l?ists)?|discussions?|lectures?)\s+"
    r"(?:will|then|would|shall)\b|^\W*(?:together|then|finally|next|afterwards|subsequently|in addition)\b[, ]")
# "This event is organised by the Croatian Society ..." says who runs the event, not what it is or covers.
_ORGANISED_BY_ONLY_RX = re.compile(r"(?i)^(?:this|the|our)\b[^.]{0,60}\b(?:organi[sz]ed|hosted|run|delivered|presented|supported|sponsored)"
                                   r" by\b[^.]{0,120}\.?$")
_DEICTIC_NOUNS = (r"conference|congress|meeting|course|workshop|symposium|webinar|masterclass|summit|forum|seminar|programme|"
                  r"program|event|study day|training|school|series|bootcamp|convention|exam|module|lecture")
_DEICTIC_RX = re.compile(r"(?i)\b(?:this|these|the|our|each)\s+(?:[a-z-]+\s+){0,3}?(?:" + _DEICTIC_NOUNS + r")s?\b")
# "This is a unique, intensive two-day surgical training course ..." opens by naming the event: up to ~10 words (commas allowed)
# between "This is a/an/the" and the event noun (FV-G; the old deictic rule allowed 3 words and no comma).
_THIS_IS_RX = re.compile(r"(?i)^\W*this is (?:an?|the)\s+(?:[\w'’-]+,?\s+){0,10}?(?:" + _DEICTIC_NOUNS + r")s?\b")
# A talk described by who gives it and what it covers: "Professor A B explores the role of simulations in cosmology ...".
_SPEAKER_LED_RX = re.compile(
    r"^\W*(?:Dr|Prof|Professor|Sir|Dame)\.?\s+(?:[A-Z][\w'’.-]+\s+){1,3}(?:explores?|examines?|discusses|presents|investigates|"
    r"traces|looks at|reveals|reflects on|argues|considers|describes|reviews|takes (?:us|you|the audience|listeners))\b")
_COVERS_RX = re.compile(
    r"(?i)\b(?:cover(?:s|ed|ing)?|focus(?:es|ed|ing)?\s+on|explor(?:e|es|ing)|bring(?:s|ing)?(?:\s+together)?|offer(?:s|ed|ing)?|"
    r"teach(?:es|ing)?|introduc(?:e|es|ing)|designed\s+(?:for|to)|aimed\s+at|will\s+learn|learn(?:s|ing)?|provid(?:e|es|ing)|"
    r"examin(?:e|es|ing)|address(?:es|ing)?|discuss(?:es|ing)?|look(?:s|ing)?\s+at|includ(?:e|es|ing)|feature[sd]?|"
    r"showcas(?:e|es|ing)|review(?:s|ing)?|aims?\s+to|giv(?:e|es|ing)|help(?:s|ing)?|enabl(?:e|es|ing)|explain(?:s|ing)?|"
    r"convene[sd]?|present(?:s|ing)?|highlight(?:s|ing)?|is\s+for|are\s+for|gain|gains|connect|trains?|equip(?:s|ped)?|"
    r"develop(?:s|ing)?|recogni[sz]es?|celebrat\w+|experience[sd]?|meets|share[sd]?|sharing|support(?:s|ing)?|prepares?\s+(?:you|delegates|trainees|"
    r"candidates|doctors|clinicians)|understand(?:ing)?|improv(?:e|es|ing)|manag(?:e|es|ing)|recogni[sz]ing)\b")

# ---- sentence-level "about something else" patterns (what _check_junk has no code for)
_ACCOUNT_RX = re.compile(
    r"(?i)\b(?:log|sign)[- ]?(?:in|into)\b|\bmy account\b|\byour (?:account|profile|membership|password|username|login)\b|"
    r"\b(?:create|register|set up|manage|update|renew|access) (?:an? |your |the )?(?:account|profile|membership|login)\b|"
    r"\bforgot(?:ten)? (?:your )?(?:password|username)\b|\bmember(?:s)? (?:login|area|portal)\b")
_TRAVEL_RX = re.compile(
    r"(?i)\b(?:reserve|reserving|reservations?|book(?:ing)?)\b.{0,40}\b(?:hotels?|rooms?|accommodation|flights?|travel)\b|"
    r"\b(?:hotels?|accommodation)\b.{0,50}\b(?:rates?|reserv\w+|booking|block|discount|available|options?)\b|"
    r"\bexclusive rates?\b|\binvitation letters?\b|\bvisas?\b|\btravel (?:reimbursement|information|arrangements)\b|"
    r"\brewards? points\b")
_PROMO_RX = re.compile(
    r"(?i)\bsave up to\b|\b\d+\s?%\s?(?:off|discount|saving)|\bspecial offers?\b|\blimited (?:time|offer|places|spaces)\b|"
    r"\boffer ends\b|\breduced (?:rate|price|fee|cost)s?\b|\bsecure your (?:place|seat|spot)\b|\bspaces? (?:remain|left)\b|"
    r"\bdiscount codes?\b|\bpromo(?:tion(?:al)?)?\s+(?:code|offer|price|rate)s?\b|\buse code\b|\bsold out\b|"
    r"\bcomplimentary (?:registration|ticket|entry|admission|pass|lunch|dinner)\b|"
    r"\bfree (?:entry|admission)\b")
# A social platform / "social media" is junk only as a call to action: next to a follow / join / like / share / find verb
# ("Follow us on Twitter", "Join us on LinkedIn", "share this on social media"). A course or lecture ABOUT social media
# ("covers networking techniques and social media use", "regulatory guidance on gifts, social media, and ...") is a topic.
_PLATFORM_NAMED = r"(?:twitter(?:/x)?|facebook|linkedin|instagram|tiktok|youtube|bluesky|whatsapp)"
_PLATFORM = r"(?:" + _PLATFORM_NAMED + r"|social media|(?-i:\bX\b))"
_SOCIAL_RX = re.compile(
    r"(?i)\b(?:un)?subscribe\b|\bnewsletters?\b|\bmailing list\b|\bfollow us\b|\bfollow @|\blike us on\b|\bhashtag\b|"
    r"\bshare (?:this|on)\b|\bstay (?:up to date|in touch|informed|connected)\b|\bget (?:the )?latest (?:news|updates)\b|"
    r"\bjoin (?:our|the) (?:community|network|mailing)\b|"
    r"\b(?:follow|join|like|connect with|find|watch|share|tweet|message|post)\s+(?:us|our|me|it|them|this|along|@\w+|"
    r"the (?:event|conversation|discussion|news|updates?|recordings?))\b[^.!?,;]{0,30}?\b" + _PLATFORM + r"|"
    r"\b" + _PLATFORM_NAMED + r"\s+(?:handle|page|feed|account|channel|group)\b")
_ERRORPAGE_RX = re.compile(
    r"(?i)\b404\b|\bsomething went wrong\b|\ban error (?:has )?occurred\b|\bserver error\b|\bservice unavailable\b|"
    r"\bbad gateway\b|\boops\b|\bforbidden\b|\bpage (?:cannot|can't|could not) be (?:found|displayed)\b")

# ---- person names: "Speakers include A B, C D and E F", "Dr A B, Prof C D" and "Name , University, City, State The goal ..."
_PERSON_TITLE = r"(?:Dr|Prof|Professor|Mr|Mrs|Ms|Miss|Sir|Dame)\.?"
_CREDENTIALS = {"MD", "PHD", "FRCP", "FRCS", "FRCR", "FRCPATH", "FRCA", "FRCPSYCH", "FRCOG", "FRCEM", "MBBS", "MRCP", "DM",
                "MSC", "BSC", "RN", "DPHIL", "MBCHB", "FACC", "FESC", "FAHA", "MPH", "MMED"}
_NAME_ITEM_RX = re.compile(r"^(?:" + _PERSON_TITLE + r"\s+)?(?:(?:[A-Z]\.?\s+){1,3}[A-Z][A-Za-z'’-]+|"
                           r"[A-Z][A-Za-z'’-]+(?:\s+(?:[A-Z]\.?|[A-Z][A-Za-z'’-]+)){1,3})$")
_MORE_ITEMS = {"more", "others", "many more", "etc", "colleagues", "and more"}
_LEAD_IN_RX = re.compile(r"(?i)^(?:(?:our|the|confirmed|invited|keynote|international)\s+)*(?:speakers?|faculty|chairs?|chairpersons?|"
                         r"presenters?|panell?ists?|moderators?|organi[sz]ers?|committee|keynotes?)\b\s*(?:include|includes|are|:|-|–)?\s*")
_INSTITUTION_RX = re.compile(r"\b(?:University|Hospital|Institute|Centre|Center|College|School|Clinic|Foundation|Cancer|Medical|Trust|NHS)\b")
_FRAG_CONNECTORS = {"of", "the", "and", "for", "&", "de", "von", "van", "at", "in", "la", "le", "del", "di", "du"}
_SENT_START_RX = re.compile(r"\s(?=(?:The|This|These|Our|We|In|It|A|An|Join|Delegates|Participants|Attendees|Learn|Explore|"
                            r"Designed|Aimed|Topics|Sessions|Over|During|Each|With|Through|Following)\s+[a-z])")


def _name_list(sent: str) -> Optional[str]:
    """A sentence that is a list of people ("Speakers include Jane Doe, John Roe and Ann Poe"; "Dr A B, Prof C D, E F")."""
    s = sent.strip().rstrip(".;")
    lead = bool(_LEAD_IN_RX.match(s))
    s = _LEAD_IN_RX.sub("", s, count=1) if lead else s
    items = [i.strip() for i in re.split(r"\s*(?:,|;|\band\b|&)\s*", s) if i.strip()]
    items = [i for i in items if i.upper().strip(".") not in _CREDENTIALS and i.lower().strip(".") not in _MORE_ITEMS]
    if len(items) < 3:
        return None
    names = [i for i in items if _NAME_ITEM_RX.match(i)]
    if len(names) < 3 or len(names) < 0.7 * len(items):
        return None
    titled = any(re.match(_PERSON_TITLE + r"\s", i) for i in names)
    if lead or titled or len(names) >= 4:
        return ", ".join(names[:3])
    return None


def _fragment_like(prefix: str) -> bool:
    """A glued speaker / affiliation fragment: "Tuveson , Duke University, Durham, North Carolina" (capitalised words and
    commas only, no verb, no sentence punctuation)."""
    p = prefix.strip()
    toks = re.findall(r"[^\s,]+", p)
    commas = p.count(",")
    if not (3 <= len(toks) <= 18) or commas < 1:
        return False
    if commas < 2 and not _INSTITUTION_RX.search(p):
        return False
    for tok in toks:
        bare = tok.strip("()")
        if re.search(r"[.!?;:]$", bare) and not re.fullmatch(r"[A-Z]\.", bare):
            return False
        if bare.lower() in _FRAG_CONNECTORS or bare[:1].isupper() or bare[:1].isdigit():
            continue
        return False
    return True


_LIST_NAME = (r"(?:(?:Dr|Prof|Professor)\.?\s+)?(?:(?:[A-Z]\.\s?){1,3}[A-Z][A-Za-z'’-]+|[A-Z][A-Za-z'’-]+\s+[A-Z][A-Za-z'’-]+)")
_LEADIN_LIST_RX = re.compile(
    r"^\W*(?:(?:our|the|confirmed|invited|keynote)\s+)*(?:speakers?|faculty|chairs?|presenters?|panell?ists?|moderators?)\s*:\s*"
    r"(?:" + _LIST_NAME + r"\s*(?:,\s*(?:and\s+)?|\s+and\s+))+" + _LIST_NAME + r"(?:\s*,?\s*(?:and more|etc\.?))?[.,]?\s*(?=[A-Z]|$)",
    re.I)


def _split_name_fragment(sent: str) -> Tuple[str, str]:
    """(fragment, rest). A leading speaker / affiliation fragment glued onto a sentence ("Name , University, City The goal
    of this conference is ..."); or ("whole sentence", "") when the sentence IS such a fragment."""
    m = _LEADIN_LIST_RX.match(sent)
    if m and (len(sent) == m.end() or sent[m.end():m.end() + 1].isupper()):
        return sent[:m.end()], sent[m.end():]
    for m in _SENT_START_RX.finditer(sent):
        if _fragment_like(sent[:m.start()]):
            return sent[:m.start()], sent[m.end():]
    whole = sent.rstrip(" .")
    if (_fragment_like(whole) and not _SENT_START_RX.search(sent) and not re.search(r"\d", whole)
            and (_INSTITUTION_RX.search(whole) or re.search(r"\b(?:Dr|Prof|Professor)\b|\b[A-Z]\.", whole))):
        return sent, ""
    return "", sent


# ---- the sentence classifier (shared by describes_event and trim_for_publish)

_ABBREV_END_RX = re.compile(r"(?:\b[A-Z]|\b(?:Dr|Prof|Mr|Mrs|Ms|St|vs|Jr|Sr|No))\.$")


def _split_sentences(t: str) -> List[str]:
    """`_sentences`, but a speaker's initial ('C. Veneroni') or an abbreviation ('Dr. Smith') does not end a sentence."""
    out: List[str] = []
    for s in _sentences(t, keep_quotes=True):
        if out and _ABBREV_END_RX.search(out[-1]):
            out[-1] = out[-1] + " " + s
        else:
            out.append(s)
    return out

def _junk_code(detail: str, t: str) -> str:
    d = detail.lower()
    if d.startswith("cookie / consent"):
        return "consent_text"
    if d.startswith("cookie / error"):
        m = _COOKIE_RX.search(t)
        g = (m.group(0) if m else "").lower()
        if "cookie" in g:
            return "consent_text"
        if re.search(r"log|sign|token|password|credential|session|mfa|2fa|factor", g):
            return "account_prompt"
        if "skip to" in g:
            return "menu_nav"
        return "error_page"
    if d.startswith("meeting credentials"):
        return "joining_instructions"
    if d.startswith("site maintenance"):
        return "account_prompt"
    if d.startswith("network"):
        return "error_page"
    if d.startswith("run of"):
        return "menu_nav"
    return "junk_markup"


def _about_something_else(raw: str, t: str) -> Optional[Tuple[str, str]]:
    """(reason code, detail) when this chunk (the whole text or one sentence) is about something other than the event."""
    j = _check_junk(raw, t)
    if j:
        return _junk_code(j, t), j
    for code, rx in (("account_prompt", _ACCOUNT_RX), ("travel_booking", _TRAVEL_RX), ("newsletter_social", _SOCIAL_RX),
                     ("error_page", _ERRORPAGE_RX)):
        m = rx.search(t)
        if m:
            return code, m.group(0)
    for rx in (_PRICE_RX, FEE_SENTENCE_RX, _PROMO_RX):
        m = rx.search(t)
        if m:
            return "price_promo", m.group(0).strip()
    nl = _name_list(t)
    if nl:
        return "person_names", nl
    return None


# A sentence that states what attending costs. 'price' / 'fee' are lower-case words only (a speaker called Liz Price is not a
# fee) and 'cost' counts only as an attendance cost ('rising costs', 'reduce remediation costs' are topics).
FEE_SENTENCE_RX = re.compile(
    r"(?i)\bper (?:delegate|person)\b|\bearly[- ]bird\b|\bfree of charge\b|\bfree to attend\b|\bno charge\b|"
    r"\b(?:registration|booking|attendance|delegate|ticket|conference|course|member(?:ship)?) (?:fees?|prices?|rates?|costs?)\b|"
    r"\bdiscounts?\b|\bbursar(?:y|ies)\b|\bconcessions?\b|\bpricing\b|\btickets?\b|"
    r"\bcosts?\s*[:£$€]|\bcosts? (?:is|are|from|per|of (?:attend|registration|the (?:course|conference|event|meeting)))|"
    r"(?-i:\bfees?\b|\bFees?\b|\bprices?\b|\bPrices\b|(?<![A-Z][a-z]\s)^\W*Price\b)")


def _is_known_place(w: str) -> bool:
    """A title word that is only a place ('Copenhagen', 'Leeds') cannot show that a text is about THIS event."""
    try:
        import location
        d = location._get()
        k = location._key(w)
        return k in d.uk_idx or k in d.world_idx
    except Exception:  # noqa: BLE001
        return False


def _names_subject(t: str, title: str) -> bool:
    """The text carries the event's acronym or a subject word of the
    title (one matching 5-letter word stem, like `rewrite.mentions_subject`). A title with no subject word at all cannot be
    checked: accepted. A deictic 'this conference' / 'the course' also names the event."""
    toks = {_stem(w) for w in _subject_tokens(title) if not w.isdigit() and not _is_known_place(w)}
    acr = [a for a in re.findall(r"\b[A-Z][A-Za-z]*[A-Z0-9][A-Za-z0-9]*\b", title or "") if len(a) >= 3]
    if not toks and not acr:
        return True
    low = t.lower()
    if any(re.search(r"(?<![a-z0-9])" + re.escape(a.lower()) + r"(?![a-z])", low) for a in acr):
        return True
    have = {_stem(w) for w in re.findall(r"[a-z][a-z'’]+", low)}
    if toks & have:
        return True
    first = (_split_sentences(t) or [t])[0]
    return bool(_DEICTIC_RX.search(t) or _THIS_IS_RX.match(first) or _SPEAKER_LED_RX.match(first))


def describes_event(text: str, row: dict) -> DescribesResult:
    """Code-only positive check (owner update 3). ok only when the text (a) names the event or its subject and (b) says what
    the event is or covers, and nothing in it is about something else (see DESCRIBES_REASONS). `row`: conference_name,
    city, venue_name (others ignored)."""
    row = row or {}
    title = row.get("conference_name") or ""
    raw = html.unescape(text) if isinstance(text, str) else ""
    t = _norm(raw)
    if not t or not re.search(r"[A-Za-z0-9]", t):
        return DescribesResult(False, "empty")
    hit = _about_something_else(raw, t)
    if hit:
        return DescribesResult(False, hit[0], hit[1][:80])
    for sent in _split_sentences(t):
        frag, rest = _split_name_fragment(sent)
        if frag:
            return DescribesResult(False, "person_names", frag[:80])
        hit = _about_something_else(sent, sent)
        if hit:
            return DescribesResult(False, hit[0], hit[1][:80])
    strict = _contract_on_for_row(row)               # row-1654 rule: only for a source the data contract is ON for
    if _uninformative(t, title, row.get("city"), row.get("venue_name"), min_words=1, max_left=2, strip_place_clause=strict):
        return DescribesResult(False, "venue_or_date_only", "states only when / where the event is")
    first_sentence = (_split_sentences(t) or [t])[0]
    if CONTINUATION_RX.match(first_sentence) and not _names_subject(first_sentence, title):
        return DescribesResult(False, "not_about_event", "opens in the middle of a programme without naming the event")
    if not _names_subject(t, title):
        # a description that does not restate the title still names the event when it opens as an introduction of one
        # ("A two-day course for trainee doctors ...", "An online webinar from ..."); anything else is about something else
        first = (_split_sentences(t) or [t])[0]
        if not (INTRO_RX.search(first) or _IMPERATIVE_RX.match(first)) or CONTINUATION_RX.match(first):
            return DescribesResult(False, "not_about_event", "names neither the event nor its subject")
    core = _without_takes_place(t) if strict else t   # strict: the deictic subject of a "takes place at ..." sentence is not a kind
    if _ORGANISED_BY_ONLY_RX.match(t) or not (_KIND_RX.search(core) or _COVERS_RX.search(core)):
        if strict and core != t and (_KIND_RX.search(t) or _COVERS_RX.search(t)):
            return DescribesResult(False, "venue_or_date_only", "says only where / when the event takes place")
        return DescribesResult(False, "no_event_kind", "does not say what the event is or covers")
    return DescribesResult(True)


def _without_takes_place(t: str) -> str:
    """`t` without its "<subject> takes place / will be held ..." clauses: the clause is cut at its verb, and a sentence whose
    remaining head is only a short subject ("The course", "This two-day course") is dropped altogether."""
    out = []
    for sent in _split_sentences(t):
        m = _TAKE_PLACE_RX.search(sent)
        if not m:
            out.append(sent)
            continue
        head = sent[:m.start()].strip(" ,;")
        # RD5: a covers clause joined to the clause ("It takes place from 7 - 8pm and covers what trainees can do ...")
        # still says what the event is; the date / place part stays out, the covers clause is kept.
        tail = ""
        for j in re.finditer(r"(?:\band|,)\s+(?:also\s+)?", sent[m.end():]):
            if _COVERS_RX.match(sent, m.end() + j.end()):
                tail = sent[m.end() + j.end():]
                break
        if len(_words(head)) <= 5 and not _COVERS_RX.search(head):
            if tail:
                out.append(tail)
            continue
        out.append(head + (" " + tail if tail else ""))
    return " ".join(out)


def describes_event_gated(text: str, row: dict) -> DescribesResult:
    """describes_event; for a row whose source the data contract is ON for, data_contract.describes_event_strict (the same
    rule plus a sentence that only says when / where). The call every publishing / scanning path uses."""
    if _contract_on_for_row(row):
        import data_contract
        return data_contract.describes_event_strict(text, row)
    return describes_event(text, row)


# ---- trim

_PC = r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b"
_POSTCODE_RX = re.compile(r"\(\s*" + _PC + r"\s*\)|(?:\bpost ?code:?\s*)?[,;]?\s*" + _PC)
_SOCIETY_SENT_RX = re.compile(
    r"(?i)^\W*we\s+(?:are\s+(?:a|an|the)\b|represent\b|promote\b|champion\b|advocate\b|support\b|work\b|exist\b|believe\b|"
    r"aim\b|were\b|have\s+(?:over|more|been|a)\b)|^\W*our\s+(?:members|society|college|faculty|association|mission|vision|values|"
    r"network|community|organi[sz]ation|work)\b|\b(?:our|its) (?:mission|vision|values|members|membership)\b|\bwas (?:founded|established) in\b|"
    r"\b(?:founded|established) in (?:1|2)\d{3}\b|\bwith (?:over|more than) [\d,]+ members\b|\bmembers (?:worldwide|across)\b|"
    r"\bnon[- ]?profit\b|\bnot[- ]for[- ]profit\b|\bprofessional body\b|\bregistered charity\b")
_ORG_SUBJECT = r"[A-Z][\w&'’-]*(?:\s+(?:of\s+|for\s+|and\s+|the\s+)?[A-Z][\w&'’-]*){0,5}"
_ORG_MISSION_RX = re.compile(
    r"^\W*(?:" + _ORG_SUBJECT + r")\s+(?:and\s+" + _ORG_SUBJECT + r"\s+)?(?:promotes?|coordinates?|advocates?|represents|"
    r"elevates?|champions|supports (?:its|the) members|is (?:a|an|the) (?:[\w'’-]+\s+){0,3}?(?:society|association|"
    r"organi[sz]ation|body|college|charity|federation|network|academy|institute|foundation)\b|was (?:founded|established|"
    r"formed|set up)|is dedicated to|is committed to)|"
    r"^\W*(?i:(?:to|in order to) (?:create|build|advance|improve|promote|support|achieve) (?:a|an|the) (?:world|future|society))|"
    r"(?i:\bour (?:mission|vision|members|values)\b|\bnon[- ]?profit\b|\bnot[- ]for[- ]profit\b|"
    r"\bwith (?:over|more than) [\d,]+ members\b)")
_WE_PLEASED_RX = re.compile(r"(?i)^\W*we (?:are|were|have|'re)\s+(?:pleased|delighted|excited|proud|thrilled|hosting|holding|running|"
                            r"offering|launching|announcing)\b|^\W*we (?:will|invite|welcome|look forward)\b")


# Tags that mean the stored text was scraped page CHROME (cookie banner, joining credentials, menu, error page): the
# sentences around such text are not trusted either (owner update 2: RCR 1706/1707, PAS 2990 are blanked, not salvaged).
_CHROME_TAGS = frozenset({"consent_text", "joining_instructions", "menu_nav", "error_page"})


def _strip_postcodes(t: str) -> str:
    if not _POSTCODE_RX.search(t):
        return t
    out = _POSTCODE_RX.sub("", t)
    out = re.sub(r"\(\s*\)", "", out)
    out = re.sub(r"\s+([,.;:])", r"\1", out)
    out = re.sub(r",\s*,", ",", out)
    out = re.sub(r",\s*([.;:!?])", r"\1", out)
    return re.sub(r"\s+", " ", out).strip()


_CLAUSE_SPLIT_RX = re.compile(r"\s*(?:,|;|\s[–—-]\s|\()\s*|\s+(?:with|at|for|and|but|plus)\s+")


def _cut_fee_clause(sent: str) -> Optional[str]:
    """A sentence whose ONLY fee is a trailing clause ("EEG in the ICU is a meeting on 11 March 2027 discussing EEG ...,
    with a registration fee of £55.") keeps its first part: the text is cut at the last clause delimiter before the fee.
    None when the fee is not trailing (more than 6 words follow it), the rest is shorter than 6 words or still has a fee."""
    hits = [m for m in (rx.search(sent) for rx in (_PRICE_RX, FEE_SENTENCE_RX, _PROMO_RX)) if m]
    if not hits:
        return None
    first = min(hits, key=lambda m: m.start())
    if len(sent[first.end():].split()) > 6:
        return None
    delim = None
    for d in _CLAUSE_SPLIT_RX.finditer(sent, 0, first.start()):
        delim = d
    if delim is None:
        return None
    rest = re.sub(r"(?i)\s+(?:priced|costing|costs?|charged|available|offered|at a (?:cost|price) of)$", "",
                  sent[:delim.start()].rstrip(" ,;–—-("))
    if _check_truncated(rest + ".") or len(rest.split()) < 6 or any(rx.search(rest) for rx in (_PRICE_RX, FEE_SENTENCE_RX, _PROMO_RX)):
        return None
    return rest + "."


def _society_sentence(sent: str, title: str) -> bool:
    """About the organising society rather than the event: 'The Royal College of X is the professional body for ...',
    'We are ...', 'Our members ...'. A sentence that names the event AND an event-kind noun describes the event."""
    if not (_ORG_MISSION_RX.search(sent) or _SOCIETY_SENT_RX.search(sent)):
        return False
    if _WE_PLEASED_RX.search(sent) and _names_subject(sent, title):
        return False
    return not (_KIND_RX.search(sent) and _names_subject(sent, title))


def _row_value(row: dict, key: str):
    return (row or {}).get(key)


def row_dates_apply(row: dict) -> bool:
    """False when the stored start / end dates are not THE dates of the event: a course whose dates come from its sessions
    (schedule_type 'sessions' / 'local_centres') or an on-demand recording (start_date = access deadline) may state any
    session / access date."""
    row = row or {}
    schedule = str(row.get("schedule_type") or "").lower()
    sessions = str(row.get("event_type") or "").lower() == "course" and schedule in ("sessions", "local_centres")
    return not (sessions or row.get("is_on_demand"))


def _conflict_tag(sent: str, row: dict, prices) -> Optional[str]:
    dated = row_dates_apply(row)
    bad = logistics_contradictions(
        sent, start_date=_row_value(row, "start_date") if dated else None,
        end_date=_row_value(row, "end_date") if dated else None, city=_row_value(row, "city"),
        venue_name=_row_value(row, "venue_name"), prices=prices, region=_row_value(row, "region"),
        country=_row_value(row, "country"), title=_row_value(row, "conference_name") or "",
        event_format=_row_value(row, "event_format"), is_on_demand=bool(_row_value(row, "is_on_demand")))
    if not bad:
        return None
    return "date_conflict" if any(b.startswith("date") for b in bad) else "place_conflict"


def trim_for_publish(text: str, row: dict, prices=None) -> TrimResult:
    """Remove from `text` every sentence that must not be published and return what remains (owner update 3):
    fee / price / discount sentences ('fee_sentence'; a trailing fee clause is cut off instead: 'fee_clause'), registration instructions ('registration_sentence'), sentences about
    the organising society ('society_sentence'), sentences whose place / date conflicts with the stored fields
    ('place_conflict' / 'date_conflict'), off-topic sentences (the `describes_event` reason codes: login, hotel booking,
    newsletter, consent text, name lists ...), a glued speaker / affiliation fragment ('name_fragment') and UK postcodes
    ('postcode'). The remainder is returned only when it passes `describes_event`; otherwise text is None with the reason
    (the first removal tag when nothing was left, or the chrome tag: a text that carries cookie / consent text, joining
    credentials, a menu or an error page is page chrome and is not salvaged). A text with nothing to remove comes back whitespace-normalised, removed=[]."""
    row = row or {}
    title = row.get("conference_name") or ""
    raw = html.unescape(text) if isinstance(text, str) else ""
    t = re.sub(r"\s+", " ", raw).strip()        # whitespace only: quotes and dashes stay as they were
    if not t or not re.search(r"[A-Za-z0-9]", t):
        return TrimResult(None, [], "empty")
    if _nav_run(raw) or _heading_run(t):
        return TrimResult(None, [], "menu_nav")          # a pasted menu cannot be trimmed into a description
    removed: List[str] = []
    t2 = _strip_postcodes(t)
    if t2 != t:
        removed.append("postcode")
        t = t2
    kept: List[str] = []
    for sent in _split_sentences(t):
        frag, rest = _split_name_fragment(sent)
        if frag:
            removed.append("name_fragment")
            sent = rest
            if not sent.strip():
                continue
        hit = _about_something_else(sent, sent)
        if hit and hit[0] == "price_promo":
            cut = _cut_fee_clause(sent)
            if cut:
                removed.append("fee_clause")
                sent, hit = cut, _about_something_else(cut, cut)
        if hit:
            removed.append("fee_sentence" if hit[0] == "price_promo" else hit[0])
            continue
        if _REGISTER_RX.search(sent):
            removed.append("registration_sentence")
            continue
        if _society_sentence(sent, title):
            removed.append("society_sentence")
            continue
        tag = _conflict_tag(sent, row, prices)
        if tag:
            removed.append(tag)
            continue
        kept.append(sent)
    removed = list(dict.fromkeys(removed))
    chrome = [x for x in removed if x in _CHROME_TAGS]
    if chrome:
        return TrimResult(None, removed, chrome[0])      # page chrome in the text: nothing around it can be trusted
    if not kept:
        sentence_tags = [x for x in removed if x != "postcode"]
        return TrimResult(None, removed, (sentence_tags or removed or ["empty"])[0])
    out = " ".join(kept)
    res = describes_event_gated(out, row)
    if not res.ok:
        return TrimResult(None, removed, res.reason)
    return TrimResult(out, removed, None)
