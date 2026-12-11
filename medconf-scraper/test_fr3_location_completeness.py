"""FR3 / FR3-b (owner review 2026-12-11): never replace a more complete stored venue / city with a less complete one -
unless the page shows a different place. FR3-b (blind review): the stored value is kept only when tonight's own page still
prints its extra words beside the incoming value and no page line resolves the incoming value to another place.

"Never replace a more complete stored venue/city with a less complete one (ESC "European Heart House, Sophia Antipolis" ->
"Sophia Antipolis"; BSR "Newcastle upon Tyne" -> "Newcastle"; ESP HQ -> street only). Keep the fuller value unless the page
shows a different place."

Every case goes through the real write gate the scraper uses (database.update_conference, contract ON, the location
normaliser and data_contract.check_conference included) against the in-memory Supabase stand-in - never the real database.
KEEP: the stored value stays, nothing is copied to data_quarantine for that field, the proposal is counted / logged
`kept_more_complete`. REPLACE: the new value lands exactly as before this rule.
"""
import logging
from datetime import date

import pytest

import data_contract as dc
import database
from evidence import EvidenceText as E
from test_database_contract import install

TODAY = date(2026, 12, 11)
KMC = getattr(dc, "KEPT_MORE_COMPLETE", "kept_more_complete")    # the reason code (red run: before it existed)
FILLER = ("About this meeting\nThe programme brings together clinicians, trainees and allied professionals for two days of "
          "plenary lectures, case-based workshops and small-group sessions led by the faculty and invited speakers, with "
          "time for discussion, networking and poster presentations throughout both days of the meeting.\n")


def _page(title, url, venue_line, date_line="Date: 21 - 22 January 2027"):
    return E(url, "own_page", "page", f"{title}\n{date_line}\n{venue_line}\n{FILLER}")


def _ctx(source_id, page):
    return dc.ContractContext(source_id, "scraper", today=TODAY, corpus=[page])


def _row(**kw):
    base = {"id": 1, "archived": False, "is_on_demand": False, "event_format": "in_person", "event_type": "conference",
            "start_date": "2027-01-21", "end_date": "2027-01-22", "region": None}
    base.update(kw)
    return base


def _write(monkeypatch, row, change, page):
    monkeypatch.setenv(dc.ENV_SWITCH, "all")
    sb = install(monkeypatch, conferences=[dict(row)], data_quarantine=[])
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": True, "course_sessions": True})   # as in production
    database.update_conference(row["id"], dict(change), ctx=_ctx(row["source_id"], page), existing=dict(row))
    return sb, sb.tables["conferences"][0]


def _copies(sb, field):
    return [q for q in sb.tables.get("data_quarantine", []) if q.get("field") == field]


def _kept(sb, stored, field, value, source_id, caplog):
    assert stored[field] == value, f"{field}: stored {value!r} was replaced by {stored[field]!r}"
    assert _copies(sb, field) == []                                   # nothing removed -> no holding copy
    assert database.contract_stats().get(source_id, {}).get(KMC) == 1
    assert any(KMC in r.getMessage() and f".{field}" in r.getMessage() for r in caplog.records)


# ============================================================================== KEEP: the page still prints the fuller value

ESC_URL = "https://www.escardio.org/Congresses-Events/ACNAP-Congress"
ESC_LINE = "The congress is held at the European Heart House in Sophia Antipolis, France.\nVenue: Sophia Antipolis"


def _esc_row(venue="European Heart House"):
    return _row(id=1812, source_id=36, conference_name="ACNAP 2027", source_url=ESC_URL, venue_name=venue,
                city="Sophia Antipolis", country="France")


def test_1_esc_heart_house_is_not_replaced_by_the_bare_town(monkeypatch, caplog):
    page = _page("ACNAP 2027", ESC_URL, ESC_LINE, "Date: 11 - 12 June 2027")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, _esc_row(), {"venue_name": "Sophia Antipolis"}, page)
    _kept(sb, stored, "venue_name", "European Heart House", 36, caplog)
    assert stored["city"] == "Sophia Antipolis"


