"""Resus (source 29) display data: centre directory walk (_centres), schedule_type, formats,
explicit-empty on static HTML and rendered text, the owner's specialty table, main-content
fallback. Fixtures: test_fixtures/resus_*_2026-12-05.html."""
import datetime as _dt
import json
import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

import extractors.resus as resus
from extractors.resus import ResusExtractor as R

FIX = Path(__file__).parent / "test_fixtures"
PAGE_URL = "https://www.resus.org.uk/training-courses/x/y"


def fx(name):
    return (FIX / f"resus_{name}_2026-12-05.html").read_text(encoding="utf-8")


class _Date(_dt.date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 5)


class _MainText(HTMLParser):
    """Python twin of resus._MAIN_CONTENT_JS: text of article.node--type-course minus the
    related-content list, nav/header/footer/aside, .view, form, script, style."""
    SKIP_TAGS = {"nav", "header", "footer", "aside", "form", "script", "style"}
    VOID = {"br", "img", "input", "meta", "link", "hr"}

    def __init__(self):
        super().__init__()
        self.stack, self.out, self.in_root, self.skip_depth = [], [], 0, 0

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        cls = dict(attrs).get("class") or ""
        is_root = tag == "article" and "node--type-course" in cls.split()
        skip = (tag in self.SKIP_TAGS or "paragraph--type--related-content-list" in cls
                or "view" in cls.split())
        self.stack.append((tag, is_root, skip))
        if is_root:
            self.in_root += 1
        if skip:
            self.skip_depth += 1

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        while self.stack:
            t, is_root, skip = self.stack.pop()
            if is_root:
                self.in_root -= 1
            if skip:
                self.skip_depth -= 1
            if t == tag:
                break

    def handle_data(self, data):
        if self.in_root and not self.skip_depth:
            self.out.append(data)


def main_text(html):
    p = _MainText()
    p.feed(html)
    return re.sub(r"\s+", " ", " ".join(p.out)).strip()


class FakePage:
    def __init__(self, html, title=None):
        self.html, self.title = html, title

    def evaluate(self, js):
        if "querySelector('h1')" in js:
            if self.title is not None:
                return self.title
            m = re.search(r"<h1[^>]*>(.*?)</h1>", self.html, re.S)
            return re.sub(r"\s+", " ", re.sub("<[^>]+>", "", m.group(1))).strip() if m else ""
        if "document.body.textContent" in js:
            return re.sub(r"<[^>]+>", " ", self.html)
        if "node--type-course" in js:
            return main_text(self.html)
        return []


@pytest.fixture
def ext(monkeypatch):
    monkeypatch.setattr(resus, "date", _Date)
    monkeypatch.setattr("robots_gate.allowed", lambda url: True)
    monkeypatch.setattr("robots_gate.pace", lambda url: None)
    e = R.__new__(R)
    e.browser = None
    return e


def serve(monkeypatch, pages, default=None):
    calls = []

    def fake(url, browser=None, headers=None, timeout=30.0, **kw):
        calls.append(url)
        n = int(url.rsplit("page=", 1)[1])
        return pages.get(n, default if default is not None else "<html><body>nothing</body></html>")
    monkeypatch.setattr(resus, "fetch_html", fake)
    return calls


def run(ext, html, title=None, pages=None):
    return ext.extract_detail(FakePage(html, title), {"booking_url": PAGE_URL, "title": "x"}, lambda p: None)


def distinct_pages(n=24):
    """Pager pages 0..n-1 of the ILS fixture, each with its own towns and centres."""
    base = fx("centres_ils")
    towns = ["Ashton-Under-Lyne", "Aylesbury", "Barnsley", "Batley"]
    pages = {}
    for i in range(n):
        h = base
        for t in towns:
            h = h.replace(t, f"{t}{i}")
        pages[i] = h
    return pages


