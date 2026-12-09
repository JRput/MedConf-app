"""Brief F wiring in scraper.py / llm_agent.py / discovery.py / main.py (ticket T4b).

1. Switch OFF: the scraper makes exactly the calls the pre-Brief-F scraper made (a frozen copy of scraper.py at
   main e532f03 lives in fixtures/brief_f/scraper_pre_brief_f.py.txt); same shells, same fakes, identical
   call logs and summaries - with DATA_CONTRACT_SOURCES unset and with it naming another source.
2. Switch ON: freshness re-reads, off-listing re-reads, detail hash, failed reads keep the row, contract
   context on every write, un-archive, AI budget, contract rejections, --recheck-all.
3. Shape (F6): a simulated layout change turns a contract-on run red; a contract-off run is only logged.
Mocked agent and database throughout; nothing reaches the network or the database.
"""
import copy
import importlib.machinery
import importlib.util
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

import data_contract
import database
import llm_agent
import scraper as new_mod
from extractors import discovery

TODAY = date.today()
HERE = Path(__file__).resolve().parent


def iso(n):
    return (TODAY + timedelta(days=n)).isoformat()


def stamp(n):
    return (datetime.utcnow() + timedelta(days=n)).isoformat()


def _load_old():
    path = HERE / "fixtures" / "brief_f" / "scraper_pre_brief_f.py.txt"
    loader = importlib.machinery.SourceFileLoader("scraper_pre_brief_f", str(path))
    spec = importlib.util.spec_from_loader("scraper_pre_brief_f", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


OLD = _load_old()


# ====================================================================== fakes
class Ext:
    def __init__(self, **attrs):
        for k, v in attrs.items():
            setattr(self, k, v)


class Browser:
    def __init__(self):
        self.challenged_count = 0


class FakeAgent:
    """Shells + per-url detail (dict, callable(shell, agent) or an exception instance)."""

    def __init__(self, shells, details, ext):
        self._shells, self._details = shells, details
        self.extractor = ext
        self.browser = Browser()
        self.detailed = []
        self.ai_budget = None

    def open_browser(self): pass
    def close_browser(self): pass
    def list_shells(self): return copy.deepcopy(self._shells)

    def extract_detail_for_shell(self, shell):
        self.detailed.append(shell["booking_url"])
        d = self._details[shell["booking_url"]]
        if isinstance(d, BaseException):
            raise d
        if callable(d):
            d = d(shell, self)
        return copy.deepcopy(d)


class FakeDesc:
    def __init__(self, calls):
        self.calls = calls

    def new_stats(self):
        return type("S", (), {"fast_skipped": 0})()

    def on_detail(self, cid, **kw):
        self.calls.append(("on_detail", cid, kw["cleaned"].get("conference_name"), kw["html"], kw["url"]))

    def report(self, stats, sid):
        pass

    @staticmethod
    def prices_from_tiers(tiers):
        return [t.get("price_gbp") for t in tiers or []]


def _ctx_view(ctx):
    if ctx is None:
        return None
    return {"writer": ctx.writer, "source_id": ctx.source_id,
            "corpus": [(e.url, e.identity, e.kind, e.text[:60]) for e in ctx.corpus],
            "field_policy": dict(ctx.field_policy), "authoritative": sorted(ctx.authoritative),
            "sessions": ctx.sessions, "facts": ctx.source_facts}


class World:
    """One fake database + the call log of one scrape."""

    def __init__(self, rows, stored_future=None, centres=None, insert_returns=77):
        self.rows = copy.deepcopy(rows)          # source_url -> stored row
        self.stored_future = stored_future or {}
        self.centres = centres or {}
        self.calls = []
        self.insert_returns = insert_returns

    def install(self, mod, monkeypatch, agent, contract_api=False):
        c = self.calls

        def rec(name, *a, **k):
            k = {kk: (_ctx_view(v) if kk == "ctx" else v) for kk, v in k.items()}
            c.append((name, copy.deepcopy(a), copy.deepcopy(k)))

        def lookup(u):
            rec("get_conference_by_source_url", u)
            r = self.rows.get(u)
            return copy.deepcopy(r) if r else None

        def ins(d, **k):
            rec("insert_conference", d, **k)
            return self.insert_returns

        def tiers_ins(i, t, **k):
            rec("insert_pricing_tiers", i, t, **k)

        def sess_ins(i, s, **k):
            rec("insert_course_sessions", i, s, **k)
            return [{"id": f"u{n}"} for n, _ in enumerate(s)]

        monkeypatch.setattr(mod, "AgentLoop", lambda src: agent)
        monkeypatch.setattr(mod, "get_conference_by_source_url", lookup)
        monkeypatch.setattr(mod, "insert_conference", ins)
        monkeypatch.setattr(mod, "update_conference", lambda i, ch, **k: rec("update_conference", i, ch, **k))
        monkeypatch.setattr(mod, "bump_last_seen", lambda i: rec("bump_last_seen", i))
        monkeypatch.setattr(mod, "delete_pricing_tiers", lambda i, **k: rec("delete_pricing_tiers", i, **k))
        monkeypatch.setattr(mod, "insert_pricing_tiers", tiers_ins)
        monkeypatch.setattr(mod, "delete_course_sessions", lambda i, **k: rec("delete_course_sessions", i, **k))
        monkeypatch.setattr(mod, "insert_course_sessions", sess_ins)
        if hasattr(mod, "replace_pricing_tiers"):        # the fix-wave-3 contract-on writes (the frozen old module has none)
            monkeypatch.setattr(mod, "replace_pricing_tiers",
                                lambda i, t, **k: rec("replace_pricing_tiers", i, t, **k) or {})

            def sess_replace(i, s, **k):
                rec("replace_course_sessions", i, s, **k)
                return [{"id": f"u{n}"} for n, _ in enumerate(s)], []
            monkeypatch.setattr(mod, "replace_course_sessions", sess_replace)
        monkeypatch.setattr(mod, "session_places", lambda s: [{"city": x.get("city"), "region": None} for x in s])
        monkeypatch.setattr(mod, "get_course_centres", lambda i: self.centres.get(i, []))
        monkeypatch.setattr(mod, "replace_course_centres", lambda i, cs: rec("replace_course_centres", i, cs) or len(cs))
        monkeypatch.setattr(mod, "_stored_future_sessions", lambda i: copy.deepcopy(self.stored_future.get(i, [])))
        monkeypatch.setattr(mod.http_fetch, "reset_blocks", lambda: None)
        monkeypatch.setattr(mod, "description_scrape", FakeDesc(c))
        if contract_api:
            def mark(i, outcome, dh=None, seen=True, **kw):
                rec("mark_detail_read", i, outcome, dh, seen=seen, **kw)
            monkeypatch.setattr(database, "mark_detail_read", mark, raising=False)
            monkeypatch.setattr(database, "unarchive_conference",
                                lambda i, reason, ctx: rec("unarchive_conference", i, reason, ctx=ctx) or True,
                                raising=False)
            monkeypatch.setattr(database, "source_facts", lambda sid: {"abstract_deadline_counts": {}},
                                raising=False)

    def names(self):
        return [c[0] for c in self.calls]

    def of(self, name):
        return [c for c in self.calls if c[0] == name]


_CLOCK_KEYS = ("last_seen_at", "last_detail_at")


def _no_clock(x):
    """The calls with run-time timestamps (utcnow at write time) replaced by a marker."""
    if isinstance(x, dict):
        return {k: ("<now>" if k in _CLOCK_KEYS and isinstance(v, str) else _no_clock(v)) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return type(x)(_no_clock(v) for v in x)
    return x


def _summary_view(s):
    return {k: v for k, v in s.items() if k not in ("run_started_at", "run_ended_at")}


# ====================================================================== 1. switch OFF == pre-Brief-F
EV = {"evidence_url": "https://s/x", "evidence_identity": "own_page"}


# fix wave 3 (C1): the own page must be a real read of THIS event (body >= evidence.MIN_PAGE_TEXT_CHARS that names the
# event) or the read is degraded and nothing is written
_ABOUT = ("<p>About this event: a two-day meeting for clinicians and researchers with plenary lectures, case-based "
          "workshops, poster sessions and networking, organised by the society's education committee for members, "
          "trainees and allied health professionals from across the region.</p>")


def _detail(url, **over):
    name = over.get("conference_name", f"Event {url[-1]}")
    over.setdefault("_page_html", f"<html><body><h1>{name or 'Event'}</h1><p>BTOG {name}</p><p>Venue: Hall, Leeds</p>"
                                  f"<p>{url}</p>{_ABOUT}</body></html>")
    d = {"conference_name": over.pop("conference_name", f"Event {url[-1]}"), "event_type": "conference",
         "start_date": iso(40), "end_date": iso(41), "description": "d" * 80, "specialty": "Oncology",
         "venue_name": "Hall", "city": "Leeds", "event_format": "in_person", "organiser_url": url,
         "booking_url": url, "source_url": url, "pricing_tiers": [],
         "_page_html": f"<html><body><h1>Event</h1><p>Venue: Hall, Leeds</p><p>{url}</p></body></html>",
         "_page_url": url, "_evidence": [], "_evidence_aware": False}
    d.update(over)
    return d


def _scenario_listing():
    """Mixed listing: new, unchanged, changed, self-heal, tier-less hook, error page, failed detail, invalid,
    a course with sessions and per-session tiers."""
    shells = [{"title": f"S{i}", "booking_url": f"https://s/{i}", "start_date": iso(40)} for i in range(1, 10)]
    h = {s["booking_url"]: OLD._compute_listing_hash(s) for s in shells}
    base = {"event_format": "in_person", "venue_name": "Hall", "city": "Leeds", "archived": False,
            "pricing_tiers": [{"id": 1}], "last_detail_at": stamp(-2), "start_date": iso(40), "end_date": iso(41)}
    rows = {
        "https://s/2": dict(base, id=2, source_url="https://s/2", listing_hash=h["https://s/2"]),      # unchanged
        "https://s/3": dict(base, id=3, source_url="https://s/3", listing_hash="old"),                # changed
        "https://s/4": dict(base, id=4, source_url="https://s/4", listing_hash=h["https://s/4"],
                            venue_name=None),                                                         # self-heal
        "https://s/5": dict(base, id=5, source_url="https://s/5", listing_hash=h["https://s/5"],
                            pricing_tiers=[], last_detail_at=stamp(-30)),                             # hook
        "https://s/7": dict(base, id=7, source_url="https://s/7", listing_hash="old"),                # failed
        "https://s/9": dict(base, id=9, source_url="https://s/9", listing_hash="old", event_type="course"),
    }
    details = {
        "https://s/1": _detail("https://s/1", pricing_tiers=[dict(EV, tier_label="Delegate", price_gbp=100,
                                                                   currency="GBP")]),
        "https://s/2": _detail("https://s/2"),
        "https://s/3": _detail("https://s/3", venue_name=None, city=None),
        "https://s/4": _detail("https://s/4"),
        "https://s/5": _detail("https://s/5", venue_name=None),
        "https://s/6": {"_detail_failed": True, "_detail_error_page": True, "conference_name": "S6",
                        "booking_url": "https://s/6", "pricing_tiers": []},
        "https://s/7": {"_detail_failed": True, "conference_name": "S7", "booking_url": "https://s/7",
                        "source_url": "https://s/7", "start_date": iso(40), "end_date": iso(40),
                        "pricing_tiers": [], "_evidence": ["conference_name"], "_evidence_aware": False},
        "https://s/8": _detail("https://s/8", conference_name=""),
        "https://s/9": _detail("https://s/9", event_type="course",
                               sessions=[{"start_date": iso(-5), "end_date": iso(-5), "_idx": 0},
                                         {"start_date": iso(10), "end_date": iso(10), "_idx": 1, "city": "York"},
                                         {"start_date": iso(20), "end_date": iso(20), "_idx": 2, "city": "York"}],
                               pricing_tiers=[dict(EV, tier_label="Course", price_gbp=50, currency="GBP",
                                                   _session_idx=1),
                                              dict(EV, tier_label="Old", price_gbp=40, currency="GBP",
                                                   _session_idx=0)]),
    }
    return shells, rows, details, {}


def _scenario_hub():
    shells = [{"title": f"C{i}", "booking_url": f"https://h/{i}"} for i in range(1, 5)]
    h = {s["booking_url"]: OLD._compute_listing_hash(s) for s in shells}
    base = {"event_format": "in_person", "venue_name": "V", "city": "Leeds", "archived": False, "event_type": "course",
            "pricing_tiers": [{"id": 1}], "start_date": iso(-30), "end_date": iso(-30)}
    rows = {
        "https://h/1": dict(base, id=11, source_url="https://h/1", listing_hash=h["https://h/1"]),
        "https://h/2": dict(base, id=12, source_url="https://h/2", listing_hash=h["https://h/2"], archived=True),
        "https://h/3": dict(base, id=13, source_url="https://h/3", listing_hash=h["https://h/3"]),
        "https://h/4": dict(base, id=14, source_url="https://h/4", listing_hash=h["https://h/4"], archived=True),
    }
    details = {
        "https://h/1": _detail("https://h/1", event_type="course",
                               sessions=[{"start_date": iso(3), "end_date": iso(3), "city": "Leeds"}]),
        "https://h/2": _detail("https://h/2", event_type="course", sessions=[]),
        "https://h/3": {"_detail_failed": True, "conference_name": "C3", "booking_url": "https://h/3",
                        "pricing_tiers": []},
        "https://h/4": _detail("https://h/4", event_type="course", start_date=iso(30), end_date=iso(30)),
    }
    stored_future = {12: [{"start_date": iso(9), "end_date": iso(9), "city": "York", "region": None}]}
    return shells, rows, details, stored_future


def _run(mod, monkeypatch, scenario, ext_attrs, source_id=29, contract_api=False, **kw):
    shells, rows, details, stored_future = scenario()
    world = World(rows, stored_future=stored_future)
    agent = FakeAgent(shells, details, Ext(**ext_attrs))
    world.install(mod, monkeypatch, agent, contract_api=contract_api)
    summary = mod.scrape_source({"id": source_id, "source_name": "T", "base_url": "https://s"}, **kw)
    return world, agent, summary


@pytest.mark.parametrize("env", [None, "", "999"])
@pytest.mark.parametrize("scenario,ext_attrs", [
    (_scenario_listing, {}),
    (_scenario_listing, {"REFRESH_DETAIL_WHEN_NO_PRICING_DAYS": None}),
    (_scenario_listing, {"_evidence_marker": True}),
    (_scenario_hub, {"ALWAYS_REDETAIL": True}),
])
def test_switch_off_makes_exactly_the_pre_brief_f_calls(monkeypatch, env, scenario, ext_attrs):
    if env is None:
        monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    else:
        monkeypatch.setenv("DATA_CONTRACT_SOURCES", env)
    assert not data_contract.contract_on(29)
    w_old, a_old, s_old = _run(OLD, monkeypatch, scenario, ext_attrs)
    w_new, a_new, s_new = _run(new_mod, monkeypatch, scenario, ext_attrs)
    assert len(w_old.calls) > 10
    assert _no_clock(w_new.calls) == _no_clock(w_old.calls)
    assert a_new.detailed == a_old.detailed
    assert _summary_view(s_new) == _summary_view(s_old)
    assert "mark_detail_read" not in w_new.names()
    for c in w_new.calls:                                 # no contract context ever reaches a write
        assert c[0] == "on_detail" or "ctx" not in c[2]


def test_switch_off_never_reads_the_freshness_inputs(monkeypatch):
    monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)

    def boom(*a, **k):
        raise AssertionError("freshness input read with the contract off")
    monkeypatch.setattr(new_mod, "_source_rows", boom)
    monkeypatch.setattr(new_mod, "_mismatch_ids", boom)
    _run(new_mod, monkeypatch, _scenario_listing, {})


# ====================================================================== 2. switch ON
@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "14")
    monkeypatch.delenv("FRESHNESS_MAX_SECONDS", raising=False)
    monkeypatch.delenv("AI_CALLS_PER_SOURCE", raising=False)
    monkeypatch.delenv("FRESHNESS_MAX_ROWS", raising=False)
    monkeypatch.setattr(new_mod, "_mismatch_ids", lambda sid: set())
    new_mod.SHAPES.clear()
    return monkeypatch


