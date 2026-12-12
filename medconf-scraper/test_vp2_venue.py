"""VP2 (owner 2026-12-11, BRIEF_F "Venue - full and clear"): read the whole venue, never replace it with a less detailed one
unless the event moved, full official city names, a town is no venue.

Owner examples: ESC #1812 "the European Heart House in Sophia Antipolis, France" -> "Sophia Antipolis"; ESP #2172 "European
Society of Pathology Headquarters, Brussels" -> "Sq. de Meeûs 18"; BSR #3272 "Newcastle upon Tyne" -> "Newcastle"; BSSH #4028
"Clayton Hotel Manchester City Centre, 55 Portland St, Greater" (lost "Manchester"); ACEP #2562 / #2565 venue "Irving, Texas".
History (board Wave FR): the venue context is the structured location + labelled venue lines, never "anywhere on the page"
(ExCeL listed under past congresses / hotels must not keep ExCeL); a venue-change notice wins; real venues named Venue Cymru,
Contact Theatre, Event City, HOME are untouched. Fixtures: fixtures/vp2_* (trimmed copies of the live pages, 2026-12-12)."""
from datetime import date
from pathlib import Path

import pytest

import data_contract as dc
import database
import evidence as ev
import location as L
from test_database_fake import FakeSB

FIX = Path(__file__).resolve().parent / "fixtures"
TODAY = date(2026, 12, 12)


def html(name):
    return (FIX / name).read_text(encoding="utf-8")


def corpus_of(page_html, url="https://example.org/event"):
    """The contract corpus a scrape builds for a page: the own page (text + main content) and, as llm_agent hands it over, the
    page's schema.org Event.location as an own_page 'structured' text."""
    out = [ev.EvidenceText(url, "own_page", "page", ev.text_from_html(page_html), ev.main_headings(page_html),
                           ev.main_text(page_html))]
    out += [ev.EvidenceText(url, "own_page", "structured", L.structured_text(p)) for p in L.structured_places(page_html)]
    return out


def text_corpus(text, url="https://example.org/event"):
    return [ev.EvidenceText(url, "own_page", "page", text)]


def ctx(corpus, source_id=36):
    return dc.ContractContext(source_id, "scraper", today=TODAY, corpus=corpus)


def row(**kw):
    base = {"id": 1, "source_id": 36, "conference_name": "ACNAP 2027", "event_type": "conference",
            "source_url": "https://example.org/event", "start_date": "2027-06-11", "end_date": "2027-06-12",
            "event_format": "in_person", "archived": False, "is_on_demand": False}
    base.update(kw)
    return base


def codes(v, field):
    return [r.reason_code for r in v.rejections if r.field == field]


def landed(v, existing, field):
    return v.row[field] if field in v.row else existing.get(field)


# ---------------------------------------------------------------- ESC #1812 (structured Place.name is only the town)
ESC = dict(conference_name="ACNAP 2027", venue_name="European Heart House", city="Sophia Antipolis", country="France")


def test_esc_reader_reads_the_held_at_line_whole_and_the_structured_town():
    r = L.read_venue(html=html("vp2_esc_1812.html"))
    assert (r.venue_name, r.city, r.country) == ("European Heart House", "Sophia Antipolis", "France")
    assert r.source == "structured"
    # the extractor's town-only venue is completed from the page
    assert L.merge_venue("Sophia Antipolis", "Sophia Antipolis", r) == {"venue_name": "European Heart House"}


def test_esc_town_only_proposal_keeps_the_stored_venue_still_in_the_venue_context():
    existing = row(**ESC)
    v = dc.check_conference({"venue_name": "Sophia Antipolis"}, existing, ctx(corpus_of(html("vp2_esc_1812.html"))))
    assert landed(v, existing, "venue_name") == "European Heart House"
    assert dc.LOCATION_KEPT_FULLER in codes(v, "venue_name")


def test_esc_stored_junk_sentence_is_replaced_by_the_whole_venue_name():
    junk = ("the European Heart House in Sophia Antipolis, France, ACNAP 2027 brings together nurses and allied professionals "
            "to drive progress in cardiovascular care. The programme supports professional growth")
    existing = row(**{**ESC, "venue_name": junk})
    v = dc.check_conference({"venue_name": "European Heart House"}, existing, ctx(corpus_of(html("vp2_esc_1812.html"))))
    assert v.row.get("venue_name") == "European Heart House"
    assert not codes(v, "venue_name")


