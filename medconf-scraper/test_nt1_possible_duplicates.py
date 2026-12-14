"""NT-1 (owner night 2026-12-14): same-source, same-title, same-start-date live rows are LISTED in the nightly coverage
report as "possible duplicates" for the owner - never merged automatically, never a red gate. Fake rows only."""
import pytest

import coverage_report as cr
import database


def _c(cid, sid, title, sd, archived=False):
    return {"id": cid, "source_id": sid, "conference_name": title, "start_date": sd, "archived": archived}


ROWS = [
    _c(3622, 31, "How to Manage: Common cardiac problems", "2026-12-15"),
    _c(1884, 31, "How to manage - common CARDIAC problems", "2026-12-15"),          # same key, other punctuation / case
    _c(1885, 31, "How to Manage: Common cardiac problems", "2026-12-16"),           # other date
    _c(1886, 31, "How to Manage: Common cardiac problems", "2026-12-15", archived=True),   # archived: not listed
    _c(3856, 52, "Critical Care Ultrasound: Advanced Echocardiography", "2027-03-13"),
    _c(3857, 52, "Critical Care Ultrasound: Advanced Echocardiography", "2027-03-13"),
    _c(3858, 60, "Critical Care Ultrasound: Advanced Echocardiography", "2027-03-13"),    # other source: not grouped
    _c(4000, 52, "", "2027-03-13"), _c(4001, 52, "", "2027-03-13"),                       # no title: never a group
    _c(4002, 52, "Webinar", None), _c(4003, 52, "Webinar", None),                        # no date: never a group
]


def test_groups_same_source_title_key_and_date():
    got = cr.possible_duplicates(ROWS)
    assert got == [
        {"source_id": 31, "start_date": "2026-12-15", "ids": [1884, 3622], "title": "How to manage - common CARDIAC problems"},
        {"source_id": 52, "start_date": "2027-03-13", "ids": [3856, 3857],
         "title": "Critical Care Ultrasound: Advanced Echocardiography"},
    ]


def test_render_lists_groups_and_never_turns_the_gate_red():
    current = {"totals": {"events": 11, "fees_pct": None, "abstracts_pct": None, "venue_pct": None, "city_pct": None},
               "sources": {}, "possible_duplicates": cr.possible_duplicates(ROWS)}
    md = cr.render_markdown(current, [], "2026-12-14")
    assert "**Regressions:** none" in md
    assert "**Possible duplicates (owner review — never merged automatically):** 2 group(s) across 2 source(s)" in md
    assert "| 31 | 2026-12-15 | 1884, 3622 | How to manage - common CARDIAC problems |" in md
    # the evaluator never sees the section: problems / advisories identical with and without it
    base = {"sources": {}, "totals": {}}
    assert cr.evaluate(None, {**base, "possible_duplicates": current["possible_duplicates"]}, [], None) == \
        cr.evaluate(None, base, [], None)


def test_render_none_and_absent():
    current = {"totals": {"events": 0, "fees_pct": None, "abstracts_pct": None, "venue_pct": None, "city_pct": None},
               "sources": {}}
    assert "Possible duplicates" not in cr.render_markdown(current, [], "d")            # read failed: section absent
    current["possible_duplicates"] = []
    assert "never merged automatically):** none" in cr.render_markdown(current, [], "d")


def test_pipe_in_a_title_does_not_break_the_table():
    rows = [_c(1, 5, "A | B course", "2027-01-01"), _c(2, 5, "A | B course", "2027-01-01")]
    md = "\n".join(cr.render_possible_duplicates(cr.possible_duplicates(rows)))
    assert "| 5 | 2027-01-01 | 1, 2 | A / B course |" in md


@pytest.mark.parametrize("t", ["How to Manage: Common cardiac problems", "Café – Médecine & Surgery", "", None,
                               "Statement & Report Writing - Level 3 England/Wales January 2027", "  x  Y\tz "])
def test_title_key_equals_the_database_rule(t):
    assert cr.title_key(t) == database.dedupe_title_key(t)
