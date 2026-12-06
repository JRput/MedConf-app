"""Shared core of the description rewrite (TICKET_DESCRIPTIONS; round C, owner update 2026-12-06).

ONE entry point: `process_row(row, page=..., llm=...)` -> RewriteResult. Nothing here writes to the database.

Round C flow (binding):
  * assess(row, page_text)  - CODE ONLY: may the stored description stay? ('unchanged_ok' when it may; a good
    description is never rewritten.) Dates / venue / city are allowed in a description; fees, contact details, links,
    joining instructions, marketing, copied text, logistics-only text, text about the organiser are not.
  * ONE AI call per event. The reply is JSON: {"sentences": [{"text": "...", "support": "exact page words"}]}.
    The code checks every support line against the event's own text (normalised exact substring), checks that the
    sentence's names / numbers / key words are carried by the page, DROPS sentences that carry a fee, contact detail,
    link or joining / registration instruction, REMOVES marketing words in place, then runs the remainder through
    `description_quality.trim_for_publish` (postcodes, society sentences, fee sentences) and accepts it when it names the
    event in the first sentence, passes `describes_event` and the lenient validator and is not copied. NO sentence-count
    or length limit (owner update 3, 2026-12-06): one sentence is fine. Only when the remainder fails is there ONE re-ask.
    No separate fact-check call.
  * Honest failure codes (FAILURE_CODES): timeout / empty_answer / rate_limited / llm_error / rejected_by_check /
    fetch_failed / page_refused / no_usable_text.
  * When no replacement can be written the stored text is kept only if `trim_for_publish(old)` returns a text (written
    trimmed when it differs: fees, society sentences and postcodes come out, an otherwise good text is never blanked,
    RCGP 1949); otherwise it is blanked with reason `blank:old_not_description:<reason>`. Hard junk (wrong edition, text
    about another event, markup) that trimming cannot remove is blanked too. An unreadable page never blanks accurate
    text (no wrong blanks, e.g. ASCO 848).
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from description_quality import (
    BROKEN_REASONS, NULL_ON_NO_GOOD, check_description, _subject_tokens, _stem, _sentences, logistics_contradictions,
    describes_event, trim_for_publish, row_dates_apply,
    EVENT_NOUNS as _EVENT_NOUNS, INTRO_RX as _INTRO_RX, CONTINUATION_RX as _CONTINUATION_RX,
    FEE_SENTENCE_RX as _FEE_SENT_RX, _ORG_SUBJECT, _ORG_MISSION_RX,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- model settings (round C)
# nemotron-3.5-lightning answers in ~1 s with thinking OFF; without the flag it reasons until the token cap and
# returns '' (finish_reason=length) -> "empty answer" (foreman probe 2026-12-06). The flag is sent on EVERY call.
DESCRIPTION_CHAIN = ("nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning")
_NO_THINK = {"chat_template_kwargs": {"enable_thinking": False}}
LLM_TEMPERATURE = 0.1
LLM_MAX_TOKENS = 700
LLM_HARD_S = 45.0
_RATE_BACKOFF_S = (5.0, 15.0)
_FORBIDDEN_MODEL_RX = re.compile(r"mistral-large|[-/_]1t[-_/]|\b1t\b", re.I)     # the 1T model is never used by this job

FAILURE_CODES = ("timeout", "empty_answer", "rate_limited", "llm_error", "rejected_by_check",
                 "fetch_failed", "page_refused", "no_usable_text", "old_not_description")
# Owner update 3 (2026-12-06): when the writer cannot produce a text the stored one is kept only if `trim_for_publish`
# leaves a text that describes the event; otherwise the row is blanked with the reason `old_not_description:<reason>`
# (the result's `code` stays the writer's failure code so the retry rule is unchanged).
OLD_NOT_DESCRIPTION = "old_not_description"
_PAGE_CODE = {"fetch_failed": "fetch_failed", "refused": "page_refused", "no_usable_text": "no_usable_text"}

# Level 2 decisions (recorded 2026-12-06): a stored text counts as a near-verbatim copy when more than 70 % of its
# sentences appear verbatim on the page; a draft is "copied" at the same ratio or on a 20-word shared run (12 until trial C).
COPY_THRESHOLD = 0.70
COPY_RUN_WORDS = 20      # trial C: 12 flagged event names and attendee lists (no sentence copied whole)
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
    code: Optional[str] = None       # one of FAILURE_CODES when the row was not written as intended, else None

    def log_fields(self, row_id) -> Dict[str, Any]:
        p = self.page
        return {"id": row_id, "url": getattr(p, "url", None), "how": getattr(p, "how", None),
                "page_outcome": getattr(p, "outcome", None), "model": self.model, "tokens": self.tokens,
                "action": self.action, "reason": self.reason, "calls": self.calls, "code": self.code}


@dataclass
class LLMReply:
    text: Optional[str]
    model: Optional[str] = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    error: Optional[str] = None      # None | 'timeout' | 'empty_answer' | 'rate_limited' | 'llm_error'


# ---------------------------------------------------------------- LLM

def description_chain(chain: Optional[Iterable[str]] = None) -> Tuple[str, ...]:
    """The model chain of this job: explicit `chain`, else env DESCRIPTION_MODEL_CHAIN (comma list), else
    DESCRIPTION_CHAIN. The 1T model is never part of it."""
    if chain:
        raw = [m.strip() for m in chain if m and m.strip()]
    else:
        env = os.environ.get("DESCRIPTION_MODEL_CHAIN", "")
        raw = [m.strip() for m in env.split(",") if m.strip()] or list(DESCRIPTION_CHAIN)
    keep = [m for m in raw if not _FORBIDDEN_MODEL_RX.search(m)]
    if len(keep) != len(raw):
        logger.warning(f"description_rewrite: removed the 1T model from the chain: {sorted(set(raw) - set(keep))}")
    return tuple(keep) or DESCRIPTION_CHAIN


def _new_client():
    from openai import OpenAI
    from config import KIMI_API_KEY, KIMI_BASE_URL
    return OpenAI(api_key=KIMI_API_KEY, base_url=KIMI_BASE_URL, max_retries=0)


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _status(e: BaseException) -> Optional[int]:
    for attr in ("status_code", "http_status", "code"):
        v = getattr(e, attr, None)
        if isinstance(v, int) and 100 <= v < 600:
            return v
    resp = getattr(e, "response", None)
    v = getattr(resp, "status_code", None)
    if isinstance(v, int):
        return v
    m = re.search(r"\b(?:error code|status(?: code)?|http)[: ]+(\d{3})\b|\b(4\d\d|5\d\d)\b", str(e))
    return int(m.group(1) or m.group(2)) if m else None


def _is_timeout(e: BaseException) -> bool:
    return isinstance(e, TimeoutError) or "timeout" in type(e).__name__.lower() or "timed out" in str(e).lower()


def _run_hook(hook: Optional[Callable[[], None]], name: str) -> None:
    """Call an optional zero-argument hook; a failing hook is logged and never breaks the model call."""
    if hook is None:
        return
    try:
        hook()
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_rewrite: {name} hook failed: {type(e).__name__}: {str(e)[:100]}")


def make_llm(*, max_tokens: int = LLM_MAX_TOKENS, hard_s: float = LLM_HARD_S,
             chain: Optional[Iterable[str]] = None,
             before_request: Optional[Callable[[], None]] = None,
             on_rate_limited: Optional[Callable[[], None]] = None) -> Callable[[str], LLMReply]:
    """A thread-safe callable prompt -> LLMReply over DESCRIPTION_CHAIN (no shared mutable state except the OpenAI
    client). Every request carries enable_thinking=False and a low temperature; the flag is NEVER dropped.
    404 / 410 -> next model; timeout -> next model; empty content (incl. finish_reason 'length' with '') -> next
    model; 429 -> back off 5 s then 15 s on the same model, then next model; any other error -> next model.
    The reply names the model that answered, its token usage and, on failure, the error code of the last failure.
    `before_request()` runs immediately before EVERY HTTP attempt (first try, each 429 retry, each next model) so a
    shared rate limiter sees the real request count; `on_rate_limited()` runs on EVERY 429, before the back-off.
    Both are optional (None = no-op), called on the calling thread, and must themselves be thread-safe."""
    from vision import call_with_hard_timeout
    models = description_chain(chain)
    client = _new_client()

    def call(prompt: str) -> LLMReply:
        msgs = [{"role": "user", "content": prompt}]
        pt = ct = 0
        err: Optional[str] = None
        for model in models:
            tries_429 = 0
            while True:
                try:
                    _run_hook(before_request, "before_request")
                    resp = call_with_hard_timeout(
                        lambda m=model: client.chat.completions.create(
                            model=m, messages=msgs, temperature=LLM_TEMPERATURE, max_tokens=max_tokens,
                            extra_body=_NO_THINK, timeout=max(5.0, hard_s - 5.0)), hard_s)
                except Exception as e:  # noqa: BLE001
                    st = _status(e)
                    if _is_timeout(e):
                        err = "timeout"
                        logger.warning(f"description_rewrite: {model} timed out")
                    elif st in (404, 410):
                        logger.warning(f"description_rewrite: model {model} is gone ({st}); next model")
                        err = err or "llm_error"
                    elif st == 429:
                        _run_hook(on_rate_limited, "on_rate_limited")
                        if tries_429 < len(_RATE_BACKOFF_S):
                            _sleep(_RATE_BACKOFF_S[tries_429])
                            tries_429 += 1
                            continue
                        err = "rate_limited"
                        logger.warning(f"description_rewrite: {model} rate limited")
                    else:
                        err = "llm_error"
                        logger.warning(f"description_rewrite: {model} failed: {type(e).__name__}: {str(e)[:120]}")
                    break
                u = getattr(resp, "usage", None)
                pt += int(getattr(u, "prompt_tokens", 0) or 0)
                ct += int(getattr(u, "completion_tokens", 0) or 0)
                try:
                    text = (resp.choices[0].message.content or "").strip()
                except Exception:  # noqa: BLE001
                    text = ""
                if text:
                    return LLMReply(text, getattr(resp, "model", None) or model, pt, ct)
                err = "empty_answer"
                logger.warning(f"description_rewrite: {model} returned an empty answer")
                break
        return LLMReply(None, None, pt, ct, error=err or "llm_error")

    return call


def no_good_action(reason: Optional[str], strict_blank: bool = False) -> str:
    """'null' or 'keep' for a failing row when no good rewrite could be produced (foreman decision 2026-12-05).
    Only the harmful reasons (description_quality.NULL_ON_NO_GOOD) blank the stored text; `too_thin` and
    `contains_logistics` keep it (coded). strict_blank restores "NULL on any failure"."""
    return "null" if strict_blank or reason in NULL_ON_NO_GOOD else "keep"



# ---------------------------------------------------------------- marketing wording (round C: removed, not rejected)

# Level 2 (recorded 2026-12-06): the marketing list. Single words are REMOVED in place (strip_marketing); mission /
# invitation sentences are dropped; neither rejects a draft.
_STRIP_WORDS = (r"world[- ]class|world[- ]leading|world[- ]renowned|world[- ]famous|cutting[- ]edge|leading[- ]edge|"
                r"state[- ]of[- ]the[- ]art|best[- ]in[- ]class|largest|biggest|premier|foremost|unmissable|"
                r"must[- ]attend|must[- ]see|renowned|prestigious|acclaimed|unrivall?ed|unparalleled|unique|exciting|"
                r"amazing|fantastic|incredible|exceptional|outstanding|top[- ]tier")
# "leading" is removed only as a modifier before a noun, never as the verb ("leading to better outcomes").
_LEADING_VERB_FOLLOW = (r"to|by|up|in|the|a|an|this|that|these|those|its|their|our|your|and|or|from|on|with|at|into|"
                        r"through|towards?|off|out|across|over|for|of|as|is|are|was|were|cause|causes")
_LEADING_MOD = r"leading(?=\s+(?!(?:" + _LEADING_VERB_FOLLOW + r")\b)[a-z])"
_STRIP_ADJ_RX = re.compile(
    r"(?i)(?<![\w-])(?:" + _STRIP_WORDS + r"|" + _LEADING_MOD + r"|most\s+comprehensive)(?![\w-])")
_POSSESSIVE_SUP_RX = re.compile(
    r"(?i)(?<![\w-])(?:(?:the|a|an)\s+)?(?:world|europe|european|asia|africa|uk|britain|america|australia|india|canada|"
    r"[a-z]+)['’]s\s+(?:leading|largest|biggest|premier|foremost|most\s+[a-z]+|top)\s+")
_MKT_SENTENCE_RX = re.compile(
    r"(?i)\b(?:our mission|policy advocacy|advocacy|scholarly programs?|redefin\w+|what(?:'s| is) possible|join us|"
    r"don'?t miss|do not miss|we invite you|we look forward|promises? (?:to|an|a)\b|the place to be)")
# Detection regex (stored-text assess(), the validate shim): any strip word / mission phrase.
_MARKETING_RX = re.compile(_STRIP_ADJ_RX.pattern + "|" + _MKT_SENTENCE_RX.pattern.replace("(?i)", ""))
_ADJ_LIST_RX = re.compile(r"(?i)(?:" + _STRIP_ADJ_RX.pattern.replace("(?i)", "") + r")\s*(?:,|and)\s*(?=" +
                          _STRIP_ADJ_RX.pattern.replace("(?i)", "") + r")")


def _fix_articles(t: str) -> str:
    def repl(m):
        art, word = m.group(1), m.group(2)
        vowel = word[:1].lower() in "aeiou" and not re.match(r"(?i)(?:uni|use|eur|one)", word)
        new = ("an" if vowel else "a")
        if art[0].isupper():
            new = new.capitalize()
        return f"{new} {word}"
    return re.sub(r"\b([Aa]n?)\s+([A-Za-z][\w'’-]*)", repl, t)


def strip_marketing(sentence: str) -> str:
    """Remove marketing words from a sentence in place and tidy articles, commas and spaces:
    "the world's largest annual congress" -> "an annual congress"; "Europe's leading event" -> "an event";
    "a prestigious and renowned meeting" -> "a meeting"; "leading experts" -> "experts"."""
    t = sentence or ""
    start_cap = bool(re.match(r"\s*[A-Z]", t))
    t = _POSSESSIVE_SUP_RX.sub("a ", t)
    for _ in range(3):
        t2 = _ADJ_LIST_RX.sub("", t)
        if t2 == t:
            break
        t = t2
    t = _STRIP_ADJ_RX.sub("", t)
    t = re.sub(r"\s{2,}", " ", t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r"([,;])\s*([,;])", r"\1", t)
    t = re.sub(r"(?i)\b(the|a|an)\s+(?:the|a|an)\b", r"\1", t)
    t = re.sub(r"\(\s*\)", "", t)
    t = _fix_articles(t).strip(" ,;")
    t = re.sub(r"^(?:and|or|,)\s+", "", t)
    if start_cap and t and t[0].islower():
        t = t[0].upper() + t[1:]
    return re.sub(r"\s{2,}", " ", t).strip()


# Lines that describe the ORGANISATION, not the event: never a source for a claim.
_ORG_LINE_RX = re.compile(
    r"(?i)\b(?:our mission|our members|our vision|our values|was (?:founded|established)|founded in|established in|"
    r"(?:the|a) (?:society|association|college|faculty|academy|federation) (?:is|was|has|represents|exists)|"
    r"we are (?:a|the)|policy advocacy|advocacy|premier|world[- ]class|scholarly programs?|with over [\d,]+ members|"
    r"members? (?:worldwide|across))\b")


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
    w = _us_spelling(w)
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


# ---------------------------------------------------------------- content-word support (round C review H3)
# Level 2 decision (2026-12-06): EVERY content word of a kept sentence (letters only, >= 4 letters, after the
# stop-word / framing lists below) must occur, stem-matched, in the event's own cleaned page text. The exemptions
# are words that carry no claim about the event: function words, generic event nouns, the paraphrase verbs the owner
# named, the event title's own words, month / weekday names and the row's own city / venue words.
_FUNCTION_WORDS = set("""about above across after again against along alongside amongst beside besides beyond throughout toward towards also although among another around because been before
being below between both could does doing done during each either even ever every from further have having here however
into just like make made many might more most much must neither never next only onto other others over rather same
shall should since some such than that their theirs them then there therefore these they this those though through
thus together under until upon very well were what when where whether which while whom whose with within without
would your yours yourself itself themselves still also able often usually typically""".split())
_EVENT_WORDS = set("""event events course courses conference conferences congress congresses programme programmes program programs
meeting meetings session sessions day days week weeks delegate delegates attendee attendees participant participants
symposium workshop workshops webinar webinars forum study annual edition""".split())
_PARAPHRASE_VERBS = set("""cover covers covered covering include includes included including offer offers offered offering
bring brings brought bringing explore explores explored exploring focus focuses focused focusing feature features
featured featuring provide provides provided providing give gives gave giving look looks looking examine examines
examined examining address addresses addressed addressing discuss discusses discussed discussing teach teaches teaching
taught learn learns learning learned help helps helping enable enables allow allows involve involves involving combine
combines combining introduce introduces highlight highlights consider considers join joins attend attends take takes
taking part place held hold holds host hosted hosts run runs aim aims aimed design designed intended suitable relevant
topic topics theme themes range variety key main practical care talk talks presentation presentations lecture lectures
discussion discussions open opens built based explain explains explained explaining show shows showed demonstrate
demonstrates describe describes describing outline outlines receive receives received wish wishes want wants need needs
role roles approach principles aspects areas overview introduction importance
""".split())
_SKIP_WORDS = _FUNCTION_WORDS | _EVENT_WORDS | _PARAPHRASE_VERBS | _GENERIC | _MONTHS | set(
    "monday tuesday wednesday thursday friday saturday sunday".split())
# FV-C1 N2 (2026-12-06): the stem is the FULL suffix-stripped word, never a 5-letter prefix (that made neurosurgery ~
# neurology, radiotherapy ~ radiology, immunotherapy ~ immunology, cardiothoracic ~ cardiology, transplantation ~
# transfusion, haematoma ~ haematology). Longest suffix first, at most two strips, >= 4 letters must remain.
_STRIP_SUFFIXES = ("isations", "isation", "izations", "ization", "itions", "ition", "ising", "izing", "ised", "ized",
                   "ises", "ise", "ize", "ational", "ations", "ation", "ically", "ical", "ments", "ment", "ness", "ally", "ings", "ing",
                   "ions", "ion", "ities", "ity", "eries", "ery", "ories", "ory", "icians", "ician", "ians", "ian",
                   "ists", "ist", "eons", "eon", "eutics", "eutic", "ics", "ic", "als", "al", "ership", "ships", "ship", "ively",
                   "ive", "ers", "er", "ices", "ice", "ies", "ied", "ly", "ed", "es", "s")
# The second strip (regional -> region -> reg) takes derivational endings only, never a plural / tense ending twice.
_DERIVATIONAL = tuple(x for x in _STRIP_SUFFIXES if x not in ("ies", "ied", "es", "s", "ed", "ly", "als", "ings", "ing", "ics"))
# Same-discipline adjectives that do not share the noun's stem (cardiac / cardiology, ophthalmic / ophthalmology).
_STEM_ALIASES = {"cardiac": "cardiolog", "ophthalmic": "ophthalmolog", "endocrine": "endocrinolog"}


_OUR_KEEP = {"contour", "contours", "detour", "detours", "devour", "devours", "tournament", "tournaments"}


def _us_spelling(w: str) -> str:
    """British -> American spelling, applied to BOTH sides of every word comparison (so any consistent map is enough):
    ae / oe -> e, -our -> -or (tumour, colour, behaviour, favourable), -tre / -bre -> -ter / -ber (centre, litre, fibre),
    -gramme -> -gram, -logue -> -log, -ence -> -ense (defence, licence), -yse -> -yze, ageing -> aging."""
    w = w.replace("ae", "e").replace("oe", "e")
    if w in _OUR_KEEP:
        return w
    w = re.sub(r"(?<=[a-z]{2})our(?=(?:s|ed|er|ers|ing|ings|able|ably|ite|ful|less|y|ist|ists)?$)", "or", w)
    w = re.sub(r"(?<=[a-z]{2})([tb])re(s?)$", r"\1er\2", w)
    w = re.sub(r"(?<=[a-z]{2})([tb])red$", r"\1ered", w)
    w = re.sub(r"gramme(s?)$", r"gram\1", w)
    w = re.sub(r"(?<=log)ue(s?)$", r"\1", w)
    w = re.sub(r"^(def|lic|off|pret)ence", r"\1ense", w)
    w = re.sub(r"(?<=[a-z]{2})ys(e|ed|es)$", lambda m: "yz" + m.group(1), w)
    w = re.sub(r"(?<=[a-z]{2})ysing$", "yzing", w)
    w = re.sub(r"^ageing$", "aging", w)
    return w


# -ate verbs and their -ation nouns share the root ("simulated" / "simulation" -> "simul"): the root is what remains after
# the verb ending, 4+ letters of it (so "created" / "creation" fall through to the ordinary suffix rules and still agree).
_ATE_ROOT_RX = re.compile(r"^([a-z]{4,}?)at(?:e|es|ed|ing|or|ors|ive|ively)$")


def _wstem(w: str) -> str:
    """The comparison stem of a word: inflections and same-root forms agree (emergency ~ emergencies, offers ~
    offered, surgeon ~ surgery ~ surgical, paediatric ~ paediatrics, anaesthetist ~ anaesthesia, neurologist ~
    neurology), different disciplines never do (neurosurgery != neurology, radiotherapy != radiology,
    transplantation != transfusion). British / American spellings collapse (ae, oe -> e)."""
    w = (w or "").lower().strip("'’-")
    if w.endswith(("'s", "’s")):
        w = w[:-2]
    w = _us_spelling(w)
    w = re.sub(r"icin(?:e|es|al)$", "ic", w)            # medicine / medicines / medicinal ~ medical
    if w in _STEM_ALIASES:
        return _STEM_ALIASES[w]
    m = _ATE_ROOT_RX.match(w)
    if m:
        return m.group(1)
    for rnd in range(2):
        for suf in _STRIP_SUFFIXES if rnd == 0 else _DERIVATIONAL:
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                w = w[:-len(suf)]
                break
        else:
            break
    if len(w.rstrip("eyio")) >= 4:
        w = w.rstrip("eyio")
    if w.startswith("anesth"):
        w = "anesth"           # anaesthesia / anaesthetist / anaesthetic: one discipline
    return w


_SKIP_STEMS = {_wstem(w) for w in _SKIP_WORDS}


def _page_stems(page: str) -> set:
    return {_wstem(w) for w in re.findall(r"[a-z]+", (page or "").lower().replace("’", "'")) if len(w) >= 3}


# Framing words a paraphrase may add without the page stating them (trial C, 2026-12-06: "a major event", "from 130
# countries worldwide" were dropped). Adjectives / adverbs only — never a topic, audience, specialty or partner.
_FILLER_WORDS = frozenset("""major main wide broad worldwide global globally international national regional local
annual yearly key core important essential current latest recent new updated practical interactive dedicated
various varied diverse range wide-ranging comprehensive overall general specific particular relevant many several
numerous multiple large small brief short full together across including leading premier""".split())


def unsupported_content_words(sentence: str, page: str, title: str = "", extra: Iterable[str] = ()) -> List[str]:
    """Content words of `sentence` (>= 4 letters, not function / generic-event / paraphrase-verb words, not the event
    title's own words, month names or `extra` words such as the row's city and venue) that do NOT occur (stem match)
    in the page text: invented lower-case claims ("sponsored by industry partners", "paediatric sedation")."""
    own = {_wstem(w) for src in (title, " ".join(str(x) for x in extra if x)) for w in re.findall(r"[a-z]+", (src or "").lower())}
    have = _page_stems(page)
    out: List[str] = []
    for w in re.findall(r"[a-z]+(?:['’][a-z]+)?", (sentence or "").lower()):
        base = w.split("'")[0].split("’")[0]
        if len(base) < 4 or base in _SKIP_WORDS:
            continue
        st = _wstem(w)
        if st in _SKIP_STEMS or st in own or st in have:
            continue
        if base not in out:
            out.append(base)
    return out


def _row_words(row: dict) -> List[str]:
    """Words of the row's own city / venue / country / society: a description may name them (owner rule)."""
    return [str(row.get(k)) for k in ("city", "venue_name", "country", "region", "_society") if row.get(k)]


