"""RD3b: the archive rule needs 'page gone / cancelled' -> last_detail_outcome='error_page'. Contract-on sources only."""
import pytest

import llm_agent
from llm_agent import AgentLoop, page_cancelled


class FakePage:
    def __init__(self, html, url="https://x.org/e/1"):
        self._h, self.url = html, url

    def content(self):
        return self._h


class FakeBrowser:
    def __init__(self, html, status):
        self.page = FakePage(html)
        self.last_status = status

    def navigate(self, url):
        return ""


class FakeExtractor:
    DETAIL_NAVIGATION = True

    def extract_detail(self, page, shell, llm_call):
        return {"conference_name": "Ev", "start_date": "2027-05-01"}


def _loop(contract, html, status):
    lp = AgentLoop.__new__(AgentLoop)
    lp.contract, lp.browser, lp.extractor = contract, FakeBrowser(html, status), FakeExtractor()
    lp.source = {"id": 1}
    return lp


SHELL = {"title": "Ev", "booking_url": "https://x.org/e/1", "start_date": "2027-05-01"}
OK = "<html><head><title>Ev 2027</title></head><body><h1>Ev</h1><p>Welcome</p></body></html>"


def _read(contract, html, status):
    try:
        return _loop(contract, html, status).extract_detail_for_shell(dict(SHELL))
    except Exception as e:  # noqa: BLE001
        return {"raised": e}


@pytest.mark.parametrize("status", [404, 410])
def test_gone_status_is_error_page(status):
    assert _read(True, OK, status).get("_detail_error_page") is True


@pytest.mark.parametrize("status", [500, 503, None, 200])
def test_other_status_is_not_error_page(status):
    assert not _read(True, OK, status).get("_detail_error_page")


@pytest.mark.parametrize("html", [
    "<html><head><title>Ev</title></head><body><h1>This event has been cancelled</h1></body></html>",
    "<html><head><title>Cancelled - Ev</title></head><body><h1>Ev</h1></body></html>",
    "<html><body><h1>Ev - postponed indefinitely</h1></body></html>",
])
def test_cancelled_heading_is_error_page(html):
    assert page_cancelled(html)
    assert _read(True, html, 200).get("_detail_error_page") is True


def test_cancelled_banner_is_a_notice_not_an_error_page():
    # D3-T1 (owner 2026-12-13): this case was in test_cancelled_heading_is_error_page (a banner archived). A banner never
    # archives now: the row is kept and its cancel_notice set
    html = "<html><body><h1>Ev</h1><div class='alert-banner'>Event cancelled</div></body></html>"
    assert not page_cancelled(html)
    merged = _read(True, html, 200)
    assert not merged.get("_detail_error_page") and merged["_cancel_notice"] == "Event cancelled"


@pytest.mark.parametrize("html", [
    "<html><head><title>Ev</title></head><body><h1>Ev</h1><h2>Cancellation policy</h2><p>Cancellation fees apply. Refund on cancellation.</p></body></html>",
    "<html><body><h1>Cancellation policy</h1></body></html>",
    "<html><body><h1>Ev</h1><p>If the event is cancelled you get a refund.</p></body></html>",
])
def test_cancellation_policy_is_normal_read(html):
    assert not page_cancelled(html)
    assert not _read(True, html, 200).get("_detail_error_page")


def test_contract_off_unchanged():
    assert not _read(False, OK, 404).get("_detail_error_page")
    cancelled = "<html><body><h1>This event has been cancelled</h1></body></html>"
    assert not _read(False, cancelled, 200).get("_detail_error_page")