def _live(rows, **extra):
    """_source_rows stand-in: the stored rows (deep copies) + per-id extras."""
    def f(sid, archived=False, updated_since=None):
        out = [copy.deepcopy(r) for r in rows.values() if bool(r.get("archived")) == archived]
        for r in out:
            r.update(extra.get(r["id"], {}))
        return out
    return f


def _one(monkeypatch, *, row, detail, shells=None, live_extra=None, ext=None, **kw):
    url = row["source_url"]
    shells = shells if shells is not None else [{"title": "BTOG", "booking_url": url}]
    world = World({url: row})
    agent = FakeAgent(shells, {url: detail}, Ext(**(ext or {})))
    world.install(new_mod, monkeypatch, agent, contract_api=True)
    monkeypatch.setattr(new_mod, "_source_rows", _live({url: row}, **(live_extra or {})))
    summary = new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"}, **kw)
    return world, agent, summary


def _stored(url="https://btog.org/a", **kw):
    shell = {"title": "BTOG", "booking_url": url}
    r = {"id": 1628, "source_url": url, "conference_name": "BTOG", "event_format": "in_person",
         "venue_name": "EICC", "city": "Edinburgh", "archived": False, "pricing_tiers": [{"id": 1}],
         "start_date": iso(80), "end_date": iso(81), "listing_hash": new_mod._compute_listing_hash(shell),
         "last_detail_at": stamp(-1)}
    r.update(kw)
    return r


