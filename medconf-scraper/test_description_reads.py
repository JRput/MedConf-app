"""E3: every event page the scraper reads is readable for descriptions.

Identity: the event's OWN stored URL is accepted as its page (RCR portal pages naming related events, ESGE / RSNA home
pages whose heading is a tagline, AAGL pages with prev / next event links) while the foreign-year, shared-page,
related-events and sibling protections stay. Thin pages: a page that publishes no event text is a precise
no_usable_text, never a refusal. Render wait: bounded, adaptive, tested with a fake page. Fixtures are structural
copies (no personal data) in test_fixtures/descriptions/pages."""
from collections import Counter
from pathlib import Path

import pytest

import description_pages as P

FX = Path(__file__).parent / "test_fixtures" / "descriptions" / "pages"


@pytest.fixture(autouse=True)
def _clean_caches():
    P._PAGE_CACHE.clear()
    yield
    P._PAGE_CACHE.clear()


def live(name: str) -> str:
    return (FX / name).read_text(encoding="utf-8")


def world(sid, siblings=(), counts=None, reads=None):
    return P.World({sid: list(siblings)}, Counter(counts or {}), read_counts=None if reads is None else Counter(reads))


# ---------------------------------------------------------------- is_own_url

def test_is_own_url_same_page_and_slug_redirect_only():
    r = {"source_url": "https://my.rcr.ac.uk/event/a2GdO0000005c4f", "booking_url": None}
    assert P.is_own_url(r, "https://my.rcr.ac.uk/event/a2GdO0000005c4f")
    assert P.is_own_url(r, "https://www.my.rcr.ac.uk/event/a2GdO0000005c4f/?tab=Overview#x")
    assert P.is_own_url(r, "https://my.rcr.ac.uk/event/a2GdO0000005c4f/ai-fundamentals-feb-2027")   # redirect appended a slug
    assert not P.is_own_url(r, "https://my.rcr.ac.uk/event/a2GdO0000009999")                        # another event
    assert not P.is_own_url(r, "https://other.example/event/a2GdO0000005c4f")                       # another host
    listing = {"source_url": "https://example.org/events", "booking_url": None}
    assert not P.is_own_url(listing, "https://example.org/events/some-other-event")                 # a one-level listing owns nothing below it
    assert not P.is_own_url(r, "")


# ---------------------------------------------------------------- RCR portal: the page names related events

RCR = {"id": 1674, "source_id": 12, "conference_name": "AI fundamentals for imaging and healthcare (February 2027)",
       "start_date": "2027-02-23", "end_date": "2027-02-23",
       "source_url": "https://my.rcr.ac.uk/event/a2GdO0000005c4f",
       "booking_url": "https://my.rcr.ac.uk/event/a2GdO0000005c4f"}
RCR_SIBLINGS = ["REALM: 8th National Radiology Events and Learning Conference",
                "AI in healthcare: Implementation, regulation and clinical best practice (May)",
                "The 4th Annual Bristol and RCR Gynaecology Oncology Course 2027"]


def test_rcr_1674_own_page_with_related_event_headings_is_read_without_the_siblings():
    w = world(12, RCR_SIBLINGS)
    landed = RCR["source_url"] + "/ai-fundamentals-for-imaging-and-healthcare-february-2027"
    for url in (RCR["source_url"], landed):
        res = P.page_from_html(RCR, url, live("rcr_portal_1674.html"), world=w)
        assert res.outcome == "ok", res
        assert "equips you with the practical understanding" in res.text
        assert "REALM" not in res.text and "Clinical Best Practice (May)" not in res.text and "national conference on radiology" not in res.text


def test_rcr_page_is_still_refused_when_it_is_not_the_events_own_url():
    w = world(12, RCR_SIBLINGS)
    res = P.page_from_html(RCR, "https://my.rcr.ac.uk/event/a2GdO00000099999", live("rcr_portal_1674.html"), world=w)
    assert res.outcome == "refused" and res.detail == "own_page_names_other_shell"


def test_rcr_page_is_refused_when_another_row_reads_the_same_url():
    w = world(12, RCR_SIBLINGS, counts={RCR["source_url"]: 2}, reads={RCR["source_url"]: 2})
    res = P.page_from_html(RCR, RCR["source_url"], live("rcr_portal_1674.html"), world=w)
    assert res.outcome == "refused"


def test_related_events_cut_covers_you_may_also_be_interested_in():
    html = ("<main><h1>Course X 2027</h1><p>" + "This course covers imaging basics in depth. " * 12 + "</p>"
            "<h2>You may also be interested in</h2><p>Another course about something else entirely, with prose.</p></main>")
    out = P.cut_other_events({"conference_name": "Course X 2027"}, html)
    assert "Another course" not in out and "imaging basics" in out


# ---------------------------------------------------------------- ESGE / RSNA: the heading is a tagline

ESGE = {"id": 4004, "source_id": 162, "conference_name": "ESGE Days 2027", "start_date": "2027-04-29", "end_date": "2027-05-01",
        "source_url": "https://www.esgedays.org/", "booking_url": "https://www.esgedays.org/"}
