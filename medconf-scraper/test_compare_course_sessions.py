"""Offline tests for tools/compare_course_sessions.py (saved resus.org.uk pager pages)."""
from pathlib import Path
from tools import compare_course_sessions as cc

FIX = Path(__file__).parent / "test_fixtures"
FIRST = (FIX / "resus_pager_2026-12-05.html").read_text()
LAST = (FIX / "resus_pager_last_2026-12-05.html").read_text()


def test_pager_parsing_on_saved_page():
    assert cc.last_page_index(FIRST) == 46          # ?page=0..46 -> 47 pages
    assert cc.count_rows(FIRST) == 5
    assert cc.site_count(FIRST, LAST) == 46 * 5 + cc.count_rows(LAST) == 235


def test_short_last_page_and_no_pager():
    table = '<table class="table table-hover table-striped">%s</table>'
    row = '<tr class="course-available"><td>x</td></tr>'
    three = table % (row * 3)
    first = '<a class="pager__item--last" href="?page=2">last</a>' + table % (row * 5)
    assert cc.site_count(first, three) == 2 * 5 + 3
    assert cc.site_count(three) == 3                # no pager: page 0 is everything
    assert cc.site_count("<html>e-learning</html>") == 0
    assert cc.site_count(None) == 0


def test_verdict_tolerance():
    assert cc.verdict(235, 235) == "OK"
    assert cc.verdict(235, 230) == "OK"             # sessions added since the scrape
    assert cc.verdict(235, 229) == "MISMATCH"
    assert cc.verdict(0, 0) == "OK"


def _fx(name):
    return (FIX / name).read_text()


def test_classify_pages():
    assert cc.classify_page(FIRST) == "dated"
    assert cc.classify_page(_fx("resus_dated_feel_2026-12-05.html")) == "dated"
    assert cc.classify_page(_fx("resus_centres_ils_2026-12-05.html")) == "centre-directory"
    assert cc.classify_page(_fx("resus_centres_eils_2026-12-05.html")) == "centre-directory"
    assert cc.classify_page(_fx("resus_empty_alsmodular_2026-12-05.html")) == "explicit-empty"
    assert cc.classify_page(_fx("resus_empty_nlsrecert_2026-12-05.html")) == "explicit-empty"
    for n in ("anaphylaxis", "blsi", "gic"):
        assert cc.classify_page(_fx(f"resus_none_{n}_2026-12-05.html")) == "no-widget"
    assert cc.classify_page(None) == "unknown"


def test_render_non_dated_kinds_not_mismatch():
    md = cc.render([{"id": 1542, "title": "ILS", "archived": False, "kind": "centre-directory", "site": None,
                     "ours": 0, "verdict": cc.KIND_VERDICT["centre-directory"]},
                    {"id": 1535, "title": "ALS", "archived": False, "kind": "dated", "site": 50, "ours": 26,
                     "verdict": "MISMATCH"}], "2026-12-05")
    assert "centre directory — no dated sessions published" in md and md.count("MISMATCH") == 2
    assert "1 dated pages compared, 0 OK, 1 MISMATCH/UNKNOWN; 1 not comparable" in md


def test_render_table():
    md = cc.render([{"id": 1, "title": "ALS", "archived": True, "site": 235, "ours": 199, "verdict": "MISMATCH"},
                    {"id": 2, "title": "e-ILS", "archived": False, "site": None, "ours": 0, "verdict": "UNKNOWN"}],
                   "2026-12-05")
    assert "| 1 | ALS | yes | dated | 235 | 199 | -36 | MISMATCH |" in md and "| 2 | e-ILS | no | dated | n/a | 0 | n/a | UNKNOWN |" in md
