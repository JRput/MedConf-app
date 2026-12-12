"""OB-T2 (owner 2026-12-12): BOPA's ISOPP/BOPA 2028 page is a plain page (not a Tribe event) and sits two years out;
the extractor only looked at this year and next."""
from datetime import date
from pathlib import Path

import httpx

from extractors import bopa

HTML = (Path(__file__).parent / "fixtures" / "ob2_bopa_conference_2028.html").read_text()
URL = "https://www.bopa.org.uk/latest-conference-2028/"


def test_2028_page_shell():
    sh = bopa.conference_page_shell(HTML, URL, 2028)
    assert sh["title"] == "The ISOPP & BOPA Joint Conference 2028"
    assert (sh["start_date"], sh["end_date"]) == ("2028-10-13", "2028-10-15")
    assert sh["city"] == "Glasgow" and sh["venue_name"].startswith("The Scottish Event Campus")
    assert sh["source_url"] == URL and sh["save_the_date"] is True


class _Resp:
    def __init__(self, status, payload=None, text="", url=""):
        self.status_code, self._p, self.text, self.url = status, payload, text, url

    def json(self):
        return self._p


class _Client:
    def __init__(self, *a, **kw):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get(self, url):
        if "wp-json" in url:
            return _Resp(200, {"events": []} if "page=1" in url else {"events": []})
        if url == URL:
            return _Resp(200, text=HTML, url=url)
        return _Resp(404, text="", url=url)


def test_listing_reaches_2028(monkeypatch):
    monkeypatch.setattr(httpx, "Client", _Client)
    monkeypatch.setattr(bopa, "date", type("D", (date,), {"today": classmethod(lambda c: date(2026, 12, 12))}))
    shells = bopa.BOPAExtractor({"id": 13, "source_name": "BOPA"}).list_shells_override()
    assert [s["source_url"] for s in shells] == [URL]
