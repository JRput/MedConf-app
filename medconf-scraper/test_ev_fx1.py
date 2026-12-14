"""EV-FX1 (fix wave for review EV-R, 2026-12-14): one regression test per reviewer finding.

HIGH-1   the insert guard's title + date fold (M2) folded genuinely different events (BSSH 116 #3303 online vs #3661 in
         Manchester; SCCM 52 #3856 06:30 vs #3857 12:00; a generic title "Webinar").
MEDIUM-1 owner item 7 "or a redirect from the old address": M3 - a stored off-listing row whose address now redirects to
         the new row's address is updated instead of inserting a copy (one HEAD per row per run, capped, cached).
MEDIUM-2 tools/check_offlisting_rows.py: own page = source_url; --apply needs --ids; LIVE recorded only with the title seen.
MEDIUM-3 labelled fee lines: the colon form glued site chrome into the label on whitespace-collapsed text.
MEDIUM-4 coverage gate: only freshness / blocked lines of a known-blocked source leave the red list.
LOW-D    online-only location: a labelled venue elsewhere = not online-only; "Online, Wales" = online.
No network, no database: every fetch / DB call is replaced.
"""
import types

import httpx
import pytest

import coverage_report as cr
import scraper as scraper_mod
from tools import check_offlisting_rows as offl

import test_scraper_contract as tsc
from test_dedupe_guard import NEW, OLD, _new_detail, _row, _run, _shell, on  # noqa: F401  (fixture re-used)


# =============================================================================== HIGH-1: M2 conflict rules
def _cx(rows, listed=(), shell_titles=None):
    return types.SimpleNamespace(live_rows={r["id"]: dict(r) for r in rows}, listed_keys=set(listed), deduped_ids=set(),
                                 shell_title_dates=shell_titles or {}, redirect_cache={}, redirect_probes=0,
                                 redirect_capped=0)


@pytest.fixture
def fake_db(monkeypatch):
    store = {}

    def add(*rows):
        for r in rows:
            store[r["source_url"]] = dict(r)
    monkeypatch.setattr(scraper_mod, "get_conference_by_source_url", lambda u: dict(store[u]) if u in store else None)
    monkeypatch.setattr(scraper_mod, "_resolve_final_url", lambda u: pytest.fail(f"unexpected redirect check of {u}"),
                        raising=False)
    return add


def _stored(rid, url, **kw):
    r = {"id": rid, "source_id": 116, "source_url": url, "conference_name": "BSSH Instructional Course: Nerve and Tendon",
         "start_date": "2027-02-05", "archived": False, "city": None, "venue_name": None, "event_format": "online"}
    r.update(kw)
    return r


def _twin(row, new, cx=None):
    cx = cx or _cx([row])
    return scraper_mod._dedupe_twin({"id": row["source_id"]}, cx, new, None, new["source_url"], None, False)


def test_m2_refused_online_stored_vs_in_person_new(fake_db):
    # real data: BSSH 116 #3303 (online) vs #3661 (in person, Manchester), same title, 2027-02-05
    row = _stored(3303, "https://www.bssh.ac.uk/events/nerve-tendon-online")
    fake_db(row)
    new = {"conference_name": row["conference_name"], "start_date": "2027-02-05", "city": "Manchester",
           "venue_name": "Manchester Central", "event_format": "in_person",
           "source_url": "https://www.bssh.ac.uk/events/nerve-tendon-manchester"}
    assert _twin(row, new) == (None, "format_differs")


def test_m2_refused_same_course_at_another_time(fake_db):
    # real data: SCCM 52 #3856 06:30 vs #3857 12:00, same title and date
    row = _stored(3856, "https://sccm.org/x/echo-am", source_id=52, city="San Diego", event_format="in_person",
                  start_time="06:30:00", conference_name="Critical Care Ultrasound: Advanced Echocardiography",
                  start_date="2027-03-13")
    fake_db(row)
    new = {"conference_name": row["conference_name"], "start_date": "2027-03-13", "city": "San Diego",
           "start_time": "12:00", "event_format": "in_person", "source_url": "https://sccm.org/x/echo-pm"}
    assert _twin(row, new) == (None, "time_differs_start_time")


@pytest.mark.parametrize("title", ["Webinar", "Study Day", "Annual Conference 2027", "Online Workshop - March 2027",
                                   "Training Day"])
