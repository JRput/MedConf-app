"""Shared core of the description rewrite (TICKET_DESCRIPTIONS Fix 2 + Fix 5).

Used by tools/rewrite_descriptions.py and the remediator's capped nightly batch, so
both run the SAME function: `rewrite_row(row, ctx)`.

Per row:
  1. pick the event's OWN page (source_url, then booking_url, then a same-host organiser_url; the first
     that passes robots + identity is used and logged; one browser retry when the page is an empty shell); refuse document, archive /
     previous-edition and site-wide pages; robots.txt respected (robots_gate);
  2. identity gate (discovery.page_identity + own_page_scope): a REJECTED page, a page
     naming a sibling event, or a page shared by several rows without a STRONG verdict
     is refused;
  3. clean to main text (no nav / footer / cookie / scripts), capped at ~6k chars;
  4. the text chain writes 2-3 sentences (40-80 words) from that text only;
  5. validate: check_description ok (strict style) AND passes_style AND the text names
     the event's subject; one retry with the validator's issues fed back; otherwise the
     result is None ("no good description": the caller blanks the row only for a harmful stored text and
     keeps a merely thin / logistics-bearing one, see no_good_action).

Never raises. Nothing here writes to the database; callers do (compare-and-swap).
"""
from __future__ import annotations

import hashlib
import html as _html
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from description_quality import (
    BROKEN_REASONS, NULL_ON_NO_GOOD, check_description, passes_style, style_issues, _subject_tokens, _stem,
)

logger = logging.getLogger(__name__)

MAX_SOURCE_CHARS = 6000
MIN_SOURCE_CHARS = 200
LLM_MAX_TOKENS = 1024
# nemotron-3.5-lightning is a reasoning model: with thinking on it spent 4096 tokens and returned no
# answer (2026-12-05). Thinking off answers in ~50 tokens; other chain models ignore the flag.
_NO_THINK = {"chat_template_kwargs": {"enable_thinking": False}}
LLM_HARD_S = 75.0

# Outcomes. "written" = a validated description; the rest all mean "no new description". What happens to the
# STORED text then depends on why it failed (no_good_action): harmful text is blanked, thin / logistics text kept.
NO_GOOD = ("page_refused", "no_source_text", "validation_failed")
TRANSIENT = ("fetch_failed", "llm_failed", "no_url")                  # -> leave the row alone
OUTCOMES = ("written",) + NO_GOOD + TRANSIENT

_STRIP_BLOCK_RE = re.compile(
    r"(?is)<(script|style|svg|noscript|nav|header|footer|aside|form|template|"
    r"iframe|button|select|figure)\b.*?</\1\s*>")
_STRIP_CLASS_RE = re.compile(
    r"""(?is)<(div|section|ul|ol|p|span)\b[^>]*(?:class|id)=["'][^"']*"""
    r"""(?:cookie|consent|gdpr|breadcrumb|menu|navbar|nav-|sidebar|banner|"""
    r"""skip-link|social|share|related|newsletter)[^"']*["'][^>]*>.*?</\1\s*>""")
_LINE_CHROME_RE = re.compile(
    r"cookies?\b|privacy policy|terms (?:and|&|of)|accept all|all rights reserved|skip to|"
    r"become a member|log ?in\b|sign ?in\b|sign ?up|my account|subscribe|newsletter|follow us|"
    r"back to top|read more|click here|javascript|share this|copyright|©", re.I)
_BLOCK_SPLIT_RE = re.compile(r"(?i)</?(?:p|div|li|ul|ol|tr|td|th|table|h[1-6]|br|section|article|dd|dt|blockquote)\b[^>]*>")


