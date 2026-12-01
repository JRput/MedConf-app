"""BCIS listing: an unrendered [gravityform ...] shortcode in an href must not fail the walk (2026-12-01)."""
from pathlib import Path
from extractors.bcis import BcisExtractor

FIX = Path(__file__).parent / "test_fixtures" / "bcis_listing_2026-12-01.html"


def test_shortcode_href_does_not_break_listing():
    assert "http://[gravityform" in FIX.read_text()
    e = BcisExtractor.__new__(BcisExtractor)
    cards = e.parse_listing(FIX.read_text(), "https://www.bcis.org.uk/event/")
    assert len(cards) >= 8
    assert all("[" not in c["booking_url"] for c in cards)
    assert any("Structural Trainees" in c["title"] for c in cards)
