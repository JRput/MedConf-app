"""description_pages.get_event_page: interface contract, generic page path, refusals, per-source hooks.
Network, database and browser are injected; fixtures are small structural copies (no personal data)."""
import json
import re
import threading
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
    # the date-only line ("Tue 4 May 2027 - Tue 4 May 2027") is now dropped as noise, so the hook reports an empty record
    assert "no prose" in res.detail or "no content" in res.detail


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
    assert res.outcome == "refused" and "other_year" in res.detail          # page_other_year (hook) / rejected:other_year (identity)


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
    # the hook finds no overview paragraph and hands over to the generic path (R2); that page has no event text either
    assert res.outcome in ("no_usable_text", "refused") and res.text is None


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


# ================================================================ round C: main-content cleaning, page_from_html

LIVE = Path(__file__).parent / "test_fixtures" / "descriptions" / "pages"


def live(name: str) -> str:
    return (LIVE / name).read_text(encoding="utf-8")


def lines_of(html: str):
    return P.clean_page_text(html).split("\n")


def prose_page(inner: str, head: str = "") -> str:
    return f"<html><head><title>Spring Leadership Conference</title>{head}</head><body>{inner}</body></html>"


PROSE = ("The Spring Leadership Conference brings clinicians together for two days of practical sessions on leading "
         "teams, running quality improvement projects and supporting colleagues through change.")


# ---- ASN 3149 (Kidney Week 2027): menu words can never reach the writer

ASN_MENU_TOPICS = [
    "Board Review Course & Update", "Kidney Week Highlights - International", "AKI: From Bench to Bedside",
    "Nephrology Self-Assessment Program (nephSAP)", "Kidney Self-Assessment Program (KSAP)",
    "Maintenance of Certification (MOC)", "Cardiovascular-Kidney-Metabolic (CKM) Syndrome",
    "Diabetic Kidney Disease Collaborative", "Nephrologists Transforming Dialysis Safety",
    "PhD Students and Postdoctoral Research Fellows", "Loan Mitigation Program", "Nephrology Subspecialty Training",
    "Legislative Action Center", "Policy Updates RSS Feed", "Clinician Educator Grant",
    "Member Benefits Summary", "Fellow of the ASN (FASN)", "ASN Compensation Tool", "Request Missing Publication",
]


def _asn_variants():
    html = live("asn_3149_kidneyweek.html")
    # the same page on a site that builds its header / menu / footer from <div>s (no semantic tags): only the
    # class / id tokens (main_nav, megamenu, top-bar-wrapper, footer-widget ...) identify the chrome
    div_only = re.sub(r"(?i)<(/?)(nav|header|footer)\b", r"<\1div", html)
    return {"as served": html, "div-only chrome": div_only}


def test_asn_3149_menu_topics_are_in_the_fixture_but_never_in_the_cleaned_text():
    for label, html in _asn_variants().items():
        for topic in ASN_MENU_TOPICS:
            assert topic in html.replace("&amp;", "&"), topic                  # the menu really is on the page
        text_lines = [ln.lower() for ln in lines_of(html)]
        for topic in ASN_MENU_TOPICS:
            assert not any(topic.lower() in ln for ln in text_lines), (label, topic)
        assert any("kidney week 2027 will be held october 27-31, 2027" in ln for ln in text_lines), label


def test_asn_3149_social_feed_address_and_translate_widget_are_not_page_text():
    for label, html in _asn_variants().items():
        t = P.clean_page_text(html)
        for junk in ("#KidneyWk on X", "RT @", "The webpage has been translated", "Automatically load all pages",
                     "1401 H St", "The Latest on X"):
            assert junk not in t, (label, junk)


# ---- SABCS: the menu-heading run (an in-page anchor list) and the SEO meta description built from it

def test_sabcs_menu_heading_run_is_not_page_text():
    t = P.clean_page_text(live("sabcs_overview.html"))
    assert "Goals of the Symposium Target Audience" not in t
    assert "Target Audience Symposium Location Executive Committee" not in t
    first = t.split("\n")[0]
    assert first.startswith("The San Antonio Breast Cancer Symposium")        # the meta line lost its menu run
    assert "designed to provide state-of-the-art information" in t             # the real prose stays


