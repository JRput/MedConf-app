# extractors/rsm.py
"""
Royal Society of Medicine — detail-page extractor.

RSM event detail pages have these reliable structural patterns we exploit:
  - Pricing table: <table class="m-price-table"> nested inside
                   <details> (role accordion) inside .o-tabs__tab (Member tab).
  - Each price cell: <div class="m-price-table__item"> with text "£N.NN"
                     and <small class="m-price-table__label"> for the line item.
  - Tabs: Member / Non-Member, distinguished by .o-tabs__tab position
                     and the tab navigation links.
  - Venue: typically "Location" + address block in a sidebar / sticky aside.
  - Online events: page text contains "online" / "webinar" with no physical venue.
  - CPD: phrasing like "X CPD points" appears in the agenda or programme summary.

Description + specialty still use the LLM (kept small; ~2K token prompt).
"""

import json
import re
from typing import Dict, Any, Optional, Callable, List
from playwright.sync_api import Page

from .base import BaseExtractor
from .specialty_classifier import classify_specialty
from .abstract_classifier import extract_abstract_info
from logger import logger


# RSM event URLs are /events/<specialty-group>/<year>/<code>/. Most groups
# are real medical specialties (cardiology, urology, paediatrics-and-child-
# health, geriatrics-and-gerontology, …). A few are non-clinical: library
# tours, wine-tasting club nights, senior-fellows social outings. Map the
# non-clinical ones to a stable label; leave real specialties for the
# specialty_classifier to canonicalise.
_RSM_URL_SPECIALTY_MAP = {
    "library": "General",
    "club": "General",
    "senior-fellows-forum": "General",
    "students": "General",
    "history-of-medicine-and-health": "General",
}


