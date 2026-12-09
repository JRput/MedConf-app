"""Brief F fix wave 1: integration gaps found after waves 1-2 (MISSION_BOARD_DATA_ACCURACY.md, items 1-9).

Offline: fake browser / fake Supabase only.
  1. API-fed detail without a browser (BaseExtractor.DETAIL_NAVIGATION)
  2. specialty v2 in llm_agent only for SPECIALTY_V2 extractors that returned no specialty
  3. organiser_name end to end (merge -> validator -> database.py, contract on and off)
  4. data_contract: remediator may set abstract_open on an empty row
  5. database.stamp_remediation_attempt (remediator side: test_remediator_contract.py)
  6. gated documents join the remediator corpus; venue LLM step reads main content only
  7. data_quarantine.row_id is text; tools/purge_quarantine.py
  9. listing-hash blind spot: a contract-on row whose listing hash is unchanged is re-read when 8 days old
"""
import copy
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

import data_contract as dc
import database
import llm_agent
import quarantine as Q
from evidence import EvidenceText as E
from extractors import EXTRACTOR_REGISTRY
from extractors.advance_he import AdvanceHeExtractor
from extractors.base import BaseExtractor
from test_database_contract import _env, conf_row, ctx as db_ctx, install, on as db_on, URL  # noqa: F401  (fixtures)
from test_database_fake import FakeSB
from test_scraper_contract import _detail, _one, _stored, on as scrape_on, stamp  # noqa: F401  (fixture)

HERE = Path(__file__).parent
TODAY = date(2026, 12, 8)


# ====================================================================================== 1. DETAIL_NAVIGATION
class _Page:
    url = "about:blank"

    def content(self):
        return "<html><body>left over from the previous event: Venue: Somewhere Else, Leeds</body></html>"


class _Browser:
    def __init__(self):
        self.page = _Page()
        self.navigated = []
        self.challenged_count = 0

    def navigate(self, url):
        self.navigated.append(url)

    def get_page_text(self):
        return "left over from the previous event"


class _Ext:
    DISCOVERY_ENABLED = True

    def __init__(self, detail, nav=None):
        self._detail = detail
        self.pages = []
        if nav is not None:
            self.DETAIL_NAVIGATION = nav

    def extract_detail(self, page, shell, llm_call):
        self.pages.append(page)
        return copy.deepcopy(self._detail)


def _agent(ext, contract=True):
    a = llm_agent.AgentLoop.__new__(llm_agent.AgentLoop)
    a.source = {"id": 53, "base_url": "https://www.advance-he.ac.uk"}
    a.browser, a.extractor, a.contract, a.ai_budget = _Browser(), ext, contract, None
    a._llm_call = lambda p: None
    a.guarded = []
    for name in ("_ensure_submission_info", "_discover_missing", "_drop_nav_venue"):
        setattr(a, name, (lambda n: lambda *args, **kw: a.guarded.append(n))(name))
    return a


SHELL = {"title": "GCPD 2027", "booking_url": "https://www.advance-he.ac.uk/events/gcpd", "start_date": "2027-02-01"}
DETAIL = {"conference_name": "GCPD 2027", "venue_name": "Hall", "city": "York",
          "_evidence_texts": [(SHELL["booking_url"], "own_page", "structured", "GCPD 2027 Venue: Hall York")]}


def test_default_navigates_and_only_advance_he_does_not():
    assert BaseExtractor.DETAIL_NAVIGATION is True
    assert AdvanceHeExtractor.DETAIL_NAVIGATION is False
    assert [i for i, cls in EXTRACTOR_REGISTRY.items() if cls.DETAIL_NAVIGATION is not True] == [53]


def test_api_fed_detail_never_navigates_and_reads_no_held_page():
    a = _agent(_Ext(DETAIL, nav=False))
    merged = a.extract_detail_for_shell(SHELL)
    assert a.browser.navigated == []                                  # the event page is never loaded
    assert "_page_html" not in merged and "_page_url" not in merged   # no held page: the corpus is _evidence_texts only
    assert merged["_evidence_texts"] == DETAIL["_evidence_texts"]
    assert a.guarded == []                                            # nav-venue guard / CfP fallback / discovery read the held page
    assert merged["venue_name"] == "Hall" and merged["source_url"] == SHELL["booking_url"]
    assert merged["_evidence_aware"] is False or "_evidence" in merged


