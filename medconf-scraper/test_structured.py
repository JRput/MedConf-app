"""extractors/structured.py: pure parsers on saved fixtures + discovery order with a fake fetcher (no network)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import robots_gate
from extractors import structured as st

FIX = Path(__file__).parent / "test_fixtures" / "structured"


def _t(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


class FakeFetcher(st.Fetcher):
    """Serves canned responses by URL substring; records every URL asked. Applies the real refusal rules."""

    def __init__(self, routes: dict, **kw):
        super().__init__(**kw)
        self.routes, self.asked = routes, []

    def get(self, url, accept=""):
        why = self._refuse(url)
        if why:
            return st.Resp(url=url, refused=why)
        self.asked.append(url)
        for key, val in self.routes.items():
            if key in url:
                status, text, headers = val if len(val) == 3 else (*val, {})
                return st.Resp(status=status, text=text, headers=headers, url=url,
                               blocked=status in (403, 429, 503, 202))
        return st.Resp(status=404, text="", url=url)


@pytest.fixture(autouse=True)
def _no_robots_network(monkeypatch):
    monkeypatch.setattr(robots_gate, "_fetch_robots_text", lambda origin: None)   # no robots.txt = allow-all
    robots_gate.reset()
    st.reset()
    monkeypatch.setattr(st, "MIN_INTERVAL", 0.0)
    yield
    robots_gate.reset()


# ── JSON-LD ─────────────────────────────────────────────────────────────────

def test_jsonld_graph_event_full_fields():
    evs = st.parse_jsonld_events(_t("jsonld_event_page.html"), "https://congress.example.org/annual-congress-2027/")
    e = next(x for x in evs if x["title"] == "Example Society Annual Congress 2027")
    assert (e["start"], e["end"], e["start_date"], e["end_date"]) == ("2027-05-12", "2027-05-14", "2027-05-12", "2027-05-14")
    assert e["url"] == "https://congress.example.org/annual-congress-2027/"
    assert (e["venue"], e["city"], e["country"], e["address"]) == (
        "Example Convention Centre", "Manchester", "United Kingdom", "1 Exhibition Way")
    assert e["attendance_mode"] == "in_person" and e["online"] is False
    assert e["description"] == "Three days of lectures & workshops for clinicians."
    assert e["modified"] == "2026-11-30T09:15:00+00:00" and e["status"] == "scheduled"
    assert e["extra"]["region"] == "Greater Manchester" and e["extra"]["postcode"] == "M1 1AA"
    names = [(o["name"], o["price"], o["currency"]) for o in e["offers"]]
    assert ("Member - early bird", 350.0, "GBP") in names
    assert ("Non-member", 1450.0, "GBP") in names          # "1,450" parsed
    assert ("Student", 0.0, "GBP") in names                  # nested AggregateOffer.offers, aggregate not duplicated
    assert len(e["offers"]) == 3
    assert e["offers"][0]["valid_through"] == "2027-02-28"
    assert set(e) == set(st.NORMALISED_KEYS)


def test_jsonld_array_online_and_hybrid_cancelled():
    evs = {x["title"]: x for x in st.parse_jsonld_events(_t("jsonld_event_page.html"), "https://congress.example.org/")}
    web = evs["Example Webinar: Updates in Practice"]
    assert web["online"] is True and web["attendance_mode"] == "online"
    assert web["start"] == "2027-01-20T18:00:00+00:00" and web["start_date"] == "2027-01-20"
    assert web["extra"]["virtual_url"].endswith("/webinar-room")
    assert web["offers"] == [{"name": None, "price": 0.0, "currency": "GBP"}]
    hy = evs["Hybrid Masterclass"]
    assert hy["attendance_mode"] == "hybrid" and hy["online"] is False
    assert hy["status"] == "cancelled" and hy["venue"] == "Example Hospital Education Centre"
    assert hy["address"] == "2 High Street, Leeds LS1 1AA"
    assert "Example Society" not in evs      # Organization is not an Event


def test_jsonld_ignores_broken_blocks_and_no_event():
    assert st.parse_jsonld_events("<html><script type='application/ld+json'>{bad</script></html>") == []
    assert st.parse_jsonld_events("<html>no ld</html>") == []
    page = '<script type="application/ld+json">{"@type":"Event","name":"X","startDate":"2027-01-02"}</script>'
    assert st.parse_jsonld_events(page, "https://a.org/x")[0]["url"] == "https://a.org/x"


def test_jsonld_dedupes_same_event_in_two_blocks():
    blk = '<script type="application/ld+json">{"@type":"Event","name":"X","startDate":"2027-01-02","url":"https://a.org/x"}</script>'
    assert len(st.parse_jsonld_events(blk + blk)) == 1


# ── WordPress REST ──────────────────────────────────────────────────────────

def test_wp_types_keeps_event_like_custom_types_only():
    types = st.parse_wp_types(json.loads(_t("wp_types.json")))
    slugs = {t["slug"] for t in types}
    assert slugs == {"events", "training-courses"}          # speakers/profiles/awards/posts/font-faces dropped
    assert {t["slug"]: t["rest_base"] for t in types}["training-courses"] == "courses"


def test_wp_item_normalisation_and_acf_dates():
    items = json.loads(_t("wp_events.json"))
    a, b = (st.normalise_wp_item(i, "events") for i in items)
    assert a["title"] == "Example Webinar 2 – Governance"
    assert a["url"] == "https://www.example.org/events/example-webinar-2/"
    assert a["start"] is None and a["description"] == "A short overview of the governance framework."
    assert "Event prices" in a["extra"]["content_html"] and a["modified"] == "2026-12-08T11:45:36Z"
    assert (b["start"], b["end"], b["start_date"]) == ("2027-04-21", "2027-04-22", "2027-04-21")
    assert b["description"] == "Join us in spring."


def test_read_wp_rest_pages_and_totals():
    ff = FakeFetcher({
        "/wp-json/wp/v2/types": (200, _t("wp_types.json")),
        "/wp/v2/events?": (200, _t("wp_events.json"), {"x-wp-total": "2", "x-wp-totalpages": "1"}),
        "/wp/v2/courses?": (404, ""),
    })
    res = st.read_structured("https://www.example.org/", fetcher=ff, order=("wp_rest",))
    assert res.kind == "wp_rest" and not res.use_html and len(res.events) == 2 and res.total == 2
    assert any(t["kind"] == "wp_types" and t["count"] == 2 for t in res.tried)


# ── Tribe ───────────────────────────────────────────────────────────────────

def test_tribe_events_normalised():
    evs, tp, nxt = st.parse_tribe(json.loads(_t("tribe_events.json")))
    assert tp == 2 and nxt.endswith("page=2&per_page=2")
    a, b = evs
    assert (a["title"], a["start"], a["end"]) == ("Spring Surgical Skills Course", "2027-03-10T09:00:00", "2027-03-11T17:00:00")
    assert (a["venue"], a["city"], a["country"]) == ("Example Skills Centre", "Birmingham", "United Kingdom")
    assert a["offers"] == [{"name": None, "price": 450.0, "currency": "GBP"}]
    assert a["description"] == "Hands-on course & lecture series." and a["online"] is False
    assert a["modified"] == "2026-11-02 10:30:00"
    assert (b["start"], b["end"]) == ("2027-04-01", "2027-04-01")        # all-day: date only
    assert b["venue"] is None and b["offers"] == []                     # venue [] tolerated


def test_tribe_follows_next_url_once_then_stops():
    page1 = json.loads(_t("tribe_events.json"))
    page2 = {"events": [{**page1["events"][1], "id": 9103, "title": "Third"}], "total": 3, "total_pages": 2}
    ff = FakeFetcher({"page=2&per_page=2": (200, json.dumps(page2)), "start_date=": (200, json.dumps(page1))})
    res = st.read_structured("https://events.example.org", fetcher=ff, order=("tribe",))
    assert res.kind == "tribe" and [e["title"] for e in res.events][-1] == "Third" and len(res.events) == 3 and res.total == 3


# ── RSS / iCal ──────────────────────────────────────────────────────────────

def test_yourmembership_rss_pubdate_is_start_date_only():
    evs = st.parse_rss(_t("rss_yourmembership.xml"), "https://cdn.ymaws.com/www.example-society.org/resource/rss/events.rss")
    assert [e["title"] for e in evs] == ["Annual Meeting 2027, Belfast", "Hands-on Dissection Course"]
    assert [e["start"] for e in evs] == ["2027-05-04", "2026-03-02"]
    assert evs[0]["url"].endswith("eventdetails.aspx?id=1000001") and evs[0]["description"] is None
    assert evs[1]["description"] == "Course on anatomy. Click HERE for the programme."
    assert evs[0]["end"] is None and evs[0]["venue"] is None            # the feed has no end date or venue


def test_generic_blog_feed_has_no_event_dates():
    evs = st.parse_rss(_t("blog_feed.xml"), "https://blog.example.org/feed/")
    assert len(evs) == 1 and evs[0]["start"] is None and evs[0]["extra"]["published"] == "2026-12-07T09:00:00Z"


def test_rss_refuses_doctype_entities():
    assert st.parse_rss(_t("hostile_doctype.xml")) == []
    assert st.parse_rss("not xml at all") == []


def test_ical_parsing_folding_escapes_and_exclusive_date_end():
    evs = st.parse_ical(_t("events.ics"))
    a, b = evs
    assert a["title"] == "Spring Symposium, Part 1"
    assert (a["start"], a["end"]) == ("2027-06-10", "2027-06-11")       # DTEND;VALUE=DATE 12 June is exclusive
    assert a["venue"] == "Example Hall, 4 Park Lane, Cardiff"
    assert a["description"] == "Two days of talks.\nRegistration opens in January."
    assert a["modified"] == "2026-11-05T12:00:00Z" and a["status"] == "scheduled"
    assert a["extra"]["categories"] == ["Cardiology", "Education"] and a["id"] == "evt-1@example.org"
    assert (b["start"], b["end"]) == ("2027-02-03T18:00:00", "2027-02-03T19:00:00")
    assert b["status"] == "cancelled" and b["online"] is True
    assert st.parse_ical("<html>nope</html>") == []


# ── alternates + discovery order ────────────────────────────────────────────

def test_find_alternates():
    alts = st.find_alternates(_t("jsonld_event_page.html"), "https://congress.example.org/annual-congress-2027/")
    assert alts["rss"] == ["https://congress.example.org/events/feed/"]
    assert alts["ical"] == ["https://congress.example.org/events/?ical=1"]
    assert alts["rest_root"] == ["https://congress.example.org/wp-json/"]


def test_order_wp_before_tribe_before_feed_before_jsonld_then_html():
    page = _t("jsonld_event_page.html")
    ff = FakeFetcher({"/events/feed/": (200, _t("blog_feed.xml"))})
    # nothing but JSON-LD and a blog feed (no event dates) -> JSON-LD wins; WP + tribe were tried first and found nothing
    res = st.read_structured("https://congress.example.org", "https://congress.example.org/annual-congress-2027/",
                             fetcher=ff, page_html=page)
    assert res.kind == "jsonld" and not res.use_html and len(res.events) == 3
    kinds = [t["kind"] for t in res.tried]
    assert kinds.index("wp_types") < kinds.index("tribe") < kinds.index("rss") < kinds.index("jsonld")
    # plain page, nothing anywhere -> use HTML
    res2 = st.read_structured("https://plain.example.org", fetcher=FakeFetcher({}), page_html="<html><p>hi</p></html>")
    assert res2.use_html and res2.events == [] and res2.kind == "html"


def test_feed_step_reads_ical_alternate():
    ff = FakeFetcher({"?ical=1": (200, _t("events.ics"))})
    res = st.read_structured("https://congress.example.org", fetcher=ff, page_html=_t("jsonld_event_page.html"),
                             order=("feed",))
    assert res.kind == "ical" and len(res.events) == 2


def test_common_paths_find_yourmembership_rss():
    ff = FakeFetcher({"/resource/rss/events.rss": (200, _t("rss_yourmembership.xml"))})
    res = st.read_structured("https://www.example-society.org", fetcher=ff, page_html="<html></html>",
                             order=("feed",), probe_common_paths=True)
    assert res.kind == "rss" and len(res.events) == 2


def test_blocked_is_reported_not_retried_or_bypassed():
    ff = FakeFetcher({"": (403, "<html>Just a moment...</html>")})
    res = st.read_structured("https://blocked.example.org", fetcher=ff, page_html="")
    assert res.use_html and res.blocked
    # one ask per probe URL: no retry loops
    assert len(ff.asked) == len(set(ff.asked))


# ── fetch rules ─────────────────────────────────────────────────────────────

def test_forbidden_host_never_fetched():
    ff = FakeFetcher({"": (200, "{}")})
    res = st.read_structured("https://dukpc.diabetes.org.uk/", fetcher=ff)
    assert ff.asked == [] and res.use_html
    assert all(t["note"] == "refused:forbidden_host" for t in res.tried if t["kind"] != "jsonld")
    ff2 = FakeFetcher({"": (200, "{}")}, forbidden_hosts=("www.blocked-by-extractor.org",))
    st.read_structured("https://www.blocked-by-extractor.org/", fetcher=ff2)
    assert ff2.asked == []


def test_robots_disallow_is_honoured(monkeypatch):
    monkeypatch.setattr(robots_gate, "_fetch_robots_text", lambda o: "User-agent: *\nDisallow: /wp-json/\n")
    robots_gate.reset()
    ff = FakeFetcher({"": (200, "[]")})
    res = st.read_structured("https://closed.example.org", fetcher=ff, page_html="", order=("wp_rest", "tribe"))
    assert ff.asked == [] and res.use_html
    assert {t["note"] for t in res.tried} == {"refused:robots"}


def test_real_fetcher_uses_default_agent_only_accept_changes(monkeypatch):
    seen = {}

    class FakeStream:
        status_code, headers, encoding = 200, {"content-type": "application/json"}, "utf-8"
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def iter_bytes(self): yield b"[]"

    class FakeClient:
        def __init__(self, **kw): seen.update(kw)
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, method, url): seen["url"] = url; return FakeStream()

    monkeypatch.setattr(st.httpx, "Client", FakeClient)
    monkeypatch.setattr(st.safe_fetch, "enabled", lambda: False)
    r = st.Fetcher().get("https://api.example.org/wp-json/wp/v2/types", "application/json")
    from extractors.http_fetch import DEFAULT_HEADERS
    assert r.status == 200 and r.text == "[]" and not r.blocked
    assert seen["headers"]["User-Agent"] == DEFAULT_HEADERS["User-Agent"]
    assert seen["headers"]["Accept"] == "application/json" and seen["timeout"] == st.REQUEST_TIMEOUT
    assert seen["follow_redirects"] is False


def test_redirect_hops_are_robots_checked(monkeypatch):
    """EANS/ABN feeds redirect www -> cdn.ymaws.com: the second host is gated too."""
    monkeypatch.setattr(robots_gate, "_fetch_robots_text",
                        lambda o: "User-agent: *\nDisallow: /\n" if "cdn.ymaws.com" in o else None)
    robots_gate.reset()
    hits = []

    class S301:
        status_code, headers, encoding = 301, {"location": "https://cdn.ymaws.com/www.x.org/f.rss"}, "utf-8"
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def iter_bytes(self): return iter(())

    class FakeClient:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, method, url): hits.append(url); return S301()

    monkeypatch.setattr(st.httpx, "Client", FakeClient)
    monkeypatch.setattr(st.safe_fetch, "enabled", lambda: False)
    r = st.Fetcher().get("https://www.x.org/resource/rss/events.rss")
    assert r.refused == "robots" and hits == ["https://www.x.org/resource/rss/events.rss"]


def test_json_body_is_never_a_challenge():
    assert not st.Fetcher._finish("u", 200, '{"events": []}', {}).blocked
    assert st.Fetcher._finish("u", 403, "", {}).blocked


# ── security review V1b L3 / L4 / L6 ────────────────────────────────────────

def test_doctype_behind_a_long_prolog_is_refused():
    """L3: _safe_xml used to look at the first 20,000 characters only."""
    padded = "<?xml version='1.0'?><!-- " + "x" * 30000 + " --><!DOCTYPE rss [<!ENTITY a 'b'>]><rss><channel><item><title>&a;</title></item></channel></rss>"
    assert st._safe_xml(padded) is None and st.parse_rss(padded) == []
    assert st._safe_xml("<!-- <b> --><!DOCTYPE x><x/>") is None                       # a '<b' inside a comment does not end the prolog
    assert st._safe_xml("<?xml version='1.0'?>\n<!-- c -->\n<rss><channel/></rss>") is not None
    assert st._safe_xml("﻿<rss/>") is not None and st._safe_xml("junk <rss/>") is None


@pytest.mark.parametrize("url", ["http://127.0.0.1/wp-json/", "http://localhost/feed", "http://169.254.169.254/latest/meta-data/",
                                 "http://[::1]/x", "http://10.0.0.5/calendar.ics", "http://192.168.1.1/feed"])
def test_private_and_loopback_urls_are_refused_before_any_request(url, monkeypatch):
    """L4: a site-supplied next_rest_url / rest_root / feed alternate / redirect must not reach the runner's own network."""
    hits = []
    monkeypatch.setattr(st.httpx, "Client", lambda **kw: hits.append(kw))
    r = st.Fetcher().get(url)
    assert r.refused == "private_host" and hits == []