def test_1b_esc_word_subset_form_is_kept_when_the_page_prints_it(monkeypatch, caplog):
    page = _page("ACNAP 2027", ESC_URL, ESC_LINE, "Date: 11 - 12 June 2027")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, _esc_row("the European Heart House in Sophia Antipolis"),
                            {"venue_name": "Sophia Antipolis"}, page)
    _kept(sb, stored, "venue_name", "the European Heart House in Sophia Antipolis", 36, caplog)


BSR_URL = "https://www.bsr.org.uk/events/paediatric-trainees-annual-meeting"


def _bsr_row():
    return _row(id=3272, source_id=127, conference_name="Paediatric trainees annual meeting", event_type="course",
                source_url=BSR_URL, venue_name="Crowne Plaza Newcastle", city="Newcastle upon Tyne", country="United Kingdom")


def test_2_bsr_newcastle_upon_tyne_is_not_replaced_by_newcastle(monkeypatch, caplog):
    page = _page("Paediatric trainees annual meeting", BSR_URL,
                 "Venue: Crowne Plaza Newcastle, Stephenson Quarter, Newcastle upon Tyne NE1 3SA")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, _bsr_row(), {"city": "Newcastle"}, page)
    _kept(sb, stored, "city", "Newcastle upon Tyne", 127, caplog)
    assert stored["venue_name"] == "Crowne Plaza Newcastle" and stored.get("country") == "United Kingdom"
    assert stored.get("region") in (None, "North East")               # the region never follows the refused 'Newcastle'


ESP_URL = "https://www.esp-pathology.org/education/escop-perinatal"
ESP_STORED = "European Society of Pathology Headquarters, Brussels"


def _esp_row():
    return _row(id=2172, source_id=49, conference_name="EScoP Course on Perinatal Pathology", event_type="course",
                source_url=ESP_URL, venue_name=ESP_STORED, city="Brussels", country="Belgium")


def test_3_esp_headquarters_is_not_replaced_by_a_street_fragment(monkeypatch, caplog):
    page = _page("EScoP Course on Perinatal Pathology", ESP_URL,
                 "Venue: European Society of Pathology Headquarters, Sq. de Meeûs 18, 1000 Brussels, Belgium",
                 "Date: 9 - 11 December 2026")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, _esp_row(), {"venue_name": "Sq. de Meeûs 18"}, page)
    _kept(sb, stored, "venue_name", ESP_STORED, 49, caplog)
    assert stored["city"] == "Brussels"


def test_a_kept_value_is_then_judged_by_the_evidence_rules(monkeypatch, caplog):
    # the kept stored value is evidenced from tonight's page, or flagged stored_value_kept_unconfirmed - never silently kept
    page = _page("ACNAP 2027", ESC_URL, ESC_LINE, "Date: 11 - 12 June 2027")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, _esc_row(), {"venue_name": "Sophia Antipolis"}, page)
    flags = [f for f in sb.tables.get(database.CONTRACT_FLAGS_TABLE, []) if f.get("field") == "venue_name"]
    evidenced = "venue_name" in (stored.get("field_evidence") or {})
    assert evidenced != bool(flags)
    assert not flags or flags[0]["reason_code"] == dc.STORED_VALUE_KEPT_UNCONFIRMED


# ============================================================================== REPLACE: the page does not print the fuller value

def test_converse_fuller_stored_value_not_on_the_page_is_replaced(monkeypatch):
    page = _page("ACNAP 2027", ESC_URL, "Venue: Sophia Antipolis, France", "Date: 11 - 12 June 2027")
    sb, stored = _write(monkeypatch, _esc_row(), {"venue_name": "Sophia Antipolis"}, page)
    assert stored["venue_name"] == "Sophia Antipolis"
    assert [q["reason_code"] for q in _copies(sb, "venue_name")] == ["replaced"]
    assert KMC not in database.contract_stats().get(36, {})