def _own_names(row: dict) -> list:
    """The row's own society code, when the caller attached it as row['_society'] (in memory only)."""
    soc = row.get("_society")
    return [soc] if soc else []


def foreign_places(text: str, title: str, own: Iterable[str] = ()) -> List[str]:
    """Place names (UK + world gazetteer, location.py) stated in `text` that are neither in the event title nor
    inside an organiser's name nor the row's own organiser. Kept for callers; round C no longer rejects a draft
    for naming a place (dates / city / venue are allowed)."""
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


# ---------------------------------------------------------------- support evidence (kept ideas from the claim check)

def event_scoped_text(page: str, title: str) -> str:
    """The part of the page text that is about THE EVENT: from the first line that names it (>= half of the
    title's significant words, or its acronym) onward, with organisation-mission lines removed. Kept for callers;
    the round C support check uses `_page_units` (mission lines removed, no start cut)."""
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


# ---------------------------------------------------------------- deterministic contradictions

_FACE_RX = re.compile(r"(?i)\bface[- ]to[- ]face\b|\bin[- ]person\b|\bhybrid\b|\bon[- ]site\b|\bonsite\b")
_ONLINE_ONLY_RX = re.compile(r"(?i)\bonline[- ]only\b|\b(?:entirely|fully|purely|wholly) (?:online|virtual)\b|"
                             r"\bvirtual[- ]only\b|\bonly (?:available )?online\b")
