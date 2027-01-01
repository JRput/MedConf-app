"""Masterlist v2 pilot readers (society_reader.py and its subclasses): what each layout must give, and what must stay out.
The pages are cut down to the few tags the readers rely on; prices and dates are the organisers' own."""
import hashlib
import os
from datetime import date

for k, v in {"SUPABASE_URL": "https://probe.invalid", "SUPABASE_KEY": "x", "KIMI_API_KEY": "x"}.items():
    os.environ.setdefault(k, v)

import pytest

from extractors import event_site
from extractors.annual_meetings import ACNSExtractor, AGSMeetingExtractor, BIHSExtractor
from extractors.bgs import BGSExtractor, category
from extractors.european_societies import EBMTExtractor, EFICExtractor, EPNSExtractor
from extractors.ra_uk import RAUKExtractor
from extractors.society_reader import SocietyReader, day_in, fee_grid, fully_booked, phase, points, span, tables
from extractors.tribe_society import AnaesthesiaIrelandExtractor, UKKidneyExtractor
from extractors.uk_societies import BOSTAAExtractor, PMHAExtractor, PROSExtractor, PEdSIGExtractor, AssociationOfAnaesthetistsExtractor as AoA, days

TODAY = date(2026, 12, 29)
START = date(2027, 4, 21)


def rows(tiers):
    return [(t["tier_label"], t["price_gbp"], t["currency"], t.get("early_bird_deadline")) for t in tiers]


@pytest.fixture
def site(monkeypatch):
    pages = {}
    monkeypatch.setattr(event_site, "get", lambda url, browser=None: pages.get(url))
    monkeypatch.setattr(event_site, "shown", lambda url, page, selector, **agent: pages.get(url) or "")
    return pages


def test_dates_and_price_headings():
    assert span("6 - 10 April 2027") == ("2027-04-06", "2027-04-10")
    assert day_in("on or before February 25", START) == date(2027, 2, 25)
    assert day_in("until 14 Dec", START) == date(2026, 12, 14)                 # no year: the last one before the event
    assert phase("Early<small>until 14 Dec 2026, 23:59 CET</small>", START) == ("Early", True, "2026-12-14")
    assert phase("Late from 23 Mar 2027", START) == ("Late", False, None)


def test_fee_grid_is_all_or_nothing():
    head = "<tr><th>Category</th><th>Early until 14 Dec 2026</th><th>Late</th></tr>"
    good = head + "<tr><td>Member</td><td>\u20ac845</td><td>\u20ac1,077</td></tr>"
    assert rows(fee_grid(good, START, "EUR")) == [("Member \u00b7 Early", 845.0, "EUR", "2026-12-14"), ("Member \u00b7 Late", 1077.0, "EUR", None)]
    assert fee_grid(good + "<tr><td>Student</td><td>ask us</td><td>\u20ac10</td></tr>", START, "EUR") == []     # one unreadable cell
    assert fee_grid(good + "<tr><td></td><td>\u20ac5</td><td>\u20ac10</td></tr>", START, "EUR") == []            # a price without a name


def test_a_changed_listing_is_a_failure_not_an_empty_calendar(site):
    site[BGSExtractor.LISTING_URL] = "<html><p>We have a new website</p></html>"
    reader = BGSExtractor({"id": 173})
    assert reader.list_shells_override() == [] and not reader.verified_empty


def test_bgs_names_who_pays():
    assert category("<p>Senior Doctors</p><p>Consultants and equivalent</p><p>Fee per day</p>") == "Senior Doctors"
    assert category("<p>Standard Rate: Resident and SAS Grade Doctors</p><p>Healthcare Professionals</p>") == \
        "Resident and SAS Grade Doctors / Healthcare Professionals"


def test_epns_takes_only_its_own_meetings(site):
    row = "<tr><td>{}</td><td>{}</td><td>{}</td><td><a href='{}'>link</a></td></tr>".replace("'", '"')
    html = "<p>* denotes EPNS event</p><table>" + row.format("28 - 29 May 2027", "EPNS Training Course: Epilepsy *", "Thessaloniki, Greece", "https://e.test/c") + \
        row.format("30 - 31 May 2027", "EPNS Training Course: Immune *", "Thessaloniki, Greece", "https://e.test/c") + \
        row.format("1 - 3 June 2027", "Another society's congress", "Paris, France", "https://x.test") + "</table>"
    got = EPNSExtractor({"id": 178}).list_events(html, TODAY)
    assert [(s["title"], s["start_date"]) for s in got] == [("EPNS Training Course: Epilepsy", "2027-05-28"), ("EPNS Training Course: Immune", "2027-05-30")]
    assert len({s["source_url"] for s in got}) == 2                             # two courses on one page stay two events
    site[EPNSExtractor.LISTING_URL] = html
    kept = EPNSExtractor({"id": 178}).list_shells_override()                    # the scraper stores an event under its booking_url
    assert len({s["booking_url"] for s in kept}) == 2 and {s["page_url"] for s in kept} == {"https://e.test/c"}


def test_epns_congress_fee_lines():
    lines = ["Medical Students \u00b2", "Congress Ticket In-person until 23.02.2027, CET", "from EUR 35 EPNS members", "from EUR 50 non-members",
             "Congress Ticket In-person from 24.02.2027, CET", "from EUR 45 EPNS members", "from EUR 60 non-members", "Pre-Congress Course", "from EUR 90"]
    got = rows(EPNSExtractor.congress_fees(lines, date(2027, 4, 6)))
    assert got[0] == ("Medical Students \u00b7 EPNS members \u00b7 Congress Ticket In-person \u00b7 Early bird", 35.0, "EUR", "2027-02-23")
    assert [r[1] for r in got[:4]] == [35.0, 50.0, 45.0, 60.0]


def test_efic_leaves_the_other_societys_table_out(site):
    root = "https://europeanpainfederation.eu/efic2027/"
    site[root + "registration/"] = (
        "<table class='efic27-fees'><caption>EFIC 2027 registration fees by category and phase</caption>"
        "<tr><th>Category</th><th>Early<small>until 14 Dec 2026</small></th><th>Standard</th></tr>"
        "<tr><th>Non-Member <a class=\"efic27-elig\">Eligibility</a></th><td>\u20ac940</td><td>\u20ac1,087</td></tr></table>"
        "<table><caption>BPS meeting</caption><tr><th>Category</th><th>Fee</th></tr><tr><td>Member</td><td>\u20ac100</td></tr></table>")
    out = {}
    shell = {"title": "EFIC Congress 2027 - Pain in Europe", "start_date": "2027-04-21", "place": "Scottish Event Campus (SEC), Glasgow"}
    read = EFICExtractor({"id": 179}).read(shell, "<p>EFIC Congress 2027 - Pain in Europe XV</p>", root, out)
    assert rows(read.tiers) == [("Non-Member \u00b7 Early", 940.0, "EUR", "2026-12-14"), ("Non-Member \u00b7 Standard", 1087.0, "EUR", None)]
    assert (out["venue_name"], out["city"], out["conference_name"]) == ("Scottish Event Campus (SEC)", "Glasgow", "EFIC Congress 2027 - Pain in Europe XV")


def test_ebmt_uses_the_printed_day_and_reads_fee_blocks(site):
    card = ('<article class="node__event"><h3>53rd Annual Meeting</h3><a href="/events/53rd">x</a><time datetime="2027-04-11T05:30:00Z">Apr 11, 2027</time>'
            '<time datetime="2027-04-13T22:00:00Z">Apr 14, 2027</time> / Rotterdam, Netherlands</article>')
    got = EBMTExtractor({"id": 180}).list_events(card, TODAY)[0]
    assert (got["start_date"], got["end_date"], got["place"]) == ("2027-04-11", "2027-04-14", "Rotterdam, Netherlands")
    lines = ["Early fee (until 9 December 2026; 23:59 CET)", "Nurses \u2013 Non-member: \u20ac 125", "Accompanying programme", "Dinner: \u20ac 80"]
    assert rows(EBMTExtractor.fee_blocks(lines, date(2027, 2, 4))) == [("Nurses \u00b7 Non-member \u00b7 Early", 125.0, "EUR", "2026-12-09")]


def test_bihs_own_events_only_and_no_fees_from_last_year(site):
    row = '<div class="date_row"><div class="col-sm-4">{}</div><a href="/events/{}">{}</a></div>'
    html = "view=year" + row.format("20 Sep 9:00AM &ndash; 21 Sep 5:00PM 2027", "70/asm", "BIHS 46th Annual Scientific Meeting 2027") + \
        row.format("13 May 9:00AM &ndash; 15 May 5:00PM 2027", "71/whc", "World Hypertension Congress 2027")
    reader = BIHSExtractor({"id": 177})
    got = reader.list_events(html, TODAY)
    assert [(s["title"], s["start_date"], s["end_date"]) for s in got] == [("BIHS 46th Annual Scientific Meeting 2027", "2027-09-20", "2027-09-21")]
    old = "<p>Member - Student</p><p>Early Bird Closes \u2013 22 June 2026</p><p>Early Bird 2 day ticket - \u00a3150</p>"
    out = {}
    assert not reader.read(got[0], "<p>The meeting will be held in Belfast 2027</p>" + old, got[0]["booking_url"], out).tiers
    assert out["city"] == "Belfast"


def test_acns_and_ags_need_the_right_year(site):
    home = "https://www.acns.org/meetings/annual-meeting-and-courses/2027-annual-meeting--courses"
    site[home + "/registration"] = ("<p>will be held Saturday, March 6 through Tuesday, March 9, 2027, in Seattle, Washington.</p><table>"
                                    "<tr><th></th><th colspan=2>Advance (on or before February 25)</th><th colspan=2>On-Site</th></tr>"
                                    "<tr><th></th><th>Full Registration</th><th>Day Pass</th><th>Full Registration</th><th>Day Pass</th></tr>"
                                    "<tr><td>ACNS Members\u2666</td><td>$800</td><td>$480</td><td>$920</td><td>$550</td></tr></table>")
    reader = ACNSExtractor({"id": 181})
    shell = reader.list_events(f'<a href="{home}">2027</a><p>Hyatt Regency Seattle | Seattle, Washington</p>', TODAY)[0]
    assert (shell["start_date"], shell["end_date"], shell["venue"]) == ("2027-03-06", "2027-03-09", "Hyatt Regency Seattle")
    assert rows(reader.read(shell, "", home, {}).tiers)[0] == ("ACNS Members \u00b7 Advance \u00b7 Full registration", 800.0, "USD", "2027-02-25")
    site[home + "/registration"] = site[home + "/registration"].replace("2027", "2026")
    assert reader.read(shell, "", home, {}) is None
    ags = AGSMeetingExtractor({"id": 182}).list_events("<p>will be held at the Georgia World Congress Center in Atlanta, GA on May 20-22, 2027</p>", TODAY)[0]
    assert (ags["start_date"], ags["end_date"], ags["city"]) == ("2027-05-20", "2027-05-22", "Atlanta")


def test_raukown_fee_sentences():
    lines = ["Early Registration until 5 February 2027 \u2013 \u00a3475.00 per candidate", "\u00a3525.00 per candidate from 6 February 2027"]
    assert [(t["price_gbp"], t.get("early_bird_deadline")) for t in RAUKExtractor._own_fees(lines, date(2027, 4, 8))] == [(475.0, "2027-02-05"), (525.0, None)]


def test_fees_sponsors_and_speaker_lists_are_not_a_description():
    from extractors.society_reader import _NOT_ABOUT_RE as no
    assert no.search("Early registration until 5 February: \u00a3475 per candidate") and no.search("The meeting is sponsored by industry")
    assert no.search("Antonio M. Risitano, Krzysztof Ka\u0142wak, Ali Bazarbachi, Annalisa Ruggeri")
    assert not no.search("A two-day course for registrars, consultants, nurses and pharmacists in Preston.")


def test_nothing_searches_other_pages_for_prices():
    assert SocietyReader.DISCOVERY_ENABLED is False and SocietyReader.PRICING_READER_ONLY is True


def test_bgs_abstract_table_gives_each_meeting_its_own_row():
    row = "<tr><td>{}</td><td>1 November 2026</td><td>{}</td><td>Week commencing 8 February 2027</td><td>{}</td><td>Submit</td></tr>"
    html = "<table>" + row.format("2027 Wales Spring Meeting", "Closes: 5pm 8 January 2027", "5 March 2027") + \
        row.format("2027 Spring Meeting", "Closes: 5pm GMT 26 February 2027", "17-18 May 2027") + \
        row.format("Falls", "Closes: 5pm GMT 22 June 2027", "14 September") + "</table>"
    page = lambda day: BGSExtractor.abstract_page({"start_date": day, "conference_name": "M"}, "https://www.bgs.org.uk/abstracts", html)   # noqa: E731
    assert "26 February 2027" in page("2027-05-17") and "8 January" not in page("2027-05-17")
    assert "22 June 2027" in page("2027-09-14") and page("2027-11-18") == ""
    assert BGSExtractor.abstract_page({}, "https://www.bgs.org.uk/27CV", "<p>x</p>") == "<p>x</p>"


def test_rauk_meeting_pages_carry_the_meetings_name():
    event = {"conference_name": "RA-UK Annual Scientific Meeting 2027", "source_url": "https://ra-uk.org/asm#2027"}
    html = "<title>Abstracts</title><h1>Abstract Submission</h1><p>closes 26th February 2027</p>"
    got = RAUKExtractor.abstract_page(event, "https://ra-uk.org/asm/abstracts", html)
    assert "<h1>RA-UK Annual Scientific Meeting 2027</h1>" in got and "26th February 2027" in got
    assert RAUKExtractor.abstract_page({"source_url": "https://ra-uk.org/courses/2027/x"}, "https://ra-uk.org/asm/abstracts", html) == html


def test_points_only_when_given():
    assert points(["The course is accredited for 12 CME credits by the Royal College of Physicians, London."])[0] == 12
    assert points(["\u2705 Approved for 12 CPD Points"])[0] == 12
    assert points(["12 CPD points have been applied for"]) is None and points(["accredited for 9.5 EBAH-CME credits"]) is None
    assert points(["accredited for 6 CPD points", "accredited for 12 CPD points"]) is None


def test_fully_booked_is_about_the_whole_event():
    assert fully_booked(["Update 08/12/2026: The course is fully booked, registration on the waiting list is possible"])
    assert not fully_booked(["Registration closes when the course is fully booked", "The Tuesday workshop is sold out", "We were fully booked last year"])


def test_a_full_course_is_read_from_its_booking_page(site):
    site["https://app.oxfordabstracts.com/register/event/1"] = "<h1>Advanced Nephrology Course 2027</h1><p>The course is fully booked</p>"
    shell = {"title": "Advanced Nephrology Course 2027", "text": "", "organiser": "", "venue": "", "city": "", "country": "", "postcode": "", "tags": [],
             "cost": [], "currency": "", "website": "https://app.oxfordabstracts.com/register/event/1", "start_date": "2027-01-05"}
    out = {"event_type": "course"}
    UKKidneyExtractor({"id": 175}).read(shell, "", "https://u.test", out)
    assert out["is_sold_out"] is True


def test_cai_conferences_outside_its_calendar(site):
    page = "https://www.anaesthesia.ie/college/emerging-leaders-conference-27/"
    site["https://www.anaesthesia.ie/"] = f'<a href="{page}">Emerging Leaders</a>'
    site[page] = "<p>Join us at the CAI Emerging &amp; Established Leaders Conference 2027 on 25th \u2013 26th of February 2027.</p>"
    got = AnaesthesiaIrelandExtractor({"id": 176}).list_events('{"events": [], "total_pages": 1}', TODAY)
    assert [(s["title"], s["start_date"], s["end_date"]) for s in got] == [("Emerging & Established Leaders Conference 2027", "2027-02-25", "2027-02-26")]


def test_cai_congress_with_its_save_the_date(site):
    page = "https://www.anaesthesia.ie/college/annual-congress-2027/"
    years = "https://www.anaesthesia.ie/patient-information/annual-congress/"                # the menu knows only this page; it links the new one
    site["https://www.anaesthesia.ie/"] = f'<a href="{years}">Annual Congress</a>'
    site[years] = f'<a href="{page.replace("2027", "2025")}">Annual Congress 2025</a><a href="{page}">Annual Congress 2027</a>'
    site[page] = ("<h1>Annual Congress 2027 \u2013 Save the Date</h1><p>Mark your calendars for 26\u201328 May 2027 as Annual Congress returns to University College "
                  "Dublin (UCD) for three days of learning.</p>")
    reader, out = AnaesthesiaIrelandExtractor({"id": 176}), {}
    got = reader.list_events('{"events": [], "total_pages": 1}', TODAY)
    assert [(s["title"], s["start_date"], s["end_date"]) for s in got] == [("CAI Annual Congress 2027", "2027-05-26", "2027-05-28")]
    assert reader.read(got[0], site[page], page, out) is None
    assert (out["venue_name"], out["city"], out["region"]) == ("University College Dublin", "Dublin", "Ireland")


def test_epns_town_and_format_from_its_own_pages(site):
    site["https://www.epns.info/educational-events/"] = "<p>Next Course: Tashkent, Uzbekistan, 25-27 October 2027</p>"
    html = "<p>* denotes EPNS event</p><table><tr><td>25-27 October 2027</td><td>EPNS Central Eurasia Workshop: Epilepsy</td><td>Uzbekistan</td><td></td></tr></table>"
    reader, out = EPNSExtractor({"id": 178}), {}
    shell = reader.list_events(html, TODAY)[0]
    reader.read(shell, "<p>Location: National Institute of Continuing Medical Education, Dept, Uzbekistan</p>", "https://www.epns.info/w/", out)
    assert (out["venue_name"], out["city"]) == ("National Institute of Continuing Medical Education", "Tashkent")
    page = "<p>11-15 September 2029 \u00b7 Hybrid: Stockholm, Sweden, and aspects on a virtual platform.</p>"
    out = {}
    reader.read({"start_date": "2029-09-11", "place": "Stockholm, Sweden"}, page, "https://www.epns.info/epns-congresses/", out)
    assert out["event_format"] == "hybrid"


def test_ebmt_meetings_of_later_years(site):
    site["https://www.ebmt.org/annual-meeting-educational-events"] = (
        "<h3>53rd Annual Meeting of the EBMT</h3><p>Date: 11-14 April 2027</p><p>City: Rotterdam, Netherlands</p>"
        "<h3>54th Annual Meeting of the EBMT</h3><p>Date: 9-12 April 2028</p><p>City: to be announced</p>")
    card = '<article><h3>EBMT 2027 Annual Meeting</h3><a href="/events/ebmt-2027">x</a><time>11 April 2027</time> - <time>14 April 2027</time> / Rotterdam, Netherlands<</article>'
    got = EBMTExtractor({"id": 180}).list_events(card, TODAY)
    assert [(s["title"], s["start_date"], s["end_date"], s["place"]) for s in got][1:] == [("54th Annual Meeting of the EBMT", "2028-04-09", "2028-04-12", "")]


def test_efic_calendar_gives_uk_meetings_only(site):
    root = "https://europeanpainfederation.eu"
    event = ('<h1 class="tribe-events-single-event-title">{}</h1><abbr class="tribe-events-abbr tribe-events-start-date published dtstart" title="2027-05-27"></abbr>'
             '<ul><li class="tribe-events-meta-item tribe-venue"> Suttie Centre </li></ul><span class="tribe-locality">Aberdeen</span>'
             '<span class="tribe-country-name">{}</span><li class="tribe-events-meta-item tribe-organizer">{}</li>')
    site[root + "/events/month/2027-05/"] = "".join(f'<a href="{root}/event/{x}/">x</a>' for x in "abc")
    site[root + "/event/a/"] = event.format("Aberdeen Workshop", "United Kingdom", "PAIN EVENTS")
    site[root + "/event/b/"] = event.format("Pain 2027", "Italy", "x")
    site[root + "/event/c/"] = event.format("BPS 60th ASM", "United Kingdom", "British Pain Society")
    got = EFICExtractor({"id": 179}).calendar(TODAY)
    assert [(s["title"], s["start_date"], s["end_date"]) for s in got] == [("Aberdeen Workshop", "2027-05-27", "2027-05-27")]