# ---- centre directory -------------------------------------------------------
def test_centre_walk_every_page_one_entry_per_distinct_centre(ext, monkeypatch):
    pages = distinct_pages(24)
    calls = serve(monkeypatch, pages)
    out = run(ext, pages[0])
    assert len(calls) == 24
    assert out["schedule_type"] == "local_centres"
    assert len(out["_centres"]) == 24 * 5 and out["_centres_complete"] is True
    assert all(set(c) == {"town", "region", "country"} and c["country"] == "United Kingdom"
               for c in out["_centres"])


def test_same_town_two_centres_are_two_entries_duplicates_collapse(ext, monkeypatch):
    html = fx("centres_ils")        # page 0: Aylesbury has TWO different centres
    serve(monkeypatch, {i: html for i in range(30)})      # 24 identical pages
    out = run(ext, html)
    towns = [c["town"] for c in out["_centres"]]
    assert len(out["_centres"]) == 5 and towns.count("Aylesbury") == 2


def test_centre_regions_via_location_module(ext, monkeypatch):
    serve(monkeypatch, {i: fx("centres_ils") for i in range(30)})
    out = run(ext, fx("centres_ils"))
    by_town = {c["town"]: c["region"] for c in out["_centres"]}
    assert by_town["Barnsley"] == "Yorkshire and the Humber"
    assert by_town["Aylesbury"] == "South East"


def test_no_centre_organiser_email_or_phone_in_output(ext, monkeypatch):
    html = fx("centres_ils")
    html = html.replace("redacted@example.invalid", "jane.smith@nhs.example<br />01632 960123 / 07700 900123")
    html = html.replace("Course Administrator", "Jane Smith").replace("Course Organiser", "Bob Jones")
    html = html.replace("Course Admin<br", "Alan Turing<br")
    assert "jane.smith@nhs.example" in html and "07700 900123" in html
    serve(monkeypatch, {i: html for i in range(30)})
    out = run(ext, html)
    blob = json.dumps(out, default=str)
    for secret in ["@", "07700", "01632", "Jane Smith", "Bob Jones", "Alan Turing",
                   "Tameside and Glossop", "Buckinghamshire Healthcare", "NES Healthcare",
                   "Barnsley Hospital", "Resuscitation Education Service"]:
        assert secret not in blob, secret
    assert "Tameside" not in " ".join(c["town"] for c in out["_centres"])
    assert out["_centres"] and all("venue_name" not in c for c in out["_centres"])


def test_centres_fields(ext, monkeypatch):
    serve(monkeypatch, {i: fx("centres_ils") for i in range(30)})
    out = run(ext, fx("centres_ils"))
    assert out["event_format"] == "in_person" and out["country"] == "United Kingdom"
    assert out["venue_name"] is None and out["city"] is None and out["region"] is None
    assert out["start_date"] is None and out["end_date"] is None
    assert "sessions" not in out and "_sessions_confirmed_empty" not in out
    assert out["pricing_tiers"] == []


def test_centres_incomplete_when_walk_capped(ext, monkeypatch):
    monkeypatch.setattr(resus, "MAX_SESSION_PAGES", 3)
    pages = distinct_pages(24)
    serve(monkeypatch, pages)
    out = run(ext, pages[0])
    # an incomplete walk has not classified the page: the stored place / type stay (RDISP FV1 M1)
    assert "schedule_type" not in out and out["_centres_complete"] is False
    assert out["_walk_incomplete"] is True


def test_centres_incomplete_when_a_page_fails(ext, monkeypatch):
    pages = distinct_pages(24)
    del pages[7]                     # page 7 answers with an empty page
    serve(monkeypatch, pages)
    out = run(ext, pages[0])
    assert out["_centres_complete"] is False and "sessions" not in out


def test_centres_incomplete_when_fetch_returns_none(ext, monkeypatch):
    pages = distinct_pages(24)
    monkeypatch.setattr(resus, "fetch_html",
                        lambda url, **k: pages[0] if url.endswith("page=0") else None)
    out = run(ext, pages[0])
    assert out["_centres_complete"] is False


