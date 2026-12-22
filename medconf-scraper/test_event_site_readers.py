"""Readers that open the event's own congress site: ASN (112) between two editions, ESE (163) and EADV (81) fees. The markup is
cut from the live pages of 22 Dec 2026; the pages behind a link are served from the SITE dictionaries below."""
import datetime as dt
from types import SimpleNamespace

import pytest

import data_contract as dc
import evidence
import llm_agent
from extractors import asn_online, eadv, ese_hormones, event_site as S, single_congress
from extractors.pricing_maps import map_for


class Day(dt.date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 22)


@pytest.fixture(autouse=True)
def on_22_december(monkeypatch):
    for mod in (asn_online, eadv, ese_hormones, single_congress):
        monkeypatch.setattr(mod, "date", Day)


def rows(tiers):
    return [(t["tier_label"], t["price_gbp"], t["currency"], t["early_bird_deadline"]) for t in tiers]


def serve(monkeypatch, site):
    monkeypatch.setattr(S, "get", lambda url, browser=None: site.get(url))


# ---- ticket tables ----------------------------------------------------------------------------------------------------
ESPD = """<h3>Registration Fees</h3><table><tbody><tr><td><strong>Fee (In-person &amp; Virtual)</strong></td>
<td><strong>Early Registration</strong><br><span>by 4 March 2027</span></td><td><strong>Standard Registration</strong><br>by 6 May 2027</td>
<td><strong>Onsite Registration</strong><br>from 7 May 2027</td></tr>
<tr><td>ESPD Member*</td><td>\u20ac 480,00</td><td>\u20ac 580,00</td><td>\u20ac 630,00</td></tr>
<tr><td>Non-Member</td><td>\u20ac 590,00</td><td>\u20ac 700,00</td><td>\u20ac 750,00</td></tr>
<tr><td>Accompanying Person</td><td>\u20ac 100,00</td><td>\u20ac 100,00</td><td>\u20ac 100,00</td></tr></tbody></table>"""


def test_ticket_table_with_dated_columns():
    read = S.fee_tables(ESPD, dt.date(2027, 5, 13))
    assert read.state == S.OK
    assert rows(read.tiers) == [
        ("ESPD Member \u00b7 Early registration", 480.0, "EUR", "2027-03-04"), ("ESPD Member \u00b7 Standard registration", 580.0, "EUR", None),
        ("ESPD Member \u00b7 Onsite registration", 630.0, "EUR", None), ("Non-Member \u00b7 Early registration", 590.0, "EUR", "2027-03-04"),
        ("Non-Member \u00b7 Standard registration", 700.0, "EUR", None), ("Non-Member \u00b7 Onsite registration", 750.0, "EUR", None)]


def test_last_editions_table_gives_no_prices():
    old = ESPD.replace("2027", "2025")
    assert S.fee_tables(old, dt.date(2027, 5, 13)) == S.FeeRead([], S.OTHER_EDITION)


def test_a_broken_price_cell_refuses_the_table():
    assert S.fee_tables(ESPD.replace("\u20ac 580,00", "\u20ac 580,00 / \u20ac 600,00"), dt.date(2027, 5, 13)).tiers == []


def test_page_that_never_names_the_year_is_undated():
    page = "<p>Members \u20ac100</p><table><tr><td>Type</td><td>Price</td></tr><tr><td>Member</td><td>\u20ac100</td></tr></table>"
    assert S.read_pages([("https://x.org/registration", page)], dt.date(2027, 5, 1)).state == S.UNDATED


@pytest.mark.parametrize("state,tiers,only,none,discovery", [
    (S.OK, [{"tier_label": "Member"}], True, False, True), (S.OTHER_EDITION, [], False, True, False),
    (S.UNDATED, [], True, False, False), (S.NONE, [], False, False, True)])
def test_what_the_shared_steps_may_still_do(state, tiers, only, none, discovery):
    reader = eadv.EadvExtractor({"id": 81})
    S.own_verdict(reader, S.FeeRead(tiers, state))
    pmap = map_for(81, reader)
    assert (pmap is None) == only
    assert bool(pmap is not None and pmap.location == "none") == none
    assert reader.DISCOVERY_ENABLED is discovery