def test_due_row_is_re_read_although_the_listing_hash_matches(on):
    w, agent, s = _one(on, row=_stored(last_detail_at=stamp(-9)), detail=_detail("https://btog.org/a"))
    assert agent.detailed == ["https://btog.org/a"]
    assert w.of("update_conference") and w.of("mark_detail_read")[-1][1][:2] == (1628, "ok")
    assert s["status"] == "success"


def test_budget_zero_gives_the_fast_path(on):
    on.setenv("FRESHNESS_MAX_ROWS", "0")
    w, agent, s = _one(on, row=_stored(last_detail_at=stamp(-9)), detail=_detail("https://btog.org/a"))
    assert agent.detailed == []
    assert w.names().count("bump_last_seen") == 1
    assert "update_conference" not in w.names()


def test_unchanged_detail_hash_only_marks_the_read(on):
    url = "https://btog.org/a"
    det = _detail(url)
    # compute the hash the scraper will compute: run once, take the stored hash from mark_detail_read
    w1, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9)), detail=det)
    dh = w1.of("mark_detail_read")[-1][1][2]
    assert dh and len(dh) == 64
    w2, _, s2 = _one(on, row=_stored(last_detail_at=stamp(-9), detail_hash=dh), detail=det)
    assert "update_conference" not in w2.names()
    assert "insert_pricing_tiers" not in w2.names() and "delete_pricing_tiers" not in w2.names()
    assert "replace_pricing_tiers" not in w2.names()
    assert w2.of("mark_detail_read") == [("mark_detail_read", (1628, "ok", dh), {"seen": True})]
    assert s2["status"] == "success"