_VENUE_WORD_RX = re.compile(
    r"\b(?:[A-Z][\w'’&-]*\s+){0,3}(?:Hotel|Inn|Centre|Center|Hall|Campus|Building|Room|Suite|Auditorium|Theatre|"
    r"Theater|Arena|Pavilion|Lodge|Resort|Stadium)\b|"
    r"\b(?:[A-Z][\w'’&-]*\s+){1,3}(?i:church|chapel|cathedral|abbey|museum|library|gallery)\b")


def format_contradictions(text: str, row: dict) -> List[str]:
    """Statements that contradict the stored FORMAT (4040: 'hybrid with face-to-face sessions' for a recording)."""
    out: List[str] = []
    fmt = (row.get("event_format") or "").lower().replace("-", "_")
    online = bool(row.get("is_on_demand")) or fmt in ("online", "virtual", "on_demand")
    if online and _FACE_RX.search(text):
        out.append("says face-to-face / in-person / hybrid, but the stored event is online / on demand")
    if fmt in ("in_person", "inperson") and _ONLINE_ONLY_RX.search(text):
        out.append("says online only, but the stored event is in person")
    return out


def logistics_conflicts(text: str, row: dict) -> List[str]:
    """FV-C1 N1 / FV-F: dates / places stated in `text` that CONTRADICT the row. A field that is not stored cannot be
    contradicted (dates), but PLACES FAIL CLOSED (owner, 2026-12-06): any known city / country / region the text names that is
    not the stored city / region / country or part of the title / venue conflicts, for every row (a row with no stored place
    owns no place; a local-centres course or a multi-city course has no stored city, so any place it names conflicts too). A
    course whose dates come from its sessions (schedule_type 'sessions' / 'local_centres') or an on-demand recording
    (start_date = access deadline) may state any session / access date: dates are not checked there. When the place gazetteer
    cannot be loaded every sentence with a Capitalised word outside the title / stored fields conflicts ('place check
    unavailable')."""
    dated = row_dates_apply(row)
    bad = logistics_contradictions(
        text, start_date=row.get("start_date") if dated else None, end_date=row.get("end_date") if dated else None,
        city=row.get("city"), venue_name=row.get("venue_name"),
        region=row.get("region"), country=row.get("country"),
        title=row.get("conference_name") or "", event_format=row.get("event_format"),
        is_on_demand=bool(row.get("is_on_demand")))
    return list(dict.fromkeys(bad))


