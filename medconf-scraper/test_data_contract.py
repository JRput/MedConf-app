"""Tests for data_contract.py (Brief F3: one rule set for every writer). Every rule has at least one test
built from a real incident named in the brief. Fixtures: test_fixtures/contract/ (production rows read
read-only 2026-12-08, trimmed public organiser pages, stored description texts; no personal data)."""
import json
import os
import re
from datetime import date

import pytest

import data_contract as dc
import fee_rules as fr
from evidence import EvidenceText as E

F = os.path.join(os.path.dirname(__file__), "test_fixtures", "contract")
TODAY = date(2026, 12, 8)
FX = json.load(open(os.path.join(F, "rows.json"), encoding="utf-8"))
ROW = {r["id"]: r for r in FX["rows"]}
TIERS = FX["tiers"]
DESC = json.load(open(os.path.join(F, "descriptions.json"), encoding="utf-8"))


def text(name):
    with open(os.path.join(F, name), encoding="utf-8") as fh:
        return fh.read()


def ctx(source_id=1, writer="scraper", corpus=(), **kw):
    return dc.ContractContext(source_id, writer, today=TODAY, corpus=list(corpus), **kw)


def own(name, url="https://example.org/event"):
    return E(url, "own_page", "page", text(name))


def codes(v):
    return {(r.field, r.reason_code) for r in v.rejections}


# =============================================================================== switch / context

@pytest.mark.parametrize("env,sid,expected", [
    (None, 14, False), ("", 14, False), ("all", 14, True), ("ALL", 999, True), ("14, 17,1", 17, True),
    ("14,17", 18, False), ("14,17", "14", True), ("14", None, False), ("14,", 14, True),
])
def test_contract_on(monkeypatch, env, sid, expected):
    if env is None:
        monkeypatch.delenv(dc.ENV_SWITCH, raising=False)
    else:
        monkeypatch.setenv(dc.ENV_SWITCH, env)
    assert dc.contract_on(sid) is expected


@pytest.mark.parametrize("env", ["x,14", "14;17", "14 17", "trial", ","])
def test_contract_on_malformed_switch_is_loud(monkeypatch, env):
    """Fix wave 3 LOW d: a malformed switch raises (and validate_switch fails the run) instead of silently meaning off.
    Before the fix "14;17" was simply off for every source and "x,14" was silently 14 only."""
    monkeypatch.setenv(dc.ENV_SWITCH, env)
    with pytest.raises(dc.SwitchMalformed):
        dc.contract_on(14)
    with pytest.raises(dc.SwitchMalformed):
        dc.validate_switch()


def test_contract_on_reads_env_every_call(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "5")
    assert dc.contract_on(5)
    monkeypatch.setenv(dc.ENV_SWITCH, "")
    assert not dc.contract_on(5)


def test_context_validates_writer_and_fails_closed_without_ctx():
    for w in ("scraper", "remediator", "refresh", "description_writer", "tool:repair_location"):
        dc.ContractContext(1, w)
    for w in ("", "tool:", "llm", None):
        with pytest.raises(ValueError):
            dc.ContractContext(1, w)
    with pytest.raises(TypeError):
        dc.check_conference({}, None, None)
    with pytest.raises(TypeError):
        dc.check_tiers([], {}, None)
    with pytest.raises(TypeError):
        dc.check_sessions([], {}, None)


def test_context_accepts_dict_corpus_and_iso_today():
    c = dc.ContractContext(1, "scraper", today="2026-12-08", corpus=[{"url": "u", "identity": "own_page", "text": "x"}])
    assert c.today == TODAY and c.page_read and isinstance(c.corpus[0], E)
    assert not dc.ContractContext(1, "scraper", corpus=[E("u", "strong", "subpage", "x")]).page_read


def test_reason_codes_registry():
    assert len(set(dc.ALL_REASON_CODES)) == len(dc.ALL_REASON_CODES)
    assert all(re.fullmatch(r"[a-z][a-z_]+", c) for c in dc.ALL_REASON_CODES)
    assert set(fr.FEE_REASON_CODES) <= set(dc.ALL_REASON_CODES)
    assert dc.CONTRACT_VERSION


def test_import_does_not_load_extractor_package_or_database():
    import subprocess
    import sys
    code = ("import sys, data_contract as dc; dc._classify({'conference_name':'MSc Public Health'}); "
            "print(sorted(m for m in ('database','extractors','supabase','httpx','playwright','logger') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=os.path.dirname(__file__) or ".")
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]"


# =============================================================================== titles / urls