@dataclass
class RewriteResult:
    outcome: str
    new_text: Optional[str] = None
    page_url: Optional[str] = None
    source_sha256: Optional[str] = None
    source_chars: int = 0
    model: Optional[str] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    calls: int = 0
    detail: Optional[str] = None
    seconds: float = 0.0
    fetch: Optional[str] = None                 # 'httpx' | 'browser' for the page that was used
    candidates: List[str] = field(default_factory=list)   # 'which:url -> verdict' for every page tried
    page_which: Optional[str] = None            # source_url | booking_url | organiser_url

    def log_fields(self, row_id) -> Dict[str, Any]:
        return {"id": row_id, "page_url": self.page_url, "source_sha256": self.source_sha256,
                "model": self.model, "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens, "outcome": self.outcome,
                "source_chars": self.source_chars,
                "detail": self.detail, "fetch": self.fetch, "page_which": self.page_which,
                "candidates": self.candidates}


# ---------------------------------------------------------------- LLM

@dataclass
class LLMReply:
    text: Optional[str]
    model: Optional[str] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0


def make_llm(max_tokens: int = LLM_MAX_TOKENS, hard_s: float = LLM_HARD_S) -> Callable[[str], LLMReply]:
    """A closure over the production text chain that reports which model answered."""
    from openai import OpenAI
    from config import KIMI_API_KEY, KIMI_BASE_URL
    from llm_client import chat_completion
    from vision import call_with_hard_timeout
    client = OpenAI(api_key=KIMI_API_KEY, base_url=KIMI_BASE_URL, max_retries=0)

    def call(prompt: str) -> LLMReply:
        try:
            def go(extra):
                kw = {"extra_body": extra} if extra else {}
                return call_with_hard_timeout(
                    lambda: chat_completion(client, chain="text",
                                            messages=[{"role": "user", "content": prompt}],
                                            temperature=0.2, max_tokens=max_tokens, timeout=60.0, **kw),
                    hard_s)
            try:
                resp = go(_NO_THINK)
            except Exception as e:  # noqa: BLE001
                if "400" not in str(e) and "extra" not in str(e).lower():
                    raise
                resp = go(None)      # a chain model that rejects the flag
            u = getattr(resp, "usage", None)
            return LLMReply((resp.choices[0].message.content or "").strip(),
                            getattr(resp, "model", None),
                            int(getattr(u, "prompt_tokens", 0) or 0),
                            int(getattr(u, "completion_tokens", 0) or 0))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"description_rewrite: LLM call failed: {e}")
            return LLMReply(None)

    return call


def no_good_action(reason: Optional[str], strict_blank: bool = False) -> str:
    """'null' or 'keep' for a failing row when no good rewrite could be produced (foreman decision 2026-12-05).
    Only the harmful reasons (description_quality.NULL_ON_NO_GOOD) blank the stored text; `too_thin` and
    `contains_logistics` keep it (coded). strict_blank restores "NULL on any failure"."""
    return "null" if strict_blank or reason in NULL_ON_NO_GOOD else "keep"


# ---------------------------------------------------------------- page text

def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


def _meta(html: str, name: str) -> Optional[str]:
    for rx in (rf"""<meta\b[^>]*(?:property|name)=["']{name}["'][^>]*content=["']([^"']*)""",
               rf"""<meta\b[^>]*content=["']([^"']*)["'][^>]*(?:property|name)=["']{name}["']"""):
        m = re.search(rx, html or "", re.I)
        if m:
            return _norm(_html.unescape(m.group(1))) or None
    return None


_PRICE_LINE_RX = re.compile(
    r"(?:[£$€]|\b(?:GBP|USD|EUR|CHF|HKD|SGD|BRL)\s?)\s?\d|\b\d[\d,]*(?:\.\d{1,2})?\s?(?:GBP|USD|EUR|pounds|euros|dollars)\b", re.I)
_FEE_LABEL_RX = re.compile(
    r"(?i)^\W*(?:(?:non[- ]?)?members?|fellows?|trainees?|students?|retired|concession(?:s|ary)?|early[- ]?bird|late|"
    r"standard|delegates?|consultants?|nurses?|doctors?|all grades|full rate|day rate|international|uk)\b")