def contradictions(text: str, row: dict) -> List[str]:
    """Format contradictions plus venue-like names (legacy helper; round C no longer rejects a venue mention)."""
    out = format_contradictions(text, row)
    m = _VENUE_WORD_RX.search(text)
    if m and not _own_title_contains(m.group(0), row.get("conference_name") or ""):
        out.append("names a venue / hotel / centre: " + m.group(0).strip()[:40])
    return out


def _own_title_contains(phrase: str, title: str) -> bool:
    return _norm(phrase).lower() in _norm(title).lower()


def _edition_issues(text: str, row: dict, page_text: Optional[str] = None) -> List[str]:
    try:
        from description_pages import edition_issues
        return list(edition_issues(text, row, page_text))
    except Exception:  # noqa: BLE001
        return []


def validate(text: str, row: dict, prices: Optional[Iterable[float]] = None,
             source: Optional[str] = None) -> List[str]:
    """Issues (empty = valid) for a finished description: the LENIENT quality check (dates / venue / city are
    allowed, round C) + one plain paragraph + the event is named + no other edition + no format contradiction +
    no marketing words + (with `source`) names / numbers carried by the page. No sentence-count or length rule (owner
    update 3: one sentence is fine); the positive check `describes_event` is applied by the draft judge."""
    issues: List[str] = []
    title = row.get("conference_name") or ""
    res = check_description(text, prices=prices, strict_style=False, organiser=_own_names(row), title=title,
                            start_date=row.get("start_date"), end_date=row.get("end_date"),
                            city=row.get("city"), venue_name=row.get("venue_name"), min_words=1)
    if not res.ok:
        issues.append(f"{res.reason}" + (f" ({res.detail})" if res.detail else ""))
    if "\n" in (text or "").strip():
        issues.append("not one plain paragraph")
    if not mentions_subject(text, title):
        issues.append("does not mention the event's name or subject")
    issues += format_contradictions(text, row)
    issues += logistics_conflicts(text, row)
    m_mk = _MARKETING_RX.search(text)
    if m_mk:
        issues.append(f"marketing / organisation wording ({m_mk.group(0).lower()})")
    issues += _edition_issues(text, row, source)
    if source is not None:
        bad = ungrounded_terms(text, source, title)
        if bad:
            issues.append("names / numbers not in the page text: " + ", ".join(bad[:5]))
    return list(dict.fromkeys(issues))


