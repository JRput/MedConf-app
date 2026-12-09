"""Brief F fix wave 7: review V4's NEW-H1 and three fee-rule false refusals (MISSION_BOARD_DATA_ACCURACY.md, V4 log entry).

NEW-H1: an empty parse on a page that identifies the event removed every stored tier whose evidence lives on a fee SUB-PAGE
that was not read tonight (`stored_tier_unevidenced`), against replace_pricing_tiers' own promise "never tier-less because our
read missed the evidence". Now a stored tier is judged unevidenced only when the page it was evidenced on was read tonight;
ESMO / AACR / ACEP and discovery also say when their fee page was not read (`_walk_incomplete` -> static purge only).
Each test failed on f9670b2 (the run against a tree rebuilt from the dated backups is recorded in the FW7 report), except the
guards marked "guard" that pin behaviour which must not move. Nothing here touches the network or a real database.
FW8 owner rule 2026-12-09 supersedes the stored-tier expectations here (stored tiers are never removed because a run could not
confirm them; only a COMPLETE read replaces them): the tests that asserted a removal now assert the new rule (comments "FW8").
"""
from __future__ import annotations

import copy

import pytest

import data_contract as dc
import database
import evidence
import fee_rules
from evidence import EvidenceText as E
from test_fw5_review_fixes import ABOUT, URL, ctx, install, on, row, tier  # noqa: F401 (fixture)
from test_scraper_contract import _detail, _one, _stored, stamp

# ============================================================================================ NEW-H1: the reviewer's probe
EV = "https://www.esmo.org/meeting-calendar/esmo-breast-cancer-2027"
REG = EV + "/registration"
ESMO_ROW = dict(id=2082, source_id=17, conference_name="ESMO Breast Cancer Annual Congress 2027", source_url=EV,
                start_date="2027-05-12", end_date="2027-05-14")
EVENT_PAGE = "ESMO Breast Cancer Annual Congress 2027\n" + ABOUT + "\nVenue: Messe Berlin, Berlin\nRegister now"
REG_PAGE_OTHER = "Registration fees\nESMO Member\t€550\t€650\nNon-member\t€750\t€850"


def _esmo_stored():
    return [dict(tier("ESMO Member · Early registration", 500, "EUR", evidence_url=REG, evidence_identity="strong"),
                 id=1, conference_id=2082),
            dict(tier("Non-member · Early registration", 700, "EUR", evidence_url=REG, evidence_identity="strong"),
                 id=2, conference_id=2082)]


def _run(monkeypatch, corpus, stored=None, proposals=(), conf=None, **kw):
    r = row(**(conf or ESMO_ROW))
    sb = install(monkeypatch, conferences=[r], pricing_tiers=copy.deepcopy(stored if stored is not None else _esmo_stored()),
                 data_quarantine=[])
    kw.setdefault("purge_only", not proposals)
    database.replace_pricing_tiers(r["id"], list(proposals), ctx=ctx(r["source_id"], corpus=corpus), conf=r, **kw)
    kept = sorted(t["tier_label"] for t in sb.tables["pricing_tiers"])
    gone = {q["old_value"]["tier_label"]: q["reason_code"] for q in sb.tables["data_quarantine"] if q["old_value"]}
    return kept, gone


def test_h1_probe_fee_subpage_not_read_tonight_keeps_the_stored_tiers(monkeypatch, on):
    """V4 probe: tonight's corpus is the event page only (it identifies the event); the tiers live on /registration, which
    was not read -> both tiers KEPT, nothing quarantined (f9670b2: both removed as stored_tier_unevidenced)."""
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", EVENT_PAGE)])
    assert kept == ["ESMO Member · Early registration", "Non-member · Early registration"] and gone == {}


def test_h1_probe_fee_subpage_read_without_the_tiers_removes_them(monkeypatch, on):
    """FW8 owner rule 2026-12-09: /registration WAS read tonight and no longer shows those prices, but the parse proposed
    nothing (purge_only) -> nothing is replaced: both stay, flagged `stored_tiers_kept_unconfirmed` (was: both removed as
    stored_tier_unevidenced). A complete read WITH tonight's rates replaces them (test_h1_url_match_* below)."""
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", EVENT_PAGE), E(REG, "strong", "subpage", REG_PAGE_OTHER)])
    assert kept == ["ESMO Member · Early registration", "Non-member · Early registration"] and gone == {}
    assert database.contract_stats()[17][database.STORED_TIERS_KEPT_UNCONFIRMED] == 1


