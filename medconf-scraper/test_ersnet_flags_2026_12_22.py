"""ERS flag review (22 Dec 2026): fees and abstracts on ERS's five kinds of event page. The markup is cut from the live
pages of that day; every sub-page is reached only through the event page that links or embeds it."""
from datetime import date

import pytest

import data_contract as dc
import scraper
from extractors import ersnet as E
from extractors.pricing_maps import map_for
from extractors.pricing_step import read_prices

CH = "https://channel.ersnet.org"
CONF_URL = CH + "/event-562-ers-early-detection-and-early-action-conference-2027"
CONF = """<html><head><title>Home - ERS Early Detection and Early Action Conference 2027 - ERS Respiratory Channel</title></head><body>
<a class="nav-link" href="/hp-554-1-abstracts-and-bursaries"><span>Abstracts &amp; Bursaries</span></a>
<a class="nav-link" href="/hp-549-1-registration"><span>Registration</span></a>
<a class="nav-link" href="/hp-539-1-registration"><span>Registration</span></a>
<a class="nav-link" href="/hp-550-1-practical-information"><span>Practical information</span></a>
<h1>ERS Early Detection and Early Action Conference 2027</h1>
<h2>30 June - 2 July 2027 | Rotterdam, Netherlands, and online | #EarlyDetection2027</h2>
<p>Save the date for the conference.</p></body></html>"""
_ROWS = "".join(f"<tr><td><b>{w}</b></td><td>&euro;{a}</td><td>\u20ac{b}</td></tr>" for w, a, b in
                (("Under 40 member", "310", "340"), ("ERS member", "440", "480"), ("Non ERS member", "640", "690"),
                 ("Industry*", "950", "1,050")))
REG = f"""<html><head><title>Registration - ERS Early Detection and Early Action Conference 2027 - ERS Respiratory Channel</title></head><body>
<h3>Registration</h3><h4><b>Registration fees for onsite attendees</b></h4><table><tbody>
<tr><td><b>Registration category</b></td><td><b>Early-bird<br>(until 31 March, 2027)</b></td><td><b>Regular fees</b></td></tr>{_ROWS}</tbody></table>
<p>*If you are an industry representative, please contact us.</p>
<h4>Registration fees for online audience</h4><table><tr><td>Registration category</td><td>Fee</td></tr>
<tr><td>ERS member</td><td>\u20ac150</td></tr><tr><td>Non ERS member</td><td>\u20ac210</td></tr></table>
<p>Cancellations are subject to a \u20ac50 administration charge.</p></body></html>"""
OTHER_REG = REG.replace("ERS Early Detection and Early Action Conference 2027", "LSC 2027 - Programming lung health").replace("310", "220")
ABS = """<html><head><title>Abstracts and Bursaries - ERS Early Detection and Early Action Conference 2027 - ERS Respiratory Channel</title></head><body>
<h3>Abstracts</h3><p>Abstract submission for the ERS Early Detection and Early Action Conference 2027 is open. The deadline to submit is 15 January, 2027.</p>
<p>Bursary applications are now closed.</p></body></html>"""
INFO = """<html><head><title>Practical information - ERS Early Detection and Early Action Conference 2027 - ERS Respiratory Channel</title></head><body>
<p>The <b>ERS Early Detection and Early Action Conference 2027</b> will take place at the following location:</p>
<p><b>De Doelen Rotterdam</b></p><p>Schouwburgplein 50</p><p>3012 CL Rotterdam</p><h4>Hotel booking</h4></body></html>"""
SITE = {"/hp-549-1-registration": REG, "/hp-539-1-registration": OTHER_REG, "/hp-554-1-abstracts-and-bursaries": ABS,
        "/hp-550-1-practical-information": INFO}