def test_events_search_and_views_navigation_title_rejects_row():
    """BOPA 13: 60 'Events Search and Views Navigation' rows (deleted 2026-11-20)."""
    v = dc.check_conference({"conference_name": "Events Search and Views Navigation", "source_url": "https://x.org/e/1"},
                            None, ctx(13))
    assert v.reject_row and v.reject_reason == dc.TITLE_NAVIGATION
    for t in ("Upcoming Events", "Page 3 of 12", "Skip to main content", ""):
        assert dc.title_is_navigation(t), t
    for t in ("25th BTOG Annual Conference 2027", "Events in Cardiology 2027", "Navigation bronchoscopy course"):
        assert not dc.title_is_navigation(t), t


@pytest.mark.parametrize("url,code", [
    ("ftp://x.org/a", dc.URL_NOT_HTTP), ("javascript:void(0)", dc.URL_NOT_HTTP), ("www.x.org/register", dc.URL_NOT_HTTP),
    ("https://www.rcpsych.ac.uk/docs/default-source/cost-of-training-2024.pdf", dc.URL_DOCUMENT),
    ("https://btog.org/24th-btog-annual-conference-2026/", dc.URL_OTHER_EDITION),
    ("https://btog.org/archive/annual-conference/", dc.URL_OTHER_EDITION),
    ("https://btog.org/25th-btog-annual-conference-2027/", None),
])
def test_url_problem(url, code):
    assert dc.url_problem(url, ROW[1628]) == code


def test_booking_url_rules_keep_old_when_valid():
    old = dict(ROW[1628])
    v = dc.check_conference({"booking_url": "https://btog.org/wp-content/uploads/2026/btog-registration-form.pdf"}, old, ctx(14))
    assert (("booking_url", dc.URL_DOCUMENT)) in codes(v) and "booking_url" not in v.row      # old value stays
    v = dc.check_conference({"organiser_url": "https://btog.org/24th-btog-annual-conference-2026/"},
                            dict(old, organiser_url=None), ctx(14))
    assert v.row["organiser_url"] is None


# =============================================================================== dates

def test_date_not_iso_and_start_after_end():
    v = dc.check_conference({"start_date": "3 March 2027"}, dict(ROW[1628]), ctx(14))
    assert ("start_date", dc.DATE_NOT_ISO) in codes(v) and "start_date" not in v.row
    v = dc.check_conference({"end_date": "2027-03-01"}, dict(ROW[1628]), ctx(14))
    assert ("end_date", dc.DATE_START_AFTER_END) in codes(v) and "end_date" not in v.row


def test_date_window():
    v = dc.check_conference({"conference_name": "Spring Meeting", "source_url": "https://x.org/1",
                             "start_date": "2031-05-01", "end_date": "2031-05-02"}, None, ctx())
    assert {("start_date", dc.DATE_OUT_OF_WINDOW), ("end_date", dc.DATE_OUT_OF_WINDOW)} <= codes(v)
    assert v.row["start_date"] is None and not v.reject_row


def test_title_edition_year_must_match_start_year_esoc():
    """ESOC 2027 (BIASP source, row 2814) stored with a 2026 date must not keep it."""
    old = dict(ROW[2814])
    v = dc.check_conference({"start_date": "2026-05-19", "end_date": "2026-05-21"}, old, ctx(72))
    assert ("start_date", dc.DATE_TITLE_YEAR_MISMATCH) in codes(v)
    assert "start_date" not in v.row and "end_date" not in v.row      # the stored 2027 dates stay
    assert dc.edition_years("UKITE 2026") == {2026}
    assert dc.edition_years("Winter Meeting 2026/27") == {2026, 2027}
    assert dc.edition_years("MRCP PACES revision for 2027 exams") == set()
    assert dc.edition_years("NICE guidelines 2019 update course") == set()


def test_finished_event_not_inserted_except_on_demand():
    new = {"conference_name": "Autumn Study Day", "source_url": "https://x.org/2", "start_date": "2026-11-01"}
    v = dc.check_conference(new, None, ctx())
    assert v.reject_row and v.reject_reason == dc.DATE_FINISHED_ON_INSERT
    assert not dc.check_conference(dict(new, is_on_demand=True), None, ctx()).reject_row
    assert not dc.check_conference(new, {"conference_name": "Autumn Study Day"}, ctx()).reject_row   # an update


# =============================================================================== writer discipline