@pytest.mark.parametrize("read_url", [REG + "/", "http://esmo.org/meeting-calendar/ESMO-Breast-Cancer-2027/registration#fees"])
def test_h1_url_match_ignores_www_scheme_trailing_slash_case_and_fragment(monkeypatch, on, read_url):
    """guard: the same page under another spelling (landed URL with/without www., a trailing slash, a #fragment) counts as
    read. FW8 owner rule 2026-12-09: so the read is COMPLETE and tonight's rates from it replace the stored ones
    (replaced_by_contract; was: an empty parse removed them as stored_tier_unevidenced)."""
    fresh = [tier("ESMO Member", 550, "EUR", evidence_url=read_url, evidence_identity="strong")]
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", EVENT_PAGE), E(read_url, "strong", "subpage", REG_PAGE_OTHER)],
                      proposals=fresh, purge_only=False)
    assert kept == ["ESMO Member"] and set(gone.values()) == {database.REPLACED_BY_CONTRACT}


def test_h1_a_different_query_is_a_different_page(monkeypatch, on):
    """Tiers evidenced on '?tab=fees' are not judged by a read of the bare event page (f9670b2: removed)."""
    stored = [dict(tier("Delegate", 450, "EUR", evidence_url=EV + "?tab=fees", evidence_identity="strong"),
                   id=1, conference_id=2082)]
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", EVENT_PAGE)], stored=stored)
    assert kept == ["Delegate"] and gone == {}


def test_h1_own_page_tier_is_judged_under_the_landed_url(monkeypatch, on):
    """guard: a tier evidenced on the event's own page (source_url) is judged when tonight's own page was read under the URL
    it landed on (redirect): the page does not show it -> it goes."""
    stored = [dict(tier("Delegate", 450, "EUR", evidence_url=EV), id=1, conference_id=2082)]
    landed = "https://www.esmo.org/meeting-calendar/esmo-breast-cancer-congress-2027"
    # FW8 owner rule 2026-12-09: the landed read counts as the stored tier's page, so a complete read with tonight's rate
    # replaces it (replaced_by_contract; was: an empty parse removed it as stored_tier_unevidenced)
    page = EVENT_PAGE + "\nRegistration fees\nDelegate: €480"
    kept, gone = _run(monkeypatch, [E(landed, "own_page", "page", page)], stored=stored,
                      proposals=[tier("Delegate", 480, "EUR", evidence_url=landed)], purge_only=False)
    assert kept == ["Delegate"] and gone == {"Delegate": database.REPLACED_BY_CONTRACT}


def test_h1_a_dropped_or_weak_page_is_not_a_read(monkeypatch, on):
    """A captured page the identity gate dropped never enters the corpus as own_page / strong: not a read -> kept
    (f9670b2: removed)."""
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", EVENT_PAGE), E(REG, "weak", "subpage", REG_PAGE_OTHER)])
    assert len(kept) == 2 and gone == {}


# -------------------------------------------------------------------------------------------- legacy (no evidence_url)
LEGACY = [{"id": 7, "conference_id": 2082, "tier_label": "Delegate", "price_gbp": 250, "currency": "EUR"}]


def test_h1_legacy_tier_is_judged_only_with_the_own_page_read_and_a_complete_fee_walk(monkeypatch, on):
    """guard: a legacy tier (no evidence_url) counts as read when the own page was read and the fee walk was complete.
    FW8 owner rule 2026-12-09: read + complete + tonight's rate -> replaced (was: an empty parse removed it as
    stored_tier_unevidenced); the same read with an incomplete fee walk keeps it and writes nothing new."""
    own = [E(EV, "own_page", "page", EVENT_PAGE + "\nRegistration fees\nDelegate: €260")]
    fresh = [tier("Delegate", 260, "EUR", evidence_url=EV)]
    kept, gone = _run(monkeypatch, own, stored=LEGACY, proposals=fresh, purge_only=False)          # complete -> replaced
    assert kept == ["Delegate"] and gone == {"Delegate": database.REPLACED_BY_CONTRACT}
    kept, gone = _run(monkeypatch, own, stored=LEGACY, proposals=fresh, purge_only=False, partial_read=True)
    assert kept == ["Delegate"] and gone == {}                                                     # incomplete -> kept


