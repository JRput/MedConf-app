# extractors/base.py
"""Base class for per-source detail-page extractors."""

import re  # noqa: F401  (type annotation of specialty_or_default)
from abc import ABC, abstractmethod
from types import MappingProxyType
from typing import Dict, Any, Mapping, Optional, List, Callable, TYPE_CHECKING
from playwright.sync_api import Page

if TYPE_CHECKING:  # pragma: no cover
    from extractors.discovery import DiscoveryHints


# A title that is about cancer: an oncology society's event stays Oncology whatever organ or population it names.
ONCOLOGY_TERMS_RX = re.compile(
    r"(?i)oncolog|cancer|carcinom|tumou?r|sarcoma|neoplas|malignan|leuk[a]?emia|lymphoma|myeloma|melanoma|glioma|metasta|"
    r"chemotherap|radiotherap|immunotherap|nsclc|sclc|\bonco|\bbtog\b|\besmo\b|\baacr\b")


# Sites that ask a browser to prove it is not a robot: any source may link to them, nothing may open them, by any route.
HUMAN_CHECK_HOSTS = ("glueup.com", "tickettailor.com", "bgs.org.uk", "pres.eu", "easo.org", "nstcsurg.org", "ukiphs.org", "efmi.org", "emsos.org", "soevision.org", "eses2027.com")