_FEE_TABLE_RX = re.compile(r"(?is)<table\b.*?</table\s*>")


def is_fee_line(line: str) -> bool:
    """A fee-table line: carries a currency amount, or is a short price-category label ("Non-member all grades
    except student / retired") with no sentence in it. Such lines say who pays what, not what the event is."""
    if _PRICE_LINE_RX.search(line):
        return True
    words = line.split()
    return (len(words) <= 12 and not re.search(r"[.!?]\s*$", line) and bool(_FEE_LABEL_RX.match(line))
            and bool(re.search(r"(?i)\b(?:member|student|retired|concession|early|grades?|trainee|rate)", line)))


def clean_page_text(html: str, limit: int = MAX_SOURCE_CHARS) -> str:
    """Main text of a page: meta description, then the headings / paragraphs / list items
    of <main> or <article> with chrome removed. Plain lines, deduplicated, capped."""
    from description_boilerplate import is_boilerplate
    lines: List[str] = []
    seen = set()

    def add(t: str):
        t = _norm(_html.unescape(re.sub(r"<[^>]+>", " ", t)))
        if not t or t.lower() in seen:
            return
        if _LINE_CHROME_RE.search(t) or is_boilerplate(t) or is_fee_line(t):
            return
        if len(t.split()) < 4 and not t.endswith((".", ":")) and len(t) < 40 and not t.isupper():
            # short link-like fragments; short headings are kept below via the heading pass
            return
        seen.add(t.lower())
        lines.append(t)

    for name in ("description", "og:description"):
        m = _meta(html, name)
        if m:
            add(m)
    body = _STRIP_BLOCK_RE.sub(" ", html or "")
    body = _STRIP_CLASS_RE.sub(" ", body)
    for tag in ("main", "article"):
        m = re.search(rf"(?is)<{tag}\b[^>]*>(.*)</{tag}\s*>", body)
        if m:
            body = m.group(1)
            break
    body = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1\s*>", " ", body)
    # a table that carries a price is a fee table: its labels are ticket categories, not event content
    body = _FEE_TABLE_RX.sub(lambda m: " " if _PRICE_LINE_RX.search(re.sub(r"<[^>]+>", " ", m.group(0))) else m.group(0), body)
    for chunk in _BLOCK_SPLIT_RE.split(body):
        add(chunk)
    out, n = [], 0
    for ln in lines:
        if n + len(ln) + 1 > limit:
            break
        out.append(ln)
        n += len(ln) + 1
    return "\n".join(out)


# ---------------------------------------------------------------- page selection + identity

def pick_page_url(row: dict) -> Optional[str]:
    for k in ("source_url", "booking_url"):
        u = (row.get(k) or "").strip()
        if u.lower().startswith(("http://", "https://")):
            return u.split("#")[0]
    return None