def test_h1_legacy_tier_with_nothing_read_tonight_stays(monkeypatch, on):
    """Non-purge empty path (every proposal refused) and no own page in tonight's corpus: nothing was re-read, the legacy tier
    stays (f9670b2: removed as 'no provenance')."""
    kept, gone = _run(monkeypatch, [], stored=LEGACY, proposals=[tier("Delegate", 260, "EUR")], purge_only=False)
    assert kept == ["Delegate"] and gone == {}


# -------------------------------------------------------------------------------------------- non-empty / twin path
def test_h1_twin_of_an_evidence_miss_proposal_stays_when_its_page_was_not_read(monkeypatch, on):
    """The parse keeps one new tier; a proposal identical to a stored /registration tier is refused for an evidence miss.
    /registration was not read tonight -> the stored twin is unread, not unevidenced: kept (f9670b2: removed)."""
    stored = _esmo_stored()[:1]
    proposals = [tier("Trainee", 120, "EUR", evidence_url=EV),
                 tier("ESMO Member · Early registration", 500, "EUR", evidence_url=EV)]
    page = EVENT_PAGE + "\nRegistration fees\nTrainee: €120"
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", page)], stored=stored, proposals=proposals, purge_only=False)
    # FW8 owner rule 2026-12-09: an evidence-miss refusal (the check was unsure) keeps the stored set UNCHANGED and the new
    # Trainee tier is not written beside it (was: kept == ["ESMO Member · Early registration", "Trainee"])
    assert kept == ["ESMO Member · Early registration"] and gone == {}


def test_h1_fresh_parse_still_replaces_the_stored_set(monkeypatch, on):
    """guard: a non-empty parse replaces stored tiers it does not propose (replaced_by_contract), as before FW7.
    FW8 owner rule 2026-12-09: only on a COMPLETE read - the stored tiers' /registration page is read tonight too (was: the
    own page alone replaced tiers whose page was not read)."""
    page = EVENT_PAGE + "\nRegistration fees\nTrainee: €120"
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", page), E(REG, "strong", "subpage", REG_PAGE_OTHER)],
                      proposals=[tier("Trainee", 120, "EUR", evidence_url=EV)], purge_only=False)
    assert kept == ["Trainee"] and set(gone.values()) == {database.REPLACED_BY_CONTRACT}


# -------------------------------------------------------------------------------------------- named rows (guards)
def test_h1_static_purge_still_runs_when_the_page_was_not_read(monkeypatch, on):
    """FW8 owner rule 2026-12-09: the nightly path no longer purges stored junk on an incomplete read - ACEP #4037 sponsor
    level, ESMO km band, BTOG #2606 'Industry (non-sponsor)' stay with the genuine ticket (was: the three went with their
    static rule). Old junk goes in the separate one-off reported clean-up (tools/cleanup_stored_junk.py), which finds the
    sponsor level and the km band by the same static rules."""
    unread = "https://www.acep.org/oem/pricing"
    stored = [dict(tier("Gold Level Price", 7500, "USD", evidence_url=unread, evidence_identity="strong"), id=1, conference_id=2082),
              dict(tier("Up to 100 km", 150, "EUR", evidence_url=unread, evidence_identity="strong"), id=2, conference_id=2082),
              dict(tier("Industry (non-sponsor)", 750, "GBP", evidence_url=unread, evidence_identity="strong"), id=3, conference_id=2082),
              dict(tier("ACEP Member Physician", 595, "USD", evidence_url=unread, evidence_identity="strong"), id=4, conference_id=2082)]
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", EVENT_PAGE)], stored=stored)
    assert kept == sorted(t["tier_label"] for t in stored) and gone == {}
    assert [dc.tier_static_reason(t, ESMO_ROW, ctx(17))[0] for t in stored[:2]] == [fee_rules.FEE_SPONSOR,
                                                                                     fee_rules.FEE_TRAVEL_GRANT]