class BaseExtractor(ABC):
    """
    Abstract interface every per-source extractor implements.

    `verified_empty`: an extractor may set this to a short reason string when
    its listing is PROVEN empty from the site's own payload (e.g. the events
    API answered 200 with zero published upcoming events). scrape_source then
    records a `success` with 0 found instead of `failed`. A merely empty HTML
    parse is never proof (HQ lesson #12).

    The contract:
      - The Browser has already navigated to a single event's detail URL.
      - extract_detail() reads structured data from that page and returns a
        dict of the conference fields.
      - Soft fields (description, specialty) may use llm_call() for the
        small fraction of work that genuinely needs reasoning.

    `DISCOVERY_ENABLED` (default True): after extract_detail the pipeline runs the
    shared scrape-time discovery engine (extractors/discovery.py) for every field
    still missing (fees / venue+city / abstract info): it follows up to 2 linked
    pages, ONE PDF and fee images within strict budgets, with no LLM, and fills
    only EMPTY fields. Set False to opt a source out.

    `DISCOVERY_HINTS` (default None): a `discovery.DiscoveryHints` naming where
    this source keeps its sub-pages (suffixes like "/registration", URL templates
    with {url} {base} {year} {slug}, extra anchor words per field). The engine
    tries hints first and never requires them.

    `REFRESH_DETAIL_WHEN_NO_PRICING_DAYS` is read by scraper.py (default 7 for
    every extractor; None opts out): stored rows with no pricing tiers are
    re-detailed after that many days, capped per run, oldest first.

    `FORBIDDEN_HOSTS` (default ()): hosts the pipeline must never fetch for this
    source, e.g. a subsite whose terms bar scraping. Matching rule: a URL's host is
    forbidden when it equals an entry or ends with "." + entry (host suffix on a
    label boundary, case-insensitive). Enforced by the
    abstract reader (abstract_nightly.py) and the description reader.

    `SPECIALTY_V2` (default False): opt this source into the v2 specialty classifier (specialty_classifier.SPECIALTY_RULES_V2:
    title-first, menu-proof body, life-support -> Emergency Medicine, ICM carve-out). The switch is per source because v2
    relabels many rows (the 2026-12-08 dry run moved 151 of 547 live rows of the trial sources) and is not a strict
    improvement for single-specialty societies. Extractors read it through `classify_specialty_for_source` (a free-text
    title/body classification) or `specialty_or_default` (a society whose events are one specialty), never by calling
    classify_specialty with a hard-coded v2 flag. Sources on it: BTOG 14, ESMO 17, RCGP 1, Resus 29, AACR 18, RCSEng courses 5,
    SAM 74, EANM 51, ACEP 59, Advance HE 53 (set in advance_he.py by its own ticket).
    Fix wave 3 (M2): the flag takes effect only while the data contract is on for the source
    (`specialty_v2_active()` = SPECIALTY_V2 AND data_contract.contract_on(source_id)); with the contract off every helper
    is exactly the pre-Brief-F v1 classifier. Resus is the one exception it does not touch: its own call
    (resus.py, `v2=self.SPECIALTY_V2`) predates Brief F (UX Resus display, 2026-12-05) and stays v2 either way.

    `DETAIL_NAVIGATION` (default True): False for an extractor whose detail is built ENTIRELY from an API feed it
    already read (Advance HE: the WordPress REST API; the event pages sit behind a challenge). llm_agent then never
    navigates the browser to the event page, takes no page snapshot (so no `_page_html`; the data-contract corpus is the
    extractor's own `_evidence_texts` only) and skips the steps that read the browser's held page (nav-venue guard,
    call-for-papers fallback, sub-page discovery). scraper.py judges the read by the extractor's result, never by the
    browser's challenge counter. Every extractor that leaves it True behaves exactly as before.

    `ALWAYS_REDETAIL` (default False): set True on a course-hub source, where the
    listing shells carry only title + url (no dates) so the listing hash never
    changes while the course pages' session tables do. scraper.py then re-details
    EVERY shell every run, ignoring the hash (logs "course hub: re-detailing all N
    shells"), with the full (destructive) update rules of a changed listing. The
    detail may return `sessions` (a list; replaces the stored future sessions) and
    `_sessions_confirmed_empty: True` when the page explicitly shows no sessions
    (only then does an empty list wipe stored sessions).
    """

    verified_empty: Optional[str] = None
    DISCOVERY_ENABLED: bool = True
    DISCOVERY_HINTS: Optional["DiscoveryHints"] = None
    # Pricing fix (Dec 2026): where this site keeps its fees (extractors/pricing_map.py). Used only while the source is on
    # PRICING_MAP_SOURCES or PRICING_COMPARE_SOURCES (pricing_switch.py); None = the old way.
    PRICING_MAP: Optional[Any] = None
    # Set by a reader, per event, when it has itself read (or refused) the event's own fee page: the shared pricing map is
    # then not tried for that event (extractors/pricing_maps.map_for). Off by default.
    PRICING_READER_ONLY: bool = False
    # The reader's word on abstracts is final: when it finds none, llm_agent does not guess one from the whole page's text
    # (ESE prints early-bird and course application deadlines that read like calls). Off by default.
    OWN_ABSTRACT_VERDICT: bool = False
    FORBIDDEN_HOSTS: tuple = ()
    ALWAYS_REDETAIL: bool = False
    DETAIL_NAVIGATION: bool = True
    SPECIALTY_V2: bool = False

    # How this source lists its events (Brief F1/F10; test_source_type.py fails CI when any
    # extractor used by a source does not resolve to one of these). The type sets the default
    # refresh policy; a source may tighten it, never loosen it below the floor.
    #   'listing'         events with dates on a listing page (the default shape)
    #   'course_hub'      one page per course with a session table (every ALWAYS_REDETAIL class)
    #   'single_congress' a one-event congress site (the single_congress family and flagship microsites)
    #   'api_feed'        events read from a site API / JSON feed (Tribe, WP REST, Eventfolio, ...)
    SOURCE_TYPE: Optional[str] = None
    # Per-field refusals the extractor makes binding on every other writer (Brief F3), e.g.
    # {"pricing": "centre_set_no_candidate_fee"}. Empty and immutable by default.
    FIELD_POLICY: Mapping[str, str] = MappingProxyType({})

    def __init__(self, source: Dict[str, Any]):
        self.source = source
        self.source_id = source["id"]
        self.source_name = source.get("source_name", "")

    @classmethod
    def description_page_text(cls, row: Dict[str, Any], tools: Any) -> Optional[str]:
        """Optional hook for the description rewrite (description_pages.get_event_page): the text of THIS
        event's page as the extractor itself reads it, for sources whose per-event text is not in the plain
        HTML of the stored URL (a listing card, a REST / wp-json record, a client-rendered page).

        `row` is the stored conference row; `tools` is description_pages.PageTools (robots-gated, paced
        `get` / `get_json` / `render`, no User-Agent of its own; set `tools.url`, `tools.reason`).
        Return the text (HTML already stripped), "" when the event's data genuinely carries no prose (set
        `tools.reason` to say why), or None when the hook does not apply (the generic page path runs).
        Default None: the generic path."""
        return None

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        """
        Optional listing-phase override. Return a list of shell dicts to
        bypass the standard browser.get_event_cards_paginated() DOM walker.

        Use this when a source has a more reliable listing alternative — e.g.
        course catalogues whose primary listing is a JS-rendered SPA with
        pagination but whose sitemap.xml lists every detail URL directly.

        Each returned shell must include at least `title` and `booking_url`
        — the standard listing-hash + slow-path-extract flow runs from there.

        Default returns None → the scraper falls through to the standard
        browser-based DOM walker. Per-source extractors override when they
        want sitemap, API, or alternative listing access.
        """
        return None

    @abstractmethod
    def extract_detail(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        """
        Extract all detail-page fields for the event currently loaded in `page`.

        Args:
          page: Playwright Page already navigated to the event detail URL.
          shell: The listing-level shell dict (title, booking_url, dates, etc.)
                 from get_event_cards. Useful for context and as fallback values.
          llm_call: Helper that takes a prompt string and returns the model's
                    raw response text (or None on failure). Use this only for
                    fields that genuinely need reasoning.

        Returns a dict with any subset of the conference fields:
          description, specialty, venue_name, city, region, event_format,
          cpd_points, cpd_accredited, end_date, start_time (if not in shell),
          abstract_open, abstract_deadline, pricing_tiers
        """
        ...

    def specialty_v2_active(self) -> bool:
        """M2: SPECIALTY_V2 is effective only when the class opts in AND the data contract is on for this source."""
        if self.SPECIALTY_V2 is not True:
            return False
        import data_contract
        return bool(data_contract.contract_on(getattr(self, "source_id", None)))

    def classify_specialty_for_source(self, title: Optional[str], description: Optional[str] = None) -> Optional[str]:
        """classify_specialty with this source's version switch (SPECIALTY_V2, effective only with the contract on)."""
        from .specialty_classifier import classify_specialty
        return classify_specialty(title, description, v2=self.specialty_v2_active())

    def specialty_or_default(self, title: Optional[str], default: str, own_terms: "re.Pattern") -> str:
        """The specialty of a society whose events are ONE specialty (BTOG / ESMO / AACR: Oncology; SAM: Acute Medicine).

        The fixed `default` stays unless this source is on SPECIALTY_V2 AND the title names some OTHER specialty AND says nothing
        in `own_terms` (the society's own field: cancer, tumour, ... / acute medicine). Title only, never the body. So
        "ESMO Gynaecological Cancers Congress" and "AACR Pediatric Cancer Conference" stay Oncology (own term present; v2 alone
        would say Women's Health / Paediatrics), while a title with no cancer word that names another field takes that
        field. Level 2 choice (Brief F item 10): the hard-coded default is kept, v2 can only override it from the title."""
        if not self.specialty_v2_active() or not title or own_terms.search(title):
            return default
        from .specialty_classifier import classify_specialty
        got = classify_specialty(title, None, v2=self.specialty_v2_active())
        return got or default

    @staticmethod
    def parse_gbp(price_text: str) -> Optional[float]:
        """Parse a £-prefixed string to a float. Handles £0.00, £1,234.50, etc."""
        if not price_text:
            return None
        import re
        m = re.search(r"£\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)", price_text)
        if not m:
            return None
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            return None