def row_fails_check(row: dict, prices: Optional[Iterable[float]] = None) -> Optional[str]:
    """Reason code if the stored description fails the (strict) check, else None."""
    res = check_description(row.get("description"), title=row.get("conference_name") or "",
                            start_date=row.get("start_date"), end_date=row.get("end_date"),
                            city=row.get("city"), venue_name=row.get("venue_name"),
                            prices=prices, strict_style=True, organiser=_own_names(row))
    if not res.ok:
        return res.reason
    if any("another edition" in i for i in _edition_issues(row.get("description") or "", row)):
        return "wrong_edition"      # a stored text naming ANOTHER edition's acronym+year token (EMUC26 on EMUC28)
    return None


def _words_norm(t: str) -> List[str]:
    return re.findall(r"[a-z0-9']+", _norm(t).lower())


def copy_ratio(old: Optional[str], page_text: str) -> float:
    """Share of the old text's sentences that appear verbatim (normalised) on the page."""
    sents = [_norm(s).lower() for s in _sentences(_norm(old or "")) if len(_norm(s)) >= 20]
    if not sents:
        return 0.0
    p = _norm(page_text).lower()
    return sum(s.rstrip(".!? ") in p for s in sents) / len(sents)


def shared_run(text: str, page_text: str, n: int = COPY_RUN_WORDS) -> bool:
    """True when `text` shares a run of >= n consecutive words with the page."""
    pw = _words_norm(page_text)
    if len(pw) < n:
        return False
    grams = {tuple(pw[i:i + n]) for i in range(len(pw) - n + 1)}
    tw = _words_norm(text)
    return any(tuple(tw[i:i + n]) in grams for i in range(len(tw) - n + 1))


def is_copied(text: str, page_text: str) -> bool:
    return copy_ratio(text, page_text) > COPY_THRESHOLD or shared_run(text, page_text)



# ---------------------------------------------------------------- stored-text junk and assess() (code only, no AI)

from description_quality import _MAINTENANCE_RX as _MAINTENANCE_RX_JUNK  # noqa: E402
from description_quality import _PRICE_RX, _EMAIL_RX, _URL_RX, _REGISTER_RX, _JOINING_RX  # noqa: E402

_JUNK_CHECK_REASONS = ("junk_markup", "fees_admin", "other_event", "wrong_edition")


def _is_junk_text(old: str, row: dict) -> bool:
    """A stored text that must never stay even when it passes the lenient check: fees / emails in the text."""
    t = old or ""
    if _PRICE_RX.search(t) or re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", t) or t.count("\t") >= 2:
        return True                                                         # fees / personal emails / pasted tables
    return bool(_MAINTENANCE_RX_JUNK.search(t))


def junk_kind(text: Optional[str], row: dict) -> Optional[str]:
    """Why `text` is hard junk (None when it is not). Hard junk = cookie / consent text, joining instructions,
    menu-heading lists, JSON / HTML / code, site notices, boilerplate, fee / admin content, fees or e-mails in the
    text, text about another event, a wrong edition's year. NOT hard junk: marketing, thin / template / truncated
    text, copied text, an edition TOKEN (#ASCO25: ASCO 848 is accurate text that must never be blanked), a venue
    or date mention."""
    t = text or ""
    if not t.strip():
        return None
    if _is_junk_text(t, row):
        return "fees_or_contact"
    res = check_description(t, title=row.get("conference_name") or "", start_date=row.get("start_date"),
                            end_date=row.get("end_date"), city=row.get("city"), venue_name=row.get("venue_name"),
                            strict_style=False, organiser=_own_names(row))
    if res.reason in _JUNK_CHECK_REASONS:
        return res.reason
    return None


def is_hard_junk(text: Optional[str], row: dict) -> bool:
    """Junk that is blanked even when no replacement can be written."""
    return junk_kind(text, row) is not None


_EVENT_NOUN_RX = re.compile(r"(?i)\b(?:" + _EVENT_NOUNS + r")\b")      # _EVENT_NOUNS / _INTRO_RX / _CONTINUATION_RX / _ORG_* : description_quality
_LOGISTICS_SENT_RX = re.compile(
    r"(?i)\bmobile app\b|\bdesktop planner\b|\bvisa\b|\binvitation letter\b|\b(?:claim(?:ing)?|earn(?:ing)?|print(?:ing)?|download(?:ing)?|obtain(?:ing)?)\b"
    r".{0,40}\b(?:CME|CPD|MOC|certificate|credits?)\b|\bcertificate of attendance\b|"
    r"\b(?:how|where) to (?:register|join|access|log ?in|find)\b|\blog ?in (?:details|to)\b|"
    r"\baccess (?:the|your|our) (?:app|platform|portal|recordings?|materials)\b|\bshuttle\b|\blogging into\b|\baccess the certificate\b|\bbadge (?:collection|pick[- ]?up)\b|"
    r"\bcheck[- ]in (?:desk|time|opens)\b|\bdress code\b|\bwi-?fi\b")


