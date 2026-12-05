"""Shared helpers for event descriptions: cut at a sentence boundary, strip page code and URLs.

Replaces the `text[:N] + "…"` caps that cut descriptions mid-sentence.
"""
import re
from typing import Optional

# Sentence end: . ! ? (optionally followed by a closing quote/bracket) then whitespace or end of text.
# A full stop after a single capital ("Dr.", "U.S.") or a common abbreviation is not a boundary.
_END = re.compile(r"""[.!?]["')\]]*(?=\s|$)""")
_ENDS = re.compile(r"[.!?][\"')\]]*$")
_TRUNCATED = re.compile(r"\s*(?:\u2026|\.{3,})\s*$")
_ABBREV = re.compile(r"(?i)\b(?:dr|mr|mrs|ms|prof|st|no|vs|etc|e\.g|i\.e|inc|ltd|approx|fig)$")
_SINGLE_CAPITAL = re.compile(r"\b[A-Z]$")        # "U.S.", "J. Smith": an abbreviation only when a lowercase word follows

_JSON_START = re.compile(r'[{\[]\s*"[\w@:$-]+"\s*:')
_SCRIPT_BLOCK = re.compile(r"(?is)<script\b.*?</script>|<style\b.*?</style>")
_URL = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\"')]*[^\s<>\"').,;:!?]")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_WS = re.compile(r"\s+")
_MARK = "\x00"
_LEAD_IN = re.compile(r"(?i)(?:please\s+)?(?:visit|see|go\s+to|register\s+(?:at|here)|available\s+at|click\s+here\s+to\s+\w+|at|on)\s*[:\-]?\s*\x00[.,]?")


def _boundaries(text: str):
    for m in _END.finditer(text):
        head = text[: m.start() + 1].rstrip(".!?")
        if _ABBREV.search(head):
            continue
        if _SINGLE_CAPITAL.search(head) and re.match(r"\s*[a-z]", text[m.end():m.end() + 3]):
            continue                      # "vitamin D. More text" ends a sentence; "U.S. policy" does not
        yield m.end()


def cut_at_sentence(text: Optional[str], max_chars: int, strict: bool = False) -> Optional[str]:
    """Whole sentences of `text` that fit in `max_chars`; never a partial sentence.

    Text that already fits is returned whole (whitespace collapsed) unless it ends in an ellipsis or `strict` is set and
    it does not end in sentence punctuation (a site-truncated meta description such as "...breast cancer and prem"):
    then the trailing fragment is dropped. Longer text is cut after the last sentence end within the cap.
    When even the FIRST sentence is longer than the cap, that whole sentence is returned if it is at most twice the cap
    (a real sentence a little over the limit beats nothing); a longer one, or long text with no sentence end at all, gives
    None: a word-boundary cut would end mid-sentence and is never returned.
    """
    if not text:
        return None
    t = _WS.sub(" ", text).strip()
    if not t:
        return None
    if _TRUNCATED.search(t):
        t = _TRUNCATED.sub("", t).rstrip()
        strict = True
    if len(t) <= max_chars and not (strict and not _ENDS.search(t)):
        return t or None
    last = 0
    for end in _boundaries(t):
        if end > max_chars:
            break
        last = end
    if not last:
        first = next(_boundaries(t), 0)
        if 0 < first <= 2 * max_chars:
            last = first
    return t[:last].strip() or None


