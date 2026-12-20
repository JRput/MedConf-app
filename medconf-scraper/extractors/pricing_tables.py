"""Shared pricing-table parser — plain-number tables under fee-related headings.

The false-negative pattern that keeps biting us: WordPress-style sites
(ESGO courses, some conferences) render pricing as a plain HTML <table>
of `<label> | <numeric price>` rows under a heading like "Registration
Fees" or "Course Package Fee". Prices are just numbers ("550.00",
"1 200,00", "1.500 EUR") with no £/$/€ prefix in every cell — the
currency is declared once in the section header.

Because most extractors regex on `[£$€]\s*\d+`, these tables slip
through the fast-path unnoticed. This helper is a shared fallback:

    tiers = parse_pricing_tables(detail_html, default_currency="EUR")

Extractors call it after their source-specific parser to catch anything
that didn't fit the source's own conventions. The audit gate uses the
same helper to detect false negatives (0 tiers extracted, but plain-
number pricing tables ARE on the page).
"""

from __future__ import annotations
import re
import html as _html
from typing import List, Dict, Any, Optional, Tuple

import money
from centre_charge import is_centre_charge_text
from logger import logger


# Headings that we accept as a pricing-section marker. If a <table>
# sits under a heading matching any of these, we parse it.
FEE_HEADING_TOKENS = (
    "registration fee",
    "registration rates",
    "course package fee",
    "course fee",
    "regular rate",
    "pricing",
    "prices",
    "fees",
    "registration",
    "rate",
    "fee schedule",
    "cost",
)


# Currency detection / amount parsing live in money.py (ticket A1, 2026-10-27).
# Nothing in this module defaults a currency: a table whose currency cannot be
# detected from its heading / table text / price cells is DROPPED with a warning
# unless the caller passes an explicit non-empty `default_currency`.


def _clean(html: str) -> str:
    if not html:
        return ""
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.DOTALL | re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = _html.unescape(t)
    return re.sub(r"\s+", " ", t).strip()


_SUPSUB_RE = re.compile(r"(?is)<(sup|sub)\b[^>]*>.*?</\1\s*>")
_BR_RE = re.compile(r"(?i)<br\s*/?>")


def _cell_text(cell_html: str) -> str:
    """Cell text for money parsing: footnote markers (<sup>/<sub> content) are dropped and
    <br> is a space, so "Early fee<br>SEK / EUR<sup>1</sup>" -> "Early fee SEK / EUR"."""
    h = _SUPSUB_RE.sub(" ", cell_html or "")
    return _clean(_BR_RE.sub(" ", h))


_BILLED_RE = re.compile(
    r"(?i)\b(?:billed|charged|invoiced|payable|paid|prices?|fees?|rates?)\s+(?:are\s+|is\s+)?(?:in|in\s+the\s+currency\s+of)\s+"
    r"(?:the\s+)?([A-Z]{3}|euros?|pounds?(?:\s+sterling)?)\b")


def _billing_currency(after_text: str) -> Optional[str]:
    """Currency a note after the table says the fees are billed in ("Fees are billed in SEK")."""
    m = _BILLED_RE.search(after_text or "")
    if not m:
        return None
    tok = m.group(1)
    cur = money.normalize_currency(tok.upper() if len(tok) == 3 else tok)
    return cur if cur in money.KNOWN_CODES else None


_DUAL_SEP_RE = re.compile(r"\s*[/|]\s*")


def _dual_amounts(cell: str) -> List[money.Money]:
    """The amounts of a cell like "8 400 SEK / 795 EUR" (two different currencies joined
    by / or |), else []. A single-amount cell is not dual."""
    if not cell:
        return []
    found = [m for m in money.find_amounts(cell) if m.currency and m.high is None]
    if len(found) < 2 or len({m.currency for m in found}) < 2:
        return []
    for a, b in zip(found, found[1:]):
        if not _DUAL_SEP_RE.fullmatch(cell[a.span[1]:b.span[0]]):
            return []
    return found


