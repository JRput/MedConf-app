"""FORBIDDEN_HOSTS: the call-for-papers follow in _ensure_submission_info never goes to a terms-barred host."""
from datetime import date
from types import SimpleNamespace

from extractors import abstract_classifier as ac
from extractors.base import BaseExtractor
from extractors.diabetes_uk import DiabetesUkExtractor
from llm_agent import AgentLoop

BASE = "https://www.diabetes.org.uk/events/conf"
TEXT = "Abstract submissions: call for abstracts for the poster programme. Submit your abstract."
HTML = '<a href="https://dukpc.diabetes.org.uk/abstracts">Call for abstracts</a>'


def _agent(extractor):
    a = AgentLoop.__new__(AgentLoop)
    a.extractor = extractor
    a.browser = SimpleNamespace(get_page_text=lambda: TEXT, page=SimpleNamespace(content=lambda: HTML))
    return a


def _run(extractor, monkeypatch):
    fetched = []
    def spy(page_html, base_url, fetcher, today, start):
        link = ac.find_call_for_papers_link(page_html, base_url)
        if link:
            fetched.append(link)
        return None
    monkeypatch.setattr(ac, "follow_call_for_papers", spy)
    rec = {"start_date": "2027-11-11", "abstract_open": False, "abstract_deadline": None, "abstract_deadline_note": None}
    _agent(extractor)._ensure_submission_info(rec, BASE)
    return fetched


def test_forbidden_host_link_is_not_followed(monkeypatch):
    assert DiabetesUkExtractor.FORBIDDEN_HOSTS == ("dukpc.diabetes.org.uk",)
    assert _run(DiabetesUkExtractor({"id": 169}), monkeypatch) == []


def test_extractor_without_forbidden_hosts_still_follows(monkeypatch):
    assert BaseExtractor.FORBIDDEN_HOSTS == ()
    plain = SimpleNamespace(FORBIDDEN_HOSTS=())
    assert _run(plain, monkeypatch) == ["https://dukpc.diabetes.org.uk/abstracts"]


def test_suffix_match_is_on_a_label_boundary(monkeypatch):
    other = SimpleNamespace(FORBIDDEN_HOSTS=("kpc.diabetes.org.uk",))      # 'dukpc...' does not end with '.kpc...'
    assert _run(other, monkeypatch) == ["https://dukpc.diabetes.org.uk/abstracts"]