def test_acns_abstract_dates_one_row_a_line():
    html = ("<table><tr><td>Poster Abstract Submission Open</td><td>October 1, 2026</td></tr><tr><td>Poster Abstract Submission Deadline</td>"
            "<td>November 15, 2026</td></tr></table>")
    got = ACNSExtractor.abstract_page({"conference_name": "ACNS 2027"}, "https://www.acns.org/x/call-for-poster-abstracts", html)
    assert "<p>Poster Abstract Submission Deadline: November 15, 2026</p>" in got
    assert ACNSExtractor.abstract_page({}, "https://www.acns.org/x/registration", html) == html


def test_ukka_poster_call_with_a_prize_is_still_the_abstract_call():
    from extractors import abstract_reader as reader
    event = {"conference_name": "Taster Course in Nephrology", "start_date": "2027-01-25", "end_date": "2027-01-25", "source_url": "https://u.test/t"}
    html = ("<h1>Taster Course in Nephrology</h1><p>25 January 2027</p><h3>National poster presentation and prize opportunities available!</h3>"
            "<p>Submit your abstract to <strong>posters@renal.example.com</strong> by 17:00 on Friday 8 January 2027.</p>")
    got = reader.read_abstracts(event, [reader.Page("https://u.test/t", UKKidneyExtractor.abstract_page(event, "https://u.test/t", html))], TODAY)
    assert str(got.deadline) == "2027-01-08"


class _Page:
    def __init__(self, html):
        self.html = html

    def content(self):
        return self.html


def test_how_small_societies_write_two_days():
    two = ("2027-01-28", "2027-01-29")
    assert days("January 28th & 29th, 2027") == days("28\u1d57\u02b0 Jan 2027, (10:00) - 29\u1d57\u02b0 Jan 2027, (16:00)") == days("28th - 29th January 2027") == two


def test_bostaa_reads_the_event_page_only_when_it_is_the_same_event(site):
    site[BOSTAAExtractor.LISTING_URL] = """<h1>Upcoming Meetings & Events</h1><div class="event col-12"><h2><a href="Knee-2026">Knee Masterclass</a></h2>
        <ul><li>Meeting</li><li>January 28th & 29th, 2027</li></ul></div>"""
    own = """<h1>Knee Masterclass</h1><div>Event Information</div><ul><li>%s</li><li>The Expert Connect Centre, Croxley Park, Hatters Lane, Watford, Herts,
        WD18 8YE</li></ul><div><a href="https://booking.example/bostaa">Register Now</a></div><p>Registration Fee:</p><p>International Delegates - \u00a31500<br>
        UK Delegates - \u00a31200)<br></p>"""
    reader = BOSTAAExtractor({"id": 183})
    shell = reader.list_shells_override()[0]
    assert shell["booking_url"].endswith("/Upcoming#knee-masterclass-2027") and (shell["start_date"], shell["end_date"]) == ("2027-01-28", "2027-01-29")
    site["https://www.bostaa.ac.uk/Knee-2026"] = own % "January 28th & 29th, 2027"
    out = reader.extract_detail(None, shell, None)
    assert (out["venue_name"], out["city"], out["organiser_url"]) == ("The Expert Connect Centre, Croxley Park", "Watford", "https://booking.example/bostaa")
    assert rows(out["pricing_tiers"]) == [("International Delegates", 1500.0, "GBP", None), ("UK Delegates", 1200.0, "GBP", None)]
    site["https://www.bostaa.ac.uk/Knee-2026"] = own % "January 29th & 30th, 2026"                  # last year's page
    assert not reader.extract_detail(None, shell, None).get("pricing_tiers")


def test_pmha_conference_has_a_place_and_a_ticket_link_but_no_guessed_price(site):
    html = """<h1>The 2027 PMHA Winter Conference</h1><p>28th Jan 2027, (10:00) - 29th Jan 2027, (16:00)</p><p>{Ettington Park Luxury Hotel, CV37 8BU}</p>
        <a href="https://www.letsreg.com/uk/event/pmha_2027">Get Tickets</a><p>Alderminster, Stratford-upon-Avon, Warwickshire,</p><p>CV37 8BU</p>"""
    site[PMHAExtractor.LISTING_URL] = html
    reader = PMHAExtractor({"id": 184})
    shell = reader.list_shells_override()[0]
    out = reader.extract_detail(_Page(html), shell, None)
    assert (shell["title"], shell["start_date"], shell["end_date"]) == ("PMHA Winter Conference 2027", "2027-01-28", "2027-01-29")
    assert (out["venue_name"], out["city"]) == ("Ettington Park Luxury Hotel", "Stratford-upon-Avon") and out["organiser_url"].endswith("pmha_2027")
    assert not out.get("pricing_tiers")


def test_pros_congress_and_education_day_keep_their_own_prices(site):
    root = "https://www.pros2027.org"
    site[PROSExtractor.LISTING_URL] = '<h1>Calendar</h1><a href="/news-calendar/events/pros-2027-conference/">PROS 2027 Conference</a>'
    site["https://intpros.org/news-calendar/events/pros-2027-conference/"] = f"""<p>16 June 2027</p><p>PROS Education Day</p><p>Manchester, United Kingdom</p>
        <p>17 - 19 June 2027</p><p>PROS 2027 Congress</p><p>Manchester, United Kingdom</p><a href="{root}/">Register</a>"""
    home = "".join(f'<a data-part="menu-item-link" href="{root}/{u}">{t}</a>' for u, t in (("a", "CONGRESS INFORMATION"), ("b", "REGISTRATION")))
    site[root + "/a"] = "<p>Education day venue:</p><p>The Christie Institute,</p><p>17-19th June 2027</p><p>Conference venue: Bridgewater Hall Manchester</p>"
    site[root + "/b"] = """<p>PROS 2027</p><p>Residents grants - 4 x \u00a3500</p><p>Late & Onsite Registration(from 16th February 2027)</p>
        <p>Member - Clinician - \u00a3800</p><p>Patients/Foundations - \u00a3350</p><p>Early Bird (by 15th February 2027)</p><p>Member - Clinician - \u00a3600</p>
        <p>Patients/Foundations - \u00a3200</p><p>Education Day - Hybrid Event</p><p>access to this event is free for all</p><p>PROS members.</p>
        <p>Registration Fee (Onsite or Virtual Access)</p><p>Non-Member - Clinician - \u00a3110</p>"""
    reader = PROSExtractor({"id": 185})
    day, congress = sorted(reader.list_shells_override(), key=lambda s: s["start_date"])
    assert day["booking_url"] != congress["booking_url"] and (congress["start_date"], congress["end_date"]) == ("2027-06-17", "2027-06-19")
    out = reader.extract_detail(_Page(home), congress, None)
    assert (out["venue_name"], out["city"]) == ("Bridgewater Hall", "Manchester")
    assert rows(out["pricing_tiers"]) == [
        ("Member \u00b7 Clinician \u00b7 Late and onsite", 800.0, "GBP", None), ("Patients/Foundations \u00b7 Late and onsite", 350.0, "GBP", None),
        ("Member \u00b7 Clinician \u00b7 Early bird", 600.0, "GBP", "2027-02-15"), ("Patients/Foundations \u00b7 Early bird", 200.0, "GBP", "2027-02-15")]
    out = reader.extract_detail(_Page(home), day, None)
    assert out["venue_name"] == "The Christie Institute" and out["event_format"] == "hybrid"
    assert rows(out["pricing_tiers"]) == [("PROS member", 0.0, "GBP", None), ("Non-Member \u00b7 Clinician", 110.0, "GBP", None)]


def test_a_congress_site_named_after_the_event_gives_its_deadline_to_the_congress_only():
    from extractors import abstract_reader as reader
    home = "<title>Welcome | Paediatric Radiation</title><h1>Welcome</h1><p>16-19 June 2027</p>"
    call = "<title>Abstract submission | Paediatric Radiation</title><h1>Abstract Submission</h1><p>Submission deadline: 15 January 2027 (23:59 GMT)</p>"

    def deadline(name, start):
        event = {"conference_name": name, "start_date": start, "end_date": start}
        pages = [reader.Page(f"https://www.pros2027.org/{u}", PROSExtractor.abstract_page(event, u, h)) for u, h in (("", home), ("blank-5", call))]
        return reader.read_abstracts(event, pages, TODAY).deadline
    assert str(deadline("PROS 2027 Congress", "2027-06-17")) == "2027-01-15"
    assert deadline("PROS 2027 Education Day", "2027-06-16") is None and deadline("PROS 2028 Congress", "2028-06-16") is None


def test_pedsig_ticket_table(site):
    site[PEdSIGExtractor.LISTING_URL] = """<h2>Upcoming Events</h2><h2 class="title"><a href="/events/winter-2027">Winter Meeting 2027</a></h2>
        <div class="tags"><div class="mdi mdi-calendar">23 Feb 2027 2:00pm</div></div>"""
    reader = PEdSIGExtractor({"id": 186})
    shell = reader.list_events(site[PEdSIGExtractor.LISTING_URL], TODAY)[0]
    assert (shell["start_date"], shell["end_date"], shell["booking_url"]) == ("2027-02-23", "2027-02-23", "https://www.pedsig.co.uk/events/winter-2027")
    row = '<table class="tickets"><tr><th>Ticket</th><th>Cost</th><th>Quantity</th></tr><tr><td>Ticket</td><td>%s</td><td>%s</td></tr></table>'
    got = reader.read(shell, row % ("Free", "Members only"), "", {}).tiers
    assert [(t["tier_label"], t["price_gbp"]) for t in got] == [("Members only", 0.0)]
    assert [(t["tier_label"], t["price_gbp"]) for t in reader.read(shell, row % ("\u00a325.00", "1"), "", {}).tiers] == [("Ticket", 25.0)]


def test_association_list_keeps_dated_events_only():
    card = ('<div class="wrapper-aagbi-grid"><a class="aagbi-grid-permalink" href="/Events/Event-Details.aspx?eventDateId=%d"><span class="aagbi-grid-info">'
            '<span class="aagbi-grid-type">%s</span> <span class="aagbi-grid-date">%s</span></span><span class="aagbi-grid-title">%s</span></a>'
            '<span class="location-label">%s</span> <div>View</div></div>')
    rows = [(1, "Hybrid Conference", '<span style="x">Thursday 14&nbsp; - Friday 15 January 2027</span>', "Winter Meeting 2027", "London"),
            (2, "Course", "Monday 14 and Tuesday 15 June 2027", "SAFE Paediatrics - North East", "Ashington"),
            (3, "Webinar", "Tuesday 13 April 2027 | 12:30-17:00<br>", "Webinar: Iron Matters", "Online"),
            (7, "Webinar", "Tuesday 13 April 2027", "Webinar: Less Than Full-Time (LTFT) Matters 2027", "Online"),
            (4, "Web recordings", "Available on demand", "Webinar recording: Iron", "Online"),
            (5, "Course", "Thursday 21 January 2027 10:00 - 16:00", "Echo final practical assessment", "London"),
            (6, "Course", "Monday 22 and Tuesday 23 February 2027", "SAFE Paediatrics - Limerick", "Limerick")]
    got = AoA({"id": 187}).list_events("".join(card % r for r in rows), TODAY)
    assert [(s["title"], s["start_date"], s["end_date"], s["town"]) for s in got] == [
        ("Winter Meeting 2027", "2027-01-14", "2027-01-15", "London"), ("SAFE Paediatrics - North East", "2027-06-14", "2027-06-15", "Ashington"),
        ("Iron Matters", "2027-04-13", "2027-04-13", "Online")]
    assert got[0]["booking_url"].endswith("/eventDateId/1")


def test_association_fee_boxes():
    def read(*lines):
        return [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in AoA.fees(list(lines), date(2027, 4, 13))]
    assert read("\u00a3230 - Members \u00a3172.50 - Retired Members") == [("Members", 230.0, None), ("Retired Members", 172.5, None)]
    assert read("Full member - \u00a3185 Non-member - \u00a3425") == [("Full member", 185.0, None), ("Non-member", 425.0, None)]
    assert read("In-person attendance", "\u00a3275 - Members", "Online attendance", "\u00a3215 - Members") == [
        ("In-person \u00b7 Members", 275.0, None), ("Online \u00b7 Members", 215.0, None)]
    assert read("Early bird fees until March 13 2027", "Full Members - \u00a340", "Fees from March 14 2027", "Full Members - \u00a350") == [
        ("Full Members \u00b7 Early bird", 40.0, "2027-03-13"), ("Full Members \u00b7 Standard", 50.0, None)]
    assert read("\u00a3230 - Members", "from \u00a3100 for groups") == []


def test_winter_meeting_tickets_printed_as_sentences():
    got = AoA.fee_sentences(["A 1-day fee of \u00a380 (in-person) or \u00a370 (virtual) is available for medical students.",
                             "A 1-day fee of \u00a3160 (in-person) is avaialble for AA's in training.", "A fee of \u00a325 is payable for changes.",
                             "A fee of \u00a380 per day is available for member Operating Department Practitioners."])
    assert [(t["tier_label"], t["price_gbp"]) for t in got] == [
        ("1 day in person \u00b7 Medical students", 80.0), ("1 day online \u00b7 Medical students", 70.0), ("1 day in person \u00b7 AAs in training", 160.0),
        ("1 day \u00b7 Member Operating Department Practitioners", 80.0)]


def test_winter_meeting_leaves_closed_columns_out():
    head = "<tr><td>Ticket type</td><td>Super early member booking (closed Monday 14 September)</td><td>*Early member booking (book by Thursday 3 December)</td>" \
           "<td>Standard member booking</td><td>Non - member</td><td>Member saving</td></tr>"
    rows = "".join(f"<tr><td>{w}</td>" + "".join(f"<td>\u00a3{p}</td>" for p in ps) + "</tr>" for w, ps in
                   (("Consultant member", (435, 450, 510, 825, 390)), ("Retired member", (325, 335, 380, 825, 500))))
    page = f"<table><tr><td>1 - day in person ticket</td></tr></table><table>{head}{rows}</table>"
    late = [(t["tier_label"], t["price_gbp"]) for t in AoA.meeting_fees(page + "<p>* Early booking has now closed.</p>", date(2027, 1, 14))]
    assert late == [("1 day in person \u00b7 Consultant member \u00b7 Standard", 510.0), ("1 day in person \u00b7 Retired member \u00b7 Standard", 380.0),
                    ("1 day in person \u00b7 Non-member", 825.0)]
    assert [t["early_bird_deadline"] for t in AoA.meeting_fees(page, date(2027, 1, 14))] == ["2026-12-03", "2026-12-03", None, None, None]


def test_association_event_panel():
    panel = ('<div class="events-info-date panel-item"><h6>Date</h6><p>Tuesday 9 and Wednesday 10 March 2027</p></div><div class="events-info-location panel-item">'
             '<h6>Location</h6><p>%s<br>%s<br>%s</p></div><div class="events-info-fees panel-item"><h6>Fees</h6><p>Member - \u00a3445</p></div>'
             '<div class="events-info-download panel-item"></div><div class="event-body"><h2>What is it</h2>The same on every page, whatever the event is about, so never used.'
             '<br style="x">About this seminar<br>This two-day course covers the essentials of anaesthesia for children.<br>Intended audience</div>')
    shell = {"title": "SAFE", "start_date": "2027-03-09", "end_date": "2027-03-10", "kind": "Course", "town": "Boston"}
    out = {}
    fees = AoA({"id": 187}).read(shell, panel % ("Education Centre - Lincoln", "NHS Group Pilgrim Hospital Boston, Sibsey Road Boston", "PE21 9QS"), "https://u.test", out)
    assert (out["venue_name"], out["city"], out["region"], out["event_type"]) == ("Education Centre, Pilgrim Hospital", "Boston", "East Midlands", "course")
    assert out["description"].startswith("This two-day course") and [t["price_gbp"] for t in fees.tiers] == [445.0]
    out = {}
    AoA({"id": 187}).read({**shell, "town": "Ashington"}, panel % ("DASH", "Woodhorn Lane Ashington Northumberland", "NE63 9JJ"), "https://u.test", out)
    assert (out["venue_name"], out["region"], out["venue_address"]) == ("DASH", "Northumberland", "Woodhorn Lane Ashington Northumberland, NE63 9JJ")
    assert AoA({"id": 187}).read({**shell, "start_date": "2028-03-09"}, panel % ("a", "b", "c"), "https://u.test", {}) is None


# ---- the map of every source, and the nightly self-check -----------------------------------------------------------------
from extractors import EXTRACTOR_REGISTRY as EXTRACTORS, self_check, source_maps  # noqa: E402


def test_every_source_has_a_complete_map():
    ids = [i for i, c in EXTRACTORS.items() if isinstance(c, type) and issubclass(c, SocietyReader)]
    assert len(ids) >= 15
    for i in ids:
        m = source_maps.MAPS.get(i)
        assert m, f"source {i}: no map in extractors/source_maps.py"
        for k in source_maps.KEYS:
            assert (m.get(k) or "").strip(), f"source {i}: the map does not say where {k!r} sits"
            assert m[k].strip() not in ("none", "none:"), f"source {i}: {k!r} is 'none' without a reason"
        assert set(m) == set(source_maps.KEYS), f"source {i}: unknown keys {set(m) - set(source_maps.KEYS)}"


def _missed(html, **out):
    return dict(self_check.missed({"event_format": "in_person", "venue_name": "Hall", **out}, [html], html))


def test_self_check_reports_what_the_page_shows_and_was_not_saved():
    html = ("<nav>Fully booked \u00a3999</nav><p>Consultant \u00a3120</p><p>Trainee \u00a360</p><p>Gala dinner \u00a375</p><p>This course is now fully booked</p>"
            "<p>6 CPD points</p>")
    got = _missed(html, pricing_tiers=[{"price_gbp": 120}])
    assert set(got) == {"check:prices", "check:full", "check:cpd"}
    assert got["check:prices"].startswith("1 amount(s)") and "Trainee" in got["check:prices"]
    assert _missed(html, pricing_tiers=[{"price_gbp": 120}, {"price_gbp": 60}], is_sold_out=True, cpd_points=6) == {}
    assert _missed("<p>Register early: once sold out there is a waiting list</p>") == {}
    assert _missed("<p>\u00a3100 + VAT</p>", pricing_tiers=[{"price_gbp": 120}]) == {}


def test_self_check_stops_at_the_add_on_sessions():
    html = "<p>Member $900</p><h2>Pre-conference Sessions</h2><p>$345</p><p>$445</p>"
    out = {"event_format": "in_person", "venue_name": "Hall", "pricing_tiers": [{"price_gbp": 900}]}
    assert "(345, 445)" in dict(self_check.missed(out, [html], html))["check:prices"]
    assert self_check.missed(out, [html], html, None, AGSMeetingExtractor.OTHER_FEES) == []


def test_self_check_venue_and_abstract_line():
    assert "check:venue" in _missed("<p>Venue: Royal College, London</p>", venue_name=None)
    assert _missed("<p>Venue: online</p>", venue_name=None) == {} and _missed("<p>LS1 4AP</p>", venue_name=None, event_format="online") == {}
    assert self_check.abstract_line("<p>Abstract submission closes 4 March 2027</p>").endswith("2027")
    assert self_check.abstract_line("<p>Read the abstract book</p>") == ""


def test_self_check_finds_an_event_outside_the_list():
    html = ('<nav><a href="/college/winter-conference/">Winter Conference 2027</a><a href="/e/1">Spring Meeting 2027</a>'
            '<a href="/old">Annual Meeting 2025</a><a href="/r">Conference report 2027</a></nav>')
    got = self_check.off_the_list(html, "https://x.org/", ["Spring Meeting 2027"], ["https://x.org/e/1"], date(2026, 12, 29))
    assert got == ["Winter Conference 2027 (https://x.org/college/winter-conference/)"]
    card = '<a href="/d?id=7">Course Tuesday 9 and Wednesday 10 March 2027 SAFE Paediatrics - Lincoln</a><a href="/c">EPNS Congress 2029: Stockholm</a>'
    assert self_check.off_the_list(card, "https://x.org/", ["SAFE Paediatrics - Lincoln 2027", "18th EPNS Congress 2029"], [], date(2026, 12, 29)) == []
    assert len(self_check.off_the_list(card, "https://x.org/", ["SAFE Paediatrics - Truro 2027"], [], date(2026, 12, 29))) == 2      # Lincoln is not Truro