def _host(u: str) -> str:
    from urllib.parse import urlparse
    h = (urlparse(u).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def _extractor_class(source_id):
    """The registered extractor CLASS of the row's source (class attributes only; None when unknown)."""
    try:
        from extractors import EXTRACTOR_REGISTRY
        return EXTRACTOR_REGISTRY.get(source_id)
    except Exception:  # noqa: BLE001
        return None


def candidate_urls(row: dict) -> List[Tuple[str, str]]:
    """(which, url) in order: source_url, booking_url, organiser_url. The organiser URL counts only on the
    same host as the source or booking URL (the event's own site / registration host); nothing else is
    ever followed."""
    def ok(u):
        u = (u or "").strip()
        return u.split("#")[0] if u.lower().startswith(("http://", "https://")) else None
    out, seen = [], set()
    src, bk, org = ok(row.get("source_url")), ok(row.get("booking_url")), ok(row.get("organiser_url"))
    ext = _extractor_class(row.get("source_id"))
    forbidden = tuple(h.lower() for h in (getattr(ext, "FORBIDDEN_HOSTS", ()) or ()))
    discovery_off = ext is not None and getattr(ext, "DISCOVERY_ENABLED", True) is False
    for which, u in (("source_url", src), ("booking_url", bk), ("organiser_url", org)):
        if not u or u.rstrip("/") in seen:
            continue
        h = _host(u)
        if forbidden and any(h == f or h.endswith("." + f) for f in forbidden):
            continue                         # a terms-barred host: never fetched, whatever field it sits in
        if discovery_off and which != "source_url":
            continue                         # discovery off: only the row's own source page is followed
        if which == "organiser_url" and _host(u) not in {_host(x) for x in (src, bk) if x}:
            continue
        seen.add(u.rstrip("/"))
        out.append((which, u))
    return out


MIN_PROSE_CHARS = 150


def prose_chars(text: str) -> int:
    """Characters in running-prose lines (>= 10 words, mostly lower-case words). A page that only carries the
    title, a date line and an address has nothing to describe the event from."""
    n = 0
    for line in (text or "").split("\n"):
        words = re.findall(r"[A-Za-z][A-Za-z'’-]*", line)
        if len(words) >= 10 and sum(w[0].islower() for w in words) / len(words) >= 0.5:
            n += len(line)
    return n


def _significant_title_words(title: str) -> List[str]:
    return [w for w in _subject_tokens(title) if not w.isdigit()]


def _acronyms(title: str) -> List[str]:
    return [a for a in re.findall(r"\b[A-Z][A-Za-z]*[A-Z0-9][A-Za-z0-9]*\b", title or "") if len(a) >= 3]


def mentions_subject(text: str, title: str) -> bool:
    """True when the text carries >= 1 significant title word (stem match) or an acronym
    from the title. A title with no significant word at all cannot be checked: accepted."""
    t = _norm(text).lower()
    words = _significant_title_words(title)
    acr = _acronyms(title)
    if not words and not acr:
        return True
    tw = {_stem(w) for w in re.findall(r"[a-z][a-z'’]+", t)}
    if any(_stem(w) in tw for w in words):
        return True
    return any(a.lower() in t for a in acr)


def check_identity(row: dict, url: str, html: str, *, shell_titles: Iterable[str] = (),
                   shared: bool = False) -> Tuple[Optional[str], Optional[str]]:
    """(scoped_html, refusal_reason). Reuses discovery's identity rules."""
    from extractors import discovery as D
    if D.url_edition_reason(row, url):
        return None, f"edition:{D.url_edition_reason(row, url)}"
    low = url.lower().split("?")[0]
    if low.endswith((".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx")):
        return None, "document_url"
    text = D._to_text(html)
    o_html, o_text, _lines, o_reason = D.own_page_scope(row, html, text, shell_titles)
    if not o_html:
        return None, o_reason or "empty_scope"
    own = [p for p in (D._own_path(url),) if p]
    verdict, why = D.page_identity(row, url, html, text, own=own, shell_titles=shell_titles)
    if verdict == D.REJECTED:
        return None, f"rejected:{why}"
    if verdict == D.WEAK:
        if why == "acronym_row":
            return None, f"weak:{why}"
        # no_strong_identity / other_shell_in_body: acceptable only for the event's own, unshared
        # page whose OWN-PAGE WINDOW names it. own_page_scope has already cut the text at the first
        # sibling title after the main <h1> (related-event boxes and menus fall outside), so the
        # text read below can never carry a sibling's content.
        if shared:
            return None, "weak:shared_page"
        if not mentions_subject(o_text[:20000], row.get("conference_name") or ""):
            return None, "weak:subject_absent"
    return o_html, None


# ---------------------------------------------------------------- prompt + validation

_PROMPT = """You write the short description shown for a medical conference, course or CPD event.

Write 2 or 3 sentences, 40 to 80 words in total, in UK English, using ONLY the page text below.
Cover what the event is, who it is for, and its main topics or format.
Rules:
- Use only facts stated in the page text. Do not invent anything.
- Do NOT mention dates, years, deadlines, fees, prices, venue, city, addresses, registration or links.
- No marketing filler ("world-class", "unmissable", "join us"), no headings, no bullet points, no markdown.
- Describe the event itself, not the organiser's legal status, its website or its travel grants.
- Refer to the event by its name or acronym at least once.
- Plain prose only. Reply with the description and nothing else.

EVENT NAME: {title}

PAGE TEXT:
{text}
"""

_RETRY = """

Your previous answer was rejected: {issues}
Previous answer: {prev}
Write a corrected description that fixes this."""


def _clean_output(raw: Optional[str]) -> str:
    t = raw or ""
    t = re.sub(r"(?is)<think>.*?</think>", " ", t)
    t = re.sub(r"(?is)^.*?</think>", " ", t)      # an unopened reasoning block
    t = t.strip().strip("`").strip()
    t = re.sub(r"^(?:description|summary)\s*:\s*", "", t, flags=re.I)
    t = re.sub(r"[*_#]+", "", t)
    t = _norm(t).strip("\"“”")
    return t


_PLACE_PHRASE_RX = re.compile(r"\b(?:held|hosted|located|based|taking place|takes place|take place)\s+(?:at|in|on)\b", re.I)


_NUM_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
              9: "nine", 10: "ten", 11: "eleven", 12: "twelve"}