def _esc_moved():
    h = html("vp2_esc_1812.html")
    h = h.replace("Held at the European Heart House in Sophia Antipolis", "Held at the Palais des Congrès in Antibes")
    return h.replace('" Sophia Antipolis"', '"Antibes"')


def test_esc_moved_town_only_proposal_takes_the_stored_venue_with_it():
    existing = row(**ESC)
    v = dc.check_conference({"venue_name": "Antibes", "city": "Antibes"}, existing, ctx(corpus_of(_esc_moved())))
    assert v.row.get("venue_name") is None and "venue_name" in v.row
    assert dc.LOCATION_VENUE_MOVED in codes(v, "venue_name")


def test_esc_moved_named_venue_is_taken():
    existing = row(**ESC)
    v = dc.check_conference({"venue_name": "Palais des Congrès", "city": "Antibes"}, existing, ctx(corpus_of(_esc_moved())))
    assert v.row.get("venue_name") == "Palais des Congrès"


# ---------------------------------------------------------------- ESP #2172 (an address replaced the name)
ESP = dict(id=2172, source_id=49, conference_name="EScoP Course on Perinatal Pathology", start_date="2026-12-09",
           end_date="2026-12-11", venue_name="European Society of Pathology Headquarters, Brussels, Belgium",
           city="Brussels", country="Belgium")


def test_esp_reader_splits_the_venue_and_the_address_line():
    r = L.read_venue(html=html("vp2_esp_2172.html"))
    assert (r.venue_name, r.address, r.city, r.country) == (
        "European Society of Pathology Headquarters", "Sq. de Meeûs 18, 1000 Brussels", "Brussels", "Belgium")
    assert L.merge_venue("Sq. de Meeûs 18", "Brussels", r) == {
        "venue_name": "European Society of Pathology Headquarters", "venue_address": "Sq. de Meeûs 18, 1000 Brussels"}


def test_esp_street_only_proposal_keeps_the_named_venue():
    existing = row(**ESP)
    v = dc.check_conference({"venue_name": "Sq. de Meeûs 18"}, existing, ctx(corpus_of(html("vp2_esp_2172.html")), 49))
    assert landed(v, existing, "venue_name") == ESP["venue_name"]
    assert dc.LOCATION_KEPT_FULLER in codes(v, "venue_name")


def test_esp_the_split_is_taken_and_the_headquarters_line_evidences_it():
    existing = row(**ESP)
    patch = {"venue_name": "European Society of Pathology Headquarters", "venue_address": "Sq. de Meeûs 18, 1000 Brussels"}
    v = dc.check_conference(patch, existing, ctx(corpus_of(html("vp2_esp_2172.html")), 49))
    assert v.row.get("venue_name") == patch["venue_name"] and v.row.get("venue_address") == patch["venue_address"]
    assert "venue_name" in v.evidence and "venue_address" in v.evidence     # "Venue: ... Headquarters" is not a footer line


def test_esp_moved_street_only_proposal_is_taken():
    h = html("vp2_esp_2172.html").replace("European Society of Pathology Headquarters, Brussels, Belgium",
                                          "Thon Hotel EU, Brussels, Belgium").replace(
        "Sq. de Meeûs 18, 1000 Brussels", "Rue de la Loi 75, 1040 Brussels")
    existing = row(**ESP)
    v = dc.check_conference({"venue_name": "Rue de la Loi 75"}, existing, ctx(corpus_of(h), 49))
    assert v.row.get("venue_name") == "Rue de la Loi 75"
    v = dc.check_conference({"venue_name": "Thon Hotel EU"}, existing, ctx(corpus_of(h), 49))
    assert v.row.get("venue_name") == "Thon Hotel EU"


# ---------------------------------------------------------------- BSR #3272 (Newcastle upon Tyne -> Newcastle)
BSR = dict(id=3272, source_id=127, conference_name="Paediatric trainees annual meeting", start_date="2027-01-21",
           end_date="2027-01-22", venue_name="Crowne Plaza Newcastle", city="Newcastle upon Tyne", region="North East",
           country="United Kingdom")


def test_bsr_short_city_keeps_the_full_official_name():
    existing = row(**BSR)
    v = dc.check_conference({"city": "Newcastle"}, existing, ctx(corpus_of(html("vp2_bsr_3272.html")), 127))
    assert landed(v, existing, "city") == "Newcastle upon Tyne"
    assert dc.LOCATION_KEPT_FULLER in codes(v, "city")