_CODE_LIST_RE = re.compile(r"\b(?:" + "|".join(sorted(money.KNOWN_CODES, key=len, reverse=True)) + r")\b(?:\s*[/|]\s*\b(?:"
                           + "|".join(sorted(money.KNOWN_CODES, key=len, reverse=True)) + r")\b)*")


_CELL_LEFTOVER_RE = re.compile(
    r"(?i)[\s*+\u2020\u2021]*(?:\(?\s*(?:\+|plus|excl\.?|incl\.?|ex\.?|inc\.?)?\s*(?:vat|tax)\s*\)?)?[\s*+\u2020\u2021]*")


def _cell_money(cell: str, allow_zero: bool = False) -> Optional[money.Money]:
    """The single price a table cell holds ('1 200,00', '550.00', '1.500 EUR', '£1,234.50',
    'S$465') or None. Ranges, labels with prose, zero and implausible amounts are not prices."""
    if not cell:
        return None
    m = money.parse_amount(cell)
    if m is None or m.high is not None:
        return None
    leftover = cell[:m.span[0]] + cell[m.span[1]:]
    if not _CELL_LEFTOVER_RE.fullmatch(leftover):
        return None
    if m.amount == 0 and allow_zero:
        return m            # pricing step only: a mapped fee table's "£0" row (free for students, LMIC members)
    if not (m.amount > 0 and money.plausible(m.amount, m.currency)):
        return None
    return m


def _parse_price(cell: str) -> Optional[float]:
    """Parse "1 200,00", "550.00", "1.500 EUR", "50", "£1,234.50" -> float (None if not a price)."""
    m = _cell_money(cell)
    return m.amount if m else None


def _detect_currency(context: str, default: str = "") -> str:
    """Given a section heading + nearby text, the currency it EVIDENCES, else `default`
    (which is empty unless the caller passes one deliberately)."""
    return _currency_hint(context) or default


def _currency_hint(context: str) -> Optional[str]:
    return money.detect_currency(context)


def _cells_currency(cell_texts: List[str]) -> Optional[str]:
    """Currency written in the price cells themselves ('550 EUR', '£120',
    '$1,295', 'S$465'), by majority. IUSTI 2026 (2026-10-14): the only EUR marker on
    the page was the cell suffix, beyond the heading/first-800-chars window,
    so the remediator dropped a complete 16-tier grid as 'unknown currency'."""
    votes: Dict[str, int] = {}
    for t in cell_texts:
        if not t:
            continue
        m = money.parse_amount(t)
        if m is None or not m.currency or m.high is not None:
            continue
        votes[m.currency] = votes.get(m.currency, 0) + 1
    if not votes:
        return None
    return max(votes, key=votes.get)


def _preceding_heading(html: str, table_start: int) -> Optional[str]:
    """Return the LAST <h2>/<h3>/<h4> BEFORE table_start whose text
    contains a fee-related keyword. CTA-style headings ("register
    HERE") are skipped so extractors don't use them as tier prefixes.
    """
    head_slice = html[max(0, table_start - 4000):table_start]
    matches = list(re.finditer(
        r"<h[234][^>]*>(.*?)</h[234]>", head_slice, re.DOTALL | re.I,
    ))
    for m in reversed(matches):
        c = _clean(m.group(1))
        if any(tok in c.lower() for tok in FEE_HEADING_TOKENS):
            return c
    return None


def _table_has_fee_header_row(table_html: str) -> bool:
    """Some tables don't have a preceding H2/H3 — the fee header lives
    inside row 1 ("Registration Fees | Regular Rate (EUR)")."""
    return bool(re.search(
        r"(?i)(registration\s+fees?|regular\s+rate|course\s+package|"
        r"fee\s+schedule|pricing\s+category)",
        table_html,
    ))