@pytest.mark.parametrize("title,fmt", [
    ("ILS (Immediate Life Support) Course", "in_person"),
    ("ILS Recertification (Immediate Life Support) Course", "in_person"),
    ("PILS (Paediatric Immediate Life Support) Course", "in_person"),
    ("PILS Recertification (Paediatric Immediate Life Support) Course", "in_person"),
    ("e-ILS (Immediate Life Support e-learning) Course", "hybrid"),
    ("ePILS (Paediatric Immediate Life Support) Course", "hybrid"),
])
def test_formats_per_course(ext, monkeypatch, title, fmt):
    serve(monkeypatch, {i: fx("centres_ils") for i in range(30)})
    out = run(ext, fx("centres_ils"), title=title)
    assert out["event_format"] == fmt and out["schedule_type"] == "local_centres"


def test_eils_fixture_hybrid(ext, monkeypatch):
    serve(monkeypatch, {i: fx("centres_eils") for i in range(30)})
    out = run(ext, fx("centres_eils"))
    assert out["event_format"] == "hybrid" and out["schedule_type"] == "local_centres"


# ---- explicit empty ---------------------------------------------------------
@pytest.mark.parametrize("name", ["empty_alsmodular", "empty_nlsrecert"])
def test_explicit_empty_none_published(ext, monkeypatch, name):
    html = fx(name)
    serve(monkeypatch, {0: html})
    out = run(ext, html)
    assert out["schedule_type"] == "none_published" and out["_sessions_confirmed_empty"] is True
    assert out["start_date"] is None and out["end_date"] is None
    assert out["venue_name"] is None and out["city"] is None and out["region"] is None
    assert "_centres" not in out


def _rendered_text_variant(html):
    """What a Playwright innerText/textContent read looks like: no tags, odd spacing, nbsp,
    upper-case from text-transform, curly punctuation."""
    t = re.sub(r"<[^>]+>", "\n", html)
    t = t.replace("We could not find any courses", "WE COULD  NOT FIND ANY\nCOURSES")
    return t


def test_explicit_empty_on_rendered_text(ext, monkeypatch):
    text = _rendered_text_variant(fx("empty_nlsrecert"))
    assert "<table" not in text
    assert ext._parse_page(text) == ("empty", [])
    serve(monkeypatch, {0: text})
    out = run(ext, fx("empty_nlsrecert"))
    assert out["schedule_type"] == "none_published" and out["_sessions_confirmed_empty"] is True


def test_empty_phrase_with_nbsp_entity_in_html(ext):
    html = fx("empty_alsmodular").replace("We could not find", "We could&nbsp;not   find")
    assert ext._parse_page(html)[0] == "empty"


def test_phrase_absent_is_not_empty(ext):
    assert ext._parse_page("<html><body>Course Availability, search results</body></html>")[0] == "none"


# ---- dated / no widget ------------------------------------------------------
def test_dated_is_sessions(ext, monkeypatch):
    html = fx("dated_ilsi")
    serve(monkeypatch, {i: html for i in range(30)})
    out = run(ext, html)
    assert out["schedule_type"] == "sessions" and out["sessions"]
    assert "_centres" not in out


@pytest.mark.parametrize("name", ["none_anaphylaxis", "none_blsi", "none_gic"])
def test_no_widget_schedule_type_none(ext, monkeypatch, name):
    html = fx(name)
    serve(monkeypatch, {0: html})
    out = run(ext, html)
    assert out["schedule_type"] is None and out["start_date"] is None
    assert out["sessions"] == [] and "_centres" not in out


def test_gic_invitation_only_from_the_page_text(ext, monkeypatch):
    html = fx("none_gic")
    serve(monkeypatch, {0: html})
    assert run(ext, html)["_invitation_only"] is True
    # BLSi / Anaphylaxis never claim it
    for n in ("none_blsi", "none_anaphylaxis"):
        serve(monkeypatch, {0: fx(n)})
        assert "_invitation_only" not in run(ext, fx(n))