def test_other_sources_keep_their_map():
    assert map_for(60, SimpleNamespace(PRICING_MAP=None)) is map_for(60)
    assert map_for(60) is not None


# ---- price table published as a picture -------------------------------------------------------------------------------
def words(*items):
    out = []
    for text, x, y in items:
        for k, w in enumerate(text.split()):
            out.append({"text": w, "conf": 95.0, "left": x + 60 * k - 20, "width": 40, "x": x + 60 * k, "y": y, "h": 40})
    return out


PICTURE = words(("CATEGORY", 300, 100), ("EARLY BIRD FEE", 900, 80), ("until 10 March 2027", 900, 140), ("STANDARD FEE", 1400, 80),
                ("from 11 March 2027", 1400, 140), ("IDS MEMBER", 300, 300), ("550\u20ac", 960, 300), ("650\u20ac", 1460, 300),
                ("NON MEMBER", 300, 450), ("700\u20ac", 960, 450), ("800\u20ac", 1460, 450), ("PARAMEDIC", 300, 590),
                ("Nurse, podiatrist", 300, 640), ("250\u20ac", 960, 600), ("300\u20ac", 1460, 600), ("GALA DINNER", 300, 750),
                ("80\u20ac", 960, 750), ("80\u20ac", 1460, 750))


def test_picture_table():
    read = S.picture_table(PICTURE, dt.date(2027, 5, 12))
    assert rows(read.tiers) == [
        ("IDS member \u00b7 Early bird", 550.0, "EUR", "2027-03-10"), ("IDS member \u00b7 Standard", 650.0, "EUR", None),
        ("Non member \u00b7 Early bird", 700.0, "EUR", "2027-03-10"), ("Non member \u00b7 Standard", 800.0, "EUR", None),
        ("Paramedic \u00b7 Early bird", 250.0, "EUR", "2027-03-10"), ("Paramedic \u00b7 Standard", 300.0, "EUR", None)]


def test_picture_table_with_a_missed_or_unsure_price_is_refused():
    assert S.picture_table([w for w in PICTURE if w["text"] != "700\u20ac"], dt.date(2027, 5, 12)) == S.FeeRead([], S.UNCLEAR)
    unsure = [dict(w, conf=30.0) if w["text"] == "700\u20ac" else w for w in PICTURE]
    assert S.picture_table(unsure, dt.date(2027, 5, 12)) == S.FeeRead([], S.UNCLEAR)


# ---- EADV -------------------------------------------------------------------------------------------------------------
def tab(who, *periods, ways=("on site attendance", "on site attendance + media library access")):
    out = [who]
    for k, (when, amounts) in enumerate(zip(("Early Bird", "Regular Period", "Late/On-site Fee"), periods)):
        out.append(when)
        for way, a in zip(ways, amounts):
            out += ([way] if k == 0 else []) + [f"{a},00 \u20ac"]
    return out


EHSF = (["Registration Fees", "Early Bird Fee Deadline: December 6, 2026", "Regular Fee Deadline: January 20, 2027"]
        + tab("Member (EHSF/EADV)", (200, 260), (260, 320), (320, 380)) + tab("PhD (non-physician) Students b)", (100, 160), (150, 200), (200, 250))
        + tab("Patients a)", (300,), (300,), (300,), ways=("on site attendance",)) + tab("Press b)", (0, 80), (0, 80), (0, 80)))


def test_tabbed_fees():
    read = eadv.tabbed_fees(EHSF, dt.date(2027, 2, 3))
    got = rows(read.tiers)
    assert len(got) == 15 and not any("Press" in g[0] for g in got)
    assert got[:3] == [("Member (EHSF/EADV) \u00b7 On site attendance \u00b7 Early bird", 200.0, "EUR", "2026-12-06"),
                       ("Member (EHSF/EADV) \u00b7 On site attendance + media library access \u00b7 Early bird", 260.0, "EUR", "2026-12-06"),
                       ("Member (EHSF/EADV) \u00b7 On site attendance \u00b7 Regular", 260.0, "EUR", None)]
    assert ("PhD (non-physician) Students \u00b7 On site attendance \u00b7 Late / on-site", 200.0, "EUR", None) in got


def test_tabbed_fees_refuses_a_missing_price():
    short = list(EHSF)
    short.remove("320,00 \u20ac")
    assert eadv.tabbed_fees(short, dt.date(2027, 2, 3)) == S.FeeRead([], S.UNCLEAR)


