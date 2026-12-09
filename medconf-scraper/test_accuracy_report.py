"""Tests for accuracy_report.py / accuracy_store.py (Brief F5). No network, no real database: a small in-memory fake
Supabase client (also imported by the other measurement tests) and a fake page fetcher."""
import logging
from datetime import date, datetime, timedelta, timezone

import pytest

import accuracy_report as ar
import accuracy_store as acc


# --------------------------------------------------------------------- shared fake client

class FakeAPIError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Resp:
    def __init__(self, data=None, count=None):
        self.data, self.count = data, count


class FakeQuery:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.op, self.cols, self.payload, self.conflict = "select", "*", None, None
        self.filters, self.order_by, self.rng, self.lim = [], None, None, None

    def select(self, cols="*", **kw): self.op, self.cols = "select", cols; return self
    def insert(self, rows): self.op, self.payload = "insert", rows; return self
    def upsert(self, rows, on_conflict=None): self.op, self.payload, self.conflict = "upsert", rows, on_conflict; return self
    def delete(self): self.op = "delete"; return self
    def eq(self, k, v): self.filters.append(("eq", k, v)); return self
    def neq(self, k, v): self.filters.append(("neq", k, v)); return self
    def gt(self, k, v): self.filters.append(("gt", k, v)); return self
    def gte(self, k, v): self.filters.append(("gte", k, v)); return self
    def lt(self, k, v): self.filters.append(("lt", k, v)); return self
    def lte(self, k, v): self.filters.append(("lte", k, v)); return self
    def in_(self, k, v): self.filters.append(("in", k, list(v))); return self
    def is_(self, k, v): self.filters.append(("is", k, v)); return self
    def order(self, k, desc=False): self.order_by = (k, desc); return self
    def range(self, a, b): self.rng = (a, b); return self
    def limit(self, n): self.lim = n; return self

    def _match(self, r):
        for op, k, v in self.filters:
            x = r.get(k)
            if op == "eq" and x != v: return False
            if op == "neq" and x == v: return False
            if op == "in" and x not in v: return False
            if op == "is" and not ((v == "null" and x is None) or x is v): return False
            if op in ("gt", "gte", "lt", "lte"):
                if x is None: return False
                a, b = str(x), str(v)
                if (op == "gt" and not a > b) or (op == "gte" and not a >= b) or (op == "lt" and not a < b) or (op == "lte" and not a <= b):
                    return False
        return True

    def execute(self):
        db = self.db
        if self.table in db.missing:
            raise FakeAPIError("PGRST205", f"Could not find the table 'public.{self.table}' in the schema cache")
        rows = db.tables.setdefault(self.table, [])
        if self.op in ("insert", "upsert"):
            batch = self.payload if isinstance(self.payload, list) else [self.payload]
            for b in batch:
                db.writes.append((self.table, self.op, dict(b)))
                if self.op == "upsert" and self.conflict:
                    keys = self.conflict.split(",")
                    for r in list(rows):
                        if all(r.get(k) == b.get(k) for k in keys):
                            r.update(b)
                            break
                    else:
                        rows.append(dict(b))
                else:
                    rows.append({"id": f"{self.table}-{len(rows) + 1}", **b})
            return Resp(batch)
        if self.op == "delete":
            gone = [r for r in rows if self._match(r)]
            db.writes.append((self.table, "delete", [r.get("id") for r in gone]))
            db.tables[self.table] = [r for r in rows if r not in gone]
            return Resp(gone)
        out = [dict(r) for r in rows if self._match(r)]
        if self.order_by:
            k, desc = self.order_by
            out.sort(key=lambda r: (r.get(k) is None, str(r.get(k)) if not isinstance(r.get(k), (int, float)) else r.get(k)), reverse=desc)
        if self.rng:
            out = out[self.rng[0]:self.rng[1] + 1]
        if self.lim is not None:
            out = out[:self.lim]
        return Resp(out, len(out))


class FakeClient:
    def __init__(self, tables=None, missing=()):
        self.tables = {k: [dict(r) for r in v] for k, v in (tables or {}).items()}
        self.missing = set(missing)
        self.writes = []          # (table, op, row)

    def table(self, name):
        return FakeQuery(self, name)

    def written_tables(self):
        return {t for t, _, _ in self.writes}


# --------------------------------------------------------------------- accuracy_store

def test_store_only_writes_measurement_tables():
    s = acc.Store(FakeClient())
    with pytest.raises(ValueError):
        s._write("conferences", [{"id": 1}])
    with pytest.raises(ValueError):
        s._write("pricing_tiers", [{"id": 1}])
    with pytest.raises(ValueError):
        s._write("course_sessions", [{"id": 1}])


def test_store_dry_run_writes_nothing_and_counts():
    cl = FakeClient()
    s = acc.Store(cl, dry_run=True)
    s.insert_field_checks([acc.Store.field_check_row("r", 1, 2, "city", "match")])
    assert cl.writes == [] and s.would_write["field_checks"] == 1