def test_m2_refused_for_a_generic_title(fake_db, title):
    row = _stored(10, "https://x.org/webinar-a", conference_name=title, start_date="2027-01-10")
    fake_db(row)
    new = {"conference_name": title, "start_date": "2027-01-10", "source_url": "https://x.org/webinar-b",
           "event_format": "online"}
    assert _twin(row, new) == (None, "generic_title")


@pytest.mark.parametrize("stored,new,why", [
    ({"city": None}, {"city": "London"}, "place_one_side_city"),
    ({"city": "London"}, {"city": None}, "place_one_side_city"),
    ({"city": "London", "venue_name": "RCP"}, {"city": "London", "venue_name": None}, "place_one_side_venue_name"),
    ({"city": "London"}, {"city": "Leeds"}, "place_conflict_city"),
])
def test_m2_refused_when_place_is_on_one_side_or_differs(fake_db, stored, new, why):
    row = _stored(1, "https://x.org/old", event_format="in_person", **stored)
    fake_db(row)
    n = {"conference_name": row["conference_name"], "start_date": "2027-02-05", "event_format": "in_person",
         "source_url": "https://x.org/new", "venue_name": None, **new}
    assert _twin(row, n) == (None, why)


def test_m2_refused_with_more_than_one_new_candidate(fake_db):
    row = _stored(1, "https://x.org/old")
    fake_db(row)
    from database import dedupe_title_key
    cx = _cx([row], shell_titles={dedupe_title_key(row["conference_name"]): ["2027-02-05", None]})
    new = {"conference_name": row["conference_name"], "start_date": "2027-02-05", "event_format": "online",
           "source_url": "https://x.org/new"}
    assert _twin(row, new, cx) == (None, "ambiguous_new")


def test_m2_refused_with_more_than_one_stored_candidate(fake_db):
    a, b = _stored(1, "https://x.org/a"), _stored(2, "https://x.org/b")
    fake_db(a, b)
    new = {"conference_name": a["conference_name"], "start_date": "2027-02-05", "event_format": "online",
           "source_url": "https://x.org/new"}
    assert _twin(a, new, _cx([a, b])) == (None, "ambiguous")


def test_m2_unknown_format_on_one_side_is_no_conflict(fake_db):
    row = _stored(1, "https://x.org/old", event_format=None)
    fake_db(row)
    new = {"conference_name": row["conference_name"], "start_date": "2027-02-05", "event_format": "online",
           "source_url": "https://x.org/new"}
    twin, rule = _twin(row, new)
    assert twin["id"] == 1 and rule == "title_date"


def test_m2_positive_rcpch_old_and_new_address_still_fold(fake_db):
    row = _stored(1884, "https://www.rcpch.ac.uk/old/how-manage-common-cardiac-problems-online", source_id=31,
                  conference_name="How to Manage: Common cardiac problems", start_date="2026-12-15",
                  event_format="online", city=None)
    fake_db(row)
    new = {"conference_name": "How to manage - common CARDIAC problems", "start_date": "2026-12-15",
           "event_format": "online", "city": None, "source_url": "https://www.rcpch.ac.uk/new/how-manage-0"}
    twin, rule = _twin(row, new)
    assert twin["id"] == 1884 and rule == "title_date"


def test_generic_title_rule():
    g = scraper_mod._generic_title
    assert g("webinar") and g("study day") and g("annual conference 2027") and g("")
    assert not g("how to manage common cardiac problems")
    assert not g("aac training day")                      # an acronym is a real word
    assert not g("bssh instructional course nerve and tendon")


# =============================================================================== MEDIUM-1: M3 old address redirects
NEW_TITLE = "Common cardiac problems (online course)"


def test_m3_old_address_redirecting_to_the_new_one_updates_that_row(on):
    # title reworded (no M2), the listing's new URL does not land on the old one (no M1); the OLD address answers 301 -> NEW
    calls = []

    def resolve(u):
        calls.append(u)
        return NEW if u == OLD else u
    on.setattr(scraper_mod, "_resolve_final_url", resolve)
    world, agent, summary = _run(on, [_row()], {NEW: _new_detail(conference_name=NEW_TITLE), OLD: _new_detail(OLD)},
                                 [_shell(NEW, NEW_TITLE)])
    assert world.of("insert_conference") == []
    (_, (cid, changes), _kw), = world.of("update_conference")
    assert cid == 1884 and changes["source_url"] == NEW
    assert calls == [OLD]                                   # one request, for the one off-listing same-date row