def test_bsr_full_city_in_the_venue_context_is_kept():
    h = html("vp2_bsr_3272.html").replace(">Crowne Plaza Newcastle<", ">Crowne Plaza Newcastle, Stephenson Quarter, "
                                          "Newcastle upon Tyne NE1 3SA<")
    existing = row(**BSR)
    v = dc.check_conference({"city": "Newcastle"}, existing, ctx(corpus_of(h), 127))
    assert landed(v, existing, "city") == "Newcastle upon Tyne"


def test_bsr_moved_to_under_lyme():
    h = html("vp2_bsr_3272.html").replace(">Crowne Plaza Newcastle<",
                                          ">Keele Hall, Keele University, Newcastle-under-Lyme, Staffordshire ST5 5BG<")
    existing = row(**BSR)
    v = dc.check_conference({"city": "Newcastle"}, existing, ctx(corpus_of(h), 127))
    assert v.row.get("city") == "Newcastle"                 # other-reading evidence (ST5 / Staffordshire): the city moved
    v = dc.check_conference({"city": "Newcastle-under-Lyme", "venue_name": "Keele Hall, Keele University"}, existing,
                            ctx(corpus_of(h), 127))
    assert v.row.get("city") == "Newcastle-under-Lyme"


def test_full_official_city_names_in_the_normaliser():
    assert L.normalise(city="Newcastle").city == "Newcastle"                     # a bare homonym with no evidence: as is
    assert L.normalise(city="Newcastle", venue_name="Keele University, ST5 5BG").city == "Newcastle-under-Lyme"
    assert L.normalise(city="Newcastle", address_text="NE1 4ST").city == "Newcastle upon Tyne"
    r = L.normalise(city="Stoke on Trent")
    assert (r.city, r.region) == ("Stoke-on-Trent", "West Midlands")
    assert L.normalise(city="Newcastle upon Tyne").city == "Newcastle upon Tyne"
    assert L.normalise(city="Newcastle", region="New South Wales").city == "Newcastle"       # officially "Newcastle"


def test_city_reading_consistency():
    assert L.city_reading_consistent("Newcastle", "Newcastle upon Tyne", ["Crowne Plaza Newcastle"])
    assert not L.city_reading_consistent("Newcastle", "Newcastle upon Tyne", ["Keele Hall, Staffordshire ST5 5BG"])
    assert not L.city_reading_consistent("York", "New York", ["York Racecourse"])      # not a short form
    assert L.city_reading_consistent("Stoke", "Stoke-on-Trent", ["Bet365 Stadium"])
    assert not L.city_reading_consistent("Stratford", "Stratford-upon-Avon", ["Westfield, Stratford, London E20 1EJ"])


# ---------------------------------------------------------------- ExCeL / Olympia (FR final review HIGH)
OLYMPIA = ("ECR 2027\nDate: 3 - 5 March 2027\nVenue: Olympia London, Hammersmith Road, London W14 8UX\n"
           "The congress brings together radiologists from across Europe for three days of lectures, workshops and an industry "
           "exhibition, with a full programme of refresher courses and scientific sessions for every subspecialty.\n"
           "Past congresses\nECR 2025, 3-5 March 2025\nVenue: ExCeL London, Royal Victoria Dock, London E16 1XL\n"
           "Hotels\nNovotel London ExCeL\nAddress: 7 Western Gateway, ExCeL London, London E16 1AA\n")
EXCEL = dict(conference_name="ECR 2027", start_date="2027-03-03", end_date="2027-03-05", venue_name="ExCeL London",
             city="London", region="London", country="United Kingdom")


def test_excel_past_congress_and_hotel_lines_are_not_venue_context():
    assert L.venue_context(text=OLYMPIA) == ["Olympia London, Hammersmith Road, London W14 8UX"]
    r = L.read_venue(text=OLYMPIA)
    assert (r.venue_name, r.city) == ("Olympia London", "London")
    assert L.merge_venue("London", "London", r)["venue_name"] == "Olympia London"


