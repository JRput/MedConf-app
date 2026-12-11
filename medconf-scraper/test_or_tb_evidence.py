"""OR-TB: the evidence readers find values that ARE on the event's page.

* a CPD value in a TABLE ROW (Resus' "CPD points" table: course | Candidates | Faculty) - the row must name this event,
  the value must be the candidate column's leading number;
* "held face to face at the <venue>" is a venue label;
* a footer / registered-office line is still no venue evidence;
* the RCSEng extractors read "15.25 CPD points" as 15 (they used to take the fraction: 25).
"""
from __future__ import annotations

from pathlib import Path

import pytest

import evidence
from evidence import EvidenceText, find, text_from_html

FIX = Path(__file__).parent / "test_fixtures"


def _corpus(name: str, url: str = "https://example.org/e", title=None):
    html = (FIX / name).read_text(encoding="utf-8")
    return [EvidenceText(url, "own_page", "page", text_from_html(html), evidence.main_headings(html),
                         evidence.main_text(html))]


RESUS = "or_tb_resus_cpd_ils.html"


# ---------------------------------------------------------------- Resus CPD table rows

@pytest.mark.parametrize("title,value,row", [
    ("ALS: 2 Day Course (Advanced Life Support) Course", 10, "ALS (two day course) 10"),
    ("ALS: Modular (Advanced Life Support) Course", 10, "ALS (two day course) 10"),
    ("e-ALS (Advanced Life Support) Course", 5, "e-ALS (one day course) 5"),
    ("ILS (Immediate Life Support) Course", 5, "ILS (one day course) 5"),
    ("ARNI (Advanced Resuscitation of the Newborn Infant) Course", 10, "ARNI (two day course) 10"),
    ("NLS (Newborn Life Support) Course", 5, "NLS / OH-NLS / NLS recertification 5"),
    ("NLS: Recertification (Newborn Life Support) Course", 5, "NLS / OH-NLS / NLS recertification 5"),
    ("OH-NLS (Out-of-Hospital Newborn Life Support) Course", 5, "NLS / OH-NLS / NLS recertification 5"),
    ("EPALS (European Paediatric Advanced Life Support) Course", 10, "EPALS (2-day) 10"),
    ("PILS (Paediatric Immediate Life Support) Course", 5, "PILS (one day course) 5"),
])
def test_resus_row_found_by_event_title(title, value, row):
    ev = find("cpd_points", value, _corpus(RESUS), title=title)
    assert ev is not None, title
    assert ev.snippet.startswith(row.split(" ")[0]) and row in ev.snippet
    assert ev.label == "Candidates"


def test_resus_row_found_without_title_via_the_page_h1():
    """the contract's corpus carries the page's headings: the first one is the course"""
    assert find("cpd_points", 5, _corpus(RESUS)) is not None


def test_resus_longest_row_label_wins():
    """e-ALS must use the e-ALS row (5), not the plain ALS row (10)"""
    c = _corpus(RESUS)
    assert find("cpd_points", 5, c, title="e-ALS (Advanced Life Support) Course") is not None
    assert find("cpd_points", 10, c, title="e-ALS (Advanced Life Support) Course") is None


@pytest.mark.parametrize("title,value", [
    ("PILS (Paediatric Immediate Life Support) Course", 10),     # the ALS / EPALS / ARNI rows say 10, PILS' row 5
    ("ILS (Immediate Life Support) Course", 10),                 # "(max 10 in any one year)" is a faculty remark
    ("ALS: 2 Day Course (Advanced Life Support) Course", 5),     # 5 is the FACULTY column of the ALS row
    ("Some Other Course Entirely", 5),                           # no row names this event
    ("Some Other Course Entirely", 10),
])
def test_resus_other_course_rows_and_other_columns_do_not_count(title, value):
    assert find("cpd_points", value, _corpus(RESUS), title=title) is None


def test_table_row_needs_a_cpd_table():
    """the same row shape under a non-CPD header is no CPD evidence"""
    text = "Fees\nCourse\tCandidates\tFaculty\nILS (one day course)\t5\t5\n"
    c = [EvidenceText("u", "own_page", "page", text, ("ils immediate life support course",))]
    assert find("cpd_points", 5, c) is None
    ok = "CPD points\nCourse\tCandidates\tFaculty\nILS (one day course)\t5\t5\n"
    c = [EvidenceText("u", "own_page", "page", ok, ("ils immediate life support course",))]
    assert find("cpd_points", 5, c) is not None


