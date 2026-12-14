"""Pricing fixer — labelled fee lines (EV-P1) + vision LLM for image-based fees.

Returns list of pricing_tier dicts ready for insertion via
database.insert_pricing_tiers. Or returns None if no pricing extractable.

The "free event" case — body explicitly says "free of charge" — produces
a single £0 tier so the card shows "Free" rather than "Price TBC".
"""

from __future__ import annotations
import logging
import re
from typing import Callable, List, Optional, Tuple

import httpx

import money
from centre_charge import is_centre_charge_text

from remediator.label_shift import clean_label, text_readers_refused
from remediator.signals import NON_FEE_CONTEXT_RE, free_phrase_context, price_text_signal

logger = logging.getLogger(__name__)

# "complimentary" alone is NOT enough: SCCM's shared calendar page says
# "Registered attendees receive complimentary access to the webcast" about one
# unrelated event, which marked 67 paid events free (2026-10-04).
_FREE_RE = re.compile(
    r"\b(?:free\s+(?:of\s+charge|to\s+attend|admission)|"
    r"complimentary\s+(?:registration|admission|entry|attendance|tickets?)|"
    r"no\s+(?:cost|fee)\s+to\s+attend)\b",
    re.I,
)


def _find_fee_image_urls(html: str, page_url: str) -> List[str]:
    """Extract candidate fee-table image URLs from a fees-page HTML.

    Filters out logos / icons / SVGs."""
    from urllib.parse import urljoin
    urls: List[str] = []
    for m in re.finditer(r'<img[^>]*src=["\'](.*?)["\']', html, re.I):
        src = m.group(1).strip()
        if src.startswith("//"):
            src = "https:" + src
        elif not src.lower().startswith("http"):
            src = urljoin(page_url, src)
        sl = src.lower()
        if any(k in sl for k in ("logo", "/brand/", "icon", "favicon", ".svg")):
            continue
        urls.append(src)
    return urls


_PRICE_LABEL_WORDS = (
    "cost", "fee", "fees", "tuition", "price", "rate", "rates",
    "members?", "non[- ]members?", "standard", "early[- ]bird",
    "late", "charge", "registration", "ticket", "delegate",
    "consultant", "trainee", "resident", "junior", "senior",
    "student", "associate", "speaker", "listener", "poster", "participant", "attendee",
)


_VAT_TAIL_RE = re.compile(r"^\s*(?:\(|\+|plus\b|incl?\.?|excl?\.?|ex\.?|\-)?\s*(?:incl\w*\.?\s+|excl\w*\.?\s+)?(?:VAT|GST|tax)\b", re.I)


