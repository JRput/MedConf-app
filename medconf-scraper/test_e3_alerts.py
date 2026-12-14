"""UX brief E section 3: follows + saved searches in fire_specialty_alerts.py.

- E3.2: the Python saved-search port produces exactly the website's filter spec and refuses exactly the same
  queries (shared vectors: medconf-website/src/lib/__tests__/fixtures/saved-search-vectors.json, also run by
  saved-search-vectors.test.ts), and postgrest-py sends the same parameters as postgrest-js.
- E3.1: a follow makes the next run include that society's new events (after the follow, live, clinical).
- One notification per user per run with sections; conference_ids = every counted id; watermark logic; skipped
  saved searches are logged with the 8-character user id only; tables / columns not deployed yet are tolerated;
  any other read failure stops the run before a write. Fakes only: nothing touches a database.
"""
import json
import os
from datetime import date, datetime, timedelta, timezone

import pytest
from postgrest import SyncPostgrestClient

import fire_specialty_alerts as f
from specialty_taxonomy import raw_values_for

VECTORS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..", "medconf-website", "src", "lib", "__tests__", "fixtures", "saved-search-vectors.json",
)
with open(VECTORS_PATH, encoding="utf-8") as fh:
    VECTORS = json.load(fh)
TODAY = date.fromisoformat(VECTORS["today"])


def _canonical(ops):
    out = []
    for op in ops:
        kind, col = op[0], op[1]
        val = op[2] if len(op) > 2 else None
        if kind == "in" and col == "specialty":
            if isinstance(val, dict) and "$parents" in val:
                val = [raw for slug in val["$parents"] for raw in raw_values_for(slug)]
            out.append([kind, col, sorted(val)])
        else:
            out.append([kind, col] if len(op) == 2 else [kind, col, val])
    return out


# ---------------------------------------------------------------- E3.2 shared vectors

@pytest.mark.parametrize("v", VECTORS["supported"], ids=lambda v: v["name"])
def test_vector_spec_matches_the_website(v):
    assert f.saved_search_problem(v["query"]) is None
    assert _canonical(f.directory_filter_spec(v["query"], TODAY)) == _canonical(v["spec"])


@pytest.mark.parametrize("v", VECTORS["unsupported"], ids=lambda v: v["name"])
def test_vector_refused_like_the_website(v):
    assert f.saved_search_problem(v["query"]) == v["problem"]
    with pytest.raises(f.UnsupportedSearch) as exc:
        f.directory_filter_spec(v["query"], TODAY)
    assert exc.value.reason == v["problem"]


def test_wire_params_match_postgrest_js():
    w = VECTORS["wire"]
    builder = SyncPostgrestClient("http://localhost.invalid").from_("directory_events").select("id")
    q = f.apply_filter_spec(builder, f.directory_filter_spec(w["query"], TODAY))
    params = [[k, v] for k, v in q.request.params.multi_items() if k != "select"]
    # Same parameters, compared as a multiset: httpx groups repeated keys (the two `or` filters, the two early-bird
    # bounds) where postgrest-js keeps call order, and PostgREST ANDs every filter parameter whatever the order.
    assert sorted(params) == sorted(w["params"])


def test_date_presets_at_month_and_year_edges():
    assert f.resolve_date_preset("next-3-months", date(2026, 11, 30)) == ("2026-11-30", "2027-01-31")
    assert f.resolve_date_preset("next-3-months", date(2027, 1, 15)) == ("2027-01-15", "2027-03-31")
    assert f.resolve_date_preset("this-month", date(2028, 2, 10)) == ("2028-02-10", "2028-02-29")
    assert f.resolve_date_preset("this-year", date(2027, 6, 1)) == ("2027-06-01", "2027-12-31")


# ---------------------------------------------------------------- fake Supabase

class Resp:
    def __init__(self, data):
        self.data = data


class MissingError(Exception):
    pass