def test_navigating_extractor_is_unchanged():
    a = _agent(_Ext(DETAIL))                                          # attribute absent -> default True
    merged = a.extract_detail_for_shell(SHELL)
    assert a.browser.navigated == [SHELL["booking_url"]]
    assert "_page_html" in merged
    assert sorted(a.guarded) == ["_discover_missing", "_drop_nav_venue", "_ensure_submission_info"]


def test_scraper_judges_a_non_navigating_read_by_the_extractor_result_not_the_browser_counter(scrape_on):
    def det(shell, agent):
        agent.browser.challenged_count += 1        # a stale / foreign challenge on the shared browser
        return {"_detail_failed": True, "conference_name": "BTOG", "booking_url": shell["booking_url"], "pricing_tiers": []}
    w, _, _ = _one(scrape_on, row=_stored(last_detail_at=stamp(-9)), detail=det, ext={"DETAIL_NAVIGATION": False})
    assert w.of("mark_detail_read")[0][1][1] == "failed"
    w, _, _ = _one(scrape_on, row=_stored(last_detail_at=stamp(-9)), detail=det)          # navigating: still blocked
    assert w.of("mark_detail_read")[0][1][1] == "blocked"


# ====================================================================================== 2. specialty v2
def _btog_agent(cls_name):
    cls = {c.__name__: c for c in EXTRACTOR_REGISTRY.values()}[cls_name]
    return _agent(cls.__new__(cls))


@pytest.mark.parametrize("cls,title,label", [
    ("BTOGExtractor", "25th BTOG Annual Conference 2027", "Oncology"),          # 1628: v2 alone says General Practice
    ("ESMOExtractor", "ESMO Gynaecological Cancers Congress 2027", "Oncology"),
    ("AACRExtractor", "AACR Pediatric Cancer Conference", "Oncology"),
    ("SamExtractor", "SAM Spring Meeting 2027", "Acute Medicine"),
])
def test_fixed_label_societies_keep_their_label(cls, title, label):
    from extractors.specialty_classifier import classify_specialty
    a = _btog_agent(cls)
    merged = {"conference_name": title, "specialty": label}
    a._contract_soft_fields(merged, {"specialty": label}, "<main><p>A one day annual conference for every delegate here.</p></main>")
    assert merged["specialty"] == label and "_specialty_v2" not in merged
    if cls == "BTOGExtractor":
        assert classify_specialty(title, "", v2=True) not in (None, "Oncology")       # the old behaviour WOULD have flipped it


def test_v2_applies_only_to_an_opted_in_extractor_that_returned_no_specialty():
    from extractors.specialty_classifier import classify_specialty
    title, html = "Advanced Life Support Course", "<main><p>A course for health professionals about life support skills.</p></main>"
    want = classify_specialty(title, llm_agent._main_content_text(html), v2=True)
    assert want
    on_cls = type("On", (), {"SPECIALTY_V2": True})()
    off_cls = type("Off", (), {"SPECIALTY_V2": False})()
    m = {"conference_name": title, "specialty": None}
    _agent(on_cls)._contract_soft_fields(m, {}, html)
    assert m["specialty"] == want and m["_specialty_v2"] is True
    m = {"conference_name": title, "specialty": "Cardiology"}                 # the extractor decided: untouched
    _agent(on_cls)._contract_soft_fields(m, {}, html)
    assert m["specialty"] == "Cardiology"
    m = {"conference_name": title, "specialty": None}                          # not opted in
    _agent(off_cls)._contract_soft_fields(m, {}, html)
    assert m["specialty"] is None
    m = {"conference_name": title, "specialty": None, "_specialty_authoritative": True}
    _agent(on_cls)._contract_soft_fields(m, {}, html)
    assert m["specialty"] is None


# ====================================================================================== 3. organiser_name
def _bsge_detail():
    from extractors.bsge import BsgeExtractor
    html = (HERE / "test_fixtures" / "bsge_rcog_world_congress_2027_2026-12-08.html").read_text()
    return BsgeExtractor({"id": 61, "source_name": "BSGE"}).detail_from_html(
        html, {"title": "RCOG World Congress 2027"}, lambda p: None)