def test_detail_hash_folds_the_contract_version_and_ignores_volatile_keys(monkeypatch):
    p = {"conference_name": "X", "pricing_tiers": [{"tier_label": "A", "price_gbp": 1}], "sessions": None}
    h = new_mod.detail_hash(p)
    assert new_mod.detail_hash(dict(p, last_seen_at="now", listing_hash="z", description="llm text",
                                    _page_html="<p>")) == h
    assert new_mod.detail_hash(dict(p, pricing_tiers=[{"tier_label": "A", "price_gbp": 2}])) != h
    monkeypatch.setattr(data_contract, "CONTRACT_VERSION", "9999-01-01.1")
    assert new_mod.detail_hash(p) != h


def test_failed_read_keeps_the_stored_row(on):
    det = {"_detail_failed": True, "conference_name": "BTOG", "booking_url": "https://btog.org/a",
           "source_url": "https://btog.org/a", "pricing_tiers": []}
    w, _, s = _one(on, row=_stored(last_detail_at=stamp(-9)), detail=det)
    assert "update_conference" not in w.names() and "delete_pricing_tiers" not in w.names()
    assert w.of("mark_detail_read") == [("mark_detail_read", (1628, "failed", None), {"seen": False})]
    assert w.names().count("bump_last_seen") == 1      # still on the listing: seen


def test_challenged_read_is_blocked(on):
    def det(shell, agent):
        agent.browser.challenged_count += 1
        return {"_detail_failed": True, "conference_name": "BTOG", "booking_url": shell["booking_url"],
                "pricing_tiers": []}
    w, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9)), detail=det)
    assert w.of("mark_detail_read")[0][1][1] == "blocked"


def test_error_page_is_recorded_not_written(on):
    det = {"_detail_failed": True, "_detail_error_page": True, "conference_name": "BTOG",
           "booking_url": "https://btog.org/a", "pricing_tiers": []}
    w, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9)), detail=det)
    assert w.of("mark_detail_read") == [("mark_detail_read", (1628, "error_page", None), {"seen": False})]
    assert "update_conference" not in w.names() and "bump_last_seen" not in w.names()


def test_listing_changed_read_never_nulls_a_stored_venue(on):
    """ACEP venue loss (investigations item 1): a None from a read is not written over a stored value."""
    w, _, _ = _one(on, row=_stored(listing_hash="old"), detail=_detail("https://btog.org/a", venue_name=None,
                                                                         city=None, cpd_points=None))
    (_, (cid, changes), kw), = w.of("update_conference")
    assert "venue_name" not in changes and "city" not in changes


def test_every_write_carries_the_contract_context(on):
    url = "https://btog.org/a"
    det = _detail(url, pricing_tiers=[dict(EV, tier_label="Full rate", price_gbp=600, currency="GBP")],
                  _discovery_texts=[{"url": url + "/registration", "identity": "strong", "kind": "subpage",
                                     "text": "Registration rates\nFull rate 600"}],
                  _evidence_texts=[(url + "/api", "own_page", "structured", "venue: EICC")])
    w, _, _ = _one(on, row=_stored(listing_hash="old"), detail=det,
                   ext={"FIELD_POLICY": {"pricing": "allowed"}})
    assert "delete_pricing_tiers" not in w.names() and "insert_pricing_tiers" not in w.names()   # fix wave 3: one judged write
    for name in ("update_conference", "replace_pricing_tiers"):
        (_, a, kw), = w.of(name)
        ctx = kw["ctx"]
        assert ctx["writer"] == "scraper" and ctx["source_id"] == 14
        kinds = [(u, i, k) for u, i, k, _ in ctx["corpus"]]
        assert kinds == [(url, "own_page", "page"), (url + "/registration", "strong", "subpage"),
                         (url + "/api", "own_page", "structured")]
        assert ctx["field_policy"] == {"pricing": "allowed"}
        assert ctx["facts"] == {"abstract_deadline_counts": {}}
    (_, a, kw), = w.of("update_conference")
    assert kw["existing"]["id"] == 1628 and "pricing_tiers" not in kw["existing"]
    assert "last_detail_at" not in a[1]               # stamped by mark_detail_read, not the row write
    (_, a, kw), = w.of("replace_pricing_tiers")
    assert kw["conf"]["id"] == 1628 and kw["conf"]["venue_name"] == "Hall" and kw["carried"] == []


def test_new_row_rejected_by_the_contract_is_counted(on):
    url = "https://btog.org/new"
    world = World({}, insert_returns=None)
    agent = FakeAgent([{"title": "N", "booking_url": url}], {url: _detail(url)}, Ext())
    world.install(new_mod, on, agent, contract_api=True)
    on.setattr(new_mod, "_source_rows", _live({}))
    s = new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})
    assert world.names().count("insert_conference") == 1
    assert "insert_pricing_tiers" not in world.names() and "mark_detail_read" not in world.names()
    assert s["conferences_inserted"] == 0