_SENT_START_RX = re.compile(r"(?:^|[.!?]\s+)$")


def _term_key(w: str) -> str:
    w = w.lower().replace("’", "'")
    return w[:-2] if w.endswith("'s") else w


def ungrounded_terms(text: str, source: str, title: str = "") -> List[str]:
    """Capitalised names, acronyms and numbers in `text` that appear neither in the page text nor in the
    event title. Ordinary paraphrase (lower-case words, sentence-initial words) is never checked."""
    base = _norm(f"{source or ''} {title or ''}")
    have = {_term_key(w) for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9'’&/.+-]*", base)}
    have |= {w for h in list(have) for w in re.split(r"[-/&.]", h) if w}
    low = base.lower()
    out: List[str] = []
    t = _norm(text)
    for m in re.finditer(r"[A-Za-z0-9][A-Za-z0-9'’&+-]*", t):
        tok = m.group(0)
        pieces = [x for x in re.split(r"[-&+]", tok) if x]
        for piece in pieces:
            key = _term_key(piece)
            if key in have or key.rstrip("s") in have or (key + "s") in have:
                continue
            if piece.isdigit():
                n = int(piece)
                if _NUM_WORDS.get(n) and re.search(r"\b" + _NUM_WORDS[n] + r"\b", low):
                    continue
                out.append(piece)
            elif re.fullmatch(r"[A-Z0-9]{2,}s?", piece) or (piece[0].isupper() and any(c.isupper() for c in piece[1:])):
                out.append(piece)                                   # acronym / CamelCase
            elif piece[0].isupper() and not _SENT_START_RX.search(t[:m.start()]) and len(piece) > 1:
                out.append(piece)                                   # mid-sentence capitalised name
    seen, res = set(), []
    for w in out:
        if w.lower() not in seen:
            seen.add(w.lower())
            res.append(w)
    return res


_GENERIC = set("""about above across after again also among another because been before being between both bring brings
cover covers covered course courses conference conferences congress delegate delegates designed discuss
event events experience focus focused focusing forum from have include includes including aimed into more most
other over participants professionals programme program provide provides provided session sessions share sharing
should specialists study such that their them then there these they this those through together under upon
very well were what when where which while with within without will would your you also each many much
meeting meetings offers offer allows allow""".split())
MIN_SENTENCE_OVERLAP = 2


def _ckey(w: str) -> str:
    w = re.sub(r"(?:ations?|ings?|ions?|ies|es|s)$", "", w) if len(w) > 6 else w
    return w[:6]


_MONTHS = set("january february march april may june july august september october november december".split())


def _content_stems(text: str, exclude: Iterable[str] = ()) -> set:
    out = set()
    for w in re.findall(r"[a-z][a-z'’-]+", (text or "").lower()):
        w = w.strip("'’-")
        if len(w) < 4 or w in _GENERIC:
            continue
        st = _ckey(w)
        if st not in exclude:
            out.add(st)
    return out


def unsupported_sentences(text: str, source: str, title: str = "") -> List[str]:
    """Sentences of `text` sharing fewer than MIN_SENTENCE_OVERLAP content words (stemmed; stop-words, generic
    event words and the title's own words excluded) with the page text: invented generic filler."""
    from description_quality import _sentences
    names = title or ""
    words = lambda x: {_ckey(w) for w in re.findall(r"[a-z][a-z'’]{2,}", x.lower()) if w not in _MONTHS}  # noqa: E731
    ttoks = words(names)
    best, best_n = "", 0
    for ln in (source or "").split("\n"):                       # the page line that names the event
        ln = ln.strip()
        if 0 < len(ln) <= 160:
            n = len(ttoks & words(ln))
            if n > best_n:
                best, best_n = ln, n
    first = next((ln.strip() for ln in (source or "").split("\n") if ln.strip()), "")
    tw = words(f"{names} {best} {first if len(first) <= 120 else ''}")
    page = _content_stems(source, tw)
    bad = []
    for sent in _sentences(_norm(text)):
        if len(_content_stems(sent, tw) & page) < MIN_SENTENCE_OVERLAP:
            bad.append(sent)
    return bad


def _own_names(row: dict) -> list:
    """The row's own society code, when the caller attached it as row['_society'] (in memory only)."""
    soc = row.get("_society")
    return [soc] if soc else []


def foreign_places(text: str, title: str, own: Iterable[str] = ()) -> List[str]:
    """Place names (UK + world gazetteer, location.py) stated in `text` that are neither in the event title nor
    inside an organiser's name ("Royal College of Surgeons of Edinburgh") nor the row's own organiser: a venue /
    logistics mention that the page, not the stored row, supplied ("face-to-face venue in Bristol")."""
    try:
        import location
        from description_quality import _place_is_not_venue
        d = location._get()
    except Exception:  # noqa: BLE001 - an unreadable gazetteer must not block a valid text
        return []
    own_low = " ".join(str(o).lower() for o in own if o)
    runs = [m.group(0) for m in re.finditer(r"(?:[A-Z][\w'’.-]*)(?:\s+(?:of\s+)?[A-Z][\w'’.-]*){0,2}", text)]
    found: List[str] = []
    for run in runs:
        words = run.split()
        for n in (3, 2, 1):
            hit = None
            for i in range(0, len(words) - n + 1):
                cand = " ".join(words[i:i + n]).strip(".,;:'’")
                k = location._key(cand)
                if not k or k in location._NO_SUBSTRING and n == 1:
                    continue
                if k in d.uk_idx or k in d.world_idx:
                    hit = cand
                    break
            if hit:
                if hit.lower() in own_low or _place_is_not_venue(hit, text, title):
                    break
                found.append(hit)
                break
    return list(dict.fromkeys(found))


def validate(text: str, row: dict, prices: Optional[Iterable[float]] = None,
             source: Optional[str] = None) -> List[str]:
    """Issues (empty = valid): strict quality check + owner style + subject mention."""
    issues: List[str] = []
    kw = dict(title=row.get("conference_name") or "", start_date=row.get("start_date"),
              end_date=row.get("end_date"), city=row.get("city"), venue_name=row.get("venue_name"))
    res = check_description(text, prices=prices, strict_style=True, organiser=_own_names(row), **kw)
    if not res.ok:
        issues.append(f"{res.reason}" + (f" ({res.detail})" if res.detail else ""))
    issues += style_issues(text, city=row.get("city"), venue_name=row.get("venue_name"), title=kw["title"])
    if not mentions_subject(text, kw["title"]):
        issues.append("does not mention the event's name or subject")
    if _PLACE_PHRASE_RX.search(text):
        issues.append("states where or when the event is held (venue / date wording)")
    places = foreign_places(text, kw["title"], _own_names(row))
    if places:
        issues.append("names a place that is not in the event title (venue / logistics): " + ", ".join(places[:3]))
    if source is not None:
        bad = ungrounded_terms(text, source, kw["title"])
        if bad:
            issues.append("names / numbers not in the page text: " + ", ".join(bad[:5]))
        bad_s = unsupported_sentences(text, source, kw["title"])
        if bad_s:
            issues.append("sentence not supported by the page text (use only facts the page states): "
                          + "; ".join(x[:80] for x in bad_s[:2]))
    seen, out = set(), []
    for i in issues:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out


def row_fails_check(row: dict, prices: Optional[Iterable[float]] = None) -> Optional[str]:
    """Reason code if the stored description fails the (strict) check, else None."""
    res = check_description(row.get("description"), title=row.get("conference_name") or "",
                            start_date=row.get("start_date"), end_date=row.get("end_date"),
                            city=row.get("city"), venue_name=row.get("venue_name"),
                            prices=prices, strict_style=True, organiser=_own_names(row))
    return None if res.ok else res.reason


# ---------------------------------------------------------------- the one function

def rewrite_row(row: dict, llm: Callable[[str], LLMReply], *,
                fetch: Optional[Callable[[str], Optional[str]]] = None,
                prices: Optional[Iterable[float]] = None,
                shell_titles: Iterable[str] = (), shared: bool = False,
                robots_ok: Optional[Callable[[str], bool]] = None,
                browser_fetch: Optional[Callable[[str], Optional[str]]] = None,
                is_shared: Optional[Callable[[str], bool]] = None) -> RewriteResult:
    """Fetch the event's own page, write + validate a description. Never raises.
    `browser_fetch`: the one-shot retry for JS shells (None = no browser retry).
    `is_shared(url)`: whether a candidate page is shared by several rows (default: `shared` for all)."""
    t0 = time.time()
    res = RewriteResult("no_url")
    try:
        res = _rewrite(row, llm, fetch, prices, shell_titles, shared, robots_ok, browser_fetch, is_shared)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_rewrite: row {row.get('id')} crashed: {e}")
        res = RewriteResult("llm_failed", detail=f"crash: {e}")
    res.seconds = time.time() - t0
    return res


def make_browser_fetch() -> Callable[[str], Optional[str]]:
    """One shared headless browser (http_fetch's own Playwright path, same agent as the scraper's fallback),
    launched on first use. Playwright's sync API is bound to the thread that started it, so every browser
    call runs on ONE dedicated worker thread (calls from the tool's pool are serialised through it). The
    caller has already passed robots + identity for the URL; the result goes through the same gates."""
    from concurrent.futures import ThreadPoolExecutor
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="desc-browser")
    state: Dict[str, Any] = {}

    def work(url: str) -> Optional[str]:
        try:
            if "ctl" not in state:
                from browser import BrowserController
                ctl = BrowserController()
                ctl.launch()
                state["ctl"] = ctl
            from extractors.http_fetch import _fetch_via_browser
            return _fetch_via_browser(url, state["ctl"].page)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"description_rewrite: browser fetch of {url} failed: {e}")
            return None

    def fetch(url: str) -> Optional[str]:
        try:
            return pool.submit(work, url).result(timeout=120)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"description_rewrite: browser fetch of {url} timed out / failed: {e}")
            return None
    return fetch


