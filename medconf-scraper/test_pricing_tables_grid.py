"""Brief F item 2: pricing_tables grid tiers carry the metadata fee_rules.check_grid reads, and a table whose header cannot be
aligned with its body (colspan / rowspan) is not read."""
import fee_rules
from extractors.pricing_tables import parse_pricing_tables

GRID_HTML = """<h3>Registration fees</h3><table>
<tr><th>Category</th><th>Early bird until 1 March 2027</th><th>Standard</th></tr>
<tr><td>Member</td><td>£100</td><td>£150</td></tr>
<tr><td>Non-member</td><td>£200</td><td>£250</td></tr>
<tr><td>Student</td><td>£50</td><td>£80</td></tr></table>"""


def test_grid_tiers_carry_metadata():
    tiers = parse_pricing_tables(GRID_HTML)
    assert len(tiers) == 6
    for t in tiers:
        assert t["_grid_id"] == "table-1"
        assert t["_grid_rows"] == 3 and t["_grid_cols"] == 2
        assert t["_grid_row_label"] in ("Member", "Non-member", "Student")
        assert t["_grid_row_label"].lower() in t["tier_label"].lower()
        assert t["_grid_col_label"] in ("Early bird", "Standard")
    assert [t["_grid_row"] for t in tiers] == [0, 0, 1, 1, 2, 2]
    assert fee_rules.check_grid(tiers) == []


def test_metadata_does_not_change_the_public_tier_fields():
    t = parse_pricing_tables(GRID_HTML)[0]
    assert (t["tier_label"], t["price_gbp"], t["currency"], t["is_early_bird"], t["early_bird_deadline"]) == (
        "Registration fees · Member · Early bird", 100.0, "GBP", True, "2027-03-01")


def test_single_price_column_tables_have_no_grid_keys():
    html = "<h3>Registration fees</h3><table><tr><td>Delegate</td><td>£120</td></tr><tr><td>Student</td><td>£60</td></tr></table>"
    assert all("_grid_id" not in t for t in parse_pricing_tables(html))


def test_two_tables_get_distinct_grid_ids():
    tiers = parse_pricing_tables(GRID_HTML + GRID_HTML.replace("Member", "Fellow").replace("Student", "Trainee"))
    assert {t["_grid_id"] for t in tiers} == {"table-1", "table-2"}
    assert fee_rules.check_grid(tiers) == []


def test_misaligned_header_is_skipped():
    """Header with a colspan=2 cell: 3 header cells over 4-cell body rows would shift every column by one."""
    html = """<h3>Registration fees</h3><table>
<tr><th colspan="2">Category</th><th>Early bird</th><th>Standard</th></tr>
<tr><td>Member</td><td>(UK)</td><td>£100</td><td>£150</td></tr>
<tr><td>Student</td><td>(UK)</td><td>£50</td><td>£80</td></tr></table>"""
    # the header row has 3 cells, body rows 4: not aligned
    assert parse_pricing_tables(html) == []


def test_duplicate_rows_cannot_make_the_declared_count_disagree():
    html = GRID_HTML.replace("</table>", "<tr><td>Member</td><td>£100</td><td>£150</td></tr></table>")
    tiers = parse_pricing_tables(html)
    assert len(tiers) == 6 and {t["_grid_rows"] for t in tiers} == {3}
    assert fee_rules.check_grid(tiers) == []
