"""Advance HE (source 53) reads its events from the site's WordPress REST API (Brief F7), not from HTML pages.

Fixtures are saved, redacted API answers (test_fixtures/advance_he/): the `events` items and the trimmed
`pages` records of programme pages, as served on 2026-12-08. No network: a fake Fetcher serves them, and the
clock is pinned so the tests do not age.
"""
import inspect
import json
import re
from datetime import date
from pathlib import Path

import pytest

import extractors.advance_he as ahe
from extractors.advance_he import AdvanceHeExtractor as A
from extractors.structured import Resp

FIX = Path(__file__).parent / "test_fixtures" / "advance_he"
EVENTS = json.loads((FIX / "events_page1_2026-12-08.json").read_text(encoding="utf-8"))
PAGES = json.loads((FIX / "pages_2026-12-08.json").read_text(encoding="utf-8"))

WEBINAR = "https://advance-he.ac.uk/events/governance-effectiveness-framework-webinar-2/"
ATHENA_PAID = "https://advance-he.ac.uk/events/athena-swan-ireland-awards-ceremony-2026-paid-tickets/"
ATHENA_FREE = "https://advance-he.ac.uk/events/athena-swan-ireland-awards-ceremony-2026-free-tickets/"
GOV_CONF = "https://advance-he.ac.uk/programmes-events/governance-conference/"
EDI = "https://advance-he.ac.uk/programmes-events/equality-diversity-and-inclusion-conference/"
SLP = "https://advance-he.ac.uk/programmes-events/strategic-leadership-programme/"
LEADING_DEPTS = "https://advance-he.ac.uk/programmes-events/leading-departments/"
MENTAL = "https://advance-he.ac.uk/programmes-events/mental-wellbeing-conference/"


class _Today(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 8)


@pytest.fixture(autouse=True)
def _pinned_clock(monkeypatch):
    monkeypatch.setattr(ahe, "date", _Today)


def _resp(status, body, url=""):
    text = body if isinstance(body, str) else json.dumps(body)
    return Resp(status=status, text=text, headers={}, url=url, blocked=status in (403, 429, 503, 202))


class FakeFetcher:
    """Serves the fixtures; records every request."""

    def __init__(self, events=None, pages=None, events_status=200, pages_status=200):
        self.events = EVENTS if events is None else events
        self.pages = PAGES if pages is None else pages
        self.events_status = events_status
        self.pages_status = pages_status
        self.calls = []

    def get(self, url, accept="*/*"):
        self.calls.append((url, accept))
        if "/wp/v2/events" in url:
            if self.events_status != 200:
                return _resp(self.events_status, "<html>Just a moment...</html>", url)
            page = int(re.search(r"[?&]page=(\d+)", url).group(1))
            if page == 1:
                return _resp(200, self.events, url)
            return _resp(400, {"code": "rest_post_invalid_page_number"}, url)     # WordPress, past the last page
        if "/wp/v2/pages" in url:
            if self.pages_status != 200:
                return _resp(self.pages_status, "<html>Just a moment...</html>", url)
            slugs = url.split("slug=")[1].split("&")[0].split(",")
            return _resp(200, [p for p in self.pages if p["slug"] in slugs], url)
        raise AssertionError(f"unexpected URL {url}")


def _ext(**kw):
    e = A({"id": 53})
    e._fetcher = FakeFetcher(**kw)
    return e


def _shells(**kw):
    e = _ext(**kw)
    return e, {s["booking_url"]: s for s in e.list_shells_override()}


def _detail(url, llm=lambda _p: None, **kw):
    e, shells = _shells(**kw)
    return e.extract_detail(None, shells[url], llm)


# ---------------------------------------------------------------------------------------------------------
# declaration
# ---------------------------------------------------------------------------------------------------------
def test_declared_as_an_api_feed_with_specialty_v2():
    assert A.SOURCE_TYPE == "api_feed"
    assert A.SPECIALTY_V2 is True