_RANK = {"fetch_failed": 3, "no_source_text": 2, "page_refused": 1}   # a transient failure wins: leave the row alone


def _select_page(row, fetch, robots_ok, shell_titles, shared, browser_fetch, is_shared):
    """First candidate page that passes robots + identity and has enough text.
    Returns (text, url, which, fetch_kind, attempts, None) or (None, ..., failure RewriteResult)."""
    attempts: List[str] = []
    best: Optional[RewriteResult] = None
    browser_used = False

    def note(res):
        nonlocal best
        if best is None or _RANK.get(res.outcome, 0) > _RANK.get(best.outcome, 0):
            best = res

    for which, url in candidate_urls(row):
        if not robots_ok(url):
            attempts.append(f"{which}:{url} -> robots_disallow")
            note(RewriteResult("page_refused", page_url=url, detail="robots_disallow"))
            continue
        sh = is_shared(url) if is_shared else shared
        html, kind = fetch(url), "httpx"
        for rnd in range(2):
            reason, text, scoped = None, "", None
            if not html:
                reason = "fetch_failed"
            else:
                scoped, refusal = check_identity(row, url, html, shell_titles=shell_titles, shared=sh)
                if scoped is None:
                    reason = refusal or "refused"
                else:
                    text = clean_page_text(scoped)
                    if len(text) < MIN_SOURCE_CHARS or prose_chars(text) < MIN_PROSE_CHARS:
                        reason = "no_source_text"
            if reason is None:
                attempts.append(f"{which}:{url} -> ok ({kind})")
                return text, url, which, kind, attempts, None
            shell = reason in ("fetch_failed", "no_source_text") or reason.startswith("weak:subject_absent")
            if rnd == 0 and shell and browser_fetch is not None and not browser_used:
                browser_used = True                      # ONE browser retry per row
                html, kind = browser_fetch(url), "browser"
                continue
            attempts.append(f"{which}:{url} -> {reason} ({kind})")
            if reason == "fetch_failed":
                note(RewriteResult("fetch_failed", page_url=url))
            elif reason == "no_source_text":
                note(RewriteResult("no_source_text", page_url=url, source_chars=len(text),
                                   source_sha256=hashlib.sha256(text.encode()).hexdigest() if text else None))
            else:
                note(RewriteResult("page_refused", page_url=url, detail=reason))
            break
    return None, None, None, None, attempts, best or RewriteResult("no_url")


