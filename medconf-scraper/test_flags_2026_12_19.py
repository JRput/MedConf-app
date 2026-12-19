"""Rai's flags of 18 Dec 2026, fixed in each source's own reader. Pages saved from the live sites on 19 Dec (e-mails replaced).

#10 RCGP 4241 'Creative Writing for GPs taster session': "Free* to RCGP members" / "£20 to Non-members" on two lines; the
    fused page text paired 'members' with '£20' ('Member £20'). Format NULL although the overview says "Online via Zoom".
#9  FDI 6076 'Urgences odontologiques': a "CE programme" item given IN PERSON in Ouagadougou was stored as online.
#2  Vascular Society 3317 'Basic Science Research Skills in Surgery': "Fee: £90 trainees / £45 medical students" stored
    as one 'Registration · Fee' £90; the registration link was a Google (Gmail) redirect wrapper."""
from pathlib import Path

import pytest

from extractors import vascularsociety as V
from extractors.fdi import FdiExtractor
from extractors.rcgp import RCGPExtractor, parse_rcgp_fee_text

FIX = Path(__file__).parent / "test_fixtures"


@pytest.fixture(scope="module")
def pw_page():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as e:
        pw.stop()
        pytest.skip(f"chromium unavailable: {e}")
    page = browser.new_page()
    page.route("**/*", lambda r: r.abort())
    yield page
    browser.close()
    pw.stop()


# ---------------------------------------------------------------- RCGP #10
def test_rcgp_members_free_non_members_twenty(pw_page):
    pw_page.set_content((FIX / "rcgp_4241_2026-12-19.html").read_text(), wait_until="domcontentloaded")
    e = RCGPExtractor.__new__(RCGPExtractor)
    got = [(t["tier_label"], t["price_gbp"]) for t in e._extract_engage_pricing(pw_page, "2027-01-11")]
    assert got == [("Member", 0.0), ("Non-Member", 20.0)]          # the £10 no-show charge is not a ticket
    assert e._overview_says_online(pw_page) is True


def test_rcgp_fused_lines_never_pair_across_lines():
    # the same two lines as one fused string are not read as 'Member £20' by the line reader
    tiers = parse_rcgp_fee_text("Free* to RCGP members\n£20 to Non-members")
    assert [(t["tier_label"], t["price_gbp"]) for t in tiers] == [("Member", 0.0), ("Non-Member", 20.0)]


@pytest.mark.parametrize("line,online", [
    ("Online via Zoom", True), ("Via Teams", True), ("Online event", True), ("Online via Microsoft Teams", True),
    ("Join us online via Zoom for a lively session on wellbeing", False), ("Zoom out: managing workload", False),
])
def test_rcgp_online_line_is_a_whole_line(line, online):
    assert bool(RCGPExtractor._ONLINE_LINE_RE.match(line)) is online


# ---------------------------------------------------------------- FDI #9
def _fdi(html, **shell):
    e = FdiExtractor.__new__(FdiExtractor)
    base = {"title": "Urgences odontologiques", "category": "CE programme", "start_date": "2026-12-18"}
    return e.detail_from_html(html, {**base, **shell}, lambda p: None)


def test_fdi_in_person_ce_lecture_keeps_its_place():
    out = _fdi((FIX / "fdi_6076_2026-12-19.html").read_text(), venue_raw="Senegal")    # card line = speaker's country
    assert out["event_format"] == "in_person" and out["city"] == "Ouagadougou"


def test_fdi_ce_webinar_is_still_online():
    html = (FIX / "fdi_6076_2026-12-19.html").read_text().replace(">In Person<", ">Online<")
    out = _fdi(html, venue_raw="Senegal")
    assert out["event_format"] == "online"          # unchanged behaviour for webinars


# ---------------------------------------------------------------- Vascular Society #2
def test_vascsoc_fee_line_with_two_categories():
    tiers = V.rate_line_tiers("Fee: £90 trainees / £45 medical students")
    assert [(t["tier_label"], t["price_gbp"]) for t in tiers] == [("Registration · Trainees", 90.0),
                                                                  ("Registration · Medical students", 45.0)]
    # a labelled rate line is unchanged
    assert [(t["tier_label"], t["price_gbp"]) for t in V.rate_line_tiers("Standard rate: £395")] == [
        ("Registration · Standard", 395.0)]
    # a generic label with one bare amount keeps the old reading
    assert [(t["tier_label"], t["price_gbp"]) for t in V.rate_line_tiers("Fee: £90")] == [("Registration · Fee", 90.0)]


