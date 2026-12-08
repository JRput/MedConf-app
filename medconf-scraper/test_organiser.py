"""Brief F item 5: organiser attribution - the shared helper and the extractors that emit `organiser_name`."""
import json
from pathlib import Path

import pytest

from extractors.organiser import clean_organiser_name, find_organiser, looks_like_person, organiser_from_host

FIX = Path(__file__).parent / "test_fixtures"
LINC = (FIX / "contract" / "linc_3319_page.txt").read_text()


# ---------------------------------------------------------------- value rules
@pytest.mark.parametrize("raw,out", [
    ("Provascular GmbH", "Provascular GmbH"),
    ("Hospital Procedures Consultants", "Hospital Procedures Consultants"),
    ("ACEP", "ACEP"),
    ("St. Mary's Hospital", "St. Mary's Hospital"),
    ("Royal College of Surgeons (RCS) - London", "Royal College of Surgeons (RCS)"),
    ("Orsi Academy. Contact us for details", "Orsi Academy"),
    ("<a href='/x'>ISUOG</a>", "ISUOG"),
    ({"organizer": "Sepsis Trust"}, "Sepsis Trust"),
])
def test_clean_keeps_organisations(raw, out):
    assert clean_organiser_name(raw) == out


@pytest.mark.parametrize("raw", [
    "Dr Jane Smith", "Prof. A. Khan", "Thomas Grabham", "Stella", "Arthrex", "Jane Doe",
    "TBC", "N/A", "see website", "the Society", "the organisers", "us", "",
    "events@example.org", "https://example.org", "+44 20 7123 4567", "x" * 130, None,
])
def test_clean_refuses_people_placeholders_and_contact_details(raw):
    assert clean_organiser_name(raw) is None


def test_person_rule():
    assert looks_like_person("Jane Doe") and looks_like_person("Dr Who") and looks_like_person("A. Smith")
    assert not looks_like_person("Royal College of Radiologists") and not looks_like_person("OHIO CHAPTER ACEP")
    assert not looks_like_person("Provascular GmbH")


# ---------------------------------------------------------------- find_organiser: the order of evidence
LD = """<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"Event","name":"X",
"organizer":{"@type":"Organization","name":"European Society of Anaesthesiology"}}</script></head>
<body><main><p>Organised by: Some Other Body Ltd</p></main></body></html>"""


def test_json_ld_wins_over_labels():
    assert find_organiser(LD, {}) == "European Society of Anaesthesiology"


def test_json_ld_list_and_string_forms():
    html = '<script type="application/ld+json">{"@type":"Event","organizer":[{"@type":"Person","name":"Jane Doe"},{"@type":"Organization","name":"BSH"}]}</script>'
    assert find_organiser(html, {}) == "BSH"
    html = '<script type="application/ld+json">{"@graph":[{"@type":"Event","organizer":"Royal College of Surgeons"}]}</script>'
    assert find_organiser(html, {}) == "Royal College of Surgeons"
    html = '<script type="application/ld+json">{"@type":"Event","organizer":{"@type":"Person","name":"Jane Doe"}}</script>'
    assert find_organiser(html, {}) is None


def test_tribe_row_then_tribe_html_then_labels():
    assert find_organiser("", {"organizer": "Sepsis Trust"}) == "Sepsis Trust"
    assert find_organiser("", {"organizer": [{"organizer": "Sepsis Trust"}]}) == "Sepsis Trust"
    assert find_organiser("", {"organizer": [{"organizer": "Dr Jane Smith"}]}) is None
    html = '<dl><dd class="tribe-organizer"><a href="/o">Faculty of Pain Medicine</a></dd></dl>'
    assert find_organiser(html, {}) == "Faculty of Pain Medicine"
    html = "<main><p>Organised by: Some Other Body Ltd</p></main>"
    assert find_organiser(html, {"organizer": "Sepsis Trust"}) == "Sepsis Trust"      # Tribe before labelled lines