def test_self_check_flags_are_saved_and_clear_themselves(monkeypatch):
    import database
    from test_database_fake import FakeSB
    row = {"source_id": 175, "archived": False, "created_at": "2026-12-01", "abstract_deadline": None, "abstract_open": False, "abstract_deadline_note": None}
    sb = FakeSB({"conferences": [{**row, "id": 1, "source_url": "u1"}, {**row, "id": 2, "source_url": "u2", "abstract_deadline": "2027-01-01"}],
                 "contract_flags": []})
    monkeypatch.setattr(database, "supabase", sb)
    database.reset_contract_flags_cache()
    found = [("check:cpd", "6 CPD points"), ("check:abstracts", "Abstracts by 1 March 2027")]
    assert database.save_self_checks(None, 175, {"u1": found, "u2": found}, ["Winter Conference 2027 (https://x)"]) == 4
    assert {(f["conference_id"], f["field"]) for f in sb.tables["contract_flags"]} == {
        (1, "check:cpd"), (1, "check:abstracts"), (1, "check:events"), (2, "check:cpd")}       # event 2 has its date
    assert all(f["reason_code"] == "page_shows_more" for f in sb.tables["contract_flags"])
    database.reset_contract_flags_cache()
    assert database.save_self_checks(None, 175, {"u1": []}, []) == 0                            # event 2 was not read tonight
    assert {(f["conference_id"], f["field"]) for f in sb.tables["contract_flags"]} == {(2, "check:cpd")}
    database.reset_contract_flags_cache()


def test_self_check_amounts_written_the_european_way():
    got = self_check.ticket_amounts(["Members \u20ac 850,00", "Industry \u20ac 1.050,00", "1,000 \u20ac EURO", "\u00a31,045.50", "AUD 75"])
    assert set(got) == {850.0, 1050.0, 1000.0, 1045.5, 75.0}


def test_self_check_keeps_this_years_events_and_drops_those_already_held():
    link = '<a href="/{0}">{1}</a>'.format
    html = link("a", "Autumn Meeting 2027") + link("b", "Spring Conference 3 March 2027") + link("c", "Annual Meeting 2026")
    spring, autumn = date(2027, 1, 2), date(2027, 9, 1)
    assert [x.split(" (")[0] for x in self_check.off_the_list(html, "https://x.org/", [], [], spring)] == ["Autumn Meeting 2027", "Spring Conference 3 March 2027"]
    assert self_check.off_the_list(html, "https://x.org/", [], [], autumn) == []
    assert self_check.not_yet_held(["Spring Conference 2027 (https://x)", "Autumn Meeting 2027 (https://x)"], ["Spring Conference 2027"]) == ["Autumn Meeting 2027 (https://x)"]


# ---- world_societies.py ------------------------------------------------------------------------------------------------
from extractors.world_societies import ACTRIMSExtractor, CFASExtractor, ESBSExtractor, EVRSExtractor, GA2LENExtractor, mark  # noqa: E402


def test_marks_tell_events_on_one_page_apart():
    assert mark("GRAPPA Annual Meeting 2027", "2027-07-15") == "grappa-annual-meeting-2027"
    assert mark("Brain on the beach", "2027-05-25") == "brain-on-the-beach-2027"


def test_esbs_leaves_the_dinner_out(site):
    site["https://e/fees"] = ("<p>Early bird registration deadline 1 March 2027</p><table><tr><td>Full congress badges</td><td></td></tr>"
                              "<tr><td>ESBS members - early fee - until 1 March 2027</td><td>\u20ac 850,00</td></tr><tr><td>ESBS members - late fee</td><td>\u20ac 950,00</td></tr>"
                              "<tr><td>Social programme</td><td></td></tr><tr><td>Gala Diner - Tickets</td><td>\u20ac 150,00</td></tr></table>")
    out, r = {}, ESBSExtractor({"id": 188})
    r._opened = {}
    got = r.read({"start_date": "2027-05-05", "city": "London", "country": "United Kingdom", "pages": {"Registration": "https://e/fees"}}, "", "https://e", out)
    assert rows(got.tiers) == [("Full congress \u00b7 ESBS members \u00b7 Early fee", 850.0, "EUR", "2027-03-01"), ("Full congress \u00b7 ESBS members \u00b7 Late fee", 950.0, "EUR", None)]


def test_london_skull_base_course_from_its_own_site(site):
    own, when = "https://queensquareskullbasemasterclass.com/", "<p>22\u201324 September 2027 \u00b7 London, England</p>"
    site[own + "venues"] = when + ("<p>Day One \u00b7 Operative Technique</p><p>Science Museum</p><p>Exhibition Rd, London SW7 2DD</p>"
                                   "<p>Day Two \u00b7 Anatomy in Focus</p><p>National Hospital</p><p>Queen Square, London WC1N 3BG</p>"
                                   "<p>Black tie dinner, Thursday</p><p>The Savoy Hotel</p><p>The Strand, London WC2R 0EZ</p>")
    ticket = "<p>Early Bird Ticket</p><p>Three-day course \u00b7 early bird price until April 2027 (\u00a31,500 thereafter)</p><p>\u00a31,300</p><p>Dinner</p><p>\u00a3100</p>"
    site[own + "register"] = when + ticket
    shell = {"start_date": "2027-09-22", "end_date": "2027-09-24", "city": "London", "country": "United Kingdom", "own": own, "about": "x"}
    r, out = ESBSExtractor({"id": 188}), {}
    r._opened = {}
    assert rows(r.read(shell, "", "u", out).tiers) == [("Three-day course \u00b7 Early bird", 1300.0, "GBP", None), ("Three-day course \u00b7 Standard", 1500.0, "GBP", None)]
    assert out["venue_name"] == "Science Museum and National Hospital"
    site[own + "register"] = when.replace("2027", "2028") + ticket                      # the next edition's price
    assert r.read(shell, "", "u", {}) is None


def test_actrims_reads_the_table_only_for_its_own_year(site):
    table = ("<table><tr><th>Type</th><th>EARLY August 3 - February 10</th><th>REGULAR February 11 - March 13</th></tr>"
             "<tr><td>Delegate: MD</td><td>$625</td><td>$700</td></tr><tr><td>Virtual Young Investigator</td><td>Free</td><td>Free</td></tr></table>")
    shell, r = {"start_date": "2027-03-11", "city": "Phoenix"}, ACTRIMSExtractor({"id": 190})
    r._opened = {}
    site["https://www.forum.actrims.org/register"] = "<h1>ACTRIMS Forum 2027</h1>" + table
    assert rows(r.read(shell, "", "u", {}).tiers) == [
        ("Delegate \u00b7 Early", 625.0, "USD", "2027-02-10"), ("Delegate \u00b7 Regular", 700.0, "USD", None),
        ("Virtual Young Investigator \u00b7 Early", 0.0, "USD", "2027-02-10"), ("Virtual Young Investigator \u00b7 Regular", 0.0, "USD", None)]
    site["https://www.forum.actrims.org/register"] = "<h1>ACTRIMS Forum 2026</h1>" + table
    assert r.read(shell, "", "u", {}) is None


def test_gafa_prices_are_kept_with_vat():
    html = ("<table><tr><td>HCP</td><td>Fee (VAT 22% \u2013 Not included)</td></tr><tr><td>Nurse</td><td>150 \u20ac EURO</td></tr></table>"
            "<p>5,000 \u20ac EURO \u2013 (VAT 22% \u2013 Not included)</p><p>10 HCP registrations</p>"
            "<p>For Industry individual representative</p><p>1,000 \u20ac EURO \u2013 (VAT 22% \u2013 Not included)</p>")
    assert rows(GA2LENExtractor.gafa_fees(html, "2027", "u").tiers) == [
        ("Nurse \u00b7 incl. 22% VAT", 183.0, "EUR", None), ("Industry individual representative \u00b7 incl. 22% VAT", 1220.0, "EUR", None)]


def test_evrs_last_meetings_prices_are_not_taken(site):
    r = EVRSExtractor({"id": 198})
    r._opened = {}
    site["https://meeting.evrsglobal.com/registration/"] = "<p>Registration fees will be published soon.</p><p>Full Meeting</p><p>220 \u20ac</p><p>Welcome Cocktail 6 November</p>"
    assert r.read({"start_date": "2027-09-02", "title": "24th EVRS Meeting", "meeting": True}, "", "u", {}) is None


def test_cfas_street_glued_to_the_venue_name():
    out, r = {}, CFASExtractor({"id": 194})
    r.read({"own": True, "where": ""}, "<p>Event Location</p><p>Metro Toronto Convention Centre 255 Front Street West</p><p>Toronto, ON M5V 2W6</p>", "u", out)
    assert (out["venue_name"], out["venue_address"], out["city"]) == ("Metro Toronto Convention Centre", "255 Front Street West, Toronto, ON M5V 2W6", "Toronto")


def test_a_table_row_that_is_never_closed_is_still_read():
    head = "<table><tbody><tr><th>Category</th><th>Early until 14 Dec 2026</th></tr><tr><td>Member</td><td>\u20ac845</td></tr>"
    html = head + "<tr><td>Student</td><td>Free</td></tbody></table>"
    assert [r[0] for r in event_site._grid(tables(html)[0])] == ["Category", "Member", "Student"]


def test_evrs_reads_the_full_calendar_with_its_webinars_and_not_the_picture_competition(site):
    row = '<article class="tribe-events-calendar-list__event post-1 {c}"><h4><a href="{u}" title="x" class="tribe-events-calendar-list__event-title-link">{t}</a></h4>' \
          '<time class="tribe-events-calendar-list__event-datetime" datetime="x"><span>{d}</span></time></article>'
    site[EVRSExtractor.LISTING_URL] = "".join(row.format(c=c, u=u, t=t, d=d) for c, u, t, d in (
        ("tribe_events_cat-homepage", "https://evrsglobal.com/evrs-bank/", "Bridge of Light Awards 2027", "December 6, 2026 - February 20, 2027"),
        ("tribe_events_cat-webinar", "https://evrsglobal.com/event/giant/", "Giant Retinal Tear Detachments", "March 20, 2027"),
        ("tribe_events_cat-homepage", "https://meeting.evrsglobal.com/", "24th EVRS Meeting", "September 2, 2027 @ 8:00 am - September 4, 2027 @ 6:00 pm")))
    got = EVRSExtractor({"id": 198}).list_shells_override()
    assert [(s["title"], s["start_date"], s["end_date"]) for s in got] == [
        ("Giant Retinal Tear Detachments", "2027-03-20", "2027-03-20"), ("24th EVRS Meeting", "2027-09-02", "2027-09-04")]
    assert got[1]["booking_url"] == "https://meeting.evrsglobal.com/#2027"


def test_fmf_reads_the_lectures_below_the_congress_cards(site):
    from extractors.world_societies import FMFExtractor
    site[FMFExtractor.LISTING_URL] = """<h2 class="carousel-title">24th World Congress in Fetal Medicine 2027</h2><span class="value">12 - 15 June 2027</span>
        <span class="value">Palma Convention Centre</span><h2>Upcoming courses</h2><div class="upcoming-card webinar-card"><div class="webinar-content">
        <p><span>Lecture Series - H<span>ypertensive disorders of pregnancy</span></span></p><p><strong>Lecturer:</strong> Prof A Person</p>
        <p><span>Date</span> <span>Rescheduled</span> - Friday 15 January&nbsp; 2027 @ 13:30</p>
        <p><a href="https://us02web.zoom.us/webinar/register/WN_1">Register here</a></p></div></div>"""
    r = FMFExtractor({"id": 192})
    talk = next(s for s in r.list_shells_override() if "Lecture" in s["title"])
    assert (talk["title"], talk["start_date"]) == ("FMF Lecture Series: Hypertensive disorders of pregnancy", "2027-01-15")
    out = r.extract_detail(_Page(""), talk, None)
    assert out["event_format"] == "online" and out["organiser_url"].endswith("WN_1") and out["event_type"] == "workshop"


def test_an_event_known_by_a_mark_on_the_list_is_read_on_its_own_page(site):
    from extractors.world_societies import ISICEMExtractor
    url = "https://www2.isicem.org/2/main.asp"
    site[url] = "<h1>Course</h1><p>18 - 19 May 2027</p><p>LOCATION</p><p>AUSTRIA TREND PARKHOTEL SCH\u00d6NBRUNN WIEN</p><p>Hietzinger Hauptstra\u00dfe 10-14,</p><p>1130 Vienna</p>"
    shell = {"title": "Course", "city": "Vienna", "country": "Austria", "about": "", "start_date": "2027-05-18", "end_date": "2027-05-19",
             "booking_url": "https://www.isicem.org/events#course-2027", "page_url": url}
    out = ISICEMExtractor({"id": 189}).extract_detail(_Page("<h1>the list of events</h1>"), shell, None)
    assert out["venue_name"] == "Austria Trend Parkhotel Sch\u00f6nbrunn Wien" and out["venue_address"].endswith("1130 Vienna")


def test_the_list_check_opens_the_sites_other_calendars_and_finds_what_was_not_read(site):
    from extractors import self_check
    menu = """<nav><a href="/events/list/">Calendar</a><a href="/webinars/">Webinars</a><a href="/past-meetings/">Past meetings</a><a href="/abstract-submission/">Events: submit</a>
        <a href="https://other.org/events/">Events</a><a href="/membership/">Join</a></nav>"""
    assert self_check.calendar_pages(menu, "https://soc.org/", ["https://soc.org/"]) == ["https://soc.org/events/list/", "https://soc.org/webinars/"]
    have = [{"title": "Annual Congress", "start_date": "2027-05-12", "end_date": "2027-05-15"}]
    page = """<h3>Annual Congress</h3><p>12 - 15 May 2027</p><h3>Retina webinar</h3><p>20 March 2027</p><p>Abstract deadline: 1 February 2027</p>
        <p>Updated 3 January 2027</p><h3>Old course</h3><p>3 March 2026</p><p>SOC 2028 Annual Meeting</p><p>May 4 - 7</p>"""
    got = self_check.other_dates(page, "u", have, date(2026, 12, 29))
    assert got == ["Retina webinar | 20 March 2027 | Abstract deadline: 1 February 2027 (u)", "SOC 2028 Annual Meeting (u)"]


def test_the_list_check_leaves_an_events_own_slogans_and_milestones_alone():
    html = ("<p>Join us at the largest congress on pain in 2027</p><p>Accommodation</p><p>7 April 2027</p>"
            "<p>Next congress</p><p>EFIC Congress, 5-8 September 2029</p>")
    event = {"title": "EFIC 2027", "start_date": "2027-04-21", "end_date": "2027-04-24", "page_url": "https://x.org/efic2027/"}
    got = self_check.other_dates(html, "https://x.org/efic2027/", [event], TODAY)
    assert len(got) == 1 and "2029" in got[0]


def test_isicem_header_read_in_parts_is_reported_not_dropped(site):
    from extractors.world_societies import ISICEMExtractor
    card = ('<a data-ga-event="event_click" href="https://e/"><h3>Brain on the beach</h3>Ibiza, Spain from <strong>25/05/2027</strong> to <strong>27/05/2027</strong></a>')
    head = ('<a data-ga-label="header-nav-register" data-ga-value="46&lt;sup&gt;th&lt;/sup&gt; ISICEM"><span>Register</span>'
            '<span>09/03/2027 - 12/03/2027</span><span>Brussels, Belgium</span></a>')
    r = ISICEMExtractor({"id": 189})
    r.unread = []
    site["https://www.isicem.org/"] = head.replace("Brussels, Belgium", "")
    assert len(r.list_events(card, TODAY)) == 1 and len(r.unread) == 1
    r.unread = []
    site["https://www.isicem.org/"] = head
    assert [e["start_date"] for e in r.list_events(card, TODAY)] == ["2027-05-25", "2027-03-09"] and not r.unread


# ---- world_societies_2.py ----------------------------------------------------------------------------------------------
from extractors import world_societies_2 as w2  # noqa: E402


def _esnr_table(cells, before="Registration Rates:"):
    head = "<tr><td></td><td>Full/Associate</td><td>Non-members</td></tr>"
    return f"<p>{before}</p><table>{head}<tr><td>Early Fee</td>{cells[0]}</tr><tr><td>Regular Fee</td>{cells[1]}</tr></table>"


def test_esnr_struck_out_prices_are_the_old_ones():
    page = _esnr_table(["<td><p><s>800 \u20ac</s></p><p>600 \u20ac</p></td><td><s>900 \u20ac</s> 700\u20ac</td>", "<td><s>900 \u20ac</s> 700 \u20ac</td><td><s>1000 \u20ac</s> 800 \u20ac</td>"]) + \
        "<p>*Modular Exam Fee: 100 \u20ac (mandatory)</p><p>Early Fee: before and on 31<sup>st</sup>&nbsp;December 2026</p>"
    got = w2.ESNRExtractor({"id": 202}).fees(page, date(2027, 2, 25), "u")
    assert rows(got.tiers) == [("Full/Associate \u00b7 Early", 600.0, "EUR", "2026-12-31"), ("Non-members \u00b7 Early", 700.0, "EUR", "2026-12-31"),
                               ("Full/Associate \u00b7 Regular", 700.0, "EUR", None), ("Non-members \u00b7 Regular", 800.0, "EUR", None)]


def test_esnr_two_tables_and_vat_on_top():
    cells = ["<td>700 \u20ac</td><td>900 \u20ac</td>", "<td>800 \u20ac</td><td>1000 \u20ac</td>"]
    end = "<p>* Registration rates above do not include VAT (currently 22% in Italy)</p><p>Early Bird Rate: before and on 15th January 2027</p>"
    both = _esnr_table(cells, "Registration Rates Course Only:") + _esnr_table(cells, "Registration Rates Course+ Hands-on") + end
    reader = w2.ESNRExtractor({"id": 202})
    got = rows(reader.fees(both, date(2027, 3, 17), "u").tiers)
    assert len(got) == 8 and got[0] == ("Course Only \u00b7 Full/Associate \u00b7 Early \u00b7 incl. 22% VAT", 854.0, "EUR", "2027-01-15")
    assert got[4][0].startswith("Course and hands-on day")
    assert reader.fees(_esnr_table(cells) + _esnr_table(cells) + end, date(2027, 3, 17), "u") is None          # two tables, no telling which is which


def test_esnr_lists_every_card_but_recordings(site):
    card = '<div class="course-slide" data-event-id="{0}"><h3><a data-action="info" data-event-id="{0}">{1}</a></h3></div>'
    site[w2.ESNRExtractor.LISTING_URL] = card.format(1, "Spine Course") + card.format(2, "AI Workshop-Recordings") + card.format(3, "Lost Course")
    site["https://www.esnr.org/all_events/1"] = "<h1>Spine Course</h1><p>17 Mar 2027 \u2013 20 Mar 2027</p><p>Naples , Italy</p>"
    r = w2.ESNRExtractor({"id": 202})
    r.unread = []
    assert [(e["title"], e["start_date"], e["end_date"]) for e in r.list_events(site[r.LISTING_URL], TODAY)] == [("Spine Course", "2027-03-17", "2027-03-20")]
    assert len(r.unread) == 1 and "Lost Course" in r.unread[0]


def test_asge_last_years_meeting_on_the_page_gives_no_price():
    old = "<p>Location:</p><p>Washington, DC</p><p>Sign Up To Receive Notifications</p><p>September 19, 2026 8:30 AM</p><h3>Registration Fees</h3><table><tr><td></td><td>Member</td></tr><tr><td>MD</td><td>$250</td></tr></table>"
    r, out = w2.ASGEExtractor({"id": 210}), {}
    assert r.read({"title": "Summit", "start_date": "2027-09-10"}, old, "u", out) is None and r.sibling_prices == [250.0]
    assert (out["city"], out["event_format"]) == ("Washington", "in_person")