RSNA = {"id": 3144, "source_id": 107, "conference_name": "RSNA Annual Meeting 2027", "start_date": "2027-11-14",
        "end_date": "2027-11-18", "source_url": "https://www.rsna.org/annual-meeting",
        "booking_url": "https://www.rsna.org/annual-meeting"}


def test_esge_4004_home_page_with_a_tagline_heading_is_its_own_page():
    res = P.page_from_html(ESGE, ESGE["source_url"], live("esge_days_home.html"), world=world(162))
    assert res.outcome == "ok", res
    assert "Lisbon" in res.text and "live demonstrations" in res.text


def test_rsna_3144_organiser_citations_by_other_sources_do_not_make_the_page_shared():
    url = RSNA["source_url"]
    cited = world(107, counts={url: 5}, reads={url: 1})        # four aggregator rows cite it as organiser_url only
    res = P.page_from_html(RSNA, url, live("rsna_annual_meeting.html"), world=cited)
    assert res.outcome == "ok", res
    assert "largest radiology forum" in res.text
    read_twice = world(107, counts={url: 2}, reads={url: 2})   # another row's own page is this URL
    res2 = P.page_from_html(RSNA, url, live("rsna_annual_meeting.html"), world=read_twice)
    assert res2.outcome == "refused" and res2.detail == "weak:acronym_row"


def test_a_tagline_page_that_never_names_the_event_is_still_refused():
    other = ("<html><head><title>Other Congress</title></head><body><main><h1>Europe's premier cardiology meeting</h1>"
             "<p>" + "A congress about heart rhythm disorders, devices and ablation techniques. " * 8 + "</p></main></body></html>")
    res = P.page_from_html(ESGE, ESGE["source_url"], other, world=world(162))
    assert res.outcome == "refused" and res.detail == "weak:acronym_row"


# ---------------------------------------------------------------- AAGL: prev / next event links after the heading

AAGL = {"id": 2166, "source_id": 48, "conference_name": "22nd AAGL International Congress", "start_date": "2027-06-16",
        "end_date": "2027-06-19", "source_url": "https://aagl.org/event/22nd-aagl-international-congress/",
        "booking_url": "https://aagl.org/event/22nd-aagl-international-congress/"}
AAGL_SIBLINGS = ["23rd AAGL International Congress", "Minimally Invasive Gynecologic Surgery Course and Cadaver Lab",
                 "56th Global Congress on MIGS"]


def test_aagl_2166_prev_next_event_navigation_does_not_cut_the_event_description():
    w = world(48, AAGL_SIBLINGS)
    scoped, why = P.check_identity(AAGL, AAGL["source_url"], P.content_html(live("aagl_22nd_congress.html")),
                                   shell_titles=AAGL_SIBLINGS, own_url=True)
    assert why is None
    text = P.clean_page_text(scoped)
    assert "Polish Society" in text and "Save the Date" in text      # old window stopped at the prev/next links: title only
    res = P.page_from_html(AAGL, AAGL["source_url"], live("aagl_22nd_congress.html"), world=w)
    assert res.outcome == "no_usable_text"                      # the page itself is a save-the-date strip: honest, precise
    assert "publishes no event text" in res.detail


# ---------------------------------------------------------------- pages that publish no event text

def test_esmo_page_without_event_text_is_a_precise_no_usable_text():
    row = {"id": 3118, "source_id": 17, "conference_name": "ESMO Preceptorship on Skin Tumours 2027: Lugano",
           "start_date": "2027-05-05", "end_date": "2027-05-06",
           "source_url": "https://www.esmo.org/meeting-calendar/esmo-preceptorship-on-skin-tumours-2027-lugano"}
    res = P.page_from_html(row, row["source_url"], live("esmo_preceptorship_unpublished.html"), world=world(17))
    assert res.outcome == "no_usable_text" and "publishes no event text" in res.detail


def test_sbns_4436_header_strip_page_does_not_leak_the_related_events_list():
    row = {"id": 4436, "source_id": 129, "conference_name": "British Paediatric Neurosurgery Group Meeting",
           "start_date": "2027-03-11", "end_date": "2027-03-12",
           "source_url": "https://www.sbns.org.uk/event-calendar/british-paediatric-neurosurgery-group-meeting.html"}
    res = P.page_from_html(row, row["source_url"], live("sbns_event_no_text.html"), world=world(129))
    assert res.outcome == "no_usable_text" and res.text is None


# ---------------------------------------------------------------- another edition stays refused (CHEST 3145)

def test_chest_3145_2028_row_on_the_2027_page_is_refused_even_on_its_own_url():
    row = {"id": 3145, "source_id": 108, "conference_name": "CHEST Annual Meeting 2028", "start_date": "2028-10-08",
           "end_date": "2028-10-11",
           "source_url": "https://www.chestnet.org/learning-and-events/events/chest-annual-meeting"}
    res = P.page_from_html(row, row["source_url"], live("chest_annual_meeting_2027.html"), world=world(108))
    assert res.outcome == "refused" and res.detail == "rejected:other_year"


# ---------------------------------------------------------------- the render wait