@pytest.mark.parametrize("contract", [False, True])
def test_organiser_name_survives_the_merge(contract):
    detail = _bsge_detail()
    assert detail["organiser_name"] == "Royal College of Obstetricians and Gynaecologists"
    a = _agent(_Ext({}), contract=contract)
    merged = a._merge_shell_and_detail({"title": "RCOG World Congress 2027", "booking_url": "https://bsge.org.uk/e/2705"}, detail)
    assert merged["organiser_name"] == "Royal College of Obstetricians and Gynaecologists"


def _cleaned():
    import validator
    a = _agent(_Ext({}), contract=False)
    merged = a._merge_shell_and_detail({"title": "RCOG World Congress 2027", "booking_url": "https://bsge.org.uk/e/2705",
                                        "start_date": "2027-03-01"}, _bsge_detail())
    merged = {k: v for k, v in merged.items() if not k.startswith("_")}
    res = validator.validate_conference(merged)
    assert res["valid"], res["warnings"]
    return res["data"]


def _org_db(monkeypatch, **tables):
    sb = install(monkeypatch, **tables)
    monkeypatch.setattr(database, "_ORGANISER_COLUMN", {})
    return sb


def test_contract_off_insert_and_update_write_it_only_when_non_null(monkeypatch):
    sb = _org_db(monkeypatch)
    data = _cleaned()
    data["source_id"] = 99
    cid = database.insert_conference(dict(data))
    assert sb.tables["conferences"][0]["organiser_name"] == "Royal College of Obstetricians and Gynaecologists"
    database.update_conference(cid, {"organiser_name": None})                         # nothing named: no write at all
    assert not [w for w in sb.writes("conferences", "update")]
    database.update_conference(cid, {"organiser_name": "  RCOG  ", "city": "Kuala Lumpur"})
    assert sb.tables["conferences"][0]["organiser_name"] == "RCOG"
    sb2 = _org_db(monkeypatch)
    database.insert_conference({**{k: v for k, v in data.items()}, "organiser_name": None})
    assert "organiser_name" not in sb2.tables["conferences"][0]                       # a NULL is never sent


def test_without_the_column_the_key_is_stripped_not_sent(monkeypatch):
    sb = _org_db(monkeypatch)
    sb.missing_columns["conferences"] = {"organiser_name"}                             # migration not applied
    data = _cleaned()
    data["source_id"] = 99
    database.insert_conference(dict(data))
    assert "organiser_name" not in sb.tables["conferences"][0] and sb.tables["conferences"][0]["conference_name"]


def test_contract_on_insert_writes_it(monkeypatch, db_on):
    sb = _org_db(monkeypatch)
    database.insert_conference({"conference_name": "AKI Course 2027", "source_id": 14, "source_url": URL,
                                "event_type": "course", "start_date": "2027-03-10", "end_date": "2027-03-11",
                                "organiser_name": "Provascular GmbH"}, ctx=db_ctx())
    assert sb.tables["conferences"][0]["organiser_name"] == "Provascular GmbH"


# ====================================================================================== 4. abstract_open on an empty row
def test_contract_version_was_bumped():
    assert dc.CONTRACT_VERSION != "2026-12-08.1"


def _abs_ctx(page, writer="remediator"):
    return dc.ContractContext(5, writer, today=TODAY, corpus=[E("https://x.org/e", "own_page", "page", page)])


PAGE = "Spring Meeting 2027\nAbstract submission deadline: 14 January 2027\n"
EMPTY = {"id": 1, "conference_name": "Spring Meeting 2027", "start_date": "2027-03-10", "end_date": "2027-03-11",
         "event_format": "in_person", "abstract_open": False, "abstract_deadline": None, "abstract_deadline_note": None}


def test_remediator_may_set_abstract_status_on_an_empty_row():
    v = dc.check_conference({"abstract_open": True, "abstract_deadline": "2027-01-14"}, dict(EMPTY), _abs_ctx(PAGE))
    assert v.row["abstract_open"] is True and v.row["abstract_deadline"] == "2027-01-14"
    assert not [r for r in v.rejections if r.reason_code == dc.REMEDIATOR_OVERWRITE]


@pytest.mark.parametrize("stored", [
    {"abstract_open": True},                                                       # a real True
    {"abstract_open": False, "abstract_deadline": "2026-11-01"},                   # a False beside a deadline
    {"abstract_open": False, "abstract_deadline_note": "Closed"},                  # a False beside a note
])
def test_remediator_still_never_overwrites_a_real_abstract_value(stored):
    new = not stored["abstract_open"]                                              # a different answer than the stored one
    v = dc.check_conference({"abstract_open": new}, {**EMPTY, **stored}, _abs_ctx(PAGE))
    assert ("abstract_open", dc.REMEDIATOR_OVERWRITE) in {(r.field, r.reason_code) for r in v.rejections}