def test_asge_a_price_for_a_whole_team_is_not_a_ticket():
    page = ("<p>Location:</p><p>Virtual</p><h3>Registration Fees</h3><table><tr><td></td><td>Member</td><td>Non-Member</td></tr>"
            "<tr><td>Physician</td><td>$225</td><td>$325</td></tr><tr><td>Team*</td><td>$500</td><td>$700</td></tr></table>")
    r, out = w2.ASGEExtractor({"id": 210}), {}
    got = r.read({"title": "Masterclass", "start_date": "2027-02-06"}, page, "u", out)
    assert rows(got.tiers) == [("Physician \u00b7 Member", 225.0, "USD", None), ("Physician \u00b7 Non-Member", 325.0, "USD", None)] and out["event_format"] == "online"


def test_isshp_price_lines_with_their_headings_in_the_same_line():
    html = """<p>Two Oceans Aquarium, Dock Rd, Cape Town, South Africa 8002</p><p>ISSHP 2027 is priced as follows:</p><p>AVAILABLE UNTIL JANUARY 31ST. Early Bird: General: $560 AUD</p>
        <p>Early Bird: Residents/Fellows: $350 AUD</p><p>AFTER FEBRUARY 1ST General: $630 AUD</p><p>Residents/Fellows: $390</p><p>Conference Dinner: $90</p>"""
    shell = {"title": "ISSHP", "start_date": "2027-09-15", "city": "Cape Town", "country": "South Africa"}
    out = {}
    got = w2.ISSHPExtractor({"id": 205}).read(shell, html, "u", out)
    assert rows(got.tiers) == [("General \u00b7 Early Bird", 560.0, "AUD", "2027-01-31"), ("Residents/Fellows \u00b7 Early Bird", 350.0, "AUD", "2027-01-31"),
                               ("General \u00b7 Standard", 630.0, "AUD", None), ("Residents/Fellows \u00b7 Standard", 390.0, "AUD", None)]
    assert out["venue_name"] == "Two Oceans Aquarium"


def test_jens_keeps_the_price_with_vat_and_stops_at_the_add_ons(site):
    r = w2.UENPSExtractor({"id": 208})
    site[r.CONGRESS + "registration-info/"] = "<p>21 - 25 September 2027</p>" + "".join(f"<p>{x}</p>" for x in (
        "Category", "Regular Fee (vat Incl.)", "Regular Fee (vat excl.)", "Full Registration", "\u20ac 847,00", "\u20ac 700,00", "Add-ons", "Networking Dinner", "\u20ac 90,00"))
    shell = {"title": "jENS", "start_date": "2027-09-21", "city": "Bilbao", "country": "Spain"}
    assert rows(r.read(shell, "", r.CONGRESS + "welcome/", {}).tiers) == [("Full Registration \u00b7 Regular", 847.0, "EUR", None)]


def test_acoem_webinar_member_and_non_member(site):
    r = w2.ACOEMExtractor({"id": 206})
    site[r.WEBINARS] = ('<p>Upcoming Webinars</p><p><a href="https://c.org/e?id=1"><strong>Basics</strong></a></p><p>Live Webinar Date: Thursday, January 21, 2027<br>'
                        "This is a free webinar for ACOEM members. Non-members can participate for a $25 fee.</p><p>Webinar Recordings</p>")
    got = r.list_events("<p>AOHC 2028</p><p>May 21 - 24, 2028</p><p>Arizona Grand Resort , Phoenix, AZ</p>", TODAY)
    assert [(e["title"], e["start_date"]) for e in got] == [("American Occupational Health Conference (AOHC) 2028", "2028-05-21"), ("Basics", "2027-01-21")]
    assert rows(r.read(got[1], "", r.WEBINARS, {}).tiers) == [("ACOEM member", 0.0, "USD", None), ("Non-member", 25.0, "USD", None)] and got[1]["register"] == "https://c.org/e?id=1"


def test_esnr_venue_tab():
    hall = w2.ESNRExtractor.hall
    assert hall(["ROYAL CONTINENTAL HOTEL", "Via Partenope 38 - 80121 Napoli (Campania) , Italy"]) == {
        "venue_name": "Royal Continental Hotel", "venue_address": "Via Partenope 38 - 80121 Napoli (Campania), Italy"}
    assert hall(["Le Méridien Lav, Split", "Address: Grljevacka 2A, 21312 Podstrana, Croatia"])["venue_address"] == "Grljevacka 2A, 21312 Podstrana, Croatia"
    text = "The meeting takes place in a former hospital, " * 4
    assert hall([text, "Address:", "Sant Pau Recinte Modernista", "Sant Antoni Maria Claret, 167. 08025 Barcelona"])["venue_name"] == "Sant Pau Recinte Modernista"
    assert hall([]) == {} and hall(["To be announced"]) == {}


def test_events_that_do_not_open_are_a_failure_not_an_empty_calendar(monkeypatch):
    """The list names an event whose page stayed on its frame ("Back to ..."): never "no upcoming events"."""
    home = '<h3 class="t"><a data-event-id="7048">European Course in Neuroradiology</a></h3>'
    monkeypatch.setattr(w2.ESNRExtractor, "get", lambda self, u: home if u.endswith("esnr.org/") else "<span>Back to Courses</span>")
    reader = w2.ESNRExtractor({"id": 202})
    assert reader.list_shells_override() == [] and not reader.verified_empty
    assert "no dates read" in reader.events_missed[0]


# ---- main list, first set ---------------------------------------------------------------------------------------------
from extractors import main_list_1 as m1, main_list_2 as m2  # noqa: E402


def test_bash_meetings_share_a_page_and_the_ticket_site_is_not_opened(site):
    r = m1.BASHExtractor({"id": 211})
    html = """<p>Events</p><p>BASH Annual Headache Conference &amp;</p><p>Guidelines Launch</p><p>Date: February 25-26, 2027</p><p>Location: Birmingham</p><p>About it</p>
        <a href="https://eur03.safelinks.protection.outlook.com/?url=https%3A%2F%2Fwww.tickettailor.com%2Fevents%2Fx%2F1&amp;data=2">REGISTRATION LINK</a>
        <p>Meeting: 11th Hull Meeting</p><p>Date: 20-23 January 2027</p><p>Location: Hull, UK</p><p>x</p>"""
    got = r.list_events(html, TODAY)
    assert [(e["title"], e["start_date"], e["city"]) for e in got] == [
        ("BASH Annual Headache Conference & Guidelines Launch (2027)", "2027-02-25", "Birmingham"), ("11th Hull Meeting (2027)", "2027-01-20", "Hull")]
    opened, out = [], {}
    r.get = lambda u: opened.append(u) or ""
    assert r.read(got[0], html, r.LISTING_URL, out) is None and opened == []
    assert out["organiser_url"] == "https://www.tickettailor.com/events/x/1" and got[0]["source_url"] != got[1]["source_url"]


def test_price_with_and_without_vat_in_one_cell():
    assert m1.with_vat("\u00a3589.06 \u00a3490.88 ex VAT") == 589.06
    assert m1.with_vat("\u00a3589.06 \u00a3400.00 ex VAT") is None and m1.with_vat("\u00a390") is None


def test_britspine_table_is_split_between_congress_and_masterclasses(site):
    r = m1.BritSpineExtractor({"id": 213})
    cell = lambda p: f"<td>\u00a3{p * 1.2:.2f} \u00a3{p:.2f} ex VAT</td>"   # noqa: E731
    site[r.ROOT + "/registration"] = '<iframe src="https://x.filesusr.com/html/a.html"></iframe>'
    site["https://x.filesusr.com/html/a.html"] = ("<table><tr><th>Ticket Category</th><th>Early Bird Until 10 March 2027 17:00 UK time</th><th>Standard 11 March \u2013 18 April 2027</th></tr>"
        "<tr><td colspan=3>Full Conference Tickets</td></tr><tr><td>Standard Full Conference Ticket</td>" + cell(100) + cell(200) + "</tr>"
        "<tr><td colspan=3>Day Tickets</td></tr><tr><td>Standard Day Ticket</td><td>\u2014</td>" + cell(50) + "</tr>"
        "<tr><td colspan=3>Masterclasses</td></tr><tr><td>Masterclass (Society Member Ticket)</td>" + cell(10) + cell(20) + "</tr></table>")
    shell = {"title": "BritSpine 2027", "start_date": "2027-04-21"}
    assert rows(r.read(shell, "", r.LISTING_URL, {}).tiers) == [
        ("Standard Full Conference Ticket \u00b7 Early Bird", 120.0, "GBP", "2027-03-10"), ("Standard Full Conference Ticket \u00b7 Standard", 240.0, "GBP", None),
        ("Standard Day Ticket \u00b7 Standard", 60.0, "GBP", None)]
    assert rows(r.read(shell, "", r.ROOT + "/masterclasses", {}).tiers) == [
        ("Masterclass (Society Member) \u00b7 Early Bird", 12.0, "GBP", "2027-03-10"), ("Masterclass (Society Member) \u00b7 Standard", 24.0, "GBP", None)]


def test_scts_places_and_dates():
    hall = m1.SCTSExtractor.hall
    assert hall("Getinge Training Facility Unit 3 Indurent Park, Andressey Way Derby DE21 6YH") == (
        "Getinge Training Facility", "Unit 3 Indurent Park, Andressey Way Derby DE21 6YH", "Derby")
    assert hall("Trinity Hall Cambridge") == ("Trinity Hall", "", "Cambridge")


def test_scts_later_meeting_takes_nothing_from_the_next_ones_page(site):
    r = m1.SCTSExtractor({"id": 216})
    site[r.MEETINGS] = "<p>Registration fees give access to the SCTS Annual Meeting 2027</p><p>Tickets \u00a390</p><p>SCTS Annual Meeting 2028 - Liverpool 12-14 March 2028</p>"
    got = r.list_events("<p>Events</p>", TODAY)
    assert [(e["title"], e["start_date"], e["end_date"]) for e in got] == [("SCTS Annual Meeting 2028", "2028-03-12", "2028-03-14")]
    out = r.extract_detail(None, {**got[0], "page_url": r.MEETINGS, "booking_url": got[0]["source_url"]}, None)
    assert out["city"] == "Liverpool" and "pricing_tiers" not in out and out["_self_check"] == []
    assert r.abstract_page({"start_date": "2028-03-12"}, r.MEETINGS, site[r.MEETINGS]) == "" != r.abstract_page({"start_date": "2027-03-21"}, r.MEETINGS, site[r.MEETINGS])


def test_epa_fees_are_stored_with_the_vat_the_page_names(site):
    r = m1.EPAExtractor({"id": 217})
    site[r.CONGRESS + "registration/"] = ("<p>Please note that all rates below are exclusive of VAT (22%)</p><table><tr><td></td><td>Early registration</td><td>Regular registration</td>"
        "<td>On-site registration</td></tr><tr><td></td><td>Until 27 January 2027</td><td>From 28 January 2027</td><td>From 25 March 2027</td></tr>"
        "<tr><td>EPA Member Country A*</td><td>\u20ac 600</td><td>\u20ac 695</td><td>\u20ac 800</td></tr></table>")
    home = "<p>35th European Congress of Psychiatry will take place on 3-6 April 2027</p>"
    shell = {"title": "35th European Congress of Psychiatry (EPA 2027)", "start_date": "2027-04-03", "city": "Florence", "country": "Italy"}
    assert rows(r.read(shell, home, r.CONGRESS, {}).tiers)[0] == ("EPA Member Country A \u00b7 Early \u00b7 incl. 22% VAT", 732.0, "EUR", "2027-01-27")
    assert r.read({**shell, "start_date": "2028-04-01"}, home, r.CONGRESS, {}) is None                     # the site is still another year's


def test_editions_reader_gives_a_later_meeting_no_abstract_date_of_the_next_one():
    page = "<p>ASCPT 2027 Annual Meeting</p><p>2027 Annual Meeting</p><p>2028: 129th Annual Meeting</p>"
    read = m2.ASCPTExtractor.abstract_page
    assert read({"start_date": "2028-03-15"}, "u", page) == "" and read({"start_date": "2027-03-31"}, "u", page) == page


def test_acp_cell_with_both_rates(site):
    r = m2.ACPExtractor({"id": 220})
    site[r.FEES] = ("<p>Internal Medicine Meeting 2027</p><table><tr><td>ACP Members enjoy extra savings</td><td>Standard Access</td><td>Premium Access</td></tr>"
        "<tr><td>ACP Members</td><td>$899 Early Bird $999 after 1/31</td><td>$1,779 Early Bird $1,879 after 1/31</td></tr></table><p>*Early Bird rates are available through January 31, 2027.</p>")
    shell = r.list_events("<p>Los Angeles, CA - April 15-17, 2027</p>", TODAY)[0]
    assert rows(r.read(shell, "", r.LISTING_URL, {}).tiers) == [
        ("ACP Members \u00b7 Standard Access \u00b7 Early Bird", 899.0, "USD", "2027-01-31"), ("ACP Members \u00b7 Standard Access \u00b7 Regular", 999.0, "USD", None),
        ("ACP Members \u00b7 Premium Access \u00b7 Early Bird", 1779.0, "USD", "2027-01-31"), ("ACP Members \u00b7 Premium Access \u00b7 Regular", 1879.0, "USD", None)]


def test_ipna_one_table_for_three_events(site):
    r = m2.IPNAExtractor({"id": 223})
    cell = lambda c, n, t: f'<div class="dvmd_tm_col_{c} dvmd_tm_row_{n} x" role="cell"><div class="dvmd_tm_cdata">{t}</div></div>'   # noqa: E731
    table = [("", "EARLY (extended until 14 December 2026)", "REGULAR (until 16 February 2027)", "ONSITE (from 17 February 2027)"), ("IPNA MEMBER", "750 USD", "900 USD", "1 100 USD"),
             ("NURSING SYMPOSIUM (Hybrid) (11 March)", "50 USD", "55 USD", "60 USD"), ("IWDN - PARTICIPANT", "800 USD", "850 USD", "900 USD"), ("IWDN - ACCOMPANYING PERSON", "300 USD", "300 USD", "300 USD")]
    site[r.FEES] = "".join(cell(c, n, t) for n, row in enumerate(table) for c, t in enumerate(row))
    read = lambda url: rows(r.read({"title": "x", "start_date": "2027-03-09"}, "", url, {}).tiers)   # noqa: E731
    r.sibling_prices = []
    assert read(r.ROOT) == [("IPNA member \u00b7 Early", 750.0, "USD", "2026-12-14"), ("IPNA member \u00b7 Regular", 900.0, "USD", None), ("IPNA member \u00b7 Onsite", 1100.0, "USD", None)]
    assert [x[:2] for x in read(r.WORKSHOP)] == [("Participant \u00b7 Early", 800.0), ("Participant \u00b7 Regular", 850.0), ("Participant \u00b7 Onsite", 900.0)]
    assert [x[1] for x in read(r.NURSING)] == [50.0, 55.0, 60.0]


def test_self_check_reads_thousands_set_with_a_space():
    assert list(self_check.ticket_amounts(["1 150 USD"])) == [1150.0]


def test_ipna_next_congress_and_its_abstract_dates(site):
    r = m2.IPNAExtractor({"id": 223})
    home = "<p>9 - 13 March 2027, Kyoto, Japan</p>"
    site.update({r.WORKSHOP: "<p>x</p>", r.NURSING: "<p>x</p>",
                 r.NEXT: "<h3>Joint IPNA-ESPN Meeting \u2013 WORLD CONGRESS OF PEDIATRIC NEPHROLOGY</h3><p>When: 10-15 September 2029</p><p>Where: Dublin, Ireland</p>"})
    got = r.list_events(home, date(2026, 12, 29))
    assert [(e["title"], e["start_date"], e["end_date"]) for e in got[1:]] == [("World Congress of Pediatric Nephrology 2029: Joint IPNA-ESPN Meeting", "2029-09-10", "2029-09-15")]
    out = {}
    assert r.read(got[-1], "", r.NEXT, out) is None and (out["city"], out["region"], out["_location_authoritative"]) == ("Dublin", "Ireland", True)
    dates = "<p>6 August 2026</p><p>Final abstract submission deadline (IPNA) \u2013 closed</p><p>17 September 2026</p><p>Acceptance notifications to authors (IPNA)</p>"
    main, workshop = {"conference_name": "IPNA 2027: 21st Congress"}, {"conference_name": "16th International Workshop"}
    assert r.abstract_page(main, r.ROOT + "important-dates/", dates) == "<p>Final abstract submission deadline: 6 August 2026</p>"
    assert r.abstract_page(main, r.ROOT + "abstract-submission-guidelines/", "x") == "" and r.abstract_page(workshop, r.WORKSHOP, "x") == "x"


def test_editions_too_far_ahead_wait():
    rows = [{"title": str(y), "start_date": f"{y}-01-20", "end_date": f"{y}-01-24", "city": "X"} for y in (2026, 2027, 2029, 2031)]
    assert [s["title"] for s in m2.SSHExtractor({"id": 224}).shells(rows, "u", date(2026, 12, 29))] == ["2027", "2029"]


def test_baos_town_without_a_hall_is_final(site):
    import inspect
    assert '_location_authoritative"] = True' in inspect.getsource(m1.BAOSExtractor.read)


# ---- main_list_3 ---------------------------------------------------------------------------------------------------
import extractors.main_list_3 as m3  # noqa: E402


def test_lightmedia_dates_and_places():
    assert m3.days("16 Mar 9:30AM \u2013 17 Mar 4:30PM 2027") == ("2027-03-16", "2027-03-17")
    assert m3.days("05.02.2027 - 06.02.2027") == ("2027-02-05", "2027-02-06")
    assert m3.days("Wednesday 3 & Thursday 4 February 2027") == ("2027-02-03", "2027-02-04")
    assert m3.days("Wednesday 29th & Thursday 30th September 2027") == ("2027-09-29", "2027-09-30")
    assert m3.spot("Leggett Building, University of Surrey, Guildford, GU2 7WG") == ("Leggett Building", "Leggett Building, University of Surrey, Guildford, GU2 7WG", "Guildford")
    assert m3.spot("Cardiff") == ("", "", "Cardiff")


def _row(when, link, title, at):
    return f'<div class="date_row"><div class="col-sm-4">{when}</div><div class="col-sm-4"><a href="{link}">{title}</a></div><div class="col-sm-4">{at}</div></div>'


def test_lightmedia_calendar_and_ticket_table(site):
    r = m3.BASHHExtractor({"id": 226})
    site[r.ROOT + r.CALENDAR.format(2026)] = "<h2>Events in 2026</h2>"
    site[r.ROOT + r.CALENDAR.format(2027)] = ("<h2>Events in 2027</h2>" + _row("27 Feb 2027", "/e/1/x", "National Training Day Feb 27", "Zoom") + _row("1 Mar 2027", "/e/2/x", "March Scientific Meeting", "Online")
                                              + _row("2 Mar 2027", "/e/3/x", "Joint BASHH & CoSRH Conference", "Leeds"))
    r.left_out, r.unread = [], []
    got = r.list_events("", date(2026, 12, 29))
    assert [e["title"] for e in got] == ["National Training Day Feb 2027"] and len(r.left_out) == 2 and not r.unread
    prices = ('<div id="prices"><p>Earlybird booking is available for this event until 1 February 2027.</p><table><tr><th>Ticket</th><th>Earlybird Booking</th><th>Price</th></tr>'
              "<tr><td>BASHH Member</td><td>\u00a350.00</td><td>\u00a375.00</td></tr></table></div>")
    assert rows(r.tickets(prices, "2027-02-27")) == [("BASHH Member \u00b7 Early Bird", 50.0, "GBP", "2027-02-01"), ("BASHH Member", 75.0, "GBP", None)]
    assert r.tickets(prices.replace("\u00a375.00", "TBC"), "2027-02-27") == []                 # half a table is no table
    assert rows(r.tickets('<div id="prices">This event is free for all delegates</div>', "2027-02-27")) == [("All delegates", 0.0, "GBP", None)]
    assert r.ticket("Non-Member Other HCPNon-Member Resident Dr") == "Non-Member Other HCP"


