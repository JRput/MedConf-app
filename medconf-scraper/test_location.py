"""Offline tests for location.py (UX Brief A section 4.1) and its database.py hook.

Every row of the brief's measured-causes table has a case. No network."""
import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

import database
import location as L
from location import normalise

UK = "United Kingdom"
US = "United States"
DATA = Path(__file__).resolve().parent / "data"


def n(city=None, region=None, venue=None, fmt="in_person", title=None, address=None):
    return normalise(venue_name=venue, city=city, region=region, address_text=address, event_format=fmt, title=title)


# ---------------------------------------------------------------- cause 2: city known, region never set
@pytest.mark.parametrize("city,region,country", [
    ("London", "London", UK), ("Oxford", "South East", UK), ("Glasgow", "Scotland", UK), ("Manchester", "North West", UK),
    ("Cardiff", "Wales", UK), ("Belfast", "Northern Ireland", UK), ("Leeds", "Yorkshire and the Humber", UK),
    ("Norwich", "East of England", UK), ("Nottingham", "East Midlands", UK), ("Bristol", "South West", UK),
    ("Newcastle upon Tyne", "North East", UK), ("Birmingham", "West Midlands", UK),
])
def test_uk_city_gets_region_and_country(city, region, country):
    r = n(city)
    assert (r.city, r.region, r.country) == (city, region, country)
    assert "region_from_city" in r.reasons


@pytest.mark.parametrize("city,country", [("Lugano", "Switzerland"), ("Singapore", "Singapore"), ("Barcelona", "Spain"),
                                          ("Honolulu", US), ("Toronto", "Canada"), ("Sao Paulo", "Brazil"), ("Kraków", "Poland")])
def test_world_city_gets_country_never_uk(city, country):
    r = n(city)
    assert r.country == country
    assert r.region in (None, "Hawaii")                 # outside the UK/US region stays null
    assert "country_from_city" in r.reasons


def test_us_city_gets_state_as_region():
    r = n("San Diego")
    assert (r.region, r.country) == ("California", US)


# ---------------------------------------------------------------- cause 4: city field holds something that is not a city
def test_venue_name_in_city_field_moves_to_venue():
    r = n("San Diego Convention Center")
    assert (r.city, r.venue_name, r.region, r.country) == ("San Diego", "San Diego Convention Center", "California", US)
    assert "city_cleaned" in r.reasons and "venue_from_city_field" in r.reasons


def test_venue_in_city_field_does_not_overwrite_existing_venue():
    r = n("Hilton San Diego Bayfront", venue="Bayfront Ballroom")
    assert (r.city, r.venue_name) == ("San Diego", "Bayfront Ballroom")


def test_full_address_yields_city_postcode_region_and_venue():
    r = n("Woodland Grange, Royal Leamington Spa, CV32 6RN")
    assert (r.city, r.region, r.country, r.venue_name) == ("Leamington Spa", "West Midlands", UK, "Woodland Grange")


def test_address_with_street_and_county():
    r = n("Lister Education Centre, Lister Hospital, Coreys Mill Lane, Stevenage, Hertfordshire SG1 4AB")
    assert (r.city, r.region) == ("Stevenage", "East of England")


def test_road_name_is_not_a_city():
    assert n(None, venue="12 Oxford Street, London").city == "London"      # not Oxford
    assert n("South Parks Road", venue="Rhodes House").city is None
    assert n("Kings Road", venue="Brighton Centre").city == "Brighton"


def test_online_and_in_person_is_not_a_city_and_means_hybrid():
    r = n("Online & In-Person")
    assert r.city is None and r.event_format == "hybrid" and "format_hybrid_from_text" in r.reasons


@pytest.mark.parametrize("junk", ["TBC", "tbc", "venue to be confirmed", "Morning", "Afternoon", ".", "!", "Contact our team to enquire about booking",
                                  "403 721", "multiple dates/locations"])
def test_placeholders_and_junk_become_null_city(junk):
    r = n(junk)
    assert r.city is None and r.country is None and r.region is None


@pytest.mark.parametrize("text", ["Online", "Online via Zoom", "(Online)", "Virtual event", "15:00-16.00 GMT | Online", "Live Online", "Webinar", "via Zoom"])
def test_online_tokens_in_city_field(text):
    r = n(text)
    assert r.city is None
    assert r.event_format == "online" and "format_online_from_text" in r.reasons


def test_country_in_city_field_moves_to_country():
    r = n("United Arab Emirates")
    assert (r.city, r.country, r.region) == (None, "United Arab Emirates", None)
    assert "city_nulled_country_in_city_field" in r.reasons
    assert n("Netherlands").country == "Netherlands" and n("Republic of Korea").country == "South Korea"


def test_county_in_city_field_maps_to_region():
    r = n("Kent")
    assert (r.city, r.region, r.country) == (None, "South East", UK)
    assert n("Greater Manchester").region == "North West" and n("Wales").region == "Wales"


def test_postcode_only_city_field():
    r = n("EX4")
    assert (r.city, r.region, r.country) == (None, "South West", UK)
    assert n("Surrey KT16 OPZ").region == "South East"


def test_title_fragment_in_city_field_is_junk():
    r = n("Liver Matters", title="Liver Matters: early detection of fibrosis")
    assert r.city is None
    assert n("EASL DeepDive").city is None                      # brand name, not a town


def test_unknown_but_town_like_city_is_kept_without_country():
    r = n("Salen")
    assert (r.city, r.country, r.region) == ("Salen", None, None)


