"""Masterlist v2 pilot readers (society_reader.py and its subclasses): what each layout must give, and what must stay out.
The pages are cut down to the few tags the readers rely on; prices and dates are the organisers' own."""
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
from extractors.society_reader import SocietyReader, day_in, fee_grid, fully_booked, phase, points, span
from extractors.tribe_society import AnaesthesiaIrelandExtractor, UKKidneyExtractor

TODAY = date(2026, 12, 29)
START = date(2027, 4, 21)


def rows(tiers):
    return [(t["tier_label"], t["price_gbp"], t["currency"], t.get("early_bird_deadline")) for t in tiers]


@pytest.fixture
def site(monkeypatch):
    pages = {}
    monkeypatch.setattr(event_site, "get", lambda url, browser=None: pages.get(url))
    monkeypatch.setattr(event_site, "shown", lambda url, page, selector: pages.get(url) or "")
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


def test_ebmt_uses_the_printed_day_and_reads_fee_blocks():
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
