"""database.py never sends a description to the conferences table (source text instead; owner update 3, 2026-12-06) and the
coverage description_ok_pct metric. Mocked client."""
from types import SimpleNamespace

import pytest

import coverage_report as cr
import database

GOOD = ("A practical programme on the assessment and management of acute kidney injury, covering recognition, "
        "fluid strategy and escalation, with case discussions led by renal and critical care consultants for trainees.")
GOOD2 = ("An introduction to antimicrobial stewardship that explains how to choose, review and stop antibiotics safely, "
         "using real prescribing cases and short group exercises designed for foundation and core trainees.")
BROKEN = "Home About Register Programme Sponsors Contact"  # junk_markup / thin


class _Q:
    def __init__(self, sb):
        self.sb, self.op, self.cols, self.payload = sb, None, None, None

    def select(self, cols="*", *a, **k):
        self.op, self.cols = "select", cols
        return self

    def insert(self, p):
        self.op, self.payload = "insert", p
        return self

    def update(self, p):
        self.op, self.payload = "update", p
        return self

    def eq(self, *a):
        return self

    def limit(self, *a):
        return self

    def execute(self):
        if self.op == "select":
            if self.cols == "description_quality":
                if not self.sb.has_column:
                    raise Exception("42703 column conferences.description_quality does not exist")
                return SimpleNamespace(data=[])
            return SimpleNamespace(data=[self.sb.stored] if self.sb.stored else [])
        self.sb.writes.append((self.op, self.payload))
        return SimpleNamespace(data=[{"id": 9}])


class _SB:
    def __init__(self, stored=None, has_column=True):
        self.writes, self.stored, self.has_column = [], stored, has_column

    def table(self, _n):
        return _Q(self)


def _install(monkeypatch, **kw):
    import description_store
    fake = _SB(**kw)
    fake.saved = []
    monkeypatch.setattr(description_store, "save_source_text",
                        lambda client, cid, text, origin: fake.saved.append((cid, text, origin)) or True)
    monkeypatch.setattr(database, "supabase", fake)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {})
    monkeypatch.setattr(database, "_DESC_QUALITY_COLUMN", {})
    return fake


THIN = "Practical teaching in acute kidney injury for foundation trainees and nurses."
STORED_QUALITIES = [None, "ok", "rewritten", "blanked", "blanked_wrong_info", "refused", "empty", "too_thin"]


@pytest.mark.parametrize("text", [GOOD, BROKEN, THIN, "Price: £250. All prices are VAT exempt for members booking now."])
def test_insert_never_sends_a_description_whatever_the_text(monkeypatch, text):
    sb = _install(monkeypatch)
    database.insert_conference({"conference_name": "Acute kidney injury update", "description": text})
    (_, p), = sb.writes
    assert "description" not in p and p["description_quality"] == "empty"      # fillable by the writer / nightly fill
    assert "description_checked_at" not in p
    assert sb.saved == [(9, text, "extractor")]


@pytest.mark.parametrize("quality", STORED_QUALITIES)
@pytest.mark.parametrize("text", [GOOD, BROKEN, THIN])
def test_update_never_sends_a_description_or_recodes_it(monkeypatch, quality, text):
    stored = {"conference_name": "Acute kidney injury update", "description": GOOD2, "description_quality": quality,
              "city": None, "venue_name": None, "start_date": None, "end_date": None}
    sb = _install(monkeypatch, stored=stored)
    database.update_conference(5, {"description": text, "last_seen_at": "t"})
    (_, p), = sb.writes
    assert "description" not in p and "description_quality" not in p and "description_checked_at" not in p
    assert p["last_seen_at"] == "t"
    assert sb.saved == [(5, text, "extractor")]


def test_column_missing_skips_the_code_but_still_sends_no_description(monkeypatch):
    sb = _install(monkeypatch, has_column=False)
    database.insert_conference({"conference_name": "X", "description": GOOD})
    (_, p), = sb.writes
    assert "description_quality" not in p and "description" not in p
    assert sb.saved == [(9, GOOD, "extractor")]


def test_no_description_key_means_no_code_and_no_source_text(monkeypatch):
    sb = _install(monkeypatch)
    database.update_conference(5, {"last_seen_at": "t"})
    (_, p), = sb.writes
    assert "description_quality" not in p and sb.saved == []


@pytest.mark.parametrize("empty", [None, "", "   "])
def test_an_empty_extraction_sends_nothing_and_saves_nothing(monkeypatch, empty):
    sb = _install(monkeypatch)
    database.insert_conference({"conference_name": "Acute kidney injury update", "description": empty})
    (_, p), = sb.writes
    assert "description" not in p and p["description_quality"] == "empty" and sb.saved == []


# ---------------------------------------------------------------- coverage metric
def _conf(i, desc, sid=1):
    return {"id": i, "source_id": sid, "event_type": "conference", "event_format": "online",
            "conference_name": "Acute kidney injury update", "description": desc}


def test_description_ok_pct_counts_broken_only():
    confs = [_conf(1, GOOD), _conf(2, BROKEN), _conf(3, None),
             _conf(4, GOOD2 + " It takes place on 14 March 2027 and costs £250.")]
    out = cr.compute_coverage([{"id": 1, "source_name": "S"}], confs, set())
    assert out["sources"]["1"]["description_ok_pct"] == 50.0      # style-only row counts OK
    assert out["totals"]["description_ok_pct"] == 50.0


def test_description_ok_pct_is_na_without_description_key():
    confs = [{"id": 1, "source_id": 1, "event_type": "conference", "event_format": "online"}]
    out = cr.compute_coverage([{"id": 1, "source_name": "S"}], confs, set())
    assert out["totals"]["description_ok_pct"] is None


def _cur(n, pct):
    return {"sources": {"1": {"events": n, "name": "S", "description_ok_pct": pct}}}


def test_description_drop_is_red_on_two_reports_advisory_otherwise():
    base = _cur(100, 80.0)
    problems, adv = cr.evaluate(base, _cur(100, 60.0), [], _cur(100, 60.0))
    assert any("description_ok_pct" in p for p in problems)
    problems, adv = cr.evaluate(base, _cur(100, 60.0), [], None)
    assert not problems and any("description_ok_pct" in a for a in adv)
    problems, adv = cr.evaluate(base, _cur(10, 10.0), [], _cur(10, 10.0))
    assert not problems and any("only 10 events" in a for a in adv)


def test_missing_baseline_key_is_never_red():
    base = {"sources": {"1": {"events": 100, "name": "S"}}}
    problems, adv = cr.evaluate(base, _cur(100, 5.0), [], _cur(100, 5.0))
    assert not any("description_ok_pct" in x for x in problems + adv)


@pytest.mark.parametrize("junk", [
    "Creating a new MFA token resets existing tokens for login and you must sign in again.",
    "Conference details unavailable due to cookie blocking restrictions.",
])
def test_login_and_cookie_wording_is_junk_markup(junk):
    import description_quality as dq
    assert dq.check_description(junk, title="Assisted birth simulation").reason == "junk_markup"
