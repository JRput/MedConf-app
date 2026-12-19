"""RCEM fee tables (flag 2026-12-18, Annual Conference 2026 Boxset, source 7).

The boxset page has a 'On-demand fees | Member | Non-member' table and an 'LMIC On-demand fees | Member' table. The
old reader took the first £ cell of each row and glued the second into the label ('Associate specialist /
specialist / consultant £975' stored at £725), lost the 3 non-member prices and dropped the LMIC caption. Pages saved
from rcem.ac.uk on 18 Dec 2026 (e-mails replaced)."""
from pathlib import Path

import pytest

import data_contract as dc
import evidence
from extractors.rcem import RCEMExtractor

FIX = Path(__file__).parent / "test_fixtures"


def _ext():
    e = RCEMExtractor.__new__(RCEMExtractor)
    e.source_id = 7
    return e


@pytest.fixture(scope="module")
def pw_page():
    sync_api = pytest.importorskip("playwright.sync_api")
    pw = sync_api.sync_playwright().start()
    try:
        browser = pw.chromium.launch()
    except Exception as e:
        pw.stop()
        pytest.skip(f"chromium unavailable: {e}")
    page = browser.new_page()
    page.route("**/*", lambda r: r.abort())
    yield page
    browser.close()
    pw.stop()


def _read(pw_page, name):
    html = (FIX / name).read_text()
    pw_page.set_content(html, wait_until="domcontentloaded")
    return html, [(t["tier_label"], t["price_gbp"]) for t in _ext()._extract_pricing(pw_page)]


def test_boxset_member_and_non_member_columns_and_lmic_caption(pw_page):
    _, got = _read(pw_page, "rcem_boxset_2026-12-18.html")
    assert got == [
        ("Associate specialist / specialist / consultant · Member", 725.0),
        ("Associate specialist / specialist / consultant · Non-member", 975.0),
        ("Resident doctor / specialty doctor / ACP / tACP / nurse / allied health professional · Member", 650.0),
        ("Resident doctor / specialty doctor / ACP / tACP / nurse / allied health professional · Non-member", 900.0),
        ("Student / foundation doctor / retired clinician · Member", 215.0),
        ("Student / foundation doctor / retired clinician · Non-member", 465.0),
        ("LMIC · Member all grades except student / retired", 120.0),
        ("LMIC · Member student / retired", 60.0),
    ]


def test_column_heading_and_merged_first_column_are_kept(pw_page):
    _, cam = _read(pw_page, "rcem_cambridge_trauma_2026-12-18.html")
    assert cam[0] == ("Non-member all grades except student / retired · Both days", 470.0)
    assert [p for _, p in cam] == [470.0, 420.0, 230.0, 180.0]
    _, emsas = _read(pw_page, "rcem_emsas_conf_2026-12-18.html")
    assert emsas == [("Virtual fees full conference · Non-member all grades except student / retired", 480.0),
                     ("Virtual fees full conference · Non-member student / retired", 430.0),
                     ("Virtual fees full conference · Member all grades except student / retired", 240.0),
                     ("Virtual fees full conference · Member student / retired", 190.0)]


@pytest.mark.parametrize("name,prices", [
    ("rcem_obstetric_2026-12-18.html", [240.0, 215.0, 140.0, 95.0]),
    ("rcem_transition_2026-12-18.html", [235.0, 210.0, 115.0, 90.0]),
    ("rcem_greened_2026-12-18.html", [235.0, 210.0, 115.0, 90.0]),
    ("rcem_airx_2026-12-18.html", [240.0, 215.0, 120.0, 95.0]),
])
def test_plain_two_column_pages_are_unchanged(pw_page, name, prices):
    # the 18 events already right keep their labels word for word
    _, got = _read(pw_page, name)
    assert got == list(zip(["Non-member all grades except student / retired", "Non-member student / retired",
                            "Member all grades except student / retired", "Member student / retired"], prices))


def test_every_boxset_price_passes_the_contract_on_its_own_page(pw_page):
    html = (FIX / "rcem_boxset_2026-12-18.html").read_text()
    pw_page.set_content(html, wait_until="domcontentloaded")
    tiers = _ext()._extract_pricing(pw_page)
    ctx = dc.ContractContext(source_id=7, writer="scraper", corpus=[{
        "url": "https://rcem.ac.uk/on-demand/annual-conference-2026-boxset/", "identity": "own_page", "kind": "page",
        "text": evidence.main_text(html)}])
    v = dc.check_tiers(tiers, {"conference_name": "Annual Conference 2026 Boxset", "start_date": "2027-04-28"}, ctx)
    assert len(v.kept) == 8 and not v.rejected


def test_two_prices_without_column_names_are_refused():
    grid = [["Consultant", "£725", "£975"], ["Student", "£215", "£465"]]
    assert _ext()._tiers_from_grid(grid) is None
    assert _ext()._tiers_from_tables([grid, [["Member student / retired", "£95"]]]) == [
        {"tier_label": "Member student / retired", "price_gbp": 95.0, "currency": "GBP", "is_early_bird": False,
         "early_bird_deadline": None}]


def test_member_column_under_a_non_member_row_is_refused():
    grid = [["Fees", "Member"], ["Non-member all grades", "£240"]]
    assert _ext()._tiers_from_grid(grid) is None