def test_store_missing_table_is_skipped_not_raised():
    cl = FakeClient(missing={"field_checks"})
    s = acc.Store(cl)
    assert s.insert_field_checks([acc.Store.field_check_row("r", 1, 2, "city", "match")]) == 0
    assert "field_checks" in s.skipped_tables
    assert s.insert_field_checks([acc.Store.field_check_row("r", 1, 2, "city", "match")]) == 0   # not retried


def test_store_rows_are_clipped_and_validated():
    r = acc.Store.field_check_row("r", 1, 2, "city", "mismatch", "x" * 1000, "y" * 1000, "z" * 1000, "m" * 100)
    assert len(r["stored_value"]) == acc.MAX_TEXT and len(r["detail"]) == acc.MAX_TEXT and len(r["method"]) == 40
    with pytest.raises(ValueError):
        acc.Store.field_check_row("r", 1, 2, "city", "bogus")
    with pytest.raises(ValueError):
        acc.Store.health_row(1, date(2026, 1, 1), "purple", {})
    c = acc.Store.contradiction_row("r", "past_live", 3, 2, [5, 3, 5])
    assert c["row_ids"] == [3, 5]


def test_store_batches_and_upserts():
    cl = FakeClient()
    s = acc.Store(cl, batch=2)
    s.insert_field_checks([acc.Store.field_check_row("r", i, 1, "city", "match") for i in range(5)])
    assert s.written["field_checks"] == 5 and len(cl.tables["field_checks"]) == 5
    d = date(2026, 12, 8)
    s.upsert_source_health([acc.Store.health_row(1, d, "green", {"a": 1})])
    s.upsert_source_health([acc.Store.health_row(1, d, "red", {"a": 2})])
    assert len(cl.tables["source_health"]) == 1 and cl.tables["source_health"][0]["rag"] == "red"


def test_fetch_all_pages_and_missing(monkeypatch):
    monkeypatch.setattr(acc, "PAGE", 3)
    cl = FakeClient({"t": [{"id": i} for i in range(8)]}, missing={"gone"})
    assert [r["id"] for r in acc.fetch_all(cl, "t", "id")] == list(range(8))
    assert acc.fetch_all(cl, "gone", "id") == []
    with pytest.raises(FakeAPIError):
        acc.fetch_all(cl, "gone", "id", missing_ok=False)


def test_is_missing_schema():
    assert acc.is_missing_schema(FakeAPIError("PGRST205", "x"))
    assert acc.is_missing_schema(FakeAPIError("42703", "column conferences.field_evidence does not exist"))
    assert not acc.is_missing_schema(RuntimeError("connection reset"))


# --------------------------------------------------------------------- dates

D = date


def test_extract_dates_formats():
    t = ("The congress runs 12-14 March 2027 in Leeds. Abstracts close on 1st November 2026. Also March 5, 2027, "
         "28 February - 2 March 2028 and 2027-04-09 and 03/05/2027.")
    dates, ranges = ar.extract_dates(t)
    assert {D(2027, 3, 12), D(2027, 3, 14), D(2026, 11, 1), D(2027, 3, 5), D(2028, 2, 28), D(2028, 3, 2),
            D(2027, 4, 9), D(2027, 5, 3)} <= dates
    assert (D(2027, 3, 12), D(2027, 3, 14)) in ranges and (D(2028, 2, 28), D(2028, 3, 2)) in ranges


def test_extract_dates_month_first_range():
    dates, ranges = ar.extract_dates("Join us September 4-6, 2027 or Oct 30 - Nov 2, 2027.")
    assert D(2027, 9, 4) in dates and D(2027, 9, 6) in dates and D(2027, 10, 30) in dates and D(2027, 11, 2) in dates
    assert (D(2027, 9, 4), D(2027, 9, 6)) in ranges


def test_start_date_verdicts():
    dates, ranges = ar.extract_dates("Held on 12-14 March 2027.")
    assert ar.check_start_date({"start_date": "2027-03-12"}, dates, ranges).verdict == "match"
    assert ar.check_start_date({"start_date": "2027-03-13"}, dates, ranges).verdict == "match"      # inside the range
    r = ar.check_start_date({"start_date": "2027-03-20"}, dates, ranges)
    assert r.verdict == "mismatch" and "2027-03-12" in r.page                                       # same month, other days
    assert ar.check_start_date({"start_date": "2027-09-01"}, dates, ranges).verdict == "unverifiable"
    assert ar.check_start_date({"start_date": None}, dates, ranges) is None


def test_end_date_verdicts():
    dates, ranges = ar.extract_dates("Held on 12-14 March 2027.")
    row = {"start_date": "2027-03-12", "end_date": "2027-03-14"}
    assert ar.check_end_date(row, dates, ranges).verdict == "match"
    r = ar.check_end_date({"start_date": "2027-03-12", "end_date": "2027-03-12"}, dates, ranges)
    assert r.verdict == "mismatch"                      # page range from the stored start ends on the 14th
    assert ar.check_end_date({"start_date": "2027-03-12", "end_date": None}, dates, ranges) is None
    d2, r2 = ar.extract_dates("Date: 2027-05-04")
    one = ar.check_end_date({"start_date": "2027-05-04", "end_date": "2027-05-04"}, d2, r2)
    assert one.verdict == "match"


