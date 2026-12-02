"""British Hip Society extractor: listing cards, detail page, registrar fee grids (offline fixtures saved 2026-12-02)."""
from datetime import date
from pathlib import Path

from extractors import british_hip_society as bhs
from extractors.tribe_events import html_to_lines

FIX = Path(__file__).parent / "test_fixtures"
TODAY = date(2026, 12, 2)


def _read(name):
    return (FIX / name).read_text()


def test_listing_cards_upcoming_with_dates_and_places():
    shells = bhs.parse_listing(_read("bhs_listing_2026-12-02.html"), TODAY)
    assert [s["title"] for s in shells] == ["Trauma Symposium 2027", "BHS Annual Meeting 2027"]
    ts, am = shells
    assert (ts["start_date"], ts["end_date"], ts["start_time"]) == ("2027-02-01", "2027-02-02", "08:30")
    assert ts["booking_url"] == "https://britishhipsociety.com/meetings/events/trauma-symposium-2027"
    assert ts["venue_raw"].startswith("Royal Society of Medicine, 1 Wimpole St")
    assert (am["start_date"], am["end_date"], am["start_time"]) == ("2027-03-10", "2027-03-12", None)
    assert bhs.parse_listing(_read("bhs_listing_2026-12-02.html"), date(2027, 3, 13)) == []      # both over


def test_listing_skips_ctl_urls_and_dates_that_contradict_the_tile():
    card = ('<div class="bhs-event-card row"><div class="bhs-event-date"><div class="display-4"> 5</div>'
            '<div class="fs-5 text-uppercase"> Jun</div><div class="small"> 2027</div></div>'
            '<h3 class="h4"><a href="%s" class="t">%s</a></h3><div><i class="fa-solid fa-calendar-days"></i> %s</div></div><!-- ArticleEnd-- >')
    html = (card % ("https://britishhipsociety.com/meetings/events/x/ctl/Edit", "Control URL", "05/06/2027")
            + card % ("https://britishhipsociety.com/meetings/events/a", "Month first", "06/05/2027")
            + card % ("https://britishhipsociety.com/meetings/events/b", "Wrong", "09/09/2027"))
    shells = bhs.parse_listing(html, TODAY)
    assert [s["title"] for s in shells] == ["Month first"] and shells[0]["start_date"] == "2027-06-05"   # tile says 5 Jun: read month-first


def test_event_dates():
    assert bhs.parse_event_dates("01/02/2027 08:30 - 02/02/2027 18:00") == {"start_date": "2027-02-01", "end_date": "2027-02-02", "start_time": "08:30"}
    assert bhs.parse_event_dates("10/03/2027 - 10/03/2027")["end_date"] is None
    assert bhs.parse_event_dates("31/02/2027") == {}


def test_detail_pages_place_description_and_declared_link():
    t = bhs.parse_event_page(_read("bhs_event_trauma_2026-12-02.html"))
    assert t["title"] == "Trauma Symposium 2027" and t["organiser"] == "Orthopaedics"
    assert bhs.declared_link(t["article_html"]) == "https://www.rsm.ac.uk/events/orthopaedics/2026-27/orv02/"
    assert bhs._description(t["lines"]).startswith("This two-day symposium will explore")
    p = bhs.split_place(t["where"])
    assert (p["venue_name"], p["city"], p["region"], p["event_format"]) == ("Royal Society of Medicine", "London", "London", "in_person")

    a = bhs.parse_event_page(_read("bhs_event_annual_2026-12-02.html"))
    assert bhs.declared_link(a["article_html"]) == "https://www.bhsmeeting.com/"
    assert bhs._description(a["lines"]) is None                      # prose is only a venue line and a 'later' notice: never used
    hint = next(l for l in a["lines"] if l.startswith("Manchester Central"))
    p = bhs.split_place(a["where"], hint)
    assert (p["venue_name"], p["city"], p["region"]) == ("Manchester Central Convention Centre", "Manchester", "North West England")
    assert bhs.split_place("Online") == {"event_format": "online"}