def test_converse_bsr_newcastle_without_tyne_on_the_page_is_replaced(monkeypatch):
    page = _page("Paediatric trainees annual meeting", BSR_URL, "Venue: Crowne Plaza Newcastle, Newcastle")
    sb, stored = _write(monkeypatch, _bsr_row(), {"city": "Newcastle"}, page)
    assert stored["city"] == "Newcastle"
    assert [q["reason_code"] for q in _copies(sb, "city")] == ["replaced"]


# H1 (blind review): junk stored values are not "fuller" - even when the page prints the junk beside the new value
@pytest.mark.parametrize("stored_venue,new_venue,city,lines", [
    ("Venue Accommodation Travel Contact Us Manchester Central", "Manchester Central", "Manchester",
     "Venue Accommodation Travel Contact Us Manchester Central\nVenue: Manchester Central, Manchester"),
    ("Please note the venue for this meeting is the ICC Birmingham and parking is limited", "ICC Birmingham", "Birmingham",
     "Please note the venue for this meeting is the ICC Birmingham and parking is limited\nVenue: ICC Birmingham, Birmingham"),
])
def test_h1_junk_stored_venue_is_replaced(monkeypatch, stored_venue, new_venue, city, lines):
    url = "https://x.org/annual-meeting-2027"
    row = _row(id=50, source_id=3, conference_name="Annual Meeting 2027", source_url=url, venue_name=stored_venue, city=city,
               country="United Kingdom")
    sb, stored = _write(monkeypatch, row, {"venue_name": new_venue}, _page("Annual Meeting 2027", url, lines))
    assert stored["venue_name"] == new_venue
    assert [q["reason_code"] for q in _copies(sb, "venue_name")] == ["replaced"]


# H1: real moves to a venue whose name nests in the old one
@pytest.mark.parametrize("stored_venue,new_venue,city", [
    ("Leeds Beckett University", "University of Leeds", "Leeds"),
    ("Edinburgh International Conference Centre", "Edinburgh Conference Centre", "Edinburgh"),
    ("University College London", "University of London", "London"),
])
def test_h1_real_moves_are_replaced(monkeypatch, stored_venue, new_venue, city):
    url = "https://x.org/annual-meeting-2027"
    row = _row(id=51, source_id=3, conference_name="Annual Meeting 2027", source_url=url, venue_name=stored_venue, city=city,
               country="United Kingdom")
    page = _page("Annual Meeting 2027", url, f"Venue: {new_venue}, {city}")
    sb, stored = _write(monkeypatch, row, {"venue_name": new_venue}, page)
    assert stored["venue_name"] == new_venue
    assert [q["reason_code"] for q in _copies(sb, "venue_name")] == ["replaced"]


# H2 (blind review): the page places the shorter city elsewhere - the country / region comes from the page line, not the patch
@pytest.mark.parametrize("stored_city,region,country,new_city,line", [
    ("Newcastle upon Tyne", None, "United Kingdom", "Newcastle", "Location: Newcastle, New South Wales, Australia"),
    ("Cambridge, Massachusetts", "Massachusetts", "United States", "Cambridge", "Location: Cambridge, United Kingdom"),
    ("Perth, Western Australia", "Western Australia", "Australia", "Perth", "Location: Perth, Scotland"),
    ("Newcastle-under-Lyme", "West Midlands", "United Kingdom", "Newcastle", "Location: Newcastle, Tyne and Wear"),
    ("Sutton Coldfield", "West Midlands", "United Kingdom", "Sutton", "Location: Sutton, Surrey"),
])
def test_h2_page_shows_a_different_place_so_the_city_is_replaced(monkeypatch, stored_city, region, country, new_city, line):
    url = "https://x.org/asm-2027"
    row = _row(id=52, source_id=3, conference_name="Annual Scientific Meeting 2027", source_url=url, venue_name=None,
               city=stored_city, region=region, country=country)
    sb, stored = _write(monkeypatch, row, {"city": new_city}, _page("Annual Scientific Meeting 2027", url, line))
    assert stored["city"] == new_city
    assert [q["reason_code"] for q in _copies(sb, "city")] == ["replaced"]
    assert KMC not in database.contract_stats().get(3, {})