# --------------------------------------------------------------------- place / format / cpd / abstract / pricing / description

LONG = "x" * 900


def test_place_match_mismatch_unverifiable():
    page = ar._norm("The meeting is at ExCeL London in the Docklands. " + LONG)
    assert ar.check_place({"city": "London", "event_format": "in_person"}, "city", "The meeting is at ExCeL London", page).verdict == "match"
    text = "Venue: Manchester Central, Windmill Street. " + LONG
    r = ar.check_place({"city": "Birmingham", "event_format": "in_person", "source_url": "u"}, "city", text, ar._norm(text))
    assert r.verdict == "mismatch" and "Manchester" in r.page
    # value read from a sub-page: never a mismatch on the own page
    r = ar.check_place({"city": "Birmingham", "event_format": "in_person", "source_url": "u", "venue_evidence_url": "u/venue"},
                       "city", text, ar._norm(text))
    assert r.verdict == "unverifiable"
    assert ar.check_place({"city": "Leeds", "event_format": "online"}, "city", text, ar._norm(text)) is None
    assert ar.check_place({"venue_name": None}, "venue_name", text, ar._norm(text)) is None


def test_venue_most_words_match():
    page = ar._norm("Hosted at the Royal College of Physicians building, 11 St Andrews Place " + LONG)
    r = ar.check_place({"venue_name": "Royal College of Physicians", "event_format": "in_person"}, "venue_name", "", page)
    assert r.verdict == "match"


def test_event_format_verdicts():
    online = "This course is delivered online via Zoom. " + LONG
    assert ar.check_event_format({"event_format": "online"}, online).verdict == "match"
    assert ar.check_event_format({"event_format": "in_person", "city": "Leeds"}, online).verdict == "mismatch"
    venue = "Venue: ExCeL London. In person attendance. " + LONG
    assert ar.check_event_format({"event_format": "online"}, venue).verdict == "mismatch"
    assert ar.check_event_format({"event_format": "in_person"}, venue).verdict == "match"
    assert ar.check_event_format({"event_format": "hybrid"}, venue + " Also online via Zoom").verdict == "match"
    assert ar.check_event_format({"event_format": "in_person"}, LONG).verdict == "unverifiable"


def test_event_format_site_menus_are_not_a_statement():
    # ACEP-style page: "Online Learning" menu items and webinar links, no 'this event is online' statement (2026-12-08 dry run)
    menu = "Home Online Learning Webinars Virtual Library Annual Meeting Washington, DC. " * 3 + LONG
    assert ar.check_event_format({"event_format": "in_person", "city": "Washington"}, menu).verdict == "match"
    assert ar.check_event_format({"event_format": "in_person", "city": None}, menu).verdict == "unverifiable"
    assert ar.check_event_format({"event_format": "in_person", "city": "Leeds"}, menu).verdict == "unverifiable"


def test_cpd_verdicts():
    row = {"cpd_points": 6}
    assert ar.check_cpd(row, "This course carries 6 CPD credits. " + LONG).verdict == "match"
    assert ar.check_cpd(row, "CPD points: 3 per day for two days. " + LONG).verdict == "match"          # 3 * 2
    assert ar.check_cpd(row, "This course carries 4 CPD credits. " + LONG).verdict == "mismatch"
    assert ar.check_cpd(row, "No accreditation text " + LONG).verdict == "unverifiable"
    assert ar.check_cpd({"cpd_points": None}, "6 CPD credits") is None


def test_abstract_deadline_verdicts():
    page = "Call for abstracts. Abstract submission deadline: 1 November 2026. Registration closes 20 January 2027."
    d, _ = ar.extract_dates(page)
    assert ar.check_abstract_deadline({"abstract_deadline": "2026-11-01"}, page, d).verdict == "match"
    r = ar.check_abstract_deadline({"abstract_deadline": "2026-12-07"}, page, d)
    assert r.verdict == "mismatch"
    page2 = "Welcome to the meeting. " + LONG
    assert ar.check_abstract_deadline({"abstract_deadline": "2026-12-07"}, page2, set()).verdict == "unverifiable"
    assert ar.check_abstract_deadline({"abstract_deadline": None}, page, d) is None