class _Page:
    """Fake page: `lengths` is what document.body.innerText.length reads at each poll (the last one repeats)."""

    def __init__(self, lengths, fail=False):
        self.lengths, self.i, self.slept, self.fail = list(lengths), 0, 0, fail

    def evaluate(self, js):
        if self.fail:
            raise RuntimeError("page closed")
        n = self.lengths[min(self.i, len(self.lengths) - 1)]
        self.i += 1
        return n

    def wait_for_timeout(self, ms):
        self.slept += ms


def test_wait_for_content_returns_soon_for_a_page_that_is_already_complete():
    p = _Page([5000])
    waited, n = P.wait_for_content(p)
    assert n == 5000 and waited == P.CONTENT_SETTLE_MS and p.slept == waited


def test_wait_for_content_waits_for_a_page_that_is_still_growing():
    p = _Page([120, 120, 400, 900, 2600, 2600, 2600, 2600])
    waited, n = P.wait_for_content(p)
    assert n == 2600 and waited > P.CONTENT_SETTLE_MS            # it did not stop at the thin first reading


def test_wait_for_content_gives_a_thin_page_a_longer_settle_but_is_bounded():
    thin = _Page([150])
    waited, n = P.wait_for_content(thin)
    assert n == 150 and waited == P.CONTENT_THIN_SETTLE_MS
    growing = _Page(list(range(100, 100000, 100)))               # never settles
    waited, n = P.wait_for_content(growing, max_ms=3000)
    assert waited == 3000


def test_wait_for_content_never_raises():
    assert P.wait_for_content(_Page([1], fail=True)) == (0, -1)
    assert P.wait_for_content(object()) == (0, -1)


# ---------------------------------------------------------------- AAGL 2166: the congress's own site (extractor hook)

def _aagl_get(row, pages, robots_ok=lambda u: True, w=None):
    fetch = lambda u: next((html for key, html in pages.items() if u.startswith(key)), None)  # noqa: E731
    return P.get_event_page(row, source={"id": 48}, browser=fetch,
                            world=w or world(48, AAGL_SIBLINGS), robots_ok=robots_ok, fetch=fetch)


def test_aagl_2166_save_the_date_page_reads_the_congress_site_named_by_the_tribe_record():
    pages = {"https://aagl.org/wp-json/tribe/events/v1/events": live("aagl_tribe_record_2166.json"),
             "https://warsaw2027aagl.com/": live("aagl_warsaw_congress_site.html")}
    res = _aagl_get(AAGL, pages)
    assert res.outcome == "ok", res
    assert res.how == "extractor:aagl_event_website" and res.url == "https://warsaw2027aagl.com/"
    assert "live surgery" in res.text and "Warsaw" in res.text


def test_aagl_congress_site_is_not_read_when_robots_disallow_it():
    pages = {"https://aagl.org/wp-json/tribe/events/v1/events": live("aagl_tribe_record_2166.json"),
             "https://warsaw2027aagl.com/": live("aagl_warsaw_congress_site.html")}
    res = _aagl_get(AAGL, pages, robots_ok=lambda u: "warsaw2027aagl.com" not in u)
    assert res.outcome == "refused" and res.detail == "robots_disallow"


def test_aagl_congress_site_that_does_not_name_the_event_is_no_usable_text():
    other = "<html><body><main><h1>Gardening</h1><p>" + "Roses and tulips need regular watering in spring. " * 8 + "</p></main></body></html>"
    pages = {"https://aagl.org/wp-json/tribe/events/v1/events": live("aagl_tribe_record_2166.json"),
             "https://warsaw2027aagl.com/": other}
    res = _aagl_get(AAGL, pages)
    assert res.outcome == "no_usable_text"


def test_aagl_record_with_its_own_prose_uses_the_generic_page_path():
    rec = live("aagl_tribe_record_2166.json").replace(
        "<p>Mark your calendar - Save the Date!</p>",
        "<p>" + "The course teaches laparoscopic suturing and hysterectomy technique with cadaver practice. " * 3 + "</p>")
    pages = {"https://aagl.org/wp-json/tribe/events/v1/events": rec,
             AAGL["source_url"]: live("aagl_22nd_congress.html")}
    res = _aagl_get(AAGL, pages)
    assert res.how != "extractor:aagl_event_website" and res.outcome in ("ok", "no_usable_text")


def test_aagl_api_trouble_falls_back_to_the_generic_page_not_a_fetch_failure():
    res = _aagl_get(AAGL, {AAGL["source_url"]: live("aagl_22nd_congress.html")})
    assert res.how != "extractor:aagl_event_website" and res.outcome != "fetch_failed"


def test_aagl_website_on_aagl_itself_is_not_followed():
    rec = live("aagl_tribe_record_2166.json").replace("https://warsaw2027aagl.com/", "https://www.aagl.org/other-page/")
    res = _aagl_get(AAGL, {"https://aagl.org/wp-json/tribe/events/v1/events": rec,
                           AAGL["source_url"]: live("aagl_22nd_congress.html")})
    assert res.how != "extractor:aagl_event_website"
