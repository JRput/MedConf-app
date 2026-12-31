"""Ticket tables that an organiser publishes only as a picture, copied out by eye and tied to that exact picture.

A text recogniser gets these wrong too often (a footnote star beside a price, a table in three parts). So each picture was read
by eye once and its prices are written here under the picture's fingerprint. The nightly read opens the picture: the same file
gives these prices, a changed one gives none, the stored prices stay and the self-check says that the fees are a picture."""
from __future__ import annotations

import hashlib
import re
import time
from datetime import date
from typing import Any, Dict, List, Tuple
from urllib.parse import urljoin

import robots_gate
from logger import logger

from . import event_site

Row = Tuple[str, Tuple[float, ...]]
_EUFEMED = ("Early fee", "Regular fee", "Onsite fee")
_ICRS = ("Early bird", "Normal fee", "Late fee")
# fingerprint: (year of the event, last day of the first column, its columns, words for every label, rows)
PICTURES: Dict[str, Tuple[int, str, Tuple[str, ...], str, List[Row]]] = {
    # EUFEMED2027_Registration_fees_wide.png, read 31 December 2026. Left out: the workshop alone (an extra to the conference)
    "11a8bb3b48b85c75a4343e5559e2e9a5": (2027, "2026-12-15", _EUFEMED, "incl. VAT", [
        ("Conference + workshop \u00b7 EUFEMED Member", (790, 860, 1200)), ("Conference + workshop \u00b7 Non-member", (960, 1050, 1300)),
        ("Conference + workshop \u00b7 Junior scientist / clinician", (560, 590, 810)),
        ("Conference only \u00b7 EUFEMED Member", (550, 600, 900)), ("Conference only \u00b7 Non-member", (660, 720, 980)),
        ("Conference only \u00b7 Junior scientist / clinician", (320, 350, 590))]),
    # Reg-Fees-ICRS-2027-1-e1776685268544.png (World Congress, Rotterdam), read 31 December 2026
    "7f5db2e228f6c080794962a49ff0a1cc": (2027, "2027-01-15", _ICRS, "incl. 21% VAT", [
        ("Junior Members, Residents, Physician Assistants, Students & Physiotherapists", (415, 515, 565)), ("ICRS Members", (565, 665, 765)),
        ("Non-ICRS Members", (715, 815, 915)), ("Industry Associates", (815, 915, 1015))]),
    # Istanbul-Reg-Fee-1.png (Focus Meeting, Istanbul), read 31 December 2026
    "b9fa3c2c384f46d95b7aa926218edd51": (2027, "2027-05-15", _ICRS, "", [
        ("Junior Members, Residents, Students & Physician Assistants, Physiotherapists", (250, 325, 400)), ("ICRS Members", (350, 425, 500)),
        ("Non-ICRS Members", (500, 575, 650)), ("Industry Associates", (600, 700, 800))]),
}
_IMG_RE = re.compile(r"""(?i)<img\b[^>]*\bsrc=["']([^"']*(?:\bfees?\b|[-_]fees?[-_.])[^"'/]*\.(?:png|jpe?g|webp))["']""")


def _bytes(url: str) -> bytes:
    from safe_fetch import fetch_validated
    if not robots_gate.allowed(url):
        return b""
    verdict, _final, body, _enc, _status = fetch_validated(url, deadline=time.monotonic() + 30, max_bytes=5_000_000)
    return body if verdict == "ok" and body else b""


def tickets(html: str, url: str, start: date) -> List[Dict[str, Any]]:
    """The prices of the fee picture on this page, when it is one of PICTURES; else []."""
    for src in dict.fromkeys(_IMG_RE.findall(html)):
        known = PICTURES.get(hashlib.md5(_bytes(urljoin(url, src))).hexdigest())
        if known and known[0] == start.year:
            _year, last, heads, tail, rows = known
            return [event_site.tier([name, head, tail], price, "EUR", i == 0, last if i == 0 else None)
                    for name, prices in rows for i, (head, price) in enumerate(zip(heads, prices))]
        logger.warning(f"fee picture: not one read before, its prices are not taken ({src})")
    return []
