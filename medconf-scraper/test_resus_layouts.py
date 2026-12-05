"""Resus (source 29) session-table layouts, format rules, confirmed-empty and
centre-charge guards. Fixtures: test_fixtures/resus_<layout>_*_2026-12-05.html
(live pages saved 2026-12-05, nav/scripts/e-mails stripped).

Layouts: dated (5 columns), centres (3 columns, no date), empty (explicit
"could not find any courses"), none (no availability widget)."""
import datetime as _dt
from pathlib import Path

import pytest

import extractors.resus as resus
from extractors.resus import ResusExtractor as R

FIX = Path(__file__).parent / "test_fixtures"
TODAY = _dt.date(2026, 12, 5)


def fx(name):
    return (FIX / f"resus_{name}_2026-12-05.html").read_text(encoding="utf-8")


class _Date(_dt.date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 5)


class FakePage:
    def __init__(self, html):
        self.html = html

    def evaluate(self, js):
        import re
        if "h1" in js and "textContent" in js and "querySelector('h1')" in js:
            m = re.search(r"<h1[^>]*>(.*?)</h1>", self.html, re.S)
            return re.sub(r"\s+", " ", re.sub("<[^>]+>", "", m.group(1))).strip() if m else ""
        if "document.body.textContent" in js:
            return re.sub(r"<[^>]+>", " ", self.html)
        return []


@pytest.fixture
def ext(monkeypatch):
    monkeypatch.setattr(resus, "date", _Date)
    monkeypatch.setattr("robots_gate.allowed", lambda url: True)
    monkeypatch.setattr("robots_gate.pace", lambda url: None)
    e = R.__new__(R)
    e.browser = None
    return e


def serve(monkeypatch, pages):
    """pages: {page_no: html}; pages past the end return an empty-table page."""
    calls = []

    def fake(url, browser=None, headers=None, timeout=30.0, **kw):
        calls.append(url)
        n = int(url.rsplit("page=", 1)[1])
        return pages.get(n, "<html><body>nothing</body></html>")
    monkeypatch.setattr(resus, "fetch_html", fake)
    return calls


def detail(ext, monkeypatch, name, pages=None, url="https://www.resus.org.uk/training-courses/x/y"):
    html = fx(name)
    # later pages repeat page 0 (rows de-duplicate): a pager page with an EMPTY table is an incomplete walk
    serve(monkeypatch, pages or {**{i: html for i in range(1, 80)}, 0: html})
    return ext.extract_detail(FakePage(html), {"booking_url": url, "title": "x"}, lambda p: None)


def test_always_redetail():
    assert R.ALWAYS_REDETAIL is True


# ---- layout: dated ---------------------------------------------------------
def test_dated_layout_parse_rows(ext):
    layout, rows = ext._parse_page(fx("dated_ilsi"))
    assert layout == "dated" and len(rows) == 5
    assert rows[0]["start_date"] == "2026-12-10"
    assert rows[0]["venue_name"] == "Barking Havering and Redbridge University Hospitals NHS Trust"
    assert rows[0]["city"] == "Romford"
    assert rows[0]["availability_status"] == "available"
    assert rows[-1]["start_date"] == "2027-01-08"
    # organiser name kept, e-mail / phone never stored
    assert rows[0]["notes"] == "Organiser: Sadiqur Rahman"
    assert all("@" not in (r["notes"] or "") for r in rows)


def test_dated_layout_full_rows(ext):
    layout, rows = ext._parse_page(fx("dated_eals"))
    assert layout == "dated"
    # the dated fixture family contains "course full" availability on some rows
    assert {r["availability_status"] for r in rows} <= {"available", "sold_out", "limited", "unknown"}


def test_full_status_and_cancelled(ext):
    html = fx("dated_feel")
    full = html.replace("Candidates: places available", "Candidates: course full")
    assert ext._parse_page(full)[1][0]["availability_status"] == "sold_out"
    cancelled = html.replace("Candidates: places available", "Cancelled")
    assert ext._parse_page(cancelled)[1] == []


def test_multi_page_walk_and_last_page(ext, monkeypatch):
    first, last = fx("dated_ilsi"), fx("dated_ilsi_last")
    assert "?page=7" in first
    calls = serve(monkeypatch, {0: first, 7: last,
                                **{i: first.replace("Specialist", f"Spec{i}") for i in range(1, 7)}})
    walk = ext._walk_sessions("https://www.resus.org.uk/training-courses/x/y")
    assert walk["layout"] == "dated" and walk["complete"] is True
    assert len(calls) == 8                     # pages 0..7, all walked
    assert walk["sessions"][-1]["start_date"] == "2027-12-14"
    assert walk["sessions"][-1]["city"] == "Aylesbury"


