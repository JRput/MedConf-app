"""AACR /registration/ tables: every price carries ITS OWN table's row, column and attendance mode.

The page (AACR Annual Meeting 2027, saved 2026-12-09, identical to the live page that day) has four tables:
MEMBER / NONMEMBER x In-Person (Early: By December 7 | Advance: By February 12 | After February 12)
                    x Virtual Only (Upper | Middle | Lower/Middle Low Income).
The old parser labelled the in-person columns with the virtual income headers, so one label held two prices
and the data contract refused the whole set (grid_label_conflict)."""
from pathlib import Path

import fee_rules
from extractors import aacr

FIX = Path(__file__).parent / "test_fixtures" / "brief_f_fw3" / "aacr_am2027_registration.html"


def _tiers():
    return aacr._parse_registration_tables(FIX.read_text())


def _by_label():
    return {t["tier_label"]: t for t in _tiers()}


def test_in_person_columns_are_labelled_with_their_own_headers():
    by = _by_label()
    assert by["Member · Active Member · In-Person · Early: By December 7"]["price_gbp"] == 905
    assert by["Member · Active Member · In-Person · Advance: By February 12"]["price_gbp"] == 1035
    assert by["Member · Active Member · In-Person · After February 12"]["price_gbp"] == 1245
    assert by["Nonmember · Industry · In-Person · After February 12"]["price_gbp"] == 2375
    assert by["Member · Patient Advocate Member · In-Person · Early: By December 7"]["price_gbp"] == 125
    # no in-person price carries an income header
    assert not [l for l in by if "In-Person" in l and "Income" in l]


def test_virtual_columns_are_labelled_with_their_own_headers():
    by = _by_label()
    assert by["Member · Active Member · Virtual · Upper Income"]["price_gbp"] == 905
    assert by["Member · Active Member · Virtual · Middle Income"]["price_gbp"] == 455
    assert by["Member · Active Member · Virtual · Lower/Middle Low Income"]["price_gbp"] == 225
    assert by["Nonmember · Nonprofit · Virtual · Middle Income"]["price_gbp"] == 825
    assert by["Nonmember · Patient Advocate · Virtual · Lower/Middle Low Income"]["price_gbp"] == 55
    assert not [l for l in by if "Virtual" in l and ("Early" in l or "Advance" in l or "After" in l)]


def test_counts_labels_unique_and_currency():
    tiers = _tiers()
    assert len(tiers) == 66 == 21 + 12 + 21 + 12           # 7+4 rows x 3 cols, in-person and virtual
    assert len({t["tier_label"] for t in tiers}) == 66      # no label repeats across the in-person / virtual tables
    assert {t["currency"] for t in tiers} == {"USD"}
    assert max(len(t["tier_label"]) for t in tiers) <= 120


def test_long_row_label_is_kept_whole():
    row = "Predoctoral Graduate or Medical Student/ Postdoctoral or Clinical Fellow"
    hits = [t for t in _tiers() if row in t["tier_label"]]
    assert len(hits) == 6 and all(t["_grid_row_label"] == row for t in hits)


def test_grid_metadata_per_table_and_check_grid_is_clean():
    tiers = _tiers()
    grids = {}
    for t in tiers:
        grids.setdefault(t["_grid_id"], []).append(t)
    assert len(grids) == 4
    expect = {1: (7, 21), 2: (4, 12), 3: (7, 21), 4: (4, 12)}
    for n, (rows, count) in expect.items():
        ts = grids[f"aacr-registration#table-{n}"]
        assert len(ts) == count
        assert {t["_grid_rows"] for t in ts} == {rows} and {t["_grid_cols"] for t in ts} == {3}
        assert sorted({t["_grid_row"] for t in ts}) == list(range(rows))
        assert len({t["_grid_row_label"] for t in ts}) == rows
        assert all(t["_grid_row_label"] and t["_grid_col_label"] for t in ts)
    cols = {t["_grid_col_label"] for t in grids["aacr-registration#table-1"]}
    assert cols == {"Early: By December 7", "Advance: By February 12", "After February 12"}
    cols = {t["_grid_col_label"] for t in grids["aacr-registration#table-4"]}
    assert cols == {"Upper Income", "Middle Income", "Lower/Middle Low Income"}
    assert fee_rules.check_grid(tiers) == []


def test_old_labelling_would_have_been_refused():
    """The defect, reproduced: in-person columns relabelled with the virtual headers -> one label, two prices."""
    tiers = []
    for t in _tiers():
        t = dict(t)
        t["tier_label"] = (t["tier_label"].replace("In-Person · ", "").replace("Virtual · ", "")
                           .replace("Early: By December 7", "Upper Income").replace("Advance: By February 12", "Middle Income")
                           .replace("After February 12", "Lower/Middle Low Income"))
        tiers.append(t)
    verdicts = fee_rules.check_grid(tiers)
    assert verdicts and {v[1] for v in verdicts} == {fee_rules.GRID_LABEL_CONFLICT}


def test_table_without_a_readable_column_header_yields_nothing():
    html = ("<table><tr><td>MEMBER RATES 1</td><td>In-Person</td></tr>"
            "<tr><td>Active Member</td><td>$905</td></tr></table>")
    assert aacr._parse_registration_tables(html) == []


def test_member_table_without_mode_banner_keeps_three_part_label():
    html = ("<table><tr><td>MEMBER RATES1</td></tr>"
            "<tr><td>Regular Meeting Sessions</td><td>Upper Income</td><td>Middle Income</td></tr>"
            "<tr><td>Active Member</td><td>$905</td><td>$455</td></tr></table>")
    t = aacr._parse_registration_tables(html)
    assert [x["tier_label"] for x in t] == ["Member · Active Member · Upper Income", "Member · Active Member · Middle Income"]
    assert fee_rules.check_grid(t) == []
