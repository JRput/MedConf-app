"""Brief F4: the remediator under the data contract (offline).

The database.py functions are replaced by recorders (docs/brief_f_db_api.md signatures), so these tests prove what
the RUNNER hands to them: with `data_contract.contract_on(source_id)` ON a ContractContext(writer='remediator') with
the own-page / STRONG sub-page corpus, the flagged fields, the extractor's FIELD_POLICY, the source facts and the
method tags; fields that already hold an unflagged value are not attempted (no page fetch, `remediator_overwrite_skipped`);
with the switch OFF the calls carry no ctx and no contract lookup happens (today's behaviour)."""
import logging
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import data_contract
from remediator import runner
from remediator.fixers import format as fmt_fixer
from remediator.fixers import venue as venue_fixer
from test_runner_writes import _SB, _conf, _pricing_result, _sb, SRC

FIX = Path(__file__).parent / "test_fixtures" / "contract"
OWN_TEXT = "Venue: Leeds Town Hall. Early bird fee GBP 100."


class _DB:
    """Recorder with the fixed T4a signatures."""

    def __init__(self, flagged=(), facts=None, patch_ok=True, tiers_n=1):
        self.flagged, self.facts, self.patch_ok, self.tiers_n = set(flagged), facts or {"abstract_deadline_counts": {}}, patch_ok, tiers_n
        self.patches, self.inserts, self.replaces = [], [], []
        self.flag_calls, self.fact_calls = [], []
        self.stamps = []

    def stamp_remediation_attempt(self, conference_id):
        self.stamps.append(conference_id)

    def remediator_patch(self, conference_id, field, value, expected, ctx, evidence_cols=None, existing=None,
                         method="remediator"):
        self.patches.append(SimpleNamespace(cid=conference_id, field=field, value=value, expected=expected, ctx=ctx,
                                            evidence_cols=evidence_cols, existing=existing, method=method))
        return self.patch_ok

    def remediator_insert_tiers(self, conference_id, tiers, ctx, conf):
        self.inserts.append(SimpleNamespace(cid=conference_id, tiers=tiers, ctx=ctx, conf=conf))
        return self.tiers_n

    def remediator_replace_tiers(self, conference_id, tiers, ctx, conf):
        self.replaces.append(SimpleNamespace(cid=conference_id, tiers=tiers, ctx=ctx, conf=conf))
        return self.tiers_n

    def replace_rpc_available(self):
        return True

    def flagged_fields(self, conference_id, days=30):
        self.flag_calls.append(conference_id)
        return set(self.flagged)

    def source_facts(self, source_id):
        self.fact_calls.append(source_id)
        return self.facts

    def writes(self, field):
        return [p for p in self.patches if p.field == field]


class _Cache:
    gets = []

    def __enter__(self): return self
    def __exit__(self, *a): return False

    def get(self, u):
        _Cache.gets.append(u)
        return OWN_TEXT

    def get_html(self, u): return "<html></html>"


def _install(monkeypatch, db):
    import database
    for name in ("remediator_patch", "remediator_insert_tiers", "remediator_replace_tiers", "replace_rpc_available",
                 "flagged_fields", "source_facts", "stamp_remediation_attempt"):
        monkeypatch.setattr(database, name, getattr(db, name), raising=False)