_COL_HEADER_RE = re.compile(
    r"(?i)\b(?:early|regular|standard|late|on-?site|advance|member|non-?member|until|from|before|after|"
    r"deadline|student|resident|trainee|delegate|bird|rate|fee|price|virtual|in[- ]?person|online|day|ticket)\b")
_MONTH_NAME_RE = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
                  r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)")
_COL_DEADLINE_RE = re.compile(
    rf"(?i)(?:until|by|before|through|up to|ends?|closes?)\s+(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_NAME_RE})\.?,?\s+(20\d\d)"
    rf"|(?:until|by|before|through|up to|ends?|closes?)\s+({_MONTH_NAME_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d\d)")
_MONTH_NUM = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

_DEADLINE_ROW_RE = re.compile(r"(?i)^\s*(?:dates?|deadlines?)\s*:?\s*$")
_DMY_RE = re.compile(rf"(?i)\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_NAME_RE})\.?,?\s+(20\d\d)\b")
_MDY_RE = re.compile(rf"(?i)\b({_MONTH_NAME_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(20\d\d)\b")


def _cell_date(text: str) -> Optional[str]:
    m = _DMY_RE.search(text or "")
    try:
        if m:
            return f"{int(m.group(3))}-{_MONTH_NUM[m.group(2)[:3].lower()]:02d}-{int(m.group(1)):02d}"
        m = _MDY_RE.search(text or "")
        if m:
            return f"{int(m.group(3))}-{_MONTH_NUM[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"
    except (KeyError, ValueError):
        pass
    return None




def _fee_columns(row_cells: List[List[str]]) -> Dict[int, Dict[str, Any]]:
    """{cell_index: {name, early, deadline}} when the first row is a header of
    >= 2 fee-timeframe / category columns and no price; else {}."""
    if not row_cells:
        return {}
    header = row_cells[0]
    if len(header) < 3 or any(_parse_price(c) is not None for c in header[1:] if c and not _COL_HEADER_RE.search(c)):
        return {}
    cols: Dict[int, Dict[str, Any]] = {}
    for k, text in enumerate(header):
        if k == 0 or not text or not _COL_HEADER_RE.search(text):
            continue
        text = _CODE_LIST_RE.sub(" ", text)          # "Early fee SEK / EUR" -> "Early fee"
        text = re.sub(r"\s+", " ", text).strip()
        name = re.split(r"(?i)\s+(?:until|from|by|before|through|up to|after|starting)\b", text, 1)[0]
        name = re.sub(r"\s*\(.*?\)\s*$", "", name).strip(" :-–")[:40] or text[:40]
        deadline = None
        m = _COL_DEADLINE_RE.search(text)
        if m:
            try:
                if m.group(1):
                    deadline = f"{int(m.group(3))}-{_MONTH_NUM[m.group(2)[:3].lower()]:02d}-{int(m.group(1)):02d}"
                else:
                    deadline = f"{int(m.group(6))}-{_MONTH_NUM[m.group(4)[:3].lower()]:02d}-{int(m.group(5)):02d}"
            except (KeyError, ValueError):
                deadline = None
        cols[k] = {"name": name.title() if name.isupper() else name,
                   "early": bool(re.search(r"(?i)early|advance", text)), "deadline": deadline}
    return cols if len(cols) >= 2 else {}


