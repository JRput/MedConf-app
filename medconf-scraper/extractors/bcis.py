"""BCIS (British Cardiovascular Intervention Society) events: constants-only WordPress family subclass."""
from .wordpress_generic import WordPressGenericExtractor
import re


class BcisExtractor(WordPressGenericExtractor):
    SOURCE_TYPE = "listing"

    LISTING_URL = "https://www.bcis.org.uk/event/"
    SOCIETY = "BCIS"
    DEFAULT_SPECIALTY = "Cardiology"
    PREFER_DEFAULT_SPECIALTY = True
    DEFAULT_CURRENCY = "GBP"

    # 2026-12-01: the listing now carries a waiting-list link whose href is an unrendered
    # Gravity Forms shortcode (href="http://[gravityform id=..."), which makes urljoin raise
    # "Invalid IPv6 URL" inside the shared card parser and fails the whole listing.
    # Per-source guard: neutralise any href holding a literal "[" before parsing.
    _BAD_HREF_RE = re.compile(r'href="[^"]*\[[^"]*"', re.I)

    def parse_listing(self, html, url):
        return super().parse_listing(self._BAD_HREF_RE.sub('href="#"', html), url)