def test_registrar_page_must_name_the_edition():
    home = " ".join(html_to_lines(_read("bhs_meeting_home_2026-12-02.html")))
    assert bhs.page_names_dates(home, "2027-03-10", "2027-03-12")
    assert not bhs.page_names_dates(home, "2026-03-10", "2026-03-12")
    assert not bhs.page_names_dates(home, "2027-04-10", "2027-04-12")
    rsm = " ".join(html_to_lines(_read("bhs_rsm_trauma_2026-12-02.html")))
    assert bhs.page_names_dates(rsm, "2027-02-01", "2027-02-02")
    lines = html_to_lines(_read("bhs_meeting_home_2026-12-02.html"))
    assert bhs._registrar_description(lines, "BHS Annual Meeting 2027").startswith("The BHS Annual Scientific Meeting & Instructional Course")


def test_ticket_pdf_grid():
    text = _read("bhs_tickets_2026-12-02.txt")
    tiers = bhs.parse_ticket_pdf(text, "2027-03-10", "2027-03-12")
    assert len(tiers) == 77 and {t["currency"] for t in tiers} == {"GBP"}
    by = {t["tier_label"]: t for t in tiers}
    k = "In-person · 3-day meeting · Member consultant · "
    assert by[k + "Early bird, before 8 Jan 2027"]["price_gbp"] == 395.0 and by[k + "Early bird, before 8 Jan 2027"]["is_early_bird"]
    assert by[k + "Early bird, before 8 Jan 2027"]["early_bird_deadline"] == "2027-01-08"
    assert all(t["early_bird_deadline"] is None for t in tiers if not t["is_early_bird"])
    assert by[k + "Late, after 20 Feb 2027"]["price_gbp"] == 495.0
    assert by["In-person · Single day · Non-member consultant · Mid, before 19 Feb 2027"]["price_gbp"] == 510.0
    assert by["In-person · Instructional course · Medical student / FY doctor · Early bird, before 8 Jan 2027"]["price_gbp"] == 50.0
    assert by["Live-stream · 3-day meeting · Member consultant · Early bird, before 8 Jan 2027"]["price_gbp"] == 350.0
    assert by["Live-stream · Instructional course · Non-member trainee CT1/ST9, allied health professional, nurse or scientist · Late, after 20 Feb 2027"]["price_gbp"] == 110.0
    assert by["BOMFA x BHS parallel meeting (11 March) · FY / SHO / CT doctors"]["price_gbp"] == 30.0
    assert not any(t["tier_label"].startswith("Live-stream · Single day") for t in tiers)       # single day is in-person only
    assert bhs.parse_ticket_pdf(text, "2026-03-10", "2026-03-12") == []                         # Friday 12th March is not 2026's weekday
    assert bhs.parse_ticket_pdf(text.replace("£460", "460"), "2027-03-10", "2027-03-12") == []  # a broken grid is dropped whole


def test_rsm_ticket_tabs():
    tiers = bhs.parse_rsm_tickets(_read("bhs_rsm_trauma_2026-12-02.html"))
    by = {t["tier_label"]: t for t in tiers}
    d = " (early bird until 28 Dec 2026)"
    assert by["Non-member · Consultant / GP / SAS Doctors · Day 1" + d]["price_gbp"] == 141.0
    assert by["Non-member · Student · Day 2" + d]["price_gbp"] == 25.0
    assert by["Member · RSM Associate · Day 1" + d]["price_gbp"] == 0.0
    assert by["Member · All categories · Optional lunch (per day)"]["price_gbp"] == 35.75
    assert all(t["currency"] == "GBP" for t in tiers) and len(tiers) == 19
    assert bhs.parse_rsm_tickets("<html>no grid</html>") == []


def test_event_type():
    assert bhs.event_type_for("BHS Annual Meeting 2027") == "conference"
    assert bhs.event_type_for("Hip Webinar") == "workshop"
