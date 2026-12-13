"""OB-T1 (owner 2026-12-12): a server error is "unreachable", never "gone" or a layout change; never a title built from the
URL over a stored title; a course hub is never archived while its page still lists an upcoming session.

Evidence: run 48995308655 (Group C) - rcseng.ac.uk answered /sitemap.xml and most course pages with 302 ->
/server-error?aspxerrorpath=<path> (HTTP 500); the course extractor fell back to the slug title and 39 titles like
"Advanced Trauma Life Support Atls Instructor Course 11e" were proposed; shape alarm sessions_zero:262 turned the group red.
No network, no database."""
import copy
from datetime import date, timedelta
from pathlib import Path

import pytest

import data_contract as dc
import llm_agent
import scraper
import shape
from extractors import http_fetch
from llm_agent import AgentLoop, cancel_verdict, page_cancelled

FIX = Path(__file__).parent / "fixtures"
SERVER_ERROR_HTML = (FIX / "ob1_rcseng_server_error.html").read_text(encoding="utf-8")
OWN = "https://www.rcseng.ac.uk/education-and-exams/courses/search/advanced-trauma-life-support-atls-instructor-course-11e/"
ERR = ("https://www.rcseng.ac.uk/server-error?aspxerrorpath=/education-and-exams/courses/search/"
       "advanced-trauma-life-support-atls-instructor-course-11e/")
SLUG_TITLE = "Advanced Trauma Life Support Atls Instructor Course 11e"


def fut(days):
    return (date.today() + timedelta(days=days)).strftime("%d %B %Y")


@pytest.fixture(autouse=True)
def _clean():
    http_fetch.reset_blocks()
    yield
    http_fetch.reset_blocks()


# ============================================================================ A. classifier
@pytest.mark.parametrize("url", [ERR, "https://x.org/server-error", "https://x.org/errors/", "https://x.org/error.aspx?code=1",
                                 "https://x.org/500", "https://x.org/500.html", "https://x.org/errors/503",
                                 "https://x.org/a?aspxerrorpath=/b"])
def test_server_error_page_urls(url):
    assert http_fetch.is_error_page_url(url)


@pytest.mark.parametrize("url", [OWN, "https://x.org/events/500/", "https://x.org/courses/404-surgery/",
                                 "https://x.org/events/medical-error-conference/", "https://x.org/", None, "",
                                 # Level 2: a NOT-FOUND page is the site's "does not exist" answer, never a server error
                                 "https://services.rcsed.ac.uk/errors/page-not-found", "https://x.org/404",
                                 "https://x.org/page-not-found/", "https://x.org/page-not-found?aspxerrorpath=/b"])
def test_not_server_error_pages(url):
    assert not http_fetch.is_error_page_url(url)


def test_rcsed_not_found_redirect_is_not_unreachable():
    """RCSEd answers a dead course URL with 302 -> /errors/page-not-found (HTTP 200), re-read 2026-12-12 (rows 1460, 1472,
    1476, 1480, 1530, 1533): the read falls through to RCSEd's own error-template check (error_page), as before."""
    assert http_fetch.unreachable_answer(200, "https://services.rcsed.ac.uk/events-courses/x/",
                                         "https://services.rcsed.ac.uk/errors/page-not-found") is None


def test_unreachable_answer_rules():
    assert http_fetch.unreachable_answer(500, OWN, ERR)                 # server-error redirect answering 500
    assert http_fetch.unreachable_answer(200, OWN, ERR)                 # ... even when the error page says 200
    assert http_fetch.unreachable_answer(500, OWN, OWN)                 # plain 500
    assert http_fetch.unreachable_answer(503, OWN, OWN)                 # 503
    assert http_fetch.unreachable_answer(404, OWN, ERR) is None         # a genuine 404 is gone, not unreachable
    assert http_fetch.unreachable_answer(410, OWN, OWN) is None
    assert http_fetch.unreachable_answer(200, OWN, OWN) is None
    assert http_fetch.unreachable_answer(200, ERR, ERR) is None         # an error-looking URL we ASKED for is no redirect