def test_only_the_description_writer_may_set_a_description():
    old = dict(ROW[1934])
    v = dc.check_conference({"description": "ATOM 2027 is a two-day meeting for oncology trainees covering contouring."}, old, ctx(12))
    assert ("description", dc.DESCRIPTION_WRONG_WRITER) in codes(v) and "description" not in v.row
    v = dc.check_conference({"description": None}, old, ctx(12, "tool:blank_junk"))   # nulling is not publishing
    assert v.row["description"] is None and ("description", dc.DESCRIPTION_WRONG_WRITER) not in codes(v)


def test_remediator_fills_only_null_or_flagged_fields():
    old = dict(ROW[1628])
    v = dc.check_conference({"venue_name": None}, old, ctx(14, "remediator"))      # nulling is overwriting too
    assert ("venue_name", dc.REMEDIATOR_OVERWRITE) in codes(v) and "venue_name" not in v.row
    v = dc.check_conference({"venue_name": "Edinburgh International Conference Centre"}, old, ctx(14, "remediator"))
    assert ("venue_name", dc.REMEDIATOR_OVERWRITE) in codes(v) and "venue_name" not in v.row
    v = dc.check_conference({"venue_name": "EICC Edinburgh"}, dict(old, venue_name=None), ctx(14, "remediator",
                            [own("btog_1628_page.txt", old["source_url"])]))
    assert v.row["venue_name"] == "EICC Edinburgh" and "venue_name" in v.evidence
    v = dc.check_conference({"venue_name": "EICC Edinburgh"}, dict(old, venue_name="Other"), ctx(14, "remediator",
                            [own("btog_1628_page.txt")], flagged={"venue_name"}))
    assert v.row["venue_name"] == "EICC Edinburgh"


def test_authoritative_fields_belong_to_the_extractor():
    old = dict(ROW[1628])
    v = dc.check_conference({"specialty": "Respiratory"}, old, ctx(14, "tool:retag", authoritative={"specialty"}))
    assert ("specialty", dc.AUTHORITATIVE_FIELD) in codes(v) and "specialty" not in v.row
    # RD2 rule A (owner 2026-12-11): specialty is fill-only - the extractor's authoritative value FILLS an empty one; a change
    # of a stored one is refused (test_rd2_specialty_fill_only.py)
    v = dc.check_conference({"specialty": "Respiratory"}, dict(old, specialty=None), ctx(14, "scraper", authoritative={"specialty"}))
    assert v.row["specialty"] == "Respiratory"


def test_field_policy_binds_every_writer():
    old = dict(ROW[1542])
    for w in ("scraper", "remediator", "tool:x"):
        v = dc.check_conference({}, old, ctx(29, w, field_policy={"venue_name": "not_published"}))
        assert v.row.get("venue_name") is None


# =============================================================================== fees

def _btog_ctx(**kw):
    return ctx(14, corpus=[own("btog_1628_page.txt", ROW[1628]["source_url"])], **kw)


def test_btog_1628_owner_ruling_keeps_the_five_ticket_prices():
    """Owner ruling 2026-12-09: the stored set keeps £600 full, £330 concession ('Student' as stored), £330 non-profit /
    patient group, £220 per day (a day registration is a ticket) and £360 +VAT per day industry (non-sponsor); the
    hotels, the £85 dinner (stored as 'per day Conference'), the £25 refund / admin charge and the £770 sponsor rate
    are refused."""
    stored = [t for t in TIERS if t["conference_id"] == 1628]
    assert len(stored) == 12
    v = dc.check_tiers(stored, ROW[1628], _btog_ctx())
    assert sorted((k["tier_label"], k["price_gbp"]) for k in v.kept) == [
        ("Full rate", 600.0), ("Non-profit and patient group rate", 330.0), ("Non-sponsors industry rate", 360.0),
        ("Per day charge", 220.0), ("Student", 330.0)]
    for k in v.kept:
        assert k["evidence_text"] and len(k["evidence_text"]) <= 200
        assert k["evidence_url"] == ROW[1628]["source_url"] and k["evidence_identity"] == "own_page"
        assert re.search(r"£\s?%d" % k["price_gbp"], k["evidence_text"])
    rej = {(t["tier_label"], t["price_gbp"]): c for t, c, _d in v.rejected}
    assert rej[("minute walk from the conference", 120.0)] == fr.FEE_HOTEL
    assert rej[("minute walk from the conference", 123.0)] == fr.FEE_HOTEL
    assert rej[("minute walk from the conference", 105.0)] == fr.FEE_HOTEL
    assert rej[("administration charge", 25.0)] == fr.FEE_REFUND_ADMIN
    assert rej[("Sponsor industry rate", 770.0)] == fr.FEE_SPONSOR
    assert rej[("per day Conference", 85.0)] == fr.FEE_SOCIAL             # the page says "Conference Dinner (all) £85"
    assert rej[("the annual conference", 25.0)] in (fr.FEE_NOT_TICKET_SECTION, fr.FEE_LABEL_NOT_TICKET,
                                                    fr.FEE_REFUND_ADMIN)
    assert len(v.rejected) == 7


