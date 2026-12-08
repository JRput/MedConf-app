"""RDISP FV1: review findings on fdfc0ea (C1 merge drops keys, H1 classifier opt-in, M1 incomplete walk,
M2 session gap filler on the nightly path, L1 junk city, L2 stale summary). Mocked DB; no network."""
from types import SimpleNamespace

import pytest

import database
import extractors.resus as resus
import llm_agent
import scraper as scraper_mod
from extractors.specialty_classifier import classify_specialty as c
from test_resus_display import FakePage, PAGE_URL, _Date, fx, serve


# --------------------------------------------------------------------------
# End-to-end harness: real ResusExtractor -> real AgentLoop merge -> real scrape_source
# --------------------------------------------------------------------------
class _Browser:
    challenged_count = 0

    def __init__(self, page):
        self.page = page

    def navigate(self, url): pass
    def get_page_text(self): return ""


def e2e(monkeypatch, html, existing=None, title=None, stored=None):
    monkeypatch.setattr(resus, "date", _Date)
    monkeypatch.setattr("robots_gate.allowed", lambda url: True)
    monkeypatch.setattr("robots_gate.pace", lambda url: None)
    ext = resus.ResusExtractor.__new__(resus.ResusExtractor)
    ext.browser = None
    ext.DISCOVERY_ENABLED = False
    page = FakePage(html, title)
    page.content = lambda: html
    agent = llm_agent.AgentLoop.__new__(llm_agent.AgentLoop)
    agent.extractor, agent.browser = ext, _Browser(page)
    agent._llm_call = lambda p: None
    agent._ensure_submission_info = lambda *a, **k: None
    agent._discover_missing = lambda *a, **k: None
    agent.open_browser = lambda: None
    agent.close_browser = lambda: None
    shell = {"title": "x", "booking_url": PAGE_URL}
    agent.list_shells = lambda: [shell]
    rec = SimpleNamespace(updates=[], inserted=[], centres=[], sessions=[])
    monkeypatch.setattr(scraper_mod, "AgentLoop", lambda src: agent)
    monkeypatch.setattr(scraper_mod, "get_conference_by_source_url", lambda u: existing)
    monkeypatch.setattr(scraper_mod, "update_conference", lambda i, ch: rec.updates.append((i, ch)))
    monkeypatch.setattr(scraper_mod, "insert_conference", lambda d: rec.inserted.append(d) or 77)
    monkeypatch.setattr(scraper_mod, "bump_last_seen", lambda i: None)
    monkeypatch.setattr(scraper_mod, "delete_pricing_tiers", lambda i: None)
    monkeypatch.setattr(scraper_mod, "insert_pricing_tiers", lambda i, t: None)
    monkeypatch.setattr(scraper_mod, "delete_course_sessions", lambda i: None)
    monkeypatch.setattr(scraper_mod, "insert_course_sessions",
                        lambda i, s: rec.sessions.append(s) or [{"id": f"u{k}"} for k, _ in enumerate(s)])
    monkeypatch.setattr(scraper_mod, "session_places",
                        lambda ss: [{"city": s.get("city"), "region": s.get("region")} for s in ss])
    monkeypatch.setattr(scraper_mod, "_stored_future_sessions", lambda i: list(stored or []))
    monkeypatch.setattr(scraper_mod, "replace_course_centres",
                        lambda cid, rows: rec.centres.append((cid, rows)) or len(rows))
    monkeypatch.setattr(scraper_mod, "get_course_centres", lambda cid: [])
    monkeypatch.setattr(scraper_mod.http_fetch, "reset_blocks", lambda: None)
    rec.summary = scraper_mod.scrape_source({"id": 29, "source_name": "Resus"})
    return rec


# ---- C1 ----------------------------------------------------------------------
def test_c1_local_centres_survive_the_merge_and_reach_the_database(monkeypatch):
    serve(monkeypatch, {i: fx("centres_ils") for i in range(30)})
    rec = e2e(monkeypatch, fx("centres_ils"))
    assert rec.summary["errors_encountered"] == 0, rec.summary
    row = rec.inserted[0]
    assert row["schedule_type"] == "local_centres" and row["event_format"] == "in_person"
    assert row["city"] is None and row["venue_name"] is None and row["region"] is None
    assert row["country"] == "United Kingdom"
    assert row["location_count"] and row["location_count"] > 1
    cid, centres = rec.centres[0]
    assert cid == 77 and len(centres) == row["location_count"]
    assert all(set(x) == {"town", "region", "country"} for x in centres)
    assert not any(k.startswith("_") for k in row)           # private hints never reach the DB