def _strip_json(text: str) -> str:
    """Remove JSON object/array fragments (JSON-LD, config blobs): brace-matched, string-aware; an unterminated one goes to the end."""
    out, pos = [], 0
    while True:
        m = _JSON_START.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        out.append(text[pos:m.start()])
        depth, i, in_str, esc = 0, m.start(), False, False
        end = len(text)
        while i < len(text):
            c = text[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            elif c == '"':
                in_str = True
            elif c in "{[":
                depth += 1
            elif c in "}]":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
            i += 1
        out.append(" ")
        pos = end
    return "".join(out)


def strip_json_ld_and_urls(text: Optional[str]) -> str:
    """Drop script/style blocks, JSON-LD fragments, URLs and e-mail addresses; collapse whitespace.

    The lead-in of a removed URL ("Please visit", "Register at:") goes with it.
    """
    if not text:
        return ""
    t = _SCRIPT_BLOCK.sub(" ", text)
    t = _strip_json(t)
    t = _URL.sub(_MARK, t)
    t = _EMAIL.sub(_MARK, t)
    t = _LEAD_IN.sub(" ", t)
    t = t.replace(_MARK, " ")
    t = re.sub(r"\s+([.,;:!?])", r"\1", _WS.sub(" ", t))
    return t.strip(" ,;:")


_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
# A sentence that is a date/fee/admin/menu fragment, not a summary of the event.
_NOT_PROSE = re.compile(
    r"(?i)\bkey dates?\b|\b\d{1,2}(?:st|nd|rd|th)?\s+" + _MONTH + r"\b|\b" + _MONTH + r"\s+\d{1,2}\b|\b20\d\d\b"
    r"|[£$€]\s?\d|\b(?:vat|prices?|fees?|early[- ]bird|deadline|registration (?:is )?(?:now )?open|please visit|click here)\b"
    r"|\b(?:cookies?|privacy policy|javascript|sign in|log ?in|skip to)\b|\"@|\{\"")


def prose_summary(text: Optional[str], max_chars: int = 400, min_sentence: int = 40) -> Optional[str]:
    """Event-summary sentences from page text: prose only, whole sentences, no dates/fees/URLs/menus/code.

    Used by the fallbacks that used to take the first N characters of the page body. None when the page has no prose sentence.
    """
    t = strip_json_ld_and_urls(text)
    if not t:
        return None
    # break on sentence ends; a run of menu words has none, so it stays one long chunk and is rejected below
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(])|(?<=\b20\d\d)\s+(?=[A-Z][a-z])", t) if s.strip()]
    picked, used = [], 0
    for s in sentences:
        words = s.split()
        caps = sum(1 for w in words if w[:1].isupper())
        if (len(s) < min_sentence or len(s) > 350 or not re.search(r"[.!?][\"')\]]*$", s)
                or _NOT_PROSE.search(s) or (len(words) >= 6 and caps / len(words) > 0.5)):
            if picked:
                break                       # keep one connected passage
            continue
        if used + len(s) + (1 if picked else 0) > max_chars:
            break
        picked.append(s)
        used += len(s) + (1 if len(picked) > 1 else 0)
    return " ".join(picked) or None


_ADMIN = re.compile(
    r"(?i)\ball prices\b|\bvat\b|\bprices?\b.{0,40}\b(?:exempt|include[sd]?|exclude[sd]?|are|apply)\b"
    r"|\b(?:registration|booking|bookings|tickets)\s+(?:is\s+|are\s+)?(?:now\s+)?(?:open|closed|available)\b"
    r"|\bregistration\b.{0,50}\b(?:closes?|closed|opens?|opened)\b|\bnow open\b|\bfully booked\b|\bwaiting list\b"
    r"|^(?:faculty|speakers?|organi[sz]ers?|programme committee)\s*:"
    r"|^(?:please\s+)?(?:visit|click|note|see)\b|\bsold out\b|\bearly[- ]bird\b|\bkey dates?\b|\bcookies?\b|\"@context\"")


def is_admin_or_nav(text: Optional[str]) -> bool:
    """True for a fee/booking note, a menu run (mostly capitalised words, no sentence) or page code: not an event summary."""
    t = _WS.sub(" ", text or "").strip()
    if not t:
        return True
    if _ADMIN.search(t):
        return True
    words = t.split()
    caps = sum(1 for w in words if w[:1].isupper())
    if len(words) >= 3 and caps / len(words) > 0.6 and not re.search(r"[.!?][\"')\]]*(?:\s|$)", t):
        return True
    return False


def drop_admin_sentences(text: Optional[str]) -> str:
    """`text` without its fee / booking / menu / page-code sentences (whole paragraph kept when none is admin).

    A good paragraph that happens to contain "now open", "early bird" or "cookie" in ONE sentence keeps its other
    sentences; a menu run or JSON fragment (one chunk, no sentence end) is dropped whole. Empty string when nothing is left.
    """
    t = _WS.sub(" ", text or "").strip()
    if not t:
        return ""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(])", t) if s.strip()]
    return " ".join(s for s in sents if not is_admin_or_nav(s))