# ============================================================================ A. the nightly read (llm_agent)
class FakePage:
    def __init__(self, html, url):
        self._h, self.url = html, url

    def content(self):
        return self._h


class FakeBrowser:
    def __init__(self, html, status, landed):
        self.page = FakePage(html, landed)
        self.last_status = status
        self.navigated = []

    def navigate(self, url):
        self.navigated.append(url)
        return ""


class Ext:
    DETAIL_NAVIGATION = True
    SOURCE_TYPE = "course_hub"
    ALWAYS_REDETAIL = True

    def __init__(self):
        self.called = 0

    def extract_detail(self, page, shell, llm_call):
        self.called += 1
        return {"conference_name": "ATLS Instructor", "sessions": []}


def _read(contract, html, status, landed=OWN, ext=None):
    lp = AgentLoop.__new__(AgentLoop)
    lp.contract, lp.browser, lp.extractor = contract, FakeBrowser(html, status, landed), ext or Ext()
    lp.source = {"id": 5}
    shell = {"title": SLUG_TITLE, "booking_url": OWN, "title_from_url": True}
    return lp, lp.extract_detail_for_shell(shell)


@pytest.mark.parametrize("contract", [True, False])
@pytest.mark.parametrize("status,landed", [(500, ERR), (200, ERR), (500, OWN), (503, OWN), (502, OWN)])
def test_server_error_read_is_unreachable_not_gone(contract, status, landed):
    lp, merged = _read(contract, SERVER_ERROR_HTML, status, landed)
    assert merged.get("_detail_unreachable")
    assert merged["_detail_failed"] is True
    assert not merged.get("_detail_error_page")                         # never 'gone' -> never archived as gone
    assert lp.extractor.called == 0                                     # nothing is read off the error page
    assert merged.get("_title_from_url") is True                        # the shell title is a URL placeholder


def test_genuine_404_is_still_gone():
    lp, merged = _read(True, "<html><body><h1>Not found</h1></body></html>", 404, OWN)
    assert merged.get("_detail_error_page") is True
    assert not merged.get("_detail_unreachable")


def test_real_page_reads_normally():
    lp, merged = _read(True, "<html><body><h1>ATLS Instructor</h1><p>x</p></body></html>", 200, OWN)
    assert not merged.get("_detail_unreachable") and not merged.get("_detail_failed")
    assert merged["conference_name"] == "ATLS Instructor" and lp.extractor.called == 1


def test_api_fed_extractor_own_url_server_error_is_unreachable():
    class ApiExt:
        DETAIL_NAVIGATION = False

        def extract_detail(self, page, shell, llm_call):
            http_fetch.note_unreachable_answer(shell["booking_url"], "HTTP 500")
            return {"conference_name": "Whatever"}

    lp, merged = _read(True, "", None, OWN, ext=ApiExt())
    assert merged.get("_detail_unreachable") and merged["_detail_failed"] is True


# ============================================================================ A. http_fetch
def _fake_httpx(monkeypatch, status, body, final):
    def f(url, headers, timeout):
        http_fetch._attempt["final_url"] = final
        return status, body
    monkeypatch.setattr(http_fetch, "_fetch_httpx", f)


@pytest.mark.parametrize("status,final", [(500, ERR), (200, ERR), (500, OWN), (502, OWN)])
def test_fetch_html_server_error_is_unreachable(monkeypatch, status, final):
    _fake_httpx(monkeypatch, status, SERVER_ERROR_HTML, final)
    assert http_fetch.fetch_html(OWN, browser=None) is None
    assert http_fetch.last_fetch_problem["unreachable"] == 1 and http_fetch.last_fetch_problem["blocked"] == 0
    assert http_fetch.unreachable_seen(OWN)


def test_fetch_html_plain_503_without_challenge_is_unreachable(monkeypatch):
    _fake_httpx(monkeypatch, 503, "<html><body>Service Unavailable</body></html>", OWN)
    assert http_fetch.fetch_html(OWN, browser=None) is None
    assert http_fetch.last_fetch_problem["unreachable"] == 1 and http_fetch.last_fetch_problem["blocked"] == 0