def test_multiple_places_in_one_field():
    r = n("Lima and Arequipa", region="Peru")
    assert (r.city, r.country) == (None, "Peru")
    r = n("Belfast | Birmingham - RCSEd | Chorley | Edinburgh - RCSEd")
    assert r.city is None and r.region is None and r.country == UK
    r = n("Edinburgh - RCSEd | United Arab Emirates")           # the field contradicts itself: trust neither
    assert (r.city, r.country) == (None, None)


def test_org_suffix_and_postcode_digits_are_stripped():
    assert n("Edinburgh - RCSEd").city == "Edinburgh"
    assert n("6900 Lugano").city == "Lugano"
    assert n("Hull\nHU3 2JZ").region == "Yorkshire and the Humber"
    assert n("Singapore – Hybrid Event").city == "Singapore"


def test_known_london_venues_in_the_city_field():
    r = n("Royal Society of Medicine")
    assert (r.city, r.region, r.venue_name) == ("London", "London", "Royal Society of Medicine")


# ---------------------------------------------------------------- city from venue / address when the city is missing
def test_city_taken_from_venue_when_city_missing():
    r = n(None, venue="Hilton London Metropole")
    assert (r.city, r.region) == ("London", "London") and "city_from_venue" in r.reasons
    r = n(None, venue="Kingsmills Hotel, Culcabock Road, Inverness")
    assert (r.city, r.region) == ("Inverness", "Scotland")


def test_city_taken_from_address_text():
    r = n(None, address="1 High Street, Bath, BA1 1AA")        # Bath only matches as a whole segment
    assert r.city == "Bath" and r.region == "South West"


def test_ordinary_words_that_are_cities_do_not_match_inside_text():
    assert n(None, venue="Reading Mask accessibility widget").city is None
    assert n("Reading").city == "Reading"


# ---------------------------------------------------------------- cause 5: region values inconsistent
@pytest.mark.parametrize("raw", ["United Kingdom", "England", "UK", "GB", "United Kingdom of Great Britain and Northern Ireland"])
def test_uk_country_spellings_in_region_become_country_and_region_from_city(raw):
    r = n("London", region=raw)
    assert (r.region, r.country) == ("London", UK)
    r = n(None, region=raw, fmt="online")
    assert (r.region, r.country) == (None, UK)         # country known, region unknown: stays unknown


@pytest.mark.parametrize("raw,canon", [("North West England", "North West"), ("South East England", "South East"),
                                      ("Yorkshire and Humber", "Yorkshire and the Humber"), ("East of England", "East of England")])
def test_old_uk_region_spellings_are_canonicalised(raw, canon):
    r = n("Warrington" if canon == "North West" else None, region=raw)
    assert r.region == canon and r.country == UK


def test_us_state_spellings():
    assert n("Chicago", region="Illinois").region == "Illinois"
    for raw in ("California, USA", "California", "CA"):
        r = n(None, region=raw)
        assert (r.region, r.country) == ("California", US)
    assert n(None, region="DC").region == "District of Columbia"
    assert n(None, region="Mount Prospect, IL").region == "Illinois"
    assert n(None, region="LA").region == "Louisiana"


@pytest.mark.parametrize("raw", ["The Netherlands", "Netherlands"])
def test_country_in_region_field_moves_to_country(raw):
    r = n("Leiden", region=raw)
    assert (r.region, r.country) == (None, "Netherlands") and "region_is_country" in r.reasons


def test_non_canonical_region_values_are_dropped():
    for raw in ("international", "Other", "North of England"):
        r = n(None, region=raw)
        assert r.region is None and r.country is None


def test_georgia_is_not_a_country_and_needs_a_us_city():
    assert n("Atlanta", region="Georgia").region == "Georgia"
    assert n(None, region="Georgia").country is None


# ---------------------------------------------------------------- unknown stays unknown / ambiguous names
def test_perth_needs_a_hint():
    assert n("Perth").country is None
    assert n("Perth", region="Scotland").country == UK
    assert n("Perth", title="RCGP Scotland | Joint Injections").country == UK
    assert n("Perth", region="Australia").country == "Australia"


def test_cambridge_defaults_to_uk_but_follows_the_row():
    assert n("Cambridge").region == "East of England"
    r = n("Cambridge", region="Massachusetts")
    assert (r.country, r.region) == (US, "Massachusetts")


def test_conflict_between_city_and_region_country_fails_closed():
    r = n("Southampton", region="Bangladesh")
    assert (r.country, r.region) == (None, None) and "country_conflict_city_vs_region" in r.reasons   # non-canonical region removed
    r = n("Dublin", region="Ohio")                       # same name, the row says which one
    assert (r.country, r.region) == (US, "Ohio")
    assert n("Dublin").country == "Ireland"


def test_country_is_never_guessed_from_nothing():
    for kw in ({}, {"title": "RCGP Annual Conference"}, {"venue": "Conference Hall"}):
        assert n(None, **kw).country is None


def test_case_accent_and_punctuation_tolerant():
    assert n("LONDON").city == "London" and n("NOTTINGHAM").city == "Nottingham"
    assert n("Krakow").city == "Kraków" and n("Cracow").city == "Kraków" and n("Malaga").city == "Málaga"
    assert n("Washington, D.C.").region == "District of Columbia"
    assert n("Washington DC").city == "Washington DC" or n("Washington DC").city == "Washington"
    assert n("St. Anton am Arlberg").country == "Austria"


def test_stockton_canonical():
    assert n("Stockton-On-Tees").city == "Stockton-on-Tees"


# ---- Newcastle is a homonym (review FV3-loc): upon Tyne / under-Lyme / New South Wales
def test_bare_newcastle_writes_nothing():
    r = n("Newcastle")
    assert (r.city, r.region, r.country) == ("Newcastle", None, None)


