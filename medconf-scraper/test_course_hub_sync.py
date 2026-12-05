"""Course-hub pipeline (RESUS R1): ALWAYS_REDETAIL, session sync, parent dates, un-archive,
archival that respects future sessions, centre-charge tiers dropped at the insert boundary.
Mocked agent and database; no network."""
import sys
import types
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

import database
import scraper as scraper_mod

TODAY = date.today()


def iso(days):
    return (TODAY + timedelta(days=days)).isoformat()


# --------------------------------------------------------------------------
# scrape_source harness
# --------------------------------------------------------------------------
class _Ext:
    def __init__(self, always):
        if always is not None:
            self.ALWAYS_REDETAIL = always


class _Agent:
    def __init__(self, shells, always, detail):
        self.extractor = _Ext(always)
        self._shells, self._detail = shells, detail
        self.browser = type("B", (), {"challenged_count": 0})()
        self.detailed = 0

    def open_browser(self): pass
    def close_browser(self): pass
    def list_shells(self): return self._shells

    def extract_detail_for_shell(self, shell):
        self.detailed += 1
        return dict(self._detail(shell))


def _detail(**over):
    def f(shell):
        d = {"conference_name": shell["title"], "start_date": iso(1), "end_date": iso(1),
             "event_type": "course", "description": "d" * 60, "specialty": "Resuscitation",
             "event_format": "in_person", "venue_name": "V", "city": "Leeds",
             "organiser_url": shell["booking_url"]}
        d.update(over)
        return d
    return f


def _run(monkeypatch, existing, detail, always=True, shells=None, stored=None):
    shells = shells or [{"title": "ALS", "booking_url": "https://x/als"}]
    if existing is not None and "listing_hash" not in existing:
        existing["listing_hash"] = scraper_mod._compute_listing_hash(shells[0])  # unchanged listing
    rec = SimpleNamespace(updates=[], deleted=[], inserted=[], agent=None, tiers=[], bumped=[])
    monkeypatch.setattr(scraper_mod, "_stored_future_sessions", lambda i: list(stored or []))
    rec.agent = _Agent(shells, always, detail)
    monkeypatch.setattr(scraper_mod, "AgentLoop", lambda src: rec.agent)
    monkeypatch.setattr(scraper_mod, "get_conference_by_source_url", lambda u: existing)
    monkeypatch.setattr(scraper_mod, "update_conference", lambda i, ch: rec.updates.append((i, ch)))
    monkeypatch.setattr(scraper_mod, "insert_conference", lambda d: rec.updates.append(("new", d)) or 77)
    monkeypatch.setattr(scraper_mod, "bump_last_seen", lambda i: rec.bumped.append(i))
    monkeypatch.setattr(scraper_mod, "delete_pricing_tiers", lambda i: None)
    monkeypatch.setattr(scraper_mod, "insert_pricing_tiers", lambda i, t: rec.tiers.append(list(t)))
    monkeypatch.setattr(scraper_mod, "delete_course_sessions", lambda i: rec.deleted.append(i))
    monkeypatch.setattr(scraper_mod, "insert_course_sessions",
                        lambda i, s: rec.inserted.append((i, [x["start_date"] for x in s])) or
                        [{"id": f"u{k}"} for k, _ in enumerate(s)])
    monkeypatch.setattr(scraper_mod.http_fetch, "reset_blocks", lambda: None)
    rec.summary = scraper_mod.scrape_source({"id": 29, "source_name": "Resus"})
    return rec


def _row(**kw):
    r = {"id": 5, "event_format": "in_person", "venue_name": "V", "city": "Leeds",
         "event_type": "course", "pricing_tiers": [{"id": 1}], "archived": False,
         "start_date": iso(-30), "end_date": iso(-30)}
    r.update(kw)
    return r


def _s(a, b=None):
    return {"start_date": iso(a), "end_date": iso(b if b is not None else a)}