def test_pricing_verdicts():
    row = {"source_url": "https://x.org/e"}
    text = "Registration: Delegate £250, Trainee £120. " + LONG
    tiers = [{"price_gbp": 250, "currency": "GBP", "tier_label": "Delegate"}, {"price_gbp": 120, "currency": "GBP", "tier_label": "Trainee"}]
    assert ar.check_pricing_tiers(row, tiers, text, ar._norm(text)).verdict == "match"
    wrong = [{"price_gbp": 999, "currency": "GBP", "tier_label": "Delegate"}]
    r = ar.check_pricing_tiers(row, wrong, text, ar._norm(text))
    assert r.verdict == "mismatch" and "250" in r.page
    other = [{"price_gbp": 999, "currency": "GBP", "tier_label": "Delegate", "evidence_url": "https://x.org/register"}]
    assert ar.check_pricing_tiers(row, other, text, ar._norm(text)).verdict == "unverifiable"   # read from another page
    assert ar.check_pricing_tiers(row, wrong, LONG, ar._norm(LONG)).verdict == "unverifiable"   # no amounts on the page
    ev = [{"price_gbp": 999, "currency": "GBP", "tier_label": "Delegate", "evidence_text": "Delegate rate"}]
    assert ar.check_pricing_tiers(row, ev, "Delegate rate applies. " + LONG, ar._norm("Delegate rate applies. " + LONG)).verdict == "match"
    assert ar.check_pricing_tiers(row, [{"price_gbp": 0, "currency": "GBP", "tier_label": "Free"}], text, "") is None


def test_description_verdicts():
    desc = ("A two day course covering ultrasound guided injection techniques for the shoulder, hip and knee with "
            "supervised cadaveric practice and faculty feedback.")
    page = ar._norm("Ultrasound guided injection techniques shoulder hip knee supervised cadaveric practice faculty feedback course " + LONG)
    assert ar.check_description({"description": desc}, page).verdict == "match"
    assert ar.check_description({"description": desc}, ar._norm(LONG)).verdict == "unverifiable"
    assert ar.check_description({"description": ""}, page) is None


# --------------------------------------------------------------------- audit mapping + check_row

class FV:
    def __init__(self, status, reason="", db_value=None, page_evidence=None):
        self.status, self.reason, self.db_value, self.page_evidence = status, reason, db_value, page_evidence


def test_map_audit_table():
    assert ar.map_audit("venue_name", FV("SUSPECT", "Contains sentence-shaped content", "Hotel from 3 May")).verdict == "mismatch"
    assert ar.map_audit("description", FV("SUSPECT", "Contains nav-leak phrases", "login menu")).verdict == "mismatch"
    assert ar.map_audit("description", FV("SUSPECT", "Too short (12 chars)", "short")).verdict == "unverifiable"
    assert ar.map_audit("cpd_points", FV("MISSING", "Page mentions '6 CPD credits' but cpd_points null")).verdict == "unverifiable"
    assert ar.map_audit("city", FV("OK", "", "Leeds")) is None
    assert ar.map_audit("city", FV("GENUINELY_ABSENT")) is None
    assert ar.map_audit("end_date", FV("NOT_APPLICABLE")) is None


PAGE = ("Annual Congress 2027. The meeting takes place 12-14 March 2027. Venue: ExCeL London, One Western Gateway. "
        "Registration: Delegate £250, Trainee £120. Abstract submission deadline 1 November 2026. 6 CPD credits. " + LONG)


def _row(**kw):
    r = {"id": 7, "source_id": 3, "conference_name": "Annual Congress 2027", "event_type": "conference", "event_format": "in_person",
         "start_date": "2027-03-12", "end_date": "2027-03-14", "venue_name": "ExCeL London", "city": "London", "cpd_points": 6,
         "abstract_deadline": "2026-11-01", "abstract_open": True, "description": None,
         "source_url": "https://x.org/congress"}
    r.update(kw)
    return r


def test_check_row_all_match_with_stub_audit():
    tiers = [{"price_gbp": 250, "currency": "GBP", "tier_label": "Delegate"}, {"price_gbp": 120, "currency": "GBP", "tier_label": "Trainee"}]
    res = {r.field: r for r in ar.check_row(_row(), tiers, PAGE, None, {"society": "X"}, audit_fn=lambda *a: {})}
    assert {f: res[f].verdict for f in ("start_date", "end_date", "venue_name", "city", "cpd_points", "abstract_deadline", "pricing_tiers")} \
        == {f: "match" for f in ("start_date", "end_date", "venue_name", "city", "cpd_points", "abstract_deadline", "pricing_tiers")}


def test_check_row_audit_suspect_overrides_and_missing_is_unverifiable():
    audit = lambda *a: {"venue_name": FV("SUSPECT", "Suspiciously long", "x" * 120),            # noqa: E731
                        "cpd_points": FV("MISSING", "page has CPD number")}
    res = {r.field: r for r in ar.check_row(_row(cpd_points=None), [], PAGE, None, {}, audit_fn=audit)}
    assert res["venue_name"].verdict == "mismatch" and "audit" in res["venue_name"].detail
    assert res["cpd_points"].verdict == "unverifiable" and res["cpd_points"].detail.startswith("missing")


def test_check_row_abstract_status_presence_proof():
    audit = lambda *a: {"abstract_status": FV("OK", "", "open=True")}                         # noqa: E731
    res = {r.field: r for r in ar.check_row(_row(), [], PAGE, None, {}, audit_fn=audit)}
    assert res["abstract_status"].verdict == "match"
    audit = lambda *a: {"abstract_status": FV("SUSPECT", "No abstract programme on page but abstract_open=True")}   # noqa: E731
    res = {r.field: r for r in ar.check_row(_row(), [], PAGE, None, {}, audit_fn=audit)}
    assert res["abstract_status"].verdict == "mismatch"