def _run(monkeypatch, db, row_kw=None, gaps=("venue_name",), fixers=None, explorers=None, contract="5", tiers=None,
         source_id=5):
    _Cache.gets = []
    _install(monkeypatch, db)
    if contract is None:
        monkeypatch.delenv(data_contract.ENV_SWITCH, raising=False)
    else:
        monkeypatch.setenv(data_contract.ENV_SWITCH, contract)
    sb = _SB({"scraper_sources": [{"id": source_id, "society": "S", "source_name": "n"}],
              "conferences": [_conf(source_id=source_id, **(row_kw or {}))],
              "pricing_tiers": tiers or []})
    monkeypatch.setattr(runner, "_get_supabase", lambda: sb)
    monkeypatch.setattr(runner, "_llm_call_factory", lambda: (lambda *a, **k: None))
    monkeypatch.setattr(runner, "PageCache", _Cache)
    monkeypatch.setattr(runner, "FIXERS", fixers or {})
    monkeypatch.setattr(runner, "EXPLORERS", explorers or {})
    monkeypatch.setattr(runner, "validate", lambda f, v: True)
    monkeypatch.setattr(runner, "detect_gaps_for_rows", lambda c, p: [(r, list(gaps)) for r in c])
    monkeypatch.setattr(runner, "get_promoted_patterns", lambda *a, **k: [])
    monkeypatch.setattr(runner, "record_success", lambda *a, **k: None)
    monkeypatch.setattr(runner, "close_render_browser", lambda: None)
    cap = {}
    monkeypatch.setattr(runner, "write_report", lambda **k: cap.update(k) or "r.json")
    runner.remediate_source(source_id)
    return cap.get("patches_applied", [])


def _venue_fixer(value="Leeds Town Hall", method="heuristic_prefix", calls=None):
    def f(row, text, llm):
        if calls is not None:
            calls.append(row["id"])
        return value, method
    return f


# ---------------------------------------------------------------------------------------------- the off switch

def test_off_switch_calls_carry_no_context_and_no_contract_lookup(monkeypatch):
    """OFF = today's behaviour: ctx None, no flagged_fields / source_facts lookup, a filled column is still attempted
    (compare-and-swap on the value read), the pricing gap check re-runs."""
    db = _DB()
    calls = []
    applied = _run(monkeypatch, db, row_kw={"venue_name": "Old hall"}, contract=None,
                   fixers={"venue_name": _venue_fixer(calls=calls)})
    assert calls == [1] and [p["field"] for p in applied] == ["venue_name"]
    venue = db.writes("venue_name")[0]
    assert venue.ctx is None and venue.expected == "Old hall" and venue.method == "remediator"
    assert venue.evidence_cols == {"venue_evidence_url": SRC, "venue_evidence_identity": "own_page"}
    assert all(p.ctx is None for p in db.patches)
    assert db.flag_calls == [] and db.fact_calls == []


def test_off_switch_for_a_source_not_in_the_list(monkeypatch):
    db = _DB()
    _run(monkeypatch, db, row_kw={"venue_name": "Old hall"}, contract="7,8", fixers={"venue_name": _venue_fixer()})
    assert db.writes("venue_name")[0].ctx is None and db.flag_calls == [] and db.fact_calls == []


def test_off_switch_stamps_attempt_through_database(monkeypatch):
    db = _DB()
    _run(monkeypatch, db, contract=None, fixers={"venue_name": _venue_fixer()})
    assert db.stamps == [1]                                              # unconditional: no ctx, no compare-and-swap
    assert db.writes("remediation_attempted_at") == []                   # no longer a remediator_patch (wave-1 fix 5)


# ---------------------------------------------------------------------------------------------- contract ON: context

def test_on_fills_a_null_field_with_a_remediator_context(monkeypatch):
    db = _DB(facts={"abstract_deadline_counts": {"2026-12-07": 21}})
    applied = _run(monkeypatch, db, fixers={"venue_name": _venue_fixer()})
    assert [p["field"] for p in applied] == ["venue_name"]
    p = db.writes("venue_name")[0]
    ctx = p.ctx
    assert isinstance(ctx, data_contract.ContractContext) and ctx.writer == "remediator" and ctx.source_id == 5
    assert [(e.identity, e.kind, e.url, e.text) for e in ctx.corpus] == [("own_page", "page", SRC, OWN_TEXT)]
    assert ctx.flagged == set() and ctx.source_facts == {"abstract_deadline_counts": {"2026-12-07": 21}}
    assert ctx.methods == {"venue_name": "remediator"} and p.method == "remediator"
    assert p.existing["id"] == 1 and not any(k.startswith("_") for k in p.existing)
    assert db.flag_calls == []                                   # nothing filled -> no lookup
    assert db.stamps == [1] and db.writes("remediation_attempted_at") == []