def test_labelled_line_in_main_content():
    assert find_organiser("<main><p><strong>Organised by:</strong> Provascular GmbH</p></main>", {}) == "Provascular GmbH"
    assert find_organiser("<article><p>Hosted by: Leeds Teaching Hospitals NHS Trust</p></article>", {}) == "Leeds Teaching Hospitals NHS Trust"
    assert find_organiser("<div><dt>Organizer</dt><dd>Orsi Academy</dd></div>", {}) == "Orsi Academy"
    assert find_organiser("<div>Organiser:<br>Cardiff University</div>", {}) == "Cardiff University"
    assert find_organiser("<p>Run by: Lister Education Centre Ltd.</p>", {}) == "Lister Education Centre Ltd"


def test_label_in_footer_nav_or_aside_is_ignored():
    for chrome in ("footer", "nav", "header", "aside"):
        assert find_organiser(f"<{chrome}>Organised by: Bad Body Ltd</{chrome}><main><p>Intro text</p></main>", {}) is None


def test_prose_is_not_a_label():
    assert find_organiser("<p>Organised by the department for several years, this course covers anatomy. It is popular.</p>", {}) is None


def test_person_and_placeholder_values_give_none():
    assert find_organiser("<p>Organised by: Dr Jane Smith</p>", {}) is None
    assert find_organiser("<p>Organiser: TBC</p>", {}) is None
    assert find_organiser("<p>Organised by: the Society</p>", {}) is None


def test_listing_society_is_never_a_fallback():
    row = {"society": "BSGE", "source_society": "BSGE", "conference_name": "RCOG World Congress 2027"}
    assert find_organiser("<main><p>A congress in Kuala Lumpur.</p></main>", row, source_society="BSGE") is None
    assert find_organiser(None, row, source_society="BSGE") is None
    assert find_organiser("", None) is None


def test_the_page_may_name_the_listing_society_itself():
    assert find_organiser("<p>Organised by: BSGE</p>", {}, source_society="BSGE") == "BSGE"


def test_linc_fixture_text_has_no_html_but_labelled_lines_still_work():
    """The saved page text is plain lines, not HTML: 'Organised by: Provascular GmbH' is found as a labelled line."""
    assert find_organiser(LINC, {}) == "Provascular GmbH"


def test_malformed_input_never_raises():
    assert find_organiser("<script type='application/ld+json'>{bad json</script><p>Organiser:", {"organizer": 12}) is None


@pytest.mark.parametrize("url,name", [
    ("https://www.rcog.org.uk/careers-and-training/x/registration/", "Royal College of Obstetricians and Gynaecologists"),
    ("https://events.rcseng.ac.uk/a", "Royal College of Surgeons of England"),
    ("https://example.com/rcog.org.uk", None), ("https://notrcog.org.uk/", None), ("", None), (None, None),
])
def test_host_map(url, name):
    assert organiser_from_host(url) == name


# ---------------------------------------------------------------- BSGE
def test_bsge_rcog_world_congress_row_2705():
    from extractors.bsge import BsgeExtractor
    html = (FIX / "bsge_rcog_world_congress_2027_2026-12-08.html").read_text()
    out = BsgeExtractor({"id": 61, "source_name": "BSGE"}).detail_from_html(html, {"title": "RCOG World Congress 2027"}, lambda p: None)
    assert out["organiser_name"] == "Royal College of Obstetricians and Gynaecologists"
    assert out["society"] == "BSGE"                                       # the listing society is still recorded separately


def test_bsge_third_party_with_a_personal_contact_gets_no_organiser():
    from extractors.bsge import BsgeExtractor, event_table
    html = (FIX / "bsge_third_party_conference_2026-12-08.html").read_text()
    assert event_table(html)["name"]["text"] == "Jane Doe"
    out = BsgeExtractor({"id": 61, "source_name": "BSGE"}).detail_from_html(html, {"title": "4th International Conference"}, lambda p: None)
    assert "organiser_name" not in out