def test_check_row_unreadable_page_is_one_marker():
    out = ar.check_row(_row(), [], "Just a moment... " + "a" * 50, None, {}, audit_fn=lambda *a: {})
    assert [r.field for r in out] == [ar.PAGE_MARKER] and out[0].verdict == "unverifiable"
    out = ar.check_row(_row(), [], "", None, {}, audit_fn=lambda *a: {})
    assert [r.field for r in out] == [ar.PAGE_MARKER]


def test_check_row_always_emits_start_date_marker():
    res = ar.check_row(_row(start_date=None, end_date=None), [], PAGE, None, {}, audit_fn=lambda *a: {})
    assert any(r.field == "start_date" and r.verdict == "unverifiable" for r in res)


def test_check_row_survives_a_crashing_comparator(monkeypatch):
    monkeypatch.setattr(ar, "check_cpd", lambda *a: 1 / 0)
    res = ar.check_row(_row(), [], PAGE, None, {}, audit_fn=lambda *a: {})
    assert any(r.field == "start_date" for r in res)


# --------------------------------------------------------------------- sample selection

def _rows(n, source_id=1):
    return [{"id": i, "source_id": source_id, "source_url": f"https://x.org/{i}"} for i in range(1, n + 1)]


def test_target_count_percent_and_min():
    assert ar.target_count(166, 5, 3) == 9
    assert ar.target_count(20, 5, 3) == 3          # 5% of 20 = 1 -> minimum 3
    assert ar.target_count(2, 5, 3) == 2           # never more than the live rows


def test_select_sample_rotates_oldest_and_never_checked_first():
    rows = _rows(20)
    last = {1: "2026-12-01T00:00:00", 2: "2026-11-01T00:00:00", 3: "2026-12-05T00:00:00"}   # 4..20 never checked
    got = [r["id"] for r in ar.select_sample(rows, last, {}, 20, 3)]                          # target 4
    assert got == [4, 5, 6, 7]
    last = {i: f"2026-11-{i:02d}T00:00:00" for i in range(1, 21)}
    got = [r["id"] for r in ar.select_sample(rows, last, {}, 20, 3)]
    assert got == [1, 2, 3, 4]                                                                # oldest first


def test_select_sample_forced_rows_included_and_capped():
    rows = _rows(20)
    forced = {15: 0, 16: 1, 17: 1}
    got = [r["id"] for r in ar.select_sample(rows, {}, forced, 5, 3)]
    assert got[:3] == [15, 16, 17] and len(got) == 3                                          # forced fill the quota
    many = {i: 1 for i in range(1, 21)}
    assert len(ar.select_sample(rows, {}, many, 5, 3, max_forced=4)) == 4
    # vision/llm (priority 0) beat contradiction rows when capped
    got = [r["id"] for r in ar.select_sample(rows, {}, {9: 1, 12: 0}, 5, 3, max_forced=1)]
    assert got[0] == 12


def test_select_sample_skips_rows_without_url():
    rows = _rows(5) + [{"id": 99, "source_id": 1, "source_url": None}]
    assert 99 not in [r["id"] for r in ar.select_sample(rows, {}, {99: 0}, 100, 3)]


def test_scorecard_counts():
    assert ar.scorecard_count(166) == 10
    assert ar.scorecard_count(9) == 5
    assert ar.scorecard_count(3) == 3
    assert ar.scorecard_count(10) == 10
    assert len(ar.select_scorecard(_rows(40), {}, 10)) == 10
    assert len(ar.select_scorecard(_rows(8), {}, 10)) == 5


def test_shard_sources():
    ids = [5, 1, 3, 2, 4, 6]
    assert ar.shard_sources(ids, "0/2") == [1, 3, 5] and ar.shard_sources(ids, "1/2") == [2, 4, 6]
    assert ar.shard_sources(ids, None) == [1, 2, 3, 4, 5, 6]
    for bad in ("2/2", "x", "1/0", "-1/3"):
        with pytest.raises(ValueError):
            ar.shard_sources(ids, bad)


def test_forced_priorities():
    rows = [{"id": 1, "field_evidence": {"venue": {"method": "vision"}}}, {"id": 2, "field_evidence": {"x": {"method": "extractor"}}},
            {"id": 3}, {"id": 4, "field_evidence": {"y": {"method": "llm"}}}]
    assert ar.forced_priorities(rows, {2, 3}) == {1: 0, 2: 1, 3: 1, 4: 0}


# --------------------------------------------------------------------- aggregation, gate, follow-ups

def V(sid, cid, field, verdict, run="r1", at="2026-12-08T01:00:00"):
    return {"source_id": sid, "conference_id": cid, "field": field, "verdict": verdict, "run_id": run, "checked_at": at,
            "stored_value": "s", "page_value": "p"}