# 1. old code: ALWAYS_REDETAIL unknown, matching hash -> fast skip, nothing detailed.
def test_always_redetail_bypasses_the_listing_hash(monkeypatch):
    rec = _run(monkeypatch, _row(), _detail(sessions=[_s(3)]))
    assert rec.agent.detailed == 1 and rec.updates


def test_without_the_flag_an_unchanged_listing_is_still_skipped(monkeypatch):
    rec = _run(monkeypatch, _row(), _detail(sessions=[_s(3)]), always=None)
    assert rec.agent.detailed == 0 and rec.updates == []
    rec = _run(monkeypatch, _row(), _detail(sessions=[_s(3)]), always=False)
    assert rec.agent.detailed == 0


def test_log_line_once_and_counts(monkeypatch):
    msgs = []
    monkeypatch.setattr(scraper_mod.logger, "info", lambda m, *a, **k: msgs.append(m))
    _run(monkeypatch, _row(), _detail(sessions=[_s(3)]))
    assert sum("course hub: re-detailing all 1 shells" in m for m in msgs) == 1
    assert any("re-detailed=1" in m for m in msgs)


def test_always_redetail_uses_full_not_hook_rules(monkeypatch):
    # hook rules would keep a stored venue when the page yields None; full rules write it
    rec = _run(monkeypatch, _row(), _detail(sessions=[_s(3)], venue_name=None))
    assert rec.updates[0][1]["venue_name"] is None


# 2. old code: past sessions were inserted as-is, no filtering.
def test_sessions_replaced_and_past_ones_dropped(monkeypatch):
    rec = _run(monkeypatch, _row(), _detail(sessions=[_s(-9), _s(4), _s(11)]))
    assert rec.deleted == [5]
    assert rec.inserted == [(5, [iso(4), iso(11)])]


# 3. old code: an empty list wiped stored sessions on any non-hook re-detail.
def test_empty_list_keeps_stored_sessions_unless_confirmed(monkeypatch):
    warns = []
    monkeypatch.setattr(scraper_mod.logger, "warning", lambda m, *a, **k: warns.append(m))
    rec = _run(monkeypatch, _row(), _detail(sessions=[]))
    assert rec.deleted == [] and rec.inserted == []
    assert any("kept stored sessions" in w for w in warns)


def test_confirmed_empty_wipes_stored_sessions(monkeypatch):
    rec = _run(monkeypatch, _row(), _detail(sessions=[], _sessions_confirmed_empty=True))
    assert rec.deleted == [5] and rec.inserted == [(5, [])]
    # the private flag never reaches the conferences write
    assert all("_sessions_confirmed_empty" not in ch for _, ch in rec.updates)


def test_all_sessions_past_replaces_with_nothing_and_does_not_unarchive(monkeypatch):
    rec = _run(monkeypatch, _row(archived=True), _detail(sessions=[_s(-5), _s(-2)]))
    assert rec.deleted == [5]
    assert rec.updates[0][1].get("archived") is not False


# 4. old code: parent dates came only from the extractor.
def test_parent_dates_come_from_the_sessions(monkeypatch):
    rec = _run(monkeypatch, _row(), _detail(sessions=[_s(20, 21), _s(6, 7), _s(-3)],
                                            start_date=iso(-3), end_date=iso(-3)))
    ch = rec.updates[0][1]
    assert ch["start_date"] == iso(6) and ch["end_date"] == iso(21)


def test_parent_end_falls_back_to_session_start(monkeypatch):
    rec = _run(monkeypatch, _row(), _detail(sessions=[{"start_date": iso(8)}, {"start_date": iso(5)}]))
    ch = rec.updates[0][1]
    assert (ch["start_date"], ch["end_date"]) == (iso(5), iso(8))


def test_no_sessions_key_leaves_extractor_dates(monkeypatch):
    rec = _run(monkeypatch, _row(), _detail(start_date=iso(40), end_date=iso(41)))
    ch = rec.updates[0][1]
    assert ch["start_date"] == iso(40) and ch["end_date"] == iso(41) and rec.deleted == []