def test_h1_acep_4199_junk_on_a_page_read_tonight_still_goes(monkeypatch, on):
    """FW8 owner rule 2026-12-09: ACEP #4199 - stored tiers with provenance on the event's own page, which WAS read tonight
    and identifies the event, but tonight's parse proposed nothing: they stay, flagged (was: removed as
    stored_tier_unevidenced). Wrong tiers on such pages are a reader fix or the one-off clean-up, never a nightly removal."""
    src = "https://www.acep.org/master-calendar/nuts-and-bolts"
    conf = dict(id=4199, source_id=59, conference_name="The Nuts and Bolts of Physician Reimbursement", source_url=src)
    stored = [dict(tier(f"Coding Course ONLY · Category {n}", 900 + n, "USD", evidence_url=src), id=100 + n, conference_id=4199)
              for n in range(3)]
    page = E(src, "own_page", "page", "The Nuts and Bolts of Physician Reimbursement\nA one-day course. " + ABOUT)
    kept, gone = _run(monkeypatch, [page], stored=stored, conf=conf)
    assert len(kept) == 3 and gone == {}


# ============================================================================================ NEW-H1: extractor signals
class _Resp:
    def __init__(self, status, text, url):
        self.status_code, self.text, self.url = status, text, url

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def _esmo_client(status=None, text="", boom=False):
    class Client:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False

        def get(self, url, *a, **k):
            if boom:
                raise RuntimeError("down")
            return _Resp(status, text, url)
    return Client


def _esmo_detail(monkeypatch, client, capture):
    from extractors import esmo
    monkeypatch.setattr(esmo, "_KONTENT_DEAD", True)
    monkeypatch.setattr(esmo.httpx, "Client", client)
    ex = esmo.ESMOExtractor({"id": 17})
    shell = {"title": "ESMO Breast Cancer Annual Congress 2027", "source_url": EV, "slug": "esmo-breast-cancer-2027"}
    if capture:
        with evidence.capture_pages():
            return ex.extract_detail(None, shell, lambda p: None)
    return ex.extract_detail(None, shell, lambda p: None)


@pytest.mark.parametrize("client", [_esmo_client(boom=True), _esmo_client(status=503, text="busy"),
                                    _esmo_client(status=200, text="   ")])
def test_h1_esmo_unread_registration_page_marks_the_walk_incomplete(monkeypatch, client):
    assert _esmo_detail(monkeypatch, client, capture=True).get("_walk_incomplete") is True
    assert "_walk_incomplete" not in _esmo_detail(monkeypatch, client, capture=False)     # contract OFF: inert


def test_h1_esmo_registration_page_without_a_fee_table_is_an_incomplete_walk(monkeypatch):
    """FW8 MEDIUM-1 (2026-12-09): a 200 registration page whose fee table did not parse is NOT a complete walk (was: a
    guard that any 200 page with content is a read)."""
    out = _esmo_detail(monkeypatch, _esmo_client(status=200, text="<html><body>Registration opens soon</body></html>"),
                       capture=True)
    assert out.get("_walk_incomplete")


AACR_EV = "https://www.aacr.org/meeting/aacr-annual-meeting-2027/"


def _aacr_detail(monkeypatch, reg_body, capture):
    from extractors import aacr

    def fake_fetch(url, timeout=25, require_path_prefix=None):
        return reg_body if url.rstrip("/").endswith("/registration") else None
    monkeypatch.setattr(aacr, "_fetch", fake_fetch)
    ex = aacr.AACRExtractor({"id": 18})
    shell = {"title": "AACR Annual Meeting 2027", "source_url": AACR_EV, "date_raw": "April 16-21, 2027",
             "city_raw": "Philadelphia, PA", "slug": "aacr-annual-meeting-2027"}
    if capture:
        with evidence.capture_pages():
            return ex.extract_detail(None, shell, lambda p: None)
    return ex.extract_detail(None, shell, lambda p: None)