def test_m3_needs_the_same_start_date(on):
    on.setattr(scraper_mod, "_resolve_final_url", lambda u: NEW)
    det = _new_detail(conference_name=NEW_TITLE, start_date=tsc.iso(40), end_date=tsc.iso(40))
    world, _, _ = _run(on, [_row()], {NEW: det, OLD: _new_detail(OLD)}, [_shell(NEW, NEW_TITLE)])
    assert len(world.of("insert_conference")) == 1


def test_m3_obeys_the_conflict_rules(on):
    on.setattr(scraper_mod, "_resolve_final_url", lambda u: NEW if u == OLD else u)
    det = _new_detail(conference_name=NEW_TITLE, event_format="in_person", city="Leeds")
    world, _, _ = _run(on, [_row()], {NEW: det, OLD: _new_detail(OLD)}, [_shell(NEW, NEW_TITLE)])
    assert len(world.of("insert_conference")) == 1


def test_m3_no_redirect_inserts(on):
    on.setattr(scraper_mod, "_resolve_final_url", lambda u: u)        # the old page still answers at its own address
    world, _, _ = _run(on, [_row()], {NEW: _new_detail(conference_name=NEW_TITLE), OLD: _new_detail(OLD)},
                       [_shell(NEW, NEW_TITLE)])
    assert len(world.of("insert_conference")) == 1


def test_m3_is_capped_and_cached_per_run(monkeypatch):
    rows = [_stored(i, f"https://x.org/old-{i}", conference_name=f"Event number {i} in Leeds") for i in range(40)]
    monkeypatch.setattr(scraper_mod, "get_conference_by_source_url", lambda u: None)
    calls = []
    monkeypatch.setattr(scraper_mod, "_resolve_final_url", lambda u: calls.append(u) or u)
    cx = _cx(rows)
    new = {"conference_name": "Something else entirely here", "start_date": "2027-02-05", "source_url": "https://x.org/n"}
    for _ in range(3):
        assert scraper_mod._dedupe_twin({"id": 116}, cx, dict(new), None, new["source_url"], None, False)[0] is None
    assert len(calls) == scraper_mod.DEDUPE_REDIRECT_CAP == 25 and len(set(calls)) == 25
    assert cx.redirect_capped > 0


def test_m3_never_checks_listed_rows(monkeypatch):
    row = _stored(1, "https://x.org/old", conference_name="Different words entirely here")
    monkeypatch.setattr(scraper_mod, "_resolve_final_url", lambda u: pytest.fail("a listed row is not probed"))
    cx = _cx([row], listed={scraper_mod._url_key("https://x.org/old")})
    new = {"conference_name": "Some other title words", "start_date": "2027-02-05", "source_url": "https://x.org/n"}
    assert scraper_mod._dedupe_twin({"id": 116}, cx, new, None, new["source_url"], None, False) == (None, "none")


