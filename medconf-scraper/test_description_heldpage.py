"""FV-B H1: the page handed to description_scrape is the event's OWN page, never a sub-page an extractor navigated to.
Fake browser + extractor; no network."""
import llm_agent
from llm_agent import AgentLoop

EVENT_URL = "https://congress.example.org/2027/"
EVENT_HTML = "<html><body><main>Own page: the congress covers heart failure.</main></body></html>"
SUB_URL = "https://congress.example.org/2027/registration/"
SUB_HTML = "<html><body><main>Registration fees and venue hotel bookings.</main></body></html>"


class _Page:
    def __init__(self):
        self.url, self._html = "about:blank", ""

    def content(self):
        return self._html


class _Browser:
    def __init__(self, redirect_to=None):
        self.page = _Page()
        self.redirect_to = redirect_to

    def navigate(self, url):
        self.page.url = self.redirect_to or url
        self.page._html = EVENT_HTML

    def goto_sub(self, url, html):
        self.page.url, self.page._html = url, html

    def get_page_text(self):
        return ""


class _NavigatingExtractor:
    """Like ESMO / RCOG: walks the shared browser to a sub-page and never comes back."""
    DISCOVERY_ENABLED = False

    def __init__(self, browser, come_back=False):
        self.browser, self.come_back = browser, come_back

    def extract_detail(self, page, shell, llm_call):
        self.browser.goto_sub(SUB_URL, SUB_HTML)
        if self.come_back:
            self.browser.goto_sub(EVENT_URL, EVENT_HTML + "<!-- expanded -->")
        return {"conference_name": "Congress 2027"}


def _agent(browser, extractor):
    a = object.__new__(AgentLoop)
    a.browser, a.extractor, a.source = browser, extractor, {"id": 1}
    a._llm_call = None
    for name in ("_drop_nav_venue", "_ensure_submission_info", "_discover_missing"):
        setattr(a, name, lambda *args, **kw: None)
    a._merge_shell_and_detail = lambda shell, detail: dict(detail)
    return a


def test_sub_page_navigated_by_the_extractor_is_not_the_held_page():
    b = _Browser()
    a = _agent(b, _NavigatingExtractor(b))
    merged = a.extract_detail_for_shell({"title": "Congress 2027", "booking_url": EVENT_URL})
    assert merged["_page_url"] == EVENT_URL
    assert "Own page" in merged["_page_html"] and "Registration fees" not in merged["_page_html"]


def test_post_extractor_snapshot_used_when_still_on_the_event_url():
    b = _Browser()
    a = _agent(b, _NavigatingExtractor(b, come_back=True))
    merged = a.extract_detail_for_shell({"title": "Congress 2027", "booking_url": EVENT_URL + "?utm=1#x"})
    assert merged["_page_url"] == EVENT_URL
    assert "expanded" in merged["_page_html"]


def test_redirect_after_navigation_is_still_the_own_page():
    b = _Browser(redirect_to="https://congress.example.org/en/2027")
    ex = _NavigatingExtractor(b)
    ex.extract_detail = lambda page, shell, llm_call: {"conference_name": "Congress 2027"}
    a = _agent(b, ex)
    merged = a.extract_detail_for_shell({"title": "Congress 2027", "booking_url": EVENT_URL})
    assert merged["_page_url"] == "https://congress.example.org/en/2027"
    assert "Own page" in merged["_page_html"]


def test_same_page_rule():
    f = llm_agent._same_page
    assert f("https://a.org/x/", "https://a.org/x?y=1#z")
    assert f("https://WWW.a.org/x", "https://a.org/x")
    assert not f("https://a.org/x", "https://a.org/x/registration")
    assert not f("https://a.org/x", "https://b.org/x")
    assert not f(None, "https://a.org/x")


# ---------------------------------------------------------------- N4: snapshot just before the extractor leaves
SHELL_HTML = "<html><body><div id=app></div></body></html>"          # what the load event holds (unrendered)
RENDERED_HTML = "<html><body><main>Rendered own page: programme, topics and speakers.</main></body></html>"
REG_URL = EVENT_URL + "registration"


class _RPage:
    """Fake Playwright page: goto() swaps the document; wait_for_timeout() lets the own page render."""

    def __init__(self):
        self.url, self._html = "about:blank", ""

    def content(self):
        return self._html

    def goto(self, url, wait_until="load", timeout=0):
        self.url = url
        self._html = SHELL_HTML if url.rstrip("/") == EVENT_URL.rstrip("/") else SUB_HTML

    def wait_for_timeout(self, ms):
        if self.url.rstrip("/") == EVENT_URL.rstrip("/"):
            self._html = RENDERED_HTML


class _RBrowser:
    def __init__(self):
        self.page = _RPage()

    def navigate(self, url):
        self.page.goto(url, wait_until="load", timeout=1)

    def get_page_text(self):
        return ""


class _EsmoLike:
    """br.navigate(own) (reload), wait + scroll until rendered, then br.navigate(/registration) and stay there."""
    DISCOVERY_ENABLED = False

    def __init__(self, browser, via="navigate"):
        self.browser, self.via = browser, via

    def _go(self, url):
        if self.via == "navigate":
            self.browser.navigate(url)
        else:
            self.browser.page.goto(url, wait_until="load", timeout=1)

    def extract_detail(self, page, shell, llm_call):
        self._go(EVENT_URL)
        self.browser.page.wait_for_timeout(8000)
        self._go(REG_URL)
        return {"conference_name": "Congress 2027"}