def test_excel_is_never_kept_after_the_move():
    existing = row(**EXCEL)
    v = dc.check_conference({"venue_name": "London"}, existing, ctx(text_corpus(OLYMPIA), 99))
    assert v.row.get("venue_name") is None and dc.LOCATION_VENUE_MOVED in codes(v, "venue_name")
    v = dc.check_conference({"venue_name": "Olympia London"}, existing, ctx(text_corpus(OLYMPIA), 99))
    assert v.row.get("venue_name") == "Olympia London"
    v = dc.check_conference({"venue_name": "Olympia"}, existing, ctx(text_corpus(OLYMPIA), 99))
    assert landed(v, existing, "venue_name") != "ExCeL London"


# ---------------------------------------------------------------- a venue-change notice wins (FR re-review N1)
NOTICE = ("Spring Meeting 2027\nVenue: Leeds Beckett University, Headingley Campus, Leeds\n"
          "Please note the venue has changed from Leeds Beckett University to the University of Leeds.\n")


def test_change_notice_never_keeps_the_old_venue():
    existing = row(conference_name="Spring Meeting 2027", venue_name="Leeds Beckett University", city="Leeds")
    v = dc.check_conference({"venue_name": "Leeds"}, existing, ctx(text_corpus(NOTICE), 99))
    assert v.row.get("venue_name") is None and dc.LOCATION_VENUE_MOVED in codes(v, "venue_name")
    v = dc.check_conference({"venue_name": "Leeds Beckett"}, existing, ctx(text_corpus(NOTICE), 99))
    assert dc.LOCATION_KEPT_FULLER not in codes(v, "venue_name")


def test_no_venue_context_keeps_the_stored_venue():
    existing = row(conference_name="Spring Meeting 2027", venue_name="Royal College of Physicians, Regent's Park", city="London")
    v = dc.check_conference({"venue_name": "Royal College"}, existing, ctx(text_corpus("Spring Meeting 2027\nAbout us\n"), 99))
    assert landed(v, existing, "venue_name") == "Royal College of Physicians, Regent's Park"
    assert dc.LOCATION_KEPT_FULLER in codes(v, "venue_name")


# ---------------------------------------------------------------- schema.org Place + PostalAddress
LD = """<html><head><script type="application/ld+json">{"@context":"https://schema.org","@graph":[{"@type":"MedicalEvent",
"name":"North West Cardiology Day","location":{"@type":"Place","name":"Manchester Central","address":{"@type":"PostalAddress",
"streetAddress":"Windmill Street","addressLocality":"Manchester","postalCode":"M2 3GX","addressCountry":"GB"}}},
{"@type":"WebPage","name":"x"}]}</script></head><body><main><h1>North West Cardiology Day</h1></main></body></html>"""


def test_schema_org_place_and_postal_address_split():
    r = L.read_venue(html=LD)
    assert (r.venue_name, r.address, r.city, r.country) == ("Manchester Central", "Windmill Street, M2 3GX", "Manchester",
                                                            "United Kingdom")
    assert L.merge_venue("Manchester Central", "Manchester", r) == {"venue_address": "Windmill Street, M2 3GX"}
    assert L.merge_venue(None, None, r) == {"venue_name": "Manchester Central", "venue_address": "Windmill Street, M2 3GX",
                                            "city": "Manchester"}


def test_two_different_structured_places_are_no_reading():
    two = LD.replace('{"@type":"WebPage","name":"x"}', '{"@type":"Event","name":"y","location":{"@type":"Place",'
                                                        '"name":"Bridgewater Hall","address":"Lower Mosley Street"}}')
    assert L.read_venue(html=two) is None
    assert len(L.venue_context(html=two)) == 2


def test_virtual_location_is_no_place():
    v = LD.replace('"@type":"Place","name":"Manchester Central"', '"@type":"VirtualLocation","url":"https://zoom.us/j/1"')
    assert L.structured_places(v) == []


# ---------------------------------------------------------------- BSSH #4028 (truncated venue line) - read whole
def test_clayton_line_read_whole_and_split():
    r = L.read_venue(text="Venue: Clayton Hotel Manchester City Centre, 55 Portland St, Manchester M1 3HP")
    assert (r.venue_name, r.address, r.city) == ("Clayton Hotel Manchester City Centre", "55 Portland St, Manchester M1 3HP",
                                                 "Manchester")


def test_bssh_block_under_a_venue_label_read_whole():
    r = L.read_venue(html=html("vp2_bssh_4028.html"))
    assert (r.venue_name, r.address) == ("Clayton Hotel Manchester City Centre", "55 Portland St, Greater Manchester, M1 3HP")
    assert L.merge_venue("Clayton Hotel Manchester City Centre, 55 Portland St, Greater", "Manchester", r) == {
        "venue_name": "Clayton Hotel Manchester City Centre", "venue_address": "55 Portland St, Greater Manchester, M1 3HP"}