def test_no_custom_user_agent_and_no_browser_or_html_walker_left():
    src = inspect.getsource(ahe)
    assert "User-Agent" not in src and "user_agent" not in src.lower()
    assert not hasattr(ahe, "fetch_html") and not hasattr(ahe, "LISTING_URL")     # the HTML listing walk and its fetcher are gone
    assert "browser" not in inspect.getsource(A.list_shells_override).lower()
    assert "ALT_PROFILE" not in inspect.getsource(A)


def test_specialty_rule_is_called_with_v2(monkeypatch):
    seen = {}

    def fake(title, desc=None, v2=False):
        seen["v2"] = v2
        return None
    monkeypatch.setattr(ahe, "classify_specialty", fake)
    assert A._title_specialty("Lifelong Learning Symposium", v2=True) is None
    assert seen == {"v2": True}
    # fix wave 3 (M2): v2 only when the caller says so (specialty_v2_active: SPECIALTY_V2 AND the contract on); the
    # default is the pre-Brief-F v1 call
    assert A._title_specialty("Lifelong Learning Symposium") is None
    assert seen == {"v2": False}


# ---------------------------------------------------------------------------------------------------------
# listing
# ---------------------------------------------------------------------------------------------------------
def test_listing_reads_the_events_api_only_and_stops_on_the_400_after_the_last_page():
    e, shells = _shells()
    urls = [u for u, _a in e._fetcher.calls]
    events_calls = [u for u in urls if "/wp/v2/events" in u]
    assert len(events_calls) == 1                       # 8 items < per_page: no second page asked
    assert events_calls[0].startswith("https://advance-he.ac.uk/wp-json/wp/v2/events?per_page=100&page=1")
    assert all(a.startswith("application/json") for _u, a in e._fetcher.calls)
    assert not any("advance-he.ac.uk/events/" in u and "wp-json" not in u for u in urls)   # no HTML page fetched


def test_listing_pages_on_until_a_short_page_or_a_400():
    full = [dict(EVENTS[0], id=1000 + i, link=f"https://advance-he.ac.uk/events/x-{i}/") for i in range(100)]
    e = A({"id": 53})
    e._fetcher = FakeFetcher(events=full)
    e.list_shells_override()
    ev_calls = [u for u, _a in e._fetcher.calls if "/wp/v2/events" in u]
    assert len(ev_calls) == 2                           # page 1 full -> page 2 asked -> 400 -> stop
    assert "page=2" in ev_calls[1]


def test_listing_keeps_upcoming_dated_events_and_drops_past_and_undated():
    _e, shells = _shells()
    assert set(shells) == {WEBINAR, ATHENA_PAID, ATHENA_FREE, GOV_CONF, EDI, SLP, LEADING_DEPTS, MENTAL}
    # past (10 Nov 2026) and "no session row at all" items are not listed


def test_shell_carries_the_events_own_page_as_source_and_booking_url_and_its_dates():
    _e, shells = _shells()
    s = shells[GOV_CONF]
    assert s["booking_url"] == s["source_url"] == GOV_CONF
    assert (s["start_date"], s["end_date"]) == ("2026-12-08", "2026-12-08")
    assert shells[SLP]["start_date"] == "2027-04-15" and shells[SLP]["end_date"] == "2027-05-21"
    assert shells[EDI]["start_date"] == "2027-04-14" and shells[EDI]["end_date"] == "2027-04-15"


def test_start_time_comes_from_the_sites_own_session_epoch_in_london_time():
    _e, shells = _shells()
    assert shells[WEBINAR]["start_time"] == "12:00"          # 1800273600 = 2027-01-18 12:00 GMT


def test_programme_event_takes_its_h1_from_the_pages_record_not_the_cms_title():
    _e, shells = _shells()
    assert shells[GOV_CONF]["title"] == "Governance Conference 2026: Governing and Leading Transformation"
    assert shells[EDI]["title"] == "Equality, Diversity and Inclusion Conference 2027: Inclusion that works"
    # an /events/ item keeps its API title
    assert shells[WEBINAR]["title"] == "Governance Effectiveness Framework Webinar 2"


def test_events_api_blocked_means_no_listing_and_no_html_fallback():
    e = A({"id": 53})
    e._fetcher = FakeFetcher(events_status=403)
    assert e.list_shells_override() == []              # [] (not None: None would start the challenged DOM walker)