def test_off_listing_due_row_is_read_from_its_stored_url(on):
    gone = _stored(url="https://btog.org/gone", last_detail_at=stamp(-9))
    listed = _stored(url="https://btog.org/a", last_detail_at=stamp(-1))
    listed["id"] = 1700
    world = World({gone["source_url"]: gone, listed["source_url"]: listed})
    agent = FakeAgent([{"title": "BTOG", "booking_url": "https://btog.org/a"}],
                      {"https://btog.org/a": _detail("https://btog.org/a"),
                       "https://btog.org/gone": _detail("https://btog.org/gone")}, Ext())
    world.install(new_mod, on, agent, contract_api=True)
    on.setattr(new_mod, "_source_rows", _live({gone["source_url"]: gone, listed["source_url"]: listed}))
    on.setenv("FRESHNESS_MAX_ROWS", "1")
    new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})
    assert agent.detailed == ["https://btog.org/gone"]          # only the overdue row, from its stored URL
    (_, (cid, changes), kw), = world.of("update_conference")
    assert cid == 1628 and changes.get("source_url", gone["source_url"]) == gone["source_url"]
    assert "listing_hash" not in changes                         # never stamped from a minimal shell
    assert world.of("mark_detail_read")[-1] == ("mark_detail_read", (1628, "ok", world.of("mark_detail_read")[-1][1][2]),
                                                {"seen": True})


def test_off_listing_read_that_fails_is_not_seen(on):
    gone = _stored(url="https://btog.org/gone", last_detail_at=stamp(-9))
    world = World({gone["source_url"]: gone})
    agent = FakeAgent([{"title": "X", "booking_url": "https://btog.org/other"}],
                      {"https://btog.org/other": _detail("https://btog.org/other"),
                       "https://btog.org/gone": {"_detail_failed": True, "_detail_error_page": True,
                                                 "conference_name": "g", "pricing_tiers": []}}, Ext())
    world.install(new_mod, on, agent, contract_api=True)
    on.setattr(new_mod, "_source_rows", _live({gone["source_url"]: gone}))
    new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})
    assert ("mark_detail_read", (1628, "error_page", None), {"seen": False}) in world.calls
    assert ("bump_last_seen", (1628,), {}) not in world.calls


def test_unreadable_and_capped_off_listing_rows(on):
    rows = {f"https://btog.org/{i}": dict(_stored(url=f"https://btog.org/{i}", last_detail_at=stamp(-9)), id=i)
            for i in range(1, 5)}
    rows["https://btog.org#synth"] = dict(_stored(url="https://btog.org#synth", last_detail_at=stamp(-9)), id=99)
    world = World(rows)
    details = {u: _detail(u) for u in rows}
    agent = FakeAgent([{"title": "X", "booking_url": "https://btog.org/new"}],
                      dict(details, **{"https://btog.org/new": _detail("https://btog.org/new")}), Ext())
    world.install(new_mod, on, agent, contract_api=True)
    on.setattr(new_mod, "_source_rows", _live(rows))
    on.setenv("FRESHNESS_OFFLIST_MAX", "2")
    on.setenv("FRESHNESS_MAX_ROWS", "10")                         # all five overdue rows planned
    new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})
    assert agent.detailed[0] == "https://btog.org/new"           # new events first (queue order)
    assert len(agent.detailed) == 3 and "https://btog.org#synth" not in agent.detailed
    st = new_mod.SHAPES[14].stats
    assert st["freshness_unreadable"] == 1 and st["freshness_offlist_capped"] == 2


def test_wall_clock_defers_freshness_reads_but_not_listing_reads(on):
    on.setenv("FRESHNESS_MAX_SECONDS", "0")
    w, agent, s = _one(on, row=_stored(last_detail_at=stamp(-9)), detail=_detail("https://btog.org/a"))
    assert agent.detailed == [] and w.names().count("bump_last_seen") == 1
    assert new_mod.SHAPES[14].stats["freshness_deferred_wall"] == 1
    assert new_mod.SHAPES[14].stats["freshness_deferred"] == 1
    w, agent, s = _one(on, row=_stored(listing_hash="old"), detail=_detail("https://btog.org/a"))
    assert agent.detailed == ["https://btog.org/a"]             # a changed listing is never deferred


def test_archived_row_with_future_sessions_is_un_archived(on):
    url = "https://btog.org/a"
    row = _stored(archived=True, listing_hash="old", start_date=iso(-40), end_date=iso(-40))
    det = _detail(url, event_type="course", sessions=[{"start_date": iso(12), "end_date": iso(12), "city": "Leeds"}])
    w, _, _ = _one(on, row=row, detail=det)
    (_, (cid, changes), kw), = w.of("update_conference")
    assert "archived" not in changes
    (_, (uid, reason), ukw), = w.of("unarchive_conference")
    assert uid == 1628 and "future sessions" in reason and ukw["ctx"]["writer"] == "scraper"


def test_archived_row_without_future_dates_is_not_written(on):
    row = _stored(archived=True, listing_hash="old", start_date=iso(-40), end_date=iso(-40))
    w, _, _ = _one(on, row=row, detail=_detail("https://btog.org/a", start_date=iso(-40), end_date=iso(-40)))
    assert "unarchive_conference" not in w.names()
    # only the listing-hash bookkeeping lands (else the changed card re-triggers the read every night)
    assert [c[1][1] for c in w.of("update_conference")] == [{"listing_hash": new_mod._compute_listing_hash(
        {"title": "BTOG", "booking_url": "https://btog.org/a"})}]
    assert w.of("mark_detail_read")[0][1][:2] == (1628, "ok")


def test_unchanged_detail_with_a_changed_listing_card_stores_only_the_listing_hash(on):
    det = _detail("https://btog.org/a")
    w1, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9)), detail=det)
    dh = w1.of("mark_detail_read")[-1][1][2]
    w2, _, _ = _one(on, row=_stored(listing_hash="old", detail_hash=dh), detail=det)
    (_, (cid, changes), kw), = w2.of("update_conference")
    assert list(changes) == ["listing_hash"] and kw["ctx"]["writer"] == "scraper"
    assert w2.of("mark_detail_read") == [("mark_detail_read", (1628, "ok", dh), {"seen": True})]