@pytest.mark.parametrize("body", [None, "", "  \n "])
def test_h1_aacr_unread_registration_page_marks_the_walk_incomplete(monkeypatch, body):
    assert _aacr_detail(monkeypatch, body, capture=True).get("_walk_incomplete") is True
    assert "_walk_incomplete" not in _aacr_detail(monkeypatch, body, capture=False)        # contract OFF: inert


def test_h1_aacr_registration_page_without_a_fee_table_is_an_incomplete_walk(monkeypatch):
    """FW8 MEDIUM-1 (2026-12-09): a registration page with no fee table is NOT a complete walk (was: a read, fees or not)."""
    out = _aacr_detail(monkeypatch, "<html><body><h1>Registration</h1><p>Fees will be posted soon.</p></body></html>",
                       capture=True)
    assert out.get("_walk_incomplete")


def _acep_follow(monkeypatch, pages, capture):
    from extractors import acep
    monkeypatch.setattr(acep, "_get", lambda url, timeout=25.0: (url, pages.get(url, "")))
    ex = acep.AcepExtractor({"id": 59})
    result = {"organiser_url": "https://www.acep.org/oem"}
    shell = {"title": "2027 Oncologic Emergency Medicine Conference", "start_date": "2027-02-05"}
    if capture:
        with evidence.capture_pages():
            ex._follow_registration(result, shell)
    else:
        ex._follow_registration(result, shell)
    return result


def test_h1_acep_failed_microsite_marks_the_walk_incomplete(monkeypatch):
    """ACEP caches a failed microsite as '' for the whole run: every row sharing it read no fees tonight."""
    assert _acep_follow(monkeypatch, {}, capture=True).get("_walk_incomplete") is True
    assert "_walk_incomplete" not in _acep_follow(monkeypatch, {}, capture=False)          # contract OFF: inert


def test_h1_acep_failed_pricing_page_marks_the_walk_incomplete(monkeypatch):
    micro = ("<html><body><h1>2027 Oncologic Emergency Medicine Conference</h1>"
             '<a href="/oem/pricing">Pricing</a></body></html>')
    out = _acep_follow(monkeypatch, {"https://www.acep.org/oem": micro}, capture=True)
    assert out.get("_walk_incomplete") is True


def test_h1_acep_read_microsite_is_a_complete_walk(monkeypatch):
    """guard: a microsite that answered is a read; its fees are parsed as before."""
    micro = "<html><body><h1>2027 Oncologic Emergency Medicine Conference</h1><p>Cost: $595</p></body></html>"
    out = _acep_follow(monkeypatch, {"https://www.acep.org/oem": micro}, capture=True)
    assert "_walk_incomplete" not in out and out.get("pricing_tiers")


def _discover(monkeypatch, body, contract):
    from extractors import discovery
    monkeypatch.setattr(discovery, "_fetch_html", lambda url, timeout: body)
    r = {"conference_name": "AKI Course 2027", "source_url": URL, "booking_url": URL, "start_date": "2027-03-10",
         "venue_name": "Hall", "city": "Leeds", "abstract_deadline": "2027-01-01"}
    html = f"<html><body><h1>AKI Course 2027</h1><p>{ABOUT}</p><a href='{URL}/registration'>Registration fees</a></body></html>"
    return discovery.discover(r, html, "AKI Course 2027 " + ABOUT, URL,
                              hints=discovery.DiscoveryHints(fees_suffixes=("/registration",)), contract=contract)


def test_h1_discovery_failed_fee_fetch_is_recorded_for_contract_rows_only(monkeypatch):
    from extractors import discovery
    assert discovery.fees_read_incomplete(_discover(monkeypatch, None, contract=True)) is True
    off = _discover(monkeypatch, None, contract=False)
    assert discovery.fees_read_incomplete(off) is False
    assert all(e.get("reason") != discovery.FEES_READ_INCOMPLETE for e in off.evidence)    # OFF trail unchanged