def test_pccs_event_with_two_dates_waits(site):
    r = m3.PCCSExtractor({"id": 229})
    site[r.ROOT + r.CALENDAR.format(2026)] = "<h2>Events in 2026</h2>"
    site[r.ROOT + r.CALENDAR.format(2027)] = "<h2>Events in 2027</h2>" + _row("28 Sep \u2013 29 Sep 2027", "/events/9/x", "Autumn Conference", "") + _row("22 Apr 2027", "/events/8/x", "Wales Conference", "")
    site[r.ROOT + "/events/9/x"] = "<p>28 Sep - 29 Sep 2027</p><p>When | Wednesday 29th & Thursday 30th September 2027 | Where</p>"
    site[r.ROOT + "/events/8/x"] = "<p>22 Apr 2027</p><p>When</p><p>Thursday 22nd April 2027</p>"
    r.left_out, r.unread = [], []
    assert [e["title"] for e in r.list_events("", date(2026, 12, 29))] == ["Wales Conference (2027)"]
    assert any("two dates" in x for x in r.unread)


def test_own_meetings_named_on_the_home_page_only(site):
    for cls, home, title, day in ((m3.BASOExtractor, "<p>2027 BASO Annual Scientific Conference</p><p>Theme: Learning</p><p>4th-5th October 2027 | LONDON</p>", "BASO Annual Scientific Conference 2027", ("2027-10-04", "2027-10-05")),
                                  (m3.BAHNOExtractor, "<p>BAHNO Annual Scientific Meeting 2026</p><p>14 May 2027</p><p>Business Design Centre, Islington, London</p>", "BAHNO Annual Scientific Meeting 2027", ("2027-05-14", "2027-05-14"))):
        r = cls({"id": 225})
        r.left_out, r.unread = [], []
        for y in (2026, 2027):
            site[r.ROOT + r.CALENDAR.format(y)] = f"<h2>{r.HEADING} {y}</h2>"
        site[r.ROOT + "/"] = home
        got = r.list_events("", date(2026, 12, 29))
        assert [(e["title"], (e["start_date"], e["end_date"])) for e in got] == [(title, day)]
        out = {}
        assert r.read(got[0], "", got[0]["booking_url"], out) is None and out["city"] == "London" and out["region"] == "United Kingdom"


def test_uksmo_table(site):
    r = m3.UKSMOExtractor({"id": 236})
    r.unread = []
    html = ('<h2>Events Calendar 2027</h2><table><tr><td>Date</td><td>Event</td></tr><tr><td>22-24 April</td><td>UKSMO (ACP) Conference 2027, Liverpool</td></tr></table>')
    got = r.list_events(html, date(2026, 12, 29))
    assert [(e["title"], e["start_date"], e["end_date"], e["town"]) for e in got] == [("UKSMO (ACP) Conference 2027", "2027-04-22", "2027-04-24", "Liverpool")]


def test_pcds_books_on_a_site_that_is_never_opened(site):
    r = m3.PCDSExtractor({"id": 235})
    r.unread = []
    html = ('<div class="event-block" id="event-1"><h2>Advanced Dermoscopy</h2><p class="detail">10 June 2027<br>London</p><div class="buttons"><a href="https://app.glueup.com/event/x-1/">Book</a></div></div>')
    shell = r.list_events(html, date(2026, 12, 29))[0]
    assert shell["source_url"].endswith("#event-1") and shell["start_date"] == "2027-06-10"
    out = {}
    assert r.read(shell, html, r.LISTING_URL, out) is None and out["city"] == "London" and out["organiser_url"] == "https://app.glueup.com/event/x-1/"


def test_booking_platforms_with_a_human_check_are_never_opened():
    from description_pages import is_forbidden_host
    for host in ("app.glueup.com", "www.tickettailor.com", "buytickets.tickettailor.com"):
        assert is_forbidden_host(f"https://{host}/events/x/1", m3.PCDSExtractor) and is_forbidden_host(f"https://{host}/events/x/1", None)
    assert not is_forbidden_host("https://www.pcds.org.uk/events/all-events", m3.PCDSExtractor)
    import inspect
    import abstract_nightly
    assert "HUMAN_CHECK_HOSTS" in inspect.getsource(abstract_nightly.run_source)


# ---- main_list_4 ---------------------------------------------------------------------------------------------------
import extractors.main_list_4 as m4  # noqa: E402


def test_days_and_halls_said_in_words():
    assert m4.said("Thursday 7 th & Friday 8 th October 2027") == ("2027-10-07", "2027-10-08")
    assert m4.said("Thursday 10th and Friday 11th June 2027") == ("2027-06-10", "2027-06-11")
    assert m4.hall("The Education Centre, Northwick Park Hospital, Watford Road, London, HA1 3UJ")[0] == "The Education Centre, Northwick Park Hospital"
    assert m4.hall("3, Helix, Science Square, Newcastle upon Tyne")[0] == "3 Helix, Science Square"


def test_acamh_ticket_cells():
    r = m4.ACAMHExtractor({"id": 237})
    shell = {"title": "X", "start_date": "2027-02-19", "about": "", "kind": ""}
    page = "<table><tr><td>Ticket Type</td><td>Price</td></tr>{}</table>"
    row = "<tr><td>{}</td><td>{}</td></tr>"
    got = r.read(shell, page.format(row.format("Non Members", "EARLY BIRD \u00a349 (until 11/01/27 then \u00a369)") + row.format("ACAMH Learn/Account", "EARLY BIRD \u00a399 (save) \u00a3129 after 8 January 2027")
                                    + row.format("LMIC Members", "FREE")), "u", {})
    assert rows(got.tiers) == [("Non Members \u00b7 Early Bird", 49.0, "GBP", "2027-01-11"), ("Non Members \u00b7 Standard", 69.0, "GBP", None),
                               ("ACAMH Learn / Account \u00b7 Early Bird", 99.0, "GBP", "2027-01-08"), ("ACAMH Learn / Account \u00b7 Standard", 129.0, "GBP", None), ("LMIC Members", 0.0, "GBP", None)]
    assert r.read(shell, page.format(row.format("Members", "\u00a320") + row.format("Others", "call us")), "u", {}) is None    # half a table is no table


def test_ida_annual_conference_comes_from_the_home_page(site):
    r = m4.IDAExtractor({"id": 247})
    url = "https://dentist.ie/ida-annual-conference-2027/"
    site["https://dentist.ie/"] = f'<a href="{url}">IDA Annual Conference 2027</a>'
    site[url] = ("<h1>IDA Annual Conference 2027 | The Galmont Hotel, Galway | April 22\u201324</h1><p>\u20ac650 Member | \u20ac1,300 Non-member</p><h2>Tickets</h2><p>Prices rise by \u20ac50 after March 1.</p><p>REGISTER NOW</p>"
                 "<h3>Full conference</h3><p>\u20ac425 member \u00b7 \u20ac850 non-member</p><h3>Dental nurse</h3><p>\u20ac180 until March 1</p><h3>Undergraduate dental student</h3><p>Free</p><h2>Social programme</h2><p>\u20ac90</p>")
    r.left_out, r.unread = [], []
    card = ('<div class="entry-body"><div class="entry-title"><a href="https://dentist.ie/events/bls/">Basic Life Support \u2013 16th January 2027</a></div>'
            '<div class="item-meta event-date">16 January 2027</div></div>')
    got = r.list_events(card, date(2026, 12, 29))
    assert [(e["title"], e["start_date"], e["end_date"]) for e in got] == [("Basic Life Support (2027)", "2027-01-16", "2027-01-16"), ("IDA Annual Conference 2027", "2027-04-22", "2027-04-24")] and not r.unread
    out = {}
    fees = r.read(got[1], site[url], url, out)
    assert (out["venue_name"], out["city"]) == ("The Galmont Hotel", "Galway")
    assert rows(fees.tiers) == [("Full conference \u00b7 IDA member \u00b7 until 1 March 2027", 425.0, "EUR", "2027-03-01"), ("Full conference \u00b7 Non-member \u00b7 until 1 March 2027", 850.0, "EUR", "2027-03-01"),
                                ("Dental nurse \u00b7 until 1 March 2027", 180.0, "EUR", "2027-03-01"), ("Undergraduate dental student", 0.0, "EUR", None)]
    site["https://dentist.ie/"] = ""
    assert r.list_events(card, date(2026, 12, 29)) and r.unread                                # a home page that does not open is said, not passed over


def test_bgcs_meeting_over_two_months(site):
    r = m4.BGCSExtractor({"id": 239})
    site["https://www.bgcs.org.uk/event/asm-2027/"] = "<p>30 June - 2 July 2027, Gateshead/Newcastle</p>"
    block = ('<section class="grid-x grid-margin-x event-block"><span class="events-block-day"> 30-2 </span> <span class="events-block-month-year"> June 2027 </span>'
             '<h3>Annual Scientific Meeting 2027</h3> <p>Newcastle</p><a href="https://www.bgcs.org.uk/event/asm-2027/">Find Out More</a></section>')
    r.left_out, r.unread = [], []
    got = r.list_events(block, date(2026, 12, 29))
    assert [(e["title"], e["start_date"], e["end_date"]) for e in got] == [("BGCS Annual Scientific Meeting 2027", "2027-06-30", "2027-07-02")]
    assert ("2027-07-30", "2027-07-30") in r.left_out                                         # what "30 - 2 July" reads as on the home page


def test_bsci_box_days_come_from_the_heading(site):
    r = m4.BSCIExtractor({"id": 242})
    box = ('<div class="item-content {} shadow"><h2>{}</h2><p class="date"><strong>Next event date: March 16, 2027</strong></p><h3>Dates: {}<br /> Venue: {}</h3><p>This 4 day course offers total 24 hours CPD.</p></div>')
    site.update({r.ROOT + m: '<div class="item-content past shadow"></div>' for m in r.MORE})
    r.left_out, r.unread = [], []
    got = r.list_events(box.format("upcoming", "Bradford Cardiac CT Workshop", "13-16 March 2027", "Bradford") + box.format("upcoming", "Level 2 Course", "1-3 May 2027", "Educational Academy, Amsterdam")
                        + box.format("past", "Old Course", "1-3 May 2025", "Leeds"), date(2026, 12, 29))
    assert [(e["title"], e["start_date"], e["end_date"]) for e in got] == [("Bradford Cardiac CT Workshop 2027", "2027-03-13", "2027-03-16")] and len(r.left_out) == 1
    out = {}
    assert r.read(got[0], "", got[0]["booking_url"], out) is None and out["city"] == "Bradford" and out["cpd_points"] == 24 and not out.get("venue_name")


def test_ooc_later_congresses():
    r = m4.OOCExtractor({"id": 248})
    r.left_out, r.unread = [], []
    html = ("<p>110th</p><p>Oxford Ophthalmological Congress</p><p>5th - 7th July 2027</p><ul><li>2027: 05 July 2027 \u2013 7 July 2027</li><li>2028: 17 July 2028 \u2013 19 July 2028</li>"
            "<li>2031: 7 July 2031 \u2013 9 July 2031</li></ul>")
    got = r.list_events(html, date(2026, 12, 29))
    assert [(e["start_date"], e["end_date"]) for e in got] == [("2027-07-05", "2027-07-07"), ("2028-07-17", "2028-07-19")] and r.left_out == [("2031-07-07", "2031-07-09")]


# ---- europe_congresses, europe_societies ------------------------------------------------------------------------------
import fee_rules  # noqa: E402
import extractors.europe_congresses as ec  # noqa: E402
import extractors.europe_societies as es  # noqa: E402


def test_continental_amounts():
    assert [ec.amount(x, "EUR") for x in ("\u20ac 1 080", "EUR 435", "1.000,00 \u20ac", "500 \u20ac (413 \u20ac excl. VAT)", "Free of charge", "on request")] == [1080.0, 435.0, 1000.0, 500.0, 0.0, None]


def test_rate_table_reads_all_or_nothing():
    def table(*cells):
        return "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in cells) + "</table>"
    start = date(2027, 5, 18)
    head = ("Category", "Early (until 28th of February)", "Late (from 1 March)")
    got = ec.rate_table(table(("REGISTRATION FEE",) * 3, head, ("Member*", "\u20ac 1 080", "\u20ac 1.200"), ("Student", "free", "\u20ac 50")), start)
    assert rows(got) == [("Member \u00b7 Early", 1080.0, "EUR", "2027-02-28"), ("Member \u00b7 Late", 1200.0, "EUR", None),
                         ("Student \u00b7 Early", 0.0, "EUR", "2027-02-28"), ("Student \u00b7 Late", 50.0, "EUR", None)]
    assert ec.rate_table(table(head, ("Member", "\u20ac 100", "\u20ac 120"), ("Student", "ask us", "\u20ac 50")), start) == []      # half a table is no table
    assert [t["price_gbp"] for t in ec.rate_table(table(head, ("Member", "\u20ac 100", "\u20ac 120")), start, vat=21)] == [121.0, 145.2]


def test_line_table_needs_a_price_for_each_heading():
    heads = [("Early", True, "2027-03-31"), ("Regular", False, None)]
    assert rows(ec.line_table(["Delegate", "\u20ac 100", "\u20ac 120"], heads, tail="incl. 23% VAT")) == [("Delegate \u00b7 Early \u00b7 incl. 23% VAT", 100.0, "EUR", "2027-03-31"), ("Delegate \u00b7 Regular \u00b7 incl. 23% VAT", 120.0, "EUR", None)]
    assert ec.line_table(["Delegate", "\u20ac 100", "\u20ac 120", "Student", "\u20ac 50"], heads) == []


def test_ticket_names_that_say_nothing_are_completed():
    tiers = ec.renamed([ec.tier(["Younger than 35", "Until 3 March 2027"], 280.0, "EUR"), ec.tier(["Delegate", "Late"], 500.0, "EUR")], {"Younger than 35": "Participant younger than 35"})
    assert [t["tier_label"] for t in tiers] == ["Participant younger than 35 \u00b7 Until 3 March 2027", "Delegate \u00b7 Late"]
    assert all(fee_rules.label_verdict(t["tier_label"])[0] for t in tiers)


def test_eapd_two_posts_for_one_meeting_count_once(site):
    r = es.EAPDExtractor({"id": 251})
    r.left_out, r.unread = [], []
    line = "The 15th EAPD Interim Seminar, April 8-10 2027 , Belgrade, Serbia"
    got = r.list_events(f'<a href="/posts/item/a">{line}</a><a href="/posts/item/b">{line}</a>', date(2026, 12, 29))
    assert [(e["title"], e["start_date"], e["end_date"], e["city"], e["booking_url"]) for e in got] == [("15th EAPD Interim Seminar 2027", "2027-04-08", "2027-04-10", "Belgrade", "https://www.eapd.eu/posts/item/a")]


def test_aepc_list_months_and_other_bodies(site):
    r = es.AEPCExtractor({"id": 250})
    r.left_out, r.unread = [], []
    item = '<div class="event-list__item"><h3>{}</h3><p class="date">{}</p><p class="place">{}</p><p class="venue">{}</p><a href="/events/{}" class="head-link">x</a></div>'
    got = r.list_events(item.format("Joint AEPC/EACVI Echocardiography Course", "Sep 30-1, 2027", "Pisa, Italy", "", "echo") + item.format("Congenital Heart Days", "Mar 4-5, 2027", "Vienna, Austria", "", "chd"), date(2026, 12, 29))
    assert [(e["title"], e["start_date"], e["end_date"], e["city"]) for e in got] == [("Joint AEPC/EACVI Echocardiography Course (2027)", "2027-09-30", "2027-10-01", "Pisa")]
    assert r.left_out == [("2027-03-04", "2027-03-05")]


def test_aepc_later_annual_meetings_with_days_only(site):
    r = es.AEPCExtractor({"id": 250})
    r.left_out, r.unread = [], []
    name = "AEPC {} - {} Annual Meeting of the Association for European Paediatric and Congenital Cardiology"
    site[r.ANNUAL] = "".join(f"<p>{ln}</p>" for ln in (name.format(2027, "60th"), "19-22 May 2027", "Prague, Czech Republic", name.format(2028, "61st"), "17-20 May 2028", "Malaga, Spain", name.format(2029, "62nd"), "May 2029", "Antwerp, Belgium"))
    got = r.later_meetings(date(2026, 12, 30), {"2027-05-19"})
    assert [(e["title"], e["start_date"], e["end_date"], e["city"], e["source_url"]) for e in got] == [
        ("61st Annual Meeting of the Association for European Paediatric and Congenital Cardiology - AEPC 2028", "2028-05-17", "2028-05-20", "Malaga", r.ANNUAL + "#2028")]
    assert r.abstract_page({"booking_url": r.ANNUAL + "#2028"}, r.ANNUAL, "<p>The Call for Bids for the 63rd Annual Meeting of the AEPC - AEPC 2030 is now open.</p>") == ""


def test_calendar_with_a_second_page(site):
    r = m3.BAOMSExtractor({"id": 228})
    r.left_out, r.unread = [], []
    row = '<div class="date_row"><div class="col-sm-4">{}</div><div class="col-sm-4"><a href="/e/{}">{}</a></div><div class="col-sm-4">{}</div></div>'
    year = r.ROOT + r.CALENDAR.format(2027)
    site[year] = "<h1>Events in 2027</h1>" + row.format("17 Jun 2027", 1, "NOE Fractures Webinar", "Online") + '<a href="/education/events_and_courses/date/2027/?page=2">2</a>'
    site[year + "?page=2"] = "<h1>Events in 2027</h1>" + row.format("23 - 25 Jun 2027", 2, "BAOMS Annual Scientific Meeting 2027", "EICC, Edinburgh EH3 8EE") + '<a href="/education/events_and_courses/date/2027/?page=1">1</a>'
    assert [e["title"] for e in r.list_events("", date(2027, 1, 5))] == ["NOE Fractures Webinar (2027)", "BAOMS Annual Scientific Meeting 2027"]


def test_self_check_names_a_list_page_that_was_not_opened():
    url = "https://x.org/events/date/2027/"
    first = '<a href="/events/date/2027/?page=1">1</a><a href="/events/date/2027/?page=2">2</a><a href="/news?page=2">2</a>'
    assert self_check.more_pages({url: first}) == ["a further page of the list was not opened: https://x.org/events/date/2027/?page=2"]
    assert self_check.more_pages({url: first, url + "?page=2": first}) == []


def test_rcpi_frame_without_cards_is_not_an_empty_calendar():
    r = aps.RCPIExtractor({"id": 295})
    r.left_out, r.unread = [], []
    assert r.list_events("<h1>CPD Events Calendar</h1><p>Filter calendar</p>", date(2026, 12, 30)) is None


def test_ehs_study_days_single_price_and_code_required():
    lines = ["Registration fees", "Category", "Early bird", "(Until 1 December 2026 23:59 CEST)", "Regular fee", "(From 2 December 2026)", "Conference, 2 March 2027", "EHS member", "\u20ac 200", "\u20ac 250",
             "Speaker", "\u20ac 0 (Code required)", "Definition of category"]
    assert rows(es.EHSExtractor.study_days(lines, date(2027, 3, 2))) == [("Conference \u00b7 EHS member \u00b7 Early bird", 200.0, "EUR", "2026-12-01"), ("Conference \u00b7 EHS member \u00b7 Regular", 250.0, "EUR", None),
                                                                         ("Conference \u00b7 Speaker (code required)", 0.0, "EUR", None)]