def test_ai_budget_spent_keeps_stored_soft_fields(on):
    on.setenv("AI_CALLS_PER_SOURCE", "1")
    rows = {f"https://btog.org/{i}": dict(_stored(url=f"https://btog.org/{i}", listing_hash="old",
                                                  start_date=iso(5 if i == 2 else 90)), id=i)
            for i in (1, 2)}

    def det(shell, agent):
        ok = agent.ai_budget.request()                  # the extractor's one LLM call
        return _detail(shell["booking_url"], description=("llm " * 30) if ok else None,
                       specialty="Oncology" if ok else "General Practice")
    world = World(rows)
    agent = FakeAgent([{"title": "B", "booking_url": u} for u in rows], {u: det for u in rows}, Ext())
    world.install(new_mod, on, agent, contract_api=True)
    on.setattr(new_mod, "_source_rows", _live(rows))
    new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})
    assert agent.detailed == ["https://btog.org/2", "https://btog.org/1"]   # near-term row first
    ups = {c[1][0]: c[1][1] for c in world.of("update_conference")}
    assert ups[2]["specialty"] == "Oncology"
    assert "specialty" not in ups[1] and "description" not in ups[1]      # deferred: stored soft fields kept
    marks = {c[1][0]: c[1][2] for c in world.of("mark_detail_read")}
    assert marks[2] and marks[1] is None                                    # no hash stored for a deferred read
    fresh = {c[1][0]: c[2].get("fresh", True) for c in world.of("mark_detail_read")}
    assert fresh == {2: True, 1: False}             # LOW e: the deferred read keeps its old last_detail_at -> first next night
    st = new_mod.SHAPES[14].stats
    assert (st["ai_due"], st["ai_done"], st["ai_deferred"]) == (2, 1, 1)


def test_layout_unknown_is_counted_and_the_row_kept(on):
    from shape import LayoutUnknown
    w, _, s = _one(on, row=_stored(listing_hash="old"), detail=LayoutUnknown("fee table header 'Band | Fee'"))
    assert "update_conference" not in w.names()
    assert w.of("mark_detail_read")[0][1][1] == "failed"
    rec = new_mod.SHAPES[14]
    assert rec.details_failed == 1 and rec.stats["layout_unknown"] == 1


def test_recheck_all_reads_every_live_and_recent_archived_row(on):
    live = _stored(last_detail_at=stamp(0))                       # read today: normally not due
    arch = dict(_stored(url="https://btog.org/old", archived=True, start_date=iso(-20), end_date=iso(-20)), id=5)
    rows = {live["source_url"]: live, arch["source_url"]: arch}
    world = World(rows)
    agent = FakeAgent([{"title": "BTOG", "booking_url": live["source_url"]}],
                      {live["source_url"]: _detail(live["source_url"]),
                       arch["source_url"]: _detail(arch["source_url"], start_date=iso(300), end_date=iso(301))},
                      Ext())
    world.install(new_mod, on, agent, contract_api=True)
    on.setattr(new_mod, "_source_rows", _live(rows))
    s = new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"}, recheck_all=True)
    assert sorted(agent.detailed) == sorted([live["source_url"], arch["source_url"]])
    assert [c[1][0] for c in world.of("unarchive_conference")] == [5]
    assert new_mod.SHAPES[14].stats["ai_limit"] == new_mod.AI_CALLS_RECHECK_DEFAULT


def test_recheck_all_is_refused_when_the_contract_is_off(monkeypatch):
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "15")
    s = new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "x"}, recheck_all=True)
    assert s["status"] == "failed" and "refused" in s["error_details"]
    import main
    assert main.recheck_refusal([14, 15]) == [14]


def test_main_refuses_recheck_all_without_the_contract(monkeypatch):
    import main
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "")
    monkeypatch.setattr(main, "validate_config", lambda: None)
    monkeypatch.setattr(main, "run_single_source", lambda *a, **k: pytest.fail("must not run"))
    monkeypatch.setattr("sys.argv", ["main.py", "--run-now", "--source", "14", "--recheck-all"])
    assert main.main() == 1


def test_contract_changes_rule():
    ex = {"venue_name": "EICC", "city": "Edinburgh", "event_format": "in_person", "location_count": 3}
    cl = {"venue_name": None, "city": "Glasgow", "event_format": "online", "location_count": None}
    assert new_mod._contract_changes(ex, cl) == {"city": "Glasgow", "event_format": "online"}
    assert new_mod._contract_changes(ex, cl, allow_null={"location_count"})["location_count"] is None


# ====================================================================== 3. shape (F6)
HIST = [{"shells": 10, "sessions_parsed": 0, "header_signatures": ["date | fee"], "stats": {}}] * 4


def _shape_run(monkeypatch, env, sig=None):
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", env)
    monkeypatch.setattr(new_mod, "_mismatch_ids", lambda sid: set())
    new_mod.SHAPES.clear()
    url = "https://btog.org/n"
    det = _detail(url)
    if sig:
        det["_header_signatures"] = [sig]
    world = World({})
    agent = FakeAgent([{"title": "N", "booking_url": url}], {url: det}, Ext())
    world.install(new_mod, monkeypatch, agent, contract_api=True)
    monkeypatch.setattr(new_mod, "_source_rows", _live({}))
    return new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})


def test_layout_change_turns_a_contract_run_red(monkeypatch, caplog):
    s = _shape_run(monkeypatch, "14")
    assert s["status"] == "success"
    s = new_mod.finish_shape(s, history=HIST, run_id="t")
    assert s["status"] == "failed" and s["error_details"].startswith("shape alarm: shells_drop:1/10")
    assert 14 not in new_mod.SHAPES                                   # stored once per source per run


