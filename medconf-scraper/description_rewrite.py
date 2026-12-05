"""Shared core of the description rewrite (TICKET_DESCRIPTIONS Fix 2 + Fix 5).

Used by tools/rewrite_descriptions.py and the remediator's capped nightly batch, so
both run the SAME function: `rewrite_row(row, ctx)`.

Per row:
  1. pick the event's OWN page (source_url, else booking_url); refuse document, archive /
     previous-edition and site-wide pages; robots.txt respected (robots_gate);
  2. identity gate (discovery.page_identity + own_page_scope): a REJECTED page, a page
     naming a sibling event, or a page shared by several rows without a STRONG verdict
     is refused;
  3. clean to main text (no nav / footer / cookie / scripts), capped at ~6k chars;
  4. the text chain writes 2-3 sentences (40-80 words) from that text only;
  5. validate: check_description ok (strict style) AND passes_style AND the text names
     the event's subject; one retry with the validator's issues fed back; otherwise the
     result is None ("no good description" -> NULL, organiser summary line shown).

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
    BROKEN_REASONS, check_description, passes_style, style_issues, _subject_tokens, _stem,
)

logger = logging.getLogger(__name__)

MAX_SOURCE_CHARS = 6000
MIN_SOURCE_CHARS = 200
LLM_MAX_TOKENS = 1024
# nemotron-3.5-lightning is a reasoning model: with thinking on it spent 4096 tokens and returned no
# answer (2026-12-05). Thinking off answers in ~50 tokens; other chain models ignore the flag.
_NO_THINK = {"chat_template_kwargs": {"enable_thinking": False}}
LLM_HARD_S = 75.0

# Outcomes. "written" = a validated description; the rest all mean "no description":
NO_GOOD = ("page_refused", "no_source_text", "validation_failed")     # -> NULL is correct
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

    def log_fields(self, row_id) -> Dict[str, Any]:
        return {"id": row_id, "page_url": self.page_url, "source_sha256": self.source_sha256,
                "model": self.model, "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens, "outcome": self.outcome,
                "detail": self.detail}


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
        if _LINE_CHROME_RE.search(t) or is_boilerplate(t):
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


def ungrounded_ratio(text: str, source: str) -> float:
    """Share of the answer's long words (6+ letters) whose stem never occurs in the page text."""
    src = {_stem(w) for w in re.findall(r"[a-z][a-z'’-]+", (source or "").lower())}
    words = [w for w in re.findall(r"[a-z][a-z'’-]+", (text or "").lower()) if len(w) >= 6]
    if not words:
        return 0.0
    return sum(1 for w in words if _stem(w) not in src) / len(words)


MAX_UNGROUNDED = 0.45


def validate(text: str, row: dict, prices: Optional[Iterable[float]] = None,
             source: Optional[str] = None) -> List[str]:
    """Issues (empty = valid): strict quality check + owner style + subject mention."""
    issues: List[str] = []
    kw = dict(title=row.get("conference_name") or "", start_date=row.get("start_date"),
              end_date=row.get("end_date"), city=row.get("city"), venue_name=row.get("venue_name"))
    res = check_description(text, prices=prices, strict_style=True, **kw)
    if not res.ok:
        issues.append(f"{res.reason}" + (f" ({res.detail})" if res.detail else ""))
    issues += style_issues(text, city=row.get("city"), venue_name=row.get("venue_name"))
    if not mentions_subject(text, kw["title"]):
        issues.append("does not mention the event's name or subject")
    if _PLACE_PHRASE_RX.search(text):
        issues.append("states where or when the event is held (venue / date wording)")
    if source is not None and ungrounded_ratio(text, source) > MAX_UNGROUNDED:
        issues.append("uses wording that is not in the page text (stick to the page)")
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
                            prices=prices, strict_style=True)
    return None if res.ok else res.reason


# ---------------------------------------------------------------- the one function

def rewrite_row(row: dict, llm: Callable[[str], LLMReply], *,
                fetch: Optional[Callable[[str], Optional[str]]] = None,
                prices: Optional[Iterable[float]] = None,
                shell_titles: Iterable[str] = (), shared: bool = False,
                robots_ok: Optional[Callable[[str], bool]] = None) -> RewriteResult:
    """Fetch the event's own page, write + validate a description. Never raises."""
    t0 = time.time()
    res = RewriteResult("no_url")
    try:
        res = _rewrite(row, llm, fetch, prices, shell_titles, shared, robots_ok)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description_rewrite: row {row.get('id')} crashed: {e}")
        res = RewriteResult("llm_failed", detail=f"crash: {e}")
    res.seconds = time.time() - t0
    return res


def _rewrite(row, llm, fetch, prices, shell_titles, shared, robots_ok) -> RewriteResult:
    url = pick_page_url(row)
    if not url:
        return RewriteResult("no_url")
    if robots_ok is None:
        import robots_gate
        robots_ok = robots_gate.allowed
    if not robots_ok(url):
        return RewriteResult("page_refused", page_url=url, detail="robots_disallow")
    if fetch is None:
        from extractors.http_fetch import fetch_html
        fetch = lambda u: fetch_html(u, browser=None)  # noqa: E731  (httpx only, no browser fallback)
    html = fetch(url)
    if not html:
        return RewriteResult("fetch_failed", page_url=url)
    scoped, refusal = check_identity(row, url, html, shell_titles=shell_titles, shared=shared)
    if scoped is None:
        return RewriteResult("page_refused", page_url=url, detail=refusal)
    text = clean_page_text(scoped)
    if len(text) < MIN_SOURCE_CHARS:
        return RewriteResult("no_source_text", page_url=url, source_chars=len(text),
                             source_sha256=hashlib.sha256(text.encode()).hexdigest() if text else None)
    sha = hashlib.sha256(text.encode()).hexdigest()
    out = RewriteResult("validation_failed", page_url=url, source_sha256=sha, source_chars=len(text))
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