def _names_event(sentence: str, title: str) -> bool:
    """The sentence carries >= half of the title's significant words, or one of its acronyms."""
    words = [_stem(w) for w in _significant_title_words(title)]
    acr = [a.lower() for a in _acronyms(title)]
    low = sentence.lower()
    if any(a in low for a in acr):
        return True
    if not words:
        return False
    stems = {_stem(w) for w in re.findall(r"[a-z][a-z'’]+", low)}
    return sum(w in stems for w in words) >= max(1, (len(words) + 1) // 2)


def _not_about_event(old: str, title: str) -> bool:
    sents = _sentences(_norm(old))
    if not sents:
        return False
    first = sents[0]
    if _CONTINUATION_RX.match(first) and not _names_event(first, title):
        return True                       # ESMO 3446 / 3016: opens mid-programme, never introduces the event
    return not mentions_subject(old, title) and not _INTRO_RX.search(first)


def _about_organisation(old: str) -> bool:
    sents = _sentences(_norm(old))
    if not sents:
        return False
    first = sents[0]
    return bool(_ORG_MISSION_RX.search(first)) and not _EVENT_NOUN_RX.search(first)   # ESR 3008, ASN 3149


def _logistics_text(old: str) -> bool:
    sents = _sentences(_norm(old))
    if not sents:
        return False
    hits = [bool(_LOGISTICS_SENT_RX.search(s)) for s in sents]
    return hits[0] or sum(hits) * 2 >= len(sents)                                    # DDW 3031


def _marketing_text(old: str) -> bool:
    return len({m.group(0).lower() for m in _MARKETING_RX.finditer(old)}) >= 2        # ASCO 848


def assess(row: dict, page_text: Optional[str], prices: Optional[Iterable[float]] = None) -> Optional[str]:
    """CODE ONLY, no AI. None = the stored description may stay; otherwise a short reason it must be (re)written.
    Dates, months, years, city and venue in a description are NOT reasons (round C). A stored text must pass the positive
    check `describes_event` and have nothing for `trim_for_publish` to remove (owner update 3)."""
    old = (row.get("description") or "")
    if not old.strip():
        return "missing"
    failing = row_fails_check(row, prices)
    if failing:
        return failing
    kind = junk_kind(old, row)
    if kind:
        return f"junk:{kind}"
    if page_text and copy_ratio(old, page_text) > COPY_THRESHOLD:
        return "copied_from_page"
    title = row.get("conference_name") or ""
    if _not_about_event(old, title):
        return "not_about_event"
    if _about_organisation(old):
        return "about_organisation"
    if _logistics_text(old):
        return "logistics_text"
    if _marketing_text(old):
        return "marketing_text"
    if len(re.findall(r"\S+", old)) < 20:
        return "too_thin"
    positive = describes_event(old, row)
    if not positive.ok:
        return f"not_description:{positive.reason}"           # owner update 3: a stored text must POSITIVELY describe the event
    trimmed = trim_for_publish(old, row, prices)
    if trimmed.text is not None and _norm(trimmed.text) != _norm(old):
        return "trim:" + ",".join(trimmed.removed)             # postcodes / society / conflicting sentences are rewritten out
    return None


# ---------------------------------------------------------------- the one AI call: prompt and reply handling

_EXAMPLES = '''STYLE EXAMPLES (invented events - style only, never reuse their facts):

Example 1
PAGE TEXT: The Northern Renal Study Day is a one-day programme for nephrology trainees and specialist nurses. Sessions cover dialysis access, transplant follow-up and managing acute kidney injury on the ward, with case discussions led by consultants.
REPLY: {"sentences": [{"text": "The Northern Renal Study Day gives nephrology trainees and specialist nurses a focused day of teaching on kidney care.", "support": "a one-day programme for nephrology trainees and specialist nurses"}, {"text": "Talks look at dialysis access, transplant follow-up and acute kidney injury on the ward, with consultant-led case discussions.", "support": "Sessions cover dialysis access, transplant follow-up and managing acute kidney injury on the ward"}]}

Example 2
PAGE TEXT: Harbour Dermatology Congress is the annual meeting for dermatologists and trainees in the south-west. The programme includes psoriasis biologics, skin cancer surveillance and a trainee poster session. Held in Plymouth in October.
REPLY: {"sentences": [{"text": "The Harbour Dermatology Congress is an annual meeting for dermatologists and trainees in the south-west, held in Plymouth in October.", "support": "the annual meeting for dermatologists and trainees in the south-west"}, {"text": "Its programme covers psoriasis biologics and skin cancer surveillance, and includes a trainee poster session.", "support": "psoriasis biologics, skin cancer surveillance and a trainee poster session"}]}

Example 3
PAGE TEXT: Practical Sepsis Recognition is a live webinar for junior doctors and nurses on wards. It teaches early warning scores, the first hour of treatment and how to escalate concerns.
REPLY: {"sentences": [{"text": "Practical Sepsis Recognition is a live webinar that helps junior doctors and ward nurses recognise sepsis early.", "support": "a live webinar for junior doctors and nurses on wards"}, {"text": "It explains early warning scores, what to do in the first hour of treatment and how to escalate concerns.", "support": "early warning scores, the first hour of treatment and how to escalate concerns"}]}

Example 4
PAGE TEXT: The Basic Ultrasound Skills Course is a hands-on course for emergency physicians. Delegates scan in small groups on live models, covering abdominal, cardiac and vascular views, with feedback from experienced faculty.
REPLY: {"sentences": [{"text": "The Basic Ultrasound Skills Course is a practical course in which emergency physicians learn to scan.", "support": "a hands-on course for emergency physicians"}, {"text": "Small groups practise abdominal, cardiac and vascular views on live models and receive feedback from experienced faculty.", "support": "scan in small groups on live models, covering abdominal, cardiac and vascular views"}]}
'''

_PROMPT_HEAD = '''You write the short description shown for a medical conference, course or CPD event.

Write one to three short sentences (brief, about 25 to 70 words in total) in UK English, in your own words, describing the EVENT: what it is, who it is for and what it covers. Use ONLY facts the PAGE TEXT below states.
Rules:
- Name the event (or its acronym) in the first sentence. Paraphrase; never copy sentences from the page.
- Describe the event, not the organising society: no sentences about who the organisation is, its history, members or mission.
- No postcodes or street addresses.
- You may mention the city, venue or month when the page states them.
- Never mention fees, prices, discounts, e-mail addresses, phone numbers, web links, registration, booking or how to join.
- No marketing words (leading, largest, world-class, cutting-edge, unmissable, renowned, ...). No "Who it is for" or "Why go" sections, no bullet points.
- Write in your own words (do not copy the page's sentences), but every topic, audience, partner, format and detail you name must be stated on the PAGE TEXT. Do not add anything the page does not state, even a plausible extra session or sponsor.
- Do not say whether it is online, in-person or hybrid unless STORED FORMAT below says so.
- For EACH sentence give "support": words copied EXACTLY, character for character, from the PAGE TEXT (at least 4 words in a row) that state the facts of that sentence. Do not write a sentence you cannot support from the page.

Reply with JSON only, no other text, in this shape:
{"sentences": [{"text": "...", "support": "exact words copied from the page text"}]}

'''


def build_prompt(row: dict, page_text: str) -> str:
    fmt = row.get("event_format") or ("on_demand" if row.get("is_on_demand") else "not stated")
    return (_PROMPT_HEAD + _EXAMPLES + "\nNow the real event.\nEVENT NAME: " + str(row.get("conference_name") or "") +
            "\nSTORED FORMAT: " + str(fmt) + "\n\nPAGE TEXT:\n" + (page_text or "")[:MAX_SOURCE_CHARS] + "\n")


def reask_note(draft: "Draft") -> str:
    lines = ["", "", "Your previous answer could not be used:"]
    for sent, why in draft.dropped[:6]:
        lines.append(f'- sentence "{sent[:90]}" was dropped: {why}')
    for i in draft.issues[:4]:
        lines.append(f"- {i}")
    if not draft.parsed:
        lines.append("- the reply was not valid JSON of the requested shape")
    lines.append("Write the JSON again: one to three short sentences about the event, each with a support line copied EXACTLY from the PAGE TEXT, "
                 "using only facts the page states, with no fees, links, contact details or registration wording.")
    return "\n".join(lines)


def _items_from(obj: Any) -> Optional[List[Tuple[str, str]]]:
    def one(it):
        if isinstance(it, str):
            return (it, "")
        if isinstance(it, dict):
            t = it.get("text") or it.get("sentence") or it.get("description") or ""
            s = it.get("support") or it.get("quote") or it.get("evidence") or ""
            if isinstance(s, list):
                s = " ... ".join(str(x) for x in s)
            return (str(t), str(s)) if t else None
        return None
    if isinstance(obj, dict):
        for key in ("sentences", "description", "items"):
            v = obj.get(key)
            if isinstance(v, list):
                return [x for x in (one(i) for i in v) if x]
        one_item = one(obj)
        return [one_item] if one_item else None
    if isinstance(obj, list):
        return [x for x in (one(i) for i in obj) if x]
    return None


def parse_reply(raw: Optional[str]) -> Optional[List[Tuple[str, str]]]:
    """[(sentence, support)] from the model's reply; None when nothing usable can be read. Strips <think>...</think>
    (also an unopened block) and code fences, takes the first JSON object that holds the sentences, and salvages
    complete {"text", "support"} pairs from a truncated reply."""
    t = raw or ""
    t = re.sub(r"(?is)<think>.*?</think>", " ", t)
    t = re.sub(r"(?is)^.*?</think>", " ", t)
    t = re.sub(r"```(?:json|JSON)?", " ", t)
    dec = json.JSONDecoder()
    for m in re.finditer(r"[\{\[]", t):
        try:
            obj, _ = dec.raw_decode(t[m.start():])
        except ValueError:
            continue
        items = _items_from(obj)
        if items is not None:
            return items
    pairs = re.findall(r'"text"\s*:\s*"((?:[^"\\]|\\.)*)"\s*,\s*"support"\s*:\s*"((?:[^"\\]|\\.)*)"', t)
    out = []
    for a, b in pairs:
        try:
            out.append((json.loads('"' + a + '"'), json.loads('"' + b + '"')))
        except ValueError:
            continue
    return out or None


def _mnorm(s: str) -> str:
    """Normalised form for matching a support line against the page: case, whitespace, typographic quotes and
    dashes, (R)/(TM) marks, punctuation; hyphen == space. Words are compared exactly."""
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"[‘’ʼ`´]", "'", s)
    s = re.sub("[\u200b-\u200f\ufeff\u00ad]", "", s)
    s = re.sub(r"[^\w'\s]|_", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _page_units(page: str) -> List[str]:
    """The page as lines (long lines split into sentences) with organisation-mission lines removed: only the event's
    own text can support a sentence."""
    units: List[str] = []
    for ln in (page or "").split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        parts = _sentences(ln) if len(ln) > 300 else [ln]
        units += [p for p in parts if p.strip() and not _ORG_LINE_RX.search(p)]
    return units


def support_found(support: str, page_norm: str) -> bool:
    """The support line is on the page: normalised exact substring of >= 4 words. An ellipsis joins fragments of
    >= 3 words each; every fragment must be on the page. `page_norm` is `_mnorm` of the page text."""
    frags = [_mnorm(f) for f in re.split(r"\.\.\.|…", support or "")]
    frags = [f for f in frags if f]
    if not frags or sum(len(f.split()) for f in frags) < 4:
        return False
    if len(frags) > 1 and any(len(f.split()) < 3 for f in frags):
        return False
    return all(f in page_norm for f in frags)


_PHONE_RX = re.compile(r"(?i)\b(?:tel|telephone|phone|fax)\b|\+\d[\d\s()-]{7,}\d|\b0\d{3,4}[\s-]?\d{3}[\s-]?\d{3,4}\b")
_INSTR_RX = re.compile(
    r"(?i)\bregistration (?:is|opens?|closes?|deadline|required|page|link|fee)\b|\bregister (?:now|here|online|to|for|your|at|by|via)\b|"
    r"\bbook(?:ing)?\b|\bsign[- ]?up\b|\bapply (?:now|here|online|by)\b|\bdeadline\b|\bjoin us\b|\bhow to (?:join|register|attend)\b")


def _fee_or_contact(sentence: str) -> Optional[str]:
    if _PRICE_RX.search(sentence) or _FEE_SENT_RX.search(sentence):
        return "fee or price"
    if _EMAIL_RX.search(sentence) or _PHONE_RX.search(sentence):
        return "contact details"
    if _URL_RX.search(sentence):
        return "link"
    if _REGISTER_RX.search(sentence) or _JOINING_RX.search(sentence) or _INSTR_RX.search(sentence):
        return "registration / joining instructions"
    return None


@dataclass
class Draft:
    parsed: bool = True
    text: Optional[str] = None
    kept: List[str] = field(default_factory=list)
    dropped: List[Tuple[str, str]] = field(default_factory=list)
    fixes: List[str] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)
    ok: bool = False

    def as_dict(self) -> dict:
        return {"text": self.text, "dropped": [list(d) for d in self.dropped], "fixes": list(self.fixes),
                "issues": list(self.issues), "parsed": self.parsed, "ok": self.ok}