def test_fetch_html_503_challenge_stays_blocked(monkeypatch):
    _fake_httpx(monkeypatch, 503, "<html><head><title>Just a moment...</title></head><body></body></html>", OWN)
    assert http_fetch.fetch_html(OWN, browser=None) is None
    assert http_fetch.last_fetch_problem["blocked"] == 1 and http_fetch.last_fetch_problem["unreachable"] == 0


def test_fetch_html_404_is_neither(monkeypatch):
    _fake_httpx(monkeypatch, 404, "nope", OWN)
    assert http_fetch.fetch_html(OWN, browser=None) is None
    assert http_fetch.last_fetch_problem["unreachable"] == 0 and http_fetch.last_fetch_problem["blocked"] == 0


def test_fetch_html_real_page_unchanged(monkeypatch):
    _fake_httpx(monkeypatch, 200, "<html>" + "<a href='/a'>a</a>" * 50 + "</html>", OWN)
    assert http_fetch.fetch_html(OWN, browser=None)
    assert http_fetch.last_fetch_problem["unreachable"] == 0


# ============================================================================ A. scraper: the row and the source
from test_scraper_contract import FakeAgent, Ext as SExt, World, _live, _stored, on, new_mod, stamp  # noqa: E402,F401


def _unreach_det(shell, agent=None):
    return {"_detail_failed": True, "_detail_unreachable": "HTTP 500", "_title_from_url": True,
            "conference_name": SLUG_TITLE, "booking_url": shell["booking_url"], "pricing_tiers": []}


def _many(monkeypatch, rows, details, shells):
    world = World({r["source_url"]: r for r in rows})
    agent = FakeAgent(shells, details, SExt())
    world.install(new_mod, monkeypatch, agent, contract_api=True)
    monkeypatch.setattr(new_mod, "_source_rows", _live({r["source_url"]: r for r in rows}))
    return world, new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})


def test_unreachable_row_proposes_nothing_and_is_kept(on):
    row = _stored(last_detail_at=stamp(-9), conference_name="ATLS Instructor Course 11E")
    w, s = _many(on, [row], {row["source_url"]: _unreach_det}, [{"title": "BTOG", "booking_url": row["source_url"]}])
    assert "update_conference" not in w.names() and "replace_pricing_tiers" not in w.names()
    assert "replace_course_sessions" not in w.names() and "insert_conference" not in w.names()
    assert w.of("mark_detail_read") == [("mark_detail_read", (1628, "failed", None), {"seen": False})]  # never error_page
    assert w.names().count("bump_last_seen") == 1                       # still on the listing: seen
    assert s["status"] == "unreachable" and "server error" in s["error_details"]


def test_unreachable_new_shell_inserts_nothing(on):
    w, s = _many(on, [], {"https://btog.org/n": _unreach_det}, [{"title": "x", "booking_url": "https://btog.org/n"}])
    assert "insert_conference" not in w.names()


def test_minority_unreachable_keeps_the_run_status(on):
    rows = [_stored(url=f"https://btog.org/{i}", id=i, last_detail_at=stamp(-9)) for i in range(1, 4)]
    from test_scraper_contract import _detail
    det = {r["source_url"]: _detail(r["source_url"]) for r in rows}
    det[rows[0]["source_url"]] = _unreach_det
    shells = [{"title": "BTOG changed", "booking_url": r["source_url"]} for r in rows]     # listing changed: all read
    w, s = _many(on, rows, det, shells)
    assert len(w.of("mark_detail_read")) == 3                           # three reads, one of them unreachable
    assert s["status"] in ("success", "partial")
    assert scraper.source_unreachable(1, 3) is False and scraper.source_unreachable(2, 3) is True
    assert scraper.source_unreachable(0, 0) is False and scraper.source_unreachable(1, 1) is True


def test_contract_off_unreachable_row_is_kept(monkeypatch):
    import test_course_hub_sync as h
    rec = h._run(monkeypatch, h._row(conference_name="ALS Provider"), _unreach_det, always=False)
    assert rec.updates == [] and rec.bumped == [5]