def test_table_row_unknown_event_fails_closed():
    """no title and no page heading: nothing says which row is ours"""
    text = "CPD points\nCourse\tCandidates\tFaculty\nILS (one day course)\t5\t5\nALS (two day course)\t10\t5\n"
    assert find("cpd_points", 5, [EvidenceText("u", "own_page", "page", text)]) is None


def test_pipe_flattened_text_table_and_header_row_in_the_block():
    text = ("Accreditation\nCPD points | Candidates | Faculty\nILS (one day course) | 5 | 3 (max 6)\n"
            "ALS (two day course) | 10 | 3\n")
    c = [EvidenceText("u", "own_page", "page", text)]
    assert find("cpd_points", 5, c, title="ILS (Immediate Life Support) Course") is not None
    assert find("cpd_points", 10, c, title="ILS (Immediate Life Support) Course") is None
    assert find("cpd_points", 3, c, title="ILS (Immediate Life Support) Course") is None   # faculty column
    assert find("cpd_points", 10, c, title="ALS Course") is not None


def test_candidate_column_is_found_wherever_it_is():
    text = "CPD points\nCourse\tFaculty\tDelegates\nILS (one day course)\t3\t5\n"
    c = [EvidenceText("u", "own_page", "page", text)]
    assert find("cpd_points", 5, c, title="ILS Course") is not None
    assert find("cpd_points", 3, c, title="ILS Course") is None


def test_structured_and_other_identities_unchanged():
    c = [EvidenceText("u", "subpage-other", "page", "CPD points\nCourse\tCandidates\nILS\t5\n")]
    assert find("cpd_points", 5, c, title="ILS Course") is None


# ---------------------------------------------------------------- RCSEng

def test_rcseng_decimal_cpd_is_evidenced_by_its_rounded_integer():
    c = _corpus("or_tb_rcseng_cpd_decimals.html")
    assert find("cpd_points", 7, c) is not None          # "7.25 CPD points" stored as 7 (validator rounds half up)
    assert find("cpd_points", 25, c) is None             # the old extractor's fraction
    assert find("cpd_points", 8.75, c) is not None


def test_rcseng_extractors_do_not_read_the_fraction():
    from extractors.rcseng_courses import RCSEngCoursesExtractor
    f = RCSEngCoursesExtractor._extract_cpd
    assert f("This course is worth 15.25 CPD points") == (15, True)
    assert f("13.50 CPD Points") == (14, True)
    assert f("This course is worth 7 CPD points.") == (7, True)
    assert f("£150.00 2 Days 9.00 CPD Points") == (9, True)
    assert f("no points here") == (None, False)


def test_rcseng_events_extractor_cpd_regex():
    import re
    import inspect
    from extractors import rcseng
    src = inspect.getsource(rcseng.RCSEngExtractor._extract_cpd)
    assert r"\d+(?:\.\d+)?" in src


def test_held_face_to_face_at_is_a_venue_label():
    ev = find("venue_name", "Royal College of Surgeons", _corpus("or_tb_rcseng_venue_held_at.html"))
    assert ev is not None
    assert "held face to face at" in ev.snippet


def test_footer_and_site_suffix_are_still_no_venue_evidence():
    assert find("venue_name", "Royal College of Surgeons", _corpus("or_tb_rcseng_footer_only.html")) is None
    assert find("venue_name", "Royal College of Surgeons of England", _corpus("or_tb_rcseng_footer_only.html")) is None


def test_rcseng_all_caps_city_is_title_cased():
    # owner review 2026-12-11: #515 showed city "LONDON" (the page's summary line is upper case)
    from extractors.rcseng_courses import RCSEngCoursesExtractor
    venue, city, region = RCSEngCoursesExtractor._parse_venue(
        "LONDON, United Kingdom", "RCS - Bjorn Saven Centre for Surgical Education LONDON")
    assert city == "London"
    assert region == "London"
    assert RCSEngCoursesExtractor._parse_venue("Kettering, United Kingdom", "")[1] == "Kettering"