def test_aggregate_accuracy_excludes_unverifiable_and_page_markers():
    rows = [V(1, 1, "city", "match"), V(1, 2, "city", "match"), V(1, 3, "city", "mismatch"), V(1, 4, "city", "unverifiable"),
            V(1, 5, ar.PAGE_MARKER, "unverifiable"), V(1, 1, "start_date", "match")]
    a = ar.aggregate(rows)[1]
    assert a["fields"]["city"]["accuracy"] == pytest.approx(66.7, abs=0.1)
    assert a["accuracy"] == pytest.approx(75.0) and a["decisive"] == 4 and a["rows"] == 5 and a["unreadable"] == 1


def _agg(match, mismatch, fields=None):
    d = match + mismatch
    return {"match": match, "mismatch": mismatch, "decisive": d, "accuracy": round(100.0 * match / d, 1) if d else None,
            "fields": fields or {}, "rows": 5, "unreadable": 0}


def test_gate_green_amber_red_grey():
    assert ar.evaluate_source(_agg(98, 2), None)[0] == "green"
    assert ar.evaluate_source(_agg(93, 7), None)[0] == "amber"                      # < 95
    assert ar.evaluate_source(_agg(3, 1), None)[0] == "grey"                        # fewer than 5 decisive
    assert ar.evaluate_source(None, None)[0] == "grey"


def test_gate_overall_red_needs_two_consecutive_reports():
    cur, prev_bad, prev_ok = _agg(85, 15), _agg(80, 20), _agg(97, 3)
    st, why = ar.evaluate_source(cur, prev_bad)
    assert st == "red" and "two consecutive" in " ".join(why)
    st, why = ar.evaluate_source(cur, prev_ok)
    assert st == "amber" and "first report" in " ".join(why)
    assert ar.evaluate_source(cur, None)[0] == "amber"
    assert ar.evaluate_source(_agg(90, 10), prev_bad)[0] == "amber"                 # exactly 90 is not below 90


def test_gate_single_field_below_80_is_red():
    fields = {"city": {"match": 3, "mismatch": 3, "unverifiable": 0, "accuracy": 50.0},
              "start_date": {"match": 30, "mismatch": 0, "unverifiable": 0, "accuracy": 100.0}}
    st, why = ar.evaluate_source(_agg(33, 3, fields), None)
    assert st == "red" and any("city" in w for w in why)
    few = {"city": {"match": 1, "mismatch": 2, "unverifiable": 0, "accuracy": 33.3}}
    assert ar.evaluate_source(_agg(60, 2, few), None)[0] == "green"                  # < 5 verdicts on the field: no gate
    assert ar.evaluate_source(_agg(60, 2, few), None, window=_agg(60, 2, fields))[0] == "red"   # window overrides


def test_previous_reports_skip_current_and_scorecards():
    hist = [V(1, 1, "city", "mismatch", "acc-1", "2026-12-06T01:00:00"), V(1, 2, "city", "match", "acc-1", "2026-12-06T01:00:00"),
            V(1, 1, "city", "match", "acc-2", "2026-12-07T01:00:00"), V(1, 2, "city", "match", "acc-2", "2026-12-07T01:00:00"),
            V(1, 3, "city", "mismatch", "score-1", "2026-12-07T05:00:00"),
            V(1, 4, "city", "mismatch", "acc-3", "2026-12-08T01:00:00")]
    prev = ar.previous_reports(hist, "acc-3")
    assert prev[1]["accuracy"] == 100.0 and prev[1]["decisive"] == 2        # acc-2: the latest earlier nightly report


def test_repeated_mismatches_follow_up():
    rows = [V(1, 1, "venue_name", "mismatch"), V(1, 2, "venue_name", "mismatch"), V(1, 2, "venue_name", "mismatch"),
            V(1, 3, "city", "mismatch"), V(2, 9, "city", "mismatch"), V(2, 10, "city", "mismatch")]
    fu = ar.repeated_mismatches(rows)
    assert [(f["source_id"], f["field"], f["rows"]) for f in fu] == [(1, "venue_name", [1, 2]), (2, "city", [9, 10])]


# --------------------------------------------------------------------- run() end to end with fakes

class FakeFetcher:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def __enter__(self): return self
    def __exit__(self, *a): return False

    def get(self, row):
        self.calls.append(row["id"])
        return self.pages.get(row["id"], ""), None, "ok"


def _db(n=6, **extra):
    rows = [{"id": i, "source_id": 1, "conference_name": f"Congress {i}", "event_type": "conference", "event_format": "in_person",
             "start_date": "2027-03-12", "end_date": "2027-03-14", "venue_name": "ExCeL London", "city": "London",
             "cpd_points": None, "abstract_deadline": None, "abstract_open": False, "description": None, "archived": False,
             "source_url": f"https://x.org/{i}", "is_on_demand": False} for i in range(1, n + 1)]
    tables = {"conferences": rows, "scraper_sources": [{"id": 1, "source_name": "S1", "society": "S", "active": True}],
              "pricing_tiers": [], "field_checks": [], "contradiction_runs": []}
    tables.update(extra)
    return tables