def test_btog_1628_static_rule_keeps_the_per_day_ticket():
    """Owner ruling 2026-12-09 on the one-off clean-up (stored labels only, no page): 'Per day charge' £220 is BTOG's day
    registration and stays. Level 2: 'per day Conference' £85 (the dinner, mislabelled by the old parser) cannot be told
    apart from a day-conference ticket by its label alone, so the static rule keeps it; the next complete read replaces
    it (the page says 'Conference Dinner (all) £85', refused above). Junk with a telling label still goes statically."""
    stored = {(t["tier_label"], t["price_gbp"]): t for t in TIERS if t["conference_id"] == 1628}
    static = {k: dc.tier_static_reason(t, ROW[1628], ctx(14)) for k, t in stored.items()}
    for k in (("Per day charge", 220.0), ("Full rate", 600.0), ("Student", 330.0), ("Non-profit and patient group rate", 330.0),
              ("Non-sponsors industry rate", 360.0), ("per day Conference", 85.0)):
        assert static[k] is None, (k, static[k])
    assert static[("Sponsor industry rate", 770.0)][0] == fr.FEE_SPONSOR
    assert static[("administration charge", 25.0)][0] == fr.FEE_REFUND_ADMIN
    assert static[("minute walk from the conference", 120.0)][0] == fr.FEE_HOTEL


def test_esmo_io_883_grid_kept_with_correct_labels():
    sub = E(ROW[883]["source_url"] + "/registration", "strong", "subpage", text("esmo_io_2026_registration.txt"))
    parsed = fr.ticket_tiers_from_text(sub.text, conf=ROW[883])
    v = dc.check_tiers(parsed, ROW[883], ctx(17, corpus=[sub]))
    assert len(v.kept) == 27 and not v.rejected
    by = {k["tier_label"]: k for k in v.kept}
    assert by["ESMO Member · Early registration"]["price_gbp"] == 495.0          # NOT "Registration fee"
    assert by["ESMO Member Industry · Early registration"]["price_gbp"] == 780.0  # NOT "ESMO Member"
    assert by["ESMO Member · Early registration"]["early_bird_deadline"] == "2026-10-14"
    assert by["ESMO Member · Early registration"]["evidence_identity"] == "strong"


def test_esmo_io_883_stored_misaligned_set_rejected():
    sub = E(ROW[883]["source_url"] + "/registration", "strong", "subpage", text("esmo_io_2026_registration.txt"))
    stored = [t for t in TIERS if t["conference_id"] == 883]
    v = dc.check_tiers(stored, ROW[883], ctx(17, corpus=[sub]))
    assert v.kept == [] and len(v.rejected) == len(stored)
    assert {c for _t, c, _d in v.rejected} & {fr.GRID_LABEL_CONFLICT, dc.FEE_NO_EVIDENCE}


def test_misaligned_grid_metadata_rejected_even_with_evidence():
    sub = E("https://esmo.org/x/registration", "strong", "subpage", text("esmo_io_2026_registration.txt"))
    parsed = fr.ticket_tiers_from_text(sub.text, conf=ROW[883])
    for t in parsed:
        t[fr.GRID_ROWS] = 8                              # the parser saw 8 rows but emitted 9 row labels
    v = dc.check_tiers(parsed, ROW[883], ctx(17, corpus=[sub]))
    assert v.kept == [] and {c for _t, c, _d in v.rejected} == {fr.GRID_ROW_COUNT_MISMATCH}


def test_resus_centre_charge_dropped_and_field_policy_binding():
    """Resus 29: 'GBP 31.57 per candidate registration' is RCUK's charge to the CENTRE (10 live courses)."""
    page = own("resus_nlsr_page.txt", "https://www.resus.org.uk/training-courses/x")
    tier = {"tier_label": "Course fees are decided locally by the course centre; Resuscitation Council UK only charges "
                          "the course centre £31.57 per candidate registration", "price_gbp": 31.57, "currency": "GBP",
            "evidence_url": page.url, "evidence_identity": "own_page"}
    v = dc.check_tiers([tier], ROW[1542], ctx(29, corpus=[page]))
    assert v.kept == [] and v.rejected[0][1] == fr.FEE_CENTRE_CHARGE
    good = {"tier_label": "Course fee", "price_gbp": 150, "currency": "GBP"}
    for w in ("scraper", "remediator", "refresh", "tool:repair"):
        v = dc.check_tiers([good], ROW[1542], ctx(29, w, corpus=[E("u", "own_page", "page", "Course fee: £150")],
                                                  field_policy={"pricing": "centre_set_no_candidate_fee"}))
        assert v.kept == [] and v.rejected[0][1] == dc.FEE_POLICY