def test_h2_a_line_placing_the_shorter_city_elsewhere_wins_over_a_supporting_line(monkeypatch):
    # one line prints 'Newcastle upon Tyne' (the organiser's office), the venue line places 'Newcastle' in Australia
    url = "https://x.org/asm-2027"
    row = _row(id=53, source_id=3, conference_name="Annual Scientific Meeting 2027", source_url=url, venue_name=None,
               city="Newcastle upon Tyne", region=None, country="United Kingdom")
    lines = "Organised by colleagues from Newcastle upon Tyne\nLocation: Newcastle, New South Wales, Australia"
    sb, stored = _write(monkeypatch, row, {"city": "Newcastle"}, _page("Annual Scientific Meeting 2027", url, lines))
    assert stored["city"] == "Newcastle"


@pytest.mark.xfail(strict=True, reason="out of FR3's write set: database.update_conference runs location.normalise on the "
                   "merged row BEFORE the contract, and its Newcastle rule reads the STORED region 'North East' as Tyneside "
                   "evidence, rewriting the proposed 'Newcastle' to 'Newcastle upon Tyne' (no change reaches the contract)")
def test_h2_newcastle_nsw_with_a_stored_north_east_region_known_gap(monkeypatch):
    url = "https://x.org/asm-2027"
    row = _row(id=54, source_id=3, conference_name="Annual Scientific Meeting 2027", source_url=url, venue_name=None,
               city="Newcastle upon Tyne", region="North East", country="United Kingdom")
    page = _page("Annual Scientific Meeting 2027", url, "Location: Newcastle, New South Wales, Australia")
    sb, stored = _write(monkeypatch, row, {"city": "Newcastle"}, page)
    assert stored["city"] == "Newcastle"


def test_no_page_text_keeps_todays_behaviour(monkeypatch):
    # no own_page / strong text: this rule keeps nothing; the unevidenced new value is refused by NO_EVIDENCE as before
    row = _esc_row()
    monkeypatch.setenv(dc.ENV_SWITCH, "all")
    sb = install(monkeypatch, conferences=[dict(row)], data_quarantine=[])
    database.update_conference(row["id"], {"venue_name": "Sophia Antipolis"},
                               ctx=dc.ContractContext(36, "scraper", today=TODAY, corpus=[]), existing=dict(row))
    assert sb.tables["conferences"][0]["venue_name"] == "European Heart House"
    assert KMC not in database.contract_stats().get(36, {})


# ============================================================================== REPLACE: a different place / a fuller value (as before)

def test_4_sabcs_kettering_to_san_antonio_is_replaced(monkeypatch):
    url = "https://www.sabcs.org/"
    row = _row(id=40, source_id=20, conference_name="San Antonio Breast Cancer Symposium 2027", source_url=url,
               venue_name=None, city="Kettering", country="United Kingdom")
    page = _page("San Antonio Breast Cancer Symposium 2027", url, "Location: San Antonio, Texas", "Date: 7 - 10 December 2027")
    sb, stored = _write(monkeypatch, row, {"city": "San Antonio"}, page)
    assert stored["city"] == "San Antonio" and stored.get("country") == "United States"
    assert [q["reason_code"] for q in _copies(sb, "city")] == ["replaced"]


def test_5_rcpath_glasgow_to_manchester_is_replaced(monkeypatch):
    url = "https://www.rcpath.org/event/autumn-meeting.html"
    row = _row(id=41, source_id=26, conference_name="RCPath Autumn Meeting", source_url=url, venue_name=None,
               city="Glasgow", country="United Kingdom")
    page = _page("RCPath Autumn Meeting", url, "Location: Manchester")
    sb, stored = _write(monkeypatch, row, {"city": "Manchester"}, page)
    assert stored["city"] == "Manchester"
    assert [q["reason_code"] for q in _copies(sb, "city")] == ["replaced"]


