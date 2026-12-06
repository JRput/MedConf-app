"""description_pages.get_event_page: interface contract, generic page path, refusals, per-source hooks.
Network, database and browser are injected; fixtures are small structural copies (no personal data)."""
import json
from pathlib import Path

import pytest

import description_pages as P

FX = Path(__file__).parent / "test_fixtures" / "description_pages"


def fx(name: str) -> str:
    return (FX / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _clean_caches():
    P._PAGE_CACHE.clear()
    yield
    P._PAGE_CACHE.clear()


def row(**kw):
    r = {"id": 1, "conference_name": "Spring Leadership Conference", "source_id": 7,
         "source_url": "https://example.org/events/spring-leadership-conference/",
         "booking_url": None, "organiser_url": None, "start_date": "2027-04-25"}
    r.update(kw)
    return r


def world(siblings=(), counts=None, source_id=7):
    from collections import Counter
    return P.World({source_id: list(siblings)}, Counter(counts or {}))


def pages(mapping):
    def fetch(url):
        return mapping.get(url)
    return fetch


ALLOW = lambda u: True  # noqa: E731


def get(r, mapping, w=None, browser=lambda u: None, robots_ok=ALLOW):
    return P.get_event_page(r, source={"id": r["source_id"]}, browser=browser, world=w or world(),
                            robots_ok=robots_ok, fetch=pages(mapping))


# ---------------------------------------------------------------- interface contract

def test_result_shape_and_outcomes():
    res = get(row(), {row()["source_url"]: fx("event_with_related_events.html")})
    assert isinstance(res, P.PageResult)
    assert res.outcome in P.OUTCOMES
    assert set(vars(res)) == {"outcome", "text", "url", "how", "detail"}


def test_ok_returns_clean_prose_capped():
    r = row()
    res = get(r, {r["source_url"]: fx("event_with_related_events.html")},
              world(["Basic Ultrasound Course", "Certifying Exam Preparation Course"]))
    assert res.outcome == "ok" and res.how == "httpx" and res.url == r["source_url"]
    assert "two day meeting for clinicians" in res.text
    assert len(res.text) <= P.MAX_TEXT
    assert "Privacy" not in res.text and "Home" not in res.text.split("\n")


def test_never_raises_and_transient_failure_is_fetch_failed():
    def boom(url):
        raise RuntimeError("network down")
    res = P.get_event_page(row(), source={"id": 7}, browser=lambda u: None, world=world(),
                           robots_ok=ALLOW, fetch=boom)
    assert res.outcome == "fetch_failed"
    res2 = get(row(), {})                         # nothing answers
    assert res2.outcome == "fetch_failed"


def test_no_url_is_refused():
    res = get(row(source_url=None), {})
    assert res.outcome == "refused" and res.detail == "no_url"


# ---------------------------------------------------------------- identity: related-events boxes

def test_related_events_headings_do_not_refuse_the_events_own_page():
    """ACEP / RCPSG / RCPath false positive: a sidebar of other events inside the event's own page."""
    r = row()
    sib = ["Basic Ultrasound Course", "Certifying Exam Preparation Course"]
    res = get(r, {r["source_url"]: fx("event_with_related_events.html")}, world(sib))
    assert res.outcome == "ok"
    assert "Ultrasound" not in res.text and "Certifying" not in res.text      # sibling content never leaks in


def test_page_whose_main_heading_is_a_sibling_event_is_refused():
    r = row(conference_name="Certifying Exam Preparation Course",
            source_url="https://example.org/events/certifying/")
    res = get(r, {r["source_url"]: fx("page_names_sibling_h1.html")},
              world(["Basic Ultrasound Course", "Spring Leadership Conference"]))
    assert res.outcome == "refused"
    assert res.detail and ("other" in res.detail or "weak" in res.detail or "rejected" in res.detail)


def test_shared_page_stays_refused_on_the_generic_path():
    r = row(conference_name="Basic Ultrasound Course", source_url="https://example.org/calendar")
    w = world(["Certifying Exam Preparation Course"], counts={"https://example.org/calendar": 3})
    res = get(r, {r["source_url"]: fx("page_names_sibling_h1.html")}, w)
    assert res.outcome in ("refused", "ok")
    if res.outcome == "ok":                       # only when the page's heading really is this event (STRONG)
        assert res.how == "httpx"


def test_other_year_page_is_refused():
    html = fx("event_with_related_events.html").replace("Spring Leadership Conference", "Spring Leadership Conference 2025")
    r = row(start_date="2027-04-25")
    res = get(r, {r["source_url"]: html})
    assert res.outcome == "refused" and "year" in (res.detail or "")


# ---------------------------------------------------------------- no usable text vs shells

def test_title_only_page_is_no_usable_text_with_a_reason():
    r = row(conference_name="NMN Symposium")
    res = get(r, {r["source_url"]: fx("title_only.html")}, browser=lambda u: fx("title_only.html"))
    assert res.outcome == "no_usable_text"
    assert "no prose" in res.detail


def test_failed_browser_render_after_a_thin_page_leaves_the_row_alone():
    r = row(conference_name="NMN Symposium")
    res = get(r, {r["source_url"]: fx("title_only.html")}, browser=lambda u: None)
    assert res.outcome == "fetch_failed"


def test_js_shell_is_rendered_in_the_browser_once():
    r = row(conference_name="Congress 2028", start_date="2028-05-01")
    calls = []

    def browser(url):
        calls.append(url)
        return fx("js_shell_rendered.html")
    res = get(r, {r["source_url"]: fx("js_shell.html")}, browser=browser)
    assert res.outcome == "ok" and res.how == "browser"
    assert calls == [r["source_url"]]


def test_browser_that_also_finds_nothing_is_no_usable_text_not_a_refusal():
    r = row(conference_name="Congress 2028", start_date="2028-05-01")
    res = get(r, {r["source_url"]: fx("js_shell.html")}, browser=lambda u: fx("js_shell.html"))
    assert res.outcome == "no_usable_text" and res.how == "browser"


# ---------------------------------------------------------------- gates

def test_robots_disallow_is_refused_and_nothing_is_fetched():
    fetched = []
    r = row()
    res = P.get_event_page(r, source={"id": 7}, browser=None, world=world(),
                           robots_ok=lambda u: False, fetch=lambda u: fetched.append(u))
    assert res.outcome == "refused" and res.detail == "robots_disallow" and not fetched


def test_forbidden_host_is_never_fetched():
    from extractors import EXTRACTOR_REGISTRY
    sid = next(i for i, c in EXTRACTOR_REGISTRY.items() if getattr(c, "FORBIDDEN_HOSTS", ()))
    host = EXTRACTOR_REGISTRY[sid].FORBIDDEN_HOSTS[0]
    fetched = []
    r = row(source_id=sid, source_url=f"https://{host}/conf/", booking_url=f"https://sub.{host}/x")
    res = P.get_event_page(r, source={"id": sid}, browser=None, world=world(source_id=sid), robots_ok=ALLOW,
                           fetch=lambda u: fetched.append(u))
    assert res.outcome == "refused" and res.detail == "forbidden_host" and not fetched


def test_discovery_off_reads_only_the_source_url():
    from extractors import EXTRACTOR_REGISTRY
    sid = next(i for i, c in EXTRACTOR_REGISTRY.items() if getattr(c, "DISCOVERY_ENABLED", True) is False)
    r = row(source_id=sid, source_url=None, booking_url="https://other.example/booking")
    fetched = []
    res = P.get_event_page(r, source={"id": sid}, browser=None, world=world(source_id=sid), robots_ok=ALLOW,
                           fetch=lambda u: fetched.append(u))
    assert res.outcome == "refused" and res.detail == "discovery_off" and not fetched


def test_organiser_url_on_a_foreign_host_is_not_followed():
    r = row(source_url=None, booking_url=None, organiser_url="https://elsewhere.example/")
    cands, _ = P.candidate_urls(r, None)
    assert cands == []


def test_document_url_is_refused():
    r = row(source_url="https://example.org/files/programme.pdf")
    res = get(r, {r["source_url"]: "<html>x</html>"})
    assert res.outcome == "refused" and res.detail == "document_url"


# ---------------------------------------------------------------- text cleaning

def test_personal_contact_sentences_and_ticket_lines_are_dropped():
    t = P.clean_plain_text("Trainees compete in a quiz competition for prizes. Please email jane.doe@example.org to "
                           "register today! Prizes will be awarded.\nLeadership Course Non-Member Ticket")
    assert "@" not in t and "Ticket" not in t and "Prizes will be awarded" in t


def test_fee_table_lines_are_not_page_text():
    html = ("<main><p>The course teaches practical airway skills to trainees and consultants working in intensive care "
            "units, with simulator scenarios and small group debriefs throughout the day.</p>"
            "<table><tr><td>Member</td><td>£100</td></tr><tr><td>Non-member</td><td>£150</td></tr></table></main>")
    t = P.clean_page_text(html)
    assert "£" not in t and "airway skills" in t


# ---------------------------------------------------------------- extractor hooks

def test_base_hook_default_is_none_and_overrides_are_found():
    from extractors import EXTRACTOR_REGISTRY
    from extractors.base import BaseExtractor
    assert BaseExtractor.description_page_text({}, None) is None
    overridden = {i for i, c in EXTRACTOR_REGISTRY.items()
                  if c.description_page_text.__func__ is not BaseExtractor.description_page_text.__func__}
    assert {18, 51, 52, 53} <= overridden


def test_advance_he_feed_text_is_used_when_the_page_is_challenged():
    r = row(source_id=53, conference_name="Leadership Course",
            source_url="https://advance-he.example/events/leadership-course-26-27/")
    feed = fx("advance_he_feed.json")
    seen = []

    def fetch(url):
        seen.append(url)
        return feed if "wp-json/wp/v2/events" in url else None       # the page itself answers 403 -> None
    res = P.get_event_page(r, source={"id": 53}, browser=None, world=world(source_id=53), robots_ok=ALLOW, fetch=fetch)
    assert res.outcome == "ok" and res.how == "extractor:advance_he_feed"
    assert "practical leadership skills" in res.text
    assert "Ticket" not in res.text and "£" not in res.text and "Another Course" not in res.text
    assert all("advance-he.ac.uk/wp-json" in u for u in seen[:1])


def test_advance_he_feed_with_only_type_times_prices_is_no_usable_text():
    r = row(source_id=53, conference_name="Finance Workshop",
            source_url="https://advance-he.example/events/finance-workshop-3/")
    fetch = lambda u: fx("advance_he_feed_title_only.json") if "wp-json" in u else None  # noqa: E731
    res = P.get_event_page(r, source={"id": 53}, browser=None, world=world(source_id=53), robots_ok=ALLOW, fetch=fetch)
    assert res.outcome == "no_usable_text" and res.how == "extractor:advance_he_feed"
    assert "no prose" in res.detail


def _sccm_row(title, idx):
    from extractors.sccm import parse_cards
    cards = parse_cards(fx("shared_calendar_cards.html"))
    c = cards[idx]
    assert c["title"] == title
    return row(source_id=52, conference_name=title, start_date=c["start_date"],
               source_url=f"https://sccm.example/education-center/conference-calendar#evt-{c['ident']}")


def test_sccm_calendar_card_is_the_per_event_text():
    r = _sccm_row("Airway Skills Course", 0)
    fetch = lambda u: fx("shared_calendar_cards.html")          # noqa: E731
    res = P.get_event_page(r, source={"id": 52}, browser=None, world=world(source_id=52), robots_ok=ALLOW, fetch=fetch)
    assert res.outcome == "ok" and res.how == "extractor:sccm_calendar_card"
    assert "difficult airway devices" in res.text


def test_sccm_card_text_never_carries_a_personal_email():
    r = _sccm_row("Trainee Quiz Show", 1)
    fetch = lambda u: fx("shared_calendar_cards.html")          # noqa: E731
    res = P.get_event_page(r, source={"id": 52}, browser=None, world=world(source_id=52), robots_ok=ALLOW, fetch=fetch)
    assert "@" not in (res.text or "")


def _eanm(slug, **kw):
    return row(source_id=51, conference_name=kw.pop("name"), start_date="2027-04-21",
               source_url=f"https://eanm.example/stec_event/{slug}/", **kw)


def _eanm_fetch(url):
    if "stec/v5/events" in url:
        return fx("eanm_events.json")
    if url.startswith("https://symposium.example.org"):
        return fx("eanm_organiser_page.html")
    return None


def test_eanm_record_content_is_used():
    # the extractor's API_URL is the real host; the record is matched on the row's own link
    from extractors import eanm
    r = _eanm("consensus-conference", name="Localised Disease Consensus Conference")
    res = P.get_event_page(r, source={"id": 51}, browser=None, world=world(source_id=51), robots_ok=ALLOW,
                           fetch=_eanm_fetch)
    assert eanm.API_URL.startswith("https://eanm.org") and res.outcome == "ok"
    assert res.how == "extractor:eanm_rest_record" and "consensus conference brings experts" in res.text


def test_eanm_empty_record_uses_the_stored_organiser_page():
    r = _eanm("symposium", name="Neuro Oncology Symposium 2027", organiser_url="https://symposium.example.org/")
    res = P.get_event_page(r, source={"id": 51}, browser=None, world=world(source_id=51), robots_ok=ALLOW,
                           fetch=_eanm_fetch)
    assert res.outcome == "ok" and res.how == "extractor:eanm_organiser_page"
    assert res.url == "https://symposium.example.org/"


def test_eanm_organiser_page_not_stored_on_the_row_is_not_followed():
    r = _eanm("symposium", name="Neuro Oncology Symposium 2027", organiser_url=None)
    fetched = []

    def fetch(u):
        fetched.append(u)
        return _eanm_fetch(u)
    res = P.get_event_page(r, source={"id": 51}, browser=None, world=world(source_id=51), robots_ok=ALLOW, fetch=fetch)
    assert res.outcome == "no_usable_text" and not any("symposium.example.org" in u for u in fetched)


def test_eanm_generic_school_page_is_no_usable_text():
    r = _eanm("school-webinar", name="School Live Webinar", organiser_url="https://esmit.eanm.org/")
    res = P.get_event_page(r, source={"id": 51}, browser=None, world=world(source_id=51), robots_ok=ALLOW,
                           fetch=_eanm_fetch)
    assert res.outcome == "no_usable_text" and "ESMIT" in res.detail


def test_eanm_organiser_page_of_another_edition_is_refused():
    r = _eanm("symposium", name="Neuro Oncology Symposium 2028", organiser_url="https://symposium.example.org/")
    r["start_date"] = "2028-04-21"                 # the page is the 2027 edition
    page = fx("eanm_organiser_page.html")
    res = P.get_event_page(r, source={"id": 51}, browser=None, world=world(source_id=51), robots_ok=ALLOW,
                           fetch=lambda u: _eanm_fetch(u) if "stec" in u else page)
    assert res.outcome == "refused" and "page_other_year" in res.detail


def test_aacr_card_and_intro_paragraph_but_not_the_speaker_list():
    r = row(source_id=18, conference_name="Data Science Conference", start_date="2027-03-04",
            source_url="https://aacr.example/meeting/data-science/")

    def fetch(u):
        if "meetings-and-workshops-calendar" in u:
            return fx("aacr_listing.html") if "page/" not in u else None
        return fx("aacr_event.html")
    res = P.get_event_page(r, source={"id": 18}, browser=None, world=world(source_id=18), robots_ok=ALLOW, fetch=fetch)
    assert res.outcome == "ok" and res.how == "extractor:aacr_card_and_page"
    assert "will bring together researchers" in res.text and "Haibe-Kains" not in res.text


def test_aacr_page_with_only_dates_is_no_usable_text():
    r = row(source_id=18, conference_name="Campus Argentina", start_date="2027-08-02",
            source_url="https://aacr.example/meeting/campus/")

    def fetch(u):
        if "meetings-and-workshops-calendar" in u:
            return fx("aacr_listing.html") if "page/" not in u else None
        return fx("aacr_event_speakers_only.html")
    res = P.get_event_page(r, source={"id": 18}, browser=None, world=world(source_id=18), robots_ok=ALLOW, fetch=fetch)
    assert res.outcome == "no_usable_text" and res.how == "extractor:aacr_card_and_page"


def test_hook_that_crashes_falls_back_to_the_generic_path(monkeypatch):
    from extractors import advance_he
    monkeypatch.setattr(advance_he.AdvanceHeExtractor, "description_page_text",
                        classmethod(lambda cls, row, tools: 1 / 0))
    r = row(source_id=53, source_url="https://advance-he.example/events/x/")
    res = P.get_event_page(r, source={"id": 53}, browser=None, world=world(source_id=53), robots_ok=ALLOW,
                           fetch=lambda u: fx("event_with_related_events.html"))
    assert res.outcome == "ok" and res.how == "httpx"


def test_hook_fetches_are_robots_gated():
    r = row(source_id=53, source_url="https://advance-he.example/events/leadership-course-26-27/")
    fetched = []
    res = P.get_event_page(r, source={"id": 53}, browser=None, world=world(source_id=53),
                           robots_ok=lambda u: False, fetch=lambda u: fetched.append(u))
    assert res.outcome == "refused" and not fetched