def eadv_detail(monkeypatch, site, base, start, end, title="Congress", city="Bucharest", region="Romania", **shell):
    serve(monkeypatch, site)
    monkeypatch.setattr(eadv, "fetch_html", lambda *a, **k: None)
    reader = eadv.EadvExtractor({"id": 81})
    sh = {"title": title, "booking_url": base, "start_date": start, "end_date": end, "city": city, "region": region, "_partner": True, **shell}
    return reader, reader.detail_from_html(site[base], sh, None)


def test_partner_congress_fees_come_from_its_registration_page(monkeypatch):
    base = "https://www.espd.info/espd2027"
    site = {base: '<h1>ESPD 2027</h1><a href="/espd2027/registration">Registration</a>', "https://www.espd.info/espd2027/registration": ESPD}
    reader, out = eadv_detail(monkeypatch, site, base, "2027-05-13", "2027-05-15")
    assert len(out["pricing_tiers"]) == 6 and reader.PRICING_READER_ONLY
    ctx = dc.ContractContext(source_id=81, writer="scraper", corpus=[
        evidence.EvidenceText(e["url"], e["identity"], e["kind"], e["text"]) for e in out["_evidence_texts"]])
    kept = dc.check_tiers(out["pricing_tiers"], {"conference_name": "26th ESPD Congress", "start_date": "2027-05-13", "source_url": base}, ctx)
    assert len(kept.kept) == 6 and not kept.rejected


def test_partner_congress_still_showing_last_time(monkeypatch):
    base = "https://www.espd.info/espd2027"
    site = {base: '<h1>ESPD 2027</h1><a href="/espd2027/registration">Registration</a>',
            "https://www.espd.info/espd2027/registration": "<p>Rates for 2027 will be announced</p>" + ESPD.replace("2027", "2024")}
    reader, out = eadv_detail(monkeypatch, site, base, "2027-05-13", "2027-05-15")
    assert "pricing_tiers" not in out and map_for(81, reader).location == "none" and not reader.DISCOVERY_ENABLED


def test_a_copied_card_title_is_replaced_by_the_sites_own(monkeypatch):
    base = "https://esdrmeeting.org/"
    site = {base: "<p>56th ANNUAL</p><p>ESDR MEETING</p><p>1-4 September 2027</p>"}
    _r, out = eadv_detail(monkeypatch, site, base, "2027-09-01", "2027-09-04", title="26th World Congress of Dermatology", _title_in_doubt=True)
    assert out["conference_name"] == "56th Annual ESDR Meeting"
    _r, out = eadv_detail(monkeypatch, site, base, "2027-09-01", "2027-09-04", title="26th World Congress of Dermatology")
    assert out["conference_name"] == "26th World Congress of Dermatology"


def test_ticket_deadlines():
    lines = ["Registration deadlines", "Full and 1-Day Ticket", "07 Apr 2027", "23:59 CEST", "Virtual Ticket", "21 Jul 2027"]
    assert eadv.ticket_deadlines(lines) == {"full": "2027-04-07", "1-day": "2027-04-07", "virtual": "2027-07-21"}


# ---- ESE --------------------------------------------------------------------------------------------------------------
def ese_detail(monkeypatch, body, title, start="2027-05-08", end="2027-05-11", place="Basel, Switzerland", site=None):
    serve(monkeypatch, site or {})
    url = "https://www.ese-hormones.org/education-and-training/events-key-dates/x/"
    page = SimpleNamespace(content=lambda: f"<h1>{title}</h1>{body}<footer></footer>")
    reader = ese_hormones.EseHormonesExtractor({"id": 163})
    return reader, reader.extract_detail(page, {"title": title, "booking_url": url, "start_date": start, "end_date": end, "venue_raw": place}, None)


