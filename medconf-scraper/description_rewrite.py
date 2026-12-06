"""Shared core of the description rewrite (TICKET_DESCRIPTIONS, owner update 2026-12-05 evening).

ONE entry point: `process_row(row, source=..., llm=...)` -> RewriteResult.

Rules (owner, binding):
  1. Selection: a stored description that passes `check_description` (strict style) AND is not a near-verbatim
     copy of the event's page (> COPY_THRESHOLD of its sentences appear verbatim on the page) stays
     ('unchanged_ok'). Everything else (any failing reason, thin text, logistics, copied text) is rewritten.
  2. Format: ONE plain paragraph, 2-3 sentences, 25-90 words, own words: what the event is and what it covers.
     No dates, fees, venue / hotel / building names, emails, links, phone numbers.
  3. Every claim supported: name / number grounding, per-sentence content-word overlap with the page, a
     second LLM call listing each claim with a page quote (any unsupported claim -> reject, one retry with the
     issue fed back), and deterministic contradictions with the stored row (online / on-demand vs
     face-to-face; in-person vs online-only; place / venue / hotel / centre names).
  4. Blank ONLY when the page has no usable text (PageResult.outcome == 'no_usable_text'). A usable page whose
     two attempts fail validation keeps a non-junk old text ('kept:validation_failed') and blanks a junk one
     ('blank:junk_unfixable'). fetch_failed / refused -> 'left' (row untouched).

The page itself comes from description_pages.get_event_page (same fetch path as the scraper). Nothing here
writes to the database; the tool / remediator do (with backup + compare-and-swap). Never raises.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional

from description_quality import (
    BROKEN_REASONS, NULL_ON_NO_GOOD, check_description, style_issues, _subject_tokens, _stem, _sentences,
)

# Level 2 (recorded 2026-12-06): marketing / organisation-mission wording is never allowed in a rewrite.
_MARKETING_RX = re.compile(
    r"(?i)\b(?:premier|world[- ]class|world[- ]leading|renowned|unique|prestigious|acclaimed|foremost|cutting[- ]edge|"
    r"state[- ]of[- ]the[- ]art|unrivalled|unrivaled|unmissable|must[- ]attend|"
    r"leading\s+(?:experts?|specialists?|organi[sz]ations?|providers?|events?|conferences?|congress(?:es)?|voices|"
    r"authorit(?:y|ies)|figures|cent(?:re|er)s?)|(?:\ba|\bthe|\bone of the)\s+leading\b|"
    r"largest|biggest|most comprehensive|redefin\w+|what(?:'s| is) possible|"
    r"policy advocacy|advocacy|scholarly programs?|our mission|world[- ]famous)\b")
# Lines that describe the ORGANISATION, not the event: never a source for a claim.
_ORG_LINE_RX = re.compile(
    r"(?i)\b(?:our mission|our members|our vision|our values|was (?:founded|established)|founded in|established in|"
    r"(?:the|a) (?:society|association|college|faculty|academy|federation) (?:is|was|has|represents|exists)|"
    r"we are (?:a|the)|policy advocacy|advocacy|premier|world[- ]class|scholarly programs?|with over [\d,]+ members|"
    r"members? (?:worldwide|across))\b")

logger = logging.getLogger(__name__)

LLM_MAX_TOKENS = 1024
LLM_MAX_TOKENS = 1024
# nemotron-3.5-lightning is a reasoning model: with thinking on it spent 4096 tokens and returned no
# answer (2026-12-05). Thinking off answers in ~50 tokens; other chain models ignore the flag.
_NO_THINK = {"chat_template_kwargs": {"enable_thinking": False}}
LLM_HARD_S = 75.0


# Level 2 decisions (recorded): a stored text counts as a near-verbatim copy when more than 70 % of its
# sentences appear verbatim on the page; the claim check runs on the text chain's own (first live, cheapest)
# model through the same `llm` callable.
COPY_THRESHOLD = 0.70
MIN_WORDS, MAX_WORDS = 25, 90
MAX_SOURCE_CHARS = 6000
NO_GOOD = ("page_refused", "no_source_text", "validation_failed")      # legacy names (remediator shim)
TRANSIENT = ("fetch_failed", "llm_failed", "no_url")


@dataclass
class RewriteResult:
    action: str                      # 'rewritten' | 'unchanged_ok' | 'blank' | 'left'
    new_text: Optional[str] = None
    reason: str = ""
    page: Any = None                 # description_pages.PageResult | None
    model: Optional[str] = None
    tokens: int = 0
    checks: dict = field(default_factory=dict)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    calls: int = 0
    seconds: float = 0.0

    def log_fields(self, row_id) -> Dict[str, Any]:
        p = self.page
        return {"id": row_id, "url": getattr(p, "url", None), "how": getattr(p, "how", None),
                "page_outcome": getattr(p, "outcome", None), "model": self.model, "tokens": self.tokens,
                "action": self.action, "reason": self.reason, "calls": self.calls}

# ---------------------------------------------------------------- LLM

@dataclass
class LLMReply:
    text: Optional[str]
    model: Optional[str] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0


_BACKOFF_S = (5.0, 10.0)


def _sleep_backoff() -> None:
    import random
    time.sleep(random.uniform(*_BACKOFF_S))


def call_with_retries(once: Callable[[str, Optional[str]], "LLMReply"], prompt: str, models: List[Optional[str]],
                      backoff: Callable[[], None] = None) -> "LLMReply":
    """Timeout / empty answer: retry the SAME call once after a short backoff; if that fails too, try each further
    model of the chain for this call; the reply says which model answered. `once(prompt, pin)` -> LLMReply
    (text None on a failure)."""
    backoff = backoff or _sleep_backoff
    first = models[0] if models else None
    r = once(prompt, first)
    if r.text:
        return r
    backoff()
    r = once(prompt, first)
    if r.text:
        return r
    for m in models[1:]:
        logger.warning(f"description_rewrite: call failed twice, trying chain model {m}")
        r = once(prompt, m)
        if r.text:
            return r
    return r


def make_llm(max_tokens: int = LLM_MAX_TOKENS, hard_s: float = LLM_HARD_S,
             model: Optional[str] = None) -> Callable[[str], LLMReply]:
    """A closure over the production text chain that reports which model answered. `model` pins one named model
    (used for the third attempt, see second_model); the returned callable's `.second()` builds that pinned LLM."""
    from openai import OpenAI
    from config import KIMI_API_KEY, KIMI_BASE_URL
    from llm_client import chat_completion
    from vision import call_with_hard_timeout
    client = OpenAI(api_key=KIMI_API_KEY, base_url=KIMI_BASE_URL, max_retries=0)

    def attempt(prompt: str, pin: Optional[str]) -> LLMReply:
        try:
            def go(extra):
                kw = {"extra_body": extra} if extra else {}
                msgs = [{"role": "user", "content": prompt}]
                if pin:
                    return call_with_hard_timeout(
                        lambda: client.chat.completions.create(model=pin, messages=msgs, temperature=0.2,
                                                               max_tokens=max_tokens, timeout=hard_s - 10, **kw), hard_s)
                return call_with_hard_timeout(
                    lambda: chat_completion(client, chain="text", messages=msgs,
                                            temperature=0.2, max_tokens=max_tokens, timeout=60.0, **kw),
                    hard_s)
            try:
                resp = go({"reasoning_effort": "low"} if pin else _NO_THINK)   # pinned model: low reasoning (the 1T model otherwise times out)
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

    def call(prompt: str) -> LLMReply:
        try:
            from config import KIMI_MODEL_CHAIN
            chain = list(KIMI_MODEL_CHAIN)
        except Exception:  # noqa: BLE001
            chain = []
        # a pinned LLM (third attempt) retries itself only; the default LLM walks the chain after two failures
        models = [model] if model else [None] + chain[1:]
        r = call_with_retries(attempt, prompt, models)
        if r.model:
            logger.info(f"description_rewrite: answered by {r.model}")
        return r

    call.second = lambda: (make_llm(max(max_tokens, 3000), max(hard_s, 170.0), model=second_model()) if second_model() else None)
    return call


