"""RD5 (b): SAM 74 shape alarm 'shells_drop:8/26' on 2026-12-11 - the category listings came back without event links in one
run and the extractor silently used only /sam-events/. Each listing page is retried while it carries no event links."""
from pathlib import Path

from extractors import sam
from extractors.sam import SamExtractor

FX = Path(__file__).parent / "fixtures"
LISTING = (FX / "rd5_sam_listing.html").read_text()
EVENT = (FX / "rd5_sam_event.html").read_text()
SOFT = "<html>" + "x" * 2500 + "</html>"          # a page without any event link


def _extractor(monkeypatch, listing_answers):
    monkeypatch.setattr(sam.time, "sleep", lambda *_: None)
    e = SamExtractor({"id": 74, "source_name": "SAM"})
    calls = {}

    def fake(self, url):
        calls[url] = calls.get(url, 0) + 1
        if url.endswith("/famus/") or url.endswith("/other-events/"):
            seq = listing_answers
            return seq[min(calls[url] - 1, len(seq) - 1)]
        if url.endswith("/sam-events/"):
            return SOFT
        return EVENT
    monkeypatch.setattr(SamExtractor, "_fetch", fake)
    return e, calls


def test_category_listing_without_links_is_retried(monkeypatch):
    e, calls = _extractor(monkeypatch, [SOFT, None, LISTING])
    shells = e.list_shells_override()
    assert shells and len(shells) == 1 and shells[0]["start_date"] == "2027-01-18"
    assert calls["https://www.acutemedicine.org.uk/events/categories/famus/"] == 3


def test_good_listing_is_fetched_once(monkeypatch):
    e, calls = _extractor(monkeypatch, [LISTING])
    assert len(e.list_shells_override()) == 1
    assert calls["https://www.acutemedicine.org.uk/events/categories/famus/"] == 1