def _rewrite(row, llm, fetch, prices, shell_titles, shared, robots_ok, browser_fetch=None,
             is_shared=None) -> RewriteResult:
    if not candidate_urls(row):
        return RewriteResult("no_url")
    if robots_ok is None:
        import robots_gate
        robots_ok = robots_gate.allowed
    if fetch is None:
        from extractors.http_fetch import fetch_html
        fetch = lambda u: fetch_html(u, browser=None)  # noqa: E731  (httpx only; the browser retry is `browser_fetch`)
    text, url, which, kind, attempts, failure = _select_page(
        row, fetch, robots_ok, shell_titles, shared, browser_fetch, is_shared)
    if failure is not None:
        failure.candidates = attempts
        return failure
    sha = hashlib.sha256(text.encode()).hexdigest()
    out = RewriteResult("validation_failed", page_url=url, source_sha256=sha, source_chars=len(text),
                        fetch=kind, page_which=which, candidates=attempts)
    title = row.get("conference_name") or ""
    prompt = _PROMPT.format(title=title, text=text)
    prev, issues = None, []
    for attempt in range(2):
        p = prompt if attempt == 0 else prompt + _RETRY.format(issues="; ".join(issues), prev=prev)
        reply = llm(p)
        out.calls += 1
        out.prompt_tokens += reply.prompt_tokens
        out.completion_tokens += reply.completion_tokens
        out.model = reply.model or out.model
        if reply.text is None:
            out.outcome = "llm_failed"
            return out
        cand = _clean_output(reply.text)
        issues = validate(cand, row, prices, source=text) if cand else ["empty answer"]
        if not issues:
            out.outcome, out.new_text = "written", cand
            return out
        prev = cand
    out.detail = "; ".join(issues)[:300]
    return out