def test_on_field_policy_of_the_extractor_is_in_the_context(monkeypatch):
    db = _DB()
    _run(monkeypatch, db, source_id=29, contract="29", fixers={"venue_name": _venue_fixer()})
    assert db.writes("venue_name")[0].ctx.field_policy == {"pricing": "centre_set_no_candidate_fee"}


@pytest.mark.parametrize("method,tag", [("llm_strict", "llm"), ("html_json_ld", "remediator"),
                                        ("explorer:vision_main_page", "vision"), ("promoted:llm_open:/x", "llm"),
                                        ("explorer:external_vision:host", "vision"), (None, "remediator")])
def test_method_tags(method, tag):
    assert runner._method_tag(method) == tag


def test_on_llm_value_carries_the_llm_method(monkeypatch):
    db = _DB()
    _run(monkeypatch, db, fixers={"venue_name": _venue_fixer(method="llm_strict")})
    p = db.writes("venue_name")[0]
    assert p.method == "llm" and p.ctx.methods == {"venue_name": "llm"}


def test_on_vision_pricing_goes_through_insert_tiers_with_a_vision_tag(monkeypatch):
    db = _DB()
    res = _pricing_result()
    res.method = "vision_main_page"
    applied = _run(monkeypatch, db, gaps=("pricing",), explorers={"pricing": lambda **kw: res})
    assert [p["field"] for p in applied] == ["pricing"]
    ins = db.inserts[0]
    assert ins.ctx.writer == "remediator" and ins.conf["id"] == 1 and ins.tiers[0]["written_by"] == "remediator"
    assert ins.tiers[0]["evidence_identity"] == "own_page" and db.replaces == []
    assert ins.ctx.methods.get("pricing") == "vision"


def test_on_strong_sub_page_text_joins_the_corpus(monkeypatch):
    sub = "https://e.org/x/travel"
    from remediator import explorer
    monkeypatch.setitem(explorer.FETCH_CACHE, sub, ("Getting here: Leeds Town Hall, Leeds", "<html/>"))
    res = SimpleNamespace(found=True, value="Leeds Town Hall", method="venue_json_ld", external_url=None, extras={},
                          evidence_url=sub, evidence_identity="strong",
                          audit_trail=SimpleNamespace(subpages_fetched=[sub]), to_dict=lambda: {})
    db = _DB()
    _run(monkeypatch, db, explorers={"venue_name": lambda **kw: res})
    p = db.writes("venue_name")[0]
    assert [(e.identity, e.kind, e.url) for e in p.ctx.corpus] == [("own_page", "page", SRC), ("strong", "subpage", sub)]
    assert "Leeds Town Hall" in p.ctx.corpus[1].text
    assert p.evidence_cols == {"venue_evidence_url": sub, "venue_evidence_identity": "strong"}


# ---------------------------------------------------------------------------------------------- contract ON: fill-only

def test_on_a_filled_unflagged_field_is_not_attempted_and_no_page_is_fetched(monkeypatch, caplog):
    db = _DB()
    calls = []
    with caplog.at_level(logging.INFO):
        applied = _run(monkeypatch, db, row_kw={"venue_name": "Old hall"},
                       fixers={"venue_name": _venue_fixer(calls=calls)})
    assert applied == [] and calls == [] and _Cache.gets == []                   # skipped BEFORE fetching
    assert db.writes("venue_name") == []
    assert "remediator_overwrite_skipped: 1.venue_name" in caplog.text
    assert db.flag_calls == [1]
    assert db.stamps == [1]                                                       # the rotation stamp still lands


def test_on_a_flagged_field_may_be_replaced(monkeypatch):
    db = _DB(flagged={"venue_name"})
    applied = _run(monkeypatch, db, row_kw={"venue_name": "Navigation text"}, fixers={"venue_name": _venue_fixer()})
    assert [p["field"] for p in applied] == ["venue_name"]
    p = db.writes("venue_name")[0]
    assert p.expected == "Navigation text" and p.ctx.flagged == {"venue_name"}