class Q:
    """Records every call; evaluates in_/eq/gt in memory, records the rest (or_, filter, gte, lte) unapplied."""

    def __init__(self, db, table):
        self.db, self.table = db, table
        self.op, self.row, self.rng = "select", None, None
        self.filters = []

    def select(self, *a, **k): return self
    def order(self, *a, **k): self.db.orders.append((self.table, a)); return self
    def insert(self, row): self.op, self.row = "insert", row; return self
    def update(self, row): self.op, self.row = "update", row; return self
    def eq(self, k, v): self.filters.append(("eq", k, v)); return self
    def in_(self, k, v): self.filters.append(("in", k, list(v))); return self
    def gt(self, k, v): self.filters.append(("gt", k, v)); return self
    def ilike(self, k, v): self.filters.append(("ilike", k, v)); return self
    def gte(self, k, v): self.filters.append(("gte", k, v)); return self
    def lte(self, k, v): self.filters.append(("lte", k, v)); return self
    def or_(self, s): self.filters.append(("or", s)); return self
    def filter(self, k, op, v): self.filters.append(("filter", k, op, v)); return self
    def range(self, a, b): self.rng = (a, b); return self

    def _match(self, row):
        for flt in self.filters:
            kind = flt[0]
            if kind == "eq":
                want = flt[2]
                have = row.get(flt[1])
                if isinstance(have, bool):
                    want = want in (True, "true")
                if have != want:
                    return False
            elif kind == "in" and row.get(flt[1]) not in flt[2]:
                return False
            elif kind == "gt" and not (f._ts(row.get(flt[1])) and f._ts(row.get(flt[1])) > f._ts(flt[2])):
                return False
        return True

    def execute(self):
        db = self.db
        db.calls.append((self.table, self.op, list(self.filters)))
        if self.table in db.raise_on:
            raise db.raise_on[self.table]
        if self.op == "insert":
            if self.table == "notifications" and "sections" in self.row and db.no_sections_column:
                raise MissingError("{'code': 'PGRST204', 'message': \"Could not find the 'sections' column of 'notifications'\"}")
            db.inserts.append((self.table, self.row))
            return Resp([self.row])
        if self.op == "update":
            db.updates.append((self.table, self.row, list(self.filters)))
            return Resp([])
        rows = [r for r in db.rows.get(self.table, []) if self._match(r)]
        a, b = self.rng if self.rng else (0, len(rows))
        return Resp(rows[a:b + 1])


class ProfileQ(Q):
    def __init__(self, db, table, cols):
        super().__init__(db, table)
        self.cols = cols

    def execute(self):
        if "extra_specialties" in self.cols and self.db.no_extras_column:
            self.db.calls.append((self.table, "select", []))
            raise MissingError("{'code': '42703', 'message': 'column user_profiles.extra_specialties does not exist'}")
        return super().execute()


class Table:
    def __init__(self, db, name):
        self.db, self.name = db, name

    def select(self, cols="*", **k):
        q = ProfileQ(self.db, self.name, cols) if self.name == "user_profiles" else Q(self.db, self.name)
        return q

    def insert(self, row):
        return Q(self.db, self.name).insert(row)

    def update(self, row):
        return Q(self.db, self.name).update(row)


NOW = datetime.now(timezone.utc)


def iso(dt):
    return dt.isoformat()


class FakeDB:
    def __init__(self):
        self.rows = {"notification_preferences": [], "user_profiles": [], "conferences": [], "directory_events": [],
                     "user_follows": [], "saved_searches": [], "notifications": []}
        self.calls, self.inserts, self.updates, self.orders = [], [], [], []
        self.raise_on = {}
        self.no_sections_column = False
        self.no_extras_column = False

    def table(self, name):
        return Table(self, name)

    def user(self, uid, specialty=None, watermark=None, extras=None, prefs=True):
        if prefs is not None:
            self.rows["notification_preferences"].append({"id": uid, "email_new_conferences": prefs})
        p = {"id": uid, "specialty": specialty, "last_specialty_alert_at": watermark}
        if extras is not None:
            p["extra_specialties"] = extras
        self.rows["user_profiles"].append(p)

    def event(self, eid, society, created, specialty="Oncology", non_clinical=False, kind="conference"):
        row = {"id": eid, "conference_name": f"Event {eid}", "event_type": kind, "society": society,
               "created_at": iso(created), "specialty": specialty, "is_non_clinical": non_clinical, "archived": False}
        self.rows["directory_events"].append(row)
        self.rows["conferences"].append(row)
        return row