def test_ese_congress_tabs(monkeypatch):
    ece = "https://www.ese-hormones.org/education-and-training/european-congress-of-endocrinology/ece-2027/"
    site = {ece + "registration/": """<h1>Registration Fees</h1><table><tr><th>Registration type</th><th>In-person Super Early Bird (until 23:59 CET,
            6 April 2027)</th><th>In-person Standard (22 April\u201311 May 2027)</th><th>ECE@Home Standard (22 April\u201311 May 2027)</th></tr>
            <tr><td><p>ESE Member</p></td><td>\u20ac655</td><td>\u20ac935</td><td>\u20ac680</td></tr></table>""",
            ece + "abstracts-and-posters/": "<p>Abstract submission deadline - Wednesday 20 January 2027 (23:59 CET)</p>",
            ece + "general-information/venue-and-travel/": "<h2>Venue</h2><p>ECE 2027 will take place at the Messe and Congress Center Basel.</p>"}
    _r, out = ese_detail(monkeypatch, f'<p>Save the date.</p><a href="{ece}">Visit</a>', "European Congress of Endocrinology (ECE) 2027", site=site)
    assert rows(out["pricing_tiers"])[0][1:] == (655.0, "EUR", "2027-04-06") and len(out["pricing_tiers"]) == 3
    assert (out["abstract_open"], out["abstract_deadline"]) == (True, "2027-01-20")
    assert out["venue_name"] == "Messe and Congress Center Basel" and out["event_format"] == "hybrid" and "event_format" in out["_evidence"]


def test_ese_fee_lines_and_early_bird_is_no_abstract_deadline(monkeypatch):
    body = """<p>Early Bird Deadline (until Monday 4 January 2027 23:59 CET)</p><p>ESE Member: \u20ac145</p><p>Non-Member: \u20ac210</p>
    <p>After Early Bird Deadline (from Tuesday 5 January 2027 00:01 CET onwards)</p><p>ESE Member: \u20ac210</p><p>Non-Member: \u20ac265</p>"""
    reader, out = ese_detail(monkeypatch, body, "ESE Clinical Update 2027")
    assert rows(out["pricing_tiers"]) == [
        ("ESE Member \u00b7 Early bird", 145.0, "EUR", "2027-01-04"), ("Non-Member \u00b7 Early bird", 210.0, "EUR", "2027-01-04"),
        ("ESE Member \u00b7 After early bird", 210.0, "EUR", None), ("Non-Member \u00b7 After early bird", 265.0, "EUR", None)]
    assert not out.get("abstract_deadline") and reader.OWN_ABSTRACT_VERDICT
    agent = SimpleNamespace(extractor=reader, browser=SimpleNamespace(get_page_text=lambda: pytest.fail("the page must not be classified")))
    merged = dict(out)
    llm_agent.AgentLoop._ensure_submission_info(agent, merged, "https://x")
    assert not merged.get("abstract_deadline")


def test_ese_course_on_the_organisers_site(monkeypatch):
    table = """<p>Course dates 2027</p><p>Early Registration Deadline: February 28, 2027</p><table><tr><th>Role</th><th>Course Fee</th>
    <th>Early Registration Course Fee</th></tr><tr><th>Physician (MD/DO)</th><td>$1,350</td><td>$1,250</td></tr>
    <tr><th>PA</th><td>$1,150</td><td>$1,050</td></tr></table>"""
    body = '<p>This five-day course provides an update for endocrinologists.</p><a href="https://learn.example.edu/endocrinology">Find out more</a>'
    _r, out = ese_detail(monkeypatch, body, "Clinical Endocrinology 2027", "2027-04-05", "2027-04-09", "Online",
                         {"https://learn.example.edu/endocrinology": table})
    assert rows(out["pricing_tiers"]) == [
        ("Physician (MD/DO)", 1350.0, "USD", None), ("Physician (MD/DO) \u00b7 Early registration", 1250.0, "USD", "2027-02-28"),
        ("PA (physician assistant)", 1150.0, "USD", None), ("PA (physician assistant) \u00b7 Early registration", 1050.0, "USD", "2027-02-28")]
    assert out["event_type"] == "course" and "event_type" in out["_evidence"]


