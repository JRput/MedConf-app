"""FW10-T2 (owner rule 2026-12-09, UX_ROADMAP/BRIEF_F_DATA_ACCURACY.md "NEW values vs STORED values": "fix the reading,
not the deleting"; acceptance "no genuine ticket price lost on any source"). Each reader is proven on the LIVE page.

  1. BTOG #1628 - the live HTML writes "<td>label</td>\\n<td>£360 ...</td>"; the line text split on those source newlines,
     so the label-only "Sponsor industry rate" row looked like a heading and cut the table above the £360 non-sponsor
     industry row (the saved rendered-text fixture had TAB cells, which is why test_btog_pricing.py passed).
  2. RCSEng courses - each session's "Pricing notes:" panel is collapsed on the live page, where innerText falls back to
     textContent ("Full price: £225.00Affiliate: £135.00 (40% Discount)Member: ...", one line), so no note parsed and the
     row fell back to a bare "Course fee"; member lines carry "(40% Discount)"; START #544 prices its Mangalore session in
     rupees. Professional Passport pages also print "Course bundle options" (single course / full package, members /
     non-members).
  3. EANM-listed UCG Conferences events (#2250, #2261) - the event's own /registration page shows one pass list per price
     tab (Earlybird / Final / Virtual); discovery's sweep of the homepage summary list (no tab names, each in-person label
     twice) could keep only the Virtual rows. Side items (abstract review, certificate, CME credits alone, exhibitor,
     sponsor) and the add-ons / order summary are never read.
Live pages saved 2026-12-09 with the production fetch / browser path (default agent, robots.txt allowed), scripts, images,
e-mail addresses and phone numbers removed: test_fixtures/fw10/. Each test failed on c7778ec except the guards marked
"guard" (the UCG guards fail there too: the reader did not exist). Nothing here touches the network or a database; the
RCSEng fixtures carry one inline rule (.pricePanel display:none) that reproduces the live stylesheet's collapsed panel.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import data_contract as dc
import evidence
import fee_rules
from evidence import EvidenceText as E

FW10 = Path(__file__).parent / "test_fixtures" / "fw10"


def fx(name: str) -> str:
    return (FW10 / name).read_text(encoding="utf-8")


def ctx(sid, corpus=(), **kw):
    return dc.ContractContext(sid, "scraper", today="2026-12-09", corpus=list(corpus), **kw)


def test_contract_version_bumped():
    assert dc.CONTRACT_VERSION >= "2026-12-09.7"          # FW10 (OR-TA bumped it to 2026-12-10.1)


# ============================================================================================ 1. BTOG #1628
BTOG_URL = "https://btog.org/25th-btog-annual-conference-2027/"
BTOG_CONF = {"conference_name": "25th BTOG Annual Conference 2027", "start_date": "2027-03-03", "end_date": "2027-03-05",
             "source_url": BTOG_URL}


def test_btog_live_page_keeps_the_owners_five_tickets_incl_the_non_sponsor_industry_rate():
    from extractors.btog import _extract_pricing
    tiers = _extract_pricing(fx("btog_1628_2026-12-09.html"), BTOG_CONF)
    got = sorted((t["price_gbp"], t["tier_label"].split()[0]) for t in tiers)
    assert got == [(220.0, "Per"), (330.0, "Concessionary"), (330.0, "Non-profit"), (360.0, "Non-sponsors"),
                   (600.0, "Full")]
    k360 = next(t for t in tiers if t["price_gbp"] == 360.0)
    assert k360["tier_label"] == "Non-sponsors industry rate" and "£360 +VAT per day" in k360["evidence_text"]


def test_btog_live_page_tiers_pass_the_contract_on_that_page():
    from extractors.btog import _extract_pricing
    html = fx("btog_1628_2026-12-09.html")
    tiers = [dict(t, evidence_url=BTOG_URL) for t in _extract_pricing(html, BTOG_CONF)]
    page = E(BTOG_URL, "own_page", "page", evidence.text_from_html(html), evidence.main_headings(html),
             evidence.main_text(html))
    v = dc.check_tiers(tiers, BTOG_CONF, ctx(14, [page]))
    assert sorted(k["price_gbp"] for k in v.kept) == [220.0, 330.0, 330.0, 360.0, 600.0], v.rejected


@pytest.mark.parametrize("price", [85.0, 770.0, 275.0, 25.0, 120.0, 123.0, 105.0, 300.0])
def test_guard_btog_live_page_non_tickets_still_refused(price):
    """guard: dinner 85, sponsor / agency 770 / 275, refund admin 25, hotels, scholarship 300."""
    from extractors.btog import _extract_pricing
    assert price not in [t["price_gbp"] for t in _extract_pricing(fx("btog_1628_2026-12-09.html"), BTOG_CONF)]


def test_btog_line_text_ignores_source_newlines_between_cells():
    from extractors.btog import _html_to_lines_text
    html = "<table><tr>\n<td>Non-sponsors industry rate</td>\n<td>£360&nbsp;+VAT&nbsp;per day</td>\n</tr></table>"
    assert _html_to_lines_text(html) == "Non-sponsors industry rate\t £360 +VAT per day"


# ============================================================================================ 2. RCSEng courses
RCS = "https://www.rcseng.ac.uk/education-and-exams/courses/search/"
RCS_PAGES = {
    515: ("rcseng_515_2026-12-09.html", "core-skills-in-laparoscopic-surgery/", "Core Skills in Laparoscopic Surgery course"),
    523: ("rcseng_523_2026-12-09.html", "influencing-how-to-make-a-positive-impact-in-leadership/",
          "Influencing: How to make a positive impact in leadership"),
    534: ("rcseng_534_2026-12-09.html", "practice-mrcs-osce-anatomy/", "Practice MRCS OSCE - Anatomy course"),
    542: ("rcseng_542_2026-12-09.html",
          "step-up-your-surgical-responsibility-clinical-skills-and-confident-decision-making-01e/",
          "Step up your surgical responsibility - clinical skills and confident decision making 01E"),
    544: ("rcseng_544_2026-12-09.html", "systematic-training-in-acute-illness-recognition-and-treatment-start/",
          "Systematic Training in Acute Illness Recognition and Treatment (START) course"),
    545: ("rcseng_545_2026-12-09.html", "teamwork-how-to-lead-a-team-that-thrives/",
          "Professional Passport: Teamwork: how to lead a team that thrives"),
    548: ("rcseng_548_2026-12-09.html", "what-makes-a-successful-leader/",
          "Professional Passport: What makes a successful leader?"),
}


@pytest.fixture(scope="module")
def pw_page():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as e:  # browser binary missing
        pw.stop()
        pytest.skip(f"chromium unavailable: {e}")
    page = browser.new_page()
    yield page
    browser.close()
    pw.stop()


def _rcseng(pw_page, cid):
    from extractors.rcseng_courses import RCSEngCoursesExtractor as X
    name, slug, title = RCS_PAGES[cid]
    url = RCS + slug
    html = fx(name)
    pw_page.set_content(html)
    ext = X.__new__(X)
    ext._extract_description = lambda *a, **k: None
    out = ext.extract_detail(page=pw_page, shell={"title": title, "booking_url": url}, llm_call=lambda p: None)
    page = E(url, "own_page", "page", evidence.text_from_html(html), evidence.main_headings(html), evidence.main_text(html))
    conf = {"conference_name": title, "source_url": url, "event_type": "course", "schedule_type": "sessions"}
    tiers = [dict(t, session_id=t.get("_session_idx")) for t in out["pricing_tiers"]]
    return tiers, dc.check_tiers(tiers, conf, ctx(5, [page]))


def _kept(v):
    return {(k["tier_label"], k["price_gbp"], k["currency"]) for k in v.kept}


@pytest.mark.parametrize("cid,member", [(534, 135.0), (542, 809.1)])
def test_rcseng_member_price_of_each_session_is_read_with_its_label(pw_page, cid, member):
    """#534 / #536 "Member: £135.00 (40% Discount)", #542 "Member: £809.10 (10% Discount)" (course fee £899) - read from
    each session's collapsed Pricing notes panel under the page's own labels."""
    tiers, v = _rcseng(pw_page, cid)
    full = {534: 225.0, 542: 899.0}[cid]
    assert ("Member", member, "GBP") in _kept(v) and ("Full price", full, "GBP") in _kept(v)
    assert ("Affiliate", member, "GBP") in _kept(v)
    assert not any(t["tier_label"] == "Course fee" for t in tiers)
    assert not v.rejected, v.rejected


def test_rcseng_515_full_price_945_and_grade_prices_not_the_pgcert_module_price(pw_page):
    """#515: the session panel prints Full price £945 and STM / Fellow / Affiliate £850 (10% discount). The stored
    'standard price' £300 is the PGCert MIS module price in the overview, not a course ticket - never read."""
    tiers, v = _rcseng(pw_page, 515)
    kept = _kept(v)
    assert ("Full price", 945.0, "GBP") in kept
    assert {("STM", 850.0, "GBP"), ("Fellow", 850.0, "GBP"), ("Affiliate", 850.0, "GBP")} <= kept
    assert 300.0 not in {t["price_gbp"] for t in tiers}


def test_rcseng_544_start_mangalore_session_is_priced_in_rupees_not_the_uk_summary(pw_page):
    """#544: the only session (Mangalore, 28 Dec 2026) prints 'Full price: ₹5,500.00'; the £299 in the summary is the
    UK London price with no UK session listed. The stored ₹5,500 'Full price' was right; '£299 Course fee' was not."""
    tiers, v = _rcseng(pw_page, 544)
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in tiers] == [("Full price", 5500.0, "INR")]
    assert _kept(v) == {("Full price", 5500.0, "INR")}


BUNDLE = {("Single course enrolment · Non-members", 49.0, "GBP"), ("Single course enrolment · Members", 19.6, "GBP"),
          ("Full package (bundle of all eight courses) · Non-members", 199.0, "GBP"),
          ("Full package (bundle of all eight courses) · Members", 79.6, "GBP")}


@pytest.mark.parametrize("cid", [523, 545, 548])
def test_rcseng_professional_passport_bundle_options_are_read(pw_page, cid):
    """#523/#545/#546/#548: "Non-Members: £49 per course", "Members: £19.60 per course", "Non-Members: £199 for all eight
    courses", "Members: £79.60" - each under its option and audience, the package labelled as a bundle."""
    tiers, v = _rcseng(pw_page, cid)
    assert BUNDLE <= _kept(v), v.rejected
    assert all(t.get("_session_idx") is None for t in tiers if "·" in t["tier_label"])