UID = "11111111-2222-3333-4444-555555555555"


def notif(db):
    return [r for t, r in db.inserts if t == "notifications"]


# ---------------------------------------------------------------- E3.1 follow -> next run includes the society

def test_follow_includes_that_societys_new_events_only():
    db = FakeDB()
    db.user(UID, specialty=None)
    followed_at = NOW - timedelta(days=2)
    db.rows["user_follows"].append({"user_id": UID, "society_code": "ESMO", "created_at": iso(followed_at)})
    db.event(1, "ESMO", NOW - timedelta(hours=5))                      # new since the follow -> in
    db.event(2, "ESMO", NOW - timedelta(days=10))                      # before the follow -> out
    db.event(3, "RCP", NOW - timedelta(hours=5))                       # not followed -> out
    db.event(4, "ESMO", NOW - timedelta(hours=5), non_clinical=True)   # non-clinical -> out
    summary = f.fire_alerts(db)
    assert summary["alerts"] == 1 and summary["errors"] == 0
    (row,) = notif(db)
    assert row["conference_ids"] == [1]
    assert row["title"] == "1 new conference for you"
    assert row["sections"] == [{"kind": "society", "label": "From societies you follow", "key": ["ESMO"], "count": 1, "names": ["Event 1"]}]
    assert row["body"] == "From societies you follow (ESMO): Event 1"
    # the directory view (live rows only) was queried with the society list and the non-clinical rule
    q = [c for c in db.calls if c[0] == "directory_events"][0]
    assert ("in", "society", ["ESMO"]) in q[2] and ("eq", "is_non_clinical", "false") in q[2]
    # watermark advanced
    assert any(t == "user_profiles" and "last_specialty_alert_at" in r for t, r, _ in db.updates)


def test_next_run_after_the_watermark_sends_nothing_new():
    db = FakeDB()
    db.user(UID, specialty=None, watermark=iso(NOW - timedelta(hours=1)))
    db.rows["user_follows"].append({"user_id": UID, "society_code": "ESMO", "created_at": iso(NOW - timedelta(days=3))})
    db.event(1, "ESMO", NOW - timedelta(hours=5))  # older than the watermark, but already alerted
    db.rows["notifications"].append({"id": 1, "user_id": UID, "conference_ids": [1], "created_at": iso(NOW - timedelta(hours=1))})
    f.fire_alerts(db)
    assert notif(db) == []


def test_follow_keeps_non_clinical_for_leadership_management():
    db = FakeDB()
    db.user(UID, specialty="leadership-management")
    db.rows["user_follows"].append({"user_id": UID, "society_code": "FMLM", "created_at": iso(NOW - timedelta(days=1))})
    db.event(9, "FMLM", NOW - timedelta(hours=2), specialty="Medical Leadership", non_clinical=True)
    f.fire_alerts(db)
    q = [c for c in db.calls if c[0] == "directory_events"][0]
    assert not any(flt[0] == "eq" and flt[1] == "is_non_clinical" for flt in q[2])


# ---------------------------------------------------------------- one notification, three sections