def test_new_table_header_turns_a_contract_run_red(monkeypatch):
    s = new_mod.finish_shape(_shape_run(monkeypatch, "14", sig="Band | Member | Non-member"),
                             history=[dict(h, shells=1) for h in HIST], run_id="t")
    assert s["status"] == "failed" and "new_header_signature:band | member | non member" in s["error_details"]


def test_layout_change_on_a_contract_off_source_is_only_logged(monkeypatch, caplog):
    s = _shape_run(monkeypatch, "")
    import logging
    with caplog.at_level(logging.ERROR):
        s = new_mod.finish_shape(s, history=HIST, run_id="t")
    assert s["status"] == "success"
    assert any("SHAPE ALARM" in r.getMessage() for r in caplog.records)


def test_main_group_goes_red_on_a_shape_alarm(monkeypatch):
    import main
    s = _shape_run(monkeypatch, "14")
    monkeypatch.setattr(main, "get_active_sources", lambda: [{"id": 14, "source_name": "BTOG"}])
    monkeypatch.setattr(main, "scrape_source", lambda src: dict(s))
    monkeypatch.setattr(main, "finish_shape", lambda summ: new_mod.finish_shape(summ, history=HIST, run_id="t"))
    logged = []
    monkeypatch.setattr(main, "log_scrape_run", lambda summ: logged.append(summ))
    for fn in ("update_source_last_full_walk", "archive_expired_conferences", "archive_undated_past_conferences",
               "archive_stale_conferences", "close_passed_abstract_deadlines"):
        monkeypatch.setattr(main, fn, lambda *a, **k: 0)
    assert main.run_source_group([14]) == 1
    assert logged[0]["status"] == "failed" and "shape alarm" in logged[0]["error_details"]


def test_blocked_or_verified_empty_runs_are_never_turned_red(monkeypatch):
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "14")
    for status, details in (("blocked", "blocked by anti-bot"), ("success", "listing verified empty: x")):
        rec = new_mod.ShapeRecorder(14)
        new_mod.SHAPES[14] = rec
        s = new_mod.finish_shape({"source_id": 14, "status": status, "error_details": details},
                                 history=HIST, run_id="t")
        assert s["status"] == status


# ====================================================================== llm_agent / discovery hooks
def _bare_agent(contract):
    a = llm_agent.AgentLoop.__new__(llm_agent.AgentLoop)
    a.source = {"id": 14, "base_url": "https://btog.org"}
    a.contract = contract
    a.ai_budget = None
    return a


def test_merge_forwards_contract_keys_only_when_on():
    shell = {"title": "T", "booking_url": "https://x/e"}
    detail = {"organiser_name": "BSGE", "_evidence_texts": [("u", "own_page", "structured", "t")],
              "_header_signatures": ["a | b"]}
    off = _bare_agent(False)._merge_shell_and_detail(shell, detail)
    on_ = _bare_agent(True)._merge_shell_and_detail(shell, detail)
    assert "_evidence_texts" not in off
    assert off["organiser_name"] == on_["organiser_name"] == "BSGE"      # a plain column: forwarded with the switch off too (fix wave 1)
    assert on_["_evidence_texts"]
    assert off["_header_signatures"] == ["a | b"]                    # measurement key, popped by scraper.py
    base = _bare_agent(False)._merge_shell_and_detail(shell, {})
    assert set(off) - set(base) == {"_header_signatures", "organiser_name"}


def test_llm_call_refused_when_the_ai_budget_is_spent(monkeypatch):
    calls = []

    class R:
        choices = [type("C", (), {"message": type("M", (), {"content": "ok"})()})()]
    monkeypatch.setattr(llm_agent, "chat_completion", lambda *a, **k: calls.append(1) or R())
    a = _bare_agent(True)
    a.client = None
    assert a._llm_call("p") == "ok"                      # no budget: today's behaviour
    a.ai_budget = llm_agent.AIBudget(1)
    a.ai_budget.start_row()
    assert a._llm_call("p") == "ok"
    assert a._llm_call("p") is None and len(calls) == 2  # refused without calling the model
    assert a.ai_budget.end_row() is True
    assert a.ai_budget.stats()["ai_deferred"] == 1


def test_specialty_v2_on_main_content_unless_authoritative(monkeypatch):
    """Fix wave 1: v2 runs here only for an extractor class with SPECIALTY_V2 = True that returned no specialty."""
    html = ("<html><body><nav><a>Cardiology</a><a>Dermatology</a></nav><main><h1>Annual meeting</h1>"
            "<p>The programme covers lung cancer screening and thoracic oncology for every delegate.</p>"
            "</main></body></html>")
    a = _bare_agent(True)
    a.extractor = type("Opted", (), {"SPECIALTY_V2": True})()
    merged = {"conference_name": "Annual meeting 2027", "specialty": None}
    a._contract_soft_fields(merged, {}, html)
    from extractors.specialty_classifier import classify_specialty
    expected = classify_specialty("Annual meeting 2027", llm_agent._main_content_text(html), v2=True)
    assert merged["specialty"] == expected
    assert "cardiology" not in llm_agent._main_content_text(html).lower()   # menus never reach the classifier
    merged = {"conference_name": "Annual meeting 2027", "specialty": "Resuscitation"}      # extractor decided
    a._contract_soft_fields(merged, {}, html)
    assert merged["specialty"] == "Resuscitation"
    merged = {"conference_name": "Annual meeting 2027", "specialty": None, "_specialty_authoritative": True}
    a._contract_soft_fields(merged, {}, html)
    assert merged["specialty"] is None


def test_organiser_hook_only_when_the_extractor_did_not_name_one(monkeypatch):
    monkeypatch.setattr(llm_agent, "_find_organiser", lambda html, row: "Hospital Procedures Consultants")
    a = _bare_agent(True)
    m = {"conference_name": "X", "organiser_name": "ACEP"}
    a._contract_soft_fields(m, {}, "<p>x</p>")
    assert m["organiser_name"] == "ACEP"
    m = {"conference_name": "X"}
    a._contract_soft_fields(m, {}, "<p>x</p>")
    assert m["organiser_name"] == "Hospital Procedures Consultants"