def test_c1_none_published_survives_the_merge(monkeypatch):
    html = fx("empty_alsmodular")
    serve(monkeypatch, {0: html})
    rec = e2e(monkeypatch, html)
    assert rec.summary["errors_encountered"] == 0, rec.summary
    row = rec.inserted[0]
    assert row["schedule_type"] == "none_published"
    assert row["city"] is None and row["venue_name"] is None and row["region"] is None
    assert rec.centres == []
    assert not any(k.startswith("_") for k in row)


def test_c1_stored_hub_row_is_rewritten_from_the_real_merge(monkeypatch):
    html = fx("empty_alsmodular")
    serve(monkeypatch, {0: html})
    existing = {"id": 5, "event_type": "course", "archived": False, "event_format": "in_person",
                "venue_name": "V", "city": "Leeds", "pricing_tiers": [], "listing_hash": "stale"}
    ch = e2e(monkeypatch, html, existing=existing).updates[0][1]
    assert ch["schedule_type"] == "none_published" and ch["city"] is None and ch["venue_name"] is None


def test_c1_forwarded_keys_unit():
    d = {"schedule_type": "local_centres", "country": "United Kingdom", "_centres": [1],
         "_centres_complete": True, "_specialty_authoritative": True, "_location_authoritative": True,
         "_invitation_only": True, "_sessions_confirmed_empty": True, "_walk_incomplete": True, "other": 1}
    out = llm_agent._forwarded_detail_keys(d)
    assert set(out) == set(d) - {"other"}


# ---- H1 ----------------------------------------------------------------------
EM, PAED, MSK, ICM = "Emergency Medicine", "Paediatrics", "Musculoskeletal & Trauma", "Intensive Care Medicine"


@pytest.mark.parametrize("title,want", [
    ("Advanced Life Support (ALS) 2-day course", EM),
    ("ALS Modular", EM),
    ("Immediate Life Support (ILS)", EM),
    ("e-ILS", EM),
    ("Basic Life Support", EM),
    ("Cardiac arrest management for nurses", EM),
    ("Resuscitation Council UK Annual Update", EM),
    ("Paediatric Immediate Life Support (PILS)", PAED),
    ("European Paediatric Advanced Life Support (EPALS)", PAED),
    ("Newborn Life Support (NLS)", PAED),
    ("ARNI (Advanced Resuscitation of the Newborn Infant) Course", PAED),
    ("Advanced Trauma Life Support (ATLS)", MSK),
    ("ECMO for adult respiratory failure", ICM),
    ("ECLS and eCPR in refractory cardiac arrest", ICM),
    ("Cardiogenic shock masterclass", ICM),
    ("Critical care resuscitation course", ICM),
    ("Intensive care life support", ICM),
    ("Totals of the specialist year", None),
    ("Resuscitative Thoracotomy", None),
])
def test_h1_v2_carve_outs(title, want):
    assert c(title, None, v2=True) == want


def test_h1_default_has_no_life_support_rule_or_body_filter():
    assert c("Advanced Life Support", None) is None
    assert c("Immediate Life Support (ILS)", None) is None
    # the old body handling: nav-looking short lines still count and the cap is not applied
    assert c("Study day", "Paediatric courses\nHome") == PAED
    body = ("x" * 60 + "\n") * 40 + "psoriasis and eczema"
    assert c("Study day", body) == "Dermatology"


def test_h1_v2_body_rules():
    assert c("Study day", "Paediatric Life Support\nHome\nCourses\n", v2=True) is None
    assert c("Study day", "Includes an als and bls refresher in the afternoon for all attendees.", v2=True) is None
    assert c("Study day", "A one-day course covering the diagnosis of asthma in primary care settings.",
             v2=True) == "Respiratory"