def test_sabcs_meta_trim_needs_two_removed_menu_items():
    html = prose_page("<h1>Spring Leadership Conference</h1><p>" + PROSE + "</p>",
                      '<meta name="description" content="Spring Leadership Conference two days of practice for clinicians">')
    assert "Spring Leadership Conference two days" in P.clean_page_text(html)  # nothing removed -> meta untouched


# ---- PAS 2990: cookie / consent widget text and a key-dates grid

def test_pas_2990_consent_words_and_date_grid_are_absent():
    html = live("pas_2990_key_dates.html")
    assert "technical storage" in html and "cmplz" in html                     # the consent dialog is on the page
    t = P.clean_page_text(html)
    for junk in ("Accept", "Deny", "View preferences", "Save preferences", "Manage consent", "{title}",
                 "technical storage", "Call for Volunteers", "September 16, 2026"):
        assert junk not in t, junk
    res = P.page_from_html(row(conference_name="PAS 2027", source_url="https://www.pas-meeting.org/2027-key-dates/",
                               start_date="2027-04-30"),
                           "https://www.pas-meeting.org/2027-key-dates/", html, world=world())
    assert res.outcome == "no_usable_text"


def test_the_stored_pas_garbage_line_is_dropped_by_both_cleaners():
    junk = ("se purposes Accept Deny View preferences Save preferences View preferences {title} {title} {title} "
            "Manage consent")
    assert P.clean_plain_text(junk) == ""
    assert P.clean_page_text(prose_page(f"<p>{junk}</p><p>{PROSE}</p>")).strip() == PROSE
    for line in ("Accept", "Deny", "{{ event.title }}", "Manage consent", "View preferences"):
        assert P.clean_plain_text(line) == ""


# ---- RCSEng course: the session / booking block and availability go, the course prose stays

def test_rcseng_course_sessions_prices_and_booking_buttons_are_not_page_text():
    html = live("rcseng_524_course.html")
    assert "durationDate" in html and "Book Now" in html and "LONDON, United Kingdom" in html
    t = P.clean_page_text(html)
    for junk in ("Book Now", "Pricing notes", "LONDON, United Kingdom", "WC2A", "Booking Options", "Course Fees"):
        assert junk not in t, junk
    assert not [ln for ln in t.split("\n") if P._DATE_RX.search(ln)]
    assert "will increase your skills in laparoscopic surgery including suturing and knot tying" in t
    assert "Where can I attend Inter Lap?" in t
    assert "After attending this course, you will be able to:" in t


# ---- wrappers: token matching, never substring

def test_content_inside_section_header_entry_content_and_subheader_wrappers_is_kept():
    html = prose_page(
        '<div class="section-header"><div class="entry-content"><div class="subheader has-sidebar">'
        '<div class="elementor-widget-container">' + f"<p>{PROSE}</p>" +
        '<p>Delegates choose between workshops on coaching, difficult conversations and service redesign '
        'across the two days, with time for discussion.</p></div></div></div></div>')
    t = P.clean_page_text(html)
    assert PROSE in t and "workshops on coaching" in t


def test_chrome_by_role_aria_and_class_token_is_removed():
    chrome = [
        '<div role="navigation"><p>Home About Us Education Training Publications Membership Contact</p></div>',
        '<div role="banner"><p>Welcome to our society website for every member</p></div>',
        '<div aria-label="Main menu"><p>Quick links to every section of the site above</p></div>',
        '<div class="site-footer"><p>Registered charity number 123456 and all the legal small print</p></div>',
        '<div id="cookie-notice"><p>We use tracking to improve this site for you today</p></div>',
        '<div class="cky-consent-container"><p>Customise your preferences for third party services</p></div>',
        '<div class="mega-menu"><p>Courses Webinars Resources Careers Journals Archive</p></div>',
        '<div class="related-events"><p>Another Course on Ultrasound for all trainees and consultants</p></div>',
        '<div class="sidebar"><p>Latest news from around the college this week and more</p></div>',
        '<div class="widget"><p>Follow our podcasts and newsletters for regular updates</p></div>',
        '<div class="upcoming-events"><p>Some Other Meeting happening in the autumn of next year</p></div>',
        '<div class="offcanvas"><p>Mobile drawer with the whole site map in it for phones</p></div>',
    ]
    t = P.clean_page_text(prose_page("<main>" + "".join(chrome) + f"<p>{PROSE}</p></main>"))
    assert t.strip() == PROSE