def _rsm_specialty_from_url(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    # Match the specialty-group slug (segment after /events/)
    m = re.search(r"/events/([a-z0-9\-]+)/", url)
    if not m:
        return None
    slug = m.group(1)
    if slug in _RSM_URL_SPECIALTY_MAP:
        return _RSM_URL_SPECIALTY_MAP[slug]
    # Title-case the slug words as a last-resort readable label
    return " ".join(w.capitalize() for w in slug.split("-"))


# Known UK venue → city map for cases where the extractor's venue-block
# splitter fails to detect a city separately (single-word venues like
# "The Buckingham Palace" or "Salen" that get treated as the venue name).
_UK_VENUE_CITIES = {
    "buckingham palace": "London",
    "the buckingham palace": "London",
    "royal albert hall": "London",
    "the shard": "London",
    "houses of parliament": "London",
    "salen": "Salen",  # Ardnamurchan, Scotland — treat venue as city
}


class RSMExtractor(BaseExtractor):

    SOURCE_TYPE = "listing"

    def extract_detail(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        result: Dict[str, Any] = {}

        # --- 1. Pricing tiers (deterministic HTML parsing) ---
        result["pricing_tiers"] = self._extract_pricing(page)
        if result["pricing_tiers"]:
            # The price tables put each category in a column heading or a tab (often a hidden 'Non - Member' tab), so
            # in the page text a price can sit 4+ lines below its heading and the data contract cannot pair them
            # (18 Dec: 'Non-Member · Other HCPs £105' / 'Student £55' refused). The DOM walk read each price from its
            # own cell with that cell's tab / role / column: given as this extractor's structured read of the page.
            result["_evidence_texts"] = [{
                "url": getattr(page, "url", "") or shell.get("source_url") or "", "identity": "own_page",
                "kind": "structured", "text": self.pricing_evidence_text(result["pricing_tiers"])}]

        # --- 2. Venue / location / format (deterministic with regex fallbacks) ---
        venue_info = self._extract_venue(page)
        result.update(venue_info)

        # --- 3. CPD points (regex) ---
        result["cpd_points"], result["cpd_accredited"] = self._extract_cpd(page)

        # --- 4. End date for multi-day events (regex) ---
        end_date = self._extract_end_date(page, shell)
        if end_date:
            result["end_date"] = end_date

        # --- 5. Abstract / poster submission info (deterministic — no LLM) ---
        page_text = page.evaluate("() => document.body.textContent || ''")
        is_open, deadline = extract_abstract_info(page_text)
        result["abstract_open"] = is_open
        result["abstract_deadline"] = deadline.isoformat() if deadline else None

        # --- 6. Description + specialty (LLM — small prompt) ---
        soft = self._extract_soft_fields(page, shell, llm_call)
        result.update(soft)

        return result

    # ------------------------------------------------------------------ #
    # Pricing — handles BOTH layouts RSM uses across event types
    # ------------------------------------------------------------------ #
    def _extract_pricing(self, page: Page) -> List[Dict[str, Any]]:
        """
        Walk every .m-price-table in the page DOM. RSM uses TWO different
        internal layouts depending on event type:

          Layout A — multi-day events (e.g. Trauma Symposium):
            <td>
              <div class="m-price-table__item">£0<small class="__label">Day 1</small></div>
              <div class="m-price-table__item">£35.75<small class="__label">Lunch</small></div>
            </td>
            (Headers = Day 1 / Day 2; line items = Day fee, Lunch, Dinner, etc.)

          Layout B — single-fee events (e.g. Cybersecurity, Stevens Lecture):
            <td data-th="RSM Associate">£0.00</td>
            <td data-th="RSM Fellow">£0.00</td>
            (Headers = role names; one price per role; NO __item wrappers)

        For each table, we determine tab + role context and extract every price.
        """
        try:
            raw = page.evaluate("""() => {
                const tables = Array.from(document.querySelectorAll('.m-price-table'));
                return tables.map(t => {
                    // Role context: nearest <details><summary>. None for Layout B
                    // because the role is encoded per-column instead.
                    const detailsAnc = t.closest('details');
                    const accordionRole = detailsAnc?.querySelector('summary')?.textContent.trim() || null;

                    // Tab context: nearest .o-tabs__tab; map back to its tab-link
                    const tabAnc = t.closest('.o-tabs__tab');
                    let tabName = null;
                    if (tabAnc) {
                        const tabsContainer = tabAnc.closest('.o-tabs');
                        if (tabsContainer) {
                            const tabLinks = Array.from(tabsContainer.querySelectorAll('.o-tabs__link, [role="tab"], button'));
                            for (const link of tabLinks) {
                                if (link.getAttribute('aria-controls') === tabAnc.id) {
                                    tabName = link.textContent.trim();
                                    break;
                                }
                            }
                            if (!tabName) {
                                const allTabs = Array.from(tabsContainer.querySelectorAll('.o-tabs__tab'));
                                const idx = allTabs.indexOf(tabAnc);
                                tabName = idx === 0 ? 'Member' : (idx === 1 ? 'Non-Member' : `Tab${idx}`);
                            }
                        }
                    }

                    const headers = Array.from(t.querySelectorAll('thead th')).map(th => th.textContent.trim());

                    // --- Layout A: items wrapped in .m-price-table__item ---
                    const itemsA = Array.from(t.querySelectorAll('.m-price-table__item')).map(item => {
                        const labelEl = item.querySelector('.m-price-table__label');
                        const label = labelEl ? labelEl.textContent.replace(/\\s+/g, ' ').trim() : '';
                        let priceText = item.textContent.replace(/\\s+/g, ' ').trim();
                        if (label) priceText = priceText.replace(label, '').trim();
                        const td = item.closest('td');
                        let columnIdx = null;
                        if (td) {
                            const tr = td.parentElement;
                            columnIdx = Array.from(tr.children).indexOf(td);
                        }
                        return {
                            layout: 'A',
                            price_text: priceText,
                            label,
                            columnHeader: columnIdx !== null ? (headers[columnIdx] || '') : ''
                        };
                    });

                    // --- Layout B: <td data-th="RoleName">£X</td> directly ---
                    let itemsB = [];
                    if (itemsA.length === 0) {
                        itemsB = Array.from(t.querySelectorAll('tbody td')).map(td => {
                            const role = td.getAttribute('data-th') || '';
                            const text = td.textContent.replace(/\\s+/g, ' ').trim();
                            return {
                                layout: 'B',
                                price_text: text,
                                label: role,                    // role IS the line-item label here
                                columnHeader: role,
                            };
                        }).filter(it => it.label);
                    }

                    // Section heading: 'Tickets (In Person)' / 'Tickets (Virtual)' when the page sells both.
                    const sectionTitle = t.closest('section.o-section')?.querySelector('.o-section__title')
                        ?.textContent.replace(/\\s+/g, ' ').trim() || null;

                    return {
                        accordionRole,
                        tabName,
                        sectionTitle,
                        layoutDetected: itemsA.length > 0 ? 'A' : (itemsB.length > 0 ? 'B' : 'empty'),
                        items: itemsA.length > 0 ? itemsA : itemsB,
                    };
                });
            }""")
        except Exception as e:
            logger.warning(f"RSM pricing extraction failed: {e}")
            return []

        return self._tiers_from_tables(raw)

    # "Lunch (optional)" / "Dinner" line items sit beside the day fees in RSM's price tables: optional extras, not tickets
    # (18 Dec 2026: stored as fees on every multi-day event; on 2120/1953 lunch even looked like the non-member price).
    _OPTIONAL_EXTRA_RE = re.compile(r"\blunch\b|\bdinner\b|\breception\b|\(\s*optional\s*\)", re.I)
    _DAY_RE = re.compile(r"^day\s*\d+$", re.I)

    @staticmethod
    def pricing_evidence_text(tiers: List[Dict[str, Any]]) -> str:
        return "\n".join(f"{t['tier_label']}: £{t['price_gbp']:,.2f}" for t in tiers)

    @classmethod
    def _tiers_from_tables(cls, raw: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Turn the page's price tables (as read by `_extract_pricing`'s DOM walk) into tiers.

        - optional extras (lunch, dinner, receptions) are dropped;
        - a role's per-day row whose later days are all £0 is ONE price for the whole meeting (1953 Applied
          Therapeutics: "Day 1 £250, Day 2-6 £0.00" = £250 for the 6-day course) -> one row without the day;
        - when the page sells both in-person and virtual tickets ("Tickets (In Person)" / "Tickets (Virtual)") each row
          starts with its mode, so £84 in person and £80 virtual are not one label at two prices (1030)."""
        def _mode(title: str) -> str:
            m = re.search(r"\(([^)]+)\)", title or "")
            return re.sub(r"\s+", " ", m.group(1)).strip().capitalize() if m else ""

        modes = {_mode(t.get("sectionTitle") or "") for t in raw if t.get("items")}
        use_mode = len(modes) > 1

        def _norm_part(p: str) -> str:
            return re.sub(r"\s*-\s*", "-", (p or "").strip())

        def _label(parts: List[str]) -> str:
            # PricingTable.tsx splits on ' · ' to build tabs + sub-filters. Normalise each part and drop duplicates so a
            # Non-Member tab whose accordion role is also "Non - Member" doesn't produce "Non-Member · Non - Member".
            seen_parts: set = set()
            clean_parts: List[str] = []
            for p in parts:
                np = _norm_part(p)
                if np and np.lower() not in seen_parts:
                    seen_parts.add(np.lower())
                    clean_parts.append(np)
            return " · ".join(clean_parts)[:120]

        tiers: List[Dict[str, Any]] = []
        for table in raw:
            accordion_role = (table.get("accordionRole") or "").strip()
            tab_norm = _norm_part(table.get("tabName") or "")  # "Non - Member" -> "Non-Member"
            layout = table.get("layoutDetected", "empty")
            mode = _mode(table.get("sectionTitle") or "") if use_mode else ""

            rows: List[tuple] = []   # (parts, price, day_label or None)
            for it in table["items"]:
                price = BaseExtractor.parse_gbp(it.get("price_text") or "")
                if price is None:
                    continue
                label = re.sub(r"\s+", " ", (it.get("label") or "")).strip()
                col = (it.get("columnHeader") or "").strip()
                if cls._OPTIONAL_EXTRA_RE.search(label) or (not label and cls._OPTIONAL_EXTRA_RE.search(col)):
                    continue
                if layout == "A":
                    role = accordion_role or "Unknown"
                    line_item = label if label else col
                    rows.append(([mode, tab_norm, role], price, line_item))
                elif layout == "B":
                    rows.append(([mode, tab_norm, label or col or "Unknown"], price, None))
                else:
                    rows.append(([mode, tab_norm, accordion_role], price, label or col))

            days = [r for r in rows if r[2] and cls._DAY_RE.match(r[2])]
            if len(days) > 1 and len(days) == len(rows) and all(r[1] == 0 for r in days[1:]):
                rows = [(days[0][0], days[0][1], None)]
            for parts, price, line in rows:
                tiers.append({
                    "tier_label": _label(parts + ([line] if line else [])),
                    "price_gbp": price, "currency": "GBP",
                    "is_early_bird": False,
                    "early_bird_deadline": None,
                })

        # Deduplicate (tier_label, price_gbp) — responsive shadow tables can duplicate cells
        seen = set()
        deduped = []
        for t in tiers:
            key = (t["tier_label"], t["price_gbp"])
            if key in seen:
                continue
            seen.add(key)
            deduped.append(t)
        return deduped

    # ------------------------------------------------------------------ #
    # Venue / location / format
    # ------------------------------------------------------------------ #
    UK_POSTCODE_RE = re.compile(r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$")

    def _extract_venue(self, page: Page) -> Dict[str, Any]:
        """
        RSM detail pages have a "Location" heading near the top of the booking
        sidebar. Walking forward from that heading is far more reliable than
        regex on flattened textContent (where the word "Location" appears in
        multiple semantic contexts).
        """
        info = page.evaluate(r"""() => {
            // Find the <h*> element whose text is exactly "Location"
            const headings = Array.from(document.querySelectorAll('h1, h2, h3, h4, h5, h6'));
            for (const h of headings) {
                if (!/^location$/i.test((h.textContent || '').trim())) continue;
                // Walk forward through siblings, collecting text until we hit
                // another heading or run out of siblings.
                let cursor = h.nextElementSibling;
                let collected = '';
                while (cursor && !/^H[1-6]$/.test(cursor.tagName) && collected.length < 600) {
                    collected += (cursor.textContent || '').trim() + ' ';
                    cursor = cursor.nextElementSibling;
                }
                // Walk up if direct siblings empty — sometimes location is in a child of next section
                if (!collected.trim()) {
                    const parent = h.parentElement;
                    if (parent) {
                        // Take everything in the parent after the heading
                        const all = (parent.textContent || '').trim();
                        const idx = all.indexOf('Location');
                        if (idx >= 0) collected = all.slice(idx + 'Location'.length, idx + 600);
                    }
                }
                return { locationText: collected.trim().replace(/\s+/g, ' ') };
            }
            return { locationText: null };
        }""")

        loc = (info.get("locationText") or "").strip()
        out: Dict[str, Any] = {}

        if not loc:
            return out

        # Online / webinar detection — explicit keywords win
        if re.search(r"\bonline\b|\bwebinar\b|\bvirtual\b", loc, re.I):
            out["event_format"] = "online"
            out["venue_name"] = None
            out["city"] = None
            out["region"] = None
            return out

        # Address parsing: "Royal Society of Medicine, 1 Wimpole St, Marylebone, London, W1G 0AE, United Kingdom"
        parts = [p.strip() for p in loc.split(",") if p.strip()]
        if not parts:
            return out

        # Filter postcodes upfront — they're never the venue/city/region
        non_postcode = [p for p in parts if not self.UK_POSTCODE_RE.match(p)]
        if not non_postcode:
            return out

        # First non-postcode element is the venue
        out["venue_name"] = non_postcode[0][:200]
        out["event_format"] = "in_person"

        # City heuristic: second-to-last non-postcode part is usually city
        # (last part is typically country: "United Kingdom" / "UK")
        if len(non_postcode) >= 3:
            # venue, [street, area, ...,] city, country
            out["city"] = non_postcode[-2][:80]
            # Region: detect from "London", "Manchester", etc. — for UK, set
            # broadly based on city
            out["region"] = self._infer_uk_region(non_postcode[-2])
        elif len(non_postcode) == 2:
            # Just venue + city/country
            out["city"] = non_postcode[1][:80]

        # Last-resort city lookup: single-word venues like "Salen" or
        # famous UK landmarks named without a city suffix ("The Buckingham
        # Palace") end up with no city set. Map them via _UK_VENUE_CITIES.
        if not out.get("city") and out.get("venue_name"):
            key = out["venue_name"].strip().lower()
            city = _UK_VENUE_CITIES.get(key)
            if city:
                out["city"] = city
                if not out.get("region"):
                    out["region"] = self._infer_uk_region(city)

        return out

    @staticmethod
    def _infer_uk_region(city: str) -> Optional[str]:
        """Map common UK cities to broad regions used in our schema."""
        c = (city or "").lower()
        regions = {
            "london": "London",
            "manchester": "North West England",
            "liverpool": "North West England",
            "leeds": "Yorkshire and the Humber",
            "sheffield": "Yorkshire and the Humber",
            "york": "Yorkshire and the Humber",
            "newcastle": "North East England",
            "birmingham": "West Midlands",
            "bristol": "South West England",
            "exeter": "South West England",
            "cardiff": "Wales",
            "swansea": "Wales",
            "edinburgh": "Scotland",
            "glasgow": "Scotland",
            "belfast": "Northern Ireland",
            "cambridge": "East of England",
            "norwich": "East of England",
            "oxford": "South East England",
            "brighton": "South East England",
        }
        for key, val in regions.items():
            if key in c:
                return val
        return None

    # ------------------------------------------------------------------ #
    # CPD
    # ------------------------------------------------------------------ #
    def _extract_cpd(self, page: Page) -> tuple[Optional[int], bool]:
        """
        Pull explicit CPD point counts from page text. Patterns RSM uses:
          'X CPD points', 'X CPD credits', 'CPD: X points'
        """
        text = page.evaluate("() => document.body.textContent || ''")
        m = re.search(r"\b(\d+)\s*(?:CPD\s*(?:points?|credits?))", text, re.I)
        if m:
            return int(m.group(1)), True
        # Implicit CPD-accredited if the page mentions CPD-accredited/approved
        if re.search(r"\bCPD[- ]accredited|CPD[- ]approved\b", text, re.I):
            return None, True
        return None, False

    # ------------------------------------------------------------------ #
    # End-date for multi-day events
    # ------------------------------------------------------------------ #
    _MON = (r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
            r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
    _WD = r"(?:(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\.?,?\s+)?"
    _MONTHS = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}
    # "30 Nov 2026 from 8:30am to 1 Dec 2026 at 4:00pm", "Mon 18 May 2026 to Tue 19 May 2026",
    # "30 Nov - 1 Dec 2026" (year only on the end date).
    _RANGE_FULL_RE = re.compile(
        r"\b" + _WD + r"(\d{1,2})\s+" + _MON + r"(?:\s+(\d{4}))?"
        r"(?:\s+(?:from|at)\s+\d{1,2}(?::\d{2})?\s*[ap]m)?"
        r"\s*(?:to|[-\u2013\u2014])\s*" + _WD + r"(\d{1,2})\s+" + _MON + r"\s+(\d{4})\b",
        re.I,
    )
    # "18-19 May 2026", "18 \u2013 19 May 2026"
    _RANGE_SHORT_RE = re.compile(
        r"\b(\d{1,2})\s*[-\u2013\u2014]\s*(\d{1,2})\s+" + _MON + r"\s+(\d{4})\b", re.I,
    )

    @classmethod
    def _iso(cls, y: int, mon: str, d: int) -> Optional[str]:
        from datetime import date
        try:
            return date(y, cls._MONTHS[mon.lower()[:3]], d).isoformat()
        except (KeyError, ValueError):
            return None

    @classmethod
    def _parse_date_range(cls, text: str) -> Optional[tuple]:
        """Return (start_iso, end_iso) for a multi-day date string, else None."""
        for m in cls._RANGE_FULL_RE.finditer(text or ""):
            d1, mon1, y1, d2, mon2, y2 = m.groups()
            y2i = int(y2)
            start = cls._iso(int(y1) if y1 else y2i, mon1, int(d1))
            end = cls._iso(y2i, mon2, int(d2))
            if start and end and end > start:
                return start, end
        m = cls._RANGE_SHORT_RE.search(text or "")
        if m:
            d1, d2, mon, y = m.groups()
            start = cls._iso(int(y), mon, int(d1))
            end = cls._iso(int(y), mon, int(d2))
            if start and end and end > start:
                return start, end
        return None

    def _extract_end_date(self, page: Page, shell: Dict[str, Any]) -> Optional[str]:
        """
        RSM detail pages show a "Date and time" block. Single day:
        "Tue 8 Dec 2026 from 9:00am to 4:00pm". Multi-day: "Mon 30 Nov 2026 from
        8:30am to 1 Dec 2026 at 4:00pm", "Mon 18 May 2026 to Tue 19 May 2026",
        or "18-19 May 2026". Returns the end day in ISO, or None for single-day.
        """
        text = page.evaluate("() => document.body.textContent || ''")
        seg = re.search(r"Date and time\s*(.{0,160})", text, re.S)
        rng = self._parse_date_range(seg.group(1)) if seg else None
        if rng is None:
            # Legacy fallback: a short "18-19 May 2026" anywhere on the page.
            m = self._RANGE_SHORT_RE.search(text)
            rng = self._parse_date_range(m.group(0)) if m else None
        if rng is None:
            return None
        start_iso = shell.get("start_date")
        if start_iso and rng[1] < start_iso:
            return None
        return rng[1]

    # ------------------------------------------------------------------ #
    # Description + specialty (LLM, small prompt)
    # ------------------------------------------------------------------ #
    def _extract_soft_fields(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        """
        Tight prompt, ~5K chars input — much cheaper / smaller than the full
        all-fields LLM path used by the FallbackExtractor.
        """
        # Get a focused chunk: skip nav/footer, take main body
        text = page.evaluate("""() => {
            const main = document.querySelector('main, article, [role="main"]') || document.body;
            const clone = main.cloneNode(true);
            clone.querySelectorAll('nav, footer, script, style, noscript, header').forEach(n => n.remove());
            return clone.textContent.replace(/\\s+/g, ' ').trim();
        }""")[:5000]

        prompt = f"""You are summarising a single medical event detail page. Extract ONLY two fields.

EVENT TITLE: {shell.get('title')}

PAGE BODY:
{text}

Respond with valid JSON only, no markdown, no extra text:
{{
  "description": "concise 30-50 word summary built only from the page text" or null,
  "specialty": "primary clinical/topic area (e.g. Orthopaedics, Cardiology, Sleep Medicine, Public Health)" or null
}}"""
        # Try the LLM, but ALWAYS fall through to the heuristic classifier.
        # The earlier bug here: an early `return {}` on llm_call=None skipped the
        # heuristic entirely, so cloud-worker rate-limit failures produced rows
        # with both description AND specialty null. Now the heuristic runs
        # whether the LLM succeeded or not.
        result: Dict[str, Any] = {}
        raw = llm_call(prompt)
        if raw:
            raw = raw.strip()
            if raw.startswith("```"):
                parts = raw.split("```")
                if len(parts) >= 3:
                    raw = parts[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                    raw = raw.strip()
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            if m:
                raw = m.group(0)
            try:
                parsed = json.loads(raw)
                result = {
                    "description": parsed.get("description"),
                    "specialty": parsed.get("specialty"),
                }
            except json.JSONDecodeError as e:
                logger.warning(f"RSM soft-fields JSON parse failed: {e}; raw[:200]={raw[:200]!r}")

        # Specialty heuristic — ALWAYS runs as a fallback when LLM didn't yield one
        if not result.get("specialty"):
            heuristic = classify_specialty(shell.get("title"), text)
            if heuristic:
                result["specialty"] = heuristic
        # Final fallback: URL-slug parse. RSM's event URL is always
        # /events/<specialty-group>/<year>/<code>/ so even non-medical
        # rows (Library Tour, Fine Wine Tasting, Senior Fellows Forum
        # events) get a category rather than a null. Shell keys the URL
        # under booking_url; source_url only appears on some paths.
        if not result.get("specialty"):
            url = shell.get("booking_url") or shell.get("source_url")
            slug = _rsm_specialty_from_url(url)
            if slug:
                result["specialty"] = slug
        return result