def test_h1_only_resus_opts_in():
    """Brief F item 10 replaced "resus.py is the only module that says v2=True" with the per-source switch
    BaseExtractor.SPECIALTY_V2: no extractor hard-codes the v2 flag any more (advance_he.py still does until its own ticket
    moves it onto the switch), and the default for a source is v1."""
    import pathlib
    from extractors.base import BaseExtractor
    root = pathlib.Path(__file__).parent / "extractors"
    users = {p.name for p in root.glob("*.py") if "v2=True" in p.read_text(encoding="utf-8")
             and p.name != "specialty_classifier.py"}
    assert users <= {"advance_he.py"}
    assert BaseExtractor.SPECIALTY_V2 is False
    assert resus.ResusExtractor.SPECIALTY_V2 is True


# ---- M1 ----------------------------------------------------------------------
@pytest.mark.parametrize("how", ["fetch_none", "robots", "capped"])
def test_m1_incomplete_walk_omits_place_and_type(monkeypatch, how):
    html = fx("centres_ils")
    e = resus.ResusExtractor.__new__(resus.ResusExtractor)
    e.browser = None
    monkeypatch.setattr(resus, "date", _Date)
    monkeypatch.setattr("robots_gate.pace", lambda url: None)
    monkeypatch.setattr("robots_gate.allowed", lambda url: how != "robots")
    if how == "fetch_none":
        monkeypatch.setattr(resus, "fetch_html", lambda url, **k: None)
    else:
        monkeypatch.setattr(resus, "fetch_html", lambda url, **k: html)
    if how == "capped":
        monkeypatch.setattr(resus, "MAX_SESSION_PAGES", 1)
    out = e.extract_detail(FakePage(html), {"booking_url": PAGE_URL, "title": "x"}, lambda p: None)
    for k in ("schedule_type", "event_format", "venue_name", "city", "region"):
        assert k not in out, k
    assert out["_walk_incomplete"] is True


def test_m1_complete_classification_still_sets_them(monkeypatch):
    serve(monkeypatch, {0: fx("empty_alsmodular")})
    rec = e2e(monkeypatch, fx("empty_alsmodular"))
    assert rec.inserted[0]["schedule_type"] == "none_published"


def test_m1_failed_page_zero_does_not_overwrite_the_stored_row(monkeypatch):
    html = fx("centres_ils")
    monkeypatch.setattr(resus, "fetch_html", lambda url, **k: None)
    existing = {"id": 5, "event_type": "course", "archived": False, "schedule_type": "local_centres",
                "event_format": "in_person", "venue_name": None, "city": None, "region": None,
                "location_count": 12, "pricing_tiers": [], "listing_hash": "x"}
    rec = e2e(monkeypatch, html, existing=existing)
    assert rec.updates, "the row is still touched (last_seen etc.)"
    ch = rec.updates[0][1]
    for k in ("schedule_type", "event_format", "venue_name", "city", "region", "location_count"):
        assert k not in ch, (k, ch)


# ---- M2 ----------------------------------------------------------------------
class _FakeTable:
    def __init__(self, rec):
        self.rec = rec

    def insert(self, rows):
        self.rec.extend(rows)
        return self

    def execute(self):
        return SimpleNamespace(data=[{"id": f"u{i}"} for i, _ in enumerate(self.rec)])


FILLS = [   # (venue, city, expected region): ULH / Medway / Perth / Boston evidence fills
    ("United Lincolnshire Hospitals NHS Trust", "Boston", "East Midlands"),
    ("Medway NHS Foundation Trust", "Gillingham", "South East"),
    ("BASICS Scotland", "Perth", "Scotland"),
    ("Midlands Air Ambulance", "Cosford", "West Midlands"),
]


def _norm_noop(loc, table, what, **kw):
    return {}


def test_m2_reinsert_keeps_the_filled_region(monkeypatch):
    rows = []
    monkeypatch.setattr(database, "_normalise_location", _norm_noop)
    monkeypatch.setattr(database, "supabase", SimpleNamespace(table=lambda t: _FakeTable(rows)))
    sess = [{"start_date": "2027-01-10", "venue_name": v, "city": c_, "region": None} for v, c_, _ in FILLS]
    database.insert_course_sessions(1, sess)
    assert [(r["city"], r["region"]) for r in rows] == [(c_, reg) for _, c_, reg in FILLS]


def test_m2_trust_town_fill_on_reinsert(monkeypatch):
    rows = []
    monkeypatch.setattr(database, "_normalise_location", _norm_noop)
    monkeypatch.setattr(database, "supabase", SimpleNamespace(table=lambda t: _FakeTable(rows)))
    database.insert_course_sessions(1, [{"start_date": "2027-01-10", "region": "North West",
                                         "venue_name": "Wirral University Teaching Hospital NHS Foundation Trust"}])
    assert rows[0]["city"] == "Wirral"