ACADEMY_URL = CH + "/event-595-academy-of-pulmonary-rehabilitation-2027"
ACADEMY = """<html><head><title>Academy of pulmonary rehabilitation 2027 - ERS Respiratory Channel</title></head><body>
<p>Part 1: 23-24 June, 2027 | Online</p><p>Part 2: 11 September, 2027 | Milan, Italy</p>
<a id="mediaTab1-tab" onclick="updateViewMedia(177934,0); resizeIframeCoursePage();"> Overview </a>
<a id="mediaTab2-tab" onclick="updateViewMedia(177983,0); resizeIframeCoursePage();"> Registration </a>
<iframe id="pdfIframe177934" src="/container-detail-media-viewer.php?id=177934&amp;cont=115001"></iframe>
<iframe id="pdfIframe177983" src="/container-detail-media-viewer.php?id=177983&amp;cont=115001"></iframe></body></html>"""
COURSE = """<html><body><h1>EBUS training programme</h1><p>22\u201323 June, 2027 | Amsterdam, Netherlands</p>
<ul><li><a href="#Fees" id="Fees-label" aria-controls="Fees">Fees</a></li></ul>
<div class="tabs-panel" id="Fees" role="tabpanel" aria-hidden="true"><h4></h4><table><tbody>
<tr><td>ERS early career members</td><td>\u20ac900</td></tr><tr><td>ERS members</td><td>\u20ac1,000</td></tr>
<tr><td>Non members</td><td>\u20ac1,100</td></tr></tbody></table></div></body></html>"""

SEMINAR_URL = "https://www.ersnet.org/events/identifying-a-path-towards-implementation/"
SEMINAR = """<html><body><h1>Identifying a path towards implementation</h1><p>27\u201328 May, 2027 | Rotterdam, Netherlands</p>
<h4>Abstract submission</h4><p>If you wish to contribute, you may upload your abstract via the following link by the registration
deadline (31 January, 2027): https://ers.app.box.com/f/x</p>
<p>The seminar will take place at the following location in Rotterdam, Netherlands.</p><h3><a>Postillion Rotterdam</a></h3>
<p>Beursplein 37, Meent 110, 3011 JS Rotterdam, Netherlands</p>
<p>Participation is subject to selection. Attendance is free of charge; however, participants are responsible for covering their
own travel and accommodation expenses.</p></body></html>"""


@pytest.fixture
def ers(monkeypatch):
    asked = []

    def fetch(url, browser=None):
        asked.append(url)
        return SITE.get(url.replace(CH, ""))
    monkeypatch.setattr(E, "fetch_html", fetch)
    monkeypatch.setattr(E.robots_gate, "allowed", lambda u: True)

    def run(html, url, title, start="2027-06-30", end="2027-07-02"):
        out = E.ErsnetExtractor({"id": 60}).detail_from_html(
            html, {"title": title, "booking_url": url, "start_date": start, "end_date": end}, None)
        return out
    run.asked = asked
    return run


def _prices(out):
    return [(t["tier_label"], t["price_gbp"], t["early_bird_deadline"]) for t in out.get("pricing_tiers") or []]


def test_conference_reads_its_own_registration_abstract_and_venue_pages(ers):
    out = ers(CONF, CONF_URL, "Early Detection and Early Action Conference")
    assert _prices(out) == [
        ("Onsite \u00b7 Under 40 member \u00b7 Early bird", 310.0, "2027-03-31"), ("Onsite \u00b7 Under 40 member \u00b7 Regular", 340.0, None),
        ("Onsite \u00b7 ERS member \u00b7 Early bird", 440.0, "2027-03-31"), ("Onsite \u00b7 ERS member \u00b7 Regular", 480.0, None),
        ("Onsite \u00b7 Non ERS member \u00b7 Early bird", 640.0, "2027-03-31"), ("Onsite \u00b7 Non ERS member \u00b7 Regular", 690.0, None),
        ("Onsite \u00b7 Industry \u00b7 Early bird", 950.0, "2027-03-31"), ("Onsite \u00b7 Industry \u00b7 Regular", 1050.0, None),
        ("Online \u00b7 ERS member", 150.0, None), ("Online \u00b7 Non ERS member", 210.0, None)]
    assert {t["evidence_url"] for t in out["pricing_tiers"]} == {CH + "/hp-549-1-registration"}   # never LSC's page
    assert (out["abstract_open"], out["abstract_deadline"]) == (date(2027, 1, 15) >= date.today(), "2027-01-15")
    assert (out["venue_name"], out["city"], out["region"], out["event_format"]) == (
        "De Doelen Rotterdam", "Rotterdam", "Netherlands", "hybrid")