def test_walk_cap_is_a_generous_ceiling():
    assert resus.MAX_SESSION_PAGES >= 200     # length comes from the pager; e-ALS is ?page=46


def test_truncated_walk_omits_sessions(ext, monkeypatch):
    first = fx("dated_eals")
    monkeypatch.setattr(resus, "MAX_SESSION_PAGES", 2)
    pg = first.replace("?page=46", "?page=5")
    serve(monkeypatch, {i: pg.replace("Manchester", f"Town{i}") for i in range(6)})
    out = ext.extract_detail(FakePage(first), {"booking_url": "https://www.resus.org.uk/t/x"}, lambda p: None)
    assert "sessions" not in out and "_sessions_confirmed_empty" not in out


def test_failed_fetch_omits_sessions(ext, monkeypatch):
    html = fx("dated_ilsi")
    monkeypatch.setattr(resus, "fetch_html", lambda *a, **k: None)
    out = ext.extract_detail(FakePage(html), {"booking_url": "https://www.resus.org.uk/t/x"}, lambda p: None)
    assert "sessions" not in out and "_sessions_confirmed_empty" not in out


def test_dated_detail_parent_fields(ext, monkeypatch):
    out = detail(ext, monkeypatch, "dated_ilsi")
    assert out["event_format"] == "in_person"
    assert out["start_date"] == "2026-12-10"
    assert out["end_date"] == "2027-01-08"
    assert len(out["sessions"]) == 5
    assert all(s["start_date"] >= "2026-12-05" for s in out["sessions"])
    assert "_sessions_confirmed_empty" not in out
    assert out["pricing_tiers"] == []


def test_past_sessions_not_returned(ext, monkeypatch):
    monkeypatch.setattr(resus, "date", type("D", (_dt.date,), {"today": classmethod(lambda c: c(2026, 12, 11))}))
    out = detail(ext, monkeypatch, "dated_ilsi")
    assert [s["start_date"] for s in out["sessions"]] == ["2026-12-14", "2027-01-08", "2027-01-08"][: len(out["sessions"])]
    assert out["start_date"] == "2026-12-14"


def test_two_day_course_end_date(ext, monkeypatch):
    html = fx("dated_feel")
    serve(monkeypatch, {0: html})
    page = FakePage(html)
    page_h1 = FakePage(html.replace("FEEL (Focused Echocardiography in Emergency Life Support) Course",
                                    "ALS: 2 Day Course (Advanced Life Support) Course"))
    out = ext.extract_detail(page_h1, {"booking_url": "https://www.resus.org.uk/t/x"}, lambda p: None)
    assert out["start_date"] == "2027-05-26" and out["end_date"] == "2027-05-27"
    assert out["sessions"][0]["end_date"] == "2027-05-27"


def test_feel_is_in_person_poole(ext, monkeypatch):
    # FEEL: a real dated session at Poole (UHD NHS FT) -> in_person, never online.
    out = detail(ext, monkeypatch, "dated_feel")
    assert out["event_format"] == "in_person"
    assert out["city"] == "Poole" and out["start_date"] == "2027-05-26"


def test_blended_dated_course_is_hybrid(ext, monkeypatch):
    out = detail(ext, monkeypatch, "dated_eals")
    assert out["event_format"] == "hybrid"
    assert out["sessions"] and out["sessions"][0]["venue_name"]


# ---- layout: centres (no dates) -------------------------------------------
def test_centres_layout_has_no_sessions(ext):
    layout, rows = ext._parse_page(fx("centres_ils"))
    assert layout == "centres" and len(rows) == 5
    assert rows[0] == {"venue_name": "Tameside and Glossop Integrated Care NHS FT", "city": "Ashton-Under-Lyne"}


def test_centres_walks_every_pager_page(ext, monkeypatch):
    calls = serve(monkeypatch, {i: fx("centres_ils") for i in range(0, 30)})
    walk = ext._walk_sessions("https://www.resus.org.uk/training-courses/x/ils")
    assert len(calls) == 24 and walk["sessions"] == [] and walk["complete"] is True
    assert walk["last_page"] == 23 and walk["pages"] == 24
    assert walk["centre_rows"] == 24 * 5           # every pager row was read