def test_unreadable_pages_api_leaves_programme_events_out_but_keeps_the_webinars():
    _e, shells = _shells(pages_status=403)
    assert GOV_CONF not in shells and EDI not in shells and SLP not in shells
    assert WEBINAR in shells and ATHENA_PAID in shells


def test_programme_page_without_a_record_is_listed_under_its_cms_title_and_asserts_no_place():
    e = A({"id": 53})
    e._fetcher = FakeFetcher(pages=[])
    shells = {s["booking_url"]: s for s in e.list_shells_override()}
    s = shells[GOV_CONF]
    assert s["title"] == "Governance Conference 2026"
    d = e.extract_detail(None, s, lambda _p: None)
    assert "event_format" not in d and "city" not in d and "venue_name" not in d
    assert "event_format" not in d["_evidence"]


def test_the_fetcher_is_the_projects_structured_fetcher():
    from extractors.structured import Fetcher
    assert isinstance(A({"id": 53})._fetch(), Fetcher)


# ---------------------------------------------------------------------------------------------------------
# detail: dates, place, fees, evidence
# ---------------------------------------------------------------------------------------------------------
def test_detail_for_a_conference_dates_venue_city_fees_and_evidence():
    d = _detail(GOV_CONF)
    assert (d["start_date"], d["end_date"]) == ("2026-12-08", "2026-12-08")
    assert d["conference_name"] == "Governance Conference 2026: Governing and Leading Transformation"
    assert d["event_type"] == "conference"
    assert d["event_format"] == "in_person"
    assert d["venue_name"] == "Leonardo Royal Hotel London City"      # "View the programme" button text is not venue
    assert d["city"] == "London"
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in d["pricing_tiers"]] == [
        ("Registration · Member", 400.0, "GBP"), ("Registration · Non-Member", 530.0, "GBP")]
    assert {"conference_name", "start_date", "end_date", "event_format", "city", "venue_name"} <= set(d["_evidence"])


def test_evidence_texts_carry_the_api_item_for_the_data_contract():
    d = _detail(GOV_CONF)
    own = [t for t in d["_evidence_texts"] if t[2] == "structured"]
    assert own and all(t[0] == GOV_CONF and t[1] == "own_page" for t in own)
    joined = "\n".join(t[3] for t in own)
    assert "Governance Conference 2026 Member Ticket £400" in joined       # one fee row per line (fee_rules reads lines)
    assert "Leonardo Royal Hotel London City" in joined                    # the banner text that backs venue / city


def test_a_sparse_page_defaults_to_online_but_that_default_is_not_evidence():
    d = _detail(ATHENA_PAID)                       # nothing on the item says where or how: the sector default
    assert d["event_format"] == "online"
    assert "event_format" not in d["_evidence"]    # a stored (remediator-found) format is never overwritten by it
    assert not d.get("description") and "city" not in d and "venue_name" not in d


def test_a_webinar_title_is_a_stated_online_signal_and_start_time_is_evidence():
    d = _detail(WEBINAR)
    assert d["event_format"] == "online" and "event_format" in d["_evidence"]
    assert d["start_time"] == "12:00" and "start_time" in d["_evidence"]
    assert [(t["tier_label"], t["price_gbp"]) for t in d["pricing_tiers"]] == [("Registration · Member", 0.0)]


def test_a_place_the_api_does_not_carry_is_left_unset_not_guessed():
    d = _detail(SLP)                       # programme page whose banner has no "<date>, <venue>" line
    assert "city" not in d and "venue_name" not in d
    assert "city" not in d["_evidence"] and "venue_name" not in d["_evidence"]


def test_a_stated_in_person_venue_is_taken_from_the_banner_line():
    d = _detail(MENTAL)
    assert (d["event_format"], d["venue_name"], d["city"]) == ("in_person", "Park Plaza Leeds", "Leeds")


def test_multi_day_range_and_programme_dates():
    d = _detail(SLP)
    assert (d["start_date"], d["end_date"]) == ("2027-04-15", "2027-05-21")
    assert "sessions" not in d             # one schedule row = one span; sessions only for several rows