def test_run_dry_run_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    cl = FakeClient(_db())
    pages = {i: PAGE for i in range(1, 7)}
    res = ar.run(cl, source_ids=[1], run_id="acc-t1", dry_run=True, out_dir=tmp_path, sample_pct=100, min_n=3,
                 fetcher_factory=lambda: FakeFetcher(pages), today=date(2026, 12, 8))
    assert cl.writes == [] and "dry run" in res["stored"]
    assert (tmp_path / "accuracy-2026-12-08-acc-t1-dryrun.md").exists() and (tmp_path / "accuracy-2026-12-08-acc-t1-dryrun.json").exists()
    assert res["sources"]["1"]["accuracy"] == 100.0 and not res["red"]


def test_run_writes_field_checks_only_and_never_conferences(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    cl = FakeClient(_db())
    ar.run(cl, source_ids=[1], run_id="acc-t2", dry_run=False, out_dir=tmp_path, sample_pct=100, min_n=3,
           fetcher_factory=lambda: FakeFetcher({i: PAGE for i in range(1, 7)}), today=date(2026, 12, 8))
    assert cl.written_tables() == {"field_checks"}
    rows = cl.tables["field_checks"]
    assert rows and all(r["run_id"] == "acc-t2" and r["verdict"] in acc.VERDICTS for r in rows)
    assert {r["conference_id"] for r in rows} == set(range(1, 7))


def test_run_rotation_checks_oldest_next_night(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    pages = {i: PAGE for i in range(1, 7)}
    cl = FakeClient(_db(20) )
    f1 = FakeFetcher({i: PAGE for i in range(1, 21)})
    ar.run(cl, source_ids=[1], run_id="acc-a", dry_run=False, out_dir=tmp_path, sample_pct=10, min_n=3, fetcher_factory=lambda: f1,
           today=date(2026, 12, 8))
    f2 = FakeFetcher({i: PAGE for i in range(1, 21)})
    ar.run(cl, source_ids=[1], run_id="acc-b", dry_run=False, out_dir=tmp_path, sample_pct=10, min_n=3, fetcher_factory=lambda: f2,
           today=date(2026, 12, 9))
    assert len(f1.calls) == 3 and not set(f1.calls) & set(f2.calls)          # the second night checks different rows


def test_run_red_after_two_bad_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    bad = PAGE.replace("12-14 March 2027", "20-22 March 2027")                # same month, other days: start/end mismatch
    cl = FakeClient(_db(10))
    kw = dict(source_ids=[1], dry_run=False, out_dir=tmp_path, sample_pct=100, min_n=3, today=date(2026, 12, 8))
    r1 = ar.run(cl, run_id="acc-1", fetcher_factory=lambda: FakeFetcher({i: bad for i in range(1, 11)}), **kw)
    assert r1["sources"]["1"]["status"] == "red"          # start_date and end_date are < 80 % over >= 5 verdicts
    assert r1["red"] is True
    assert any(f["field"] == "start_date" for f in r1["follow_ups"])


def test_run_unreadable_pages_use_marker_and_do_not_count(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    cl = FakeClient(_db(4))
    res = ar.run(cl, source_ids=[1], run_id="acc-u", dry_run=False, out_dir=tmp_path, sample_pct=100, min_n=3,
                 fetcher_factory=lambda: FakeFetcher({}), today=date(2026, 12, 8))
    assert {r["field"] for r in cl.tables["field_checks"]} == {ar.PAGE_MARKER}
    assert res["sources"]["1"]["unreadable"] == 4 and res["sources"]["1"]["status"] == "grey"


def test_run_budget_defers_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    cl = FakeClient(_db(6))
    res = ar.run(cl, source_ids=[1], run_id="acc-b", dry_run=True, out_dir=tmp_path, sample_pct=100, min_n=3, budget_s=-1,
                 fetcher_factory=lambda: FakeFetcher({i: PAGE for i in range(1, 7)}), today=date(2026, 12, 8))
    assert res["deferred"]["1"] and "Deferred" in res["markdown"]


def test_run_without_measurement_tables_still_reports(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    cl = FakeClient(_db(), missing={"field_checks", "contradiction_runs"})
    res = ar.run(cl, source_ids=[1], run_id="acc-m", dry_run=False, out_dir=tmp_path, sample_pct=100, min_n=3,
                 fetcher_factory=lambda: FakeFetcher({i: PAGE for i in range(1, 7)}), today=date(2026, 12, 8))
    assert "missing" in res["stored"] and cl.writes == []


def test_scorecard_run_writes_source_scorecards_md(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    cl = FakeClient(_db(6))
    res = ar.run(cl, source_ids=[1], run_id="score-1", dry_run=True, out_dir=tmp_path, scorecard=10, budget_s=600,
                 fetcher_factory=lambda: FakeFetcher({i: PAGE for i in range(1, 7)}), today=date(2026, 12, 8))
    assert (tmp_path / "source_scorecards_dryrun.md").exists() and res["scorecard"]
    assert res["sampled"] == {1: 5}                      # fewer than 10 live rows -> 5


def test_scorecard_real_filename(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    ar.run(FakeClient(_db(12)), source_ids=[1], run_id="score-2", dry_run=False, out_dir=tmp_path, scorecard=10,
           fetcher_factory=lambda: FakeFetcher({i: PAGE for i in range(1, 13)}), today=date(2026, 12, 8))
    assert (tmp_path / "source_scorecards.md").exists()


def test_main_exit_codes(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    bad = PAGE.replace("12-14 March 2027", "20-22 March 2027")
    cl = FakeClient(_db(10))
    monkeypatch.setattr(acc, "get_client", lambda: cl)
    monkeypatch.setattr(ar, "PageFetcher", lambda: FakeFetcher({i: bad for i in range(1, 11)}))
    base = ["--sources", "1", "--sample-pct", "100", "--min", "3", "--dry-run", "--out-dir", str(tmp_path)]
    assert ar.main(base) == 1
    assert ar.main(base + ["--no-fail"]) == 0
    assert ar.main(["--sources", "1", "--shard", "5/2", "--dry-run", "--out-dir", str(tmp_path)]) == 2


# ---- security review V1b L7 / L8

def test_robots_helper_error_means_no_fetch_and_a_warning(monkeypatch, caplog):
    """L7: a bug inside robots_gate used to be logged at DEBUG and the page was fetched WITHOUT the robots check."""
    import robots_gate
    calls = []

    class SpyCache:
        def get(self, url): calls.append(("get", url)); return "page text"
        def get_html(self, url): calls.append(("html", url)); return "<html></html>"

    def boom(url):
        raise RuntimeError("robots parser broke")

    monkeypatch.setattr(robots_gate, "allowed", boom)
    f = ar.PageFetcher()
    f._cache = SpyCache()
    with caplog.at_level("WARNING"):
        text, html, note = f.get({"id": 7, "source_url": "https://example.org/event"})
    assert (text, html, note) == ("", None, "robots_error") and calls == []
    assert any(r.levelno == logging.WARNING and "RuntimeError" in r.getMessage() for r in caplog.records)
    assert "robots parser broke" not in caplog.text


def test_robots_disallow_still_means_no_fetch(monkeypatch):
    import robots_gate
    monkeypatch.setattr(robots_gate, "allowed", lambda u: False)
    f = ar.PageFetcher()
    f._cache = None
    assert f.get({"id": 7, "source_url": "https://example.org/event"}) == ("", None, "robots_disallowed")


def test_tiers_are_read_with_evidence_text_so_the_evidence_match_path_works():
    """L8: evidence_text was never in the select list, so `t.get('evidence_text')` was always None."""
    asked = []

    class Spy(FakeClient):
        def table(self, name):
            q = super().table(name)
            orig = q.select
            q.select = lambda cols="*", **kw: (asked.append((name, cols)), orig(cols, **kw))[1]
            return q

    cl = Spy({"pricing_tiers": [{"id": 1, "conference_id": 5, "tier_label": "Delegate", "price_gbp": 300, "currency": "GBP",
                                 "evidence_url": None, "evidence_text": "Delegate rate 300"}]})
    rows = ar.load_tiers(cl, [5])
    assert asked and "evidence_text" in asked[0][1] and rows[0]["evidence_text"] == "Delegate rate 300"
    # and that text is what check_pricing_tiers can match on, with no matching number in the amounts list
    res = ar.check_pricing_tiers({"source_url": "https://e.org/x"}, [dict(rows[0], price_gbp=299.5)], "no figures here", "delegate rate 300 some more")
    assert res.verdict == "match"


def test_tiers_fall_back_when_the_column_does_not_exist_yet():
    class NoCol(FakeClient):
        def table(self, name):
            q = super().table(name)
            orig = q.execute

            def ex():
                if name == "pricing_tiers" and "evidence_text" in q.cols:
                    raise FakeAPIError("42703", "column pricing_tiers.evidence_text does not exist")
                return orig()
            q.execute = ex
            return q

    cl = NoCol({"pricing_tiers": [{"id": 1, "conference_id": 5, "tier_label": "Delegate", "price_gbp": 300}]})
    assert [t["id"] for t in ar.load_tiers(cl, [5])] == [1]


def test_run_selects_evidence_text_for_the_sampled_tiers(tmp_path, monkeypatch):
    """L8 end to end: the nightly run asks for pricing_tiers.evidence_text (a spy on the select list)."""
    monkeypatch.setattr(ar, "_audit_results", lambda *a: {})
    asked = []
    cl = FakeClient(_db())
    orig_table = cl.table

    def table(name):
        q = orig_table(name)
        orig_select = q.select
        q.select = lambda cols="*", **kw: (asked.append((name, cols)), orig_select(cols, **kw))[1]
        return q
    cl.table = table
    ar.run(cl, source_ids=[1], run_id="acc-t9", dry_run=True, out_dir=tmp_path, sample_pct=100, min_n=3,
           fetcher_factory=lambda: FakeFetcher({i: PAGE for i in range(1, 7)}), today=date(2026, 12, 8))
    tier_selects = [c for n, c in asked if n == "pricing_tiers"]
    assert tier_selects and all("evidence_text" in c for c in tier_selects)