def test_plain_one_price_event_kept_rcgp_1654():
    stored = [{"tier_label": "Standard", "price_gbp": 175.0, "currency": "GBP",
               "evidence_url": ROW[1654]["source_url"], "evidence_identity": "own_page"}]
    v = dc.check_tiers(stored, ROW[1654], ctx(1, corpus=[own("rcgp_1654_page.txt", ROW[1654]["source_url"])]))
    assert [(k["tier_label"], k["price_gbp"]) for k in v.kept] == [("Standard", 175.0)]
    assert "£175" in v.kept[0]["evidence_text"]


def test_fee_currency_amount_provenance_and_evidence():
    page = [E("u", "own_page", "page", "Registration fees\nDelegate\t£250")]
    conf = {"conference_name": "Spring Meeting 2027", "start_date": "2027-04-01"}
    v = dc.check_tiers([
        {"tier_label": "Delegate", "price_gbp": 250, "currency": None},
        {"tier_label": "Delegate", "price_gbp": 250, "currency": "GBP", "evidence_identity": "legacy"},
        {"tier_label": "Delegate", "price_gbp": 0.5, "currency": "GBP"},
        {"tier_label": "Delegate", "price_gbp": 90000, "currency": "GBP"},
        {"tier_label": "Delegate", "price_gbp": 275, "currency": "GBP"},
        {"tier_label": "Delegate", "price_gbp": 250, "currency": "GBP", "early_bird_deadline": "2027-02-01"},
    ], conf, ctx(1, corpus=page))
    got = [c for _t, c, _d in v.rejected]
    assert got == [dc.FEE_NO_CURRENCY, dc.FEE_NO_PROVENANCE, dc.FEE_AMOUNT_IMPLAUSIBLE, dc.FEE_AMOUNT_IMPLAUSIBLE,
                   dc.FEE_NO_EVIDENCE]
    assert len(v.kept) == 1 and v.kept[0]["early_bird_deadline"] is None
    assert v.field_rejections[0][2] == dc.EARLY_BIRD_NO_EVIDENCE


def test_fee_in_non_fee_section_and_after_start_deadline():
    page = [E("u", "own_page", "page", "Hotels\nStandard room\t£140\nRegistration fees\nEarly bird delegate until 1 March 2027\t£200")]
    conf = {"conference_name": "Spring Meeting 2027", "start_date": "2027-02-01"}
    v = dc.check_tiers([{"tier_label": "Standard", "price_gbp": 140, "currency": "GBP"},
                        {"tier_label": "Early bird delegate", "price_gbp": 200, "currency": "GBP", "early_bird_deadline": "2027-03-01"}],
                       conf, ctx(1, corpus=page))
    assert [c for _t, c, _d in v.rejected] == [fr.FEE_NOT_TICKET_SECTION]
    assert v.kept[0]["early_bird_deadline"] is None and v.field_rejections[0][2] == dc.EARLY_BIRD_AFTER_START


# =============================================================================== evidence fields

def test_atom_1934_footer_place_and_unlabelled_cpd_rejected():
    """ATOM 2027 (row 1934): stored RCR address / London come from the page footer; the event is in Bristol.
    cpd_points 10 has no CPD figure on the page (the '10' is the date).
    OR-TA (owner rule 2026-12-10): missing evidence alone no longer removes a stored value - the unlabelled CPD stays, flagged.
    The footer address goes by the footer rule (LOCATION_FOOTER_ADDRESS) once the page's main content is known (production
    builds it from the HTML); from this plain-text fixture (main unknown) it cannot be told from the page, so it stays flagged."""
    old = dict(ROW[1934])
    c = ctx(12, corpus=[own("atom_1934_page.txt", old["source_url"])])
    v = dc.check_conference({}, old, c)
    assert not ({("venue_name", dc.NO_EVIDENCE), ("city", dc.NO_EVIDENCE), ("cpd_points", dc.NO_EVIDENCE)} & codes(v))
    assert not {"venue_name", "city", "cpd_points"} & set(v.row)                      # stored values stay unchanged
    assert {r.field for r in v.flags} == {"venue_name", "city", "cpd_points"}
    e = c.corpus[0]
    main = e.text[:e.text.index("Log in to Register")]                               # the footer address block is chrome
    v = dc.check_conference({}, old, ctx(12, corpus=[E(e.url, e.identity, e.kind, e.text, e.headings, main)]))
    assert {("venue_name", dc.LOCATION_FOOTER_ADDRESS), ("city", dc.LOCATION_FOOTER_ADDRESS)} <= codes(v)
    assert v.row["venue_name"] is None and v.row["city"] is None and "cpd_points" not in v.row
    v = dc.check_conference({"city": "Bristol"}, old, c)
    assert "city" in v.evidence and v.row["city"] == "Bristol"
    assert set(v.evidence["city"]) == {"text", "url", "identity", "method", "at"}


