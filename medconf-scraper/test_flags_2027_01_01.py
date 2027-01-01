"""BIA (73): prices, street address and virtual ticket from the event's own site. EuroELSO (376): the abstracts' closing day, not the
journal manuscripts'. Markup cut from the live pages of 1 January 2027."""
import datetime as dt

import pytest

import data_contract as dc
import evidence
from extractors import abstract_reader as R
from extractors import event_site as S
from extractors.bia import BiaExtractor, address, own_fees
from extractors.europe_list_4 import EuroELSOExtractor


def table(*rows):
    return "<table>" + "".join("<tr>" + "".join(c if c.startswith("<td") else f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"


def rows(tiers):
    return [(t["tier_label"], t["price_gbp"], t["is_early_bird"], t["early_bird_deadline"]) for t in tiers]


SPRING = "<h1>Registration and Fees</h1><p>Early bird rates close at 23:59 on Friday 26 March 2027</p>" + table(
    ("Registration Type", "Early Bird (until 26 March 2027)", "Standard (from 27 March 2027)"), ("Member - Full Conference", "N/A", "&pound;50"),
    ("Non-Member - Full Conference", "&pound;200", "&pound;250")) + table(
    ("VIRTUAL Conference Fees", "Standard"), ("Member - Full Conference (Virtual)", "&pound;50"), ("Low &amp; Middle Income Countries - Full Conference (Virtual)", "&pound;0"))
TOGETHER = table(("Registration Type", ""), ("Early Bird (until 31st January 2027)", "&pound;40"), ("Standard Rate", "&pound;50"))
DECON = table(("Type", "Cost"), ("Delegate Registration", "<strong>FREE</strong>"), ("Industry Registration", "&pound;125"))
OBIC_ROWS = [("Registration Package", '<td colspan="2">BOTH DAYS</td>', "", "ONE DAY"), ("(Prices include 20 % VAT)", "By 8th March", "From 9th March", "(No early bird)"),
             ("Consultant", "&pound;325", "&pound;385", "&pound;210"), ("Industry Delegate", "&pound;900", "&pound;900", "&ndash;"),
             ("Conference Dinner at Balliol College", "&pound;60", "&pound;60", "&ndash;")]


def test_the_three_ways_these_sites_print_a_price():
    assert rows(own_fees(TOGETHER, dt.date(2027, 3, 10)).tiers) == [("Early bird", 40.0, True, "2027-01-31"), ("Standard Rate", 50.0, False, None)]
    assert rows(own_fees(DECON, dt.date(2027, 3, 17)).tiers) == [("Delegate Registration", 0.0, False, None), ("Industry Registration", 125.0, False, None)]
    assert rows(own_fees(table(*OBIC_ROWS), dt.date(2027, 4, 8)).tiers) == [
        ("Consultant \u00b7 Both days \u00b7 Early bird", 325.0, True, "2027-03-08"), ("Consultant \u00b7 Both days \u00b7 Standard", 385.0, False, None),
        ("Consultant \u00b7 One day", 210.0, False, None), ("Industry Delegate \u00b7 Both days", 900.0, False, None)]


@pytest.mark.parametrize("old,new", [("&pound;385", "&pound;385 / &pound;400"), ("By 8th March", "Members"), ("ONE DAY", "DINNER")])
def test_a_changed_two_day_table_is_refused(old, new):
    changed = [tuple(c.replace(old, new) for c in r) for r in OBIC_ROWS]
    assert own_fees(table(*changed), dt.date(2027, 4, 8)) == S.FeeRead([], S.UNCLEAR)


def test_address_under_the_venues_name():
    assert address(["Venue and Travel", "voco Sheffield by IHG", "119 Norfolk St", "Sheffield", "S1 2JE"], "voco Sheffield") == "119 Norfolk St, Sheffield, S1 2JE"
    assert address(["National Conference Centre Coventry Road", "Solihull", "B92 0EJ"], "National Conference Centre") == "Coventry Road, Solihull, B92 0EJ"
    assert address(["Oxford Examination Schools", "Address: 75 \u2013 81 High St, Oxford OX1 4BG, Storbritannien"], "Oxford Examination Schools") == "75 \u2013 81 High St, Oxford OX1 4BG"
    assert address(["voco Sheffield offers step-free access", "By Train", "By Car"], "voco Sheffield") == ""


SITE = "https://fitwise-bia-spring-2027.eventsairsite.com/"


def read(monkeypatch, site, link, says, start="2027-05-11"):
    asked = []
    monkeypatch.setattr(S, "get", lambda url, browser=None: asked.append(url) or site.get(url))
    reader, title = BiaExtractor({"id": 73, "society": "BIA", "source_name": "BIA", "url": BiaExtractor.LISTING_URL}), "BIA Meeting"
    html = f'<html><body><h1>{title}</h1><p>11-12 May 2027 | <a href="{link}">{link}</a></p><p>It will be held at voco Sheffield by IHG and aimed at trainees. {says}</p></body></html>'
    shell = {"title": title, "url": BiaExtractor.LISTING_URL + "/x?occurrenceID=1", "start_date": start, "end_date": start}
    return reader, reader.detail_from_html(html, shell, lambda p: None), asked


def test_bia_event_is_read_from_its_own_site_and_passes_the_save_check(monkeypatch):
    site = {SITE: '<a href="/registration-and-fees">Registration and Fees</a><a href="/venue-and-travel">Venue and Travel</a>', SITE + "registration-and-fees": SPRING,
            SITE + "venue-and-travel": "<p>voco Sheffield by IHG</p><p>119 Norfolk St</p><p>Sheffield</p><p>S1 2JE</p>"}
    reader, out, _ = read(monkeypatch, site, SITE, "We have a virtual option for those who cannot attend in person.")
    assert (out["organiser_url"], out["venue_address"], out["event_format"], out["_evidence"]) == (SITE, "119 Norfolk St, Sheffield, S1 2JE", "hybrid", ["event_format"])
    assert len(out["pricing_tiers"]) == 5 and reader.PRICING_READER_ONLY
    ctx = dc.ContractContext(source_id=73, writer="scraper", corpus=[evidence.EvidenceText(e["url"], e["identity"], e["kind"], e["text"]) for e in out["_evidence_texts"]])
    event = {"conference_name": "BIA Meeting", "start_date": "2027-05-11", "source_url": "https://www.britishinfection.org/x"}
    assert len(dc.check_tiers(out["pricing_tiers"], event, ctx).kept) == 5


def test_a_shared_page_or_a_general_site_is_not_the_events_own(monkeypatch):
    reader, out, asked = read(monkeypatch, {}, "https://escv.eu/workshops/", "")
    assert out["organiser_url"] == "https://escv.eu/workshops/" and asked == [] and not out.get("pricing_tiers") and not reader.PRICING_READER_ONLY
    site = {"https://society.org/": '<p>Annual meeting 11-12 May 2026</p><a href="/fees">Fees</a>', "https://society.org/fees": SPRING}
    _, out, asked = read(monkeypatch, site, "https://society.org/", "")
    assert asked == ["https://society.org/"] and not out.get("pricing_tiers")


ELSO = ("<h1>Abstract and Manuscript submission</h1><h2>Call for Abstracts</h2><p>Abstract Submission is open!</p><p>Submission Deadline:</p><p>3 January 2027</p>"
        "<h2 class='x'>Call for Manuscripts: EuroELSO 2027 Special Issue</h2><h2>Call for Manuscripts</h2><p>Submission deadline:</p><p>15 December 2026</p>")


def test_euroelso_manuscripts_are_no_abstracts():
    url = "https://euroelso-congress.com/abstract-and-manuscript-submission/"
    event = {"conference_name": "EuroELSO Congress 2027", "start_date": "2027-04-28", "end_date": "2027-05-01"}
    got = lambda html: R.read_abstracts(event, [R.Page(url, html)], dt.date(2027, 1, 1))   # noqa: E731
    assert not got(ELSO).deadline
    res = got(EuroELSOExtractor.abstract_page(event, url, ELSO))
    assert str(res.deadline) == "2027-01-03" and res.status == "open"
    assert EuroELSOExtractor.abstract_page(event, "https://euroelso-congress.com/important-dates/", ELSO) == ""
    assert EuroELSOExtractor.abstract_page(event, "https://www.euroelso-congress.com/", "<p>x</p>") == "<p>x</p>"