def _mock_client(monkeypatch, handler):
    from extractors import http_fetch as hf
    real = httpx.Client
    monkeypatch.setattr(hf.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    import robots_gate
    monkeypatch.setattr(robots_gate, "allowed", lambda u: True)
    monkeypatch.setattr(robots_gate, "pace", lambda u: None)
    return hf


def test_final_url_helper_follows_redirects_with_one_head(monkeypatch):
    seen = []

    def handler(req):
        seen.append((req.method, str(req.url), req.headers.get("user-agent")))
        if req.url.path == "/old":
            return httpx.Response(301, headers={"location": "https://x.org/new"})
        return httpx.Response(200)
    hf = _mock_client(monkeypatch, handler)
    assert hf.final_url("https://x.org/old") == "https://x.org/new"
    assert [m for m, _, _ in seen] == ["HEAD", "HEAD"] and seen[0][2] == hf.DEFAULT_USER_AGENT


def test_final_url_helper_unknown_cases(monkeypatch):
    hf = _mock_client(monkeypatch, lambda req: httpx.Response(404))
    assert hf.final_url("https://x.org/old") is None                   # gone / erroring: no target
    assert hf.final_url("ftp://x.org/a") is None and hf.final_url(None) is None
    import robots_gate
    monkeypatch.setattr(robots_gate, "allowed", lambda u: False)
    assert hf.final_url("https://x.org/old") is None                   # robots honoured


def test_merge_tool_message_states_when_the_guard_moves_it():
    import inspect
    from tools import merge_duplicate_events as m
    src = inspect.getsource(m.apply_pair)
    assert "moves it on its next read" not in src
    assert "ONLY if" in src and "(M3)" in src


# =============================================================================== MEDIUM-2: check_offlisting_rows
def test_offlisting_apply_refused_without_ids(monkeypatch):
    called = []
    monkeypatch.setattr(offl, "stale_rows", lambda *a, **k: called.append(1) or [])
    assert offl.main(["--source", "52", "--apply"]) == 2
    assert called == []


def test_offlisting_live_needs_the_title_on_the_page():
    v = offl.classify(200, "https://x.org/e", "https://x.org/e", "<p>x</p>", None, None, False, None, title_seen=False)
    assert v[0] == offl.LIVE_UNCONFIRMED
    assert offl.title_on_page("Critical Care: Echo", "<h1>Critical care &ndash; ECHO</h1>")
    assert not offl.title_on_page("Critical Care: Echo", "<h1>Events</h1>")


def test_offlisting_declared_page_gone_never_archives():
    assert offl.classify(404, "https://b.org/x", None, None, None, None, False, None, own=False)[0] == offl.NOT_OWN_GONE
    assert offl.page_to_read({"source_url": "https://s.org/e/1", "booking_url": "https://b.org/x"}) == ("https://s.org/e/1", True)


def test_offlisting_apply_marks_only_confirmed_reads(monkeypatch):
    import database
    rows = [
        {"id": 1, "conference_name": "Echo course", "start_date": "2027-01-01", "source_url": "https://s.org/1", "age_days": 20},
        {"id": 2, "conference_name": "Airway day", "start_date": "2027-01-01", "source_url": "https://s.org/2", "age_days": 20},
        {"id": 3, "conference_name": "Gone day", "start_date": "2027-01-01", "source_url": "https://s.org/3", "age_days": 20},
        {"id": 4, "conference_name": "Booked day", "start_date": "2027-01-01", "source_url": "synthetic:4",
         "booking_url": "https://b.org/4", "age_days": 20},
    ]
    pages = {"https://s.org/1": {"status": 200, "final": "https://s.org/1", "body": "<h1>Echo course</h1>"},
             "https://s.org/2": {"status": 200, "final": "https://s.org/2", "body": "<h1>Events</h1>"},
             "https://s.org/3": {"status": 404}, "https://b.org/4": {"status": 404}}
    monkeypatch.setattr(offl, "stale_rows", lambda *a, **k: [dict(r) for r in rows])
    monkeypatch.setattr(offl, "fetch_page", lambda u: pages[u])
    monkeypatch.setattr(offl, "MIN_GAP_S", 0.0)
    marks, patches = [], []
    monkeypatch.setattr(database, "mark_detail_read", lambda cid, outcome, seen=True: marks.append(cid))
    monkeypatch.setattr(database, "patch_conference", lambda cid, patch, expected=None, ctx=None: patches.append(cid) or True)
    monkeypatch.setattr(database, "tool_context", lambda *a, **k: {})
    assert offl.main(["--source", "52", "--ids", "1,2,3,4", "--apply"]) == 0
    assert marks == [1] and patches == [3]


# =============================================================================== MEDIUM-3: labelled fee lines
def _pairs(tiers):
    return {(t["tier_label"], t["price_gbp"]) for t in tiers or []}


@pytest.mark.parametrize("text,ok", [
    ("Home About Events Contact Fee: £300 Book now", ({("Fee", 300.0)}, set())),
    ("Charity no: 1234567 Fee: £100", ({("Fee", 100.0)}, set())),
    ("Fees Member: £300 Non-member: £400", ({("Member", 300.0), ("Non-member", 400.0)},)),
    ("Late booking surcharge: £25", (set(),)),
])
def test_colon_form_never_glues_chrome_into_the_label(text, ok):
    from remediator.fixers.pricing import labelled_fee_tiers
    assert _pairs(labelled_fee_tiers(text)) in ok


@pytest.mark.parametrize("text,want", [
    ("Registration fee: £100", {("Registration fee", 100.0)}),
    ("Early bird (until 1 March): £200 Standard: £300", {("Early bird (until 1 March)", 200.0), ("Standard", 300.0)}),
    ("2027 rate: £250", {("2027 rate", 250.0)}),
    ("Fees. Member: EUR 300. Non-member: EUR 450.", {("Member", 300.0), ("Non-member", 450.0)}),
])
def test_colon_form_keeps_real_labels(text, want):
    from remediator.fixers.pricing import labelled_fee_tiers
    assert _pairs(labelled_fee_tiers(text)) == want


NAV_HTML = ("<html><body><ul><li>Home</li><li>About</li><li>Events</li><li>Contact</li></ul>"
            "<p><strong>Fee:</strong> £300</p><p>Book now</p></body></html>")


def _flat(html):
    import re
    import html as _h
    return re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def test_external_page_route_reads_lines_from_the_markup():
    from remediator.explorer import _external_page_tiers
    tiers, how = _external_page_tiers(_flat(NAV_HTML), NAV_HTML)
    assert how == "labelled" and _pairs(tiers) == {("Fee", 300.0)}


def test_fix_pricing_reads_lines_of_its_own_page():
    from remediator.fixers.pricing import fix_pricing
    tiers, how = fix_pricing({"source_url": "", "_page_html": NAV_HTML}, _flat(NAV_HTML), lambda p: None)
    assert how == "labelled_line" and _pairs(tiers) == {("Fee", 300.0)}


def test_fee_reading_text_never_swaps_in_another_text():
    from remediator.fixers.pricing import fee_reading_text
    assert fee_reading_text("Fee: £300", NAV_HTML) == "Fee: £300"       # a window / other text: read as given
    assert fee_reading_text("A\nB", NAV_HTML) == "A\nB"                  # already line-structured


def test_rendered_route_keeps_line_breaks(monkeypatch):
    from remediator import explorer
    explorer.reset_fetch_state()
    monkeypatch.setattr(explorer, "source_time_up", lambda: False)
    monkeypatch.setattr(explorer, "render_page", lambda url: ("Home\nAbout\nEvents\nFee: £300\nBook now", None, []))
    tiers, how = explorer._rendered_fee_tiers("https://x.org/fees", "<html><script>x</script></html>", explorer.AuditTrail())
    assert _pairs(tiers) == {("Fee", 300.0)}


# =============================================================================== MEDIUM-4: coverage known-blocked
def test_known_blocked_metric_regression_stays_red():
    probs = ["source 69 (ERA): venue_pct fell 80.0% -> 50.0% (-30.0 pp, 40 events) on 2 consecutive reports",
             "source 69 (ERA): 3 live row(s) not re-read for > 10 days (max 20.0 d, oldest event 9)",
             "source 78 (ARRS): latest scrape blocked",
             "source 52 (SCCM): 3 live row(s) not re-read for > 10 days (max 20.0 d, oldest event 9)"]
    keep, adv = cr.split_known_blocked(list(probs), ["source 69 (ERA): city_pct fell 80.0% -> 70.0% (first day)"])
    assert keep == [probs[0], probs[3]]
    assert cr.KNOWN_BLOCKED_PREFIX + probs[1] in adv and cr.KNOWN_BLOCKED_PREFIX + probs[2] in adv
    assert "source 69 (ERA): city_pct fell 80.0% -> 70.0% (first day)" in adv     # a metric advisory is not re-tagged


# =============================================================================== LOW-D: online-only location
@pytest.mark.parametrize("v", ["Online, Wales", "Online, Scotland", "Online, England", "Online, Northern Ireland",
                               "Online, Ireland"])
def test_online_with_a_uk_nation_is_online(v):
    from location import is_online_location
    assert is_online_location(v)


def test_online_plus_a_labelled_venue_is_not_online_only():
    from location import is_online_location
    from remediator.fixers.venue import location_says_online
    t = "Location: Online\nVenue: RCP London"
    assert not is_online_location(t)
    assert not location_says_online(t)
    assert location_says_online("Location: Online\nDate: 3 March")
    assert location_says_online("Location\nOnline\nVenue: TBC")