def test_esvs_workshop_prices_and_partner_meetings(site):
    r = es.ESVSExtractor({"id": 266})
    r.left_out, r.unread = [], []
    url = "https://esvs.org/event/enhance-open-2027/"
    site[url] = ("<p>Date</p><p>6 April 2027 - 8 April 2027</p><p>Level</p><p>Open</p><p>Objective: ENHANCE Open is a three day simulation-based training programme for vascular trainees.</p>"
                 "<p>Venue: Copenhagen Academy for Medical Education and Simulation, Ryesgade 53B</p><p>\u20ac1,500 for ESVS members and \u20ac1,750 for non-members</p><p>Tickets</p>")
    html = (f'<a class="esvs-event-card" href="{url}"><div class="esvs-event-card__title">ENHANCE OPEN 2027</div></a><p>8 January 2027</p><p>- 9 January 2027</p><p>Milan</p><p>International Aortic Summit</p>')
    got = r.list_events(html, date(2026, 12, 29))
    assert [(e["title"], e["start_date"], e["end_date"]) for e in got] == [("ENHANCE OPEN 2027", "2027-04-06", "2027-04-08")] and r.left_out == [("2027-01-08", "2027-01-09")]
    out = {}
    fees = r.read(got[0], site[url], url, out)
    assert rows(fees.tiers) == [("ESVS member", 1500.0, "EUR", None), ("Non-member", 1750.0, "EUR", None)]
    assert (out["city"], out["venue_name"], out["description"][:12]) == ("Copenhagen", "Copenhagen Academy for Medical Education and Simulation", "ENHANCE Open")


# ---- international_societies ------------------------------------------------------------------------------------------
import extractors.international_societies as ints  # noqa: E402


def test_neuropathologists_fees_belong_to_the_next_meeting(monkeypatch):
    html = "".join(f"<p>{x}</p>" for x in (
        "2027 103 rd Meeting \u2013 June 10-13, 2027: Hyatt Regency Lake Washington, Renton, WA", "Early-Bird Registration ends March 1, 2027; registration fees will subsequently increase.",
        "Member of AANP: $ 795 .00", "Senior Member of AANP: $7 2 5.00", "Hyatt Regency Lake Washington", "1053 Lake Washington Blvd N", "Renton, WA 98056",
        "Future Meetings - Save the Date!", "2028 (104 th ) Meeting - June 7-11, 2028; Hyatt Regency Lost Pines Resort and Spa, Lost Pines, TX"))
    r = ints.AANPExtractor({"id": 271})
    now, later = r.list_events(html, date(2026, 12, 29))
    assert (now["title"], now["start_date"], now["end_date"], now["city"]) == ("AANP 103rd Annual Meeting (2027)", "2027-06-10", "2027-06-13", "Renton")
    out = {}
    assert rows(r.read(now, html, r.LISTING_URL, out).tiers) == [("Member of AANP \u00b7 Early bird", 795.0, "USD", "2027-03-01"), ("Senior Member of AANP \u00b7 Early bird", 725.0, "USD", "2027-03-01")]
    assert out["venue_address"] == "1053 Lake Washington Blvd N, Renton, WA 98056"
    assert ints.AANPExtractor({"id": 271}).read(later, html, r.LISTING_URL, {}) is None


def test_tropical_medicine_fees_wait_for_the_right_year(monkeypatch):
    r = ints.ASTMHExtractor({"id": 273})
    table = "<table><tr><th>Category</th><th>Early Rate Through September 29</th><th>Standard Rate Beginning September 30</th></tr><tr><td>Regular Member</td><td>$715</td><td>$870</td></tr></table>"
    shell = r.list_events("".join(f"<p>{x}</p>" for x in ("2027 Annual Meeting", "November 7-11, 2027 (Sunday through Thursday)", "Gaylord Rockies", "Denver, Colorado, USA", "x")), date(2026, 12, 29))[0]
    r._opened = {}
    monkeypatch.setattr(r, "get", lambda u: "<h1>ASTMH 2026 Registration Information</h1>" + table)
    assert r.read(shell, "", r.LISTING_URL, {}) is None
    monkeypatch.setattr(r, "get", lambda u: "<h1>ASTMH 2027 Registration Information</h1>" + table)
    got = r.read(shell, "", r.LISTING_URL, {}).tiers
    assert [t["price_gbp"] for t in got] == [715.0, 870.0] and got[0]["early_bird_deadline"] == "2027-09-29" and got[1]["early_bird_deadline"] is None


def test_hand_surgery_course_and_congress(monkeypatch):
    r = ints.IFSSHExtractor({"id": 275})
    monkeypatch.setattr(r, "get", lambda u: "<p>2 nd</p><p>4 - 8 April, 2027</p><p>2027 Mid-term Course</p><p>Venice, Italy</p><p>www.ifsshvenice2027.com</p><p>January 31 - February 3, 2024</p><p>a</p><p>b</p>")
    got = r.list_events("<p>17 th</p><p>October 23 - 27, 2028</p><p>Singapore</p><p>www.ifssh-ifsht2028.org</p><p>2031 (dates TBC)</p><p>x</p>", date(2026, 12, 29))
    assert [(e["title"], e["start_date"], e["end_date"], e["city"], e["country"], e["site"]) for e in got] == [
        ("IFSSH Triennial Congress 2028", "2028-10-23", "2028-10-27", "Singapore", "Singapore", "https://www.ifssh-ifsht2028.org/"),
        ("IFSSH Mid-Term Course in Hand Surgery 2027", "2027-04-04", "2027-04-08", "Venice", "Italy", "https://www.ifsshvenice2027.com/")]


def test_liver_surgeons_world_congresses(monkeypatch):
    r = ints.IHPBAExtractor({"id": 276})
    other = "".join(f"<tr>{''.join(f'<td>{c}</td>' for c in row)}</tr>" for row in (
        ("<b>Dates</b>", "Event", "Location&nbsp;", "Website"), ("19-20 April 2027", "Consensus Conference", "Maryward House, London", '&nbsp;<a href="https://www.phlf.cc/">Welcome</a>'),
        ("3-4 May 2027", "Liver Days", "Congress Hall, Lyon", "")))
    monkeypatch.setattr(r, "get", lambda u: f"<table>{other}</table>")
    got = r.list_events("".join(f"<p>{x}</p>" for x in (
        "18th World Congress - Vancouver, Canada", "5 - 8 April 2028", "19th World Congress - The Netherlands (Location: RAI Amsterdam)", "3 - 6 July 2030", "17th IHPBA World Congress Singapore")), date(2026, 12, 29))
    assert [(e["start_date"], e["venue"], e["city"], e["country"]) for e in got] == [("2028-04-05", "", "Vancouver", "Canada"), ("2030-07-03", "RAI Amsterdam", "Amsterdam", "Netherlands"),
                                                                                        ("2027-04-19", "Maryward House", "London", "United Kingdom")]
    assert got[2]["booking_url"] == "https://www.phlf.cc/"


def test_pages_whose_words_are_not_read_still_lead_to_the_abstracts_page():
    front = '<p>Abstracts close 1 February 2027</p><a href="/ehs2027/abstracts/">Abstracts</a><a href="/x">Hotel</a>'
    ev = {"conference_name": "EHS 2027 Annual International Congress", "start_date": "2027-06-02"}
    assert es.EHSExtractor.abstract_page(ev, "https://europeanherniasociety.eu/ehs2027/", front) == '<a href="/ehs2027/abstracts/">Abstracts</a>'
    page = "<p>Abstract submission deadline (edits close midnight CET) (see point 16)</p><p>31 October 2026</p><p>Deadline for authors to register</p><p>1 March 2027</p>"
    got = es.EAPCExtractor.abstract_page({"start_date": "2027-05-05"}, "https://eapcnet.eu/congress/2027/abstract-submission-2027/", page)
    assert "Abstract submission deadline: 31 October 2026" in got and "1 March 2027" not in got


# ---- approved_societies ----------------------------------------------------------------------------------------------
import extractors.approved_societies as aps  # noqa: E402


def lines_html(*lines):
    return "".join(f"<p>{ln}</p>" for ln in lines)


def test_fee_columns_printed_cell_by_cell():
    got = aps.heads(["EARLY RATE", "UNTIL 10 March 2027", "REGULAR RATE", "FROM 11 March 2027", "ONSITE RATE", "FROM 24 May 2027"], date(2027, 5, 30), 3)
    assert [h[1:] for h in got] == [(True, "2027-03-10"), (False, None), (False, None)] and got[0][0] == "Early"


def test_cardiothoracic_anaesthetists_fee_lines():
    r, start = aps.ACTACCExtractor({"id": 300}), date(2027, 4, 10)
    assert rows(r.prices(["Fee", "£450 to 19 March 2027", "£500 from 20 March 2027", "Lunch and refreshments included."], start)) == [
        ("Course fee \u00b7 Early", 450.0, "GBP", "2027-03-19"), ("Course fee \u00b7 Later", 500.0, "GBP", None)]
    assert rows(r.prices(["Course fee", "£400 Doctors (Drawn from NHSE Study Leave Funding)", "£300 Nurses", "Mention that you are a member"], start)) == [
        ("Doctors", 400.0, "GBP", None), ("Nurses", 300.0, "GBP", None)]
    assert rows(r.prices(["Fees", "Consultant - £150", "Anaesthetist in Training & SAS - £100", "x"], start))[1] == ("Anaesthetist in Training & SAS", 100.0, "GBP", None)
    assert [t[:2] for t in rows(r.prices(["Prices", "Standard", "£390", "£290 (for resident doctors and physiologists)", "ACTACC Discounted", "£351", "x"], start))] == [
        ("Standard \u00b7 Consultants and others", 390.0), ("Standard \u00b7 Resident doctors and physiologists", 290.0), ("ACTACC member \u00b7 Consultants and others", 351.0)]
    assert rows(r.prices(["£100 discount for ACTACC Members and Residents (standard price £600 for Consultants)", "Key Features"], start)) == [("Consultants \u00b7 Standard price", 600.0, "GBP", None)]
    assert r.prices(["Course Details", "A hands-on course."], start) == []


def test_primary_care_respiratory_prices_are_the_first_of_each_row(monkeypatch):
    r = aps.PCRSExtractor({"id": 294})
    page = lines_html("Scientific Meeting Registration", "Meeting Registration", "Dinner", "Registrants", "\u20ac 270 / £ 230", "\u20ac 59 / £ 50", "Commercial**", "\u20ac 550 / £ 475", "\u20ac 59 / £ 50",
                      "Research School Registration***", "Registrants", "\u20ac 145 / £ 125", "All prices are inclusive of the standard UK VAT at 20%")
    monkeypatch.setattr(r, "get", lambda u: page if "rates" in u else lines_html("Lady Margaret Hall, Norham Gardens, Oxford, OX2 6QA"))
    out = {}
    got = r.read({"title": "9th IPCRG Scientific Meeting", "start_date": "2027-04-19", "main": False}, "", "https://x", out)
    assert rows(got.tiers) == [("Registrants \u00b7 Meeting registration \u00b7 incl. 20% VAT", 230.0, "GBP", None)]
    assert (out["venue_name"], out["city"]) == ("Lady Margaret Hall", "Oxford")


def test_irish_physicians_points_wait_until_they_are_granted():
    r = aps.RCPIExtractor({"id": 295})
    assert r.told("Thu 11 Feb 2027 To: Fri 12 Feb 2027 CPD: 12 Time: 09:00 Location: Number Six Kildare Street and Online") == {
        "Date": "Thu 11 Feb 2027", "To": "Fri 12 Feb 2027", "CPD": "12", "Time": "09:00", "Location": "Number Six Kildare Street and Online"}
    shell = {"title": "Masterclass", "at": "Online", "points": "2"}
    waiting, granted = {}, {}
    r.read(shell, lines_html("Applying for 2 CPD Points"), "https://x", waiting)
    r.read(shell, lines_html("Masterclass"), "https://x", granted)
    assert "cpd_points" not in waiting and granted["cpd_points"] == 2


def test_anaesthesia_festival_early_price_ends_the_day_before():
    got = aps.BritishPainExtractor.festival(lines_html("All rates below are inclusive of VAT", "Registration Type", "Early Bird", "From 10th March 2027", "In-person One Day Registration", "£248", "£275",
                                                       "REGISTER NOW"), date(2027, 8, 18))
    assert rows(got) == [("In-person One Day Registration \u00b7 Early bird \u00b7 incl. VAT", 248.0, "GBP", "2027-03-09"), ("In-person One Day Registration \u00b7 Standard \u00b7 incl. VAT", 275.0, "GBP", None)]


def test_radiology_courses_run_twice_a_year(monkeypatch):
    r = aps.ACRRadiologyExtractor({"id": 290})
    page = lines_html("Date :", "Feb. 5–6, 2027", "Credits :", "x", "Format :", "Virtual", "Additional Dates", "Date", "Oct. 22–23, 2027", "Time", "9am–5pm", "Register", "Fees", "Category", "2026",
                      "2027/2028", "Nonmember", "$900", "$975", "Military Discount", "x", "x", "x", "x")
    monkeypatch.setattr(r, "get", lambda u: page)
    got = r.list_events(f'<a href="{r.ROOT}/Breast">Learn more</a>', date(2026, 12, 30))
    assert [(e["title"], e["start_date"], e["end_date"], e["at"]) for e in got] == [("AIRP Breast Imaging Categorical Course", "2027-02-05", "2027-02-06", "Virtual"),
                                                                                        ("AIRP Breast Imaging Categorical Course", "2027-10-22", "2027-10-23", "")]
    assert rows(r.read(got[0], page, r.ROOT, {}).tiers) == [("Nonmember \u00b7 Course fee", 975.0, "USD", None)] and r.sibling_prices == [900.0]


def test_trainees_conference_comes_from_their_own_site():
    import extractors.main_list_3 as ml3
    r = ml3.BASOExtractor({"id": 225})
    assert not r.keep("ASiT Annual Conference 2027", "Brighton") and r.keep("BASO Annual Scientific Conference", "London")


def test_a_new_event_without_a_description_is_read_again_in_the_nightly_run(monkeypatch):
    from datetime import date
    from types import SimpleNamespace
    import freshness
    import scraper
    monkeypatch.setattr(scraper, "_db", lambda name: (lambda *a, **k: {}))
    monkeypatch.setattr(scraper, "_mismatch_ids", lambda sid: set())
    base = {"start_date": "2027-09-01", "last_detail_at": "2026-12-30T20:00:00+00:00", "archived": False}
    rows = [{**base, "id": 1, "description": None, "created_at": "2026-12-30T20:00:00+00:00"},
            {**base, "id": 2, "description": "Written.", "created_at": "2026-12-30T20:00:00+00:00"},
            {**base, "id": 3, "description": "", "created_at": "2026-11-01T20:00:00+00:00"},
            {**base, "id": 4, "description": None, "created_at": "2026-12-30T20:00:00+00:00"}]
    monkeypatch.setattr(scraper, "_source_rows", lambda sid, **k: [dict(r) for r in rows])

    def wanted(sid):
        run = scraper._ContractRun({"id": sid, "base_url": "https://x.org/"}, SimpleNamespace(), today=date(2026, 12, 31))
        run.build_plan()
        return sorted(i for i, why in run.reasons.items() if why == freshness.NO_DESCRIPTION)
    monkeypatch.setenv("DESCRIPTION_AT_SCRAPE", "1")
    assert wanted(187) == [1, 4] and wanted(3) == []          # other sources: as before
    monkeypatch.delenv("DESCRIPTION_AT_SCRAPE")
    assert wanted(187) == []                                  # a run that writes no descriptions gains nothing by it


# ---- 30 December 2026: a full price table behind "Register here", on no map (BOMSS) --------------------------------------------
def test_a_ticket_table_with_group_rows_across_it():
    from extractors.society_reader import banded_grid
    row = lambda *c: "<tr>" + "".join(f"<td><p>{x}</p></td>" for x in c) + "</tr>"
    t = (row("Registration Type", "Early Bird Price", "Late Price") + "<tr><td colspan='3'><b>Member</b></td></tr>" + row("Consultant - Full Conference", "£310.00", "£365.00")
         + "<tr><td colspan='3'>Non-Member</td></tr>" + row("Student – Day Attendance  *Free membership offer", "£110.00", "£170.00"))
    got = [(x["tier_label"], x["price_gbp"], x["is_early_bird"]) for x in banded_grid(t, date(2027, 6, 28), "GBP")]
    assert got == [("Member · Consultant · Full Conference · Early Bird", 310.0, True), ("Member · Consultant · Full Conference · Late", 365.0, False),
                   ("Non-Member · Student · Day Attendance · Early Bird", 110.0, True), ("Non-Member · Student · Day Attendance · Late", 170.0, False)]
    assert banded_grid(t.replace("£170.00", "on request"), date(2027, 6, 28), "GBP") == []           # all of it, or nothing


def test_a_registration_link_nobody_opened_is_named():
    from extractors import self_check
    own = ("<nav><a href='/book'>Book a room</a></nav><main><a href='https://x.eventsair.com/m27/Register'>REGISTER HERE</a>"
           "<a href='/membership/register'>Become a member</a><a href='/sponsor-rates'>Sponsor rates</a></main>")
    got = self_check.unopened_fees(own, "https://a.org/asm-2027/", [])
    assert len(got) == 1 and "https://x.eventsair.com/m27/Register" in got[0]
    assert not self_check.unopened_fees(own, "https://a.org/asm-2027/", ["https://x.eventsair.com/m27/Register/"])
    assert not self_check.unopened_fees(own, "https://a.org/asm-2027/", [], __import__("re").compile("eventsair"))


def test_an_unread_link_is_flagged_only_when_it_shows_prices_for_this_event(monkeypatch):
    from extractors import event_site
    r = SocietyReader.__new__(SocietyReader)
    r.page = r.browser = None
    monkeypatch.setattr("robots_gate.slow", lambda u: False)
    said = ["no price saved, and a registration link was not opened: REGISTER (https://a.org/fees)"]
    seen = []

    def page(text):
        monkeypatch.setattr(event_site, "get", lambda u, b=None: seen.append(u) or f"<main>{text}</main>")
    page("<h1>ASM, 28 June 2027</h1><p>Consultant £310.00</p><p>Gala dinner £65</p>")
    assert r.behind(said, "2027-06-28") == [("check:prices", "no price saved, and 1 amount(s) stand on a page that was not read (310): https://a.org/fees")]
    assert r.behind(said, "2028-06-28") == []                                       # the fees of another year
    r.sibling_prices = [310.0]
    assert r.behind(said, "2027-06-28") == []                                       # another event's price
    r.sibling_prices = []
    page("<h1>Study day, 12 April 2027</h1><p>Member £135</p>")                       # the price page of another meeting of that year
    assert r.behind(said, "2027-06-28") == []
    page("<h1>ASM June 2027</h1><p>Registration opens soon</p>")
    assert r.behind(said, "2027-06-28") == []
    seen.clear()
    assert r.behind(["no price saved: Book Online (https://app.glueup.com/event/x)"], "2027-06-28") == [] and not seen      # never opened
    page("<title>Just a moment...</title>")
    assert r.behind(said, "2027-06-28") == r.behind(said, "2027-06-28") == [] and len(seen) == 1                            # a browser check: once a run


# ---- tickets sold on another organiser's page --------------------------------------------------------------------------

def test_a_price_table_under_its_group_name_and_a_list_of_two_columns():
    from datetime import date
    from extractors.society_reader import banded_grid, price_list
    head = "<tr><td>Registration Type</td><td>Early Registration (until 7 May 2027)</td><td>Late Registration</td></tr>"
    got = banded_grid(f"<tr><td>NON-MEMBER RATES</td><td></td><td></td></tr>{head}<tr><td>Student*</td><td>\u00a3220</td><td>\u00a3275</td></tr>", date(2027, 6, 30), "GBP")
    assert [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in got] == [
        ("Non-member \u00b7 Student \u00b7 Early", 220.0, "2027-05-07"), ("Non-member \u00b7 Student \u00b7 Late", 275.0, None)]
    rows = "<tr><td>Fees</td><td></td></tr><tr><td>BMUS Member-Both Days</td><td>\u00a3324</td></tr>"
    assert [(t["tier_label"], t["price_gbp"]) for t in price_list(rows, "GBP")] == [("BMUS Member \u00b7 Both Days", 324.0)]
    assert price_list(rows + "<tr><td>Non-Member</td><td>to be announced</td></tr>", "GBP") == []