def test_on_description_is_never_attempted(monkeypatch):
    db = _DB()
    calls = []
    _run(monkeypatch, db, gaps=("description",), fixers={"description": _venue_fixer(calls=calls)})
    assert calls == [] and db.writes("description") == []


def test_on_abstract_value_is_trimmed_to_null_or_flagged_columns(monkeypatch, caplog):
    monkeypatch.setattr("database._abstracts_reserved", lambda *a, **k: False)       # a community entry
    value = {"abstract_open": True, "abstract_deadline": "2027-01-31", "abstract_deadline_note": "Deadline 31 Jan"}
    db = _DB()
    with caplog.at_level(logging.INFO):
        applied = _run(monkeypatch, db, row_kw={"abstract_open": False, "abstract_deadline": None,
                                                "abstract_deadline_note": "Closed"},
                       gaps=("abstract_status",), fixers={"abstract_status": lambda r, t, l: (value, "llm_open")})
    assert [p["field"] for p in applied] == ["abstract_status"]
    p = db.writes("abstract_status")[0]
    assert p.value == {"abstract_deadline": "2027-01-31"}                         # open / note hold values
    assert p.method == "llm" and set(p.ctx.methods) == {"abstract_open", "abstract_deadline", "abstract_deadline_note"}
    assert p.evidence_cols == {"abstract_evidence_url": SRC, "abstract_evidence_identity": "own_page"}
    assert "remediator_overwrite_skipped: 1.abstract_open" in caplog.text
    assert value["abstract_open"] is True                                        # the fixer's dict is not mutated


def test_on_abstract_with_every_column_filled_is_not_attempted(monkeypatch):
    db = _DB()
    calls = []
    _run(monkeypatch, db, row_kw={"abstract_open": True, "abstract_deadline": "2027-01-31",
                                  "abstract_deadline_note": "x"}, gaps=("abstract_status",),
         fixers={"abstract_status": lambda r, t, l: calls.append(1) or ({"abstract_open": False}, "x")})
    assert calls == [] and db.writes("abstract_status") == []


def test_on_existing_tiers_are_never_replaced_unless_flagged(monkeypatch):
    tiers = [{"conference_id": 1, "tier_label": "Standard", "price_gbp": 0}]
    db = _DB()
    explorer_calls = []

    def explorer(**kw):
        explorer_calls.append(1)
        return _pricing_result()

    # the detector says "zero tier" (as detect_gaps_for_rows would): stored tiers an extractor accepted stay
    monkeypatch.setattr(runner, "replace_rpc_available", lambda *a: True)
    _run(monkeypatch, db, gaps=("pricing",), tiers=tiers, explorers={"pricing": explorer})
    assert explorer_calls == [] and db.inserts == [] and db.replaces == []
    db2 = _DB(flagged={"pricing"})
    _run(monkeypatch, db2, gaps=("pricing",), tiers=tiers, explorers={"pricing": explorer})
    assert explorer_calls == [1] and len(db2.inserts) + len(db2.replaces) == 1


def test_on_link_patch_only_fills_a_null_url(monkeypatch, caplog):
    ext = "https://org.example/reg"
    result = lambda **kw: _pricing_result(external_url=ext)                       # noqa: E731
    db = _DB()
    _run(monkeypatch, db, row_kw={"organiser_url": SRC, "booking_url": None}, gaps=("pricing",),
         explorers={"pricing": result})
    assert [p.field for p in db.patches if p.field.endswith("_url")] == ["booking_url"]
    assert db.writes("booking_url")[0].ctx.writer == "remediator"
    # OFF keeps today's placeholder rule: the listing URL itself is replaced as well
    db_off = _DB()
    _run(monkeypatch, db_off, row_kw={"organiser_url": SRC, "booking_url": None}, gaps=("pricing",),
         explorers={"pricing": result}, contract=None)
    assert sorted(p.field for p in db_off.patches if p.field.endswith("_url")) == ["booking_url", "organiser_url"]