def test_vascsoc_page_reads_both_prices_and_the_real_registration_link():
    import re
    html = (FIX / "vascsoc_3317_2026-12-19.html").read_text()
    e = V.VascularSocietyExtractor.__new__(V.VascularSocietyExtractor)
    e._year = "2026"
    bm = re.search(r'<div class="tab-content">(.*?)(?:Back to Events|<footer)', html, re.S)
    body_html = bm.group(1) if bm else V.strip_site_chrome(html)
    tiers = e._extract_pricing(body_html, V._text_lines(body_html))
    assert [(t["tier_label"], t["price_gbp"]) for t in tiers] == [("Registration · Trainees", 90.0),
                                                                  ("Registration · Medical students", 45.0)]
    link = V.find_registration_link(body_html, V.BASE_URL)
    assert link.startswith("https://nstcsurg.org/courses/basic-science-research-skills-in-surgery/")
    assert "google" not in link


def test_unwrap_redirect_leaves_ordinary_links_alone():
    assert V._unwrap_redirect("https://www.vascularsociety.org.uk/x") == "https://www.vascularsociety.org.uk/x"
    assert V._unwrap_redirect("https://www.google.com/url?q=https://a.org/b&sa=E") == "https://a.org/b"
    assert V._unwrap_redirect("https://www.google.com/url?q=javascript:alert(1)") .startswith("https://www.google.com")


# ---------------------------------------------------------------- SAM #12 (re-flag of #1, 19 Dec)
SAM_OWN = "https://www.acutemedicine.org.uk/sam-events/acute-medicine-critical-care-conference-18-20-december-2026-bangladesh/"
SAM_SITE = "https://amcccon.accpfb.com/"
SAM_TITLE = "Acute Medicine & Critical Care Conference, 18-20 December 2026, Bangladesh"


def _sam(site_html):
    from unittest import mock
    from extractors import sam as S
    e = S.SamExtractor.__new__(S.SamExtractor)
    own = (FIX / "sam_2829_loc_2026-12-19.html").read_text()
    with mock.patch.object(S, "fetch_html", lambda url, browser=None: site_html):
        return e.detail_from_html(own, {"title": SAM_TITLE, "start_date": "2026-12-18", "end_date": "2026-12-20",
                                        "booking_url": SAM_OWN}, lambda p: None)


def test_sam_abroad_event_takes_its_place_from_the_linked_event_site():
    out = _sam((FIX / "sam_2829_loc_booking_2026-12-19.html").read_text())
    assert (out["venue_name"], out["city"], out["event_format"]) == ("The InterContinental, Dhaka", "Dhaka", "in_person")
    assert out["organiser_url"] == SAM_SITE
    assert "Bournemouth" not in str(out.get("venue_name"))          # never the registered office in SAM's footer


def test_sam_event_site_without_a_place_line_gives_no_place():
    site = (FIX / "sam_2829_loc_booking_2026-12-19.html").read_text().replace("The InterContinental, Dhaka, Bangladesh", "")
    site = site.replace("The InterContinental Dhaka,", "")
    out = _sam(site)
    assert not out.get("venue_name") and not out.get("city")       # the organiser's office address (with digits) is not used


def test_sam_event_site_place_passes_the_contract_as_the_declared_event_site():
    import data_contract as dc
    import evidence
    import scraper
    own = (FIX / "sam_2829_loc_2026-12-19.html").read_text()
    site = (FIX / "sam_2829_loc_booking_2026-12-19.html").read_text()
    row = {"id": 2829, "source_id": 74, "conference_name": SAM_TITLE, "start_date": "2026-12-18", "end_date": "2026-12-20",
           "event_format": "in_person", "source_url": SAM_OWN, "venue_name": None, "city": None,
           "organiser_url": SAM_SITE, "booking_url": SAM_SITE}
    cap = [evidence.CapturedPage(SAM_OWN, evidence.text_from_html(own), own, "page"),
           evidence.CapturedPage(SAM_SITE, evidence.text_from_html(site), site, "page")]
    corpus = scraper._captured_corpus(cap, row, [SAM_OWN], [SAM_SITE], ignore={"sam"})
    assert [(c.url, c.identity) for c in corpus] == [(SAM_OWN, "own_page"), (SAM_SITE, "strong")]
    v = dc.check_conference({"venue_name": "The InterContinental, Dhaka", "city": "Dhaka"}, row,
                            dc.ContractContext(source_id=74, writer="scraper", corpus=corpus))
    assert v.row.get("venue_name") == "The InterContinental, Dhaka" and v.row.get("city") == "Dhaka" and not v.rejections