# 5. old code: no un-archive (and the validator default un-archived finished courses).
def test_future_session_unarchives_and_logs(monkeypatch):
    infos = []
    monkeypatch.setattr(scraper_mod.logger, "info", lambda m, *a, **k: infos.append(m))
    rec = _run(monkeypatch, _row(archived=True), _detail(sessions=[_s(3), _s(9)]))
    assert rec.updates[0][1]["archived"] is False
    assert any("un-archived course 5: 2 future sessions" in m for m in infos)


def test_finished_course_stays_archived_on_redetail(monkeypatch):
    rec = _run(monkeypatch, _row(archived=True), _detail(sessions=[_s(-5)]))
    assert "archived" not in rec.updates[0][1]


# --------------------------------------------------------------------------
# archival against an in-memory supabase
# --------------------------------------------------------------------------
class _Q:
    def __init__(self, db, table):
        self.db, self.t, self.f, self.op, self.payload, self.rng = db, table, [], "select", None, None

    def select(self, *_): return self
    def update(self, p): self.op, self.payload = "update", p; return self
    def eq(self, c, v): self.f.append(lambda r: r.get(c) == v); return self
    def lt(self, c, v): self.f.append(lambda r: r.get(c) is not None and r[c] < v); return self
    def gte(self, c, v): self.f.append(lambda r: r.get(c) is not None and r[c] >= v); return self
    def is_(self, c, v): self.f.append(lambda r: r.get(c) is None); return self
    def in_(self, c, vs): self.f.append(lambda r: r.get(c) in vs); return self
    def order(self, *_): return self
    def range(self, a, b): self.rng = (a, b); return self

    def execute(self):
        rows = [r for r in self.db[self.t] if all(f(r) for f in self.f)]
        if self.op == "update":
            for r in rows:
                r.update(self.payload)
            return SimpleNamespace(data=rows)
        if self.rng:
            rows = rows[self.rng[0]:self.rng[1] + 1]
        return SimpleNamespace(data=[dict(r) for r in rows])


class _SB:
    def __init__(self, db): self.db = db
    def table(self, name): return _Q(self.db, name)


def _conf(i, **kw):
    r = {"id": i, "archived": False, "is_on_demand": False, "start_date": iso(-40), "end_date": iso(-30)}
    r.update(kw)
    return r


def test_archival_skips_a_course_with_a_future_session_and_archives_a_finished_one(monkeypatch):
    db = {"conferences": [_conf(1), _conf(2), _conf(3, end_date=iso(5))],
          "course_sessions": [{"course_id": 1, "start_date": iso(7)},
                              {"course_id": 2, "start_date": iso(-10)}]}
    monkeypatch.setattr(database, "supabase", _SB(db))
    n = database.archive_expired_conferences()
    by = {r["id"]: r["archived"] for r in db["conferences"]}
    assert by == {1: False, 2: True, 3: False} and n == 1


def test_undated_past_course_with_future_session_not_archived(monkeypatch):
    db = {"conferences": [_conf(1, end_date=None), _conf(2, end_date=None)],
          "course_sessions": [{"course_id": 1, "start_date": iso(2)}]}
    monkeypatch.setattr(database, "supabase", _SB(db))
    database.archive_undated_past_conferences()
    assert [r["archived"] for r in db["conferences"]] == [False, True]


def test_session_lookup_pages_past_1000_rows(monkeypatch):
    sessions = [{"course_id": 5000 + i, "start_date": iso(3)} for i in range(1500)]
    db = {"conferences": [_conf(5001)], "course_sessions": sessions}
    monkeypatch.setattr(database, "supabase", _SB(db))
    assert len(database._future_session_course_ids()) == 1500
    database.archive_expired_conferences()
    assert db["conferences"][0]["archived"] is False