def test_6_a_different_named_venue_in_the_same_city_is_replaced(monkeypatch):
    url = "https://x.org/expo-2027"
    row = _row(id=42, source_id=3, conference_name="Clinical Expo 2027", source_url=url, venue_name="ExCeL London",
               city="London", country="United Kingdom")
    page = _page("Clinical Expo 2027", url, "Venue: Olympia London, London")
    sb, stored = _write(monkeypatch, row, {"venue_name": "Olympia London"}, page)
    assert stored["venue_name"] == "Olympia London"
    assert [q["reason_code"] for q in _copies(sb, "venue_name")] == ["replaced"]


def test_7_a_bare_city_venue_is_replaced_by_the_full_venue(monkeypatch):
    url = "https://x.org/rsm-day"
    full = "Royal Society of Medicine, 1 Wimpole Street, London"
    row = _row(id=43, source_id=3, conference_name="RSM Study Day", source_url=url, venue_name="London", city="London",
               country="United Kingdom")
    page = _page("RSM Study Day", url, f"Venue: {full}")
    sb, stored = _write(monkeypatch, row, {"venue_name": full}, page)
    assert stored["venue_name"] == full


@pytest.mark.parametrize("marker", ["Location Online", "online"])
def test_8_a_stored_online_marker_is_still_removed_as_today(monkeypatch, marker):
    url = "https://www.rcpch.ac.uk/events/safeguarding-update"
    row = _row(id=44, source_id=31, conference_name="Safeguarding update", source_url=url, venue_name=marker, city=None)
    page = _page("Safeguarding update", url, "Location: Online")
    sb, stored = _write(monkeypatch, row, {"venue_name": "Online"}, page)
    assert stored["venue_name"] is None                                     # marker rule, unchanged
    assert [q["reason_code"] for q in _copies(sb, "venue_name")] == [dc.LOCATION_MARKER_VENUE]
    assert KMC not in database.contract_stats().get(31, {})


def test_8b_a_stored_online_marker_is_replaced_by_a_real_venue(monkeypatch):
    url = "https://www.rcpch.ac.uk/events/safeguarding-update"
    row = _row(id=45, source_id=31, conference_name="Safeguarding update", source_url=url, venue_name="Location Online",
               city="London", country="United Kingdom")
    page = _page("Safeguarding update", url, "Venue: RCPCH, 5-11 Theobalds Road, London")
    sb, stored = _write(monkeypatch, row, {"venue_name": "RCPCH, 5-11 Theobalds Road, London"}, page)
    assert stored["venue_name"] == "RCPCH, 5-11 Theobalds Road, London"


def test_9_newcastle_with_australian_evidence_is_a_different_place(monkeypatch):
    url = "https://x.org/anzics-asm"
    row = _row(id=46, source_id=3, conference_name="Critical Care ASM 2027", source_url=url, venue_name=None,
               city="Newcastle upon Tyne", region="North East", country="United Kingdom")
    page = _page("Critical Care ASM 2027", url, "Location: Newcastle, New South Wales, Australia")
    sb, stored = _write(monkeypatch, row, {"city": "Newcastle", "region": "New South Wales"}, page)
    assert stored["city"] == "Newcastle" and stored.get("country") == "Australia"
    assert KMC not in database.contract_stats().get(3, {})


@pytest.mark.parametrize("field,value,line", [("city", "Leeds", "Location: Leeds"),
                                              ("venue_name", "Hotel Bedruthan", "Venue: Hotel Bedruthan, Leeds")])
def test_10_an_empty_stored_value_is_filled_as_today(monkeypatch, field, value, line):
    url = "https://x.org/aki"
    row = _row(id=47, source_id=14, conference_name="AKI Course 2027", source_url=url, venue_name=None, city=None)
    page = _page("AKI Course 2027", url, line)
    sb, stored = _write(monkeypatch, row, {field: value}, page)
    assert stored[field] == value
    assert _copies(sb, field) == []


