"""Offline tests for the YourMembership community-calendar family (eans, theabn) and the WFNS empty-list rule."""
import pytest

from extractors import community_calendar as cc
from extractors import wfns
from extractors.eans import EansExtractor
from extractors.theabn import TheabnExtractor

ROW = ('<tr><td><span id="EventList1"><a href="/events/EventDetails.aspx?id=1&amp;group="><b>A Course</b></a></span><br>'
       '13/12/2099 » 14/12/2099<br><div class="small"><a href="#">Export to Your Calendar</a></div></td></tr>')


def page(inner: str) -> str:
    return f'<html><body><table id="SpContent"><tr><td><table id="EventList" class="ViewTable1">{inner}</table></td></tr></table></body></html>'


@pytest.mark.parametrize("title", [
    "Spine Day 2027, Online", "Masterclass 2027, Virtual", "Summit 2027, Hybrid", "Meeting 2027, TBC", "Meeting 2027, TBA",
    "Webinar 2027, Teams", "Webinar 2027, Zoom", "Course 2027, Webinar", "Annual Meeting 2028, Wales", "Meeting 2027, Part 2",
    "Meeting 2027, on the lake", "Meeting 2027, 12 May", "Meeting 2027", "Meeting 2027, Live",
])
def test_city_from_title_rejects(title):
    assert cc.city_from_title(title) is None


@pytest.mark.parametrize("title,city", [
    ("ABN Annual Meeting 2027, Belfast", "Belfast"),
    ("Congress 2027, New York", "New York"),
    ("Congress 2027, Zürich", "Zürich"),
])
def test_city_from_title_accepts(title, city):
    assert cc.city_from_title(title) == city


def test_empty_signal_positive_cases():
    assert cc.empty_signal(page("<tr><th colspan='2'>Upcoming Events</th></tr>"))
    assert cc.empty_signal(page("<tr><td>There are no upcoming events.</td></tr>"))


def test_empty_signal_negative_cases():
    assert not cc.empty_signal("<html><body>nothing here</body></html>")                  # container absent
    assert not cc.empty_signal(page(ROW))                                                 # rows present
    # container with links/dates the row regex would not match: a parser break, never "empty"
    assert not cc.empty_signal(page("<tr><td><a href='/x'>New markup</a> 13/12/2099</td></tr>"))


def _run(monkeypatch, cls, html):
    monkeypatch.setattr(cc, "fetch_html", lambda *a, **k: html)
    monkeypatch.setattr(cc.time, "sleep", lambda *_: None)
    e = cls({"id": 0, "source_name": "t"})
    e.browser = None
    e.extra_shells = lambda: []
    return e, e.list_shells_override()


def test_container_present_no_rows_is_not_verified_empty(monkeypatch):
    e, shells = _run(monkeypatch, TheabnExtractor, page("<tr><td><a href='/x'>New markup</a> 13/12/2099</td></tr>"))
    assert shells == [] and not e.verified_empty


def test_positive_empty_is_verified_empty(monkeypatch):
    e, shells = _run(monkeypatch, EansExtractor, page("<tr><th colspan='2'>Upcoming Events</th></tr>"))
    assert shells == [] and e.verified_empty


def test_rows_parse_and_no_verified_empty(monkeypatch):
    e, shells = _run(monkeypatch, TheabnExtractor, page(ROW))
    assert len(shells) == 1 and shells[0]["start_date"] == "2099-12-13" and not e.verified_empty


def test_wfns_empty_signal():
    assert wfns.empty_signal('<div id="tab1"><p>&nbsp;</p></div><div id="tab2"><a href="/events/1/x/2/y">old</a> 2020</div>')
    assert not wfns.empty_signal('<div id="tab1"><table><tr><td>3 Nov 2027 <b>row markup changed</b></td></tr></table></div><div id="tab2"></div>')
    assert not wfns.empty_signal("<html>no tab container</html>")


class _Page:
    def __init__(self, html):
        self._h = html

    def content(self):
        return self._h