def test_rcseng_545_session_member_price_and_bundle(pw_page):
    tiers, v = _rcseng(pw_page, 545)
    assert {("Full price", 99.0, "GBP"), ("Member", 59.4, "GBP")} <= _kept(v)


def test_guard_rcseng_523_discount_note_still_not_a_price(pw_page):
    """guard (FW8): "a 40% discount worth £40" is never read; the summary £49 stays."""
    tiers, v = _rcseng(pw_page, 523)
    assert 40.0 not in {t["price_gbp"] for t in tiers}
    assert ("Course fee", 49.0, "GBP") in _kept(v)


def test_rcseng_price_notes_parser_html_discount_and_currency():
    from extractors.rcseng_courses import RCSEngCoursesExtractor as X
    html = ("<h4>Pricing notes:</h4><p>\n  Full price: £225.00<br>Affiliate: £135.00 (40% Discount)<br>Member: £135.00 "
            "(40% Discount)<br><br />\n<p><strong>Course Fees:</strong></p><p>Please note, we require full payment.</p></p>")
    assert X._price_note_lines(html) == [("Full price", 225.0, "GBP"), ("Affiliate", 135.0, "GBP"), ("Member", 135.0, "GBP")]
    assert X._price_note_lines("Pricing notes:\nFull price: ₹5,500.00") == [("Full price", 5500.0, "INR")]
    # guard: prose and the discount-worth sentence are not priced notes
    assert X._price_notes("Please note, members receive a 10% discount (worth £99.90).") == []
    assert X._price_notes("Full price: £225.00 plus VAT and parking") == []