def _clean_sentence(s: str) -> str:
    s = re.sub(r"[*#]+", "", s or "")
    return _norm(s).strip("\"“” ")


def judge_reply(raw: Optional[str], row: dict, page_text: str,
                prices: Optional[Iterable[float]] = None) -> Draft:
    """Judge ONE model reply in code: per sentence drop what carries a fee / contact detail / link / instruction or
    is not supported by the page; REMOVE marketing words in place; trim postcodes / society / fee sentences; then accept
    the remainder when it names the event in the FIRST sentence, passes `describes_event` and the lenient validator and
    is not copied. No sentence-count or length limit (owner update 3)."""
    d = Draft()
    items = parse_reply(raw)
    if items is None:
        d.parsed = False
        d.issues.append("reply is not valid JSON of the requested shape")
        return d
    title = row.get("conference_name") or ""
    fmt = row.get("event_format") or ("on_demand" if row.get("is_on_demand") else None)
    units = _page_units(page_text)
    norm_lines = [_mnorm(u) for u in units]
    page_norm = " ".join(norm_lines)
    ctx_page = "\n".join(norm_lines)
    for raw_sent, support in items:
        sent = _clean_sentence(raw_sent)
        if len(sent.split()) < 3:
            continue
        why = _fee_or_contact(sent)
        if why:
            d.dropped.append((sent, why))
            continue
        if _MKT_SENTENCE_RX.search(sent):
            d.dropped.append((sent, "marketing / invitation wording"))
            continue
        stripped = strip_marketing(sent)
        if stripped != sent:
            d.fixes.append(f"marketing words removed: {sent[:60]!r} -> {stripped[:60]!r}")
            sent = stripped
        if len(sent.split()) < 3:
            d.dropped.append((sent, "nothing left after removing marketing words"))
            continue
        ed = _edition_issues(sent, row, page_text)
        if ed:
            d.dropped.append((sent, ed[0]))
            continue
        fc = format_contradictions(sent, row)
        if fc:
            d.dropped.append((sent, fc[0]))
            continue
        lc = logistics_conflicts(sent, row)
        if lc:
            d.dropped.append((sent, lc[0]))
            continue
        if not stored_format_statement(sent, fmt, title):
            if not support_found(support, page_norm):
                d.dropped.append((sent, "support line not found in the page text"))
                continue
            bad = ungrounded_terms(sent, page_text, title)
            if bad:
                d.dropped.append((sent, "names / numbers not in the page text: " + ", ".join(bad[:4])))
                continue
            if not _quote_carries_claim(sent, _mnorm(support), title, ctx_page):
                d.dropped.append((sent, "support line does not carry the sentence's key words"))
                continue
            miss = [w for w in unsupported_content_words(sent, ctx_page, title, _row_words(row))
                    if w.lower() not in _FILLER_WORDS]   # plain framing words ('major', 'worldwide') carry no claim
            if miss:
                d.dropped.append((sent, "words not on the page: " + ", ".join(miss[:5])))
                continue
        d.kept.append(sent)
    # an item may hold more than one sentence: count real sentences (no limit on how many: owner update 3)
    d.kept = [x for item in d.kept for x in (_sentences(_norm(item)) or [item])]
    if not d.kept:
        d.issues.append("no sentence survived the checks")
        return d
    tr = trim_for_publish(" ".join(d.kept), row, prices)
    if tr.removed:
        d.fixes.append("trimmed: " + ", ".join(tr.removed))
    if tr.text is None:
        d.issues.append(f"not a description of the event: {tr.reason}")
        text = " ".join(d.kept)
    else:
        d.kept = _sentences(_norm(tr.text)) or [tr.text]
        text = " ".join(d.kept)
    d.text = text
    if not mentions_subject(d.kept[0], title):
        d.issues.append("the first sentence does not name the event")
    d.issues += validate(text, row, prices, source=page_text)
    if is_copied(text, page_text):
        d.issues.append("copied from the page")
    d.issues = list(dict.fromkeys(d.issues))
    d.ok = not d.issues
    return d


