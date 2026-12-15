"""The shared pricing step (pricing fix, Dec 2026): follow a source's PricingMap, read its fees, nothing else.

`read_prices(pmap, page_html, page_url)` returns a PriceRead:
  tiers     tier dicts ready for the usual write path (tier_label, price_gbp, currency, is_early_bird,
            early_bird_deadline, evidence_url, evidence_identity)
  complete  True when the mapped place was read (an empty list then means "no prices there");
            False when it could not be read (fetch failed, link missing, format not read yet) - the caller keeps
            the stored prices
  pages     evidence.CapturedPage for every extra page read, so the data contract can quote the amounts
  notes     short audit lines for the run log

It never guesses: no link is followed and no document opened unless the map names it, and it writes only prices.
Never raises."""
from __future__ import annotations

import html as _html
import logging
import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional
from urllib.parse import urljoin, urlparse

from extractors.pricing_map import NOT_YET_READ, PricingMap

logger = logging.getLogger("medconf-scraper")

SECTION_MAX_CHARS = 60_000
FETCH_TIMEOUT_S = 20.0


@dataclass
class PriceRead:
    location: str
    tiers: List[dict] = field(default_factory=list)
    complete: bool = False
    pages: list = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def summary(self) -> dict:
        return {"location": self.location, "complete": self.complete, "tiers": len(self.tiers),
                "notes": self.notes[:6]}


def _default_fetch(url: str) -> Optional[str]:
    """Same fetch the sub-page follower uses (size / time capped, block pages refused), behind robots.txt."""
    try:
        import robots_gate
        if not robots_gate.allowed(url):
            logger.info(f"  pricing step: robots.txt disallows {url}")
            return None
    except Exception:  # noqa: BLE001 - robots check unavailable: be conservative
        return None
    from extractors import discovery
    return discovery._fetch_html(url, FETCH_TIMEOUT_S)


def _host(u: str) -> str:
    h = (urlparse(u or "").hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def _section_html(html: str, section: str) -> Optional[str]:
    """The HTML from the first element whose own text is `section` (a tab button, a heading, a panel title)."""
    pat = re.compile(r">\s*(?:<[^>]+>\s*)*" + re.escape(section).replace(r"\ ", r"\s+") + r"\s*(?:<[^>]+>\s*)*<",
                     re.I)
    m = pat.search(html or "")
    if not m:
        return None
    return html[m.start():m.start() + SECTION_MAX_CHARS]


def _anchors(html: str, base: str):
    for m in re.finditer(r"(?is)<a\b[^>]*\bhref\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", html or ""):
        text = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        yield urljoin(base, _html.unescape(m.group(1)).strip()), text


def _target_url(pmap: PricingMap, html: str, page_url: str) -> Optional[str]:
    base = f"{urlparse(page_url).scheme}://{urlparse(page_url).netloc}"
    for tpl in pmap.url_patterns:
        return tpl.format(url=page_url.rstrip("/"), base=base)
    wanted = [w.lower() for w in pmap.link_texts]
    for href, text in _anchors(html, page_url):
        if text.lower() in wanted and href.startswith(("http://", "https://")):
            return href.split("#")[0]
    return None


def _tables(html: str, pmap: PricingMap) -> List[dict]:
    from extractors.pricing_tables import parse_pricing_tables
    return parse_pricing_tables(html, default_currency=pmap.default_currency or "")


def _page_data(html: str, pmap: PricingMap) -> List[dict]:
    from extractors.wordpress_generic import json_ld_events, tiers_from_offers
    tiers: List[dict] = []
    for ev in json_ld_events(html):
        tiers.extend(tiers_from_offers(ev, pmap.default_currency or ""))
    return tiers


def _finish(tiers: List[dict], pmap: PricingMap, url: str, identity: str) -> List[dict]:
    out, seen = [], set()
    ignore = [w.lower() for w in pmap.ignore]
    for t in tiers or []:
        if not isinstance(t, dict):
            continue
        label = str(t.get("tier_label") or "")
        if any(w in label.lower() for w in ignore):
            continue
        for old, new in (pmap.label_map or {}).items():
            label = label.replace(old, new)
        t = dict(t, tier_label=label)
        if not t.get("currency"):
            continue                                   # never a price without its currency
        key = (label, t.get("price_gbp"), t.get("currency"))
        if key in seen:
            continue
        seen.add(key)
        t.setdefault("evidence_url", url)
        t.setdefault("evidence_identity", identity)
        out.append(t)
    return out


def read_prices(pmap: PricingMap, page_html: Optional[str], page_url: str,
                fetch: Optional[Callable[[str], Optional[str]]] = None) -> PriceRead:
    res = PriceRead(location=getattr(pmap, "location", "?"))
    try:
        return _read(pmap, page_html or "", page_url or "", fetch or _default_fetch, res)
    except Exception as e:  # noqa: BLE001
        res.tiers, res.complete = [], False
        res.notes.append(f"error: {type(e).__name__}: {str(e)[:120]}")
        logger.warning(f"  pricing step failed on {page_url}: {e}")
        return res


def _read(pmap: PricingMap, html: str, url: str, fetch, res: PriceRead) -> PriceRead:
    loc = pmap.location
    if loc == "none":
        res.complete = True
        res.notes.append("map: no prices on the event's own site")
        return res
    if loc in NOT_YET_READ:
        res.notes.append(f"map: {loc} reading not built yet; stored prices kept")
        return res
    if not html:
        res.notes.append("event page not read")
        return res
    if loc in ("page", "tab"):
        part = html
        if pmap.section:
            part = _section_html(html, pmap.section)
            if part is None:
                res.notes.append(f"section {pmap.section!r} not found on the page")
                return res
        raw = _page_data(part, pmap) if pmap.layout == "data" else _tables(part, pmap)
        res.tiers = _finish(raw, pmap, url, "own_page")
        res.complete = True
    elif loc == "page_data":
        res.tiers = _finish(_page_data(html, pmap), pmap, url, "own_page")
        res.complete = True
    elif loc == "subpage":
        target = _target_url(pmap, html, url)
        if not target:
            res.notes.append("mapped fee link not found on the event page")
            return res
        if _host(target) != _host(url):
            res.notes.append(f"mapped fee page {target} is on another site; not followed")
            return res
        body = fetch(target)
        if not body:
            res.notes.append(f"fee page {target} could not be read")
            return res
        part = body
        if pmap.section:
            part = _section_html(body, pmap.section)
            if part is None:
                res.notes.append(f"section {pmap.section!r} not found on {target}")
                return res
        raw = _page_data(part, pmap) if pmap.layout == "data" else _tables(part, pmap)
        res.tiers = _finish(raw, pmap, target, "strong")
        res.complete = True
        try:
            import evidence as _ev
            res.pages.append(_ev.CapturedPage(url=target, text=_ev.text_from_html(body), html=body))
        except Exception:  # noqa: BLE001
            pass
    res.notes.append(f"read {len(res.tiers)} price(s) from {loc}")
    return res