def test_failed_read_with_url_title_inserts_nothing(monkeypatch):
    import test_course_hub_sync as h

    def det(shell):
        return {"_detail_failed": True, "_title_from_url": True, "conference_name": shell["title"],
                "booking_url": shell["booking_url"]}
    rec = h._run(monkeypatch, None, det)
    assert rec.updates == []


def test_zero_card_listing_after_server_error_is_unreachable(monkeypatch):
    class Agent(FakeAgent):
        def list_shells(self):
            http_fetch.note_unreachable_answer("https://www.rcseng.ac.uk/news-and-events/events/calendar/", "HTTP 500")
            return []
    agent = Agent([], {}, SExt())
    monkeypatch.setattr(new_mod, "AgentLoop", lambda src: agent)
    s = new_mod.scrape_source({"id": 2, "source_name": "RCSEng", "base_url": "https://www.rcseng.ac.uk"})
    assert s["status"] == "unreachable"


# ============================================================================ A. shape: unreachable is no layout change
def _hist(n=5, sessions=262):
    return [{"shells": 48, "sessions_parsed": sessions, "header_signatures": [], "stats": {"status": "success"}}
            for _ in range(n)]


class _Store:
    rows = []

    def __init__(self, client, dry_run=False):
        pass

    def insert_shape_run(self, row):
        _Store.rows.append(row)
        return 1

    @staticmethod
    def shape_row(run_id, sid, snap, found):
        return {"stats": snap["stats"], "alarms": list(found)}


def test_unreachable_run_raises_no_shape_alarm(monkeypatch):
    import accuracy_store
    monkeypatch.setattr(accuracy_store, "Store", _Store)
    _Store.rows = []
    rec = shape.ShapeRecorder(5)
    rec.add_shells(48)
    rec.set_stat("status", "unreachable")
    assert rec.store("r1", None, history=_hist()) == []
    assert _Store.rows[-1]["alarms"] == [] and _Store.rows[-1]["stats"]["alarms_unreachable"] == ["sessions_zero:262"]
    rec2 = shape.ShapeRecorder(5)                                       # the same fingerprint on a normal run: alarm
    rec2.add_shells(48)
    rec2.set_stat("status", "success")
    assert rec2.store("r2", None, history=_hist()) == ["sessions_zero:262"]


def test_unreachable_nights_are_no_baseline_and_partial_reads_scale():
    hist = [{"shells": 0, "sessions_parsed": 0, "stats": {"status": "unreachable"}}] * 3 + _hist(3, 200)
    cur = {"shells": 48, "sessions_parsed": 190, "details_parsed": 45, "stats": {}}
    assert shape.alarms(cur, hist) == []
    # 20 of 48 reads unreachable: 110 sessions from 28 parsed pages is no "drop" against a 200 median
    cur = {"shells": 48, "sessions_parsed": 110, "details_parsed": 28, "stats": {"details_unreachable": 20}}
    assert shape.alarms(cur, _hist(5, 200)) == []
    cur["stats"] = {}
    assert shape.alarms(cur, _hist(5, 200)) == ["sessions_drop:110/200"]


def test_finish_shape_unreachable_stays_tolerated(monkeypatch):
    import accuracy_store
    monkeypatch.setattr(accuracy_store, "Store", _Store)
    rec = shape.ShapeRecorder(5)
    rec.add_shells(48)
    scraper.SHAPES[5] = rec
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "all")
    s = scraper.finish_shape({"source_id": 5, "status": "unreachable", "error_details": "x"}, history=_hist())
    assert s["status"] == "unreachable" and "shape alarm" not in s["error_details"]


# ============================================================================ B. never a title from the URL
CTX = dc.ContractContext(source_id=5, writer="scraper", today=date.today())


def test_contract_refuses_a_slug_title_over_a_stored_title():
    old = {"id": 501, "conference_name": "Advanced Trauma Life Support (ATLS®) Instructor Course 11E", "source_url": OWN,
           "booking_url": OWN}
    v = dc.check_conference({"conference_name": SLUG_TITLE}, old, CTX)
    assert "conference_name" not in v.row
    assert any(r.reason_code == dc.TITLE_FROM_URL for r in v.rejections)
    assert dc.TITLE_FROM_URL in dc.ALL_REASON_CODES and dc.TITLE_FROM_URL not in dc.SPECIFIC_RULE_CODES


