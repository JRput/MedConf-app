"""BSSH (source 116): several fee tables on one page, 18 Dec 2026 batch-1 check (3661, 3306)."""
import os

os.environ.setdefault("SUPABASE_URL", "http://127.0.0.1:9")
os.environ.setdefault("SUPABASE_KEY", "x")
os.environ.setdefault("KIMI_API_KEY", "x")

from extractors.bssh import BSSHExtractor, matrix_tiers  # noqa: E402

_T = ("<table><tr><td></td><td>Full Meeting 2 Days</td><td>1 Day</td></tr>"
      "<tr><td>STASH - Student</td><td>£100</td><td>£80</td></tr></table>")


def _got(tiers):
    return [(t["tier_label"], t["price_gbp"], t["is_early_bird"]) for t in tiers]


def test_early_and_standard_tables_carry_their_captions():
    html = (f"<p>Early bird registration rates: Valid until 14th December at 23.59.</p>{_T}"
            f"<p><strong>Standard registration rates:</strong> Valid from 15 December 2026</p>{_T}")
    assert _got(matrix_tiers(html)) == [
        ("Early bird registration rates · STASH - Student · Full Meeting 2 Days", 100.0, True),
        ("Early bird registration rates · STASH - Student · 1 Day", 80.0, True),
        ("Standard registration rates · STASH - Student · Full Meeting 2 Days", 100.0, False),
        ("Standard registration rates · STASH - Student · 1 Day", 80.0, False)]


def test_one_table_keeps_the_old_label():
    assert _got(matrix_tiers(f"<p>Registration fees listed below:</p>{_T}")) == [
        ("Registration · STASH - Student · Full Meeting 2 Days", 100.0, False),
        ("Registration · STASH - Student · 1 Day", 80.0, False)]


def test_a_long_sentence_is_not_a_caption():
    prose = "<p>" + "Delegates who book the whole course get the workshop materials and lunch on both days. " * 2 + "</p>"
    got = _got(matrix_tiers(prose + _T + prose + _T))
    assert got[0][0] == "Registration · STASH - Student · Full Meeting 2 Days"


def test_recordings_fee_line_is_named_by_its_heading():
    body = ("STASH - Student\n£100\n£80\nLecture recordings only - Post event \n"
            "For those delegates who are unable to attend the course face to face, there is the option to view the "
            "recordings.\nRegistration fee: £130 for delegates.\nRegister here ")
    ex = BSSHExtractor.__new__(BSSHExtractor)
    assert ("Lecture recordings only - Post event · Registration", 130.0) in [
        (t["tier_label"], t["price_gbp"]) for t in ex._extract_pricing("", body)]