def test_another_organisers_price_counts_only_for_the_events_own_days():
    from extractors import sellers
    course = "<p>\u00a33,700 or 4 monthly payments of \u00a3930</p><p>Advanced Cadaver Course, 8th-10th July 2027</p>"
    url = "https://www.amardipkalsi.co.uk/cadavercourse"
    got, silent = sellers.ask(lambda *_: course, ["https://example.org/", url], "2027-07-08", "Cadaver Course")
    assert [(t["tier_label"], t["price_gbp"]) for t in got.tiers] == [("Course fee", 3700.0)] and got.url == url and not silent
    assert sellers.ask(lambda *_: course, [url], "2027-03-08", "Cadaver Course") == (None, url)      # other days: no price, and the check names the page
    passes = "<p>12th May 2027</p><p>Delegate Pass</p><p>Available to all delegates</p><p>\u00a3315+VAT</p>"
    got, _ = sellers.ask(lambda *_: passes, ["https://nationalmedicolegalconference.com/"], "2027-05-12", "National Medico-Legal Conference")
    assert [(t["tier_label"], t["price_gbp"]) for t in got.tiers] == [("Delegate Pass \u00b7 incl. 20% VAT", 378.0)]


def test_the_interim_seminar_is_priced_from_its_own_site():
    from extractors.europe_societies import EAPDExtractor
    site = "https://eapdinterim2027.com/"
    pages = {site: "<p>8 - 10 APRIL 2027</p><p>Hyatt Regency Hotel, Belgrade, Serbia</p><p>Early Bird Registration Deadline</p><p>15/1/2027</p>",
             site + "register/": "<table><tr><th>Category</th><th>Early Registration<br>from 17/7/2026 to<br>03/01/2027</th><th>Regular Registration<br>from 04/01/2027 to 02/04/2027</th></tr>"
                                 "<tr><td>Non-Members</td><td>280\u20ac</td><td>330\u20ac</td></tr><tr><td>Student EAPD Members*/Local Students*</td><td>120\u20ac</td><td>170\u20ac</td></tr></table>"}
    r, out = EAPDExtractor({"id": 251, "url": ""}), {}
    r.get = pages.__getitem__
    shell = {"title": "15th EAPD Interim Seminar 2027", "start_date": "2027-04-08", "city": "Belgrade", "country": "Serbia"}
    got = r.other(shell, f'<a href="{site}seminar-programme/"><img></a>', "https://www.eapd.eu/x", out)
    assert [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in got.tiers] == [
        ("Non-Members \u00b7 Early", 280.0, "2027-01-15"), ("Non-Members \u00b7 Regular", 330.0, None),
        ("Student EAPD Members/Local Students \u00b7 Early", 120.0, "2027-01-15"), ("Student EAPD Members/Local Students \u00b7 Regular", 170.0, None)]
    assert out["venue_name"] == "Hyatt Regency Hotel" and out["organiser_url"] == site + "register/"
    assert r.other(shell, "<p>no link yet</p>", "https://www.eapd.eu/x", {}) is None


def test_a_study_day_is_found_in_its_organisers_list_by_day_and_name():
    from extractors import sellers
    pages = {"https://www.royalmarsden.nhs.uk/studydays": '<li> <h2><a href="/palliative">Palliative Care Update for Adults</a></h2> <p><b>Start:</b> 09:00, 11 November 2027</p> <p><b>Price:</b> \u00a30.00</p></li>',
             "https://www.royalmarsden.nhs.uk/palliative": "<p>Start: 09:00, 11 November 2027</p><p>Price: \u00a30.00</p>"}
    ask = lambda: sellers.ask(lambda u, *_: pages[u], ["https://www.royalmarsden.nhs.uk/studydays"], "2027-11-11", "Adult Palliative Care Update")
    assert ask() == (None, "")                                     # "\u00a30.00" is a price not set yet, not a free day
    pages["https://www.royalmarsden.nhs.uk/palliative"] = "<p>Start: 09:00, 11 November 2027</p><p>Price: \u00a3150.00</p>"
    assert ask()[0].tiers[0]["price_gbp"] == 150.0


def test_the_abstract_step_is_led_to_the_page_that_gives_the_date():
    from datetime import date
    from extractors import abstract_step
    from extractors.europe_congresses import ECCNExtractor
    from extractors.main_list_4 import BAPSExtractor
    from extractors.world_societies_2 import ASSHExtractor

    def read(reader, event, pages):
        event = {"source_url": next(iter(pages)), "end_date": event["start_date"], **event}
        fetch = lambda u: (u, reader.abstract_page(event, u, pages[u])) if u in pages else None
        own = event["source_url"]
        got, _ = abstract_step.find_and_read(event, reader.abstract_page(event, own, pages[own]), own, fetch, today=date(2026, 12, 30))
        return got.deadline and got.deadline.isoformat()
    # the congress page has no date; the home page gives it without its year
    home = '<p>Glasgow, 7th July 2027 - 9th July 2027</p><h2>73rd BAPS Congress, Glasgow</h2><p>7th-9th July 2027</p><p>Abstract submission is OPEN and closes at 9am {}, 8th February.</p>'
    congress = {"conference_name": "BAPS 73rd Congress 2027", "start_date": "2027-07-07"}
    own = {"https://www.baps.org.uk/events/73rd-congress-glasgow/": '<a href="https://www.baps.org.uk/"><img></a><p>7th July 2027</p>'}
    assert read(BAPSExtractor, congress, {**own, "https://www.baps.org.uk/": home.format("Monday")}) == "2027-02-08"
    assert read(BAPSExtractor, congress, {**own, "https://www.baps.org.uk/": home.format("Friday")}) is None        # the weekday fits neither year
    # the day stands above its meaning
    dates = "<p>1 Oct 2026</p><p>Congress Registration OPEN</p><p>1 Feb 2027</p><p>Abstract - Call for Abstracts - OPEN</p><p>1 Apr 2027</p><p>Abstract - Call for Abstracts - CLOSE</p><p>19 July 2027</p><p>Early Bird Registration DEADLINE</p>"
    assert read(ECCNExtractor, {"conference_name": "European Congress of Clinical Neurophysiology (ECCN) 2027", "start_date": "2027-10-19"}, {"https://eccn.ifcn.info/": dates}) == "2027-04-01"
    # a table of closing days by kind of proposal
    table = "<h1>82nd ASSH Annual Meeting 2027</h1><p>Information on Video Theater Session Proposals</p><p>Tuesday, January 19th, 2027</p><p>Information on Scientific Paper and Scientific ePoster Abstracts</p><p>Tuesday, January 26th, 2027</p>"
    assert "deadline: Tuesday, January 26th, 2027" in ASSHExtractor.abstract_page({"conference_name": "82nd Annual Meeting of the ASSH", "start_date": "2027-10-07"}, "https://www.assh.org/x", table)


def test_the_late_breaking_deadline_is_not_the_main_one():
    from extractors.european_societies import EFICExtractor
    page = "<title>#EFIC2027 Abstract Submission: Deadline 30 September 2026 | EFIC</title><p>LATE-BREAKING ABSTRACT SUBMISSION IS NOW OPEN!</p><p>ABSTRACT SUBMISSION DEADLINE: 20 January 2027</p>"
    got = EFICExtractor.abstract_page({"conference_name": "EFIC Congress 2027"}, "https://europeanpainfederation.eu/efic2027/efic2027-abstract-submission/", page)
    assert "<p>Abstract submission deadline: 30 September 2026</p><p>Late-breaking abstract submission deadline: 20 January 2027</p>" in got


def test_two_pain_meetings_on_one_page_keep_their_own_prices(monkeypatch):
    page = ("<p>17-22 Jan 2027 - Winter Symposium, Tignes</p><p>Late Registration Fee (from 01.11.26): £500.00 GBP)</p>"
            "<p>14-15 May 2027 - 4th London Conference, London, UK</p><p>Early Bird Registration Fee (until 01.02.27): £670.00 (GBP)</p>"
            "<p>Registration Fee (from 01.02.27): £750.00 (GBP)</p><p>27-28 May 2027 - Aberdeen Workshop, Aberdeen</p><p>To register, CLICK HERE</p>")
    r = EFICExtractor({"id": 179})
    monkeypatch.setattr(r, "get", lambda u, **k: page)
    at = "https://www.painandneuromodulationlondon.com/"
    got = r.organiser_fees({"website": at, "start_date": "2027-05-14"})
    assert [(t["price_gbp"], t.get("early_bird_deadline")) for t in got.tiers] == [(670.0, "2027-02-01"), (750.0, None)]
    assert r.organiser_fees({"website": at, "start_date": "2027-05-27"}) is None                    # Aberdeen prints none
    assert r.organiser_fees({"website": "https://other.org/", "start_date": "2027-05-14"}) is None


def test_a_full_course_keeps_its_price_and_its_booking_site_is_opened_once(monkeypatch):
    from extractors.main_list_3 import BCCAExtractor
    r, seen = BCCAExtractor({"id": 230}), []
    monkeypatch.setattr(r, "get", lambda u, **k: seen.append(u) or "<p>£575.00 Places remaining: 0</p>")
    shell = {"title": "Echo course 2027", "at": "Freeman Hospital", "town": "Newcastle", "about": "",
             "book": "https://skillsacademy.newcastle-hospitals.nhs.uk/course/echo-2027/"}
    out = {}
    got = r.read(shell, "", r.LISTING_URL, out)
    assert [t["price_gbp"] for t in got.tiers] == [575.0] and out["is_sold_out"] is True
    assert r.read(shell, "", r.LISTING_URL, {}) is None and len(seen) == 1


# ---- uk_list_2 and uk_list_3: the second UK and Ireland round --------------------------------------------------------
import extractors.uk_list_2 as k2  # noqa: E402
import extractors.uk_list_3 as k3  # noqa: E402


def _prices(tiers):
    return [(t["tier_label"], t["price_gbp"], t.get("early_bird_deadline")) for t in tiers]


def test_the_age_anaesthesia_leaflet_is_read_whole_or_not_at_all():
    text = ("REGISTRATION TYPE 1 DAY 2 DAYS Consultant/Specialist Doctor (AAA Member) Early Bird Rate - \u00a3220 Standard Rate \u00a3265 Early Bird Rate - \u00a3265 "
            "Standard Rate -\u00a3310 Early Bird ends: 29th January at 23:59 2027 Registration Fees")
    got = _prices(k2.AgeAnaesthesiaExtractor.leaflet(text, "2027-04-01"))
    assert [(p, d) for _l, p, d in got] == [(220.0, "2027-01-29"), (265.0, None), (265.0, "2027-01-29"), (310.0, None)]
    assert got[2][0] == "Consultant/Specialist Doctor \u00b7 AAA Member \u00b7 2 days \u00b7 Early Bird"
    assert k2.AgeAnaesthesiaExtractor.leaflet(text, "2028-04-01") == []                             # last year's leaflet
    assert k2.AgeAnaesthesiaExtractor.leaflet(text + " Dinner \u00a345", "2027-04-01") == []           # an amount it can't place


def test_the_birmingham_course_has_a_price_for_each_day_and_for_both():
    lines = ["Reserve Now 14-15 January 2027 | Birmingham", "Course fees and combined discounted rates"]
    for box, a, b in (("Afferent Course", 230, 160), ("Efferent Course", 230, 160), ("Combined Discounted Rate", 420, 280)):
        lines += [box, f"Consultants and non-consultant grade doctors \u00a3{a}", f"Other healthcare professionals (nursing/orthoptists etc) \u00a3{b}", f"Trainees \u00a3{b}"]
    shell = {"start_date": "2027-01-14", "book": "https://www.birminghamneuro-ophthalmology.com/"}
    got = _prices(k3.UKNOSExtractor.birmingham(lines, shell).tiers)
    assert len(got) == 9 and got[0][:2] == ("Consultants and non-consultant grade doctors \u00b7 Afferent Course (day 1)", 230.0)
    assert got[-1][:2] == ("Trainees \u00b7 Both days", 280.0)
    assert k3.UKNOSExtractor.birmingham(lines, dict(shell, start_date="2028-01-13")) is None
    assert k3.UKNOSExtractor.birmingham(lines[:-1], shell) is None                                  # one missing: none


def test_the_trainees_list_gives_only_uk_meetings_no_other_source_has(monkeypatch):
    own = "<p>6th Annual SRT Conference SAVE THE DATE 20-21 May 2027</p>"
    def row(name, when, about, at):
        return f'<h2>{name}</h2><p>{when}</p><p>{about}</p><a href="{at}">More info</a>'
    others = (row("VITALS 2027 (Save the Date)", "11 March 2027", "A residential meeting", "https://www.bsir.org/v")
              + row("BIR/BSHNI Head and Neck Refresher Course 2027", "12 February 2027", "One-day course", "https://www.mybir.org.uk/e?a=1&amp;id=2")
              + row("King's PET-CT Imaging Course 2027", "26 April 2027", "running live and online over three days.", "https://www.bnms.org.uk/events/")
              + row("BSTI Annual Scientific Meeting 2027", "\u200b", "dates not yet announced", "https://www.bsti.org.uk/")
              + row("Renal Study Day", "26 November 2026", "past", "https://www.bnms.org.uk/events/"))
    r = k3.SRTExtractor({"id": 325})
    monkeypatch.setattr(r, "get", lambda u, **k: others)
    got = {s["title"]: s for s in r.list_events(own, date(2026, 12, 31))}
    assert "VITALS 2027 (Save the Date)" not in got and not any("BSTI" in t or "Renal" in t for t in got)
    course, out = got["BIR/BSHNI Head and Neck Refresher Course 2027"], {}
    assert course["start_date"] == "2027-02-12" and course["book"] == "https://www.mybir.org.uk/e?a=1&id=2"
    r.read(course, others, r.OTHERS, out)
    assert out["organiser_name"] == "British Institute of Radiology" and "event_format" not in out and "city" not in out
    kings = {}
    r.read(got["King's PET-CT Imaging Course 2027"], others, r.OTHERS, kings)
    assert got["King's PET-CT Imaging Course 2027"]["end_date"] == "2027-04-28" and kings["event_format"] == "online" and kings["organiser_name"] == "King's College London"


# ---- uk_list_4: nine societies whose rules restrict copying; europe_list_1 to 3: the third round ------------------------
import extractors.europe_list_1 as e1  # noqa: E402
import extractors.europe_list_2 as e2  # noqa: E402
import extractors.europe_list_3 as e3  # noqa: E402
import extractors.uk_list_4 as k4  # noqa: E402


def _html(lines):
    return "".join(f"<p>{ln}</p>" for ln in lines)


def test_the_sanger_fees_are_three_columns_and_the_bed_is_an_extra():
    lines = ["In-person registration fees:", "Early-bird", "(until 28 June)", "Standard", "(until 26 July)", "Late", "(27 July-23 August)", "Student", "\u00a3269", "\u00a3359", "\u00a3429",
             "Commercial/for-profit organisation", "\u00a3609", "\u00a3609", "\u00a3609", "Onsite accommodation*", "\u00a3240", "\u00a3240", "\u00a3240", "Virtual Registration", "Fee",
             "Delegates from LMICs*", "Free", "Student/trainee", "\u00a355", "Virtual registration fee includes:"]
    got = _prices(k4.BSGMExtractor.sanger(lines, "2027-09-20"))
    assert got[:4] == [("In person \u00b7 Student \u00b7 Early-bird", 269.0, "2027-06-28"), ("In person \u00b7 Student \u00b7 Standard", 359.0, None),
                       ("In person \u00b7 Student \u00b7 Late", 429.0, None), ("In person \u00b7 Commercial/for-profit organisation", 609.0, None)]
    assert [p for _l, p, _d in got[4:]] == [0.0, 55.0]
    assert k4.BSGMExtractor.sanger(lines[:9] + lines[10:], "2027-09-20") == []                        # a price is missing: none


def test_rhinology_prices_need_all_five_tickets_in_all_three_periods():
    who = ["Full Registration", "ERS Members", "Junior ERS Members", "Middle Income Countries", "Junior Middle Income Countries"]
    rows = lambda *costs: [x for pair in zip(who, costs) for x in pair]                            # noqa: E731
    lines = ["Early Bird", "28 Feb 2027", "Early Bird Registration Deadline", *rows("945 \u20ac", "745 \u20ac", "495 \u20ac", "590 \u20ac", "440 \u20ac"),
             "Standard", "01 March 2027 \u2013 30 April 2027", *rows("1.080 \u20ac", "860 \u20ac", "590 \u20ac", "660 \u20ac", "500 \u20ac"),
             "Late / Onsite", "01 May 2027 \u2013 Congress", *rows("1.150 \u20ac", "910 \u20ac", "620 \u20ac", "730 \u20ac", "600 \u20ac"),
             "Faculty Registration", "645 \u20ac", "Registration fees include VAT"]
    got = _prices(e2.ERSRhinologyExtractor.fees(lines, date(2027, 6, 20)))
    assert len(got) == 15 and got[0] == ("Full Registration \u00b7 Early Bird", 945.0, "2027-02-28") and got[5][1] == 1080.0 and 645.0 not in [p for _l, p, _d in got]
    assert e2.ERSRhinologyExtractor.fees([ln for ln in lines if ln != "860 \u20ac"], date(2027, 6, 20)) == []
    assert e2.ERSRhinologyExtractor.fees(lines, date(2029, 6, 20)) == []                              # another edition


def test_paediatric_anaesthesia_news_gives_its_symposium_and_the_uk_study_day(monkeypatch):
    news = ("<p>We are pleased to announce the 3rd European Paediatric Airway Symposium (EPAS), which will take place on 11\u201312 June 2027 in Genoa, Italy, at the Gaslini Academy.</p>"
            '<a href="/airway/">Save the Date: 3rd European Paediatric Airway Symposium \u2013 Genoa 2027</a>'
            "<p>Please allow us to share details of the Neuro-Oncology for Children and Young People Study Day, taking place on Thursday, 11 February 2027, at The Royal Marsden Education and Conference Centre in Chelsea, London.</p>"
            '<a href="/study/">Neuro-Oncology for Children and Young People Study Day 2027</a>')
    r = e2.ESPAExtractor({"id": 359})
    own, uk = r.more_events(news, date(2026, 12, 31))
    assert (own["start_date"], own["end_date"], own["city"], own["hall"], own["own"]) == ("2027-06-11", "2027-06-12", "Genoa", "Gaslini Academy", True)
    assert (uk["start_date"], uk["city"], uk["country"], uk["own"]) == ("2027-02-11", "London", "United Kingdom", False)
    out = {}
    got = r.other(uk, _html(["Venue: The Royal Marsden Education and Conference Centre, Chelsea, London SW3 6JJ", "Registration fee: \u00a3150 standard rate"]), "u", out)
    assert _prices(got.tiers) == [("Standard rate", 150.0, None)] and out["venue_address"] == "Chelsea, London SW3 6JJ" and not out["organiser_name"]


def test_a_sold_out_school_keeps_its_prices(monkeypatch):
    lines = ["The course is sold out", "Early fees", "Payment latest on", "18 January 2027", "Standard fees", "Payment after", "18 January 2027", "EAA member", "480 EUR", "730 EUR",
             "Non-EAA member", "680 EUR", "930 EUR", "Payment deadline for standard fees : 23 February 2027"]
    r = e3.EAAExtractor({"id": 371})
    monkeypatch.setattr(r, "get", lambda u, **k: _html(lines) if u.endswith("registration.htm") else _html(["Welcome :: 2027 EAA Budapest School"]))
    out = {}
    got = _prices(r.budapest({"start_date": "2027-03-02"}, out).tiers)
    assert got == [("EAA member \u00b7 Early", 480.0, "2027-01-18"), ("EAA member \u00b7 Standard", 730.0, None), ("Non-EAA member \u00b7 Early", 680.0, "2027-01-18"), ("Non-EAA member \u00b7 Standard", 930.0, None)]
    assert out["is_sold_out"] is True and r.budapest({"start_date": "2029-03-02"}, {}) is None