def second_model() -> Optional[str]:
    """The text chain's SECOND model from config (None when the chain has only one)."""
    try:
        from config import KIMI_MODEL_CHAIN
        return KIMI_MODEL_CHAIN[1] if len(KIMI_MODEL_CHAIN) > 1 else None
    except Exception:  # noqa: BLE001
        return None


def no_good_action(reason: Optional[str], strict_blank: bool = False) -> str:
    """'null' or 'keep' for a failing row when no good rewrite could be produced (foreman decision 2026-12-05).
    Only the harmful reasons (description_quality.NULL_ON_NO_GOOD) blank the stored text; `too_thin` and
    `contains_logistics` keep it (coded). strict_blank restores "NULL on any failure"."""
    return "null" if strict_blank or reason in NULL_ON_NO_GOOD else "keep"




def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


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
                if cand.lower().startswith("the "):
                    cand = cand[4:]            # "The Glasgow Oral Surgery Symposium": the article is not part of the place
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



# ---------------------------------------------------------------- prompts

_PROMPT = """You write the short description shown for a medical conference, course or CPD event.

Write ONE plain paragraph of 2 or 3 sentences (about 40 to 70 words) in UK English, in your own words, using ONLY
the page text below. Say what the event is and what it covers.
Rules:
- Use only facts the page text states. Do not invent or infer anything.
- Do NOT mention dates, years, deadlines, fees, prices, venue, hotel, building, city, address, registration, emails,
  phone numbers or links.
- Do not say whether it is online, face-to-face or hybrid unless the stored format below says so.
- Do not copy sentences from the page; paraphrase. No marketing words ("world-class", "unmissable", "join us").
- No headings, no sections such as "Who it is for", no bullet points, no markdown.
- Refer to the event by its name or acronym at least once.
- Reply with the paragraph and nothing else.

EVENT NAME: {title}
STORED FORMAT: {fmt}

PAGE TEXT:
{text}
"""

