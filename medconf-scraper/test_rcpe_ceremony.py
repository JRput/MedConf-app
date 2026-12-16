"""RCPE (source 30): ceremony cards are never listed (owner, 2026-12-16); every other card is listed as before."""
import extractors.rcpe as rcpe
from extractors.rcpe import RCPEExtractor, is_ceremony


def _row(href, title, lozenge, date_text="12 March 2027"):
    return (
        '<div class="views-row">'
        f'<a class="card-event-teaser" href="{href}">'
        f'<span class="tag-lozenge">{lozenge}</span>'
        f'<h3 class="card-event-teaser__title"><span>{title}</span></h3>'
        f'<span class="icon-date">{date_text}</span>'
        '</a></div>'
    )


PAGE0 = (
    "<html><body>"
    + _row("/events/mrcpuk-diploma-ceremony-march-2027", "MRCP(UK) Diploma Ceremony", "College Meetings &amp; Ceremonies")
    + _row("/events/cardiology-symposium-2027", "Cardiology Symposium 2027", "Conferences &amp; Symposia")
    + _row("/events/diploma-ceremonies-june-2027", "MRCP(UK) Diploma Ceremonies - June", "College Meetings &amp; Ceremonies")
    + _row("/events/evening-medical-update-may", "Evening Medical Update: Renal", "Evening Medical Updates")
    + '<nav class="vsc-pager"></nav></body></html>'
)


def test_is_ceremony():
    assert is_ceremony("MRCP(UK) Diploma Ceremony")
    assert is_ceremony("Diploma Ceremonies - June")
    assert not is_ceremony("Cardiology Symposium 2027")
    assert not is_ceremony("Ceremonial medicine")  # whole word only
    assert not is_ceremony(None)


def test_listing_skips_ceremonies_and_keeps_the_rest(monkeypatch):
    pages = {rcpe.LISTING_URL: PAGE0}
    monkeypatch.setattr(rcpe, "fetch_html", lambda url, browser=None: pages.get(url))
    shells = RCPEExtractor({"id": 30}).list_shells_override()
    titles = [s["title"] for s in shells]
    assert titles == ["Cardiology Symposium 2027", "Evening Medical Update: Renal"]
    assert shells[0]["booking_url"] == "https://www.rcpe.ac.uk/events/cardiology-symposium-2027"


def test_page_of_only_ceremonies_does_not_stop_paging(monkeypatch):
    page1 = "<html>" + _row("/events/x-symposium", "X Symposium", "Conferences &amp; Symposia") + "</html>"
    pages = {
        rcpe.LISTING_URL: "<html>" + _row("/events/c1", "Diploma Ceremony", "College Meetings &amp; Ceremonies") + "</html>",
        f"{rcpe.LISTING_URL}?page=1": page1,
    }
    monkeypatch.setattr(rcpe, "fetch_html", lambda url, browser=None: pages.get(url))
    shells = RCPEExtractor({"id": 30}).list_shells_override()
    assert [s["title"] for s in shells] == ["X Symposium"]


def test_archive_tool_picks_only_live_ceremony_rows():
    from tools.archive_rcpe_ceremonies import candidates
    rows = [
        {"id": 1889, "conference_name": "MRCP(UK) Diploma Ceremony", "archived": False},
        {"id": 1, "conference_name": "Cardiology Symposium", "archived": False},
        {"id": 2, "conference_name": "Diploma Ceremony", "archived": True},
    ]
    assert [r["id"] for r in candidates(rows)] == [1889]