def test_ticket_rows_are_dropped_together_when_one_price_is_missing():
    lines = ["Member", "100 EUR", "200 EUR", "Student", "50 EUR", "80 EUR"]
    assert e1.blocks(lines, 2) == [(["Member"], [100.0, 200.0]), (["Student"], [50.0, 80.0])] and e1.blocks(lines[:-1], 2) == []
    one = e1.grid(e1.blocks(["Member", "100 EUR", "100 EUR"], 2), [("Early", True, "2027-01-31"), ("Late", False, None)])
    assert _prices(one) == [("Member", 100.0, None)]                                                # one price all along: no booking period
    assert e1.heading("Early Registration from 30/09/2026 to 08/02/2027", date(2027, 5, 1))[1:] == (True, "2027-02-08")


def test_a_congress_in_another_town_is_not_given_this_years():
    r = e1.EMNExtractor({"id": 341})
    page = lambda town, days: _html([f"The meeting will take place in {town}, Germany, from {days}"])  # noqa: E731
    assert r.when(page("W\u00fcrzburg", "15\u201317 April 2027"))[0] == "2027-04-15"
    assert r.when(page("Berlin", "20\u201322 April 2028"))[0] is None


def test_no_two_readers_share_a_class_name():
    """The later import silently wins: the haematology school was given the hypertension society's reader."""
    import re as _re
    seen = {}
    text = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "extractors", "__init__.py")).read()
    for m in _re.finditer(r"from (\.\w+) import (\([^)]*\)|[^\n]+)", text):
        for name in _re.sub(r"#.*", "", m[2]).strip("()").replace("\n", " ").split(","):
            name = name.split(" as ")[-1].strip()
            if name:
                assert seen.setdefault(name, m[1]) == m[1], f"{name}: {seen[name]} and {m[1]}"


def test_another_directory_is_never_opened(monkeypatch):
    monkeypatch.setattr(event_site, "fetch_html", lambda *a, **k: pytest.fail("opened"))
    assert event_site.get("https://www.medicmess.com/courses/x") is None


def test_a_fee_table_that_is_a_picture_is_named():
    page = '<p>REGISTRATION FEES</p><img class="x" src="https://a.org/up/Reg-Fees-ICRS-2027-1-e17.png"><img src="/coffee-break.png">'
    assert self_check.missed({"pricing_tiers": []}, [page]) == [("check:prices", "the fees are a picture: Reg-Fees-ICRS-2027-1-e17.png")]
    assert self_check.missed({"pricing_tiers": [{"price_gbp": 5.0}]}, [page]) == [] and self_check.missed({}, ['<img src="/coffee-break.png">']) == []


def test_a_fee_picture_gives_its_prices_only_while_it_is_the_same_file(monkeypatch):
    from extractors import fee_pictures
    page, day = '<img class="a" src="/up/Reg-Fees-X-1.png"><img src="/logo.png">', date(2027, 5, 12)
    monkeypatch.setattr(fee_pictures, "_bytes", lambda url: b"seen" if url == "https://a.org/up/Reg-Fees-X-1.png" else b"")
    assert fee_pictures.tickets(page, "https://a.org/fees/", day) == []
    monkeypatch.setitem(fee_pictures.PICTURES, hashlib.md5(b"seen").hexdigest(), (2027, "2026-12-15", ("Early", "Late"), "incl. VAT", [("Member", (10, 20))]))
    got = fee_pictures.tickets(page, "https://a.org/fees/", day)
    assert [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in got] == [("Member · Early · incl. VAT", 10.0, "2026-12-15"), ("Member · Late · incl. VAT", 20.0, None)]
    assert fee_pictures.tickets(page, "https://a.org/fees/", date(2028, 5, 12)) == []
    assert all(len(prices) == len(heads) for _y, _d, heads, _t, rows in fee_pictures.PICTURES.values() for _n, prices in rows)


def test_prices_headed_for_earlier_courses_are_not_given_to_the_next(monkeypatch):
    from extractors.europe_list_4 import ESMINTExtractor
    page = ("<p>ECMINT 7.1: 21-25 June 2027 – Skull base – Preliminary Programme</p><p>Registration fees</p><p>Courses {}</p><p>(fee per course)</p>"
            "<p>Online Low-income country*</p><p>£400</p><p>* According to the World Bank</p>")
    shell = {"kind": "ECMINT", "number": "7.1", "start_date": "2027-06-21", "end_date": "2027-06-25", "town": "Oxford", "country": "United Kingdom", "about": "", "site": ""}
    reader = ESMINTExtractor({"id": 378, "name": "ESMINT", "society": "ESMINT", "url": ESMINTExtractor.LISTING_URL})
    assert reader.read(shell, page.format("6.3 &amp; 6.4"), "https://www.esmint.eu/ecmint/", {}) is None
    got = reader.read(shell, page.format("7.1 &amp; 7.2"), "https://www.esmint.eu/ecmint/", {})
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in got.tiers] == [("Registration fee · Online Low-income country", 400.0, "GBP")]


def test_rims_tickets_without_the_dinner_and_the_single_course():
    from extractors.europe_list_4 import RIMSExtractor
    page = ("<p>Early Bird Prices: Available until Wednesday 14th April 2027 (23:59 CET).</p><p>Ticket type</p><p>Price</p><p>1) Early Bird - Regular</p><p>€ 699.00</p>"
            "<p>2) Early Bird - Regular + Conference Dinner</p><p>€ 764.00</p><p>3) Teaching course only (+ SIG Meetings optionally)</p><p>€ 60.00</p><p>Live education</p>")
    reader = RIMSExtractor({"id": 379, "name": "RIMS", "society": "RIMS", "url": RIMSExtractor.LISTING_URL})
    got = reader.read({"title": "32nd International Conference 2027", "start_date": "2027-06-17", "about": ""}, page, "https://www.rehabinms.org/x", {})
    assert [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in got.tiers] == [("Regular ticket · Early bird", 699.0, "2027-04-14")]
    assert reader.sibling_prices == [764.0, 60.0]


def test_days_without_a_year_are_this_years(monkeypatch):
    """From 1 January the calendars leave the year out of the running year's days; the readers then saw no event at all."""
    from extractors.europe_list_2 import ERSRhinologyExtractor
    from extractors.society_reader import with_year
    from extractors.world_societies import EVRSExtractor
    today = date(2027, 1, 1)
    assert [with_year(s, today) for s in ("January 9", "December 6, 2026 - February 20", "March 4, 2028", "")] == ["January 9, 2027", "December 6, 2026 - February 20, 2027", "March 4, 2028", ""]
    reader = ERSRhinologyExtractor({"id": 368, "name": "ERS", "society": "ERS Rhinology", "url": ERSRhinologyExtractor.LISTING_URL})
    reader.left_out = []
    page = _html(["June 2027", "June 20 - June 23", "ERS2027 Congress", "Seville , Spain We are", "September 2027", "September 30 - October 1", "FESS course", "Copenhagen, Denmark , Denmark x",
                  "January 2028", "January 8, 2028 - January 9, 2028", "Skull Base Course", "Nottingham , United Kingdom The course", "end"])
    assert [(s["title"][:30], s["start_date"], s["end_date"]) for s in reader.list_events(page, today)] == [
        ("European Rhinologic Society Co", "2027-06-20", "2027-06-23"), ("Skull Base Course (2028)", "2028-01-08", "2028-01-09")]
    assert reader.left_out == [("2027-09-30", "2027-10-01")]
    card = ('<article class="tribe-events-calendar-list__event tribe_events_cat-webinar"><time class="tribe-events-calendar-list__event-datetime" datetime="2027-01-09">'
            '<span>{}</span></time><h3><a href="https://evrsglobal.com/event/x/" title="x" class="tribe-events-calendar-list__event-title-link">Videos</a></h3></article>')
    for said, unread in (("January 9 @ 3:00 pm - 5:00 pm", 0), ("Soon", 1)):
        evrs = EVRSExtractor({"id": 198, "name": "EVRS", "society": "EVRS", "url": EVRSExtractor.LISTING_URL})
        evrs.unread = []
        assert [s["start_date"] for s in evrs.list_events(card.format(said), today)] == ["2027-01-09"] * (1 - unread) and len(evrs.unread) == unread


def test_a_ticket_table_whose_heading_claims_two_rows():
    from extractors.main_list_3 import LightMediaReader
    row = "<tr><td>{}</td><td>£{}</td><td>£{}</td></tr>"
    page = ('<div role="tabpanel" id="prices"><p>Advance booking is available from 3 December 2026 until 28 February 2027.</p><p>Late booking is available from 1 March 2027 until 12 March 2027.</p>'
            '<table><thead><tr><th rowspan="2">Ticket</th><th>Advance booking</th><th>Late booking</th></tr></thead><tbody>' + row.format("BES Member", "280.00", "330.00") + row.format("Student", "45.00", "45.00") + "</tbody></table></div>")
    got = LightMediaReader({"id": 333, "name": "BES", "society": "BES", "url": "https://x.org"}).tickets(page, "2027-03-13")
    assert [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in got] == [("BES Member · Advance", 280.0, "2027-02-28"), ("BES Member · Late", 330.0, None), ("Student", 45.0, None)]


def test_a_meeting_too_far_ahead_to_be_stored_waits(monkeypatch):
    from extractors.international_societies import AACAPExtractor
    reader = AACAPExtractor({"id": 270, "name": "AACAP", "society": "AACAP", "url": AACAPExtractor.LISTING_URL})
    reader.left_out = []
    page = _html(["2030 Annual Meeting", "October 14-19, 2030", "Convention Center", "Honolulu, HI", "2031 Annual Meeting", "October 20-25, 2031", "Hyatt", "Chicago, IL", "x", "y"])
    assert [s["start_date"] for s in reader.list_events(page, date(2027, 1, 1))] == ["2030-10-14"] and reader.left_out == [("2031-10-20", "2031-10-25")]


def test_a_line_that_names_only_the_town_is_no_missed_hall():
    got = lambda line: self_check.missed({"pricing_tiers": []}, [f"<p>{line}</p>"])  # noqa: E731
    assert got("Location: Liverpool") == [] and got("Where: Dublin, Ireland") == []
    assert [f for f, _ in got("Venue: Canary Wharf Hilton, London, United Kingdom")] == ["check:venue"]


# ---- 1 January 2027, after the fourth round: an event's own page that no reader opened (ANZSPM) ----------------------------------
_ANZSPM_LIST = ('<a href="Event_Display.aspx?EventKey=ABC27" class="image"></a> <span class="content"><a href="Event_Display.aspx?EventKey=ABC27" class="title">Advanced Pain Course &amp; Audit - Newtown</a> '
                '<span class="date showDMY">06/03/27</span> <span class="date showMDY">03/06/27</span><span class="city">Newtown</span>')
_ANZSPM_PAGE = ('<h1>Advanced Pain Course &amp; Audit - Newtown</h1><p>This course is aimed at all health care professionals with an interest in palliative care.</p>'
                '<a href="https://events.humanitix.com/pain-course">REGISTER</a><div>When</div><div>6/03/2027 9:00 AM - 7/03/2027 5:00 PM</div><div>Where</div>'
                '<span id="x_AddressData" style="white-space: pre-line;">Mary Potter Hospice\n48 Mein Street\nNEWTOWN 6242\nNEW ZEALAND</span>')
_TICKETS = ('<script type="application/ld+json">{"@type":"Event","name":"Pain","startDate":"2027-03-06T09:00:00+1300","offers":[{"@type":"AggregateOffer","offerCount":5,"priceCurrency":"NZD"},'
            '{"@type":"Offer","name":"Member","price":1100,"priceCurrency":"NZD","availabilityEnds":null},{"@type":"Offer","name":"Member - Early Bird","price":950,"priceCurrency":"NZD","availabilityEnds":"2026-09-25T10:00:00.000Z"},'
            '{"@type":"Offer","name":"Non-Member - Early Bird","price":1300,"priceCurrency":"NZD","availabilityEnds":"2099-02-01T10:00:00.000Z"},'
            '{"@type":"Offer","name":"Online ticket","price":600,"priceCurrency":"NZD"},{"@type":"Offer","name":"Conference dinner","price":75,"priceCurrency":"NZD"}]}</script>')


def test_anzspm_takes_days_country_and_prices_from_the_events_own_page(monkeypatch):
    from extractors import event_site
    from extractors.world_list_4 import ANZSPMExtractor as A
    pages = {A.LISTING_URL: _ANZSPM_LIST, A.OWN_PAGE + "ABC27": _ANZSPM_PAGE, "https://events.humanitix.com/pain-course": _TICKETS}
    monkeypatch.setattr(event_site, "get", lambda url, browser=None: pages.get(url, ""))
    reader = A({"id": 481, "name": "ANZSPM", "society": "ANZSPM", "url": A.LISTING_URL})
    reader.unread = []
    shell, = reader.list_events(_ANZSPM_LIST, date(2027, 1, 1))
    assert (shell["title"], shell["start_date"], shell["end_date"], shell["country"]) == ("ANZSPM Advanced Pain Course & Audit, Newtown 2027", "2027-03-06", "2027-03-07", "New Zealand")
    reader._opened, reader.page, out = {}, None, {}
    fees = reader.read(shell, _ANZSPM_PAGE, shell["booking_url"], out)
    assert (out["venue_name"], out["venue_address"], out["event_format"]) == ("Mary Potter Hospice", "48 Mein Street", "hybrid")
    assert [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in fees.tiers] == [("Member", 1100.0, None), ("Non-Member · Early Bird", 1300.0, "2099-02-01"), ("Online ticket", 600.0, None)]
    pages[A.OWN_PAGE + "ABC27"] = _ANZSPM_PAGE.replace("NEW ZEALAND", "")                       # which Newtown? not guessed
    assert reader.list_events(_ANZSPM_LIST, date(2027, 1, 1)) == [] and reader.unread


def test_newtown_is_not_always_in_wales():
    import location
    assert location.normalise(city="Newtown", region="New Zealand", event_format="in_person").country == "New Zealand"
    assert location.normalise(city="Newtown", region="Powys", event_format="in_person").country == "United Kingdom"


def test_an_own_page_behind_a_shared_list_is_named():
    from extractors import self_check
    base = "https://x.org/events"
    page = '<a href="/events/asm-microbe-2027">ASM Microbe 2027</a><a href="/events/asm-microbe-2025">ASM Microbe</a><a href="/membership">Membership</a><a href="/annual-meeting">Annual Meeting</a>'
    assert self_check.own_page(page, base, "ASM Microbe 2027", []) == "https://x.org/events/asm-microbe-2027"
    assert self_check.own_page(page, base, "ASM Microbe 2027", ["https://www.x.org/events/asm-microbe-2027/"]) == ""
    assert self_check.own_page(page, base, "Another Society Annual Meeting 2027", []) == ""
    assert self_check.last_day("<p>6 - 7 March 2027</p><p>6 March - 30 April 2027</p>", "2027-03-06") == "2027-03-07"


def test_the_two_step_path_to_the_prices_of_aaem(monkeypatch):
    """List, the assembly's own site, its registration page: 24 prices stood there and nobody had opened it."""
    from extractors import world_list_2 as w
    site = "https://www.aaem.org/aaem27/"
    table = "<table><tr><th>Category</th><th>Early-Bird (November 9, 2026 -January 11, 2027)</th><th>Regular (January 12, 2027 \u2013 April 18, 2027)</th></tr><tr><td>Physician Member</td><td>$%d.00</td><td>$%d.00</td></tr></table>"
    pages = {site: "<p>AAEM27 will be held Sunday, April 25\u2013Thursday, April 29, 2027, at the San Antonio Marriott Rivercenter on the River Walk.</p>",
             site + "registration-information/": table % (400, 500) + table % (250, 300)}
    reader = w.AAEMExtractor({"id": 407, "name": "AAEM", "society": "AAEM", "url": w.AAEMExtractor.LISTING_URL})
    monkeypatch.setattr(reader, "get", lambda u, *a, **k: pages.get(u, ""))
    shell = {"title": "AAEM 33rd Annual Scientific Assembly 2027", "start_date": "2027-04-25", "end_date": "2027-04-29", "city": "San Antonio", "hall": "", "country": "", "said": "", "booking_url": "x"}
    out = {}
    fees = reader.read(shell, "", reader.LISTING_URL, out)
    assert [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in fees.tiers] == [
        ("Physician Member \u00b7 Early-Bird", 400.0, "2027-01-11"), ("Physician Member \u00b7 Regular", 500.0, None),
        ("One-Day Pass \u00b7 Physician Member \u00b7 Early-Bird", 250.0, "2027-01-11"), ("One-Day Pass \u00b7 Physician Member \u00b7 Regular", 300.0, None)]
    assert out["venue_name"] == "San Antonio Marriott Rivercenter"
    assert reader.read({**shell, "start_date": "2027-04-26"}, "", reader.LISTING_URL, {}) is None         # the site speaks of other days


def test_trybooking_gives_the_lowest_and_highest_ticket_of_the_right_run():
    from extractors.sellers import _trybooking
    page = ('<script type="application/ld+json">{"@context":"https://schema.org","@type":"Event","name":"ACME","startDate":"2027-03-17T08:00:00","offers":{"@type":"AggregateOffer","priceCurrency":"AUD","lowPrice":2825,"highPrice":3650}}</script>'
            '<script>{"firstSessionEventStartDate":"2027-03-17T08:00:00","lastSessionEventStartDate":"2027-12-01T08:00:00"}</script>')
    sold = _trybooking(lambda u: page, "https://www.trybooking.com/au/event/1", date(2027, 12, 1), "ACME")
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in sold.tiers] == [("Lowest ticket price", 2825.0, "AUD"), ("Highest ticket price", 3650.0, "AUD")]
    assert _trybooking(lambda u: page, "https://www.trybooking.com/au/event/1", date(2027, 6, 1), "ACME") is None


def test_a_please_wait_page_is_a_check_not_an_empty_list():
    """1 January 2027: nine societies' hosts served it for a while; the night must count as blocked, not as a broken reader."""
    from browser import looks_like_challenge
    assert looks_like_challenge("<title>One moment, please...</title><h1>Please wait while your request is being verified...</h1>")
    assert not looks_like_challenge("<p>Please wait for the confirmation of your registration.</p>")


def test_a_town_and_online_is_no_venue():
    from extractors.discovery import _only_town_and_online as f
    assert f("Chongqing, China | Online", "Chongqing")
    assert not f("Chongqing Convention Centre | Online", "Chongqing") and not f("Chongqing, China", "Chongqing") and not f(None, "Chongqing")


def test_a_hotel_named_after_another_town_keeps_the_country():
    import location
    r = location.normalise(venue_name="Paris Hotel", city="Las Vegas", event_format="in_person")
    assert (r.venue_name, r.city, r.country) == ("Paris Hotel", "Las Vegas", "United States")
    assert location.normalise(venue_name="Paris Hotel", city="Paris", event_format="in_person").country != "United States"


def test_the_days_named_once_above_the_first_row():
    from extractors.europe_list_5 import EWMAExtractor
    f = EWMAExtractor._who
    assert f("Non-members") == "3 days \u00b7 Non-member"
    assert f("1 DAY CONFERENCE REGISTRATION\nEWMA members\nNon-members") == "1 day \u00b7 Member or non-member"
    assert f("2 DAY CONFERENCE REGISTRATION (26-27 MAY)\nSHHY members\nSuomen Sairaanhoitajat members").startswith("2 days (26-27 May)")


def test_a_town_is_proven_by_its_name_in_the_language_of_the_page():
    import evidence
    import location
    assert location.names_on_a_page("Lisbon") == ("Lisboa",) and location.names_on_a_page("Leeds") == ()
    page = lambda t: [evidence.EvidenceText("https://a.org/", "own_page", "page", t, (), t)]
    days = ["2028-11-14", "2028-11-18"]
    assert evidence.find_all("city", "Panama City", page("XXVI CILAD\nCd. de Panam\u00e1, Panam\u00e1\n14 a 18 November 2028"), event_dates=days)
    assert not evidence.find_all("city", "Panama City", page("XXVI CILAD\nBuenos Aires, Argentina\n14 a 18 November 2028"), event_dates=days)