def test_m2_never_overwrites_a_stored_value(monkeypatch):
    rows = []
    monkeypatch.setattr(database, "_normalise_location", _norm_noop)
    monkeypatch.setattr(database, "supabase", SimpleNamespace(table=lambda t: _FakeTable(rows)))
    database.insert_course_sessions(1, [{"start_date": "2027-01-10", "venue_name": "Medway NHS Foundation Trust",
                                         "city": "Gillingham", "region": "Wales"}])
    assert rows[0]["region"] == "Wales"


def test_m2_session_places_include_the_filled_regions():
    places = database.session_places([{"start_date": "2027-01-10", "venue_name": v, "city": c_, "region": None}
                                      for v, c_, _ in FILLS])
    assert [p["region"] for p in places] == [reg for _, _, reg in FILLS]


# ---- L1 ----------------------------------------------------------------------
def test_l1_one_junk_city_does_not_make_two_locations():
    places = [{"city": "Leeds", "region": "Yorkshire and the Humber"},
              {"city": "Leeds", "region": "Yorkshire and the Humber"},
              {"city": "Venue TBC", "region": None}]
    out = scraper_mod._place_summary(places)
    assert out["location_count"] == 1 and "city" not in out


def test_l1_unresolved_city_on_two_sessions_counts():
    places = [{"city": "Leeds", "region": "Yorkshire and the Humber"},
              {"city": "Smalltown", "region": None}, {"city": "Smalltown", "region": None}]
    assert scraper_mod._place_summary(places)["location_count"] == 2


def test_l1_resolved_cities_count_once_each():
    places = [{"city": "Leeds", "region": "Yorkshire and the Humber"}, {"city": "London", "region": "London"}]
    assert scraper_mod._place_summary(places)["location_count"] == 2


def test_l1_only_unresolved_singletons_keep_single_city_behaviour():
    out = scraper_mod._place_summary([{"city": "A", "region": None}, {"city": "B", "region": None}])
    assert out["location_count"] == 1 and "city" not in out


# ---- L2 ----------------------------------------------------------------------
from test_course_hub_sync import _detail, _row, _run, _s, iso   # noqa: E402

STALE_SUMMARY = dict(schedule_type="sessions", location_count=3, location_regions=["London"],
                     location_sample=["London"], location_region_counts={"London": 1})


@pytest.mark.parametrize("always", [True, None])
def test_l2_no_future_sessions_clears_the_summary(monkeypatch, always):
    monkeypatch.setattr(scraper_mod, "session_places",
                        lambda ss: [{"city": s.get("city"), "region": s.get("region")} for s in ss])
    d = _detail(sessions=[dict(_s(-5), city="Leeds")], _sessions_confirmed_empty=True)
    existing = _row(**STALE_SUMMARY, listing_hash=None)
    rec = _run(monkeypatch, existing, d, always=always)
    ch = rec.updates[0][1]
    for k in ("location_count", "location_regions", "location_sample", "location_region_counts", "schedule_type"):
        assert k in ch and ch[k] is None, (k, ch)


@pytest.mark.parametrize("kind", ["local_centres", "none_published"])
def test_l2_never_touches_centre_or_none_published_rows(monkeypatch, kind):
    d = _detail(sessions=[], _sessions_confirmed_empty=True, schedule_type=kind)
    existing = _row(schedule_type=kind, location_count=9)
    ch = (_run(monkeypatch, existing, d).updates or [(0, {})])[0][1]
    assert ch.get("schedule_type", kind) == kind
    assert ch.get("location_count", 9) == 9


def test_l2_stored_future_sessions_keep_their_summary(monkeypatch):
    monkeypatch.setattr(scraper_mod, "session_places",
                        lambda ss: [{"city": s.get("city"), "region": s.get("region")} for s in ss])
    stored = [dict(_s(6), city="Leeds", region="Yorkshire and the Humber"),
              dict(_s(7), city="London", region="London")]
    existing = _row(**STALE_SUMMARY)
    ch = _run(monkeypatch, existing, _detail(sessions=[]), stored=stored).updates[0][1]
    assert ch.get("schedule_type", "sessions") == "sessions" and ch["location_count"] == 2