BTOG_LINES = """Registration Rates
Full rate for Drs with CCT £600
Concessionary rate for All Nurses and Medical Students £330
Conference Dinner (all) £85
Registration Cancellation Policy
Refunds minus a £25 administration charge
Hotels
Leonardo Haymarket, 6 minute walk from the conference venue £120"""


def test_discovery_fee_sweep_switch(monkeypatch):
    seen = []
    real_sweep = discovery._money_sweep
    monkeypatch.setattr(discovery, "_money_sweep", lambda t: seen.append("money") or real_sweep(t))
    import fee_rules
    real_ticket = fee_rules.ticket_tiers_from_text
    monkeypatch.setattr(fee_rules, "ticket_tiers_from_text",
                        lambda t, conf=None, **k: seen.append(("ticket", (conf or {}).get("conference_name")))
                        or real_ticket(t, conf=conf, **k))
    row = {"conference_name": "25th BTOG Annual Conference 2027", "start_date": "2027-03-03"}
    off, how_off = discovery._fees_from("", BTOG_LINES, row, contract=False)
    on_, how_on = discovery._fees_from("", BTOG_LINES, row, contract=True)
    assert seen == ["money", ("ticket", "25th BTOG Annual Conference 2027")]
    assert how_off == "money_sweep" and how_on == "ticket_sweep"
    labels_on = {(t["price_gbp"]) for t in on_}
    assert 85 not in labels_on and 25 not in labels_on and 120 not in labels_on
    assert {600, 330} <= labels_on
    assert all(t.get("evidence_text") for t in on_)
    # the default signature (no row / contract) is the old one
    assert discovery._fees_from("", BTOG_LINES) == (off, how_off)


def test_discover_decides_the_switch_from_the_row_source(monkeypatch):
    got = []
    monkeypatch.setattr(discovery, "_fees_from", lambda h, l, row=None, contract=False: got.append(contract) or ([], ""))
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "14")
    page = "<html><body><h1>X</h1><p>Fees: Delegate £100</p></body></html>"
    discovery.discover({"source_id": 14, "booking_url": "https://b/x"}, page, "Fees", "https://b/x")
    discovery.discover({"source_id": 15, "booking_url": "https://b/x"}, page, "Fees", "https://b/x")
    discovery.discover({"booking_url": "https://b/x"}, page, "Fees", "https://b/x", contract=True)
    assert got == [True, False, True]


def test_discovery_records_strong_sub_page_texts(monkeypatch):
    sub = ("<html><head><title>BTOG 2027 Registration</title></head><body><h1>BTOG Annual Conference 2027 "
           "Registration</h1><p>Full rate £600</p></body></html>")
    main = ('<html><body><h1>BTOG Annual Conference 2027</h1>'
            '<a href="https://btog.org/btog-2027/registration">Registration fees</a></body></html>')
    monkeypatch.setattr(discovery, "_fetch_html", lambda url, timeout: sub)
    row = {"conference_name": "BTOG Annual Conference 2027", "booking_url": "https://btog.org/btog-2027",
           "start_date": "2027-03-03"}
    res = discovery.discover(row, main, "BTOG Annual Conference 2027", "https://btog.org/btog-2027", contract=True)
    strong = [e for e in res.evidence if e.get("identity") == "strong"]
    assert len(res.texts) == len(strong) >= 1
    assert res.texts[0]["identity"] == "strong" and res.texts[0]["kind"] == "subpage"
    assert "Full rate" in res.texts[0]["text"]


def test_archived_twin_of_a_live_row_is_never_un_archived(on):
    """BTOG dry run 2026-12-08: archived 842 (www.btog.org/...) is the same page as live 1628 (btog.org/...);
    --recheck-all read it, found 2027 dates and would have un-archived a duplicate."""
    live = _stored(url="https://btog.org/25th-btog-annual-conference-2027/", last_detail_at=stamp(0))
    twin = dict(_stored(url="https://www.btog.org/25th-btog-annual-conference-2027/", archived=True,
                        listing_hash="old"), id=842)
    rows = {live["source_url"]: live, twin["source_url"]: twin}
    world = World(rows)
    agent = FakeAgent([{"title": "BTOG", "booking_url": twin["source_url"]}],
                      {twin["source_url"]: _detail(twin["source_url"]), live["source_url"]: _detail(live["source_url"])},
                      Ext())
    world.install(new_mod, on, agent, contract_api=True)
    on.setattr(new_mod, "_source_rows", _live(rows))
    new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})
    assert "unarchive_conference" not in world.names()
    assert all(c[1][0] != 842 or list(c[1][1]) == ["listing_hash"] for c in world.of("update_conference"))
    assert new_mod.SHAPES[14].stats["archived_duplicates_kept_archived"] == 1
    # --recheck-all does not even queue the twin
    new_mod.SHAPES.clear()
    world2 = World(rows)
    agent2 = FakeAgent([], {}, Ext())
    agent2._shells = [{"title": "BTOG", "booking_url": live["source_url"]}]
    agent2._details = {live["source_url"]: _detail(live["source_url"]), twin["source_url"]: _detail(twin["source_url"])}
    world2.install(new_mod, on, agent2, contract_api=True)
    on.setattr(new_mod, "_source_rows", _live(rows))
    new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"}, recheck_all=True)
    assert twin["source_url"] not in agent2.detailed and "unarchive_conference" not in world2.names()


def test_un_archive_fails_closed_without_the_live_index(on):
    row = _stored(archived=True, listing_hash="old", start_date=iso(-40), end_date=iso(-40))
    det = _detail("https://btog.org/a", start_date=iso(30), end_date=iso(31))

    def boom(*a, **k):
        raise RuntimeError("db down")
    url = row["source_url"]
    world = World({url: row})
    agent = FakeAgent([{"title": "BTOG", "booking_url": url}], {url: det}, Ext())
    world.install(new_mod, on, agent, contract_api=True)
    on.setattr(new_mod, "_source_rows", boom)              # no plan, no live index
    s = new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})
    assert "unarchive_conference" not in world.names() and s["status"] == "success"
    assert new_mod.SHAPES[14].stats.get("freshness_plan_error")