def test_one_notification_with_specialty_society_and_saved_search_sections():
    db = FakeDB()
    db.user(UID, specialty="oncology", watermark=iso(NOW - timedelta(days=1)))
    db.rows["user_follows"].append({"user_id": UID, "society_code": "ESMO", "created_at": iso(NOW - timedelta(days=5))})
    db.rows["saved_searches"].append({"id": "s-1", "user_id": UID, "name": "Lung meetings", "query": "society=BTOG",
                                      "created_at": iso(NOW - timedelta(days=5)), "last_alerted_at": None})
    db.event(1, "ESMO", NOW - timedelta(hours=3))                       # oncology + followed society
    db.event(2, "ASCO", NOW - timedelta(hours=3))                       # oncology only
    db.event(3, "BTOG", NOW - timedelta(hours=3), specialty="Respiratory Medicine")  # saved search only
    summary = f.fire_alerts(db)
    assert summary["alerts"] == 1
    (row,) = notif(db)
    assert sorted(row["conference_ids"]) == [1, 2, 3] and len(row["conference_ids"]) == 3  # de-duplicated
    assert row["title"] == "3 new conferences for you"
    kinds = [s["kind"] for s in row["sections"]]
    assert kinds == ["specialty", "society", "saved_search"]
    spec, soc, saved = row["sections"]
    assert spec["key"] == ["oncology"] and spec["label"] == "Oncology" and spec["count"] == 2
    assert soc["key"] == ["ESMO"] and soc["count"] == 1
    assert saved == {"kind": "saved_search", "label": "Lung meetings", "key": "society=BTOG", "count": 1, "names": ["Event 3"], "id": "s-1"}
    assert row["body"].split("\n")[2] == "Your saved search “Lung meetings”: Event 3"
    # the saved search that contributed is stamped; the watermark moves once
    (stamp,) = [u for u in db.updates if u[0] == "saved_searches"]
    assert set(stamp[1]) == {"last_alerted_at"} and stamp[2] == [("in", "id", ["s-1"])]
    assert len([u for u in db.updates if u[0] == "user_profiles"]) == 1


def test_specialty_only_keeps_the_original_title_and_body():
    db = FakeDB()
    db.user(UID, specialty="oncology")
    for i in range(1, 6):
        db.event(i, "ASCO", NOW - timedelta(hours=i))
    f.fire_alerts(db)
    (row,) = notif(db)
    assert row["title"] == "5 new Oncology conferences"
    assert row["body"] == "Event 1, Event 2, Event 3 + 2 more"
    assert row["sections"][0]["kind"] == "specialty"


def test_extra_specialties_are_a_second_specialty_key_when_the_column_exists():
    db = FakeDB()
    db.user(UID, specialty="oncology", extras=["cardiology"])
    db.event(1, "ASCO", NOW - timedelta(hours=1), specialty="Oncology")
    db.event(2, "BCS", NOW - timedelta(hours=1), specialty="Cardiology")
    f.fire_alerts(db)
    (row,) = notif(db)
    assert row["sections"][0]["key"] == ["oncology", "cardiology"]
    assert row["title"] == "2 new conferences for you"


def test_extra_specialties_column_absent_is_tolerated():
    db = FakeDB()
    db.no_extras_column = True
    db.user(UID, specialty="oncology")
    db.event(1, "ASCO", NOW - timedelta(hours=1))
    summary = f.fire_alerts(db)
    assert summary["errors"] == 0 and len(notif(db)) == 1


def test_saved_search_uses_the_directory_spec_and_its_own_bound():
    db = FakeDB()
    db.user(UID, specialty=None, watermark=iso(NOW - timedelta(days=30)))
    created = NOW - timedelta(days=2)
    alerted = NOW - timedelta(hours=10)
    db.rows["saved_searches"].append({"id": "s-9", "user_id": UID, "name": "x", "query": "q=lung&society=BTOG&datePreset=this-year",
                                      "created_at": iso(created), "last_alerted_at": iso(alerted)})
    db.event(1, "BTOG", NOW - timedelta(hours=1))
    db.event(2, "BTOG", NOW - timedelta(hours=20))  # already alerted (earlier notification) -> out
    db.rows["notifications"].append({"id": 7, "user_id": UID, "conference_ids": [2], "created_at": iso(alerted)})
    f.fire_alerts(db)
    (row,) = notif(db)
    assert row["conference_ids"] == [1]
    q = [c for c in db.calls if c[0] == "directory_events"][0][2]
    assert ("in", "society", ["BTOG"]) in q
    assert ("filter", "search_vector", "wfts(english)", "lung") in q
    assert any(flt[0] == "lte" and flt[1] == "start_date" for flt in q)
    assert any(flt[0] == "gt" and flt[1] == "created_at" for flt in q)


# ---------------------------------------------------------------- refusals, privacy, robustness