def test_conference_values_pass_the_save_checks(ers):
    title = "Early Detection and Early Action Conference"
    out = ers(CONF, CONF_URL, title)
    row = {"id": 2650, "source_id": 60, "conference_name": title, "start_date": "2027-06-30", "end_date": "2027-07-02",
           "event_format": "in_person", "source_url": CONF_URL, "venue_name": "#EarlyDetection2027", "city": None,
           "abstract_open": False, "abstract_deadline": None}
    ctx = dc.ContractContext(source_id=60, writer="scraper", today="2026-12-22", society_tokens={"ers"},
                             corpus=scraper._evidence_corpus(CONF, CONF_URL, CONF_URL, [], out["_evidence_texts"]))
    v = dc.check_tiers(out["pricing_tiers"], row, ctx)
    assert len(v.kept) == 10 and not v.rejected and not v.field_rejections
    c = dc.check_conference({k: out[k] for k in ("venue_name", "city", "event_format", "abstract_deadline")}, row, ctx)
    assert not c.rejections and c.row["venue_name"] == "De Doelen Rotterdam" and c.row["abstract_deadline"] == "2027-01-15"


def test_registration_page_of_another_conference_is_never_used(ers):
    page = CONF.replace('href="/hp-549-1-registration"', 'href="/hp-539-1-registration"')
    assert not ers(page, CONF_URL, "Early Detection and Early Action Conference").get("pricing_tiers")


def test_robots_disallowed_sub_page_is_not_fetched(ers, monkeypatch):
    monkeypatch.setattr(E.robots_gate, "allowed", lambda u: False)
    assert not ers(CONF, CONF_URL, "Early Detection and Early Action Conference").get("pricing_tiers") and not ers.asked


def test_academy_fee_tab_is_never_fetched_and_no_price_is_shown(ers):
    """Owner decision 22 Dec 2026: ERS's robots.txt disallows the tab's address, so these events show no price."""
    out = ers(ACADEMY, ACADEMY_URL, "Academy of pulmonary rehabilitation", "2027-06-23", "2027-06-24")
    assert not out.get("pricing_tiers") and ers.asked == []
    assert (out["event_format"], out["city"]) == ("hybrid", "Milan")
    # the row was stored as "online": the banner's own words may correct it
    from scraper import _non_destructive_changes
    assert _non_destructive_changes({"event_format": "online"}, {"event_format": out["event_format"]},
                                    out["_evidence"]) == {"event_format": "hybrid"}


@pytest.mark.parametrize("old, new", [
    ("\u20ac480", "tbc"),                                             # a cell that is not one price
    ("<b>Regular fees</b>", ""),                                  # a price column without a heading
    ("<b>Non ERS member</b>", "<b>ERS member</b>"),               # two prices under one label
    ("<td>&euro;440</td>", '<td rowspan="2">&euro;440</td>'),     # merged cells
])
def test_a_fee_table_that_is_not_understood_gives_no_prices(old, new):
    assert old in REG and E.fee_page_tiers(REG)
    assert E.fee_page_tiers(REG.replace(old, new)) == []


def test_course_fees_tab_is_read_by_the_source_map():
    res = read_prices(map_for(60), COURSE, "https://www.ersnet.org/events/ebus-training-programme-part-one-3/",
                      event={"conference_name": "EBUS training programme"})
    assert res.complete and [(t["tier_label"], t["price_gbp"]) for t in res.tiers] == [
        ("ERS early career members", 900.0), ("ERS members", 1000.0), ("Non members", 1100.0)]