BSSH = dict(id=4028, source_id=116, conference_name="European Board of Hand Surgery (EBHS) Diploma Preparation Course",
            start_date="2027-02-04", end_date="2027-02-04", venue_name="Clayton Hotel Manchester City Centre, 55 Portland St, Greater",
            city="Manchester", region="North West", country="United Kingdom")


def test_bssh_split_lands_and_nothing_is_lost():
    existing = row(**BSSH)
    patch = {"venue_name": "Clayton Hotel Manchester City Centre", "venue_address": "55 Portland St, Greater Manchester, M1 3HP"}
    v = dc.check_conference(patch, existing, ctx(corpus_of(html("vp2_bssh_4028.html")), 116))
    assert v.row.get("venue_name") == patch["venue_name"] and v.row.get("venue_address") == patch["venue_address"]


def test_bssh_without_the_address_column_the_stored_line_is_kept_whole():
    """Before the migration database.py drops venue_address from the write: the shorter name would lose the street words, so
    the stored value stays (nothing gets shorter while the column is missing)."""
    existing = row(**BSSH)
    v = dc.check_conference({"venue_name": "Clayton Hotel Manchester City Centre"}, existing,
                            ctx(corpus_of(html("vp2_bssh_4028.html")), 116))
    assert landed(v, existing, "venue_name") == BSSH["venue_name"]


# ---------------------------------------------------------------- ACEP #2562 / #2565: a town is no venue
ACEP = dict(id=2562, source_id=59, conference_name="Independent EM Group Master Class", start_date="2027-02-08",
            end_date="2027-02-11", venue_name="Irving, Texas", city="Irving", region="Texas", country="United States")


def test_irving_texas_is_a_town_not_a_venue():
    assert L.is_city_as_venue("Irving, Texas", city="Irving", region="Texas")
    existing = row(**ACEP)
    v = dc.check_conference({"last_seen_at": "x"}, existing, ctx(text_corpus("Independent EM Group Master Class\n"), 59))
    assert v.row.get("venue_name") is None and "venue_name" in v.row
    assert dc.LOCATION_CITY_AS_VENUE in codes(v, "venue_name") and dc.LOCATION_CITY_AS_VENUE in dc.SPECIFIC_RULE_CODES
    assert landed(v, existing, "city") == "Irving"


def test_town_only_new_venue_is_refused_and_fills_the_city():
    existing = row(**{**ACEP, "venue_name": None, "city": None})
    v = dc.check_conference({"venue_name": "Irving, Texas"}, existing, ctx(text_corpus("Independent EM Group Master Class\n"), 59))
    assert not v.row.get("venue_name") and dc.LOCATION_CITY_AS_VENUE in codes(v, "venue_name")


@pytest.mark.parametrize("venue,city", [("London", "London"), ("Manchester, UK", "Manchester"), ("United Kingdom", None),
                                        ("Sophia Antipolis", "Sophia Antipolis"), ("Texas", None)])
def test_towns_regions_countries_are_no_venue(venue, city):
    assert L.is_city_as_venue(venue, city=city)


# ---------------------------------------------------------------- real venues named like chrome / places are untouched
@pytest.mark.parametrize("venue,city", [("Venue Cymru", "Llandudno"), ("Contact Theatre", "Manchester"),
                                        ("Event City", "Manchester"), ("HOME", "Manchester"), ("Olympia London", "London"),
                                        ("Harrogate", "Leeds"), ("Manchester Central", "Manchester"),
                                        ("Royal College of Physicians", "London")])
def test_real_venues_are_not_towns(venue, city):
    assert not L.is_city_as_venue(venue, city=city)


@pytest.mark.parametrize("text,name", [
    ("Venue: Venue Cymru, The Promenade, Llandudno LL30 1BB", "Venue Cymru"),
    ("Location: HOME, 2 Tony Wilson Place, Manchester M15 4FN", "HOME"),
    ("Venue\nEvent City\nPhoenix Way, Urmston, Manchester M41 7TB", "Event City"),
    ("Where: Contact Theatre, Oxford Road, Manchester M15 6JA", "Contact Theatre"),
])
def test_real_venues_are_read_whole(text, name):
    assert L.read_venue(text=text).venue_name == name