# ============================================================================================ 3. EANM / UCG Conferences
def _ucg(name):
    return json.loads(fx(name))


GASTRO = "ucg_gastroenterology_registration_tabs_2026-12-09.json"
DENTAL = "ucg_dental_registration_tabs_2026-12-09.json"


def _ucg_verdict(name):
    from extractors.eanm import EanmExtractor as X
    d = _ucg(name)
    tiers, ev = X.ucg_tiers_from_tabs(d["title"], d["url"], d["tabs"])
    corpus = [E(t["url"], t["identity"], "page", t["text"]) for t in ev]
    conf = {"conference_name": d["title"], "source_url": "https://eanm.org/stec_event/x/"}
    return tiers, dc.check_tiers(tiers, conf, ctx(51, corpus))


def test_ucg_2250_in_person_and_virtual_tickets_are_read_with_labels_that_say_which():
    tiers, v = _ucg_verdict(GASTRO)
    kept = {(k["tier_label"], k["price_gbp"]) for k in v.kept}
    assert {("In person · Earlybird · Speaker/Poster/Delegate 1 Day Entry", 150.0),
            ("In person · Earlybird · Speaker/Poster/Delegate Package", 299.0),
            ("In person · Earlybird · Student Fee (ID card required)", 125.0),
            ("In person · Final · Speaker/Poster/Delegate 1 Day Entry", 300.0),
            ("In person · Final · Speaker/Poster/Delegate Package", 598.0),
            ("In person · Final · Student Fee (ID card required)", 300.0),
            ("Virtual · Speaker/Poster Package", 100.0), ("Virtual · Delegate/Listener Package", 90.0),
            ("Virtual · Student Fee (ID card required)", 70.0)} <= kept, v.rejected
    assert {k["currency"] for k in v.kept} == {"USD"}
    assert all(k["evidence_url"] == "https://gastroenterology.ucgconferences.com/registration" for k in v.kept)
    eb = {k["tier_label"]: k["is_early_bird"] for k in v.kept}
    assert eb["In person · Earlybird · Speaker/Poster/Delegate Package"] is True
    assert eb["In person · Final · Speaker/Poster/Delegate Package"] is False


