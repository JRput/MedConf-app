"""FR4: diff logic of tools/accuracy_snapshot.py on synthetic snapshots (no database access)."""
import pytest

from tools import accuracy_snapshot as S


def row(i, src=1, tiers=None, **kw):
    r = {"id": i, "source_id": src, "conference_name": f"Event {i}", "archived": False, "start_date": "2027-01-01",
         "end_date": None, "venue_name": None, "city": None, "country": None, "region": None, "event_format": None,
         "cpd_accredited": False, "cpd_points": None, "abstract_deadline": None, "abstract_open": False,
         "booking_url": None, "organiser_url": None, "schedule_type": None, "tiers": tiers or [], "sessions": 0}
    r.update(kw)
    return r


def tier(label, price, cur="GBP", eb=None, sid=None):
    return {"id": 1, "session_id": sid, "tier_label": label, "price_gbp": price, "currency": cur,
            "is_early_bird": bool(eb), "early_bird_deadline": eb}


def snap(rows, scope="live"):
    return {"scope": scope, "taken_at": "t", "source_names": {"1": "Src"}, "rows": rows}


def q(table, cid, field, code="REASON_X", src=1):
    return {"table_name": table, "conference_id": cid, "row_id": str(cid), "field": field, "source_id": src,
            "reason_code": code, "writer": "scraper", "old_value": None, "new_value": None}


def test_scope_mismatch_refused():
    with pytest.raises(S.ScopeMismatch):
        S.diff_snapshots(snap([row(1)], "live"), snap([row(1)], "all"), [])


def test_filled_replaced_unexplained():
    b = snap([row(1, city=None, venue_name="Old hall", region="North")])
    a = snap([row(1, city="Leeds", venue_name="New hall", region="South")])
    d = S.diff_snapshots(b, a, [q("conferences", 1, "venue_name", "VENUE_FIX")])
    by = {c["field"]: c for c in d["changes"]}
    assert by["city"]["reason"] == S.FILLED                       # null -> value, no quarantine row
    assert "VENUE_FIX" in by["venue_name"]["reason"] and S.NO_REASON not in by["venue_name"]["reason"]
    assert by["region"]["reason"] == S.NO_REASON                  # replaced, nothing recorded
    assert d["unmatched_quarantine"] == []


def test_filled_with_quarantine_reason_keeps_both():
    d = S.diff_snapshots(snap([row(1)]), snap([row(1, city="Leeds")]), [q("conferences", 1, "city", "CITY_RULE")])
    r = d["changes"][0]["reason"]
    assert S.FILLED in r and "CITY_RULE" in r


def test_new_rows_listed_separately_and_not_diffed():
    d = S.diff_snapshots(snap([row(1)]), snap([row(1), row(2, city="X"), row(3, archived=True)]), [])
    assert [r["id"] for r in d["new_rows"]] == [2]                # archived new row not listed
    assert d["changes"] == [] and d["like_for_like"] == 1
    assert d["coverage"]["1"]["new"] == 1 and d["coverage"]["1"]["city_after"] == 0   # new rows excluded from like-for-like


def test_left_scope():
    d = S.diff_snapshots(snap([row(1), row(2)]), snap([row(1)]), [])
    assert [r["id"] for r in d["left_scope"]] == [2]


def test_tier_changes():
    b = snap([row(1, tiers=[tier("Standard", 100), tier("Student", 50)]),
              row(2, tiers=[]), row(3, tiers=[tier("A", 10)])])
    a = snap([row(1, tiers=[tier("Standard", 120), tier("VIP", 300)]),
              row(2, tiers=[tier("Standard", 99)]), row(3, tiers=[tier("A", 10)])])
    d = S.diff_snapshots(b, a, [q("pricing_tiers", 1, "tier", "FEE_RULE")])
    kinds = {(c["id"], c["kind"]): c for c in d["changes"]}
    assert set(kinds) == {(1, "tier changed"), (1, "tier added"), (1, "tier removed"), (2, "tier added")}
    assert all("FEE_RULE" in c["reason"] for (i, _), c in kinds.items() if i == 1)
    assert kinds[(2, "tier added")]["reason"] == S.FILLED         # conference had no tiers
    assert d["unmatched_quarantine"] == []