def test_newcastle_with_ne_postcode_is_tyneside():
    for kw in ({"address": "NE1 4ST"}, {"venue": "Newcastle City Hall, NE1 8QH"}, {"address": "Gateshead"}, {"region": "North East"}):
        r = n("Newcastle", **kw)
        assert (r.city, r.region, r.country) == ("Newcastle upon Tyne", "North East", UK), kw


def test_newcastle_new_south_wales():
    r = n("Newcastle", venue="Newcastle Exhibition Centre, NSW 2300")
    assert (r.city, r.region, r.country) == ("Newcastle", "New South Wales", "Australia")
    r = n("Newcastle", region="New South Wales")
    assert (r.city, r.region, r.country) == ("Newcastle", "New South Wales", "Australia")
    r = n("Newcastle", region="Australia")
    assert (r.city, r.region, r.country) == ("Newcastle", None, "Australia")
    r = n("Newcastle", venue="Newcastle City Hall, NSW, Australia")
    assert (r.city, r.country) == ("Newcastle", "Australia")


def test_newcastle_under_lyme_keeps_city_as_stored():
    # VP2 item 3 (owner 2026-12-11): the full official name once the evidence names under-Lyme alone (it used to stay a bare
    # "Newcastle" - a trimmed city); bare "Newcastle" with no evidence still stays as stored (test_bare_newcastle_writes_nothing)
    r = n("Newcastle", venue="Keele University, Staffordshire ST5 5BG")
    assert (r.city, r.region, r.country) == ("Newcastle-under-Lyme", "West Midlands", UK)
    assert "city_newcastle_resolved" in r.reasons


def test_newcastle_county_down_is_not_tyneside():
    r = n("Newcastle", region="North East England", venue="Slieve Donard Resort, Downs Road, Newcastle BT33 0AH")
    assert r.city == "Newcastle" and r.region != "North East"


def test_newcastle_city_kept_when_venue_text_names_several_places():
    r = n("Newcastle", venue="Conference Centre, Hill Street, Birmingham, B5 4EW Also of Interest Conference London Infection")
    assert r.city == "Newcastle"


def test_newcastle_contradictory_evidence_writes_nothing():
    r = n("Newcastle", venue="NE1 4ST", address="Staffordshire ST5 5BG")
    assert r.city == "Newcastle" and r.region is None


def test_conflict_never_rewrites_the_city():
    # city text that would normally be cleaned to a canonical place, venue postcode in another region -> keep stored
    r = n("Leeds, Yorkshire", venue="Keele University, ST5 5BG")
    assert r.city == "Leeds, Yorkshire" and "region_conflict_venue" in r.reasons and not r.region


def test_australian_state_and_postcode_evidence():
    r = n("Perth", region="Western Australia")
    assert (r.city, r.region, r.country) == ("Perth", "Western Australia", "Australia")
    r = n("Perth", address="PH1")
    assert (r.city, r.region, r.country) == ("Perth", "Scotland", UK)
    for ab, st in (("VIC 3000", "Victoria"), ("WA 6000", "Western Australia"), ("QLD 4000", "Queensland"),
                   ("SA 5000", "South Australia"), ("TAS 7000", "Tasmania"), ("ACT 2600", "Australian Capital Territory"),
                   ("NT 0800", "Northern Territory")):
        r = n(None, venue=f"Convention Centre, {ab}")
        assert (r.country, r.region) == ("Australia", st), ab


def test_au_and_ca_regions_are_canonical_vocabulary():
    v = L.vocab()
    assert len(v["au_states"]) == 8 and len(v["ca_provinces"]) == 13


# ---------------------------------------------------------------- cause 3: format correction
def test_webinar_title_without_venue_becomes_online():
    r = n(None, fmt=None, title="RCPCH Grand Round webinars 2026-27")
    assert r.event_format == "online" and r.reasons == ["format_online_from_text"]


def test_title_marker_never_overrides_explicit_in_person():
    assert n(None, fmt="in_person", title="RCPCH Grand Round webinars 2026-27").event_format == "in_person"
    assert n(None, fmt="in_person", title="Zoom in on dermatology").event_format == "in_person"
    assert n(None, fmt="in_person", title="On-demand ultrasound hands-on workshop").event_format == "in_person"
    assert n(None, fmt=None, title="Zoom in on dermatology").event_format is None
    assert n(None, fmt=None, title="Virtual grand round").event_format == "online"
    assert n(None, fmt=None, title="Grand round via Zoom").event_format == "online"
    assert n(None, fmt=None, title="Dermatology Zoom webinar").event_format == "online"


def test_st_petersburg_is_a_homonym_resolved_only_by_evidence():
    r = n("St. Petersburg")
    assert (r.city, r.region, r.country) == ("St. Petersburg", None, None)
    assert n("Saint Petersburg").country is None and n("St Petersburg").country is None
    assert n("St Petersburg, Russia").country == "Russia"
    assert n("St. Petersburg", region="Russia").country == "Russia"
    assert n("St. Petersburg, Russia").country == "Russia"
    r = n("St. Petersburg", region="Florida")
    assert (r.country, r.region) == (US, "Florida")
    assert n("St. Petersburg, FL 33701").country == US


def test_webinar_title_with_a_physical_venue_is_left_alone():
    r = n("London", fmt="in_person", venue="Royal Society of Medicine", title="Webinar-style evening: ...")
    assert r.event_format == "in_person"
    assert n(None, fmt="in_person", venue="Lecture Theatre 3", title="Virtual Reality in surgery").event_format == "in_person"


def test_unset_format_with_online_title_becomes_online_but_unset_stays_unset_otherwise():
    assert n(None, fmt=None, title="E-learning: sepsis").event_format == "online"
    assert n("Geneva", fmt=None).event_format is None