def parse_pricing_tables(
    html: str,
    *,
    default_currency: str = "",
    max_tiers: int = 60,
    allow_zero: bool = False,
    plain_fallback: bool = True,
) -> List[Dict[str, Any]]:
    """Extract pricing tiers from any HTML page that renders fees as
    <table> rows under a fee-related heading.

    Composite labels: "<Heading> · <Category>" so the frontend's tabbed
    PricingTable can group by section (Registration / Course Package
    Fee / etc.).

    Returns a list of dicts ready for pricing_tiers insertion:
        {tier_label, price_gbp, currency, is_early_bird, early_bird_deadline}

    `allow_zero` (pricing step only, default off): a £0 cell in a fee table is kept as a free tier. Every other caller
    keeps the old rule (zero is not a price: the Oct 2026 "Free" mix-ups).
    """
    if not html:
        return []
    tiers: List[Dict[str, Any]] = []
    captions: Dict[int, str] = {}
    skipped_unsafe = False   # a fee table this parser refused (no currency, misaligned grid): never re-read by the fallback
    for table_no, m in enumerate(re.finditer(r"<table[^>]*>(.*?)</table>", html, re.DOTALL), 1):
        table_html = m.group(1)
        captions[table_no] = _line_above(html, m.start())
        heading = _preceding_heading(html, m.start())
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", table_html, re.DOTALL)
        row_cells = [[_cell_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.DOTALL)] for row in rows]
        # Dry-run round 2 (19 Dec 2026): a one-cell title row spanning the table ("RCP member and fellow" over
        # "Rate | In person ticket (2 days) | Online ticket") is the table's title, not its header: without this the
        # grid header was never found and only the LAST price of each row was kept (RCP Medicine 2027 lost every
        # in-person price). The title joins the labels so member and non-member tables stay apart.
        title = None
        if (len(row_cells) > 2 and len(row_cells[0]) == 1 and row_cells[0][0]
                and _parse_price(row_cells[0][0]) is None and len(row_cells[1]) >= 3):
            title = row_cells[0][0][:60]
            row_cells = row_cells[1:]
            if title and not heading:
                heading = title
            elif title:
                heading = f"{heading} · {title}"
        # a fee table needs a fee heading, a fee header row, or (round 2) a title row over a fee-column header
        if not heading and not _table_has_fee_header_row(table_html):
            continue
        if title and heading == title and not _fee_columns(row_cells) and not _table_has_fee_header_row(table_html):
            continue

        # Detect currency from heading + first 800 chars of table (may
        # contain "(EUR)" after column header), else from the cells.
        all_cells = [c for cells in row_cells for c in cells[1:]]
        dual = [d for d in (_dual_amounts(c) for c in all_cells) if d]
        if dual:
            # Dual-currency grid ("8 400 SEK / 795 EUR"): ONE currency for the whole table -
            # the one a "billed in <CUR>" note after the table names, else the first in the cell.
            after = _clean(html[m.end():m.end() + 1500])
            currency = _billing_currency(after) or dual[0][0].currency
            if not any(currency == d.currency for d in dual[0]):
                currency = dual[0][0].currency
        else:
            currency_ctx = (heading or "") + " " + table_html[:800]
            currency = (_currency_hint(currency_ctx)
                        or _cells_currency(all_cells)
                        or default_currency)
        if not currency:
            logger.warning(
                f"pricing_tables: fee table under {heading!r} has no detectable currency "
                f"(no code/symbol in heading, table text or price cells) - dropped, not defaulted")
            skipped_unsafe = True
            continue

        # Column headers of a fee GRID (Early / Regular / Late, Member /
        # Non-member ...): one tier per price cell, labelled with its column,
        # early-bird flag + deadline from the column text. A table with a
        # single price column keeps the old last-cell behaviour.
        columns = _fee_columns(row_cells)
        if columns and not _header_aligned(row_cells):
            logger.warning(
                f"pricing_tables: fee grid under {heading!r} has a header of {len(row_cells[0])} cells over body rows of "
                f"{_modal_body_len(row_cells)} (colspan / rowspan): columns cannot be aligned - table skipped")
            skipped_unsafe = True
            continue
        grid_id = f"table-{table_no}"
        # "Dates | DEADLINE 15 DEC 2026 | ..." row: the early column's deadline.
        if columns:
            for cells in row_cells[1:]:
                if cells and _DEADLINE_ROW_RE.match(cells[0] or ""):
                    for k, col in columns.items():
                        d = _cell_date(cells[k]) if k < len(cells) else None
                        if d and col["early"] and not col["deadline"]:
                            col["deadline"] = d
                    break
        grid_label = bool(columns) and bool(dual)

        def _price(cell: str) -> Tuple[Optional[float], str]:
            """(amount, currency) of one price cell. VP1: each cell is read on its own, with its own currency (prefix or
            suffix); a cell that names a different currency unambiguously keeps it, a bare number / '$' takes the
            table's."""
            for d in _dual_amounts(cell):
                if d.currency == currency:
                    return (d.amount if d.amount > 0 and money.plausible(d.amount, d.currency) else None), currency
            m = _cell_money(cell, allow_zero)
            if m is None:
                return None, currency
            own = money.explicit_currency(cell) if (m.currency and m.currency != currency) else None
            return m.amount, (own if (own and own == m.currency) else currency)

        for cells in row_cells:
            if len(cells) < 2:
                continue
            label = cells[0]
            if not label:
                continue
            # Skip label-only rows (header row is: "Category | Rate")
            if label.lower() in {"category", "type", "rate", "amount",
                                  "price", "cost", "fee"}:
                continue
            if _DEADLINE_ROW_RE.match(label):
                continue
            section = f"{heading} · {label}"[:120] if (heading and not grid_label) else label[:120]
            if columns:
                for k, col in columns.items():
                    if k >= len(cells):
                        continue
                    p, p_cur = _price(cells[k]) if cells[k] else (None, currency)
                    if p is None:
                        continue
                    tier_label = f"{section} · {col['name']}"[:120]
                    tiers.append({
                        "tier_label": tier_label,
                        "price_gbp": p,
                        "currency": p_cur,
                        "is_early_bird": col["early"] or bool(re.search(r"(?i)early[- ]?bird|super early", label)),
                        "early_bird_deadline": col["deadline"],
                        # grid metadata (fee_rules.check_grid): finalised after the dedupe below
                        "_grid_id": grid_id,
                        "_grid_cols": len(columns),
                        "_grid_row_label": label if _norm(label) in _norm(tier_label) else tier_label,
                        "_grid_col_label": col["name"],
                    })
                continue
            # Try LAST cell first (typical price column), then walk left
            price: Optional[float] = None
            price_cur = currency
            for cell_text in reversed(cells[1:]):
                if not cell_text:
                    continue
                p, p_cur = _price(cell_text)
                if p is not None:
                    price, price_cur = p, p_cur
                    break
            if price is None:
                continue
            tiers.append({
                "tier_label": section,
                "price_gbp": price,
                "currency": price_cur,
                "is_early_bird": bool(re.search(
                    r"(?i)early[- ]?bird|super early", label
                )),
                "early_bird_deadline": None,
            })
        for t in tiers:
            t.setdefault("_table_no", table_no)
        if len(tiers) >= max_tiers:
            break
    _caption_clashes(tiers, captions)
    # Dedupe by (label, price)
    seen: set = set()
    out: List[Dict[str, Any]] = []
    for t in tiers:
        if is_centre_charge_text(t["tier_label"]):
            logger.info("pricing_tables: centre-charge tier dropped")
            continue
        key = (t["tier_label"], t["price_gbp"])
        if key in seen:
            continue
        seen.add(key)
        out.append(t)
    for t in out:
        t.pop("_table_no", None)
    _finish_grids(out)
    if not out and plain_fallback and not skipped_unsafe:
        out = _plain_fallback(html, allow_zero)
    return out