# --------------------------------------------------------------------------
# centre-charge tiers dropped at the insert boundary
# --------------------------------------------------------------------------
class _TierSB:
    def __init__(self): self.rows = []
    def table(self, _n): return self
    def insert(self, rows): self.rows = rows; return self
    def execute(self): return SimpleNamespace(data=self.rows)


@pytest.fixture
def stub_centre_charge(monkeypatch):
    mod = types.ModuleType("centre_charge")
    mod.is_centre_charge_text = lambda t: "charges centres" in (t or "").lower()
    monkeypatch.setitem(sys.modules, "centre_charge", mod)


def _tier(label, price=31.57, **kw):
    t = {"tier_label": label, "price_gbp": price, "currency": "GBP",
         "evidence_url": "https://x/c", "evidence_identity": "own_page"}
    t.update(kw)
    return t


def test_centre_charge_tier_dropped_at_insert(monkeypatch, stub_centre_charge, caplog):
    sb = _TierSB()
    monkeypatch.setattr(database, "supabase", sb)
    with caplog.at_level("WARNING"):
        database.insert_pricing_tiers(12, [
            _tier("Course fees are set locally. RCUK charges centres"),
            _tier("Candidate fee", 250.0),
            _tier("Standard", 99.0, notes="RCUK charges centres per candidate"),
        ])
    assert [r["tier_label"] for r in sb.rows] == ["Candidate fee"]
    assert "conference 12" in caplog.text and "2 centre-charge" in caplog.text
    assert "RCUK charges" not in caplog.text          # never the full text


def test_all_centre_charge_tiers_means_no_write(monkeypatch, stub_centre_charge):
    sb = _TierSB()
    monkeypatch.setattr(database, "supabase", sb)
    database.insert_pricing_tiers(12, [_tier("RCUK charges centres")])
    assert sb.rows == []


def test_non_hub_empty_list_mirrors_but_hub_keeps_unless_confirmed(monkeypatch):
    # non-hub, listing changed: previous behaviour, empty list wipes stored sessions
    rec = _run(monkeypatch, _row(listing_hash="old"), _detail(sessions=[]), always=None)
    assert rec.deleted == [5]
    # hub: kept; confirmed: wiped
    assert _run(monkeypatch, _row(), _detail(sessions=[])).deleted == []
    assert _run(monkeypatch, _row(), _detail(sessions=[], _sessions_confirmed_empty=True)).deleted == [5]


def test_hub_row_without_sessions_unarchived_on_future_date_and_logged(monkeypatch):
    infos = []
    monkeypatch.setattr(scraper_mod.logger, "info", lambda m, *a, **k: infos.append(m))
    rec = _run(monkeypatch, _row(archived=True), _detail(start_date=iso(30), end_date=iso(31)))
    assert rec.updates[0][1]["archived"] is False
    assert any(f"un-archived 5: page now dates it {iso(31)}" in m for m in infos)


def test_hub_row_without_sessions_stays_archived_on_past_date(monkeypatch):
    rec = _run(monkeypatch, _row(archived=True), _detail(start_date=iso(-9), end_date=iso(-8)))
    assert "archived" not in rec.updates[0][1]


def test_non_hub_row_unaffected(monkeypatch):
    rec = _run(monkeypatch, _row(archived=True, listing_hash="old"),
               _detail(start_date=iso(-9), end_date=iso(-8)), always=None)
    assert rec.updates[0][1]["archived"] is False        # previous behaviour, untouched


def test_on_demand_hub_row_uses_start_date_deadline(monkeypatch):
    live = _run(monkeypatch, _row(archived=True, is_on_demand=True),
                _detail(is_on_demand=True, start_date=iso(10), end_date=iso(-5)))
    assert live.updates[0][1]["archived"] is False
    dead = _run(monkeypatch, _row(archived=True, is_on_demand=True),
                _detail(is_on_demand=True, start_date=iso(-1), end_date=iso(50)))
    assert "archived" not in dead.updates[0][1]