def test_contract_allows_a_real_title_change_and_an_insert():
    old = {"id": 501, "conference_name": "ATLS Instructor", "source_url": OWN}
    v = dc.check_conference({"conference_name": "Advanced Trauma Life Support (ATLS®) Instructor Course 11E"}, old, CTX)
    assert v.row.get("conference_name") == "Advanced Trauma Life Support (ATLS®) Instructor Course 11E"
    assert not dc.title_from_own_url("Human Factors", {"source_url": "https://x.org/courses/human-factors-2027/"})
    assert dc.title_from_own_url("Human Factors 2027", {"source_url": "https://x.org/courses/human-factors-2027/"})
    assert not dc.title_from_own_url("Workshop", {"source_url": "https://x.org/workshop/"})     # one word: never


class _RPage:
    def __init__(self, h1):
        self.h1, self.url = h1, ERR

    def evaluate(self, js, *a):
        return self.h1 if "h1" in js else ""


def test_rcseng_courses_never_emits_the_slug_title():
    from extractors.rcseng_courses import RCSEngCoursesExtractor, RCSEngNoCoursePage
    x = RCSEngCoursesExtractor.__new__(RCSEngCoursesExtractor)
    with pytest.raises(RCSEngNoCoursePage):
        x.extract_detail(_RPage(""), {"title": SLUG_TITLE, "booking_url": OWN}, lambda p: None)


def test_rcseng_courses_shells_mark_the_url_title(monkeypatch):
    from extractors.rcseng_courses import RCSEngCoursesExtractor
    x = RCSEngCoursesExtractor.__new__(RCSEngCoursesExtractor)
    monkeypatch.setattr(x, "_fetch_sitemap_urls", lambda: [OWN])
    shells = x.list_shells_override()
    assert shells[0]["title"] == SLUG_TITLE and shells[0]["title_from_url"] is True


def test_rcseng_sitemap_server_error_registers_unreachable(monkeypatch):
    from extractors import rcseng_courses as rc

    class R:
        status_code, url, text = 500, "https://www.rcseng.ac.uk/server-error?aspxerrorpath=/sitemap.xml", "err"

        def raise_for_status(self):
            raise RuntimeError("500")

    class C:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get(self, u): return R()

    monkeypatch.setattr(rc.httpx, "Client", C)
    monkeypatch.setattr("time.sleep", lambda s: None)
    x = rc.RCSEngCoursesExtractor.__new__(rc.RCSEngCoursesExtractor)
    assert x._fetch_sitemap_urls() == []
    assert http_fetch.last_fetch_problem["unreachable"] == 1


# ============================================================================ C. course hubs: cancelled notice vs sessions
def _hub(banner_html, dates):
    rows = "".join(f"<tr><td>{d}</td><td>Leeds</td><td>Book now</td></tr>" for d in dates)
    return (f"<html><head><title>ATLS Provider</title></head><body><h1>ATLS Provider</h1>{banner_html}"
            f"<table>{rows}</table></body></html>")


@pytest.mark.parametrize("banner", ["<div class='alert'>This course has been cancelled</div>",
                                    "<div class='alert'>Cancelled</div>", "<div class='notice'>Event cancelled</div>"])
def test_marked_hub_with_an_upcoming_session_is_kept(banner):
    # D3-T1: was `== CANCEL_KEPT_LIVE_SESSIONS`; a BANNER is a notice on any page (kept + flagged through cancel_notice);
    # CANCEL_KEPT_LIVE_SESSIONS stays for a cancelled HEADING on a marked hub (test_hub_heading_cancelled_with_sessions_is_kept)
    html = _hub(banner, [fut(40)])
    assert cancel_verdict(html, hub=True) == llm_agent.CANCEL_NOTICE
    assert not page_cancelled(html, hub=True)