_RETRY = """

Your previous answer was rejected: {issues}
Previous answer: {prev}
Write a corrected paragraph that fixes this, using only what the page text states."""

_CLAIM_PROMPT = """You are fact-checking a short description of an event against the event's page text.

List every factual claim made in the DESCRIPTION. For each claim say whether the PAGE TEXT states it
(or says the same thing in other words) and quote the supporting words from the page exactly. The quote must
contain the claim's key nouns (what the claim is about), not just a related topic. A claim the page
does not state is unsupported.
Reply with JSON only, in this shape:
{{"claims": [{{"claim": "...", "supported": true, "quote": "words from the page"}}]}}

DESCRIPTION:
{desc}

PAGE TEXT:
{text}
"""


def _parse_claims(raw: Optional[str]) -> Optional[List[dict]]:
    t = raw or ""
    t = re.sub(r"(?is)<think>.*?</think>", " ", t)
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        return None
    cl = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(cl, list) or not cl:
        return None
    return [c for c in cl if isinstance(c, dict)]


def _quote_in_page(quote: str, page: str) -> bool:
    """A claimed quote must really be on the page: normalised substring, or >= 70 % of its content stems."""
    q, p = _norm(quote).lower(), _norm(page).lower()
    if not q:
        return False
    if q in p:
        return True
    qs = _content_stems(q)
    return bool(qs) and len(qs & _content_stems(p)) / len(qs) >= 0.7


