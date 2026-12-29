"""Masterlist v2, European societies: congresses with a site of their own and a ticket table by booking date."""
import re
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import links
from .main_list_3 import about, days
from .society_reader import SocietyReader, day_in, phase, tables, whole
from .world_societies import mark, place
from .world_societies_2 import after

_WHEN = re.compile(r"(?i)^(?:up to|until|till|before|by|from|as of|after)\b")


# ---- one ticket table, several booking periods ---------------------------------------------------------------------------
def amount(cell: str, currency: str) -> Optional[float]:
    """One price: "\u20ac 1 080", "EUR 435", "500 \u20ac (413 \u20ac excl. VAT)" (what is paid), "\u20ac free", "Complimentary"."""
    text = re.sub(r"\([^()]*excl[^()]*VAT\)", "", plain(cell), flags=re.I).strip(" *")
    if re.fullmatch(r"(?i)(?:\u20ac ?|EUR ?)?(?:free(?: of charge)?|complimentary)", text):
        return 0.0
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}\b)", "", text)
    text = re.sub(r"\b(\d{1,3})\.(\d{3})(?:,00)?(?!\d)", r"\1\2", text)                          # "1.000,00" as printed on the Continent
    got = event_site._price(text, currency)
    return got[0] if got and got[1] == currency else None


def period(cell: str, start: date, first: bool) -> Tuple[str, bool, Optional[str]]:
    """A price column: "Early (until 19 May*)", "Late Registration from 22 April"; or days alone: "Until 5 May 2027" (the first is the early price)."""
    text = re.sub(r"\b(\d\d)\.(\d\d)\.(20\d\d)\b", lambda m: date(int(m[3]), int(m[2]), int(m[1])).strftime("%-d %B %Y"), plain(cell).replace("*", "").strip())
    if _WHEN.match(text) or re.match(r"\d", text):
        last = day_in(text, start) if first else None
        return text[:1].upper() + text[1:], first, last.isoformat() if last else None
    return phase(text, start)


def rate_table(table: str, start: date, currency: str = "EUR", vat: int = 0, group: str = "", skip: Optional[re.Pattern] = None,
               who: Callable[[str], str] = event_site.label) -> List[Dict[str, Any]]:
    """Every row of a table whose columns are booking periods, or nothing at all when one cell cannot be read. `vat`: the page
    prints its prices without it, and they are stored with it. `skip`: rows that are no ticket to this meeting."""
    rows = [r for r in event_site._grid(table) if any(plain(c) for c in r)]
    if len(rows) < 2:
        return []
    heads = [period(c, start, i == 0) for i, c in enumerate(rows[0][1:])]
    if not heads or len({h[0] for h in heads}) != len(heads) or not all(h[0] for h in heads):
        return []
    out = []
    for r in rows[1:]:
        if skip and skip.search(plain(r[0])):
            continue
        name = who(r[0])
        if len(r) != len(rows[0]) or not name:
            return []
        for cell, (when, early, last) in zip(r[1:], heads):
            if plain(cell) in ("", "-", "\u2013", "N/A"):
                continue
            price = amount(cell, currency)
            if price is None:
                return []
            out.append(tier([group, name, when, f"incl. {vat}% VAT" if vat and price else ""], round(price * (1 + vat / 100), 2), currency, early, last))
    return out


def rate_lines(lines: List[str], heads: Dict[str, Tuple[str, bool, Optional[str]]], currency: str = "EUR", group: str = "",
               names: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """The same table printed as blocks, one per booking period: a line of `heads`, then each ticket and its price on one or two lines."""
    out, head, name = [], None, ""
    for ln in lines:
        if ln in heads:
            head, name = heads[ln], ""
            continue
        both = re.fullmatch(r"(.+?) ((?:\u20ac|EUR) ?[\d.,]+|[\d.,]+ ?(?:\u20ac|EUR))", ln)
        who, price = (both[1], amount(both[2], currency)) if both else (name, amount(ln, currency))
        if price is not None and who and head:
            who = who.strip(" *")
            out.append(tier([group, (names or {}).get(who, who), head[0]], price, currency, head[1], head[2]))
            name = ""
        elif price is None:
            name = ln if head else ""
    return out