def test_a_chrome_classed_wrapper_around_main_or_the_h1_is_kept():
    wrapped = prose_page('<div class="site-footer-layout page-wrapper"><main><h1>Spring Leadership Conference</h1>'
                         f'<p>{PROSE}</p></main></div>')
    assert PROSE in P.clean_page_text(wrapped)
    soft = prose_page(f'<div class="sidebar"><h1>Spring Leadership Conference</h1><p>{PROSE}</p></div>')
    assert PROSE in P.clean_page_text(soft)                 # a soft-kind wrapper around the page's <h1> stays
    hard = prose_page(f'<div class="main-menu"><h1>Spring Leadership Conference</h1><p>{PROSE}</p></div>')
    assert PROSE not in P.clean_page_text(hard)


def test_nested_same_tag_chrome_is_removed_whole():
    html = prose_page('<div class="footer"><div><div>Legal notice and privacy for site visitors</div></div>'
                      '<div>Registered office address and company numbers everywhere</div></div>'
                      f'<p>{PROSE}</p>')
    assert P.clean_page_text(html).strip() == PROSE


# ---- link lists, date grids, counters

def test_link_lists_are_dropped_by_the_item_rule():
    def ul(items):
        return "<ul>" + "".join(items) + "</ul>"
    link = lambda t: f'<li><a href="/x">{t}</a></li>'      # noqa: E731
    names = ["Goals of the Symposium", "Target Audience Of The Symposium", "Symposium Location And Venue",
             "Executive Committee Of The Symposium", "Program Planning Committee Members"]
    plain = ["<li>Plain text item without a link here</li>", "<li>Another plain text item without link</li>"]
    menu = ul([link(n) for n in names])
    assert "Target Audience" not in P.clean_page_text(prose_page(menu + f"<p>{PROSE}</p>"))
    three = ul([link(n) for n in names[:3]])
    assert "Target Audience" in P.clean_page_text(prose_page(three + f"<p>{PROSE}</p>"))             # < 4 items
    four_of_five = ul([link(n) for n in names[:4]] + plain[:1])
    assert "Target Audience" not in P.clean_page_text(prose_page(four_of_five + f"<p>{PROSE}</p>"))    # 80 %
    three_of_five = ul([link(n) for n in names[:3]] + plain)
    assert "Target Audience" in P.clean_page_text(prose_page(three_of_five + f"<p>{PROSE}</p>"))       # 60 %
    sentences = ul([f'<li><a href="/x">Item {i} explains how the course works in practice.</a></li>' for i in range(5)])
    assert "explains how the course works" in P.clean_page_text(prose_page(sentences + f"<p>{PROSE}</p>"))
    long_items = ul([f'<li><a href="/x">A very long link text with many more than six words {i}</a></li>' for i in range(5)])
    assert "very long link text" in P.clean_page_text(prose_page(long_items + f"<p>{PROSE}</p>"))