def test_a_hostname_that_resolves_to_a_private_address_is_refused(monkeypatch):
    monkeypatch.setattr(st.safe_fetch.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.1.2.3", 443))])
    assert st.Fetcher().get("https://innocent.example.org/wp-json/").refused == "private_host"
    monkeypatch.setattr(st.safe_fetch.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    assert st._private_host("https://innocent.example.org/wp-json/") is False


def test_site_supplied_hops_are_checked_too(monkeypatch):
    """L4: a public URL that redirects to the metadata address, and a wp rest_root / tribe next URL pointing inward."""
    monkeypatch.setattr(st.safe_fetch.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))])
    hits = []

    class S301:
        status_code, headers, encoding = 302, {"location": "http://169.254.169.254/latest/meta-data/"}, "utf-8"
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def iter_bytes(self): return iter(())

    class FakeClient:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, method, url): hits.append(url); return S301()

    monkeypatch.setattr(st.httpx, "Client", FakeClient)
    monkeypatch.setattr(st.safe_fetch, "enabled", lambda: False)
    r = st.Fetcher().get("https://public.example.org/feed")
    assert r.refused == "private_host" and hits == ["https://public.example.org/feed"]
    ff = FakeFetcher({"": (200, "[]")})
    evs, info = st.read_wp_rest("https://public.example.org", ff, [], rest_root="http://127.0.0.1:8080/wp-json/")
    assert evs == [] and ff.asked == []                                                # the hostile rest_root was never fetched


def test_total_deadline_stops_a_slow_trickle(monkeypatch):
    """L6: each read is fast (so the per-read timeout never fires) but the body never ends."""
    clock = {"t": 1000.0}
    monkeypatch.setattr(st.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(st.time, "sleep", lambda s: None)

    class Slow:
        status_code, headers, encoding = 200, {}, "utf-8"
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def iter_bytes(self):
            for _ in range(10_000):
                clock["t"] += 5.0                      # 5 s per chunk, forever
                yield b"x" * 10

    class FakeClient:
        def __init__(self, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def stream(self, method, url): return Slow()

    monkeypatch.setattr(st.httpx, "Client", FakeClient)
    monkeypatch.setattr(st.safe_fetch, "enabled", lambda: False)
    r = st.Fetcher().get("https://slow.example.org/feed")
    assert r.error == "deadline" and clock["t"] - 1000.0 <= st.TOTAL_TIMEOUT + 5.0 + 1e-6
    assert st.Fetcher(total_timeout=1.0).get("https://slow.example.org/feed").error == "deadline"