def _wfns_detail(href):
    html = ("<span id='x_lblTitle'>Test Course</span><div id=\"PanelEvent\"><span>(01/02/2099 - 02/02/2099) / Hall, Rome, Italy</span>"
            f"<img src='/images/web.png'> <a href='{href}'>site</a><p>{'A real paragraph of description text. ' * 3}</p></div>"
            "<div class=\"col-sm-12 col-md-3 box\"></div>")
    e = wfns.WfnsExtractor({"id": 0, "source_name": "t"})
    return e.extract_detail(_Page(html), {"title": "Test Course", "booking_url": "https://wfns.org/events/1/x/2/y"}, lambda p: None)


@pytest.mark.parametrize("bad", ["javascript:void(0)", "mailto:a@b.org", "ftp://x.org/a", "https://", "https://teams.live.com/meet/1"])
def test_wfns_organiser_url_rejects(bad):
    assert "organiser_url" not in _wfns_detail(bad)


def test_wfns_organiser_url_accepts_http():
    assert _wfns_detail("https://example.org/reg")["organiser_url"] == "https://example.org/reg"


# ---------------------------------------------------------------- Brief F item 7: the public RSS route (EANS 159 / ABN 160)
from pathlib import Path

EANS_RSS = (Path(__file__).parent / "test_fixtures" / "eans_events_rss_2026-12-08.xml").read_text()
ABN_RSS = (Path(__file__).parent / "test_fixtures" / "abn_events_rss_2026-12-08.xml").read_text()
TODAY = "2026-12-08"


def test_parse_rss_eans():
    rows = cc.parse_rss(EANS_RSS, "https://www.eans.org")
    assert len(rows) == 7
    r = {x["id"]: x for x in rows}
    assert r["2044570"]["start_date"] == "2026-12-06" and r["2087870"]["start_date"] == "2027-04-08"
    assert r["2087870"]["url"] == "https://www.eans.org/events/EventDetails.aspx?id=2087870"      # the calendar's own url form
    assert r["2087870"]["title"] == "Mistakes on the Lake 2027 – A Course on Complications in Neurosurgery"
    assert "Lugano" in r["2087870"]["description_html"]


def test_parse_rss_abn_and_junk():
    rows = cc.parse_rss(ABN_RSS, "https://www.theabn.org")
    assert [(x["title"], x["start_date"]) for x in rows] == [("ABN Annual Meeting 2027, Belfast", "2027-05-04"),
                                                              ("ABN Annual Meeting 2028, Wales", "2028-05-02")]
    assert cc.parse_rss("not xml", "https://x") == [] and cc.parse_rss("", "https://x") == []
    bad = "<rss><channel><item><title>T</title><link>https://x/y</link><pubDate>Mon, 26 Jan 2026 05:00:00 GMT</pubDate></item></channel></rss>"
    assert cc.parse_rss(bad, "https://x") == []                                                   # no event id


def _rss_extractor(monkeypatch, cls, feed, *, allowed=True, challenged=True):
    """The calendar page goes through `cc.fetch_html`; the RSS feed through the shared `structured.Fetcher` (security review V1b
    L5), faked here at its `get`. `allowed=False` answers like the real fetcher does for a robots refusal."""
    seen = []

    def fake_fetch(url, **kw):
        seen.append((url, kw))
        return None if challenged else page("<tr><th colspan='2'>Upcoming Events</th></tr>")

    def fake_get(self, url, accept=""):
        seen.append((url, {"fetcher": True, "accept": accept}))
        if not allowed:
            return cc.structured.Resp(url=url, refused="robots")
        if feed is None:
            return cc.structured.Resp(url=url, status=404)
        return cc.structured.Resp(url=url, status=200, text=feed)

    monkeypatch.setattr(cc, "fetch_html", fake_fetch)
    monkeypatch.setattr(cc.structured.Fetcher, "get", fake_get)
    monkeypatch.setattr(cc.time, "sleep", lambda *_: None)
    e = cls({"id": 0, "source_name": "t"})
    e.browser = object()
    e.extra_shells = lambda: []
    return e, seen