def _run(extractor_cls=_EsmoLike, via="navigate", **kw):
    b = _RBrowser()
    b.navigate(EVENT_URL)                                          # the load event: an unrendered shell
    a = _agent(b, extractor_cls(b, via=via))
    return b, a.extract_detail_for_shell({"title": "Congress 2027", "booking_url": EVENT_URL})


def test_n4_rendered_own_page_is_kept_when_the_extractor_navigates_to_registration():
    b, merged = _run()
    assert merged["_page_url"] == EVENT_URL
    assert "Rendered own page" in merged["_page_html"]             # not the unrendered shell, not the registration page
    assert "Registration fees" not in merged["_page_html"]


def test_n4_works_when_the_extractor_calls_page_goto_directly():
    b, merged = _run(via="goto")
    assert "Rendered own page" in merged["_page_html"] and merged["_page_url"] == EVENT_URL


def test_n4_originals_are_restored_after_the_extractor():
    b = _RBrowser()
    a = _agent(b, _EsmoLike(b))
    a.extract_detail_for_shell({"title": "T", "booking_url": EVENT_URL})
    assert "navigate" not in b.__dict__ and "goto" not in b.page.__dict__


def test_n4_originals_are_restored_when_the_extractor_raises():
    class Boom(_EsmoLike):
        def extract_detail(self, page, shell, llm_call):
            raise RuntimeError("boom")
    b = _RBrowser()
    a = _agent(b, Boom(b))
    a._merge_shell_only = lambda shell: {"_shell_only": True}
    assert a.extract_detail_for_shell({"title": "T", "booking_url": EVENT_URL}) == {"_shell_only": True}
    assert "navigate" not in b.__dict__ and "goto" not in b.page.__dict__


def test_n4_a_failing_snapshot_never_breaks_the_scrape():
    b = _RBrowser()
    a = _agent(b, _EsmoLike(b))
    real = b.page.content
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 2:                                         # the snapshot just before leaving
            raise RuntimeError("page closed")
        return real()
    b.page.content = flaky
    merged = a.extract_detail_for_shell({"title": "T", "booking_url": EVENT_URL})
    assert merged["conference_name"] == "Congress 2027"            # the scrape went on; the pre-extractor snapshot is used


def test_n4_only_the_first_departure_is_snapshotted_and_a_reload_is_not_a_departure():
    class Two(_EsmoLike):
        def extract_detail(self, page, shell, llm_call):
            self._go(EVENT_URL)                                    # reload: not leaving
            self.browser.page.wait_for_timeout(1)
            self._go(REG_URL)
            self.browser.page._html = "<html><body>second sub page</body></html>"
            self._go(REG_URL + "/other")
            return {"conference_name": "Congress 2027"}
    b = _RBrowser()
    a = _agent(b, Two(b))
    merged = a.extract_detail_for_shell({"title": "T", "booking_url": EVENT_URL})
    assert "Rendered own page" in merged["_page_html"]


def test_n4_unleft_page_still_prefers_the_post_extractor_snapshot():
    b2 = _Browser()
    a = _agent(b2, _NavigatingExtractor(b2, come_back=True))
    merged = a.extract_detail_for_shell({"title": "T", "booking_url": EVENT_URL})
    assert "expanded" in merged["_page_html"]


def test_n4_the_guard_installs_on_a_real_playwright_page_object():
    sync_api = __import__("pytest").importorskip("playwright.sync_api")
    page = object.__new__(sync_api.Page)                           # sync Page has no __slots__: instance attrs allowed
    b = _RBrowser()
    b.page = page
    g = llm_agent._LeaveGuard(b, (EVENT_URL,))
    g.install()
    assert "goto" in page.__dict__ and "navigate" in b.__dict__
    g.restore()
    assert "goto" not in page.__dict__ and "navigate" not in b.__dict__


# ---------------------------------------------------------------- E3: wait for the content before the first snapshot
class _LatePage:
    """A client-side page: draws its content 2.4 s after load; evaluate() reports the visible text length."""

    def __init__(self):
        self.url, self.t = "about:blank", 0
        self.drawn = False

    def content(self):
        return RENDERED_HTML if self.t >= 2400 else SHELL_HTML

    def evaluate(self, js):
        return 4000 if self.t >= 2400 else 40

    def wait_for_timeout(self, ms):
        self.t += ms


class _LateBrowser:
    def __init__(self):
        self.page = _LatePage()

    def navigate(self, url):
        self.page.url, self.page.t = url, 0

    def goto_sub(self, url, html):                                 # an extractor that leaves the page without waiting
        self.page.url = url
        self.page.content = lambda: html

    def get_page_text(self):
        return ""


def test_e3_first_snapshot_waits_for_a_page_that_draws_late():
    b = _LateBrowser()
    a = _agent(b, _NavigatingExtractor(b))
    merged = a.extract_detail_for_shell({"title": "Congress 2027", "booking_url": EVENT_URL})
    assert merged["_page_url"] == EVENT_URL
    assert "Rendered own page" in merged["_page_html"]             # not the empty shell the load event holds
    assert b.page.t <= 8000                                        # bounded


def test_e3_a_page_without_evaluate_is_not_delayed():
    b = _Browser()                                                 # no evaluate on the page: nothing to wait for
    a = _agent(b, _NavigatingExtractor(b))
    merged = a.extract_detail_for_shell({"title": "Congress 2027", "booking_url": EVENT_URL})
    assert "Own page" in merged["_page_html"]