def test_bsge_name_cell_counts_only_when_it_is_an_organisation():
    from extractors.bsge import organiser_from_table
    def page(site, name):
        return (f'<table class="eventinfotable"><tr><td>Website</td><td><a href="{site}">{site}</a></td></tr>'
                f'<tr><td>Name</td><td>{name}</td></tr></table>')
    assert organiser_from_table(page("https://congress.example.org/", "Medical Education Society Ltd")) == "Medical Education Society Ltd"
    assert organiser_from_table(page("https://congress.example.org/", "Events Team")) is None
    assert organiser_from_table(page("https://congress.example.org/", "Jane Doe")) is None
    assert organiser_from_table(page("https://congress.example.org/", "Conference Secretariat")) is None
    assert organiser_from_table("<p>no table</p>") is None


# ---------------------------------------------------------------- Tribe family
def _tribe_detail(organizer):
    from extractors.baets import BaetsExtractor
    ex = BaetsExtractor({"id": 99, "source_name": "t"})
    ev = {"title": "Masterclass", "url": "https://example.org/e/1", "start_date": "2099-05-01 09:00:00", "end_date": "2099-05-01 17:00:00",
          "description": "<p>Hands-on day.</p>", "organizer": organizer}
    shell = ex._to_shell(ev, "2000-01-01")
    return ex.extract_detail(None, shell, lambda p: None)


def test_tribe_emits_the_events_own_organizer():
    assert _tribe_detail([{"organizer": "Hospital Procedures Consultants"}])["organiser_name"] == "Hospital Procedures Consultants"
    assert _tribe_detail([{"organizer": "Royal Free London NHS Foundation Trust"}])["organiser_name"] == "Royal Free London NHS Foundation Trust"


@pytest.mark.parametrize("organizer", [[], None, [{"organizer": "Dr Jane Smith"}], [{"organizer": ""}], [{"organizer": "Jane Doe"}]])
def test_tribe_without_a_usable_organizer_leaves_it_unset(organizer):
    out = _tribe_detail(organizer)
    assert "organiser_name" not in out and out["society"]            # the society is recorded as `society`, never as the organiser


# ---------------------------------------------------------------- ENT UK
@pytest.mark.parametrize("fixture,name", [
    ("ent_uk_event_balance_course.html", "ENT UK Enterprises Ltd"),      # "ENTUK Enterprises Ltd of ENT UK Enterprises Ltd"
    ("ent_uk_event_bsfps.html", "ENT UK"),                              # "Events Team of ENT UK": the contact label is dropped
    ("ent_uk_event_bshent.html", "ENT UK"),
    ("ent_uk_event_trauma_course.html", "ENTUK Enterprises Ltd"),
])
def test_ent_uk_organiser_from_the_page(fixture, name):
    from extractors.ent_uk import organiser_of_page
    assert organiser_of_page((FIX / fixture).read_text()) == name


def test_ent_uk_third_party_organiser_is_the_named_body_not_ent_uk():
    from extractors.ent_uk import organiser_of_page
    html = '<p><strong>Organised by: </strong><a href="mailto:x@example.org">Jane Doe</a> of Royal College of Surgeons of Edinburgh</p>'
    assert organiser_of_page(html) == "Royal College of Surgeons of Edinburgh"
    assert organiser_of_page('<p><strong>Organised by: </strong>Royal College of Surgeons of Edinburgh</p>') == "Royal College of Surgeons of Edinburgh"
    assert organiser_of_page("<p>No organiser named</p>") is None and organiser_of_page("") is None
    assert organiser_of_page('<p><strong>Organised by: </strong>Jane Doe</p>') is None


def test_ent_uk_detail_emits_organiser_name(monkeypatch):
    from extractors import ent_uk
    html = (FIX / "ent_uk_event_bshent.html").read_text()
    monkeypatch.setattr(ent_uk.robots_gate, "allowed", lambda u: True)
    monkeypatch.setattr(ent_uk, "fetch_html", lambda *a, **k: html)
    ex = ent_uk.EntUkExtractor({"id": 171, "source_name": "ENT UK"})
    out = ex.extract_detail(None, {"title": "BSHENT", "booking_url": "https://www.entuk.org/events/1/x", "third_party": True}, lambda p: None)
    assert out["organiser_name"] == "ENT UK" and out["organiser_url"] == "https://www.entuk.org/events/1/x"