def test_unexplained_tier_removal():
    d = S.diff_snapshots(snap([row(1, tiers=[tier("A", 10)])]), snap([row(1)]), [])
    assert d["changes"][0]["kind"] == "tier removed" and d["changes"][0]["reason"] == S.NO_REASON


def test_quarantine_without_visible_diff_listed():
    d = S.diff_snapshots(snap([row(1)]), snap([row(1)]),
                         [q("conferences", 1, "city", "CITY_RULE"), q("pricing_tiers", 1, "tier"),
                          q("course_sessions", 1, "start_date")])
    assert {u["table"] for u in d["unmatched_quarantine"]} == {"conferences", "pricing_tiers", "course_sessions"}


def test_sources_filter():
    b = snap([row(1, src=1), row(2, src=2)])
    a = snap([row(1, src=1, city="A"), row(2, src=2, city="B")])
    d = S.diff_snapshots(b, a, [q("conferences", 2, "city", src=2)], sources={1})
    assert [c["id"] for c in d["changes"]] == [1] and d["unmatched_quarantine"] == []


def test_price_swing_flag_and_render():
    b = snap([row(i, tiers=[tier("A", 1)]) for i in range(1, 11)])
    a = snap([row(i, tiers=[tier("A", 1)] if i <= 3 else []) for i in range(1, 11)])
    d = S.diff_snapshots(b, a, [])
    assert d["swings"] == ["1"]
    md = S.render_md(d, "run-x")
    assert "swung" in md and "| 1 Src | 10→10 (+0 new) | 10→3 |" in md
    ok = S.diff_snapshots(b, b, [])
    assert ok["swings"] == [] and "no source's price count swung" in S.render_md(ok, "run-x")


def test_tier_added_when_unchanged_has_no_change():
    s = snap([row(1, tiers=[tier("A", 10, eb="2027-01-01")])])
    assert S.diff_snapshots(s, s, [])["changes"] == []


def test_scope_all_lists_archive_moves_with_reasons():
    b = snap([row(1, archived=True), row(2, archived=False), row(3, archived=False)], "all")
    a = snap([row(1, archived=False), row(2, archived=True), row(3, archived=False)], "all")
    d = S.diff_snapshots(b, a, [q("conferences", 2, "archived", "PAST_EVENT")])
    by = {c["id"]: c for c in d["changes"]}
    assert set(by) == {1, 2} and by[1]["field"] == "archived" and (by[1]["before"], by[1]["after"]) == (True, False)
    assert "PAST_EVENT" in by[2]["reason"] and by[1]["reason"] == S.NO_REASON
    assert d["new_rows"] == [] and d["left_scope"] == []
    md = S.render_md(d, "r")
    assert md.splitlines()[0].endswith("scope: all") and "archived" in md


def test_live_scope_report_states_scope_and_caveat():
    d = S.diff_snapshots(snap([row(1)]), snap([row(1)]), [])
    md = S.render_md(d, "r")
    assert md.splitlines()[0].endswith("scope: live") and "use scope all" in md


class _Q:
    def __init__(self, data, cap):
        self.data, self.cap, self.calls = data, cap, 0

    def range(self, a, b):
        self.a, self.b = a, b
        return self

    def execute(self):
        class R:
            pass
        r = R()
        r.data = self.data[self.a:min(self.b + 1, self.a + self.cap)]
        return r


def test_paging_survives_server_cap_below_page_size():
    data = [{"id": i} for i in range(1730)]
    q_ = _Q(data, 500)
    assert S._page_all(lambda: q_) == data


def test_paging_empty_table_and_exact_multiple():
    assert S._page_all(lambda: _Q([], 1000)) == []
    data = [{"id": i} for i in range(2000)]
    assert S._page_all(lambda: _Q(data, 1000)) == data