def test_h1_discovery_fee_page_read_is_not_incomplete(monkeypatch):
    from extractors import discovery
    body = "<html><body><h1>AKI Course 2027 registration</h1><p>Delegate fee £250</p></body></html>"
    assert discovery.fees_read_incomplete(_discover(monkeypatch, body, contract=True)) is False


# -------------------------------------------------------------------------------------------- scraper wiring
def _purge_call(on, **det_over):
    det = _detail("https://btog.org/a", conference_name="BTOG", pricing_tiers=[], **det_over)
    w, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9), listing_hash="old"), detail=det)
    calls = w.of("replace_pricing_tiers")
    assert calls and calls[-1][2].get("purge_only") is True
    return w, calls[-1][2]


def test_h1_scraper_passes_a_failed_discovery_fee_read_as_partial_read(on):
    trail = {"filled": [], "deferred": [], "evidence": [{"step": "fees", "url": "https://btog.org/a/registration",
                                                         "found": ["fees_read_incomplete"],
                                                         "reason": "fees_read_incomplete", "elapsed_ms": 0}]}
    _w, kw = _purge_call(on, _discovery_evidence=trail)
    assert kw.get("partial_read") is True
    _w, kw = _purge_call(on)
    assert kw.get("partial_read") is False


def test_h1_walk_incomplete_changes_nothing_but_the_tier_judgement(on):
    """guard: on a source that is not ALWAYS_REDETAIL (ESMO / AACR / ACEP) `_walk_incomplete` only turns the tier write into
    the static purge - the conference row update is byte-identical."""
    w1, kw1 = _purge_call(on)
    w2, kw2 = _purge_call(on, _walk_incomplete=True)
    assert kw2.get("partial_read") is True

    def rows(w):     # the clock stamps differ between the two runs; every other written value must not
        return [(c[0], c[1][0], {k: v for k, v in c[1][1].items() if not k.endswith("_at")}) for c in w.of("update_conference")]
    assert rows(w1) and rows(w1) == rows(w2)


# ============================================================================================ fee-rule false refusals
@pytest.mark.parametrize("label", [
    "Delegate - Breakfast Seminar", "Breakfast meeting ticket", "Cardiology Breakfast Seminar",
    "Lunch symposium delegate", "Lunchtime symposium registration", "Silver Level · Member", "Silver Level | Member",
    "Gold package (full congress + workshop)",
])
def test_fee_rules_real_tickets_are_kept(label):
    assert fee_rules.label_verdict(label, in_fee_table=True)[0] is True


@pytest.mark.parametrize("label,code", [
    ("Lunch Symposium Price", fee_rules.FEE_SPONSOR), ("Breakfast symposium slot", fee_rules.FEE_SPONSOR),
    ("Breakfast symposium", fee_rules.FEE_SPONSOR), ("Lunch symposium slot", fee_rules.FEE_SPONSOR),
    ("Lunch symposium sponsorship", fee_rules.FEE_SPONSOR), ("Industry lunch symposium registration", fee_rules.FEE_SPONSOR),
    ("Gold Package", fee_rules.FEE_SPONSOR), ("Gold Package · Exhibitor", fee_rules.FEE_SPONSOR),
    ("Platinum Package (includes exhibition stand + 2 delegate passes)", fee_rules.FEE_SPONSOR),
    ("Silver Level", fee_rules.FEE_SPONSOR), ("Silver Level Price · Member", fee_rules.FEE_SPONSOR),
    ("Bronze Level Price", fee_rules.FEE_SPONSOR), ("Breakfast ( - Per Day)", fee_rules.FEE_SOCIAL),
    ("Breakfast", fee_rules.FEE_SOCIAL),
])
def test_fee_rules_sponsor_products_stay_refused(label, code):
    """guard: the FW6 refusals the exemptions must not reopen."""
    assert fee_rules.label_verdict(label, in_fee_table=True)[:2] == (False, code)


def test_fee_rules_breakfast_event_sells_breakfast_tickets():
    """A breakfast event (non-clinical title) is a social event: its 'Breakfast' ticket is its ticket."""
    conf = {"conference_name": "Networking Breakfast"}
    assert fee_rules._is_social(conf) is True
    assert fee_rules.label_verdict("Breakfast", social_event=fee_rules._is_social(conf), in_fee_table=True)[0] is True