def test_real_venue_comparisons():
    existing = row(conference_name="Spring Meeting 2027", venue_name="Venue Cymru, Llandudno", city="Llandudno")
    page = text_corpus("Spring Meeting 2027\nVenue: Venue Cymru, The Promenade, Llandudno LL30 1BB\n")
    v = dc.check_conference({"venue_name": "Venue Cymru"}, existing, ctx(page, 99))
    assert v.row.get("venue_name") == "Venue Cymru"                     # only the town moved to its own column
    existing = row(conference_name="Spring Meeting 2027", venue_name="Contact Theatre", city="Manchester")
    page = text_corpus("Spring Meeting 2027\nWhere: Contact Theatre, Oxford Road, Manchester M15 6JA\n")
    v = dc.check_conference({"venue_name": "Contact Theatre, Oxford Road"}, existing, ctx(page, 99))
    assert v.row.get("venue_name") == "Contact Theatre, Oxford Road"     # more detail is taken


# ---------------------------------------------------------------- the reader never trims / never takes another section
def test_cut_keeps_the_whole_place_and_stops_at_the_sentence():
    assert L.cut_place_value("the European Heart House in Sophia Antipolis, France, ACNAP 2027 brings together nurses") == \
        "European Heart House in Sophia Antipolis, France"
    assert L.cut_place_value("The Lowry, Pier 8, Salford Quays M50 3AZ on 12 May 2027") == "The Lowry, Pier 8, Salford Quays M50 3AZ"
    assert L.cut_place_value("Hilton Leeds City, 12 March 2027") == "Hilton Leeds City"
    assert L.cut_place_value("TBC") is None and L.cut_place_value("Online via Zoom") is None


def test_was_held_at_is_another_edition():
    assert L.venue_values("The 2025 meeting was held at ExCeL London.") == []
    assert L.venue_values("The meeting will be held at the Royal Society of Medicine on 12 May 2027.") == [
        ("venue", "Royal Society of Medicine")]


def test_a_menu_heading_is_no_venue():
    assert L.venue_values("Course Venue\nTerms & Conditions\nEScoP Course on Perinatal Pathology") == []


# ---------------------------------------------------------------- the address follows its venue
def test_stored_address_goes_with_a_replaced_venue():
    existing = row(conference_name="Spring Meeting 2027", venue_name="Hilton Leeds City", venue_address="Neville Street, LS1 4BX",
                   city="Leeds")
    page = text_corpus("Spring Meeting 2027\nVenue: Royal Armouries, Armouries Drive, Leeds LS10 1LT\n")
    v = dc.check_conference({"venue_name": "Royal Armouries"}, existing, ctx(page, 99))
    assert v.row.get("venue_name") == "Royal Armouries"
    assert "venue_address" in v.row and v.row["venue_address"] is None
    assert dc.LOCATION_ADDRESS_OF_OLD_VENUE in codes(v, "venue_address")
    assert dc.LOCATION_ADDRESS_OF_OLD_VENUE in dc.SPECIFIC_RULE_CODES and dc.LOCATION_KEPT_FULLER not in dc.SPECIFIC_RULE_CODES


def test_new_address_without_its_venue_is_refused():
    existing = row(conference_name="Spring Meeting 2027", venue_name="Hilton Leeds City", city="Leeds")
    page = text_corpus("Spring Meeting 2027\nAddress: Armouries Drive, Leeds LS10 1LT\n")
    v = dc.check_conference({"venue_name": "Leeds", "venue_address": "Armouries Drive, Leeds LS10 1LT"}, existing, ctx(page, 99))
    # an address line alone names no venue (no move shown): the stored venue stays, and the address of the refused town-only
    # venue is refused with it
    assert landed(v, existing, "venue_name") == "Hilton Leeds City" and dc.LOCATION_KEPT_FULLER in codes(v, "venue_name")
    assert not v.row.get("venue_address") and dc.LOCATION_ADDRESS_WITHOUT_VENUE in codes(v, "venue_address")


def test_reason_codes_are_registered():
    for c in (dc.LOCATION_CITY_AS_VENUE, dc.LOCATION_VENUE_MOVED, dc.LOCATION_ADDRESS_OF_OLD_VENUE, dc.LOCATION_KEPT_FULLER,
              dc.LOCATION_ADDRESS_WITHOUT_VENUE):
        assert c in dc.CONTRACT_REASON_CODES
    assert "venue_address" in dc.EVIDENCE_FIELDS and "venue_address" in ev.PLACE_FIELDS