def test_on_setup_failure_writes_nothing(monkeypatch, caplog):
    db = _DB()
    db.source_facts = lambda sid: (_ for _ in ()).throw(RuntimeError("db down"))
    calls = []
    with caplog.at_level(logging.ERROR):
        applied = _run(monkeypatch, db, fixers={"venue_name": _venue_fixer(calls=calls)})
    assert applied == [] and calls == [] and "contract setup failed" in caplog.text
    assert db.patches == [] and db.stamps == [1]                                  # only the rotation stamp


def test_a_refused_write_is_not_counted(monkeypatch, caplog):
    db = _DB(patch_ok=False)
    with caplog.at_level(logging.WARNING):
        applied = _run(monkeypatch, db, fixers={"venue_name": _venue_fixer()})
    assert applied == [] and "skipped 1.venue_name: row changed since read" in caplog.text


# ---------------------------------------------------------------------------------------------- no direct DB writes

def test_no_remediator_module_writes_the_content_tables_directly():
    root = Path(runner.__file__).parent
    offenders = []
    for path in sorted(root.rglob("*.py")):
        text = path.read_text()
        for m in re.finditer(r"""\.table\(\s*["'](conferences|pricing_tiers|course_sessions)["']\s*\)\s*"""
                             r"""\.\s*(insert|update|upsert|delete)\b""", text):
            offenders.append(f"{path.name}: {m.group(0)}")
        if re.search(r"\.rpc\(", text):
            offenders.append(f"{path.name}: .rpc(")
    assert offenders == []
    assert "remediator_patch" in Path(runner.__file__).read_text()


# ---------------------------------------------------------------------------------------------- LINC / ATOM defects

def _fixture(name):
    return (FIX / name).read_text(encoding="utf-8")


LINC_NAV = ("Skip to main content\nJOIN NOW MEMBER LOGIN\nAbout us\nUseful Information ASM Liverpool 2026\n"
            "Annual Scientific Meeting\nEvents\n")


def test_linc_booking_button_is_not_an_online_event():
    page = _fixture("linc_3319_page.txt")
    assert "Book online for this event" in page
    assert fmt_fixer.fix_event_format({}, page, None) == (None, None)
    assert fmt_fixer.fix_event_format({"city": "Leipzig"}, page, None) == ("in_person", "heuristic_venue_implies")


@pytest.mark.parametrize("cta", ["Book online for this event", "Register online", "Pay online now", "Online booking",
                                 "Apply online", "online registration form", "Book your place online today"])
def test_booking_phrases_never_make_an_event_online(cta):
    assert fmt_fixer.fix_event_format({}, f"Annual meeting in Leeds\n{cta}\n", None) == (None, None)


@pytest.mark.parametrize("text,fmt", [
    ("This is an online webinar.", "online"),
    ("The course is delivered via Zoom.", "online"),
    ("Join our live stream.", "online"),
    ("Attend in person or online (hybrid event).", "hybrid"),
    ("Event type is\nIn person\nBook online for this event", "in_person"),
])
def test_format_statements_still_count(text, fmt):
    assert fmt_fixer.fix_event_format({}, text, None)[0] == fmt


def test_atom_page_is_in_person():
    page = _fixture("atom_1934_page.txt")
    assert fmt_fixer.fix_event_format({}, page, None)[0] == "in_person"


def test_linc_menu_city_is_not_taken_from_navigation(monkeypatch):
    """The LLM used to answer 'Liverpool' from the nav item 'Useful Information ASM Liverpool 2026'."""
    page = LINC_NAV + _fixture("linc_3319_page.txt")
    seen = []

    def llm(prompt):
        seen.append(prompt)
        return "Liverpool"

    assert venue_fixer.fix_city({"event_format": None}, page, llm) == (None, None)
    assert seen and "ASM Liverpool" not in seen[0] and "Useful Information" not in seen[0]
    assert "Leipzig, Germany" in seen[0]