def test_linc_3319_stored_city_contradicts_own_page():
    old = dict(ROW[3319])
    v = dc.check_conference({}, old, ctx(117, corpus=[own("linc_3319_page.txt", old["source_url"])]))
    # OR-FW5 (owner rule 2026-12-10): "Book online for this event" is no statement that the event is online, so rule (e) no
    # longer removes the stored city; the page does not confirm it -> kept, flagged (with the stored 'online')
    assert "city" not in v.row and {"city", "event_format"} <= {r.field for r in v.flags}
    v = dc.check_conference({"city": "Liverpool", "event_format": "in_person"}, dict(old, city=None), ctx(117,
                            corpus=[own("linc_3319_page.txt", old["source_url"])]))
    assert ("city", dc.NO_EVIDENCE) in codes(v) and v.row["city"] is None


def test_kept_fields_are_not_rejudged_without_a_page_read():
    old = dict(ROW[1934])
    v = dc.check_conference({"description": None}, old, ctx(12, "tool:x"))
    assert "venue_name" not in v.row and "city" not in v.row


def test_new_values_need_evidence_even_without_a_page():
    v = dc.check_conference({"venue_name": "Hilton Metropole"}, dict(ROW[1934], venue_name=None), ctx(12, "tool:x"))
    assert v.row["venue_name"] is None and ("venue_name", dc.NO_EVIDENCE) in codes(v)


def test_null_never_needs_evidence():
    v = dc.check_conference({"venue_name": None, "city": None, "cpd_points": None, "abstract_deadline": None},
                            dict(ROW[1934]), ctx(12, "tool:x"))
    assert not any(r.reason_code == dc.NO_EVIDENCE for r in v.rejections)


def test_venue_evidence_keep_old_when_old_is_evidenced():
    old = dict(ROW[1628])
    v = dc.check_conference({"venue_name": "Edinburgh Corn Exchange"}, old, _btog_ctx())
    assert ("venue_name", dc.NO_EVIDENCE) in codes(v) and "venue_name" not in v.row       # EICC Edinburgh stays


# =============================================================================== abstracts

def test_aacr_sitewide_abstract_deadline_rejected():
    """AACR 18: 2026-12-07 stored on 21+ events (incl. Early Onset Cancers, which starts 2027-12-05)."""
    old = dict(ROW[949], abstract_open=True)
    facts = {"abstract_deadline_counts": {"2026-12-07": FX["aacr_sitewide_2026_12_07_count"]}}
    v = dc.check_conference({}, old, ctx(18, corpus=[own("aacr_io_2027_page.txt", old["source_url"])], source_facts=facts))
    assert ("abstract_deadline", dc.ABSTRACT_SITEWIDE) in codes(v) and v.row["abstract_deadline"] is None
    assert v.row["abstract_open"] is False
    page = E(old["source_url"], "own_page", "page", "AACR IO 2027\nAbstract submission deadline: December 7, 2026")
    v = dc.check_conference({}, old, ctx(18, corpus=[page], source_facts=facts))
    assert "abstract_deadline" not in v.row and "abstract_deadline" in v.evidence


def test_abstract_deadline_after_start_rejected():
    v = dc.check_conference({"abstract_deadline": "2027-04-01"}, dict(ROW[1628], abstract_deadline=None), ctx(14))
    assert ("abstract_deadline", dc.ABSTRACT_AFTER_START) in codes(v) and v.row["abstract_deadline"] is None


# =============================================================================== cpd

