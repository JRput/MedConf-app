"""SIU between editions (2026-12-01): all events past + congress ended -> verified_empty, not failed."""
from pathlib import Path
from unittest import mock
from extractors import siu_urology

FX = Path(__file__).parent / "test_fixtures"


_cls = lambda: siu_urology.SiuUrologyExtractor


def test_between_editions_is_verified_empty():
    ev = (FX / "siu_events_2026-12-01.html").read_text()
    hi = (FX / "siu_congress_highlights_2026-12-01.html").read_text()
    e = _cls().__new__(_cls())
    e.browser = None
    e.REQUEST_GAP_S = 0
    pages = {siu_urology._EVENTS_URL: ev}
    with mock.patch.object(siu_urology, "fetch_html", side_effect=lambda u, **k: pages.get(u, hi)):
        assert e.list_shells_override() == []
    assert e.verified_empty