def test_hybrid_and_online_rows_are_not_downgraded_and_keep_their_place():
    assert n(None, fmt="hybrid", title="Webinar").event_format == "hybrid"
    r = n("Glasgow", fmt="online", title="Livingstone Fellowship")
    assert (r.city, r.region, r.event_format) == ("Glasgow", "Scotland", "online")


def test_in_person_and_online_wording_gives_hybrid():
    r = n("In person and Online", region="United Kingdom")
    assert r.event_format == "hybrid" and r.city is None
    r = n("London SE24 0HJ & Online")
    assert (r.city, r.event_format) == ("London", "hybrid")


# ---------------------------------------------------------------- invariants
CASES = [("San Diego Convention Center", None, None), ("Woodland Grange, Royal Leamington Spa, CV32 6RN", None, None),
         ("Kent", None, None), ("UK", "England", None), ("Lugano", "Switzerland", None), ("TBC", None, None),
         ("Online & In-Person", None, None), ("Perth", None, None), ("Salen", None, None), ("Lima and Arequipa", "Peru", None),
         (None, "California, USA", None), ("Hull\nHU3 2JZ", "Yorkshire and the Humber", None)]


@pytest.mark.parametrize("city,region,venue", CASES)
def test_idempotent(city, region, venue):
    a = n(city, region, venue)
    b = normalise(venue_name=a.venue_name, city=a.city, region=a.region, event_format=a.event_format, prior_country=a.country)
    assert (b.city, b.region, b.country, b.venue_name, b.event_format) == (a.city, a.region, a.country, a.venue_name, a.event_format)


def test_unchanged_clean_row_has_no_reasons_beyond_derived_fields():
    r = n("Edinburgh", region="Scotland", venue="Royal College of Physicians of Edinburgh")
    assert [x for x in r.reasons if x.startswith(("city_", "venue_", "format_", "region_"))] == []


def test_normalise_row_patch_only_has_changed_columns():
    row = {"city": "LONDON", "region": "London", "venue_name": "RSM", "event_format": "in_person", "conference_name": "X"}
    patch, res = L.normalise_row(row)
    assert patch == {"city": "London", "country": UK}
    patch2, _ = L.normalise_row(row, include_country=False)
    assert patch2 == {"city": "London"}


# ---------------------------------------------------------------- data integrity
def test_vocabulary_files_are_consistent():
    v = L.vocab()
    assert len(v["uk_regions"]) == 12 and len(set(v["countries"])) == len(v["countries"])
    uk = json.loads((DATA / "uk_places.json").read_text())
    world = json.loads((DATA / "world_cities.json").read_text())
    pcs = json.loads((DATA / "uk_postcode_areas.json").read_text())["areas"]
    assert set(uk["places"].values()) <= set(v["uk_regions"])
    assert set(uk["counties"].values()) <= set(v["uk_regions"])
    assert set(pcs.values()) <= set(v["uk_regions"])
    assert {c for c, _s in world["cities"].values()} <= set(v["countries"])
    assert {c for c in world["areas"].values()} <= set(v["countries"])
    assert all(a in uk["places"] for a in uk["aliases"].values())
    assert all(a in world["cities"] or a in world["alternates"] for a in world["aliases"].values())
    assert {s for _c, s in world["cities"].values() if s} <= set(v["us_states"])
    raw = json.loads((DATA / "location_vocab.json").read_text())
    assert set(raw["country_aliases"].values()) <= set(raw["countries"])
    assert len(uk["places"]) >= 400


# ---------------------------------------------------------------- database.py hook
class _Q:
    def __init__(self, sb, table):
        self.sb, self.table, self.op, self.payload, self.cols = sb, table, None, None, None

    def select(self, cols="*", **kw):
        self.op, self.cols = "select", cols
        return self

    def insert(self, p):
        self.op, self.payload = "insert", p
        return self

    def update(self, p):
        self.op, self.payload = "update", p
        return self

    def eq(self, *a):
        return self

    def limit(self, *a):
        return self

    def execute(self):
        sb = self.sb
        if self.op == "select":
            if "country" in self.cols and not sb.has_country:
                raise Exception("42703 column conferences.country does not exist")
            return SimpleNamespace(data=sb.stored)
        sb.writes.append((self.table, self.op, self.payload))
        return SimpleNamespace(data=self.payload if isinstance(self.payload, list) else [{"id": 77}])


class _SB:
    def __init__(self, has_country=True, stored=None):
        self.has_country, self.stored, self.writes = has_country, stored or [], []

    def table(self, name):
        return _Q(self, name)


@pytest.fixture
def sb(monkeypatch):
    def make(**kw):
        fake = _SB(**kw)
        monkeypatch.setattr(database, "supabase", fake)
        monkeypatch.setattr(database, "_COUNTRY_COLUMN", {})
        return fake
    return make


def test_insert_writes_normalised_location_with_country(sb, caplog):
    fake = sb()
    with caplog.at_level(logging.INFO, logger="database"):
        database.insert_conference({"conference_name": "X", "city": "San Diego Convention Center", "region": "California, USA",
                                    "venue_name": None, "event_format": "in_person"})
    table, op, row = fake.writes[0]
    assert (table, op) == ("conferences", "insert")
    assert (row["city"], row["region"], row["country"], row["venue_name"]) == ("San Diego", "California", US, "San Diego Convention Center")
    text = caplog.text
    assert "city 'San Diego Convention Center' -> 'San Diego' [city_cleaned]" in text
    assert "country None -> 'United States' [country_from_city]" in text


def test_insert_before_the_migration_does_not_write_country(sb):
    fake = sb(has_country=False)
    database.insert_conference({"conference_name": "X", "city": "Lugano", "event_format": "in_person"})
    row = fake.writes[0][2]
    assert "country" not in row and row["city"] == "Lugano"