def test_ils_is_in_person_not_online_and_not_confirmed_empty(ext, monkeypatch):
    out = detail(ext, monkeypatch, "centres_ils")
    assert out["event_format"] == "in_person"
    assert "sessions" not in out and out["start_date"] is None
    assert "_sessions_confirmed_empty" not in out      # page never says "no sessions"
    assert out["pricing_tiers"] == []


def test_eils_is_hybrid(ext, monkeypatch):
    out = detail(ext, monkeypatch, "centres_eils")
    assert out["event_format"] == "hybrid" and "sessions" not in out
    assert "_sessions_confirmed_empty" not in out


# ---- layout: empty ----------------------------------------------------------
@pytest.mark.parametrize("name", ["empty_alsmodular", "empty_nlsrecert"])
def test_explicit_empty_is_confirmed(ext, monkeypatch, name):
    out = detail(ext, monkeypatch, name)
    assert out["_sessions_confirmed_empty"] is True
    assert out["sessions"] == []
    assert out["event_format"] == "in_person"          # face-to-face at a centre, never online
    assert out["pricing_tiers"] == []                  # £31.57 centre charge never a tier


def test_confirmed_empty_requires_the_phrase(ext, monkeypatch):
    html = fx("empty_alsmodular").replace(resus._EMPTY_PHRASE, "Search results")
    serve(monkeypatch, {0: html})
    out = ext.extract_detail(FakePage(html), {"booking_url": "https://www.resus.org.uk/t/x"}, lambda p: None)
    assert "_sessions_confirmed_empty" not in out


def test_no_widget_never_confirmed_empty(ext, monkeypatch):
    out = detail(ext, monkeypatch, "none_gic")
    assert out["sessions"] == [] and "_sessions_confirmed_empty" not in out


# ---- layout: none (e-learning products / GIC) -------------------------------
def test_elearning_products_online_with_real_fees(ext, monkeypatch):
    ana = detail(ext, monkeypatch, "none_anaphylaxis")
    assert ana["event_format"] == "online"
    assert [t["price_gbp"] for t in ana["pricing_tiers"]] == [35.0]
    blsi = detail(ext, monkeypatch, "none_blsi")
    assert blsi["event_format"] == "online"
    assert [t["price_gbp"] for t in blsi["pricing_tiers"]] == [80.0]


def test_gic_is_face_to_face_without_sessions(ext, monkeypatch):
    out = detail(ext, monkeypatch, "none_gic")
    assert out["event_format"] == "in_person" and out["pricing_tiers"] == []


# ---- centre charge ----------------------------------------------------------
@pytest.mark.parametrize("text", [
    "Learning Portal. Course fees are decided locally by the Course Centre; Resuscitation Council UK only "
    "charges the Course Centre £31.57 per Candidate registration and £35.89 per ALS manual.",
    "Learning Portal. Course fees are decided locally by the course centre; RCUK only charges the course "
    "centre £31.57 per candidate registration and £19.80 per NLS manual.",
])
def test_centre_charge_never_a_tier(text):
    assert R._direct_price(text) == []


@pytest.mark.parametrize("name", [
    "dated_ilsi", "dated_eals", "centres_ils", "empty_alsmodular", "empty_nlsrecert", "none_gic"])
def test_no_fixture_yields_centre_charge_tier(ext, monkeypatch, name):
    out = detail(ext, monkeypatch, name)
    assert all(t["price_gbp"] not in (31.57, 35.89, 19.80) for t in out["pricing_tiers"])


def test_format_unknown_without_evidence():
    assert R._infer_format("Mystery", "u", [], layout="none", body_text="nothing here") is None


def test_empty_middle_page_makes_walk_incomplete(ext, monkeypatch):
    # M1: pager says 7 pages; page 3 answers 200 with an empty table -> must NOT publish a partial list
    first = fx("dated_ilsi")
    assert "?page=7" in first
    pages = {i: first.replace("Specialist", f"Spec{i}") for i in range(0, 8)}
    pages[3] = "<html><body>nothing</body></html>"
    serve(monkeypatch, pages)
    walk = ext._walk_sessions("https://www.resus.org.uk/training-courses/x/y")
    assert walk["complete"] is False
    out = ext.extract_detail(FakePage(first), {"booking_url": "https://www.resus.org.uk/t/x"}, lambda p: None)
    assert "sessions" not in out and "_sessions_confirmed_empty" not in out