def test_ese_call_that_opens_later_is_not_open(monkeypatch):
    said = "Poster title submissions will open in January 2027."
    body = f"<p>Summer School 2027 for early career endocrinologists.</p><p>{said}</p>"
    _r, out = ese_detail(monkeypatch, body, "ESE Summer School 2027", "2027-08-30", "2027-09-03", "Innsbruck, Austria")
    assert out["abstract_open"] is False and out["abstract_deadline_note"] == "Poster title submissions open in January 2027"

    def write(texts):
        ctx = dc.ContractContext(source_id=163, writer="scraper", corpus=[evidence.EvidenceText("https://x", "own_page", kind, t) for kind, t in texts])
        stored = {"conference_name": "ESE Summer School 2027", "start_date": "2027-08-30", "abstract_open": True}
        return dc.check_conference({"abstract_open": False}, stored, ctx).row.get("abstract_open")
    page = ("page", "ESE Summer School 2027\n" + "The ESE Summer School 2027 is a course for early career endocrinologists in Innsbruck.\n" * 6)
    assert write([page] + [(e["kind"], e["text"]) for e in out["_evidence_texts"]]) is False
    assert write([page]) is not False                                  # no line handed over: the stored value stays


def test_ese_organiser_page_that_first_asks_who_you_are(monkeypatch):
    org = "https://ssbh2027.example.org/"
    menu = '<a href="/registration/index.php">How to Register</a><a href="/registration/registration.php">Registration</a>'
    site = {org: "<p>KSBMR 2027</p>" + menu, org + "registration/registration.php": "<p>Log in to register</p>" + menu,
            org + "registration/index.php": menu + '<a href="/registration/how.php?lang=KOR">\uad6d\ub0b4\ub4f1\ub85d</a>'
                                                   '<a href="/registration/how.php?lang=ENG">International</a>',
            org + "registration/how.php?lang=ENG": """<p>KSBMR 2027</p><table><tr><th>Category</th><th>Pre-registration (by April 30, 2027)</th>
            <th>On-site registration</th></tr><tr><td>Professor</td><td>USD 150</td><td>USD 180</td></tr></table>"""}
    _r, out = ese_detail(monkeypatch, f'<p>KSBMR 2027</p><a href="{org}">Find out more</a>', "KSBMR 2027", "2027-05-27", "2027-05-29", None, site)
    assert rows(out["pricing_tiers"]) == [("Professor \u00b7 Pre-registration", 150.0, "USD", "2027-04-30"),
                                          ("Professor \u00b7 On-site registration", 180.0, "USD", None)]


def test_ese_banner_place():
    got = ese_hormones.banner_place("The 39th Annual Meeting (KSBMR 2027) May 27\u201329, 2027 | Grand Walkerhill Seoul, Korea")
    assert got == {"event_format": "in_person", "venue_name": "Grand Walkerhill Seoul", "city": "Seoul", "region": "South Korea"}


# ---- ASN --------------------------------------------------------------------------------------------------------------
KW = """<title>Kidney Week</title><h1>Kidney Week 2026</h1><p>Thank you for joining Kidney Week 2026 in Denver, CO.</p>
<p>Certificates can be claimed until January 31, 2027.</p>
<p>Kidney Week 2027 will be held October 27-31, 2027 at the San Diego Convention Center in San Diego, CA.</p>
<a href="/education/kidneyweek/2026/register-overview.aspx">Register</a><a href="/education/kidneyweek/2026/important-dates.aspx">Dates</a>"""


def test_asn_between_editions(monkeypatch):
    url = "https://www.asn-online.org/education/kidneyweek/"
    reader = asn_online.AsnOnlineExtractor({"id": 112})
    ed = reader._edition_from(url, KW)
    assert (ed["start"], ed["end"], ed["year"]) == ("2027-10-27", "2027-10-31", 2027)
    monkeypatch.setattr(single_congress, "fetch_html", lambda u, **k: pytest.fail(f"last edition's page opened: {u}"))
    out = reader.detail_from_html(KW, url, {"title": "ASN Kidney Week 2027", "booking_url": url, "start_date": ed["start"], "end_date": ed["end"],
                                            "edition_year": 2027}, None)
    assert (out["venue_name"], out["city"], out["region"]) == ("San Diego Convention Center", "San Diego", "United States")
    assert not out.get("pricing_tiers") and not out.get("abstract_deadline") and out["abstract_open"] is False
    assert map_for(112, reader).location == "none" and reader.DISCOVERY_ENABLED is False


def test_asn_a_single_date_is_no_kidney_week():
    page = "<p>Kidney Week 2027</p><p>Certificates can be claimed until January 31, 2027.</p>"
    assert asn_online.AsnOnlineExtractor({"id": 112})._edition_from("https://www.asn-online.org/education/kidneyweek/", page) is None