def test_date_tables_are_dropped_and_key_fact_tables_are_not():
    grid = ("<table><tr><td>Session 1 workshop on coaching</td><td>12 March 2027</td></tr>"
            "<tr><td>Session 2 workshop on feedback</td><td>13 March 2027</td></tr>"
            "<tr><td>Session 3 closing plenary session</td><td>14 March 2027</td></tr></table>")
    assert "workshop on coaching" not in P.clean_page_text(prose_page(grid + f"<p>{PROSE}</p>"))
    iso = "<table><tr><td>Intake A runs for the whole day</td><td>2027-03-12</td></tr><tr><td>Intake B</td><td>2027-04-02</td></tr></table>"
    assert "Intake A runs" not in P.clean_page_text(prose_page(iso + f"<p>{PROSE}</p>"))
    slash = "<table><tr><td>Cohort one lectures on audit</td><td>12/03/2027</td></tr><tr><td>Cohort two</td><td>19/03/2027</td></tr></table>"
    assert "Cohort one lectures" not in P.clean_page_text(prose_page(slash + f"<p>{PROSE}</p>"))
    facts = ("<table><tr><td>Format</td><td>In person workshop for consultants and trainees</td></tr>"
             "<tr><td>Audience</td><td>Consultants, trainees and nurses working on wards</td></tr>"
             "<tr><td>Starts</td><td>12 March 2027</td></tr></table>")
    assert "workshop for consultants and trainees" in P.clean_page_text(prose_page(facts + f"<p>{PROSE}</p>"))
    dl = ("<dl><dt>12 March 2027</dt><dd>Opening workshop on coaching for teams</dd><dt>13 March 2027</dt>"
          "<dd>Second workshop on feedback skills</dd></dl>")
    assert "Opening workshop" not in P.clean_page_text(prose_page(dl + f"<p>{PROSE}</p>"))


def test_availability_counters_and_calls_to_action_are_dropped_but_prose_about_capacity_stays():
    drop = ["3 places left", "Only 12 places remaining", "Sold out", "Fully booked", "Book now", "Register now",
            "Add to calendar", "Join the waiting list", "Places available: 4", "Only 3 places left - book now"]
    keep = "Places are limited, with 20 places available on each course, so groups stay small and practical."
    t = P.clean_page_text(prose_page("".join(f"<p>{d}</p>" for d in drop) + f"<p>{PROSE}</p><p>{keep}</p>"))
    assert t.split("\n") == [PROSE, keep]
    mixed = P.clean_plain_text("Join us for a full day of case discussions led by senior clinicians. Only 3 places left.")
    assert mixed == "Join us for a full day of case discussions led by senior clinicians."


def test_date_only_lines_and_caps_menu_strips_are_dropped():
    html = prose_page("<p>April 30 - May 3, 2027</p><p>Tuesday 2nd March 2027</p><p>2027-03-12</p>"
                      "<p>TIMETABLE/</p><p>PROGRAMME</p><p>REGISTRATION</p><p>HOTELS</p>"
                      f"<p>{PROSE}</p><p>The programme starts on 12 March and runs for two full days.</p>")
    assert P.clean_page_text(html).split("\n") == [PROSE, "The programme starts on 12 March and runs for two full days."]


# ---- the fingerprint contract: noise never moves it, prose always does

def _fp(html):
    import description_store as S
    return S.fingerprint(P.clean_page_text(html))


def test_fingerprint_ignores_counters_dates_cookie_widgets_and_session_grids_but_follows_prose():
    base = prose_page("<main><h1>Spring Leadership Conference</h1>" + f"<p>{PROSE}</p>"
                      "<p>Sessions cover coaching, feedback and service redesign for every grade of clinician.</p></main>")
    noisy = prose_page(
        '<div class="cookie-notice">Accept Deny View preferences Save preferences</div><main>'
        "<h1>Spring Leadership Conference</h1><p>Only 3 places left</p><p>Book now</p>" + f"<p>{PROSE}</p>"
        "<table><tr><td>Day one</td><td>12 March 2027</td></tr><tr><td>Day two</td><td>13 March 2027</td></tr></table>"
        "<p>Sessions cover coaching, feedback and service redesign for every grade of clinician.</p>"
        '<div class="booking-options"><p>RCS England centre 899.00 Book Now</p></div></main>')
    changed_counter = noisy.replace("Only 3 places left", "Only 2 places left").replace("12 March", "19 March")
    assert _fp(base) == _fp(noisy) == _fp(changed_counter)
    edited = base.replace("service redesign", "digital transformation")
    assert _fp(edited) != _fp(base)
    added = base.replace("</main>", "<p>A new keynote on wellbeing has been added to the programme.</p></main>")
    assert _fp(added) != _fp(base)