# ============================================================================== unit level (the rule, without the gate)

def test_session_derived_parent_place_keeps_todays_behaviour():
    # a course's parent city derived from its sessions (scraper._derive_session_place) is not judged by this rule
    page = _page("Ultrasound course", "https://x.org/us", "Venue: Freeman Hospital, Newcastle")
    sessions = [{"start_date": "2027-02-01", "end_date": "2027-02-01", "city": "Newcastle", "venue_name": None}]
    ctx = dc.ContractContext(5, "scraper", today=TODAY, corpus=[page], sessions=sessions)
    old = _row(id=48, source_id=5, conference_name="Ultrasound course", event_type="course", source_url="https://x.org/us",
               venue_name=None, city="Newcastle upon Tyne", country="United Kingdom")
    v = dc.check_conference({"city": "Newcastle"}, old, ctx)
    assert v.row.get("city") == "Newcastle"
    assert KMC not in v.codes()


def test_kept_more_complete_is_a_known_code_and_not_a_specific_rule():
    assert dc.KEPT_MORE_COMPLETE == "kept_more_complete"
    assert dc.KEPT_MORE_COMPLETE in dc.ALL_REASON_CODES
    assert dc.KEPT_MORE_COMPLETE not in dc.SPECIFIC_RULE_CODES


# ============================================================================== FR3-c (re-review)
# N1 (HIGH): a venue-change / past-edition notice prints the OLD place beside the new one - that is no support for keeping it

@pytest.mark.parametrize("field,stored_value,city,region,new_value,lines", [
    ("venue_name", "Leeds Beckett University", "Leeds", None, "University of Leeds",
     "Please note: the venue has changed from Leeds Beckett University to the University of Leeds.\n"
     "Venue: University of Leeds, Leeds"),
    ("city", "Newcastle-under-Lyme", "Newcastle-under-Lyme", "West Midlands", "Newcastle",
     "Previously held in Newcastle-under-Lyme, the 2027 meeting moves to Newcastle.\nLocation: Newcastle"),
    ("venue_name", "Edinburgh International Conference Centre", "Edinburgh", None, "Edinburgh Conference Centre",
     "Last year at the Edinburgh International Conference Centre; in 2027 we meet at the Edinburgh Conference Centre, "
     "Heriot-Watt.\nVenue: Edinburgh Conference Centre, Edinburgh"),
])
def test_n1_a_venue_change_notice_does_not_keep_the_old_place(monkeypatch, field, stored_value, city, region, new_value,
                                                                lines):
    url = "https://x.org/annual-meeting-2027"
    row = _row(id=60, source_id=3, conference_name="Annual Meeting 2027", source_url=url,
               venue_name=stored_value if field == "venue_name" else None, city=city, region=region,
               country="United Kingdom")
    sb, stored = _write(monkeypatch, row, {field: new_value}, _page("Annual Meeting 2027", url, lines))
    assert stored[field] == new_value
    assert [q["reason_code"] for q in _copies(sb, field)] == ["replaced"]
    assert KMC not in database.contract_stats().get(3, {})


@pytest.mark.parametrize("lines", [
    "Please note: the venue has changed from Leeds Beckett University to the University of Leeds.",
    "The meeting has moved: formerly Leeds Beckett University, now University of Leeds.",
    "Leeds Beckett University is no longer the venue; the University of Leeds hosts the 2027 meeting.",
])
def test_n1_change_words_on_the_only_supporting_line_never_keep(lines):
    page = _page("Annual Meeting 2027", "https://x.org/annual-meeting-2027", lines)
    old = _row(id=61, source_id=3, conference_name="Annual Meeting 2027", source_url="https://x.org/annual-meeting-2027",
               venue_name="Leeds Beckett University", city="Leeds", country="United Kingdom")
    v = dc.check_conference({"venue_name": "University of Leeds"}, old, _ctx(3, page))
    assert KMC not in v.codes()


