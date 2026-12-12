"""FX1 B1: tools/unarchive_listing_drops.py restores a row only when its own page SUPPORTS the stored date, and a row is
`gone` when either read says 404/410 or its stored detail outcome is error_page. Mocked fetch, no network."""
from test_database_contract import conf_row
from tools import unarchive_listing_drops as U

PAD = "<p>Book your place on this study day.</p>" * 10


def page(body: str, title: str = "Event") -> str:
    return f"<html><head><title>{title}</title></head><body><h1>{title}</h1>{body}{PAD}</body></html>"


def row(**kw):
    d = dict(id=1, source_id=58, archived=True, start_date="2027-10-21", end_date="2027-10-21",
             booking_url="https://b.org/e1", source_url="https://b.org/e1", conference_name="BSH Haem Taster Day",
             last_detail_outcome="ok")
    d.update(kw)
    return conf_row(**d)


def ok(html, status=200):
    return lambda u: (status, u, html, False)


def test_bsh_2480_title_year_and_page_date_disagree_with_stored_start_is_date_unproven():
    # BSH #2480: stored 2027-10-21, title 'BSH Haem Taster Day 2026', own page 'Date: October 21st 2026'
    r = row(conference_name="BSH Haem Taster Day 2026")
    oc, note = U.classify(r, ok(page("<p>Date: October 21st 2026</p>", "BSH Haem Taster Day 2026")), today="2026-12-12")
    assert oc == "date_unproven", note
    assert "title year" in note


def test_page_date_in_another_year_without_title_year_is_date_unproven():
    r = row(conference_name="UK CLL Forum Clinical Sciences Day (6)")
    assert U.classify(r, ok(page("<p>Date: October 21st 2026</p>")), today="2026-12-12")[0] == "date_unproven"


def test_page_with_no_date_is_date_unproven():
    # BSH #2514 / #2518 / #3515: the page talks about 2026 and carries no date
    r = row(conference_name="UK North Myeloma Forum (5)", start_date="2027-10-08", end_date="2027-10-08")
    oc, note = U.classify(r, ok(page("<p>The 2026 forum brings together the myeloma community.</p>")), today="2026-12-12")
    assert oc == "date_unproven" and "not found" in note


def test_yearless_date_does_not_prove_the_year():
    r = row(conference_name="Study Day")
    assert U.classify(r, ok(page("<p>Thursday 21 October</p>")), today="2026-12-12")[0] == "date_unproven"


def test_stored_date_on_the_page_with_its_year_is_page_ok():
    r = row(conference_name="BSH Haem Taster Day 2027")
    assert U.classify(r, ok(page("<p>Date: October 21st 2027</p>")), today="2026-12-12")[0] == "page_ok"
    # a range whose year follows the last day, and a JSON-LD startDate, count too
    assert U.classify(row(), ok(page("<p>21-22 October 2027, Birmingham</p>")), today="2026-12-12")[0] == "page_ok"
    ld = '<script type="application/ld+json">{"@type":"Event","startDate":"2027-10-21T09:00"}</script>'
    assert U.classify(row(), ok(page(ld + "<p>Join us.</p>")), today="2026-12-12")[0] == "page_ok"


def test_rcsed_1728_stored_error_page_is_gone_even_when_the_browser_says_200():
    r = row(id=1728, source_id=28, conference_name="Oncoplastic Breast Surgery Course (Ajman University UAE)",
            start_date="2027-01-23", end_date="2027-01-23", last_detail_outcome="error_page")
    oc, note = U.classify(r, ok(page("<p>23 January 2027</p>")), today="2026-12-12")
    assert oc == "gone" and "error_page" in note


def test_plain_read_404_makes_the_row_gone_when_the_browser_says_200():
    r = row(conference_name="Course")
    oc, note = U.classify(r, ok(page("<p>21 October 2027</p>")), today="2026-12-12", plain_fetch=lambda u: 404)
    assert oc == "gone" and "plain read HTTP 404" in note
    assert U.classify(r, ok(page("<p>21 October 2027</p>")), today="2026-12-12", plain_fetch=lambda u: 200)[0] == "page_ok"
    # a plain read that fails (transport) is no disagreement
    def boom(u):
        raise TimeoutError()
    assert U.classify(r, ok(page("<p>21 October 2027</p>")), today="2026-12-12", plain_fetch=boom)[0] == "page_ok"


def test_date_unproven_is_listed_and_not_restored(monkeypatch):
    from test_oa1_unarchive import arch, conf, setup, fetch_map
    sb = setup(monkeypatch, [arch(1)])
    lines = []
    res = U.check_pages(sb, 30, [], True, out=lines.append, fetch=fetch_map({"https://x.org/e1": (200, page("<p>TBC</p>"))}))
    assert dict(res["results"]) == {1: "date_unproven"}
    assert conf(sb, 1)["archived"] is True
    assert any("stays archived [date_unproven] id=1" in l for l in lines)
    assert any("date_unproven" in l and l.startswith("source |") for l in lines)