def test_fee_rules_sweep_keeps_a_delegate_symposium_ticket():
    page = ("Registration fees\nLunch symposium delegate £45\nDelegate - Breakfast Seminar £30\n"
            "Exhibitor and sponsor opportunities\nLunch Symposium Price £15,000")
    kept = fee_rules.ticket_tiers_from_text(page)
    assert sorted(t["tier_label"] for t in kept) == ["Delegate - Breakfast Seminar", "Lunch symposium delegate"]


# ============================================================================================ contract version
def test_contract_version_bumped_for_fw7():
    assert dc.CONTRACT_VERSION >= "2026-12-09.4"            # FW8 bumped it to .5


# ------------------------------------------------------------------ FW7b: a non-empty parse on an INCOMPLETE fee walk
def test_fw7b_partial_walk_keeps_stored_tiers_whose_page_was_not_read(monkeypatch, on):
    """the fee walk was incomplete (partial_read): tonight's own page gives one fresh tier; the stored /registration tiers
    were not read tonight -> they stay (f9670b2 + FW7: removed as replaced_by_contract). FW8 owner rule 2026-12-09: the
    fresh tier is NOT written beside them until a complete read (was: kept == [... 'Trainee'])."""
    page = EVENT_PAGE + "\nRegistration fees\nTrainee: €120"
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", page)], proposals=[tier("Trainee", 120, "EUR", evidence_url=EV)],
                      purge_only=False, partial_read=True)
    assert kept == ["ESMO Member · Early registration", "Non-member · Early registration"] and gone == {}


def test_fw7b_partial_walk_still_replaces_tiers_whose_page_was_read(monkeypatch, on):
    """/registration WAS read tonight but another fee page failed (partial_read). FW8 owner rule 2026-12-09: an incomplete
    walk never replaces - the stored set stays unchanged and nothing new is written (was: replaced by tonight's set)."""
    page = EVENT_PAGE + "\nRegistration fees\nTrainee: €120"
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", page), E(REG, "strong", "subpage", REG_PAGE_OTHER)],
                      proposals=[tier("Trainee", 120, "EUR", evidence_url=EV)], purge_only=False, partial_read=True)
    assert kept == ["ESMO Member · Early registration", "Non-member · Early registration"] and gone == {}


def test_fw7b_partial_walk_static_purge_still_runs(monkeypatch, on):
    """FW8 owner rule 2026-12-09: no static purge on a partial walk - the stored sponsor package stays for the one-off
    clean-up (was: removed with its static rule) and the fresh tier is not written."""
    stored = _esmo_stored() + [dict(tier("Gold Sponsor Package", 10000, "EUR", evidence_url=REG, evidence_identity="strong"),
                                    id=3, conference_id=2082)]
    page = EVENT_PAGE + "\nRegistration fees\nTrainee: €120"
    kept, gone = _run(monkeypatch, [E(EV, "own_page", "page", page)], stored=stored,
                      proposals=[tier("Trainee", 120, "EUR", evidence_url=EV)], purge_only=False, partial_read=True)
    assert kept == sorted(t["tier_label"] for t in stored) and gone == {}


def test_fw7b_scraper_passes_the_walk_state_on_a_non_empty_parse(on):
    """the scraper tells a NON-empty tier write whether the fee walk was complete (f9670b2 + FW7: never passed)."""
    url = "https://btog.org/a"
    for walk_incomplete in (False, True):
        det = _detail(url, conference_name="BTOG", _walk_incomplete=walk_incomplete,
                      pricing_tiers=[{"tier_label": "Delegate", "price_gbp": 600, "currency": "GBP", "evidence_url": url,
                                      "evidence_identity": "own_page"}])
        w, _, _ = _one(on, row=_stored(last_detail_at=stamp(-9), listing_hash="old"), detail=det)
        calls = w.of("replace_pricing_tiers")
        assert calls and not calls[-1][2].get("purge_only")
        assert calls[-1][2].get("partial_read") is walk_incomplete