def test_challenged_calendar_falls_back_to_the_rss_feed(monkeypatch):
    e, seen = _rss_extractor(monkeypatch, EansExtractor, EANS_RSS)
    shells = e._rss_shells(TODAY)
    assert [s["title"] for s in shells][0] == "SBNS100"
    assert len(shells) == 5                                       # the two courses that started before 8 Dec 2026 are dropped
    assert all(s["_rss"] and s["booking_url"].startswith("https://www.eans.org/events/EventDetails.aspx?id=") for s in shells)
    feed_calls = [kw for u, kw in seen if u.endswith("/resource/rss/events.rss")]
    assert feed_calls and all(kw.get("fetcher") and "browser" not in kw for kw in feed_calls)   # the shared fetcher, no browser, no workaround


def test_list_shells_uses_the_feed_only_when_the_calendar_page_fails(monkeypatch):
    e, seen = _rss_extractor(monkeypatch, TheabnExtractor, ABN_RSS, challenged=True)
    shells = e.list_shells_override()
    assert shells and all(s.get("_rss") for s in shells)
    assert [u for u, _ in seen][0].endswith("/events/event_list.asp")          # the calendar is always tried first
    e2, seen2 = _rss_extractor(monkeypatch, TheabnExtractor, ABN_RSS, challenged=False)
    shells2 = e2.list_shells_override()
    assert not any(u.endswith("/resource/rss/events.rss") for u, _ in seen2)  # a readable calendar never touches the feed
    assert shells2 == []


def test_robots_refusal_means_no_rss_route(monkeypatch):
    e, seen = _rss_extractor(monkeypatch, TheabnExtractor, ABN_RSS, allowed=False)
    assert e._rss_shells(TODAY) == []
    assert not any(u.endswith("/resource/rss/events.rss") and "fetcher" not in kw for u, kw in seen)   # never fetched by anything else


def _fake_http(monkeypatch, hops):
    """The REAL structured.Fetcher over a fake httpx: `hops` = {url: (status, location_or_body)}; records every request."""
    hit = []

    class Stream:
        def __init__(self, status, payload):
            self.status_code, self.encoding = status, "utf-8"
            self.headers = {"location": payload} if status in (301, 302) else {}
            self._body = b"" if status in (301, 302) else payload.encode()

        def __enter__(self): return self
        def __exit__(self, *a): return False
        def iter_bytes(self): yield self._body

    class Client:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, method, url): hit.append(url); return Stream(*hops[url])

    monkeypatch.setattr(cc.structured.httpx, "Client", Client)
    monkeypatch.setattr(cc.structured.safe_fetch, "enabled", lambda: False)
    monkeypatch.setattr(cc.structured, "MIN_INTERVAL", 0.0)
    return hit


def test_robots_is_asked_about_the_redirect_the_feed_really_takes(monkeypatch):
    """Security review V1b L5: the old code asked robots about a CDN URL it had GUESSED (cdn.ymaws.com/<host>/...) and then fetched
    whatever the redirect said. Now the real Fetcher gates each real hop: here the feed 301s to a different host."""
    import robots_gate
    asked = []
    monkeypatch.setattr(robots_gate, "allowed", lambda u: asked.append(u) or True)
    feed = "https://www.theabn.org/resource/rss/events.rss"
    real = "https://static.example-cdn.net/abn/events.rss"
    hit = _fake_http(monkeypatch, {feed: (301, real), real: (200, ABN_RSS)})
    e = TheabnExtractor({"id": 0, "source_name": "t"})
    e.extra_shells = lambda: []
    shells = e._rss_shells(TODAY)
    assert shells and asked == [feed, real] and hit == [feed, real]
    assert "cdn.ymaws.com" not in " ".join(asked)                       # nothing guessed


def test_a_robots_disallow_on_the_real_redirect_target_stops_the_feed(monkeypatch):
    import robots_gate
    feed = "https://www.theabn.org/resource/rss/events.rss"
    real = "https://static.example-cdn.net/abn/events.rss"
    monkeypatch.setattr(robots_gate, "allowed", lambda u: not u.startswith("https://static.example-cdn.net"))
    hit = _fake_http(monkeypatch, {feed: (301, real), real: (200, ABN_RSS)})
    e = TheabnExtractor({"id": 0, "source_name": "t"})
    e.extra_shells = lambda: []
    assert e._rss_shells(TODAY) == [] and hit == [feed]                 # the second hop was never requested