# ---- FV1: review fixes ----------------------------------------------------
def _shell_only(shell):
    import llm_agent
    a = llm_agent.AgentLoop.__new__(llm_agent.AgentLoop)
    a.source = {"base_url": "https://x"}
    return a._merge_shell_only(shell)


# H1a. old code: the shell-only merge was written as a full destructive diff (dates/city/format None,
# event_type 'conference', cpd_accredited False).
def test_failed_detail_on_hub_only_bumps_last_seen(monkeypatch):
    existing = _row(start_date=iso(10), end_date=iso(200), is_on_demand=False, specialty="Resus",
                    description="d" * 60, cpd_accredited=True)
    rec = _run(monkeypatch, existing, _shell_only)
    assert rec.updates == [] and rec.deleted == [] and rec.inserted == []
    assert rec.bumped == [5]


def test_failed_detail_on_non_hub_unchanged_behaviour(monkeypatch):
    rec = _run(monkeypatch, _row(listing_hash="old"), _shell_only, always=None)
    assert rec.updates and rec.bumped == []          # non-hubs keep their previous (full-write) behaviour


# H1b. old code: an empty unconfirmed list wrote start/end None etc. on the parent row.
def test_hub_keeping_stored_sessions_is_non_destructive_and_dates_from_them(monkeypatch):
    existing = _row(start_date=iso(-30), end_date=iso(-30), archived=True, cpd_accredited=True)
    rec = _run(monkeypatch, existing,
               _detail(sessions=[], start_date=None, end_date=None, city=None, event_format=None,
                       venue_name=None),
               stored=[_s(6, 7), _s(40)])
    ch = rec.updates[0][1]
    assert ch["start_date"] == iso(6) and ch["end_date"] == iso(40) and ch["archived"] is False
    for k in ("city", "venue_name", "event_format"):
        assert k not in ch                              # stored values survive
    assert rec.deleted == [] and rec.inserted == []


def test_hub_with_omitted_sessions_and_stored_ones_recomputes_dates(monkeypatch):
    d = _detail(start_date=None, end_date=None, city=None)
    def no_sessions(shell):
        x = d(shell); x.pop("sessions", None); return x
    rec = _run(monkeypatch, _row(), no_sessions, stored=[_s(9)])
    ch = rec.updates[0][1]
    assert ch["start_date"] == iso(9) and ch["end_date"] == iso(9) and "city" not in ch


# L1. old code: the tier of a dropped (past) session lost its _session_idx and became a course-level tier.
def test_tier_of_dropped_past_session_is_not_written(monkeypatch):
    tier = lambda idx, p: {"tier_label": "Course fee", "price_gbp": p, "currency": "GBP",
                           "is_early_bird": False, "early_bird_deadline": None, "_session_idx": idx,
                           "evidence_url": "https://x/als", "evidence_identity": "own_page"}
    sess = [dict(_s(-9), _idx=0), dict(_s(4), _idx=1)]
    rec = _run(monkeypatch, _row(), _detail(sessions=sess, pricing_tiers=[tier(0, 90), tier(1, 95)]))
    written = [t for batch in rec.tiers for t in batch]
    assert [t["price_gbp"] for t in written] == [95]
    assert written[0].get("session_id") == "u0"


# N1. old code: on the kept-stored-sessions path validator False defaults overwrote stored True flags.
def test_kept_stored_sessions_never_flip_true_flags_to_false(monkeypatch):
    existing = _row(archived=False, cpd_accredited=True, is_on_demand=True, is_flagship=True, is_sold_out=True)
    rec = _run(monkeypatch, existing,
               _detail(sessions=[], cpd_accredited=False, is_on_demand=False, is_flagship=False, is_sold_out=False),
               stored=[_s(6)])
    ch = rec.updates[0][1] if rec.updates else {}
    for k in ("cpd_accredited", "is_on_demand", "is_flagship", "is_sold_out"):
        assert k not in ch