def test_cpd_out_of_range():
    old = dict(ROW[1934])                         # 2 days -> at most 20 points
    v = dc.check_conference({"cpd_points": 25}, old, ctx(12))
    assert ("cpd_points", dc.CPD_OUT_OF_RANGE) in codes(v)
    v = dc.check_conference({"cpd_points": 0}, dict(old, cpd_points=None), ctx(12))
    assert ("cpd_points", dc.CPD_OUT_OF_RANGE) in codes(v)
    page = E("u", "own_page", "page", "This meeting is approved for 12 CPD credits.")
    v = dc.check_conference({"cpd_points": 12}, dict(old, cpd_points=None), ctx(12, corpus=[page]))
    assert v.row["cpd_points"] == 12 and "cpd_points" in v.evidence
    strong = E("u2", "strong", "subpage", "This meeting is approved for 12 CPD credits.")
    v = dc.check_conference({"cpd_points": 12}, dict(old, cpd_points=None), ctx(12, corpus=[strong]))
    assert v.row["cpd_points"] is None                     # CPD only from the event's own page


# =============================================================================== location / format

def test_rcpch_location_online_label_marker_venue():
    """RCPCH 31 (row 3621): venue 'Location Online' with format in_person."""
    old = dict(ROW[3621])
    v = dc.check_conference({}, old, ctx(31))
    assert v.row["venue_name"] is None and v.row["event_format"] == "online"
    assert {("venue_name", dc.LOCATION_MARKER_VENUE), ("event_format", dc.LOCATION_FORMAT_FROM_TEXT)} <= codes(v)


def test_online_event_has_no_physical_place():
    old = {"conference_name": "Advisory Appointments Committee (AAC) Training Days - online", "event_format": "online",
           "venue_name": None, "city": "London", "start_date": "2027-03-10", "end_date": "2027-10-13"}   # row 2997
    v = dc.check_conference({}, old, ctx(31))
    assert v.row["city"] is None and ("city", dc.LOCATION_ONLINE_WITH_VENUE) in codes(v)


def test_new_evidenced_venue_beats_stale_online_format():
    old = dict(ROW[3319], city=None)
    page = E(old["source_url"], "own_page", "page", "LINC 2027 takes place 26-28 January 2027\nVenue: Leipzig Trade Fair, Leipzig")
    v = dc.check_conference({"venue_name": "Leipzig Trade Fair", "city": "Leipzig"}, old, ctx(117, corpus=[page]))
    # RD2 rule F (owner reading, RD6): a stored 'online' beside an evidenced venue is never blanked and never turned
    # 'hybrid' without THIS read saying online/hybrid - the format is kept and flagged
    assert v.row["venue_name"] == "Leipzig Trade Fair" and "event_format" not in v.row
    assert "event_format" in {r.field for r in v.flags}


def test_ils_local_centres_course_carries_no_online_date_or_city():
    """Resus ILS 1542 stored 'Online'; e-ILS 1540 / PILS 1555 stored 'Barnsley' - local-centre courses."""
    ils = dict(ROW[1542], event_format="online", start_date="2026-12-10")
    v = dc.check_conference({}, ils, ctx(29, corpus=[own("resus_nlsr_page.txt")]))
    # RD2 rule F: the stored format is never blanked - kept, flagged
    assert "event_format" not in v.row and v.row["start_date"] is None
    assert "event_format" in {r.field for r in v.flags} and ("start_date", dc.COURSE_CARRY_IN) in codes(v)
    eils = dict(ROW[1540])
    v = dc.check_conference({}, eils, ctx(29))
    assert v.row["city"] is None and v.row["venue_name"] is None and ("city", dc.COURSE_CARRY_IN) in codes(v)
    assert "event_format" not in v.row                          # 'hybrid' is not a carry-in


def test_ils_online_with_in_person_sessions_and_multi_city_parent():
    """ILSi 1548: sessions in Romford, Birmingham, Manchester ... -> no single parent venue; never 'online'."""
    old = dict(ROW[1548], event_format="online")
    sessions = FX["sessions_1548"]
    v = dc.check_conference({}, old, ctx(29, sessions=sessions))
    assert ("venue_name", dc.COURSE_MULTI_CITY_PARENT) in codes(v) and v.row["venue_name"] is None
    # RD2 rule F: the stored 'online' is never blanked - kept, flagged
    assert "event_format" not in v.row and "event_format" in {r.field for r in v.flags}


# =============================================================================== descriptions

def _dw(row, desc, **kw):
    return dc.check_conference({"description": desc}, dict(row, description=None), ctx(row.get("source_id") or 1,
                               "description_writer", **kw))


@pytest.mark.parametrize("key", ["ukite_3195", "esoc_biasp_2814", "bia_ics_vat_4111", "esmo_marketing_881"])
def test_incident_descriptions_refused(key):
    r = DESC[key]
    v = _dw(r, r["description"])
    assert v.row["description"] is None
    assert {x.reason_code for x in v.rejections if x.field == "description"} & {
        dc.DESCRIPTION_QUALITY, dc.DESCRIPTION_BOILERPLATE, dc.DESCRIPTION_NOT_DESCRIBING}