# ---------------------------------------------------------------- the one function

def get_event_page(row, *, source, browser=None):
    """Indirection so tests plug in: description_pages.get_event_page."""
    from description_pages import get_event_page as _g
    return _g(row, source=source, browser=browser)


def _count(out: RewriteResult, reply) -> None:
    if reply is None:
        return
    out.calls += 1
    out.prompt_tokens += reply.prompt_tokens
    out.completion_tokens += reply.completion_tokens
    out.tokens = out.prompt_tokens + out.completion_tokens
    out.model = reply.model or out.model


def page_text_for_assess(page) -> str:
    """THE page text every decision about a row is made on: the first MAX_SOURCE_CHARS characters of the page's text
    (FV-C1 N8a). A caller that pre-checks "will process_row need the AI?" must call assess() on this same text, or the
    pre-check and process_row can disagree."""
    return (getattr(page, "text", None) or "")[:MAX_SOURCE_CHARS]


def process_row(row: dict, *, page=None, llm=None, prices: Optional[Iterable[float]] = None, force: bool = False,
                source=None, client=None, browser=None, page_getter: Optional[Callable] = None,
                llm2=None, no_ai: bool = False) -> RewriteResult:
    """Decide and (if needed) write ONE description. Never raises; never writes to the database.
    `page` = the PageResult of the event's own page (nothing is fetched then); when None it comes from
    `page_getter` / description_pages.get_event_page (compat for the old callers). `client`, `llm2`: ignored.
    `no_ai=True` (FV-C1 N8a): the caller has NOT budgeted an AI call for this row (llm=None on purpose): process_row never
    builds a model of its own then; a row that turns out to need one is left (hard junk still blanked) with code
    'ai_not_budgeted' so the caller can queue it. llm=None without no_ai keeps building the default model (old callers)."""
    t0 = time.time()
    try:
        res = _process(row, page, llm, prices, force, source, browser, page_getter, no_ai)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_rewrite: row {row.get('id')} crashed: {type(e).__name__}: {e}")
        res = RewriteResult("left", None, f"left:crash:{e}"[:200], code="llm_error")
    res.seconds = time.time() - t0
    return res


def _fail(out: RewriteResult, row: dict, code: str, prices: Optional[Iterable[float]] = None) -> RewriteResult:
    """The writer could not produce a text for this row (`code`). Owner update 3: the stored text is KEPT only when
    `trim_for_publish(old)` returns a text that describes the event (written trimmed when it differs: fee, society and
    postcode sentences come out and an otherwise good text is never blanked, RCGP 1949); when nothing publishable is left
    the row is blanked with reason `blank:old_not_description:<reason>`. Hard junk that trimming cannot remove (wrong
    edition, text about another event, markup) is blanked too. The trimmed text is reported as action 'rewritten' (reason
    'trimmed:<tags>') so every caller writes it through its backup + compare-and-swap path. `ai_not_budgeted` writes
    no trimmed text (the row is still queued for the AI); it only blanks."""
    out.code = code
    old = row.get("description") or ""
    if not old.strip():
        out.action, out.new_text, out.reason = "left", None, f"left:{code}"
        return out
    tr = trim_for_publish(old, row, prices)
    if tr.text is None:
        out.action, out.new_text, out.reason = "blank", None, f"blank:{OLD_NOT_DESCRIPTION}:{tr.reason}"
        out.checks["old_not_description"] = tr.reason
    elif junk_kind(tr.text, row):
        out.action, out.new_text, out.reason = "blank", None, f"blank:hard_junk:{code}"
    elif code != "ai_not_budgeted" and _norm(tr.text) != _norm(old):
        out.action, out.new_text, out.reason = "rewritten", tr.text, "trimmed:" + ",".join(tr.removed)
        out.checks["trimmed"] = list(tr.removed)
    elif code == "rejected_by_check":
        out.action, out.new_text, out.reason = "left", None, "kept:validation_failed"
    else:
        out.action, out.new_text, out.reason = "left", None, f"left:{code}"
    return out


def _process(row, page, llm, prices, force, source, browser, page_getter, no_ai=False) -> RewriteResult:
    old = row.get("description") or ""
    if page is None:
        page = (page_getter or get_event_page)(row, source=source, browser=browser)
    outcome = getattr(page, "outcome", None)
    text = page_text_for_assess(page)
    if outcome == "ok" and not text.strip():
        outcome = "no_usable_text"
    if outcome != "ok":
        code = _PAGE_CODE.get(outcome, "fetch_failed")
        out = RewriteResult("left", None, f"left:{code}", page, code=code, checks={"page_outcome": outcome})
        if old.strip() and assess(row, None, prices) is None:
            return RewriteResult("unchanged_ok", None, f"already_ok:page_{outcome}", page,
                                 checks={"page_outcome": outcome})
        return _fail(out, row, code, prices)       # trimmed text kept, or blanked: never blank accurate text
    why = assess(row, text, prices)
    if why is None and not force:
        return RewriteResult("unchanged_ok", None, "already_ok", page, checks={"assess": None})
    why = why or "page_changed"
    out = RewriteResult("left", None, "", page, checks={"assess": why})
    if llm is None:
        if no_ai:
            return _fail(out, row, "ai_not_budgeted", prices)
        llm = make_llm()
    prompt = build_prompt(row, text)
    prev: Optional[Draft] = None
    for attempt in (1, 2):
        reply = llm(prompt if prev is None else prompt + reask_note(prev))
        _count(out, reply)
        if reply is None or not (reply.text or "").strip():
            return _fail(out, row, (getattr(reply, "error", None) or "empty_answer"), prices)
        d = judge_reply(reply.text, row, text, prices)
        out.checks.setdefault("attempts", []).append({"attempt": attempt, **d.as_dict()})
        if d.ok:
            out.checks["dropped"] = [list(x) for x in d.dropped]
            out.checks["fixes"] = list(d.fixes)
            if old.strip() and _norm(d.text) == _norm(old):
                # FV-E1: the accepted draft IS the stored text (whitespace aside): nothing to write. Callers record success
                # (the decision is stored, the page fingerprint moves on) instead of a "failed" no-op write that loops nightly.
                out.action, out.new_text, out.reason = "unchanged_ok", None, f"already_ok:identical_rewrite({why})"
                return out
            out.action, out.new_text, out.reason = "rewritten", d.text, f"rewritten_from:{why}"
            return out
        prev = d
    out.checks["final_issues"] = list(prev.issues if prev else [])
    return _fail(out, row, "rejected_by_check", prices)