def test_pages_without_a_fees_tab_go_to_ers_own_reader():
    for html in (CONF, ACADEMY, SEMINAR):
        res = read_prices(map_for(60), html, CONF_URL, event={"conference_name": "x"})
        assert not res.complete and not res.refused


def test_seminar_is_free_with_its_abstract_deadline_and_venue(ers):
    out = ers(SEMINAR, SEMINAR_URL, "Identifying a path towards implementation", "2027-05-27", "2027-05-28")
    assert _prices(out) == [("Registration \u00b7 Free", 0.0, None)]
    assert out["abstract_deadline"] == "2027-01-31" and out["venue_name"] == "Postillion Rotterdam"
    row = {"id": 2675, "source_id": 60, "conference_name": "Identifying a path towards implementation",
           "start_date": "2027-05-27", "end_date": "2027-05-28", "source_url": SEMINAR_URL}
    ctx = dc.ContractContext(source_id=60, writer="scraper", today="2026-12-22", society_tokens={"ers"},
                             corpus=scraper._evidence_corpus(SEMINAR, SEMINAR_URL, SEMINAR_URL, [], out["_evidence_texts"]))
    assert len(dc.check_tiers(out["pricing_tiers"], row, ctx).kept) == 1


@pytest.mark.parametrize("line, want", [
    ("Fees: Free for ERS members / \u20ac10 for non-members", [("ERS members", 0.0), ("Non-members", 10.0)]),
    ("Fees: Free for ERS members and non-members", [("Registration \u00b7 Free", 0.0)]),
    ("Fees: Free for ERS members / price to be announced", []),           # one part unread: nothing, never half a line
])
def test_webinar_fee_line(line, want):
    assert [(t["tier_label"], t["price_gbp"]) for t in E.webinar_fee_tiers(["Online", line])] == want


@pytest.mark.parametrize("lines, free", [
    (["Attendance is free but registration in advance is required."], True),
    (["Registration for this workshop is free."], True), (["2 February, 2027 | Free online event"], True),
    (["Attendance is free for ERS members."], False), (["non-members will need to create a free myERS account"], False),
    (["Attendance is free of charge.", "Networking dinner \u20ac50"], False),
])
def test_free_event_sentence(lines, free):
    assert bool(E.free_event_sentence(lines)) is free


@pytest.mark.parametrize("line, want", [
    ("Abstract submission for the ERS Lung Science Conference 2027 is now closed.", (False, None)),
    ("Abstract submissions for this event are now closed. Please note that abstract submissions are linked.", (False, None)),
    ("Abstract submission for X is open. The deadline to submit is 15 January, 2027.", (True, "2027-01-15")),
    ("Abstract submission for X is open. The deadline to submit is 15 December, 2026.", (False, "2026-12-15")),
    ("Changes to the abstract title will not be accepted after the deadline.", None),
])
def test_abstract_call(line, want):
    got = E.abstract_call([line], today=date(2026, 12, 22))
    assert (got[:2] if got else None) == want


def test_year_in_review_names_the_year_reviewed_not_the_edition():
    assert dc.edition_years("Respiratory infections: year in review 2026") == set()
    assert dc.edition_years("ERS Congress 2026") == {2026}


def test_an_open_call_replaces_a_stored_closed_note(ers):
    """#2675: stored "Abstract submission — closed"; an empty note never overwrites it, so an open call writes its own."""
    page = "<title>Seminar</title><h1>Seminar</h1><p>You may upload your abstract via the following link by the registration " \
           "deadline (31 January, 2099): https://x.example</p>"
    out = ers(page, "https://www.ersnet.org/events/seminar/", "Seminar", "2099-05-01", "2099-05-02")
    assert (out["abstract_open"], out["abstract_deadline"]) == (True, "2099-01-31")
    assert out["abstract_deadline_note"] == "Abstract submission — see page for submission date"