def test_the_scraper_was_never_affected():
    v = dc.check_conference({"abstract_open": True, "abstract_deadline": "2027-01-14"}, {**EMPTY, "abstract_open": True},
                            _abs_ctx(PAGE, writer="scraper"))
    assert not [r for r in v.rejections if r.reason_code == dc.REMEDIATOR_OVERWRITE]


def test_remediator_value_unset_helper_and_runner_gate():
    from remediator import runner
    assert dc.remediator_value_unset("abstract_open", EMPTY)
    assert not dc.remediator_value_unset("abstract_open", {"abstract_open": False, "abstract_deadline": "2027-01-14"})
    assert not dc.remediator_value_unset("venue_name", {"venue_name": "Hall"}) and dc.remediator_value_unset("city", {})
    value = {"abstract_open": True, "abstract_deadline": "2027-01-14"}
    assert runner._trim_abstract_value(dict(EMPTY), value, set()) == value             # open is no longer trimmed away
    assert runner._trim_abstract_value({**EMPTY, "abstract_deadline_note": "Closed"}, value, set()) == \
        {"abstract_deadline": "2027-01-14"}


# ====================================================================================== 5. stamp_remediation_attempt
def test_stamp_remediation_attempt_is_unconditional_bookkeeping(monkeypatch, db_on):
    sb = install(monkeypatch, conferences=[conf_row(remediation_attempted_at="2026-12-01T00:00:00+00:00")])
    sb.absent.add("data_quarantine")                       # no holding table, no ctx: still writes (no contract, no CAS)
    database.stamp_remediation_attempt(1)
    row = sb.tables["conferences"][0]
    assert row["remediation_attempted_at"] > "2026-12-01T00:00:00+00:00" and re.match(r"\d{4}-\d\d-\d\dT", row["remediation_attempted_at"])
    assert [(w[0], w[1], w[2]) for w in sb.log if w[0] == "update"] == [("update", "conferences", {"remediation_attempted_at": row["remediation_attempted_at"]})]
    assert all(w[1] != "data_quarantine" for w in sb.log)


# ====================================================================================== 6. documents in the corpus
DOC = "Spring Meeting 2027 registration fees\nDelegate £250\nTrainee £150\n"


def test_gated_document_used_for_tiers_is_recorded_and_rejected_ones_are_not(monkeypatch):
    from remediator import explorer as ex

    ex.DOCUMENT_TEXTS.clear()

    class B:
        fetches = 0

        def exhausted(self):
            return False

    row = {"conference_name": "Spring Meeting 2027", "start_date": "2027-03-10", "source_url": "https://x.org/events/spring-2027"}
    good, bad = "https://x.org/events/spring-2027/fees-2027.pdf", "https://x.org/events/spring-2027/fees-b-2027.pdf"
    texts = {bad: "Membership rates 2027 Full member £180 padding padding padding padding",
             good: DOC + "padding padding padding padding"}
    monkeypatch.setattr(ex, "_fetch_document_text", lambda u, t: texts[u])
    monkeypatch.setattr(ex, "_tiers_from_document_text",
                        lambda text, t: [{"tier_label": "Delegate", "price_gbp": 250, "currency": "GBP"}])
    html = f'<a href="{bad}">Registration fees</a><a href="{good}">Registration fees</a>'
    trail = ex.AuditTrail()
    got = ex._follow_fee_document(html, row["source_url"], B(), trail, row=row)
    assert got and got[1] == good
    assert ex.documents_used(trail) == {good: texts[good]}                   # the rejected document never lands
    assert bad not in ex.DOCUMENT_TEXTS
    assert ex.documents_used(ex.AuditTrail()) == {}


