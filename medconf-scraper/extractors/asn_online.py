"""ASN Kidney Week (asn-online.org): single-congress family subclass.

Hooks: year-specific sub-pages (register-overview.aspx, important-dates.aspx) are linked from the landing page,
fees are <h4>program + <table> (Early | Standard | Onsite) blocks, and the Important Dates table lists the
date BEFORE its label (the family's key-date reader pairs them the other way round).

After one Kidney Week the landing page stays about it and names the next one in a single sentence: "Kidney Week 2027 will
be held October 27-31, 2027 at the San Diego Convention Center in San Diego, CA." That sentence is then the edition: its
dates and place are the only ones used, and the register / important-dates pages are read only when their address carries
the same year (until 22 Dec 2026 the 2027 row was given a certificate download date, Denver and the 2026 fees).
"""
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from . import event_site
from .single_congress import SingleCongressExtractor, find_dates, html_lines

_NEXT_RE = re.compile(r"\bKidney Week (20\d\d) will be held (?:on |from )?([A-Z][a-z]+ \d{1,2}[^.]{0,30}?20\d\d),? (?:at (?:the )?([A-Z][^.]{3,80}?) )?"
                      r"in ([A-Z][A-Za-z .'-]{1,40}), ([A-Z]{2})\b")


def next_edition(lines: List[str]) -> Optional[Dict[str, Any]]:
    """The next Kidney Week from ASN's own sentence: {year, start, end, venue, city, state, said}, or None."""
    for ln in lines:
        m = _NEXT_RE.search(ln)
        span = [d for d in find_dates(m.group(2), date.today()) if d["range"]] if m else []
        if len(span) == 1 and span[0]["start"][:4] == m.group(1) and span[0]["end"] >= date.today().isoformat():
            return {"year": int(m.group(1)), "start": span[0]["start"], "end": span[0]["end"], "venue": m.group(3), "city": m.group(4),
                    "state": m.group(5), "said": m.group(0)}
    return None