def test_unsupported_saved_search_is_skipped_and_logged_with_the_short_id_only(capsys):
    db = FakeDB()
    db.user(UID, specialty=None)
    db.rows["saved_searches"].append({"id": "s-2", "user_id": UID, "name": "Secret interest name", "query": "format=virtual",
                                      "created_at": iso(NOW - timedelta(days=1)), "last_alerted_at": None})
    db.event(1, "ESMO", NOW - timedelta(hours=1))
    summary = f.fire_alerts(db)
    out = capsys.readouterr().out
    assert summary["skipped_searches"] == 1 and summary["errors"] == 0
    assert notif(db) == []                                  # never widened into "everything"
    assert not [c for c in db.calls if c[0] == "directory_events"]
    assert "11111111" in out and UID not in out
    assert "Secret interest name" not in out and "virtual" not in out
    assert "unsupported: bad_value" in out


def test_logs_never_print_a_full_user_id(capsys):
    db = FakeDB()
    db.user(UID, specialty="oncology")
    db.event(1, "ASCO", NOW - timedelta(hours=1))
    f.fire_alerts(db)
    f.fire_alerts(db, dry_run=True)
    out = capsys.readouterr().out
    assert UID not in out and "11111111" in out


def test_tables_not_deployed_yet_are_tolerated():
    db = FakeDB()
    db.raise_on["user_follows"] = MissingError("{'code': 'PGRST205', 'message': \"Could not find the table 'public.user_follows'\"}")
    db.raise_on["saved_searches"] = MissingError("{'code': '42P01', 'message': 'relation does not exist'}")
    db.user(UID, specialty="oncology")
    db.event(1, "ASCO", NOW - timedelta(hours=1))
    summary = f.fire_alerts(db)
    assert summary["errors"] == 0 and len(notif(db)) == 1


def test_any_other_read_failure_stops_the_run_before_a_write():
    db = FakeDB()
    db.raise_on["saved_searches"] = RuntimeError("connection reset")
    db.user(UID, specialty="oncology")
    db.event(1, "ASCO", NOW - timedelta(hours=1))
    summary = f.fire_alerts(db)
    assert summary["errors"] == 1
    assert db.inserts == [] and db.updates == []


def test_sections_column_missing_falls_back_to_the_plain_row():
    db = FakeDB()
    db.no_sections_column = True
    db.user(UID, specialty="oncology")
    db.event(1, "ASCO", NOW - timedelta(hours=1))
    summary = f.fire_alerts(db)
    (row,) = notif(db)
    assert "sections" not in row and row["conference_ids"] == [1]
    assert summary["errors"] == 0


def test_dry_run_writes_nothing():
    db = FakeDB()
    db.user(UID, specialty="oncology")
    db.rows["user_follows"].append({"user_id": UID, "society_code": "ESMO", "created_at": iso(NOW - timedelta(days=1))})
    db.event(1, "ESMO", NOW - timedelta(hours=1))
    summary = f.fire_alerts(db, dry_run=True)
    assert summary["alerts"] == 1 and db.inserts == [] and db.updates == []


def test_user_without_follows_specialty_or_searches_is_ignored():
    db = FakeDB()
    db.user(UID, specialty="other")
    db.event(1, "ESMO", NOW - timedelta(hours=1))
    summary = f.fire_alerts(db)
    assert summary["users"] == 0 and notif(db) == []


def test_build_notification_dedupes_and_counts_every_id():
    a = {"id": 1, "conference_name": "A", "event_type": "course"}
    b = {"id": 2, "conference_name": "B", "event_type": "course"}
    note = f.build_notification([
        {"kind": "society", "label": "From societies you follow", "key": ["RCP"], "rows": [a, b]},
        {"kind": "saved_search", "label": "Mine", "key": "society=RCP", "id": "s", "rows": [b]},
        {"kind": "specialty", "label": "Oncology", "key": ["oncology"], "rows": []},
    ])
    assert note["conference_ids"] == [1, 2]
    assert note["title"] == "2 new courses for you"
    assert [s["kind"] for s in note["sections"]] == ["society", "saved_search"]
    assert f.build_notification([]) is None


# ---------------------------------------------------------------- E3-FX1

def _search(db, sid="s-1", query="society=BTOG", name="Mine", created=None):
    db.rows["saved_searches"].append({"id": sid, "user_id": UID, "name": name, "query": query,
                                      "created_at": iso(created or NOW - timedelta(days=30)), "last_alerted_at": None})