def test_n1_the_new_value_printed_as_a_place_of_its_own_elsewhere_is_not_kept_back():
    # no change words, but after the stored phrase is set aside the page still names the new value as the venue
    lines = "Our partners include Leeds Beckett University and the University of Leeds.\nVenue: University of Leeds"
    page = _page("Annual Meeting 2027", "https://x.org/annual-meeting-2027", lines)
    old = _row(id=62, source_id=3, conference_name="Annual Meeting 2027", source_url="https://x.org/annual-meeting-2027",
               venue_name="Leeds Beckett University", city="Leeds", country="United Kingdom")
    v = dc.check_conference({"venue_name": "University of Leeds"}, old, _ctx(3, page))
    assert KMC not in v.codes()


def test_n1_a_city_only_venue_still_keeps_the_named_venue_printed_with_its_city(monkeypatch, caplog):
    # ESC: 'Venue: Sophia Antipolis' elsewhere on the page does not beat the named venue - a city is never a better venue
    page = _page("ACNAP 2027", ESC_URL, ESC_LINE, "Date: 11 - 12 June 2027")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, _esc_row(), {"venue_name": "Sophia Antipolis"}, page)
    _kept(sb, stored, "venue_name", "European Heart House", 36, caplog)


def test_n1_a_city_only_venue_with_a_change_notice_is_replaced(monkeypatch):
    lines = ("The congress has moved from the European Heart House in Sophia Antipolis, France to a new venue.\n"
             "Venue: Sophia Antipolis")
    page = _page("ACNAP 2027", ESC_URL, lines, "Date: 11 - 12 June 2027")
    sb, stored = _write(monkeypatch, _esc_row(), {"venue_name": "Sophia Antipolis"}, page)
    assert stored["venue_name"] == "Sophia Antipolis"
    assert KMC not in database.contract_stats().get(36, {})


# N3 (MEDIUM): real venue names that hold one 'chrome' word, or a long full address, are not junk

REAL_VENUES = [
    ("Event City, Manchester", "Manchester"),
    ("Venue Cymru, Llandudno", "Llandudno"),
    ("Contact Theatre, Manchester", "Manchester"),
    ("The Event Complex Aberdeen", "Aberdeen"),
    ("HOME, Manchester", "Manchester"),
    ("The News Building, London", "London"),
    ("Here East, London", "London"),
    ("Our Dynamic Earth, Edinburgh", "Edinburgh"),
    ("Register House, Edinburgh", "Edinburgh"),
    ("Royal College of Physicians, 11 St Andrews Place, Regent's Park, London NW1 4LE, United Kingdom", "London"),
]
JUNK = [
    ("Venue Accommodation Travel Contact Us Manchester Central", "Manchester Central"),
    ("Please note the venue for this meeting is the ICC Birmingham and parking is limited", "ICC Birmingham"),
    ("the European Heart House in Sophia Antipolis, France, ACNAP 2027 brings together nurses and allied professionals to "
     "drive progress in cardiovascular care. The programme supports professional growth", "Sophia Antipolis"),
]


@pytest.mark.parametrize("venue,city", REAL_VENUES)
def test_n3_real_venues_are_not_junk(venue, city):
    assert not dc._junk_place(venue, city)


@pytest.mark.parametrize("venue,new", JUNK)
def test_n3_junk_is_still_junk(venue, new):
    assert dc._junk_place(venue, new)


@pytest.mark.parametrize("venue,city", REAL_VENUES)
def test_n3_real_venues_are_kept_when_the_page_supports_them(monkeypatch, caplog, venue, city):
    url = "https://x.org/annual-meeting-2027"
    row = _row(id=63, source_id=3, conference_name="Annual Meeting 2027", source_url=url, venue_name=venue, city=city,
               country="United Kingdom")
    page = _page("Annual Meeting 2027", url, f"Venue: {venue}")
    with caplog.at_level(logging.INFO):
        sb, stored = _write(monkeypatch, row, {"venue_name": city}, page)
    _kept(sb, stored, "venue_name", venue, 3, caplog)
