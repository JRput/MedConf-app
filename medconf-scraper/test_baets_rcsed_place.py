"""BAETS masterclasses: the place comes from the RCS Edinburgh booking page, never BAETS's footer (2026-12-31)."""
import json
from pathlib import Path

from extractors.baets import BaetsExtractor, rcsed_place
from extractors.tribe_events import TribeEventsExtractor

FIX = Path(__file__).parent / "test_fixtures" / "baets_2026-12-31"


def _shell(n):
    e = json.loads((FIX / f"api_{n}.json").read_text())
    return TribeEventsExtractor._to_shell(BaetsExtractor.__new__(BaetsExtractor), e, "2026-12-31")


def _run(n, page_html):
    ex = BaetsExtractor.__new__(BaetsExtractor)
    seen = []
    ex._fetch_rcsed = lambda url: (seen.append(url), page_html)[1]
    return ex.extract_detail(None, _shell(n), lambda p: None), seen


def test_rcsed_page_gives_birmingham():
    for n, url in ((2159, "baets-thyroid-masterclass"), (2164, "baets-parathyroid-masterclass")):
        out, seen = _run(n, (FIX / f"rcsed_{n}.html").read_text())
        assert seen == [f"https://services.rcsed.ac.uk/events-courses/{url}"]
        assert out["city"] == "Birmingham" and out["event_format"] == "in_person"
        assert "venue_name" not in out
        text = " ".join(out["_evidence_texts"][-1]["text"].split())
        assert "Where is this event held? View locations and dates Birmingham" in text


def test_wrong_date_or_no_page_gives_nothing():
    html = (FIX / "rcsed_2159.html").read_text()
    assert rcsed_place(html, "2027-03-02") is None
    assert rcsed_place("", "2027-03-01") is None
    out, _ = _run(2159, None)
    assert "city" not in out


def test_two_towns_same_date_fail_closed():
    html = ('Where is this event held?</strong><ul><li><strong>Leeds</strong><ul><li>1 Mar 2027</li></ul></li>'
            '<li><strong>York</strong><ul><li>1 Mar 2027</li></ul></li></ul></li></ul>')
    assert rcsed_place(html, "2027-03-01") is None
