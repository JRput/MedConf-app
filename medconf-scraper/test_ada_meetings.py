"""ADA meetings extractor: listing blocks, place/date parsing, both fee-grid layouts, abstract info (offline fixtures dated 2026-12-02)."""
import re
from datetime import date
from pathlib import Path

from extractors import ada_meetings as ada
from extractors.tribe_events import html_to_lines

FIX = Path(__file__).parent / "test_fixtures"
TODAY = date(2026, 12, 2)


def _read(name):
    return (FIX / name).read_text()


def _text(name):
    return " ".join(html_to_lines(re.sub(r"(?is)<(script|style|svg|nav|header|footer)\b.*?</\1>", " ", _read(name))))


def test_listing_yields_the_three_professional_meetings():
    shells = {s["listing_title"]: s for s in ada.parse_listing(_read("ada_meetings_listing.html"), TODAY)}
    assert set(shells) == {"Diabetes Technology Meeting", "Clinical Update Conference", "Scientific Sessions"}
    ss = shells["Scientific Sessions"]
    assert (ss["title"], ss["start_date"], ss["end_date"]) == ("ADA Scientific Sessions 2027", "2027-06-18", "2027-06-21")
    assert ss["booking_url"] == "https://professional.diabetes.org/scientific-sessions" and ss["city"] == "Washington, D.C."
    assert ss["venue_name"] == "Walter E. Washington Convention Center"
    cuc = shells["Clinical Update Conference"]
    assert (cuc["start_date"], cuc["end_date"], cuc["city"]) == ("2027-02-05", "2027-02-07", "Houston")
    assert cuc["register_url"] == "https://corereg.cmrus.com/adacuc2027/"
    dtm = shells["Diabetes Technology Meeting"]
    assert (dtm["start_date"], dtm["end_date"]) == ("2027-11-02", "2027-11-04") and "city" not in dtm   # no place stated: never guessed
    assert dtm["booking_url"].endswith("/meetings/diabetes-technology-meeting")


def test_listing_skips_non_meeting_blocks_and_past_meetings():
    assert ada.parse_listing(_read("ada_meetings_listing.html"), date(2027, 8, 1))[0]["listing_title"] == "Diabetes Technology Meeting"
    titles = [s["listing_title"] for s in ada.parse_listing(_read("ada_meetings_listing.html"), TODAY)]
    assert not any(re.search(r"(?i)news|institute|resources", t) for t in titles)


def test_community_events_are_excluded():
    html = "<main><h2>Tour de Cure 2027</h2><p>Ride on June 5, 2027 in Dallas, Texas.</p><h2>Step Out Walk</h2><p>May 9, 2027</p></main>"
    assert ada.parse_listing(html, TODAY) == []


def test_date_spans():
    assert ada.parse_date_span("taking place from February 5–7,\xa02027, in Houston") == ("2027-02-05", "2027-02-07")
    assert ada.parse_date_span("June 28 - July 1, 2027") == ("2027-06-28", "2027-07-01")
    assert ada.parse_date_span("on November 2, 2027") == ("2027-11-02", "2027-11-02")
    assert ada.parse_date_span("no date here") == (None, None)


def test_place_needs_explicit_city_state():
    assert ada.parse_place("Join us in Houston, Texas, from February 5") ["city"] == "Houston"
    assert ada.parse_place("Save the date for the 2027 DTM, taking place November 2–4, 2027!") == {}


def test_scientific_sessions_fee_grid_has_all_timeframes_and_both_modes():
    tiers = ada.parse_fee_tables(_read("ada_ss_registration.html"), TODAY)
    by = {t["tier_label"]: t for t in tiers}
    assert len(tiers) == 30 and {t["currency"] for t in tiers} == {"USD"}
    assert by["In-person · Member · Early bird"]["price_gbp"] == 710.0
    assert by["In-person · Member · Early bird"]["early_bird_deadline"] == "2027-03-04"
    assert by["In-person · Non-Member · Final"]["price_gbp"] == 1200.0 and not by["In-person · Non-Member · Final"]["is_early_bird"]
    assert by["On-demand only · Member · Advance"]["price_gbp"] == 710.0     # same label text, different mode, different price
    assert by["In-person · One Day Registration (Non-Member) · Final"]["price_gbp"] == 560.0
    assert all(len(t["tier_label"]) <= 120 for t in tiers)


def test_cuc_fee_grid_reads_dates_from_header_cells():
    tiers = ada.parse_fee_tables(_read("ada_cuc_registration.html"), TODAY)
    by = {t["tier_label"]: t for t in tiers}
    assert len(tiers) == 32
    assert by["In-person · Physician (Member) · Early bird"]["price_gbp"] == 485.0
    assert by["In-person · Physician (Member) · Early bird"]["early_bird_deadline"] == "2026-12-10"
    assert by["On-demand only · Government/Military · Advance/Final"]["price_gbp"] == 240.0


def test_no_fee_tables_means_no_tiers():
    assert ada.parse_fee_tables(_read("ada_dtm.html"), TODAY) == []


def test_abstract_deadline_and_late_breaking_window():
    info = ada.parse_abstract_info(_text("ada_scientific_sessions.html"), _text("ada_ss_abstracts.html"))
    assert info["abstract_deadline"] == "2027-01-05" and info["abstract_open"] is True
    assert info["abstract_deadline_note"] == "Late-breaking abstracts accepted 2027-01-25 to 2027-03-08"
    assert ada.parse_abstract_info(_text("ada_dtm.html")) == {}


def test_own_sub_pages_are_found_under_the_event_path_only():
    links = ada._own_links(_read("ada_scientific_sessions.html"), "https://professional.diabetes.org/scientific-sessions", "/scientific-sessions")
    assert "https://professional.diabetes.org/scientific-sessions/registration-information" in links
    assert all(u.startswith("https://professional.diabetes.org/scientific-sessions/") for u in links)