def test_linc_city_from_the_event_text_is_accepted():
    page = LINC_NAV + _fixture("linc_3319_page.txt")
    assert venue_fixer.fix_city({"event_format": None}, page, lambda p: "Leipzig") == ("Leipzig", "llm_strict")


def test_llm_city_must_sit_in_a_location_context():
    page = ("A long enough sentence about the event programme and the speakers who will present this year.\n"
            "Our colleagues from Liverpool will present the opening lecture on the first morning of the meeting.\n")
    assert venue_fixer.fix_city({}, page, lambda p: "Liverpool") == (None, None)


def test_atom_city_with_postcode_context_is_accepted():
    page = _fixture("atom_1934_page.txt")
    assert venue_fixer.fix_city({"event_format": None}, page, lambda p: "Bristol") == ("Bristol", "llm_strict")


def test_main_content_drops_menu_breadcrumb_and_footer_lines():
    page = LINC_NAV + _fixture("linc_3319_page.txt")
    main = venue_fixer.main_content(page)
    assert "Useful Information" not in main and "MEMBER LOGIN" not in main
    assert "RIGHTS RESERVED" not in main and "Home Events Leipzig" not in main
    assert "taking place 26" in main


# ---------------------------------------------------------------------------------------------- abstract / venue explorers: STRONG only

def _html(title, body):
    return f"<html><head><title>{title}</title></head><body><h1>{title}</h1><p>{body}</p></body></html>"


def _explorer_row(base):
    return {"id": 1, "conference_name": "Spring Meeting 2027", "source_url": base,
            "_shell_titles": ["Spring Meeting 2027"]}


def _wire(monkeypatch, explorer, pages):
    monkeypatch.setattr(explorer, "fetch_page_text_and_html", lambda url, **kw: pages.get(url, (None, None)))
    monkeypatch.setattr(explorer, "find_venue_links",
                        lambda html, base_url, limit=3: [(u, "Venue") for u in pages])
    monkeypatch.setattr(explorer, "find_abstract_links",
                        lambda html, base_url, limit=4: [(u, "Abstracts") for u in pages])


@pytest.mark.parametrize("real_identity", [False, True])
def test_abstract_and_venue_explorers_use_only_strong_same_site_pages(monkeypatch, real_identity):
    """Brief F4 item 3: a WEAK / foreign same-site page is never read for an abstract deadline or a venue
    (the gate is explorer._subpage_identity -> extractors.discovery.page_identity, as for pricing)."""
    from remediator import explorer
    base = "https://soc.example/events/spring-2027"
    sub = "https://soc.example/venue"
    text = "Venue: Foreign Hall, Paris. Abstract deadline: 1 March 2027. Call for abstracts open."
    _wire(monkeypatch, explorer, {sub: (text, _html("Autumn Congress 2028", text))})
    seen = []
    if not real_identity:
        monkeypatch.setattr(explorer, "_subpage_identity",
                            lambda row, url, html, txt, shell_titles=(): seen.append(url) or ("WEAK", "other_event_heading"))
    row = _explorer_row(base)
    trail = explorer.AuditTrail()
    assert explorer.explore_for_venue(row, "<html><body>nothing</body></html>", base, trail,
                                      explorer.ExploreBudget()) is None
    assert any(n.startswith("subpage_rejected: " + sub) for n in trail.notes)
    res = explorer.explore_for_abstract_status(row=row, page_text="Spring Meeting 2027",
                                               page_html="<html><body><a href='/venue'>x</a></body></html>",
                                               base_url=base, llm_call=lambda p: None)
    assert res.evidence_identity != "strong"
    assert any(n.startswith("subpage_rejected: " + sub) for n in res.audit_trail.notes)
    if not real_identity:
        assert sub in seen


# ---------------------------------------------------------------------------------------------- end to end, real database.py