# ---------------------------------------------------------------- database: the column may not exist yet; the brake
def _install(monkeypatch, missing):
    sb = FakeSB({"conferences": [{"id": 5, "source_id": 3, "conference_name": "X", "venue_name": "Hall", "city": "Leeds"}]},
                missing_columns={"conferences": {"venue_address"}} if missing else None)
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": False, "course_sessions": False})
    monkeypatch.setattr(database, "_VENUE_ADDRESS_COLUMN", {})
    monkeypatch.delenv(dc.ENV_SWITCH, raising=False)
    return sb


def test_venue_address_is_not_written_while_the_column_is_missing(monkeypatch):
    sb = _install(monkeypatch, missing=True)
    database.update_conference(5, {"venue_address": "1 Park Row", "last_seen_at": "t"})
    (w,) = sb.writes("conferences")
    assert "venue_address" not in w[2] and w[2]["last_seen_at"] == "t"


def test_venue_address_is_written_once_the_column_exists(monkeypatch):
    sb = _install(monkeypatch, missing=False)
    database.update_conference(5, {"venue_address": "1 Park Row"})
    (w,) = sb.writes("conferences")
    assert w[2]["venue_address"] == "1 Park Row"


def test_brake_ties_an_address_fill_to_its_venue():
    counted, tied = database._conference_changes({"venue_address": None}, {"venue_address": "1 Park Row"})
    assert counted == {} and "venue_address" in tied
    counted, tied = database._conference_changes({"venue_address": "2 Park Row"}, {"venue_address": "1 Park Row"})
    assert "venue_address" in counted


# ---------------------------------------------------------------- llm_agent: the one shared reader
def _agent(contract=True):
    import llm_agent
    a = llm_agent.AgentLoop.__new__(llm_agent.AgentLoop)
    a.contract = contract
    return a


def test_agent_completes_a_fragment_and_hands_over_the_structured_location():
    merged = {"venue_name": "Sophia Antipolis", "city": "Sophia Antipolis", "event_format": "in_person"}
    _agent()._complete_venue(merged, {}, html("vp2_esc_1812.html"), "https://www.escardio.org/x")
    assert merged["venue_name"] == "European Heart House"
    (t,) = merged["_evidence_texts"]
    assert t["kind"] == "structured" and t["identity"] == "own_page" and t["text"].startswith(L.STRUCTURED_VENUE_MARK)


def test_agent_leaves_a_course_with_sessions_and_an_authoritative_location_alone():
    for extra in ({"sessions": [{"start_date": "2027-01-01"}]}, {"_location_authoritative": True}, {"schedule_type": "sessions"}):
        merged = {"venue_name": "Clayton Hotel Manchester City Centre, 55 Portland St, Greater", **extra}
        _agent()._complete_venue(merged, {}, html("vp2_bssh_4028.html"), "u")
        assert merged["venue_name"].endswith("Greater")


def test_agent_keeps_a_different_extractor_venue():
    merged = {"venue_name": "Hilton Manchester Deansgate", "city": "Manchester"}
    _agent(False)._complete_venue(merged, {}, html("vp2_bssh_4028.html"), "u")
    assert merged == {"venue_name": "Hilton Manchester Deansgate", "city": "Manchester"}


def test_a_stored_town_venue_goes_only_when_nothing_of_it_is_lost():
    """Dataset dry run 2026-12-12: #1053 'Hong Kong SAR, China' (no country stored) stays; #2907 'Park City, UT' (region Utah)
    goes - UT is Utah's postal code."""
    page = ctx(text_corpus("Some Congress 2027\n"), 17)
    hk = row(conference_name="Some Congress 2027", venue_name="Hong Kong SAR, China", city="Hong Kong SAR", country=None)
    v = dc.check_conference({"last_seen_at": "x"}, hk, page)
    assert "venue_name" not in v.row
    pc = row(conference_name="Some Congress 2027", venue_name="Park City, UT", city="Park City", region="Utah",
             country="United States")
    v = dc.check_conference({"last_seen_at": "x"}, pc, page)
    assert v.row.get("venue_name") is None and dc.LOCATION_CITY_AS_VENUE in codes(v, "venue_name")