def test_ukite_2025_text_reason_is_wrong_edition():
    v = _dw(DESC["ukite_3195"], DESC["ukite_3195"]["description"])
    r = [x for x in v.rejections if x.field == "description"][0]
    assert r.reason_code == dc.DESCRIPTION_QUALITY and r.detail.startswith("wrong_edition")


def test_esmo_marketing_sentence_is_boilerplate():
    v = _dw(DESC["esmo_marketing_881"], DESC["esmo_marketing_881"]["description"])
    assert [x.reason_code for x in v.rejections if x.field == "description"] == [dc.DESCRIPTION_BOILERPLATE]


def test_row_1654_date_and_venue_only_description_gap():
    """describes_event passes this; describes_event_strict closes the gap."""
    import description_quality as dq
    r = ROW[1654]
    assert dq.describes_event(r["description"], r).ok
    res = dc.describes_event_strict(r["description"], r)
    assert not res.ok and res.reason == "venue_or_date_only"
    v = _dw(r, r["description"])
    assert ("description", dc.DESCRIPTION_NOT_DESCRIBING) in codes(v)


@pytest.mark.parametrize("rid", [883, 3319, 1934, 3653])
def test_real_descriptions_that_describe_still_pass(rid):
    r = ROW[rid]
    assert dc.describes_event_strict(r["description"], r).ok
    v = _dw(r, r["description"])
    assert v.row["description"] == r["description"], codes(v)


def test_description_strict_examples():
    row = {"conference_name": "Paediatric Asthma Update", "city": "Leeds"}
    assert not dc.describes_event_strict("The course takes place online on 12 January 2027.", row).ok
    assert dc.describes_event_strict("A one-day course on inhaler technique, biologics and acute asthma care in children, "
                                     "held in Leeds on 12 January 2027.", row).ok


# =============================================================================== classification

def test_classification_recomputed_every_write():
    v = dc.check_conference({"conference_name": "MSc Public Health (part-time)", "source_url": "https://u.ac.uk/msc",
                             "start_date": "2027-09-20", "event_type": "course"}, None, ctx())
    assert v.row["event_type"] == "degree" and v.classification["is_degree"]
    assert ("event_type", dc.CLASSIFICATION_RECOMPUTED) in codes(v)
    v = dc.check_conference({}, {"conference_name": "Faculty Christmas Lunch 2026", "start_date": "2026-12-15"}, ctx())
    assert v.row["is_non_clinical"] is True and v.classification == {"is_non_clinical": True, "is_degree": False}
    v = dc.check_conference({}, dict(ROW[1628]), ctx(14))
    assert v.row["is_non_clinical"] is False


# =============================================================================== sessions

def test_check_sessions_rules():
    conf = {"conference_name": "Course", "event_type": "course", "schedule_type": "sessions"}
    sessions = [
        {"start_date": "2027-01-08", "end_date": "2027-01-08", "city": "Manchester"},
        {"start_date": "08/01/2027"},
        {"start_date": "2027-01-10", "end_date": "2027-01-08"},
        {"start_date": "2032-01-10"},
        {"start_date": "2026-11-01", "end_date": "2026-11-02"},
        {"start_date": "2027-02-01", "booking_url": "https://x.org/form.pdf"},
    ]
    v = dc.check_sessions(sessions, conf, ctx(29))
    assert [c for _s, c, _d in v.rejected] == [dc.SESSION_DATE_NOT_ISO, dc.SESSION_START_AFTER_END,
                                                dc.SESSION_OUT_OF_WINDOW, dc.SESSION_FINISHED]
    assert len(v.kept) == 2 and v.kept[1]["booking_url"] is None


def test_sessions_inside_window_and_none_for_local_centres():
    conf = {"conference_name": "Congress 2027", "event_type": "conference", "start_date": "2027-03-03", "end_date": "2027-03-05"}
    v = dc.check_sessions([{"start_date": "2027-03-04"}, {"start_date": "2027-04-01"}], conf, ctx())
    assert len(v.kept) == 1 and v.rejected[0][1] == dc.SESSION_OUTSIDE_COURSE_WINDOW
    v = dc.check_sessions([{"start_date": "2027-03-04"}], dict(ROW[1542]), ctx(29))
    assert v.kept == [] and v.rejected[0][1] == dc.COURSE_CARRY_IN


def test_sessions_1548_real_rows_kept():
    v = dc.check_sessions(FX["sessions_1548"], dict(ROW[1548]), ctx(29))
    assert len(v.kept) == len(FX["sessions_1548"]) and not v.rejected