def test_no_widget_keeps_genuine_fees(ext, monkeypatch):
    for n, price in (("none_anaphylaxis", 35.0), ("none_blsi", 80.0)):
        serve(monkeypatch, {0: fx(n)})
        assert [t["price_gbp"] for t in run(ext, fx(n))["pricing_tiers"]] == [price]


# ---- specialty --------------------------------------------------------------
TABLE = {
    "ALS: 2 Day Course (Advanced Life Support) Course": "Emergency Medicine",
    "ALS: Modular (Advanced Life Support) Course": "Emergency Medicine",
    "ALS: Recertification (Advanced Life Support) Course": "Emergency Medicine",
    "ALS: Recertification Short Course (Advanced Life Support)": "Emergency Medicine",
    "e-ALS (Advanced Life Support) Course": "Emergency Medicine",
    "OH-ALS: 2 Day Course (Out-of-Hospital Advanced Life Support) Course": "Emergency Medicine",
    "ILS (Immediate Life Support) Course": "Emergency Medicine",
    "ILS Recertification (Immediate Life Support) Course": "Emergency Medicine",
    "e-ILS (Immediate Life Support e-learning) Course": "Emergency Medicine",
    "FEEL (Focused Echocardiography in Emergency Life Support) Course": "Emergency Medicine",
    "ILSi (Immediate Life Support Instructor Course)": "Emergency Medicine",
    "BLSi (Basic Life Support Instructor Course)": "Emergency Medicine",
    "EPALS (European Paediatric Advanced Life Support) Course": "Paediatrics",
    "PILS (Paediatric Immediate Life Support) Course": "Paediatrics",
    "PILS Recertification (Paediatric Immediate Life Support) Course": "Paediatrics",
    "ePILS (Paediatric Immediate Life Support) Course": "Paediatrics",
    "NLS (Newborn Life Support) Course": "Paediatrics",
    "NLS: Recertification (Newborn Life Support) Course": "Paediatrics",
    "OH-NLS (Out-of-Hospital Newborn Life Support) Course": "Paediatrics",
    "ARNI (Advanced Resuscitation of the Newborn Infant) Course": "Paediatrics",
    "GIC (Generic Instructor Course)": "Medical Education",
    "Anaphylaxis essentials": "Allergy & Immunology",
}


@pytest.mark.parametrize("title,spec", list(TABLE.items()))
def test_specialty_table_every_title(title, spec):
    assert resus.specialty_from_title(title) == spec


def test_table_covers_all_22_courses():
    assert len(TABLE) == 22


def test_authoritative_flag_and_value_on_extract(ext, monkeypatch):
    html = fx("centres_ils")     # page text is full of 'Paediatric' menu/related links
    serve(monkeypatch, {i: html for i in range(30)})
    out = run(ext, html, title="ILS (Immediate Life Support) Course")
    assert out["specialty"] == "Emergency Medicine" and out["_specialty_authoritative"] is True


def test_unknown_title_not_authoritative_and_uses_main_content_only(ext, monkeypatch):
    html = ("<html><body><nav>Paediatric Paediatric Paediatric courses menu</nav>"
            '<article class="node node--type-course"><p>A course about managing the airway.</p>'
            '<div class="paragraph--type--related-content-list">Paediatric life support Paediatric</div>'
            '<footer>Paediatric footer</footer></article></body></html>')
    seen = {}

    def spy(title, body="", v2=False):
        seen["title"], seen["body"] = title, body
        return "Anaesthetics"
    monkeypatch.setattr(resus, "classify_specialty", spy)
    serve(monkeypatch, {0: html})
    out = run(ext, html, title="Airway Mastery Course")
    assert out["specialty"] == "Anaesthetics" and "_specialty_authoritative" not in out
    assert seen["title"] == "Airway Mastery Course"
    assert "managing the airway" in seen["body"]
    assert "aediatric" not in seen["body"]


def test_main_content_excludes_site_chrome_on_a_real_fixture():
    html = fx("none_gic")
    body = main_text(html)
    assert "The GIC Process" in body
    assert "related-content" not in body and len(body) < len(re.sub(r"<[^>]+>", " ", html))