def test_hub_heading_cancelled_with_sessions_is_kept():
    html = _hub("", [fut(40), fut(90)]).replace("<h1>ATLS Provider</h1>", "<h1>ATLS Provider - CANCELLED</h1>")
    assert cancel_verdict(html, hub=True) == llm_agent.CANCEL_KEPT_LIVE_SESSIONS
    # OB-R1 B1: not an extractor-marked hub -> a cancelled <h1> wins (dated rows may be a sidebar / programme table)
    assert cancel_verdict(html, hub=False) == "cancelled"


def test_hub_cancelled_with_no_upcoming_session_is_cancelled():
    # D3-T1: the two banner pages below were `== "cancelled"`; a banner is a notice now, the HEADING still archives
    past = (date.today() - timedelta(days=30)).strftime("%d %B %Y")
    html = _hub("<div class='alert'>This course has been cancelled</div>", [past])
    assert cancel_verdict(html, hub=True) == llm_agent.CANCEL_NOTICE
    cancelled_rows = _hub("<div class='alert'>Cancelled</div>", []).replace(
        "<table></table>", f"<table><tr><td>{fut(40)} Leeds CANCELLED</td></tr></table>")
    assert cancel_verdict(cancelled_rows, hub=True) == llm_agent.CANCEL_NOTICE
    heading = _hub("", [past]).replace("<h1>ATLS Provider</h1>", "<h1>ATLS Provider - CANCELLED</h1>")
    assert cancel_verdict(heading, hub=True) == "cancelled"


def test_no_statement_no_verdict():
    assert cancel_verdict(_hub("", [fut(40)]), hub=True) is None
    session_badge = _hub("", [fut(40)]).replace("Book now", "<span class='status'>Cancelled</span>")
    assert cancel_verdict(session_badge, hub=True) is None


def test_nightly_read_keeps_the_hub_and_marks_it():
    # D3-T1: the banner page here was the hub-kept case; a banner is a plain notice now (no hub verdict). The hub rule
    # stays for a cancelled HEADING with upcoming sessions, and ALSO sets the cancel_notice (flagged = shown)
    html = _hub("<div class='alert'>This course has been cancelled</div>", [fut(40)])
    lp, merged = _read(True, html, 200, OWN)
    assert not merged.get("_detail_error_page") and lp.extractor.called == 1
    assert "_hub_cancel_kept" not in merged and merged["_cancel_notice"] == "This course has been cancelled"
    heading = _hub("", [fut(40)]).replace("<h1>ATLS Provider</h1>", "<h1>ATLS Provider - CANCELLED</h1>")
    lp, merged = _read(True, heading, 200, OWN)
    assert not merged.get("_detail_error_page") and lp.extractor.called == 1
    assert "still lists upcoming sessions" in merged["_hub_cancel_kept"]
    assert merged["_cancel_notice"] == "ATLS Provider - CANCELLED"     # the cancelled heading's text


def test_nightly_read_cancels_a_hub_with_nothing_upcoming():
    # D3-T1: was the banner page -> error page; a banner never archives now - only the heading does
    html = _hub("<div class='alert'>This course has been cancelled</div>", [])
    lp, merged = _read(True, html, 200, OWN)
    assert not merged.get("_detail_error_page") and merged["_cancel_notice"] == "This course has been cancelled"
    heading = _hub("", []).replace("<h1>ATLS Provider</h1>", "<h1>ATLS Provider - CANCELLED</h1>")
    lp, merged = _read(True, heading, 200, OWN)
    assert merged.get("_detail_error_page") is True


def test_scraper_flags_a_kept_hub(on):
    flags = []
    import database
    on.setattr(database, "record_contract_flag",
               lambda ctx, cid, field, code, detail="", **k: flags.append((cid, field, code)) or True, raising=False)
    from test_scraper_contract import _detail
    row = _stored(last_detail_at=stamp(-9))

    def det(shell, agent):
        d = copy.deepcopy(_detail(shell["booking_url"]))
        d["_hub_cancel_kept"] = "page shows a cancelled notice but still lists upcoming sessions; hub kept"
        return d
    w, s = _many(on, [row], {row["source_url"]: det}, [{"title": "BTOG", "booking_url": row["source_url"]}])
    assert flags == [(1628, "archived", scraper.HUB_CANCEL_KEPT_FLAG)]
    assert w.of("mark_detail_read")[-1][1][1] == "ok"