def test_ucg_2261_in_person_and_virtual_tickets_are_read():
    tiers, v = _ucg_verdict(DENTAL)
    kept = {(k["tier_label"], k["price_gbp"]) for k in v.kept}
    assert {("In person · Early Bird · Speaker/Poster/Delegate 1 day entry", 125.0),
            ("In person · Early Bird · Speaker/Poster", 200.0), ("In person · Early Bird · Delegate Package", 150.0),
            ("In person · Final Fee · Speaker/Poster/Delegate Package", 598.0),
            ("Virtual · Speaker/Poster Package", 100.0), ("Virtual · Delegate/Listener Package", 90.0)} <= kept, v.rejected


@pytest.mark.parametrize("name", [GASTRO, DENTAL])
def test_guard_ucg_side_charges_are_never_read(name):
    """guard: abstract review / publication, certificates, CME credits sold alone, exhibitor, sponsor, visa letter,
    co-author / room / breakfast add-ons, subtotal / total."""
    tiers, v = _ucg_verdict(name)
    labels = " | ".join(t["tier_label"] for t in tiers).lower()
    for word in ("abstract", "certificate", "exhibitor", "sponsor", "visa", "publication", "co-author", "occupancy",
                 "breakfast", "subtotal", "total"):
        assert word not in labels, word
    assert not any("credits" in t["tier_label"].lower() and "attendance" not in t["tier_label"].lower() for t in tiers)
    for amount in (50.0, 130.0, 4000.0, 8000.0, 1250.0):
        assert amount not in {t["price_gbp"] for t in tiers}


def test_guard_ucg_tab_that_does_not_name_the_event_reads_nothing():
    from extractors.eanm import EanmExtractor as X
    d = _ucg(GASTRO)
    assert X.ucg_tiers_from_tabs("Another Conference on Something Else 2027", d["url"], d["tabs"]) == ([], [])


def test_guard_ucg_tabs_showing_the_same_list_read_nothing():
    """guard: a click that did not switch the price phase (two tabs, one pass list) is not evidence of either phase."""
    from extractors.eanm import EanmExtractor as X
    d = _ucg(GASTRO)
    same = {"Earlybird": d["tabs"]["Earlybird"], "Final": d["tabs"]["Earlybird"]}
    assert X.ucg_tiers_from_tabs(d["title"], d["url"], same) == ([], [])


def test_ucg_registration_url_and_tab_names():
    from extractors.eanm import EanmExtractor as X
    assert X.ucg_registration_url("https://gastroenterology.ucgconferences.com/") == \
        "https://gastroenterology.ucgconferences.com/registration"
    assert X.ucg_registration_url("https://www.ucgconferences.com/") is None
    assert X.ucg_registration_url("https://eanm.org/x") is None
    assert X.ucg_tab_names(_ucg(DENTAL)["tabs"]["Virtual"]) == ["Early Bird", "Final Fee", "Virtual"]


def test_guard_ucg_reader_respects_robots(monkeypatch):
    """guard: a robots-disallowed registration page is never opened."""
    import robots_gate
    from extractors.eanm import EanmExtractor as X
    monkeypatch.setattr(robots_gate, "allowed", lambda url: False)
    ext = X.__new__(X)

    class _Boom:
        @property
        def context(self):
            raise AssertionError("browser used despite robots.txt")
    ext.browser = type("B", (), {"page": _Boom()})()
    assert ext._ucg_pricing("16th World Gastroenterology", "https://gastroenterology.ucgconferences.com/") is None


def test_guard_fee_rules_still_refuse_the_side_labels():
    for label in ("Visa Invitation Letter", "Paper publication", "Certificate (Mandatory)", "Subtotal", "Total"):
        ok, _code, _d = fee_rules.label_verdict(label, event_years={"2026"}, in_fee_table=True)
        assert not ok, label
