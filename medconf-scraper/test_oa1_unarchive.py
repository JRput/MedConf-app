"""OA1: tools/unarchive_listing_drops.py --check-pages. Mocked fetch, fake Supabase, no network."""
from datetime import date, datetime, timedelta

import pytest

import database
import quarantine as Q
from test_database_contract import conf_row
from test_rd4_brake import conf, held, install  # noqa: F401  (fixtures/helpers shared with the brake tests)
from tools import held_changes as HC
from tools import unarchive_listing_drops as U

FUTURE = (date.today() + timedelta(days=120)).isoformat()
NOW = datetime.utcnow().isoformat()
# FX1 B1: page_ok needs the stored start date (with its year) on the own page
OK_HTML = ("<html><head><title>Course 2027</title></head><body><h1>Course 2027</h1>"
           + f"<p>Date: {date.fromisoformat(FUTURE).strftime('%d %B %Y')}</p>" + "<p>Register now.</p>" * 20 + "</body></html>")
CANCELLED_HTML = OK_HTML.replace("<h1>Course 2027</h1>", "<h1>Course 2027 - CANCELLED</h1>")


def arch(i, source_id=14, **kw):
    d = dict(id=i, source_id=source_id, archived=True, start_date=FUTURE, end_date=FUTURE, updated_at=NOW,
             booking_url=f"https://x.org/e{i}", source_url=f"https://x.org/e{i}", conference_name=f"Course {i}")
    d.update(kw)
    return conf_row(**d)


def fetch_map(m):
    """m: {url: (status, html)} -> fetch(url) -> (status, final_url, html, challenged)"""
    def fetch(url):
        status, html, *rest = m[url]
        return status, (rest[0] if rest else url), html, False
    return fetch


def setup(monkeypatch, archived, live=20):
    rows = [conf_row(id=1000 + i, source_id=14, booking_url=f"https://x.org/l{i}") for i in range(live)] + archived
    return install(monkeypatch, rows=rows)


def test_each_outcome_is_classified_and_only_page_ok_is_restored(monkeypatch):
    sb = setup(monkeypatch, [arch(1), arch(2), arch(3), arch(4), arch(5, source_id=15)], live=30)
    sb.tables["conferences"].append(conf_row(id=9, source_id=15, booking_url="https://x.org/z"))
    m = {"https://x.org/e1": (200, OK_HTML), "https://x.org/e2": (404, "<html>nf</html>"),
         "https://x.org/e3": (200, CANCELLED_HTML), "https://x.org/e4": (503, ""), "https://x.org/e5": (200, OK_HTML)}
    lines = []
    res = U.check_pages(sb, 30, [], True, out=lines.append, fetch=fetch_map(m))
    by = dict(res["results"])
    assert by == {1: "page_ok", 2: "gone", 3: "cancelled", 4: "unreadable", 5: "page_ok"}
    assert conf(sb, 1)["archived"] is False and conf(sb, 5)["archived"] is False
    for i in (2, 3, 4):
        assert conf(sb, i)["archived"] is True            # 404 / cancelled / unreadable stay archived
    assert res["stats"][14]["restored"] == 1 and res["stats"][14]["unreadable"] == 1
    assert any("stays archived [unreadable] id=4" in l for l in lines)       # unreadable is listed
    assert any(l.startswith("TOTAL") for l in lines)


def test_dry_run_writes_nothing(monkeypatch):
    sb = setup(monkeypatch, [arch(1)])
    U.check_pages(sb, 30, [], False, out=lambda *_: None, fetch=fetch_map({"https://x.org/e1": (200, OK_HTML)}))
    assert conf(sb, 1)["archived"] is True and held(sb) == []


def test_challenge_empty_page_root_redirect_and_fetch_error_are_unreadable():
    row = arch(1)
    ch = lambda u: (200, u, OK_HTML, True)  # noqa: E731
    assert U.classify(row, ch)[0] == "unreadable"
    assert U.classify(row, lambda u: (200, u, "<html></html>", False))[0] == "unreadable"
    assert U.classify(row, lambda u: (200, "https://x.org/", OK_HTML, False))[0] == "unreadable"
    def boom(u):
        raise TimeoutError()
    assert U.classify(row, boom)[0] == "unreadable"
    assert U.classify(arch(2, booking_url=None, source_url="hash-abc"), ch)[0] == "unreadable"
    assert U.classify(conf_row(archived=True, start_date="2020-01-01", end_date="2020-01-02"), ch)[0] == "date_passed"


def test_over_the_limit_the_source_is_held_and_nothing_is_written(monkeypatch):
    ids = list(range(1, 8))                                    # 7 page_ok rows over a limit of max(4, 20 // 10) = 4
    sb = setup(monkeypatch, [arch(i) for i in ids], live=20)
    m = {f"https://x.org/e{i}": (200, OK_HTML) for i in ids}
    res = U.check_pages(sb, 30, [], True, out=lambda *_: None, fetch=fetch_map(m))
    assert res["stats"][14]["held"] == 7 and res["stats"][14]["restored"] == 0
    assert all(conf(sb, i)["archived"] is True for i in ids)
    assert len(held(sb)) == 7 and {h["field"] for h in held(sb)} == {"archived"}


def test_held_unarchive_can_be_approved(monkeypatch):
    ids = list(range(1, 8))
    sb = setup(monkeypatch, [arch(i) for i in ids], live=20)
    U.check_pages(sb, 30, [], True, out=lambda *_: None, fetch=fetch_map({f"https://x.org/e{i}": (200, OK_HTML) for i in ids}))
    rows = HC.select(sb, source=14, field="archived")
    assert HC.approve(database, sb, rows, apply=False)["counts"] == {"would_apply": 7}
    res = HC.approve(database, sb, rows, apply=True)
    assert res["counts"] == {"applied": 7}
    assert all(conf(sb, i)["archived"] is False for i in ids)


def test_source_filter(monkeypatch):
    sb = setup(monkeypatch, [arch(1), arch(2, source_id=15)])
    res = U.check_pages(sb, 30, [15], False, out=lambda *_: None, fetch=fetch_map({"https://x.org/e2": (200, OK_HTML)}))
    assert [i for i, _ in res["results"]] == [2]


def test_oa_apply_deliberate_archive_is_never_a_candidate():
    """OA apply 2026-12-12: APM #2774 archived on purpose (recording of a past event, holding copy archived False -> True)
    was picked up again as a listing drop. A recorded deliberate archive is never a candidate."""
    from tools import unarchive_listing_drops as u

    class C:
        def table(self, name):
            class Q:
                def __init__(s): s.n = name
                def select(s, *a): return s
                def eq(s, *a): return s
                def in_(s, *a): return s
                def execute(s):
                    return type("R", (), {"data": [{"conference_id": 2774, "old_value": False}]})()
            return Q()
    assert u.deliberate_archives(C(), [2774, 3303]) == {2774}