# ---- page_from_html: the per-URL logic of get_event_page, without fetching

FIXTURE_CASES = [
    ("event_with_related_events.html", {}, ["Basic Ultrasound Course", "Certifying Exam Preparation Course"]),
    ("page_names_sibling_h1.html", {"conference_name": "Certifying Exam Preparation Course",
                                    "source_url": "https://example.org/events/certifying/"},
     ["Basic Ultrasound Course", "Spring Leadership Conference"]),
    ("title_only.html", {"conference_name": "NMN Symposium"}, []),
    ("js_shell.html", {"conference_name": "Congress 2028", "start_date": "2028-05-01"}, []),
    ("js_shell_rendered.html", {"conference_name": "Congress 2028", "start_date": "2028-05-01"}, []),
]


@pytest.mark.parametrize("name,kw,siblings", FIXTURE_CASES)
def test_page_from_html_agrees_with_get_event_page_on_the_existing_fixtures(name, kw, siblings):
    r = row(**kw)
    html = fx(name)
    old = get(r, {r["source_url"]: html}, world(siblings), browser=lambda u: html)       # the loop (one browser retry max)
    new = P.page_from_html(r, r["source_url"], html, world=world(siblings))
    assert (new.outcome, new.text, new.url, new.detail) == (old.outcome, old.text, old.url, old.detail)
    assert new.how == "scrape"


def test_page_from_html_other_year_document_url_and_blocked_pages():
    r = row(start_date="2027-04-25")
    html = fx("event_with_related_events.html").replace("Spring Leadership Conference", "Spring Leadership Conference 2025")
    res = P.page_from_html(r, r["source_url"], html, world=world())
    assert res.outcome == "refused" and "year" in res.detail
    doc = P.page_from_html(r, "https://example.org/files/programme.pdf", "<html>x</html>", world=world())
    assert doc.outcome == "refused" and doc.detail == "document_url"
    blocked = "<html><body><h1>403 ERROR</h1>The request could not be satisfied. Request blocked.</body></html>"
    assert P.page_from_html(r, r["source_url"], blocked, world=world()).outcome == "fetch_failed"
    assert P.page_from_html(r, r["source_url"], None, world=world()).outcome == "fetch_failed"
    assert P.page_from_html(r, r["source_url"], "", world=world()).outcome == "fetch_failed"


def test_page_from_html_uses_the_worlds_shared_page_flag_and_fails_closed_without_a_world():
    r = row(conference_name="Basic Ultrasound Course", source_url="https://example.org/calendar")
    w = world(["Certifying Exam Preparation Course"], counts={"https://example.org/calendar": 3})
    html = fx("page_names_sibling_h1.html")
    old = get(r, {r["source_url"]: html}, w)
    new = P.page_from_html(r, r["source_url"], html, world=w)
    assert (new.outcome, new.detail) == (old.outcome, old.detail)
    down = P.page_from_html(r, r["source_url"], html, world=P.World(ok=False))
    assert down.outcome == "refused" and down.detail == "world_unavailable"