def event_scoped_text(page: str, title: str) -> str:
    """The part of the page text that is about THE EVENT: from the first line that names it (>= half of the
    title's significant words, or its acronym) onward, with organisation-mission lines removed. A claim quote
    must come from here. When no line names the event the whole page minus mission lines is used."""
    lines = [ln for ln in (page or "").split("\n") if ln.strip()]
    words = [_stem(w) for w in _significant_title_words(title)]
    acr = [a.lower() for a in _acronyms(title)]
    start = 0
    for i, ln in enumerate(lines):
        low = ln.lower()
        stems = {_stem(w) for w in re.findall(r"[a-z][a-z'’]+", low)}
        hit = sum(w in stems for w in words)
        if (words and hit >= max(1, (len(words) + 1) // 2)) or any(a in low for a in acr):
            start = i
            break
    return "\n".join(ln for ln in lines[start:] if not _ORG_LINE_RX.search(ln))


def _quote_context(quote: str, page: str) -> str:
    """The page line(s) that contain the quote (the evidence sentence around a short quote)."""
    q = _norm(quote).lower()
    ctx = [ln for ln in (page or "").split("\n") if q and q[:60] in _norm(ln).lower()]
    return " ".join(ctx) or quote


def _quote_carries_claim(claim: str, quote: str, title: str = "", page: str = "") -> bool:
    """The evidence must contain the claim's KEY nouns (>= a third of the claim's content stems, the event title's own
    words excluded), not merely overlap the topic: "sessions on paediatric respiratory care" is not supported by a
    quote about a scholarship. The evidence is the quote plus the page line it sits in."""
    tw = {_ckey(w) for w in re.findall(r"[a-z][a-z'’]{2,}", (title or "").lower())}
    ck = _content_stems(claim, tw)
    if not ck:
        return True
    ev = _content_stems(quote) | _content_stems(_quote_context(quote, page))
    return len(ck & ev) >= -(-len(ck) // 3)   # >= a third of the claim's stems (verbs / fillers dilute the rest)


_FMT_WORDS = {
    "hybrid": re.compile(r"(?i)\bhybrid\b"),
    "in_person": re.compile(r"(?i)\bin[- ]person\b|\bface[- ]to[- ]face\b|\bon[- ]site\b"),
    "online": re.compile(r"(?i)\bonline\b|\bvirtual\b|\bwebinar\b|\bon[- ]demand\b"),
}


def stored_format_statement(text: str, fmt: Optional[str], title: str = "") -> bool:
    """True when `text` ONLY states the event's format and that is exactly what the stored row says: after removing
    the format words, the title's own words and generic event words NO content stem remains. A sentence that also
    says something else ("the in-person course includes cadaveric dissection") is verified normally."""
    f = (fmt or "").lower().replace("-", "_")
    f = {"inperson": "in_person", "virtual": "online", "on_demand": "online"}.get(f, f)
    if f not in _FMT_WORDS:
        return False
    if not _FMT_WORDS[f].search(text) or any(rx.search(text) for k, rx in _FMT_WORDS.items() if k != f):
        return False
    rest = text
    for rx in _FMT_WORDS.values():
        rest = rx.sub(" ", rest)
    tw = {_ckey(w) for w in re.findall(r"[a-z][a-z'’]{2,}", (title or "").lower())}
    return not (_content_stems(rest, tw) - {_ckey(w) for w in _FMT_FILLER})


_FMT_FILLER = ("held", "offered", "delivered", "taking", "place", "format", "attend", "attendance", "participate",
               "available", "delegates")


def claim_check(text: str, page: str, llm, title: str = "", fmt: Optional[str] = None) -> tuple:
    """(issues, reply) - issues lists each unsupported claim; [] = every claim supported with a real quote.
    reply is the LLMReply (tokens) or None. A failed call returns (None, reply)."""
    prompt = _CLAIM_PROMPT.format(desc=text, text=page[:MAX_SOURCE_CHARS])
    reply = llm(prompt)
    if reply.text is None:
        return None, reply
    claims = _parse_claims(reply.text)
    if claims is None:                 # truncated / malformed JSON: ask once more, shorter
        reply = llm(prompt + "\nList at most 6 claims. Reply with the JSON object only, no other text.")
        if reply.text is None:
            return None, reply
        claims = _parse_claims(reply.text)
    if claims is None:
        return ["claim check unreadable"], reply
    issues = []
    for c in claims:
        if stored_format_statement(str(c.get("claim") or ""), fmt, title):
            continue
        if (not c.get("supported") or not _quote_in_page(str(c.get("quote") or ""), page)
                or not _quote_carries_claim(str(c.get("claim") or ""), str(c.get("quote") or ""), title, page)):
            issues.append("unsupported claim: " + str(c.get("claim") or "?")[:100])
    return issues, reply


# ---------------------------------------------------------------- deterministic contradictions

_FACE_RX = re.compile(r"(?i)\bface[- ]to[- ]face\b|\bin[- ]person\b|\bhybrid\b|\bon[- ]site\b|\bonsite\b")
_ONLINE_ONLY_RX = re.compile(r"(?i)\bonline[- ]only\b|\b(?:entirely|fully|purely|wholly) (?:online|virtual)\b|"
                             r"\bvirtual[- ]only\b|\bonly (?:available )?online\b")
_VENUE_WORD_RX = re.compile(
    r"\b(?:[A-Z][\w'’&-]*\s+){0,3}(?:Hotel|Inn|Centre|Center|Hall|Campus|Building|Room|Suite|Auditorium|Theatre|"
    r"Theater|Arena|Pavilion|Lodge|Resort|Stadium)\b|"
    r"\b(?:[A-Z][\w'’&-]*\s+){1,3}(?i:church|chapel|cathedral|abbey|museum|library|gallery)\b")


def contradictions(text: str, row: dict) -> List[str]:
    """Statements that contradict the stored row, or name a venue-like place."""
    out: List[str] = []
    fmt = (row.get("event_format") or "").lower().replace("-", "_")
    online = bool(row.get("is_on_demand")) or fmt in ("online", "virtual", "on_demand")
    if online and _FACE_RX.search(text):
        out.append("says face-to-face / in-person / hybrid, but the stored event is online / on demand")
    if fmt in ("in_person", "inperson") and _ONLINE_ONLY_RX.search(text):
        out.append("says online only, but the stored event is in person")
    m = _VENUE_WORD_RX.search(text)
    if m and not _own_title_contains(m.group(0), row.get("conference_name") or ""):
        out.append("names a venue / hotel / centre: " + m.group(0).strip()[:40])
    return out


def _own_title_contains(phrase: str, title: str) -> bool:
    return _norm(phrase).lower() in _norm(title).lower()


def validate(text: str, row: dict, prices: Optional[Iterable[float]] = None,
             source: Optional[str] = None) -> List[str]:
    """Issues (empty = valid): quality check + owner format (one paragraph, 2-3 sentences, 25-90 words, no logistics)
    + subject mention + contradictions + grounding."""
    issues: List[str] = []
    kw = dict(title=row.get("conference_name") or "", start_date=row.get("start_date"),
              end_date=row.get("end_date"), city=row.get("city"), venue_name=row.get("venue_name"))
    res = check_description(text, prices=prices, strict_style=False, organiser=_own_names(row), **kw)
    if not res.ok:
        issues.append(f"{res.reason}" + (f" ({res.detail})" if res.detail else ""))
    t = _norm(text)
    if "\n" in (text or "").strip():
        issues.append("not one plain paragraph")
    ns, nw = len(_sentences(t)), len(re.findall(r"\S+", t))
    if not 2 <= ns <= 3:
        issues.append(f"{ns} sentences (want 2-3)")
    if not MIN_WORDS <= nw <= MAX_WORDS:
        issues.append(f"{nw} words (want {MIN_WORDS}-{MAX_WORDS})")
    issues += [i for i in style_issues(text, city=row.get("city"), venue_name=row.get("venue_name"), title=kw["title"])
               if i.startswith("logistics")]
    if not mentions_subject(text, kw["title"]):
        issues.append("does not mention the event's name or subject")
    if _PLACE_PHRASE_RX.search(text):
        issues.append("states where or when the event is held (venue / date wording)")
    places = foreign_places(text, kw["title"], _own_names(row))
    if places:
        issues.append("names a place that is not in the event title (venue / logistics): " + ", ".join(places[:3]))
    issues += contradictions(text, row)
    m_mk = _MARKETING_RX.search(text)
    if m_mk:
        issues.append(f"marketing / organisation wording ({m_mk.group(0).lower()})")
    try:
        from description_pages import edition_issues
        issues += edition_issues(text, row)
    except Exception:  # noqa: BLE001
        pass
    if source is not None:
        bad = ungrounded_terms(text, source, kw["title"])
        if bad:
            issues.append("names / numbers not in the page text: " + ", ".join(bad[:5]))
        fmt_row = row.get("event_format") or ("on_demand" if row.get("is_on_demand") else None)
        bad_s = [x for x in unsupported_sentences(text, source, kw["title"]) if not stored_format_statement(x, fmt_row, kw["title"])]
        if bad_s:
            issues.append("sentence not supported by the page text (use only facts the page states): "
                          + "; ".join(x[:80] for x in bad_s[:2]))
    return list(dict.fromkeys(issues))


def row_fails_check(row: dict, prices: Optional[Iterable[float]] = None) -> Optional[str]:
    """Reason code if the stored description fails the (strict) check, else None."""
    res = check_description(row.get("description"), title=row.get("conference_name") or "",
                            start_date=row.get("start_date"), end_date=row.get("end_date"),
                            city=row.get("city"), venue_name=row.get("venue_name"),
                            prices=prices, strict_style=True, organiser=_own_names(row))
    if not res.ok:
        return res.reason
    try:                        # a stored text naming ANOTHER edition's acronym+year token (EMUC26 on EMUC28)
        from description_pages import edition_issues
        if any("another edition" in i for i in edition_issues(row.get("description") or "", row)):
            return "wrong_edition"
    except Exception:  # noqa: BLE001
        pass
    return None


def copy_ratio(old: Optional[str], page_text: str) -> float:
    """Share of the old text's sentences that appear verbatim (normalised) on the page."""
    sents = [_norm(s).lower() for s in _sentences(_norm(old or "")) if len(_norm(s)) >= 20]
    if not sents:
        return 0.0
    p = _norm(page_text).lower()
    return sum(s.rstrip(".!? ") in p for s in sents) / len(sents)



# ---------------------------------------------------------------- sentence-level repair

_SCOPED_PREFIXES = ("unsupported claim", "sentence not supported", "states where or when", "names a venue",
                    "names a place", "marketing", "names / numbers not in the page text", "names another edition",
                    "names an edition number", "says face-to-face", "says online only")


def _sentence_scoped(issues: List[str]) -> bool:
    return bool(issues) and all(i.startswith(_SCOPED_PREFIXES) for i in issues)


def _sentence_flags(sent: str, row: dict, source: str, title: str, fmt: Optional[str]) -> bool:
    """True when this ONE sentence trips a sentence-scoped check on its own."""
    if _MARKETING_RX.search(sent) or _PLACE_PHRASE_RX.search(sent):
        return True
    if foreign_places(sent, title, _own_names(row)):
        return True
    m = _VENUE_WORD_RX.search(sent)
    if m and not _own_title_contains(m.group(0), title):
        return True
    if contradictions(sent, row):
        return True
    try:
        from description_pages import edition_issues
        if edition_issues(sent, row):
            return True
    except Exception:  # noqa: BLE001
        pass
    if ungrounded_terms(sent, source, title):
        return True
    return bool(unsupported_sentences(sent, source, title)) and not stored_format_statement(sent, fmt, title)


def _claim_sentence(claim: str, sents: List[str]) -> Optional[int]:
    """Index of the sentence a claim belongs to (best content-stem overlap; None when nothing overlaps)."""
    ck = _content_stems(claim)
    best, bi = 0, None
    for i, sn in enumerate(sents):
        n = len(ck & _content_stems(sn))
        if n > best:
            best, bi = n, i
    return bi


def trim_candidate(cand: str, issues: List[str], row: dict, source: str, fmt: Optional[str],
                   claims: Iterable[str] = ()) -> Optional[str]:
    """Drop whole sentences that carry the sentence-scoped issues; None when nothing can be dropped, an issue is
    not sentence-scoped, or fewer than 2 sentences / MIN_WORDS words remain. Never adds text."""
    if not _sentence_scoped(issues):
        return None
    title = row.get("conference_name") or ""
    sents = _sentences(_norm(cand))
    drop = {i for i, sn in enumerate(sents) if _sentence_flags(sn, row, source, title, fmt)}
    for cl in claims:
        j = _claim_sentence(cl, sents)
        if j is not None:
            drop.add(j)
    if not drop:
        return None
    keep = [sn for i, sn in enumerate(sents) if i not in drop]
    out = " ".join(keep)
    if len(keep) < 2 or len(re.findall(r"\S+", out)) < MIN_WORDS:
        return None
    return out


# ---------------------------------------------------------------- the one function

def get_event_page(row, *, source, browser=None):
    """Indirection so tests (and B1's module) plug in: description_pages.get_event_page."""
    from description_pages import get_event_page as _g
    return _g(row, source=source, browser=browser)


# Stored texts that must never stay (owner: junk is never kept). Template / truncated / thin / logistics-only
# texts are not harmful: they are kept when two rewrite attempts fail.
JUNK_REASONS = frozenset({"empty", "junk_markup", "wrong_edition", "fees_admin", "other_event"})


def _is_junk(reason: Optional[str]) -> bool:
    return reason in JUNK_REASONS


def process_row(row: dict, *, source: dict, client=None, browser=None, llm=None,
                prices: Optional[Iterable[float]] = None, page_getter: Optional[Callable] = None,
                llm2=None) -> RewriteResult:
    """Decide and (if needed) write one description. Never raises; never writes to the database."""
    t0 = time.time()
    try:
        res = _process(row, source, browser, llm, prices, page_getter or get_event_page, llm2)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_rewrite: row {row.get('id')} crashed: {e}")
        res = RewriteResult("left", None, f"left:crash:{e}"[:200])
    res.seconds = time.time() - t0
    return res


def _process(row, source, browser, llm, prices, page_getter, llm2=None) -> RewriteResult:
    old = row.get("description")
    old_reason = row_fails_check(row, prices)
    page = page_getter(row, source=source, browser=browser)
    if page.outcome in ("fetch_failed", "refused"):
        junk = bool(old) and (_is_junk(old_reason) or _is_junk_text(old or "", row))
        if junk:                # junk is never kept: a page we cannot read gives no replacement, so the text goes
            return RewriteResult("blank", None, "blank:junk_on_unreadable_page", page,
                                 checks={"old_is_junk": True, "page_outcome": page.outcome})
        if old_reason is None:
            return RewriteResult("unchanged_ok", None, f"already_ok:page_{page.outcome}", page)
        return RewriteResult("left", None, f"left:{page.outcome}", page, checks={"old_is_junk": False})
    if page.outcome == "no_usable_text":
        if old_reason is None and not (old and _is_junk_text(old, row)):
            return RewriteResult("unchanged_ok", None, "already_ok:no_usable_text", page)
        return RewriteResult("blank", None, f"blank:no_usable_text:{page.detail or ''}".rstrip(":"), page)
    text = (page.text or "")[:MAX_SOURCE_CHARS]
    ratio = copy_ratio(old, text) if old else 0.0
    junk_old = bool(old) and old_reason is None and (_is_junk_text(old, row) or _names_venue(old, row))
    if old_reason is None and ratio <= COPY_THRESHOLD and not junk_old:
        return RewriteResult("unchanged_ok", None, "already_ok", page, checks={"copy_ratio": round(ratio, 2)})
    why = old_reason or ("junk_text" if junk_old else "copied_from_page")
    if llm is None:
        llm = make_llm()
    out = RewriteResult("left", None, "", page, checks={"copy_ratio": round(ratio, 2)})
    fmt = row.get("event_format") or ("on_demand" if row.get("is_on_demand") else "not stated")
    prompt = _PROMPT.format(title=row.get("conference_name") or "", fmt=fmt, text=text)
    prev, issues, history = None, [], []
    # Attempts 1-2 on the text chain; attempt 3 (only when a second model is available) on the chain's SECOND
    # model with every issue from the earlier attempts fed back. All checks are identical on every attempt.
    for attempt in range(3):
        model_llm = llm
        if attempt == 2:
            if llm2 is None:
                sec = getattr(llm, "second", None)
                llm2 = sec() if callable(sec) else None
            if llm2 is None:
                break
            model_llm = llm2
        p = prompt if attempt == 0 else prompt + _RETRY.format(issues="; ".join(history), prev=prev)
        reply = model_llm(p)
        _count(out, reply)
        if reply.text is None:
            out.reason = "left:llm_failed"
            return out
        cand = _clean_output(reply.text)
        scoped_text = event_scoped_text(text, row.get('conference_name') or '')
        title_ = row.get('conference_name') or ''
        issues, cl_bad = (validate(cand, row, prices, source=text) if cand else ["empty answer"]), []
        out.checks["validator"] = list(issues)
        if not issues:
            cissues, creply = claim_check(cand, scoped_text, model_llm, title_, fmt)
            _count(out, creply)
            if cissues is None:
                out.reason = "left:llm_failed"
                return out
            out.checks["unsupported_claims"] = list(cissues)
            issues = cissues
            cl_bad = [i.split(":", 1)[1].strip() for i in cissues if i.startswith("unsupported claim:")]
        out.checks.setdefault("attempts", []).append({"attempt": attempt + 1, "text": cand, "issues": list(issues)})
        if issues and cand:
            trimmed = trim_candidate(cand, issues, row, text, fmt, cl_bad)
            if trimmed:                      # remove whole bad sentences; the remainder must pass EVERYTHING
                t_issues = validate(trimmed, row, prices, source=text)
                if not t_issues:
                    c2, r2 = claim_check(trimmed, scoped_text, model_llm, title_, fmt)
                    _count(out, r2)
                    t_issues = c2 if c2 is not None else ["claim check unreadable"]
                out.checks["attempts"][-1]["trimmed"] = {"text": trimmed, "issues": list(t_issues)}
                if not t_issues:
                    out.action, out.new_text, out.reason = "rewritten", trimmed, f"rewritten:trimmed:{why}"
                    return out
        if not issues:
            out.action, out.new_text, out.reason = "rewritten", cand, f"rewritten_from:{why}"
            if attempt == 2:
                out.checks["third_attempt_model"] = out.model
            return out
        history += [f"attempt {attempt + 1}: {i}" for i in issues]
        prev = cand
    out.checks["final_issues"] = list(issues)
    if issues and all(i in ("empty answer", "claim check unreadable") for i in issues):
        out.action, out.reason = "left", "left:llm_failed"          # the model's format failed, not the content
        return out
    if old and not _is_junk(old_reason) and not _is_junk_text(old, row):
        out.action, out.reason = "left", "kept:validation_failed"
    else:
        out.action, out.reason = "blank", "blank:junk_unfixable"
    return out


from description_quality import _MAINTENANCE_RX as _MAINTENANCE_RX_JUNK  # noqa: E402


def _is_junk_text(old: str, row: dict) -> bool:
    """A stored text that must never stay even when it passes the lenient check: fees / emails in the text."""
    t = old or ""
    from description_quality import _PRICE_RX
    if _PRICE_RX.search(t) or re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", t) or t.count("\t") >= 2:
        return True                                                         # fees / personal emails / pasted tables
    return bool(_MAINTENANCE_RX_JUNK.search(t))


def _names_venue(old: str, row: dict) -> bool:
    """A hotel / centre / campus name in the text: rewritten when the page is readable, never a reason to blank."""
    m = _VENUE_WORD_RX.search(old or "")
    return bool(m and not _own_title_contains(m.group(0), row.get("conference_name") or ""))


def _count(out: RewriteResult, reply) -> None:
    if reply is None:
        return
    out.calls += 1
    out.prompt_tokens += reply.prompt_tokens
    out.completion_tokens += reply.completion_tokens
    out.tokens = out.prompt_tokens + out.completion_tokens
    out.model = reply.model or out.model