def test_m1_event_filled_after_the_watermark_is_still_alerted_once():
    db = FakeDB()
    db.user(UID, specialty=None, watermark=iso(NOW - timedelta(hours=2)))   # watermark moved past the event's created_at
    _search(db)
    db.rows["user_follows"].append({"user_id": UID, "society_code": "ESMO", "created_at": iso(NOW - timedelta(days=30))})
    db.event(1, "BTOG", NOW - timedelta(hours=6))
    db.event(2, "ESMO", NOW - timedelta(hours=6))
    db.event(3, "BTOG", NOW - timedelta(days=9))     # outside the 7-day look-back -> out
    f.fire_alerts(db)
    (row,) = notif(db)
    assert sorted(row["conference_ids"]) == [1, 2]
    # the next night: those ids are in the user's notifications now -> no duplicate
    db.rows["notifications"].append({"id": 1, "user_id": UID, "conference_ids": row["conference_ids"],
                                     "created_at": iso(NOW)})
    before = len(notif(db))
    f.fire_alerts(db)
    assert len(notif(db)) == before


def test_m1_never_before_the_search_or_follow_itself():
    db = FakeDB()
    db.user(UID, specialty=None)
    _search(db, created=NOW - timedelta(hours=1))
    db.rows["user_follows"].append({"user_id": UID, "society_code": "ESMO", "created_at": iso(NOW - timedelta(hours=1))})
    db.event(1, "BTOG", NOW - timedelta(hours=5))
    db.event(2, "ESMO", NOW - timedelta(hours=5))
    f.fire_alerts(db)
    assert notif(db) == []


def test_m1_other_users_notifications_do_not_suppress():
    db = FakeDB()
    db.user(UID, specialty=None)
    _search(db)
    db.event(1, "BTOG", NOW - timedelta(hours=6))
    db.rows["notifications"].append({"id": 1, "user_id": "someone-else", "conference_ids": [1], "created_at": iso(NOW)})
    f.fire_alerts(db)
    assert [r["conference_ids"] for r in notif(db)] == [[1]]


def test_m2_missing_preferences_row_is_opted_in_but_false_stays_off():
    db = FakeDB()
    other = "99999999-2222-3333-4444-555555555555"
    db.user(UID, specialty="oncology", prefs=None)       # no preferences row
    db.user(other, specialty="oncology", prefs=False)    # explicitly off
    db.event(1, "ASCO", NOW - timedelta(hours=1))
    f.fire_alerts(db)
    assert [r["user_id"] for r in notif(db)] == [UID]


def test_low1_sections_are_bounded_and_fit_the_16kb_check():
    long = "x" * 400
    sections = [{"kind": "saved_search", "label": long, "key": "q=" + long * 3, "id": f"s{i}",
                 "rows": [{"id": j, "conference_name": long, "event_type": "conference"} for j in range(5)]}
                for i in range(10)]
    note = f.build_notification(sections)
    assert all(len(s["label"]) <= 120 and len(s["key"]) <= 500 for s in note["sections"])
    assert all(len(n) <= 120 and len(s["names"]) <= 3 for s in note["sections"] for n in s["names"])
    assert len(json.dumps(note["sections"], ensure_ascii=False).encode()) < 16000


def test_low1_check_violation_retries_without_sections(capsys):
    db = FakeDB()
    db.user(UID, specialty="oncology")
    db.event(1, "ASCO", NOW - timedelta(hours=1))
    real = Q.execute

    def execute(self):
        if self.op == "insert" and self.table == "notifications" and "sections" in self.row:
            raise MissingError("{'code': '23514', 'message': 'new row violates check constraint \"notifications_sections_check\"'}")
        return real(self)
    Q.execute = execute
    try:
        summary = f.fire_alerts(db)
    finally:
        Q.execute = real
    out = capsys.readouterr().out
    (row,) = notif(db)
    assert "sections" not in row and row["conference_ids"] == [1]
    assert summary["errors"] == 0 and summary["alerts"] == 1
    assert "23514" in out and UID not in out and "11111111" in out
    assert any(t == "user_profiles" for t, _, _ in db.updates)   # watermark still moves