# ---- dry-run branch (pricing/dryrun-unified, 18 Dec 2026): the new method's table reader inside the shared parser ----

def _line_above(html: str, pos: int) -> str:
    """The last short line of text just above a table (its caption: 'Early bird registration rates: valid until ...',
    'Lectures and workshops (10-11 May 2027)'); text after a colon dropped; '' when that line is prose or a price."""
    before = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html[max(0, pos - 1500):pos])
    before = re.split(r"(?is)</table>", before)[-1]
    lines = [_clean(x) for x in re.split(r"(?i)<(?:br|/p|/h\d|/div|/li|/strong|/caption)\b[^>]*>", before)]
    lines = [x for x in lines if x]
    if not lines:
        return ""
    cap = re.split(r":\s", lines[-1] + " ", maxsplit=1)[0].strip(" :")
    if not cap or len(cap) > 70 or cap.endswith("?") or _parse_price(cap) is not None:
        return ""
    return cap


def _caption_clashes(tiers: List[Dict[str, Any]], captions: Dict[int, str]) -> None:
    """Two tables giving one label two prices (early-bird and standard tables, in-person and virtual): each such tier
    gets its own table's caption in front, when the captions tell the tables apart. Labels that do not clash are left
    exactly as before."""
    prices: Dict[str, set] = {}
    for t in tiers:
        prices.setdefault(t["tier_label"].lower(), set()).add((t["price_gbp"], t.get("currency"), t.get("_table_no")))
    for t in tiers:
        got = prices.get(t["tier_label"].lower()) or set()
        tables = {x[2] for x in got}
        if len({(x[0], x[1]) for x in got}) < 2 or len(tables) < 2:
            continue
        caps = {captions.get(n, "") for n in tables}
        cap = captions.get(t.get("_table_no"), "")
        if cap and "" not in caps and len(caps) == len(tables):
            t["tier_label"] = f"{cap} · {t['tier_label']}"[:120]
            if re.search(r"(?i)early", cap):
                t["is_early_bird"] = True