def test_athena_swan_paid_ticket_is_the_apis_25_15_and_the_awards_in_the_title_is_not_a_grant():
    d = _detail(ATHENA_PAID)
    assert [(t["tier_label"], t["price_gbp"]) for t in d["pricing_tiers"]] == [
        ("Registration · Member", 25.15), ("Registration · Non-Member", 25.15)]
    f = _detail(ATHENA_FREE)
    assert [(t["tier_label"], t["price_gbp"]) for t in f["pricing_tiers"]] == [
        ("Registration · Member", 0.0), ("Registration · Non-Member", 0.0)]


def test_fees_are_ticket_prices_only_dinner_and_meal_rows_are_dropped_and_products_are_named():
    d = _detail(EDI)
    labels = [t["tier_label"] for t in d["pricing_tiers"]]
    assert not any("Dinner" in x or "Meal" in x for x in labels)
    assert [t["price_gbp"] for t in d["pricing_tiers"]] == [375.0, 500.0, 375.0, 500.0, 715.0, 955.0]
    # several products: every label (the first row included) names its own product
    assert labels[0] == "Registration · EDI Conference 2027 – 1 day attendance 15 April · Member"
    assert len(set(labels)) == len(labels)


def test_two_row_member_table_keeps_the_short_labels_and_early_booking_is_early_bird():
    html = ('<h2>Event prices</h2><table><tr><td>Prog 26/27 – Member Ticket</td><td>Member Ticket</td><td>&pound;930</td></tr>'
            '<tr><td>Prog 26/27 – Early Booking Member Ticket</td><td>Member Ticket (Early Bird)</td><td>&pound;885</td></tr>'
            '<tr><td>Prog 26/27 – Non-Member Ticket</td><td>Non-Member ticket</td><td>&pound;1240</td></tr></table>')
    t = A._pricing(html, title="Prog")
    assert [(x["tier_label"], x["price_gbp"], x["is_early_bird"]) for x in t] == [
        ("Registration · Member", 930.0, False), ("Registration · Member · Early Bird", 885.0, True),
        ("Registration · Non-Member", 1240.0, False)]


def test_membership_and_exam_rows_are_not_ticket_prices():
    html = ('<h2>Event prices</h2><table><tr><td>Annual membership subscription</td><td>Member</td><td>&pound;120</td></tr>'
            '<tr><td>Course</td><td>Delegate</td><td>&pound;300</td></tr></table>')
    assert [x["price_gbp"] for x in A._pricing(html, title="Course")] == [300.0]


def test_a_multi_row_schedule_gives_future_sessions_only():
    two = ('<div class="event-details__outer-wrapper"><h2>Event type</h2><p>Workshop</p><h2>Event times</h2>'
           '<p class="event-details__schedule-datetime">Mon 7 Dec 2026 &#8211; Mon 7 Dec 2026</p>'
           '<p class="event-details__schedule-datetime">Tue 12 Jan 2027 &#8211; Tue 12 Jan 2027</p>'
           '<p class="event-details__schedule-datetime">Tue 9 Feb 2027 &#8211; Wed 10 Feb 2027</p></div>')
    item = dict(EVENTS[0], id=9001, link="https://advance-he.ac.uk/events/multi-session-x/",
                title={"rendered": "Multi session X"}, content={"rendered": two})
    e = A({"id": 53})
    e._fetcher = FakeFetcher(events=[item], pages=[])
    s = e.list_shells_override()[0]
    assert (s["start_date"], s["end_date"]) == ("2027-01-12", "2027-02-10")       # 7 Dec 2026 is before the pinned today
    d = e.extract_detail(None, s, lambda _p: None)
    assert [(x["start_date"], x["end_date"]) for x in d["sessions"]] == [("2027-01-12", None), ("2027-02-09", "2027-02-10")]


def test_detail_never_touches_the_browser_page():
    class Boom:
        def __getattr__(self, name):
            raise AssertionError(f"page.{name} used")
    e, shells = _shells()
    for s in shells.values():
        e.extract_detail(Boom(), s, lambda _p: None)