def test_pdf_only_fees_are_judged_on_the_document_text():
    tier = {"tier_label": "Delegate", "price_gbp": 250, "currency": "GBP", "evidence_url": "https://x.org/e",
            "evidence_identity": "own_page"}
    own = E("https://x.org/e", "own_page", "page", "Spring Meeting 2027. Fees are in the attached PDF.")
    doc = E("https://x.org/e/fees.pdf", "strong", "subpage", DOC)
    conf = {"conference_name": "Spring Meeting 2027", "start_date": "2027-03-10", "end_date": "2027-03-11"}
    no_doc = dc.check_tiers([dict(tier)], conf, dc.ContractContext(5, "remediator", today=TODAY, corpus=[own]))
    assert not no_doc.kept and no_doc.rejected[0][1] == dc.FEE_NO_EVIDENCE
    with_doc = dc.check_tiers([dict(tier)], conf, dc.ContractContext(5, "remediator", today=TODAY, corpus=[own, doc]))
    assert [k["price_gbp"] for k in with_doc.kept] == [250.0] or [k["price_gbp"] for k in with_doc.kept] == [250]


def test_runner_hands_the_used_document_to_the_contract_as_strong_subpage(monkeypatch):
    from test_remediator_contract import _DB, _run, SRC
    from test_runner_writes import _pricing_result
    from remediator import explorer as ex
    pdf = "https://e.org/x/fees.pdf"

    def explorer(**kw):
        ex.DOCUMENT_TEXTS[pdf] = DOC                                         # what _follow_fee_document records
        res = _pricing_result()
        res.audit_trail = SimpleNamespace(subpages_fetched=[], notes=[f"pdf_tiers: 2 from {pdf}"])
        return res

    db = _DB()
    _run(monkeypatch, db, gaps=("pricing",), explorers={"pricing": explorer})
    assert [(e.identity, e.kind, e.url) for e in db.inserts[0].ctx.corpus] == [("own_page", "page", SRC), ("strong", "subpage", pdf)]
    assert db.inserts[0].ctx.corpus[1].text == DOC


def test_runner_adds_no_document_when_none_was_used(monkeypatch):
    from test_remediator_contract import _DB, _run, SRC
    from test_runner_writes import _pricing_result
    db = _DB()
    _run(monkeypatch, db, gaps=("pricing",), explorers={"pricing": lambda **kw: _pricing_result()})
    assert [e.kind for e in db.inserts[0].ctx.corpus] == ["page"]


def test_venue_llm_step_sees_only_main_content():
    from remediator.fixers import venue
    page = ("Home\nUseful Information ASM Liverpool 2026\nCourses\n"
            "This one day course teaches ultrasound guided procedures to trainees and consultants across the region.\n"
            "Delegates will practise on models with expert faculty throughout the full day programme.\n")
    seen = []

    def llm(prompt):
        seen.append(prompt)
        return "Leeds Town Hall, Leeds"

    out = venue.fix_venue({"conference_name": "Ultrasound course"}, page, llm)
    assert out == ("Leeds Town Hall, Leeds", "llm_strict")
    assert "ASM Liverpool" not in seen[0] and "ultrasound guided procedures" in seen[0]
    seen.clear()
    assert venue.fix_venue({"conference_name": "x"}, "Home\nCourses\nUseful Information ASM Liverpool 2026\n", llm) == (None, None)
    assert seen == []                                                         # nothing but menu lines: the model is not asked


# ====================================================================================== 7. quarantine
def test_quarantine_row_id_is_text_and_sessions_carry_their_uuid(monkeypatch, db_on):
    uuid = "3f2b8c1e-9d4a-4c6e-8a51-0b7d2e9f4a10"
    sb = install(monkeypatch, conferences=[conf_row()],
                 course_sessions=[{"id": uuid, "course_id": 1, "start_date": "2027-03-10"}],
                 pricing_tiers=[{"id": 5, "conference_id": 1, "tier_label": "x", "price_gbp": 1, "currency": "GBP"}])
    database.delete_course_sessions(1, ctx=db_ctx())
    database.delete_pricing_tiers(1, ctx=db_ctx())
    cp = {c["table_name"]: c for c in sb.tables["data_quarantine"]}
    assert cp["course_sessions"]["row_id"] == uuid and cp["pricing_tiers"]["row_id"] == "5"
    assert Q.make_row(run_id="r", source_id=1, table_name="conferences", reason_code="x", writer="w", row_id=7)["row_id"] == "7"
    assert Q.make_row(run_id="r", source_id=1, table_name="conferences", reason_code="x", writer="w")["row_id"] is None