# ======================================================================================================================
# EV-P1 (owner, 2026-12-14): the remediator stores a price ONLY from a markup fee table (pricing_tables / fee_matrix), a
# fee image (vision), structured data (JSON-LD offers / Eventbrite ticket data) or a LABELLED FEE LINE read by
# `labelled_fee_tiers` below. The two "flat" readers that label an amount with whatever words precede it in running text -
# `_text_pricing_sweep` (inline "<label-word> £N") and explorer `_flat_text_price_sweep` ("Label - £N ... Label - £N") -
# never feed a stored tier any more; they stay callable for the label_shift verdict, tools/repair_fee_shift.py and
# tools/recheck_flat_prices.py (test_ev_p1_flat_reader_off.py fails on any other caller).
#
# LABELLED FEE LINE (Level 2 rule). An amount is read only when its label is bounded by page structure, not chosen from
# the words of a sentence:
#   L1 "Registration fee: £100"    - the label ends in a colon and the amount follows it directly (only spaces between);
#   L2 "Member | £300", "Member<TAB>£300" - a flattened table cell boundary right before the amount;
#   L3 a whole LINE "Early bird £200" (newline-structured text: documents, rendered innerText) - the line holds the label
#      and ONE amount and nothing else (an optional "+ VAT" note may follow);
# and for every form: ONE amount per label - the next amount must have its own label after a boundary (":" "|" TAB, a line
# break or a sentence end), else both are refused ("Member: £300 £400", "Fee: £100 (£120 late)"); the label is 1-8 words,
# no sentence punctuation, not ending in a function word ("Register now for £300"), and neither the label nor the words
# right after the amount name a side charge (cancellation, deposit, refund ...). The D4-ACP page verdict
# (label_shift.text_readers_refused) still applies first: a page whose label order it distrusts yields nothing.
# EV-FX1 (MEDIUM-3, Level 2): every route hands this reader NEWLINE-PRESERVING text (`fee_lines_text(html)` from markup,
# rendered innerText with only horizontal whitespace collapsed), and the COLON form L1 takes its label only from the start of
# its line or right after the previous amount (never across an earlier ":" / "|" / TAB, so "Charity no: 1234567 Fee: £100"
# is refused), at most 6 words, no site-chrome word (home, about, contact, menu, login, search, news, cookies, events ...),
# no digit except a year, a day count ("Day 2", "2-day") or a date ("1 March") inside the label, and a leading section
# heading word glued to a capitalised label is dropped ("Fees Member: £300" -> "Member"). "surcharge" is a side charge.
# NOT labelled (refused): "Consultant £300 Trainee £200" in running text, "Cost £1400" mid-paragraph, "less the $75
# cancellation fee", "Full Access $1,899 Hall Only $800" on one line. A <dt>/<dd> pair flattened to "Term £N" in the
# middle of collapsed text is NOT read (no structure left in the text; a markup reader for it does not exist yet).
# ======================================================================================================================
_LBL_SEP_RE = re.compile(r"(?:^|(?<=[\n|\t:]))([^\n|\t:]*?)[  ]*([:|\t])[  ]*$")
_LBL_BOUNDARY_RE = re.compile(r"[\n|\t:]|[.;!?](?:\s|$)")
_LBL_SENTENCE_RE = re.compile(r"[.;!?](?:\s|$)")
_LBL_FUNCTION_END_RE = re.compile(
    r"\b(?:for|of|the|a|an|to|at|from|by|with|less|minus|only|just|is|are|be|will|was|were|costs?|pay|paid|"
    r"plus|and|or|up|under|over|than|per|each|in|on|into|including|incl|excluding|excl|ex|about|approx\w*)\.?$")
# (case-sensitive: a sentence's function words are lower case; "Workshop A" / "Option B" are labels)
_LBL_CHARS_RE = re.compile(r"[A-Za-z0-9 ,/&()'’.+\-–]+")


_LBL_SIDE_CHARGE_RE = re.compile(r"surcharge", re.I)
_LBL_CHROME_WORDS = frozenset(
    "home about contact menu login logout log-in sign-in search news cookies cookie privacy basket cart account skip "
    "sitemap newsletter donate careers events accessibility".split())
_LBL_HEADING_WORDS = frozenset("fees fee prices price pricing tickets ticket costs cost rates registration charges".split())
_LBL_FEE_NOUNS = frozenset(
    "fee fees price prices pricing cost costs rate rates charge charges type types category categories per for of the "
    "and to a an".split())
_LBL_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
              r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_LBL_ALLOWED_DIGITS_RE = re.compile(
    r"\b(?:19|20)\d{2}\b"                                     # a year ("2027 rate")
    r"|\bday\s*\d{1,2}\b|\b\d{1,2}\s*-?\s*days?\b"             # a day count ("Day 2", "2-day")
    r"|\b\d{1,2}(?:st|nd|rd|th)?\s+" + _LBL_MONTH + r"\b"         # a date ("until 1 March")
    r"|\b" + _LBL_MONTH + r"\s+\d{1,2}(?:st|nd|rd|th)?\b", re.I)


def _is_side_charge(text: str) -> bool:
    return bool(NON_FEE_CONTEXT_RE.search(text or "") or _LBL_SIDE_CHARGE_RE.search(text or ""))