def test_low2_paged_reads_have_a_stable_order():
    db = FakeDB()
    db.user(UID, specialty="oncology")
    f.fire_alerts(db)
    orders = {}
    for table, args in db.orders:
        orders.setdefault(table, []).append(args)
    assert orders["user_follows"] == [("user_id",), ("society_code",)]
    assert orders["saved_searches"] == [("user_id",), ("id",)]

# ---------------------------------------------------------------- UX brief E section 1: extra_specialties now exists

def test_extra_specialties_alone_alert_a_user_without_a_main_specialty():
    db = FakeDB()
    db.user(UID, specialty=None, extras=["cardiology"])
    db.event(1, "BCS", NOW - timedelta(hours=1), specialty="Cardiology")
    db.event(2, "ASCO", NOW - timedelta(hours=1), specialty="Oncology")
    f.fire_alerts(db)
    (row,) = notif(db)
    assert row["conference_ids"] == [1]
    assert row["sections"][0]["kind"] == "specialty" and row["sections"][0]["key"] == ["cardiology"]


def test_extra_specialties_beyond_three_other_and_duplicates_are_ignored():
    db = FakeDB()
    db.user(UID, specialty="oncology", extras=["oncology", "other", "cardiology", "urology", "dermatology"])
    for i, spec in enumerate(["Oncology", "Cardiology", "Urology", "Dermatology"], start=1):
        db.event(i, "X", NOW - timedelta(hours=1), specialty=spec)
    f.fire_alerts(db)
    (row,) = notif(db)
    # at most three extras are read (as the column allows); within them the duplicate main specialty and "other" are
    # skipped, so the stored ["oncology", "other", "cardiology", ...] adds cardiology only
    assert row["sections"][0]["key"] == ["oncology", "cardiology"]
    assert sorted(row["conference_ids"]) == [1, 2]
    assert len([c for c in db.calls if c[0] == "conferences"]) == 2


def test_three_valid_extra_specialties_each_add_a_specialty_key():
    db = FakeDB()
    db.user(UID, specialty="oncology", extras=["cardiology", "urology", "dermatology"])
    for i, spec in enumerate(["Oncology", "Cardiology", "Urology", "Dermatology", "Ophthalmology"], start=1):
        db.event(i, "X", NOW - timedelta(hours=1), specialty=spec)
    f.fire_alerts(db)
    (row,) = notif(db)
    assert row["sections"][0]["key"] == ["oncology", "cardiology", "urology", "dermatology"]
    assert sorted(row["conference_ids"]) == [1, 2, 3, 4]


def test_leadership_management_as_an_extra_specialty_keeps_non_clinical_events():
    db = FakeDB()
    db.user(UID, specialty="oncology", extras=["leadership-management"])
    db.event(1, "FMLM", NOW - timedelta(hours=1), specialty="Medical Leadership", non_clinical=True)
    db.event(2, "ASCO", NOW - timedelta(hours=1), specialty="Oncology", non_clinical=True)
    f.fire_alerts(db)
    (row,) = notif(db)
    # the leadership specialty keeps its non-clinical events; oncology still hides them
    assert row["conference_ids"] == [1]
    onc_q, lead_q = [c for c in db.calls if c[0] == "conferences"]
    assert ("eq", "is_non_clinical", False) in onc_q[2]
    assert not any(flt[0] == "eq" and flt[1] == "is_non_clinical" for flt in lead_q[2])


def test_extra_specialties_null_or_not_a_list_is_tolerated():
    for extras in (None, "cardiology", [None, 3]):
        db = FakeDB()
        db.user(UID, specialty="oncology")
        db.rows["user_profiles"][0]["extra_specialties"] = extras
        db.event(1, "ASCO", NOW - timedelta(hours=1), specialty="Oncology")
        db.event(2, "BCS", NOW - timedelta(hours=1), specialty="Cardiology")
        summary = f.fire_alerts(db)
        assert summary["errors"] == 0
        (row,) = notif(db)
        assert row["conference_ids"] == [1]
