"""RCPSG (source 25): fees written as 'Label: £X' paragraphs under a 'Course fees' heading (1360, 18 Dec 2026)."""
import os

os.environ.setdefault("SUPABASE_URL", "http://127.0.0.1:9")
os.environ.setdefault("SUPABASE_KEY", "x")
os.environ.setdefault("KIMI_API_KEY", "x")

from extractors.rcpsg import RCPSGExtractor  # noqa: E402


def _got(lines):
    return [(t["tier_label"], t["price_gbp"]) for t in RCPSGExtractor._parse_fee_lines(lines)]


def test_category_lines_under_course_fees():
    assert _got(["Medically qualified participant: £1,370", "Non-medically qualified participant: £1,150",
                 "Those who are non-members will be offered complimentary Affiliate membership for one year."]) == [
        ("Medically qualified participant", 1370.0), ("Non-medically qualified participant", 1150.0)]


def test_prose_with_an_amount_is_not_a_category():
    assert _got(["The Diploma fee is £4,545, payable in instalments.",
                 "If you're accepted onto the Diploma you may be eligible for a £500 discount.",
                 "You will receive a: £50 voucher"]) == []