def fee_lines_text(html: Optional[str]) -> str:
    """HTML -> text with a newline at every block boundary (p, div, li, tr, td, headings, br, dt / dd ...) and inline tags as
    spaces: the text labelled_fee_tiers needs to see where a line starts (EV-FX1 MEDIUM-3). '' for no HTML."""
    if not html:
        return ""
    import html as _html
    h = re.sub(r"(?is)<(script|style|noscript|template)\b.*?</\1\s*>", " ", html)
    h = re.sub(r"(?i)<br\s*/?>|</?(?:p|div|li|ul|ol|tr|td|th|thead|tbody|tfoot|table|caption|h[1-6]|section|article|"
               r"header|footer|nav|aside|main|dl|dt|dd|form|fieldset|legend|option|select|button|blockquote|figure|"
               r"figcaption|address|details|summary)\b[^>]*>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = _html.unescape(h).replace("\u200b", "").replace("\xa0", " ")
    h = re.sub(r"[ \t\r\f\v]+", " ", h)
    return re.sub(r"\n(?:[ ]*\n)+", "\n", "\n".join(x.strip() for x in h.split("\n"))).strip()


def _flat_variants(html: str):
    """The two whitespace-collapsed texts this codebase derives from a page's HTML (remediator fetcher: script / style /
    noscript bodies dropped except JSON-LD; explorer fetch: tags only), for fee_reading_text's same-page check."""
    import html as _html
    a = re.sub(r"<(script|style|noscript)\b(?![^>]*ld\+json)[^>]*>.*?</\1\s*>", " ", html, flags=re.S | re.I)
    for h in (a, html):
        yield re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()[:200000]


def fee_reading_text(text: Optional[str], html: Optional[str]) -> str:
    """The text labelled_fee_tiers should read (EV-FX1 MEDIUM-3): `text` itself when it already keeps its line breaks
    (rendered innerText, documents) or there is no HTML; the newline-preserving `fee_lines_text(html)` when `text` is the
    whitespace-collapsed text OF THAT SAME HTML (checked by re-deriving it - a window of the page, a sub-page's text or a
    stripped copy fails the check and is read as given)."""
    text = text or ""
    if not text or "\n" in text or not html:
        return text
    try:
        if any(v == text for v in _flat_variants(html)):
            return fee_lines_text(html) or text
    except Exception:  # noqa: BLE001
        pass
    return text


def _colon_label(segment: str) -> Optional[str]:
    """L1 label: `segment` runs from the start of its line (or the previous amount) to the colon (EV-FX1 rule above)."""
    seg = re.split(r"[.;!?]\s+", segment)[-1]
    if re.search(r"[|\t:]", seg):
        return None                      # an earlier field / cell on the same line: the label start is unknown
    seg = re.sub(r"\s+", " ", seg).strip(" -–—*•·")
    words = seg.split()
    if len(words) >= 2 and words[0].lower() in _LBL_HEADING_WORDS and words[1][:1].isupper() \
            and words[1].lower() not in _LBL_FEE_NOUNS:
        seg = " ".join(words[1:])        # "Fees Member" -> "Member" (a section heading glued to the label)
        words = words[1:]
    if not (1 <= len(words) <= 6):
        return None
    if any(w.lower().strip("(),'’") in _LBL_CHROME_WORDS for w in words):
        return None
    if re.search(r"\d", _LBL_ALLOWED_DIGITS_RE.sub(" ", seg)):
        return None
    return _labelled_label(seg)


def _labelled_label(label: str) -> Optional[str]:
    label = re.sub(r"\s+", " ", label or "").strip(" -–—*•·")
    if not label or _LBL_SENTENCE_RE.search(label) or not _LBL_CHARS_RE.fullmatch(label):
        return None
    words = label.split()
    if not (1 <= len(words) <= 8) or len(re.findall(r"[A-Za-z]", label)) < 3 or len(label) > 80:
        return None
    if _LBL_FUNCTION_END_RE.search(label):
        return None                      # the amount sits inside a sentence ("Register now for £300")
    label = clean_label(label)
    if not label or _is_side_charge(label) or is_centre_charge_text(label):
        return None
    return label[:200]


def labelled_fee_tiers(text: str, refused: Optional[list] = None) -> List[dict]:
    """Tiers read from LABELLED FEE LINES only (rule above). Currency comes from the amount itself (`money.find_amounts`),
    never defaulted; ranges and implausible amounts are skipped; a page the D4-ACP verdict refuses yields []."""
    if not text:
        return []
    why = text_readers_refused(text)
    if why:
        logger.info(f"labelled fee lines: text readers refused on this text ({why})")
        if refused is not None:
            refused.append(why)
        return []
    found = money.find_amounts(text)
    tiers: List[dict] = []
    seen: set = set()
    for i, mny in enumerate(found):
        start = found[i - 1].span[1] if i else 0
        zone = text[start:mny.span[0]]
        nxt = found[i + 1].span[0] if i + 1 < len(found) else len(text)
        after = text[mny.span[1]:nxt]
        # one amount per label: a following amount needs its own label after a boundary
        if i + 1 < len(found) and not (_LBL_BOUNDARY_RE.search(after) and re.search(r"[A-Za-z]{3}", after)):
            continue
        # the words right after the amount (to the next boundary) must not name a side charge ("$75 cancellation fee")
        tail = _LBL_BOUNDARY_RE.split(after, maxsplit=1)[0][:60]
        if _is_side_charge(tail):
            continue
        label = None
        m = _LBL_SEP_RE.search(zone)
        if m and m.group(1).strip():
            if m.group(2) == ":":
                # L1 (EV-FX1): the label runs from its line start / the previous amount to the colon
                label = _colon_label(zone[zone.rfind("\n", 0, m.start(2)) + 1: m.start(2)])
            else:
                # L2: the cell after the previous "|" / TAB, after the last sentence end of its zone
                label = _labelled_label(re.split(r"[.;!?]\s+", m.group(1))[-1])
        if label is None and ("\n" in zone or start == 0):
            line_start = zone.rfind("\n") + 1                            # L3: the whole line is label + this amount
            line_end = text.find("\n", mny.span[1])
            rest = text[mny.span[1]: len(text) if line_end < 0 else line_end]
            if (start == 0 or "\n" in zone) and (not rest.strip() or _VAT_TAIL_RE.match(rest)) and \
                    (i + 1 >= len(found) or "\n" in after):
                label = _labelled_label(zone[line_start:].rstrip(" \t|:-–—"))
        if label is None:
            continue
        if mny.high is not None or not mny.currency:
            continue                     # a range is not one fee; no stated currency is never GBP
        price = mny.amount
        if price <= 0 or not money.plausible(price, mny.currency):
            continue
        key = (label.lower(), price)
        if key in seen:
            continue
        seen.add(key)
        tiers.append({"tier_label": label, "price_gbp": price, "currency": mny.currency,
                      "is_early_bird": "early" in label.lower(), "early_bird_deadline": None})
    return tiers


def _text_pricing_sweep(page_text: str, refused: Optional[list] = None) -> List[dict]:
    """NOT A STORING READER since EV-P1 (2026-12-14): kept for the label_shift verdict and the measurement / repair tools;
    the remediator stores text prices only through `labelled_fee_tiers`.

    Find pricing rows in three patterns (amounts read by `money.find_amounts`:
    symbol or ISO-code, prefix or suffix, "1.500,00 €", "S$465"; a tier whose
    currency the text does not state is dropped, never defaulted):
       - Line A: "Label | £100.00"
       - Line B: "Label £100.00" (label and price on same line)
       - Inline C: "...Cost £1400 ..." (label-word immediately before
         price within a longer text block, used for sites that flatten
         to one line e.g. Royal Marsden School module pages)
    """
    if not page_text:
        return []
    # D4-ACP (fix wave 2): the page-level verdict shared with explorer._flat_text_price_sweep - a qualifier / suffix
    # category glued between a price and the next label ("£270 for 1 Day Student £500"), or a drifted label from EITHER
    # text reader, makes the label order of this text uncertain: nothing is read from it (never a subset).
    why = text_readers_refused(page_text)
    if why:
        logger.info(f"pricing text sweep: text readers refused on this text ({why})")
        if refused is not None:
            refused.append(why)
        return []
    return _text_pricing_sweep_raw(page_text)[0]


def _text_pricing_sweep_raw(page_text: str):
    """(tiers, line_form flags) without the D4-ACP verdict (label_shift.text_readers_refused reads it; never store it)."""
    if not page_text:
        return [], []
    tiers: List[dict] = []
    line_form: List[bool] = []              # D4-ACP: one amount ending its own line cannot drift (backstop exempt)
    seen_keys: set = set()

    def add(label: str, mny, line: bool = False) -> None:
        label = clean_label(label.strip())[:200]
        if not label or len(label) < 3:
            return
        if is_centre_charge_text(label):
            logger.info("pricing fixer: centre-charge tier dropped")
            return
        if NON_FEE_CONTEXT_RE.search(label):
            return  # cancellation / parking / deposit... is not a registration fee
        if mny.high is not None or not mny.currency:
            return  # a range is not one fee; no stated currency is never GBP
        price = mny.amount
        if price <= 0 or not money.plausible(price, mny.currency):
            return
        key = (label.lower(), price)
        if key in seen_keys:
            return
        seen_keys.add(key)
        tiers.append({
            "tier_label": label,
            "price_gbp": price,
            "currency": mny.currency,
            "is_early_bird": "early" in label.lower(),
            "early_bird_deadline": None,
        })
        line_form.append(line)

    # Pattern A & B — line-form: the line's single amount ends it (an optional
    # "+ VAT" note may follow) and everything before it is the label.
    line_starts, _pos = [], 0
    for _raw in page_text.splitlines(keepends=True):     # the same line breaks splitlines() uses below
        line_starts.append(_pos)
        _pos += len(_raw)
    read_lines: set = set()                 # D4-ACP: lines read as line-form - the inline pattern skips their amount
    for line_no, line in enumerate(page_text.splitlines()):
        line = line.strip()
        if not line or not re.search(r"\d", line):
            continue
        found = money.find_amounts(line)
        if len(found) != 1:
            continue
        mny = found[0]
        if line[mny.span[1]:].strip() and not _VAT_TAIL_RE.match(line[mny.span[1]:]):
            continue
        n0 = len(tiers)
        add(line[:mny.span[0]].rstrip(" \t|:-\u2013\u2014"), mny, line=True)
        if len(tiers) > n0:
            read_lines.add(line_no)

    # Pattern C — inline "<label-word> £<amount>" within paragraphs. Many
    # WordPress / academic course sites flatten to one big line in
    # html→text conversion, so line patterns miss them. Anchor to a
    # KNOWN label word to avoid false positives like "page 1400" or
    # "in 1400 hours". Captures up to 3 leading words for context
    # (e.g. "Late registration £200").
    label_alt = "|".join(_PRICE_LABEL_WORDS)
    tail_rx = re.compile(
        rf"(?<![A-Za-z])((?:[A-Za-z][A-Za-z-]{{2,30}}[ \t]+){{0,3}}(?:{label_alt}))\s*[:\-]?\s*$",   # same-line words only: no label may span a line break
        re.I,
    )
    import bisect
    for mny in money.find_amounts(page_text):
        if read_lines and bisect.bisect_right(line_starts, mny.span[0]) - 1 in read_lines:
            continue                        # already read with its whole line as the label ("1 Day Student £500")
        window = page_text[max(0, mny.span[0] - 80): mny.span[0]]
        m = tail_rx.search(window)
        if m:
            add(m.group(1), mny)

    return tiers, line_form


def fix_pricing(
    row: dict,
    page_text: str,
    llm_call: Callable[[str], Optional[str]],
) -> Tuple[Optional[List[dict]], Optional[str]]:
    source_url = row.get("source_url") or ""
    if not page_text and not source_url:
        return None, None

    # 1. Labelled fee lines FIRST (EV-P1: never the flat text sweeps). A page that shows fee amounts is never free
    # (step 2 checks price_text_signal). (2026-10-18: ESMO ELCC/Breast 2027 were marked free because one table row
    # said "Press Representatives | Free of charge" beside nine EUR rows.)
    tiers = labelled_fee_tiers(fee_reading_text(page_text, row.get("_page_html")))
    if tiers:
        return tiers, "labelled_line"

    # 2. Free event: only when a free phrase describes the whole event, the
    # page shows no currency amounts, and the phrase is not a table row /
    # single fee category (see signals.free_phrase_context).
    if page_text and _FREE_RE.search(page_text) and not price_text_signal(page_text):
        ctx = free_phrase_context(page_text, _FREE_RE)
        if ctx:
            logger.info("fix_pricing: free_event accepted for %s, matched line: %r",
                        source_url, ctx[:200])
            return [{
                "tier_label": "Standard",
                "price_gbp": 0.0,
                "currency": "GBP",
                "is_early_bird": False,
                "early_bird_deadline": None,
            }], "free_event"
        logger.info("fix_pricing: free wording rejected for %s (table row / category / no event context)",
                    source_url)

    # 3. Try fees sub-pages — only for source URL patterns we KNOW have them.
    # Salesforce LWC portals (my.rcr.ac.uk) and similar don't have sub-pages,
    # so we skip the URL-guessing dance there.
    NO_FEES_PAGE_DOMAINS = ("my.rcr.ac.uk", "engage.rcgp.org.uk")
    fees_urls = []
    if any(d in source_url for d in NO_FEES_PAGE_DOMAINS):
        pass  # skip — these portals have all info on the detail page
    elif "rcraiconference.com" in source_url:
        fees_urls.append(source_url.split("?")[0].rstrip("/") + "/pages/fees")
    elif "rcgpac" in source_url:
        fees_urls.append(source_url.rstrip("/") + "/tickets")
    elif "rcseng.ac.uk" in source_url or "rsm.ac.uk" in source_url:
        # These publish prices inline on the detail page
        pass
    else:
        # Generic flagship-subsite pattern — try common fee suffixes
        for suffix in ("/fees", "/fees-and-how-to-book", "/registration-and-fees"):
            fees_urls.append(source_url.split("?")[0].rstrip("/") + suffix)

    # Profiled 2026-10-03 (ACPGBI, source 37): this tier-1 path fetched each
    # guessed fees page with an uncached httpx.get and then sent EVERY
    # non-logo <img> on a 200 response to the vision model — bypassing the
    # explorer's image/time budgets, so a run kept making 60 s vision calls
    # long after "vision budget exhausted" was logged. It now shares the
    # explorer's cached/circuit-broken fetcher, the money-proximity image
    # filter, and the process-wide vision budgets.
    from remediator.explorer import (
        fetch_page_text_and_html, find_money_images, source_time_up, usable_vision_tiers,
        get_source_deadline,
        _note_vision_time,
    )
    image_urls: List[str] = []
    for fees_url in fees_urls:
        if source_time_up():
            break
        clean, html = fetch_page_text_and_html(fees_url)
        if not html:
            continue
        # Labelled fee lines on the fees page too (EV-P1: never the flat text sweeps)
        tiers = labelled_fee_tiers(fee_reading_text(clean, html))
        if tiers:
            return tiers, "labelled_line_fees_page"
        # Collect image URLs for vision LLM (budgeted + money-proximity filtered)
        image_urls.extend(find_money_images(html, fees_url, limit=6))

    # 4. Vision LLM on collected images
    if image_urls:
        try:
            import time as _t
            from vision import extract_pricing_from_images
            _t0 = _t.time()
            tiers = usable_vision_tiers(extract_pricing_from_images(image_urls, stop_at=get_source_deadline()))
            _note_vision_time(_t.time() - _t0)
            if tiers:
                return tiers, "vision_llm"
        except Exception as e:
            logger.warning(f"remediator: vision pricing failed: {e}")

    return None, None