def _plain_fallback(html: str, allow_zero: bool) -> List[Dict[str, Any]]:
    """Plain price tables with no fee heading (row label + column heading + caption), as the pricing step reads them.
    Refused (nothing) when a hidden tab holds price tables or one label gets two prices."""
    try:
        from extractors import pricing_step
        tiers = pricing_step._plain_price_tables(html, None)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"pricing_tables: plain table fallback failed ({type(e).__name__})")
        return []
    return [t for t in tiers if allow_zero or (t.get("price_gbp") or 0) > 0]


def _norm(label: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (label or "").lower())).strip()


def _modal_body_len(row_cells: List[List[str]]) -> int:
    """The most common cell count among the body rows that carry a price (0 when none)."""
    counts: Dict[int, int] = {}
    for cells in row_cells[1:]:
        if len(cells) >= 2 and any(_parse_price(c) is not None for c in cells[1:] if c):
            counts[len(cells)] = counts.get(len(cells), 0) + 1
    return max(counts, key=lambda n: (counts[n], n)) if counts else 0


def _header_aligned(row_cells: List[List[str]]) -> bool:
    """A grid's column indexes are read off the header row; a header whose cell count differs from the body rows'
    (colspan / rowspan) shifts every column, so such a table is not read (Brief F item 2: the ESMO label shift)."""
    modal = _modal_body_len(row_cells)
    return modal == 0 or len(row_cells[0]) == modal


def _finish_grids(tiers: List[Dict[str, Any]]) -> None:
    """Set `_grid_rows` / `_grid_row` on every grid tier: rows are the distinct row labels that survived the dedupe, in
    page order (so a duplicated row can never make the declared count disagree with the labels)."""
    order: Dict[str, List[str]] = {}
    for t in tiers:
        gid = t.get("_grid_id")
        if not gid:
            continue
        labels = order.setdefault(gid, [])
        key = _norm(t["_grid_row_label"])
        if key not in labels:
            labels.append(key)
    for t in tiers:
        gid = t.get("_grid_id")
        if gid:
            t["_grid_rows"] = len(order[gid])
            t["_grid_row"] = order[gid].index(_norm(t["_grid_row_label"]))


def html_has_pricing_tables(html: str) -> bool:
    """Cheap check for the audit: does this HTML contain at least one
    plain-number table under a fee-related heading? Returns True if
    at least 2 tiers WOULD be parsed. Used to escalate a MISSING
    verdict when the extractor emitted 0 tiers."""
    return len(parse_pricing_tables(html, max_tiers=3)) >= 2
