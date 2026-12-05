"""database.py description quality gate (Fix 1 wiring) and the coverage description_ok_pct metric. Mocked client."""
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
    fake = _SB(**kw)
    monkeypatch.setattr(database, "supabase", fake)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {})
    monkeypatch.setattr(database, "_DESC_QUALITY_COLUMN", {})
    return fake


def test_insert_good_text_passes_through_with_ok_code(monkeypatch):
    sb = _install(monkeypatch)
    database.insert_conference({"conference_name": "Acute kidney injury update", "description": GOOD})
    (_, p), = sb.writes
    assert p["description"] == GOOD and p["description_quality"] == "ok" and p["description_checked_at"]


def test_insert_broken_text_is_stored_as_null(monkeypatch):
    sb = _install(monkeypatch)
    database.insert_conference({"conference_name": "Acute kidney injury update", "description": BROKEN})
    (_, p), = sb.writes
    assert p["description"] is None and p["description_quality"] == "blanked"


def test_update_broken_new_text_leaves_stored_text_untouched(monkeypatch):
    stored = {"conference_name": "Antimicrobial stewardship", "description": GOOD2, "city": None,
              "venue_name": None, "start_date": None, "end_date": None}
    sb = _install(monkeypatch, stored=stored)
    database.update_conference(5, {"description": BROKEN, "last_seen_at": "t"})
    (_, p), = sb.writes
    assert "description" not in p and p["last_seen_at"] == "t"
    assert p["description_quality"] == "ok"            # the code describes the text that stayed


def test_update_broken_new_text_over_broken_stored_text_codes_the_stored_one(monkeypatch):
    stored = {"conference_name": "Antimicrobial stewardship", "description": "", "city": None,
              "venue_name": None, "start_date": None, "end_date": None}
    sb = _install(monkeypatch, stored=stored)
    database.update_conference(5, {"description": BROKEN})
    (_, p), = sb.writes
    assert "description" not in p and p["description_quality"] == "empty"


def test_update_good_text_is_written_and_coded(monkeypatch):
    stored = {"conference_name": "Antimicrobial stewardship", "description": None, "city": None,
              "venue_name": None, "start_date": None, "end_date": None}
    sb = _install(monkeypatch, stored=stored)
    database.update_conference(5, {"description": GOOD2})
    (_, p), = sb.writes
    assert p["description"] == GOOD2 and p["description_quality"] == "ok"


def test_style_only_failure_is_written_but_coded(monkeypatch):
    text = GOOD2 + " The course runs on 14 March 2027 and costs £250 per delegate."
    sb = _install(monkeypatch)
    database.insert_conference({"conference_name": "Antimicrobial stewardship", "description": text})
    (_, p), = sb.writes
    assert p["description"] == text and p["description_quality"] == "contains_logistics"


THIN = "Practical teaching in acute kidney injury for foundation trainees and nurses."


def test_insert_too_thin_text_is_stored_with_its_code_not_nulled(monkeypatch):
    sb = _install(monkeypatch)
    database.insert_conference({"conference_name": "Acute kidney injury update", "description": THIN})
    (_, p), = sb.writes
    assert p["description"] == THIN and p["description_quality"] == "too_thin"


def test_update_too_thin_text_is_written_with_its_code(monkeypatch):
    stored = {"conference_name": "Acute kidney injury update", "description": None, "city": None,
              "venue_name": None, "start_date": None, "end_date": None}
    sb = _install(monkeypatch, stored=stored)
    database.update_conference(5, {"description": THIN})
    (_, p), = sb.writes
    assert p["description"] == THIN and p["description_quality"] == "too_thin"


def test_only_the_harmful_set_is_refused(monkeypatch):
    from description_quality import NULL_ON_NO_GOOD
    assert "too_thin" not in NULL_ON_NO_GOOD and "contains_logistics" not in NULL_ON_NO_GOOD
    sb = _install(monkeypatch)
    database.insert_conference({"conference_name": "Informative session", "description": "Price: £250. All prices are VAT exempt for members booking now."})
    (_, p), = sb.writes
    assert p["description"] is None


def test_column_missing_skips_the_code_but_still_refuses(monkeypatch):
    sb = _install(monkeypatch, has_column=False)
    database.insert_conference({"conference_name": "X", "description": GOOD})
    database.insert_conference({"conference_name": "X", "description": BROKEN})
    (_, a), (_, b) = sb.writes
    assert "description_quality" not in a and "description_quality" not in b
    assert a["description"] == GOOD and b["description"] is None


def test_no_description_key_means_no_code_and_no_query(monkeypatch):
    sb = _install(monkeypatch)
    database.update_conference(5, {"last_seen_at": "t"})
    (_, p), = sb.writes
    assert "description_quality" not in p


def test_checker_crash_never_loses_the_write(monkeypatch):
    sb = _install(monkeypatch)
    monkeypatch.setattr(database.description_quality, "check_description", lambda *a, **k: 1 / 0)
    database.insert_conference({"conference_name": "X", "description": GOOD})
    (_, p), = sb.writes
    assert p["description"] == GOOD and "description_quality" not in p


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


def test_plain_empty_extraction_is_coded_empty_not_blanked(monkeypatch):
    sb = _install(monkeypatch)
    database.insert_conference({"conference_name": "Acute kidney injury update", "description": None})
    (_, p), = sb.writes
    assert p["description_quality"] == "empty" and "_desc_blanked" not in p


def test_boilerplate_reject_is_coded_blanked(monkeypatch):
    import description_boilerplate
    monkeypatch.setattr(description_boilerplate, "is_boilerplate", lambda t: True)
    sb = _install(monkeypatch)
    database.insert_conference({"conference_name": "Acute kidney injury update", "description": GOOD})
    (_, p), = sb.writes
    assert p["description"] is None and p["description_quality"] == "blanked" and "_desc_blanked" not in p