def test_insert_untouched_row_keeps_keys(sb):
    fake = sb()
    database.insert_conference({"conference_name": "X", "event_format": "in_person"})
    row = fake.writes[0][2]
    assert "city" not in row and "region" not in row and row.get("country") is None or "country" not in row


def test_insert_never_fails_because_of_the_normaliser(sb, monkeypatch):
    fake = sb()
    monkeypatch.setattr(database.location, "normalise_row", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert database.insert_conference({"conference_name": "X", "city": "Lugano"}) == 77
    assert fake.writes[0][2]["city"] == "Lugano"


def test_update_merges_with_stored_row_and_only_touches_changed_columns(sb):
    fake = sb(stored=[{"city": "Newcastle upon Tyne", "region": "North East", "venue_name": "RVI", "event_format": "in_person",
                       "conference_name": "X", "country": UK}])
    database.update_conference(5, {"city": "Newcastle", "last_seen_at": "t"})
    _t, op, p = fake.writes[0]
    assert op == "update"
    assert p["city"] == "Newcastle upon Tyne" and p["last_seen_at"] == "t" and p["updated_at"]
    assert "venue_name" not in p and "event_format" not in p


def test_update_without_location_keys_does_not_read_or_normalise(sb):
    fake = sb(stored=[{"city": "x"}])
    database.update_conference(5, {"last_seen_at": "t"})
    assert fake.writes[0][2].keys() == {"last_seen_at", "updated_at"}


def test_update_with_only_a_description_writes_no_row_and_reads_nothing(sb, monkeypatch):
    """The description never reaches the table (it is source text); a change set that held nothing else writes nothing."""
    import description_store
    saved = []
    monkeypatch.setattr(description_store, "save_source_text", lambda c, cid, text, origin: saved.append((cid, origin)) or True)
    fake = sb(stored=[{"city": "x"}])
    database.update_conference(5, {"description": "A practical programme on acute kidney injury for foundation trainees."})
    assert fake.writes == [] and saved == [(5, "extractor")]


def test_update_fills_missing_region_and_country_for_a_stored_city(sb):
    fake = sb(stored=[{"city": "Glasgow", "region": None, "venue_name": None, "event_format": "in_person",
                       "conference_name": "X", "country": None}])
    database.update_conference(5, {"venue_name": "Hall"})
    p = fake.writes[0][2]
    assert (p["region"], p["country"]) == ("Scotland", UK)


def test_sessions_are_normalised(sb):
    fake = sb()
    database.insert_course_sessions(3, [{"start_date": "2027-01-01", "city": "Edinburgh - RCSEd", "region": None, "venue_name": None},
                                        {"start_date": "2027-02-01", "city": "Online", "region": None, "venue_name": None}])
    rows = fake.writes[0][2]
    assert (rows[0]["city"], rows[0]["region"], rows[0]["country"]) == ("Edinburgh", "Scotland", UK)
    assert rows[1]["city"] is None
    assert "event_format" not in rows[0]


# ---------------------------------------------------------------- FV-loc: venue vs city conflicts (live before-values, read 2026-12-04)
_LIVE = [  # id, city, stored region, venue_name (as stored, trimmed), format, expected reason
    (1320, "Manchester", "Scotland", "SEC Glasgow, Scottish Event Campus, Glasgow, G3 8YW, United Kingdom Also of Interest British Society for Antimicrobial Chemotherapy's (BSAC) Antimicrobial Susceptibility Testing (AST) Hot Topic Webina", "in_person"),
    (1323, "Glasgow", None, "Novotel London West, 1 Shortlands, Hammersmith, London , W6 8DR , United Kingdom Also of Interest 21st Annual Sickle Cell & Thalassaemia Conference 07 October 2026 London UK Complete Chronic Lymphocyt", "online"),
    (1325, "Glasgow", None, "The Christie NHS FT , Education Centre (Dept 17), Wilmslow Road, Manchester, M20 4BX, United Kingdom Also of Interest 21st Annual Sickle Cell & Thalassaemia Conference 07 October 2026 London UK Comple", "online"),
    (2591, "Manchester", None, "QEII Centre, Broad Sanctuary, London, SW1P 3EE, United Kingdom Also of Interest 21st Annual Sickle Cell & Thalassaemia Conference 07 October 2026 London Infection Prevention and Control (IPC) Partners", "online"),
    (2877, "Liverpool", None, "QEII Centre, Broad Sanctuary, London, SW1P 3EE, United Kingdom Also of Interest St Mark's Gastrointestinal Histopathology Workshop 13 October 2026 Current Thinking in Haematological Malignancies (Manc", "hybrid"),
    (1169, "Kettering", None, "University Hospital of Hartlepool, Holdforth Road, Hartlepool, TS24 9AH", "in_person"),
    (547, "London", None, "Postgraduate Medical Education Centre Hucknall Road NOTTINGHAM NG5 1PB United Kingdom someone@nhs.example View in Google Maps Booking details Pricing notes: Full price: \u00a3500.00 Please ensure you ar", "in_person"),
    (4047, None, None, "London Hilton Heathrow Airport Terminal 5, Poyle Road, Colnbrook, Heathrow, SL3", "online"),
    (3522, "Glasgow", None, "The Hallam Conference Centre London Time: 12:45pm through to evening on Friday.", "hybrid"),
]


@pytest.mark.parametrize("cid,city,region,venue,fmt", _LIVE, ids=[str(r[0]) for r in _LIVE])
def test_venue_pointing_at_another_region_never_derives_a_region(cid, city, region, venue, fmt):
    r = normalise(venue_name=venue, city=city, region=region, event_format=fmt)
    assert "region_conflict_venue" in r.reasons
    assert r.region == region                       # the stored value is kept, nothing derived (1320 stays Scotland)
    assert r.country == UK                          # both texts are UK: they agree on the country
    if cid == 4047:
        assert r.city is None                       # the city is not taken from a text whose postcode says Slough
    else:
        assert r.city == city


def test_conflict_between_two_countries_sets_no_country():
    r = n("Edinburgh", venue="Pune, India")
    assert r.country is None and "country_conflict_venue" in r.reasons
    r = n("Los Angeles", region="United States", venue="Washington, D.C.")
    assert (r.region, r.country) == (None, US) and "region_conflict_venue" in r.reasons   # country name moves to country


def test_agreeing_venue_still_derives_the_region_and_a_postcode_agrees_with_its_city():
    assert n("Glasgow", venue="SEC Glasgow, G3 8YW").region == "Scotland"
    r = n("London", venue="Novotel London West, Hammersmith, W6 8DR")
    assert (r.region, r.country) == ("London", UK) and "region_conflict_venue" not in r.reasons


# ---------------------------------------------------------------- FV-loc: known venues are whole names, postcode first
def test_royal_college_of_physicians_other_institutions_are_not_the_london_college():
    r = n(venue="Royal College of Physicians of Edinburgh")
    assert (r.city, r.region, r.country) == ("Edinburgh", "Scotland", UK)
    r = n(venue="Royal College of Physicians and Surgeons of Glasgow")
    assert (r.city, r.region, r.country) == ("Glasgow", "Scotland", UK)
    r = n(venue="Royal College of Physicians of Ireland, Dublin")
    assert r.country == "Ireland" and r.country != UK
    r = n(venue="Royal College of Physicians, London")
    assert (r.city, r.region) == ("London", "London")
    assert n(venue="Royal College of Physicians").city == "London"


def test_a_postcode_is_checked_before_a_known_venue_name():
    r = n(venue="Royal College of Physicians, Hospital Road, Leeds LS1 3EX")
    assert r.region == "Yorkshire and the Humber"


# ---------------------------------------------------------------- FV-loc: homonyms need a hint
@pytest.mark.parametrize("name", ["Richmond", "Washington", "Portland"])
def test_us_uk_homonyms_have_no_default_country(name):
    for r in (n(venue=name), n(name)):
        assert r.country is None
    assert n(name, region="United Kingdom").country == UK or name == "Portland"


def test_washington_variants():
    assert n(venue="Washington").country is None
    r = n(venue="Washington, DC")
    assert (r.country, r.region) == (US, "District of Columbia")
    r = n(venue="Washington, Tyne and Wear")
    assert (r.country, r.region) == (UK, "North East")
    assert n(venue="Washington, D.C.").country == US


def test_richmond_follows_the_row_hint():
    r = n("Richmond", region="Virginia")
    assert (r.country, r.region) == (US, "Virginia")
    assert n("Richmond", region="Surrey").country == UK


def test_ambiguous_names_in_the_gazetteers_are_never_guessed():
    world = json.loads((DATA / "world_cities.json").read_text())
    uk = json.loads((DATA / "uk_places.json").read_text())
    ukkeys = {L._key(k) for k in uk["places"]} | {L._key(k) for k in uk["aliases"]}
    default = {L._key(k) for k in uk["_meta"]["uk_default_on_collision"]}
    for name in ("Richmond", "Washington", "Portland"):
        assert name not in world["cities"] and name in world["alternates"]
    for name in world["cities"]:
        k = L._key(name)
        if k in ukkeys and k not in default:
            assert n(name).country is None, name       # in both gazetteers, no default: needs a hint


# ---------------------------------------------------------------- FV-loc: region that is a country name / dict venue
def test_live_2829_and_rcog_london_rows_keep_region_and_report():
    r = normalise(venue_name="75, Bournemouth Road, Chandlers Ford, Eastleigh, SO53 3AP, United Kingdom", city="Southampton",
                  region="Bangladesh", event_format="in_person")
    assert (r.region, r.country) == (None, None) and "country_conflict_city_vs_region" in r.reasons
    for region, venue in (("Denmark", "Regional Hospital Viborg"), ("India", "Hotel Essentia, Indore")):
        r = normalise(venue_name=venue, city="London", region=region, event_format="in_person")
        assert r.region is None and r.country is None
        assert {"country_conflict_city_vs_region", "country_conflict_venue", "region_conflict_venue"} & set(r.reasons)


def test_region_that_is_a_country_name_moves_to_country_when_the_city_agrees_or_is_unknown():
    r = n("Leiden", region="Netherlands")
    assert (r.region, r.country) == (None, "Netherlands")
    r = n(None, region="Brazil")
    assert (r.region, r.country) == (None, "Brazil")


def test_dict_string_venue_is_nulled_with_a_reason():
    r = normalise(venue_name="{'images': [], 'linkedItemCodenames': [], 'linkedItems': [], 'links': []", city="Barcelona",
                  region=None, event_format="in_person")
    assert r.venue_name is None and "venue_dict_string" in r.reasons and (r.city, r.country) == ("Barcelona", "Spain")


def test_conflict_rows_keep_only_a_canonical_stored_region():
    r = normalise(venue_name="75, Bournemouth Road, Chandlers Ford, Eastleigh, SO53 3AP, United Kingdom", city="Southampton",
                  region="Bangladesh", event_format="in_person")
    assert r.region is None and r.country is None and "region_noncanonical_removed_on_conflict" in r.reasons
    r = normalise(venue_name="Copenhagen", city="London", region="United Kingdom", event_format="in_person")
    assert r.region is None and "region_noncanonical_removed_on_conflict" in r.reasons
    r = normalise(venue_name="SEC Glasgow, G3 8YW", city="Manchester", region="Scotland", event_format="in_person")
    assert r.region == "Scotland" and "region_noncanonical_removed_on_conflict" not in r.reasons


# ---------------------------------------------------------------- FV2-loc: US/Canada/county evidence inside venue text
@pytest.mark.parametrize("city,venue", [
    ("Cambridge", "Harvard Medical School, MA 02115"),
    ("Birmingham", "UAB, Birmingham, AL 35294"),
    ("Manchester", "Manchester, NH 03101"),
    ("London", "Western University, London ON N6A"),
    ("Aberdeen", "Aberdeen, South Dakota"),
    ("Paris", "Paris, Texas"),
])
def test_foreign_evidence_in_venue_fails_closed(city, venue):
    r = n(city, venue=venue)
    assert r.region is None and r.country is None, r
    assert "country_conflict_venue" in r.reasons or "region_conflict_venue" in r.reasons


def test_stored_canonical_region_kept_on_conflict():
    r = n("Cambridge", region="East of England", venue="Harvard Medical School, MA 02115")
    assert (r.region, r.country) == ("East of England", None)


def test_athens_with_stored_region_georgia_is_a_conflict_not_junk():
    r = n("Athens", region="Georgia")
    assert (r.city, r.region, r.country) == ("Athens", "Georgia", None)
    assert "country_conflict_city_vs_region" in r.reasons and "region_dropped_non_canonical" not in r.reasons


def test_boston_lincolnshire_session_is_never_massachusetts():
    # production course_session bcf7ccc0-4066-431f-8da7-5a51624f889b (course 1548)
    r = n("Boston", venue="United Lincolnshire Hospitals NHS Trust")
    assert r.region != "Massachusetts" and r.country != US
    assert (r.region, r.country) == (None, None)


def test_bare_boston_writes_nothing_but_hinted_boston_resolves():
    r = n("Boston")
    assert (r.city, r.region, r.country) == ("Boston", None, None)
    assert (n("Boston", region="Massachusetts").country, n("Boston, MA 02115").country) == (US, US)
    assert n("Boston", region="Massachusetts").region == "Massachusetts"


def test_county_word_inside_venue_is_uk_evidence_but_us_towns_are_not():
    d = L._get()
    assert L._county_in_text("United Lincolnshire Hospitals NHS Trust", d) == {"East Midlands"}
    for txt in ("Kent State University", "Cleveland Clinic", "University of New Hampshire", "Berkshire Medical Center",
                "Norfolk Convention Center", "Suffolk University"):
        assert L._county_in_text(txt, d) == set(), txt


def test_us_venue_with_state_zip_keeps_us_city():
    r = n("Chicago", venue="Hyatt Regency, IL 60601")
    assert (r.city, r.region, r.country) == ("Chicago", "Illinois", US)


@pytest.mark.parametrize("city", ["Val d'Isère", "Val d’Isère"])
def test_apostrophe_city_is_not_junk(city):
    r = n(city)
    assert r.city == "Val d'Isère" and r.country == "France" and "city_nulled_junk" not in r.reasons


# ---------------------------------------------------------------- FV4: online markers are whole segments
@pytest.mark.parametrize("venue,fmt,expect", [
    ("Teams Valley Conference Centre", "in_person", "in_person"),
    ("Remote Medicine Centre", "in_person", "in_person"),
    ("Zoom Room, Hilton Hotel", "in_person", "in_person"),
    ("The Digital Village", None, None),
    ("Zoom", None, "online"),
    ("Online", "in_person", "online"),
    ("Microsoft Teams", "in_person", "online"),
    ("Location Online", "in_person", "online"),
    ("Location: Online", "in_person", "online"),
    ("Venue – Online", "in_person", "online"),
    ("Format: Virtual", "in_person", "online"),
    ("Location Online\nZoom", "in_person", "online"),
    ("Online Learning Centre, Leeds", "in_person", "in_person"),
    ("Location: Leeds", "in_person", "in_person"),
])
def test_online_marker_is_a_whole_segment(venue, fmt, expect):
    r = n(venue=venue, fmt=fmt, title="GP update")
    assert r.event_format == expect


def test_title_marker_never_overrides_a_stated_venue_or_in_person_format():
    assert n(venue="Hilton Hotel", fmt="in_person", title="Webinar series").event_format == "in_person"
    assert n(venue="Hilton Hotel", fmt=None, title="Webinar series").event_format is None
    assert n(fmt=None, title="Webinar series").event_format == "online"


# ---------------------------------------------------------------- FV4: "City, ST" / "City, Province"
@pytest.mark.parametrize("text", ["Manchester, NH", "London, ON", "Sydney, Nova Scotia"])
def test_city_with_foreign_state_or_province_is_not_read_as_the_uk_or_australian_city(text):
    r = n(text)
    assert r.city == text and r.region is None and r.country is None


def test_halifax_is_the_canadian_city_only_when_the_text_says_so():
    for r in (n("Halifax, Nova Scotia"), n("Halifax", region="Canada")):
        assert (r.city, r.region, r.country) == ("Halifax", None, "Canada")
    for r in (n("Halifax"), n("Halifax", venue="Calderdale Royal Hospital"), n("Halifax", region="Yorkshire and the Humber")):
        assert (r.region, r.country) == ("Yorkshire and the Humber", UK)


@pytest.mark.parametrize("text,city,state", [("Durham, NC", "Durham", "North Carolina"), ("Birmingham, AL", "Birmingham", "Alabama")])
def test_city_with_us_state_code_resolves_to_the_us_place(text, city, state):
    r = n(text)
    assert (r.city, r.region, r.country) == (city, state, US)


@pytest.mark.parametrize("text", ["New Plymouth", "Plymouth Meeting", "East London", "Newport Beach"])
def test_partial_gazetteer_match_resolves_nothing(text):
    r = n(text)
    assert r.city == text and r.region is None and r.country is None and r.venue_name is None


def test_full_names_and_institutions_still_resolve():
    assert n("Plymouth").city == "Plymouth" and n("London").country == UK
    assert n("Imperial College London").city == "London"


# ---------------------------------------------------------------- FV4: real cities are not junk
@pytest.mark.parametrize("text,country", [
    ("St. Gallen", "Switzerland"), ("St Moritz", "Switzerland"),
    ("Palm Beach Gardens", US), ("Hilton Head", US), ("Castle Combe", UK),
])
def test_real_cities_with_road_or_venue_words_are_kept(text, country):
    r = n(text)
    assert r.city == text and r.country == country and "city_nulled_junk" not in r.reasons


def test_st_ives_is_kept_unplaced_not_nulled():
    r = n("St Ives")
    assert r.city == "St Ives" and r.country is None and r.region is None


# ---------------------------------------------------------------- RDISP D2d: session gap fill
def _gap(venue=None, city=None, region=None, country=None, address_text=None):
    return L.fill_session_gaps({"venue_name": venue, "city": city, "region": region, "country": country, "address_text": address_text})


def test_gap_cosford_and_leytonstone_get_region_from_gazetteer():
    p, _ = _gap("Midlands Air Ambulance", "Cosford")
    assert p == {"region": "West Midlands", "country": UK}
    assert _gap(None, "Leytonstone")[0]["region"] == "London"


def test_gap_gillingham_needs_evidence():
    assert _gap(None, "Gillingham")[0] == {}                                   # bare homonym: nothing written
    assert _gap("Medway NHS Foundation Trust", "Gillingham")[0]["region"] == "South East"
    assert _gap("Dorset Hotel", "Gillingham")[0]["region"] == "South West"
    assert _gap("Medway Dorset Hall", "Gillingham")[0] == {}                   # two readings: nothing
    assert _gap("Hall", "Gillingham", address_text="Gillingham ME7 5NY")[0]["region"] == "South East"


def test_gap_perth_and_boston_need_evidence():
    assert _gap("BASICS Scotland", "Perth")[0]["region"] == "Scotland"
    assert _gap("Perth Arena", "Perth")[0] == {}
    assert _gap("United Lincolnshire Hospitals NHS Trust", "Boston")[0]["region"] == "East Midlands"
    assert _gap(None, "Boston")[0] == {}


def test_gap_trust_fills_town_only_when_missing():
    p, why = _gap("Wirral University Teaching Hospital NHS Foundation Trust", None, "North West", UK)
    assert p == {"city": "Wirral"}
    p, _ = _gap("Wirral University Teaching Hospital NHS Foundation Trust", "Chester", "North West", UK)
    assert "city" not in p                                                     # a stated town is never overridden


def test_gap_multi_site_trust_writes_region_not_town():
    p, why = _gap("United Lincolnshire Hospitals NHS Trust")
    assert p == {"region": "East Midlands", "country": UK} and "trust_town" not in why
    p, _ = _gap("University Hospitals Sussex")
    assert p == {"region": "South East", "country": UK}


def test_gap_trust_never_contradicts_stored_region_or_town_region():
    p, why = _gap("Medway NHS Foundation Trust", None, "London", UK)
    assert p == {} and "trust_conflict_ignored" in why
    p, why = _gap("Medway NHS Foundation Trust", "Manchester", None, None)     # town in another region
    assert "region" not in p or p["region"] == "North West"
    assert "trust_conflict_ignored" in why


def test_gap_trust_match_is_exact_not_fuzzy():
    assert L.trust_for_venue("Wirral Hospital Car Park") is None
    assert L.trust_for_venue("Medway Maritime Hospital Simulation Suite") is None
    assert L.trust_for_venue("LMB, Royal Sussex County Hospital")["town"] == "Brighton"
    assert L.trust_for_venue("the Medway NHS Trust") is not None               # NHS/Foundation/Trust/The are dropped


def test_gap_never_overwrites_stored_values():
    p, _ = _gap("Midlands Air Ambulance", "Cosford", "Wales", UK)
    assert "region" not in p


# Resus local-centre towns (2026-12-05): every unambiguous centre town maps to its region;
# homonyms (Leigh, Gillingham) stay unmapped without evidence; the Isle of Man is not a UK region.
import pytest as _pytest_rc


@_pytest_rc.mark.parametrize("town,region", [
    ("Ashton-Under-Lyne", "North West"), ("Batley", "Yorkshire and the Humber"), ("Birchington", "South East"),
    ("Bishop's Stortford", "East of England"), ("Buckley", "Wales"), ("Chatham Maritime", "South East"),
    ("Cheam", "London"), ("Horncastle", "East Midlands"), ("Ibstock", "East Midlands"), ("Larbert", "Scotland"),
    ("Leatherhead", "South East"), ("Runwell", "East of England"), ("Shifnal", "West Midlands"),
    ("Staines-upon-Thames", "South East"), ("Torrington", "South West"), ("West Calder", "Scotland"),
    ("Leigh", None), ("Gillingham", None), ("Isle of Man", None),
])
def test_resus_centre_towns_map_to_regions(town, region):
    assert normalise(city=town).region == region


def test_stated_town_beats_a_place_inside_a_hall_name():
    got = normalise("Hyatt Regency Lake Washington", "Renton", "United States")
    assert (got.city, got.country) == ("Renton", "United States")
    assert normalise("University of Leeds", "Main hall").city == "Leeds"