def test_hostile_doctype_feed_is_refused(monkeypatch):
    """Security review V1b L3: community_calendar.parse_rss used a bare ET.fromstring; it now shares structured._safe_xml."""
    hostile = (Path(__file__).parent / "test_fixtures" / "structured" / "hostile_doctype.xml").read_text()
    assert cc.parse_rss(hostile, "https://www.theabn.org") == []
    # a valid feed under a DOCTYPE that sits behind a long comment (beyond any fixed-size look-ahead) is refused as well
    padded = ("<?xml version='1.0'?><!-- " + "x" * 30000 + " --><!DOCTYPE rss [<!ENTITY a 'b'>]>"
              + ABN_RSS[ABN_RSS.index("<rss"):])
    assert cc.parse_rss(padded, "https://www.theabn.org") == []
    assert len(cc.parse_rss(ABN_RSS, "https://www.theabn.org")) == 2     # the real feed still parses


def test_feed_failure_is_an_empty_listing(monkeypatch):
    e, _ = _rss_extractor(monkeypatch, TheabnExtractor, None)
    assert e._rss_shells(TODAY) == []


def test_feed_shell_detail_comes_from_the_feed_item_when_the_page_is_challenged(monkeypatch):
    e, _ = _rss_extractor(monkeypatch, TheabnExtractor, ABN_RSS)

    class Page:
        def content(self):
            return "<html><title>Just a moment...</title></html>"

    shells = e._rss_shells(TODAY)
    out = e.extract_detail(Page(), shells[0], lambda p: None)
    assert out["conference_name"] == "ABN Annual Meeting 2027, Belfast"
    assert out["start_date"] == "2027-05-04" and out["city"] == "Belfast" and out["specialty"] == "Neurology"
    assert out["society"] == "ABN" and "pricing_tiers" not in out
    assert "organiser_name" not in out                              # nothing in the feed names an organiser: the society is not assumed
    eans, _ = _rss_extractor(monkeypatch, EansExtractor, EANS_RSS)
    sbns = next(s for s in eans._rss_shells(TODAY) if s["title"] == "SBNS100")
    d = eans.extract_detail(Page(), sbns, lambda p: None)
    assert d["organiser_url"] == "https://www.sbns.org.uk/event-calendar/sbns-100.html"
    mistakes = next(s for s in eans._rss_shells(TODAY) if s["title"].startswith("Mistakes"))
    assert eans.extract_detail(Page(), mistakes, lambda p: None)["organiser_url"] == "https://www.mistakeonthelake.it/"


def test_normal_detail_names_the_organiser_only_when_the_body_does(monkeypatch):
    body = ('<td id="SpTitleBar">Course</td><b>13/12/2099</b><table><tr><td colspan="3"><a>Go to Upcoming Event List</a></td></tr>'
            '<tr><td colspan="3"><p>Organised by: Orsi Academy. A hands-on course on endoscopic skull base surgery in Aalst.</p>'
            '<a href="https://www.orsi-academy.com/x">Register</a></td></tr></table>')
    html = f'<html><body><table id="SpContent">{body}</table></body></html>'
    monkeypatch.setattr(cc, "fetch_html", lambda *a, **k: html)

    class Page:
        def content(self):
            return html

    e = TheabnExtractor({"id": 0, "source_name": "t"})
    out = e.extract_detail(Page(), {"title": "Course", "booking_url": "https://www.theabn.org/events/EventDetails.aspx?id=1"}, lambda p: None)
    assert out.get("organiser_name") == "Orsi Academy"
    html2 = html.replace("Organised by: Orsi Academy. ", "")
    monkeypatch.setattr(cc, "fetch_html", lambda *a, **k: html2)

    class Page2:
        def content(self):
            return html2

    out2 = e.extract_detail(Page2(), {"title": "Course", "booking_url": "https://www.theabn.org/events/EventDetails.aspx?id=1"}, lambda p: None)
    assert "organiser_name" not in out2