def test_migration_files_agree_on_a_text_row_id():
    root = HERE.parent / "supabase"
    for rel in ("migrations/20261208000000_data_accuracy.sql", "migrations/dry_run_20261208.sql"):
        text = (root / rel).read_text()
        assert re.search(r"^\s*row_id\s+text,", text, re.M) and not re.search(r"^\s*row_id\s+bigint", text, re.M), rel
    schema = (HERE.parent / "supabase_schema.sql").read_text()
    assert re.search(r"^\s*row_id\s+text,", schema, re.M) and not re.search(r"^\s*row_id\s+bigint", schema, re.M)
    assert "'data_quarantine' AND column_name='row_id') = 'text'" in (root / "migrations/20261208000000_data_accuracy_checks.txt").read_text()
    assert "3f2b8c1e-9d4a-4c6e-8a51-0b7d2e9f4a10" in (root / "migrations/dry_run_20261208.sql").read_text()


def _qrows():
    old = "2026-10-01T00:00:00+00:00"
    return [
        {"id": 1, "run_id": "a", "source_id": 14, "table_name": "conferences", "reason_code": "no_evidence",
         "expires_at": "2026-11-01T00:00:00+00:00", "restored_at": None},                    # past expiry
        {"id": 2, "run_id": "a", "source_id": 14, "table_name": "conferences", "reason_code": "no_evidence",
         "expires_at": "2027-01-01T00:00:00+00:00", "restored_at": None},                    # inside its 30 days
        {"id": 3, "run_id": "a", "source_id": 17, "table_name": "pricing_tiers", "reason_code": "replaced",
         "expires_at": "2027-01-01T00:00:00+00:00", "restored_at": "2026-11-01T00:00:00+00:00"},   # restored 37 days ago
        {"id": 4, "run_id": "a", "source_id": 17, "table_name": "pricing_tiers", "reason_code": "replaced",
         "expires_at": "2027-01-01T00:00:00+00:00", "restored_at": "2026-12-01T00:00:00+00:00"},   # restored 7 days ago
        {"id": 5, "run_id": "a", "source_id": 17, "table_name": "course_sessions", "reason_code": "replaced",
         "expires_at": old, "restored_at": old},                                              # both: counted once
    ]


def test_purge_quarantine_dry_run_then_apply():
    import datetime as dt
    from tools import purge_quarantine as P
    now = dt.datetime(2026, 12, 8, 12, 0, tzinfo=dt.timezone.utc)
    sb = FakeSB({"data_quarantine": _qrows()})
    res = P.purge(sb, apply=False, now=now)
    # fix wave 3 (LOW f): only copies past their own expires_at go - a copy restored 37 days ago (id 3) waits for its expiry
    assert res["selected"] == 2 and res["deleted"] == 0 and res["by_reason"] == {"no_evidence": 1, "replaced": 1}
    assert [r["id"] for r in sb.tables["data_quarantine"]] == [1, 2, 3, 4, 5] and not sb.writes()      # dry run: nothing written
    res = P.purge(sb, apply=True, now=now)
    assert res["deleted"] == 2
    assert [r["id"] for r in sb.tables["data_quarantine"]] == [2, 3, 4]                                 # the unexpired ones stay
    assert {w[1] for w in sb.writes()} == {"data_quarantine"} and {w[0] for w in sb.writes()} == {"delete"}
    assert P.purge(sb, apply=True, now=now)["selected"] == 0


def test_purge_quarantine_cli(monkeypatch, capsys):
    from tools import purge_quarantine as P
    sb = FakeSB({"data_quarantine": _qrows()})
    sb.tables["data_quarantine"][0]["expires_at"] = "2020-01-01T00:00:00+00:00"
    monkeypatch.setattr(database, "supabase", sb)
    Q._AVAILABLE.clear()
    assert P.main([]) == 0
    assert "DRY RUN" in capsys.readouterr().out and len(sb.tables["data_quarantine"]) == 5
    assert P.main(["--apply"]) == 0
    assert "deleted:" in capsys.readouterr().out and 1 not in [r["id"] for r in sb.tables["data_quarantine"]]


# ====================================================================================== 9. listing-hash blind spot
def test_a_contract_on_row_with_an_unchanged_listing_hash_is_re_read_after_8_days(scrape_on):
    row = _stored(last_detail_at=stamp(-8))                                       # listing hash matches the shell
    w, agent, s = _one(scrape_on, row=row, detail=_detail("https://btog.org/a"))
    assert agent.detailed == ["https://btog.org/a"] and w.of("mark_detail_read")[-1][1][:2] == (1628, "ok")
    assert s["status"] == "success"