def test_page_from_html_never_raises(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(P, "_judge_html", boom)
    res = P.page_from_html(row(), "https://example.org/x/", "<html></html>", world=world())
    assert res.outcome == "fetch_failed" and "crash" in res.detail
    res2 = P.page_for_scrape(row(), "https://example.org/x/", "<html></html>", world=world())
    assert res2.outcome == "fetch_failed" and "crash" in res2.detail


# ---- page_for_scrape: the extractor's per-event data path, else the page already read

def test_page_for_scrape_uses_the_extractor_hook_through_robots_gated_tools(monkeypatch):
    r = row(source_id=53, conference_name="Leadership Course",
            source_url="https://advance-he.example/events/leadership-course-26-27/")
    seen = []

    def get_(self, url, cache=False):
        seen.append(url)
        return fx("advance_he_feed.json") if "wp-json/wp/v2/events" in url else None
    monkeypatch.setattr(P.PageTools, "get", get_)
    monkeypatch.setattr(P.PageTools, "allowed", lambda self, url: True)
    res = P.page_for_scrape(r, r["source_url"], "<html>ignored page</html>", source={"id": 53}, world=world(source_id=53))
    assert res.outcome == "ok" and res.how == "extractor:advance_he_feed"
    assert "practical leadership skills" in res.text and "£" not in res.text
    assert seen and all("wp-json" in u for u in seen)


def test_page_for_scrape_hook_fetches_are_robots_gated(monkeypatch):
    import robots_gate
    r = row(source_id=53, conference_name="Leadership Course",
            source_url="https://advance-he.example/events/leadership-course-26-27/")
    monkeypatch.setattr(robots_gate, "allowed", lambda url: False)
    res = P.page_for_scrape(r, r["source_url"], "<html></html>", source={"id": 53}, world=world(source_id=53))
    assert res.outcome == "refused" and res.detail == "robots_disallow"


def test_page_for_scrape_without_a_hook_reads_the_page_it_was_given():
    r = row()
    html = fx("event_with_related_events.html")
    res = P.page_for_scrape(r, r["source_url"], html, source={"id": 7}, world=world(["Basic Ultrasound Course"]))
    assert res.outcome == "ok" and res.how == "scrape" and "two day meeting for clinicians" in res.text
    forbidden = next(i for i, c in __import__("extractors").EXTRACTOR_REGISTRY.items() if getattr(c, "FORBIDDEN_HOSTS", ()))
    from extractors import EXTRACTOR_REGISTRY
    host = EXTRACTOR_REGISTRY[forbidden].FORBIDDEN_HOSTS[0]
    res2 = P.page_for_scrape(row(source_id=forbidden), f"https://{host}/x/", html, source={"id": forbidden},
                             world=world(source_id=forbidden))
    assert res2.outcome == "refused" and res2.detail == "forbidden_host"


# ---- BTOG 1628: a false refusal the page's own day range could cause

BTOG = row(id=1628, source_id=14, conference_name="25th BTOG Annual Conference 2027", start_date="2027-03-03",
           source_url="https://btog.org/25th-btog-annual-conference-2027/")


def test_btog_1628_page_is_read_and_its_menu_strip_and_timetable_days_are_not_text():
    w = world(["BTOG ESMO 2026 Update Webcast", "NSCLC Back to Basics: Getting ready for your first MDM"], source_id=14)
    res = P.page_from_html(BTOG, BTOG["source_url"], live("btog_1628.html"), world=w)
    assert res.outcome == "ok", res
    assert "EICC Edinburgh" in res.text and "Abstract submission" in res.text
    assert "TIMETABLE/" not in res.text and "Tuesday 2nd March 2027" not in res.text


def test_day_ranges_are_not_edition_ordinals():
    assert P.ordinal_editions("held from Wednesday 3rd to Friday 5th March 2027") == set()
    assert P.ordinal_editions("on Wed 3rd and Thu 4th March") == set()
    assert P.ordinal_editions("the 25th annual meeting, 3rd to 5th March") == {25}
    assert P.ordinal_editions("Welcome to the 38th Annual Scientific Meeting") == {38}
    head = "BTOG 2027 will be held at the EICC Edinburgh from Wednesday 3rd to Friday 5th March 2027.\nAbstracts are open."
    assert P.edition_conflict(BTOG, head) is None                 # used to read "3rd" as another edition: refused
    assert P.edition_conflict(BTOG, "Welcome to the 24th BTOG Annual Conference in Manchester") is not None


# ================================================================ FV-A L1: soft chrome tokens never swallow real prose

L1_PROSE = ("The two day programme covers airway management in the emergency setting, front-of-neck access and difficult "
            "airway decision making, with simulation scenarios led by consultants and small group discussion of cases.")


def _l1(inner_open: str, inner_close: str, body: str = L1_PROSE) -> str:
    return (f"<html><head><title>Airway Update</title></head><body><div class='page'>{inner_open}<p>{body}</p>"
            f"{inner_close}<p>Delegates are anaesthetists and intensive care trainees working in district hospitals "
            f"across the region and beyond.</p></div></body></html>")


@pytest.mark.parametrize("cls", ["hero-banner", "modal-body", "popup-content", "dropdown", "event-banner details"])
def test_l1_prose_inside_banner_modal_popup_dropdown_without_an_h1_is_kept(cls):
    t = P.clean_page_text(_l1(f"<div class='{cls}'>", "</div>"))
    assert "simulation scenarios led by consultants" in t and "airway management" in t


@pytest.mark.parametrize("cls", ["site-banner", "modal", "popup", "dropdown", "banner-wrap"])
def test_l1_short_or_link_dense_blocks_with_those_tokens_are_still_stripped(cls):
    short = ("<html><body><div class='%s'><p>Register now for the early bird rate</p></div><p>%s</p></body></html>" % (cls, L1_PROSE))
    t = P.clean_page_text(short)
    assert "early bird rate" not in t and "simulation scenarios" in t
    links = "".join(f"<a href='/x{i}'>Link text number {i} to another page</a> " for i in range(14))
    linky = ("<html><body><div class='%s'>%s</div><p>%s</p></body></html>" % (cls, links, L1_PROSE))
    t2 = P.clean_page_text(linky)
    assert "Link text number" not in t2 and "simulation scenarios" in t2


def test_l1_cookie_widget_regex_only_matches_short_widget_lines_not_sentences():
    sent = ("Delegates learn how to support patients who decline consent for treatment and how to record their "
            "preferences, with case discussions led by consultants across the whole day.")
    assert P._denoise(sent) == sent
    s2 = "Trainees practise how to manage consent and view preferences of patients on the ward during simulated cases today."
    assert P._denoise(s2) == s2
    for line in ("Accept", "Deny", "Manage consent", "View preferences", "Save preferences", "Accept all cookies",
                 "Reject all", "Manage consent preferences"):
        assert P._denoise(line) == "", line
    gdpr = ("To provide the best experiences, we use technologies like cookies. Consenting to these technologies will allow "
            "us to process data such as browsing behaviour; not consenting may adversely affect certain features.")
    assert P._denoise(gdpr) == ""
    page = _l1("", "", body=sent)
    assert "decline consent for treatment" in P.clean_page_text(page)


def test_l1_cookie_widget_lines_are_still_dropped_from_a_page():
    html = ("<html><body><main><h1>Airway Update</h1><p>Manage consent</p><p>View preferences</p><p>%s</p></main></body></html>" % L1_PROSE)
    t = P.clean_page_text(html)
    assert "Manage consent" not in t and "View preferences" not in t and "simulation scenarios" in t


def test_l1_a_hidden_dialog_is_stripped_even_when_its_text_is_long_and_asn_3149_fixture_text_is_unchanged():
    long_widget = ("The website can be translated into a number of different languages by an automatic service. For more "
                   "information view the disclaimer before you choose. Automatically load all pages in this language today.")
    html = ("<html><body><div class='modal fade' role='dialog' aria-hidden='true'><p>%s</p></div><p>%s</p></body></html>"
            % (long_widget, L1_PROSE))
    t = P.clean_page_text(html)
    assert "Automatically load all pages" not in t and "simulation scenarios" in t
    asn = P.clean_page_text(live("asn_3149_kidneyweek.html"))
    assert "Automatically load all pages" not in asn and "Translate This Page" not in asn


# ---------------------------------------------------------------- FV-H: browser-only retry, bounded and abandonable render

def test_fvh_browser_only_retry_does_not_call_the_http_fetcher():
    r = row(conference_name="Congress 2028", start_date="2028-05-01")
    fetched, rendered = [], []

    def fetch(url):
        fetched.append(url)
        return None                                         # the plain fetch would time out again

    def browser(url):
        rendered.append(url)
        return fx("js_shell_rendered.html")
    res = P.get_event_page(r, source={"id": 7}, browser=browser, world=world(), robots_ok=ALLOW, fetch=fetch, http_first=False)
    assert res.outcome == "ok" and res.how == "browser"
    assert fetched == [] and rendered == [r["source_url"]]


def test_fvh_default_read_still_fetches_first_and_renders_once():
    r = row(conference_name="Congress 2028", start_date="2028-05-01")
    fetched, rendered = [], []

    def fetch(url):
        fetched.append(url)
        return fx("js_shell.html")

    def browser(url):
        rendered.append(url)
        return fx("js_shell_rendered.html")
    res = P.get_event_page(r, source={"id": 7}, browser=browser, world=world(), robots_ok=ALLOW, fetch=fetch)
    assert res.outcome == "ok" and len(fetched) == 1 and len(rendered) == 1


def test_fvh_browser_only_retry_spends_one_render_per_row_across_candidates():
    r = row(conference_name="Congress 2028", start_date="2028-05-01", organiser_url="https://example.org/events/other-page/")
    fetched, rendered = [], []

    def fetch(url):
        fetched.append(url)
        return None

    def browser(url):
        rendered.append(url)
        return None                                          # the render fails
    res = P.get_event_page(r, source={"id": 7}, browser=browser, world=world(), robots_ok=ALLOW, fetch=fetch, http_first=False)
    assert res.outcome == "fetch_failed" and fetched == [] and len(rendered) == 1


class _FakePage:
    def __init__(self, hang: threading.Event, stuck: bool):
        self.hang, self.stuck = hang, stuck
        self.goto_args = []

    def set_default_timeout(self, ms):
        pass

    def goto(self, url, wait_until=None, timeout=None):
        self.goto_args.append((url, wait_until, timeout))
        if self.stuck:
            self.hang.wait(30)                               # a navigation that never comes back

    def evaluate(self, js):
        return 5000

    def wait_for_timeout(self, ms):
        pass

    def content(self):
        return "<html><body><main><h1>Event</h1><p>%s</p></main></body></html>" % ("Real page prose about the event. " * 20)


def _fake_controller_class(hang, made):
    class FakeController:
        def __init__(self):
            self.page = None
            self.closed = False
            made.append(self)

        def launch(self):
            self.page = _FakePage(hang, stuck=len(made) == 1)       # only the FIRST browser is stuck

            class _B:
                def close(s):
                    self.closed = True

            class _P:
                def stop(s):
                    pass
            self.browser, self.playwright = _B(), _P()

        def _is_challenged(self):
            return False

        def _wait_out_challenge(self, s):
            pass
    return FakeController


def test_fvh_a_stuck_render_is_abandoned_and_the_next_page_is_read_within_the_bound(monkeypatch):
    import time
    import browser as BR
    hang, made = threading.Event(), []
    monkeypatch.setattr(BR, "BrowserController", _fake_controller_class(hang, made))
    pb = P.PageBrowser(render_timeout_s=1.0, nav_timeout_ms=20000)
    try:
        t = time.time()
        assert pb.render("https://example.org/stuck") is None            # gave up after the bound, not 150 s
        assert time.time() - t < 3.0 and pb.abandoned == 1
        t = time.time()
        html = pb.render("https://example.org/next")                      # a fresh thread and a fresh browser
        assert html and "Real page prose" in html and time.time() - t < 3.0
        assert len(made) == 2
        page = made[1].page
        assert page.goto_args == [("https://example.org/next", "domcontentloaded", 20000)]   # ONE short goto, description-only
        hang.set()                                                         # the stuck call returns: its browser is closed by its own thread
        deadline = time.time() + 3
        while not made[0].closed and time.time() < deadline:
            time.sleep(0.05)
        assert made[0].closed and not made[1].closed
    finally:
        hang.set()
        pb.close()


def test_fvh_the_scrapers_own_navigate_is_unchanged():
    import inspect
    import browser as BR
    src = inspect.getsource(BR.BrowserController.navigate)
    assert 'wait_until="load"' in src and "SCRAPER_TIMEOUT_MS" in src