def _e2e(monkeypatch, row_kw, gaps, fixers, contract="5", page="Venue: Leeds Town Hall, Leeds. Early bird fee GBP 100."):
    import database
    from test_database_fake import FakeSB
    row = _conf(source_id=5, event_format="in_person", start_date="2027-06-10", end_date="2027-06-11",
                conference_name="Spring Meeting 2027", **row_kw)
    fake = FakeSB({"scraper_sources": [{"id": 5, "society": "S", "source_name": "n"}], "conferences": [row],
                   "pricing_tiers": [], "data_quarantine": []})
    monkeypatch.setattr(database, "supabase", fake)
    monkeypatch.setattr(database, "_REPLACE_RPC", {}, raising=False)
    monkeypatch.setattr(database, "_SOURCE_FACTS", {}, raising=False)
    monkeypatch.setattr(runner, "_get_supabase", lambda: fake)
    monkeypatch.setenv(data_contract.ENV_SWITCH, contract)
    monkeypatch.setattr(_Cache, "get", lambda self, u: page)
    monkeypatch.setattr(runner, "_llm_call_factory", lambda: (lambda *a, **k: None))
    monkeypatch.setattr(runner, "PageCache", _Cache)
    monkeypatch.setattr(runner, "FIXERS", fixers)
    monkeypatch.setattr(runner, "EXPLORERS", {})
    monkeypatch.setattr(runner, "validate", lambda f, v: True)
    monkeypatch.setattr(runner, "detect_gaps_for_rows", lambda c, p: [(r, list(gaps)) for r in c])
    monkeypatch.setattr(runner, "get_promoted_patterns", lambda *a, **k: [])
    monkeypatch.setattr(runner, "close_render_browser", lambda: None)
    monkeypatch.setattr(runner, "write_report", lambda **k: "r.json")
    runner.remediate_source(5)
    return fake, fake.tables["conferences"][0]


def test_e2e_contract_on_fills_null_keeps_filled_and_records_the_method(monkeypatch):
    fixers = {"venue_name": _venue_fixer("Leeds Town Hall", "llm_strict"), "city": _venue_fixer("Leeds")}
    fake, stored = _e2e(monkeypatch, {"venue_name": None, "city": "Bradford"}, ("venue_name", "city"), fixers)
    assert stored["venue_name"] == "Leeds Town Hall" and stored["city"] == "Bradford"     # filled city untouched
    ev = stored["field_evidence"]["venue_name"]
    assert ev["method"] == "llm" and ev["identity"] == "own_page" and "Leeds Town Hall" in ev["text"]
    assert stored["remediation_attempted_at"]
    assert not [w for w in fake.writes("conferences", "update") if "city" in w[2]]


def test_e2e_contract_on_refuses_a_value_the_page_does_not_show(monkeypatch):
    fixers = {"venue_name": _venue_fixer("Imaginary Palace", "llm_strict")}
    fake, stored = _e2e(monkeypatch, {"venue_name": None}, ("venue_name",), fixers)
    assert stored["venue_name"] is None
    assert [q["reason_code"] for q in fake.tables["data_quarantine"]] == ["no_evidence"]


def test_e2e_contract_on_flagged_field_may_be_replaced(monkeypatch):
    import database
    from test_database_fake import FakeSB  # noqa: F401
    monkeypatch.setattr(database, "flagged_fields", lambda cid, days=30: {"venue_name"})
    fake, stored = _e2e(monkeypatch, {"venue_name": "Home | About | Contact"}, ("venue_name",),
                        {"venue_name": _venue_fixer("Leeds Town Hall")})
    assert stored["venue_name"] == "Leeds Town Hall"
    assert stored["field_evidence"]["venue_name"]["method"] == "remediator"


def test_e2e_contract_off_overwrites_with_a_plain_compare_and_swap(monkeypatch):
    fake, stored = _e2e(monkeypatch, {"venue_name": "Old hall"}, ("venue_name",),
                        {"venue_name": _venue_fixer("Leeds Town Hall")}, contract="")
    assert stored["venue_name"] == "Leeds Town Hall" and "field_evidence" not in stored
    assert fake.tables["data_quarantine"] == []