def _txt(frag: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", frag).replace("&amp;", "&").replace("&nbsp;", " ")).strip()


def _parse_date(s: str, year: int) -> Optional[date]:
    m = re.search(r"([A-Z][a-z]+)\.? (\d{1,2})(?:,? (20\d\d))?", s)
    if not m:
        return None
    try:
        return datetime.strptime(f"{m.group(1)[:3]} {m.group(2)} {m.group(3) or year}", "%b %d %Y").date()
    except ValueError:
        return None


class AsnOnlineExtractor(SingleCongressExtractor):
    SOURCE_TYPE = "single_congress"

    HOME_URL = "https://www.asn-online.org/education/kidneyweek/"
    SOCIETY = "ASN"
    EVENT_NAME = "ASN Kidney Week"
    DEFAULT_SPECIALTY = "Nephrology"
    DEFAULT_CURRENCY = "USD"
    _between = False

    def _edition_from(self, url, html):
        ed = super()._edition_from(url, html)
        if ed and ed["end"] != ed["start"]:
            return ed                                     # Kidney Week runs for days: a single date on the page is a deadline
        nxt = next_edition(html_lines(html))
        return {"start": nxt["start"], "end": nxt["end"], "year": nxt["year"], "url": url, "source": "next-edition sentence"} if nxt else None

    def _discover(self, html, base, want_re, bad_re):
        if self._between:
            return []                                     # the menus lead to the Kidney Week that is over
        return [u for u in super()._discover(html, base, want_re, bad_re) if self._this_edition(u)]

    def _this_edition(self, url: str) -> bool:
        years = re.findall(r"(?<!\d)20\d\d(?!\d)", url)
        return not years or str(self._year) in years

    def detail_from_html(self, html, url, shell, llm_call):
        self._year = int(shell.get("edition_year") or (shell.get("start_date") or "0000")[:4])

        def link(rx):
            m = next((m for m in re.finditer(r'href="([^"]*' + rx + r'[^"]*)"', html) if self._this_edition(m.group(1))), None)
            return urljoin(url, m.group(1)) if m else None
        reg, dates = link(r"register-overview\.aspx"), link(r"important-dates\.aspx")
        self.REG_URLS = (reg,) if reg else ()
        self.ABSTRACT_URLS = (dates,) if dates else ()
        nxt = next_edition(html_lines(html))
        event_site.own_verdict(self, event_site.FeeRead([], event_site.NONE))
        self._between = bool(nxt and nxt["year"] == self._year)
        if not self._between:
            return super().detail_from_html(html, url, shell, llm_call)
        # between editions: everything else on the page is about the Kidney Week that is over
        if not reg:
            event_site.own_verdict(self, event_site.FeeRead([], event_site.OTHER_EDITION))
        self.DISCOVERY_ENABLED = False
        out = super().detail_from_html(html, url, shell, llm_call)
        out.update(city=nxt["city"], region="United States", event_format="in_person")
        out.pop("venue_name", None)
        out.pop("description", None)
        if nxt["venue"]:
            out["venue_name"] = nxt["venue"]
        if not reg:
            out.pop("pricing_tiers", None)
        if not dates:
            for k in ("abstract_deadline", "abstract_deadline_note"):
                out.pop(k, None)
            out.update(abstract_open=False, abstract_deadline_note=f"Abstract dates for {self._year} not published yet")
        event_site.give_evidence(out, url, "own_page", nxt["said"] + ".\nVenue: " + ", ".join(
            x for x in (nxt["venue"], nxt["city"], "United States") if x))
        return out

    def fees_from_pages(self, pages: Dict[str, str], year: int) -> List[Dict[str, Any]]:
        tiers: List[Dict[str, Any]] = []
        for html in pages.values():
            if "Registration Type" not in html:
                continue
            text = _txt(html)
            deadlines = {}
            for col, rx in (("Early", r"Early Registration Rate Deadline:\s*([A-Z][a-z]+ \d{1,2}, 20\d\d)"),
                            ("Standard", r"Standard Registration Rate Deadline:\s*([A-Z][a-z]+ \d{1,2}, 20\d\d)")):
                m = re.search(rx, text)
                if m:
                    deadlines[col] = _parse_date(m.group(1), year)
            for blk in re.finditer(r"(?is)<h4[^>]*>(.*?)</h4>(.*?)(?=<h4|\Z)", html):
                prog, rest = _txt(blk.group(1)), blk.group(2)
                tb = re.search(r"(?is)<table.*?</table>", rest)
                if not tb:
                    continue
                rows = re.findall(r"(?is)<tr.*?</tr>", tb.group(0))
                heads = [_txt(c) for c in re.findall(r"(?is)<th[^>]*>(.*?)</th>", rows[0])][1:]
                for tr in rows:
                    cells = [_txt(c) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", tr)]
                    if len(cells) < 2:
                        continue
                    label = re.sub(r"\s*\([^)]*\)", "", cells[0]).strip()
                    for h, c in zip(heads, cells[1:]):
                        pm = re.fullmatch(r"\$\s?([\d,]+)", c)
                        if not pm:
                            continue
                        d = deadlines.get(h) if h == "Early" else None
                        tiers.append({"tier_label": f"{prog} · {label} · {h}", "price_gbp": float(pm.group(1).replace(",", "")), "currency": "USD",
                                      "is_early_bird": h == "Early", "early_bird_deadline": d.isoformat() if d else None})
            break
        return tiers

    def apply_abstracts(self, out, pages, shell):
        today = date.today()
        closes: List[date] = []
        opens_future = False
        for html in pages.values():
            lines = html_lines(html)
            for i, l in enumerate(lines[:-1]):
                d = _parse_date(l, today.year) if re.match(r"^[A-Z][a-z]+day,? [A-Z][a-z]+ \d{1,2}", l) else None
                if not d:
                    continue
                lab = lines[i + 1]
                if re.search(r"abstract", lab, re.I):
                    if re.search(r"closes", lab, re.I):
                        closes.append(d)
                    elif re.search(r"opens", lab, re.I) and d > today:
                        opens_future = True
        if closes:
            fut = sorted(c for c in closes if c >= today)
            dl = fut[0] if fut else max(closes)
            out["abstract_open"] = bool(fut) and not opens_future
            out["abstract_deadline"] = dl.isoformat()
            return
        super().apply_abstracts(out, pages, shell)
