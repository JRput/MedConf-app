"""ESP (source 49): a page that carries another course's text (and fees), 18 Dec 2026 batch-1 check."""
import os

os.environ.setdefault("SUPABASE_URL", "http://127.0.0.1:9")
os.environ.setdefault("SUPABASE_KEY", "x")
os.environ.setdefault("KIMI_API_KEY", "x")

import pytest  # noqa: E402

from extractors.esp_pathology import EspPathologyExtractor, announces_other_course  # noqa: E402

_HAEM = ("EScoP Course on Haematopathology We are pleased to announce the EScoP Course on Haematopathology to take "
         "place from 6 – 9 March 2026 in Oslo, Norway. Registration Fees ESP Members* (course programme only) EUR 400")


@pytest.mark.parametrize("title,start,text,other", [
    ("EScoP Course on Lung and Thymic Pathology", "2027-03-05", _HAEM, True),
    ("EScoP Course on Uropathology", "2027-04-10", _HAEM, True),
    ("EScoP Course on Haematopathology", "2026-03-06", _HAEM, False),
    ("EScoP Course on Haematopathology", "2027-03-06", _HAEM, True),       # last year's text on next year's course
    ("EScoP Course on Uropathology", "2027-04-10", "Registration Fees ESP Members EUR 400", False),
])
def test_announcement_of_another_course(title, start, text, other):
    assert announces_other_course(title, start, text) is other


def test_fees_dropped_when_the_page_describes_another_course(monkeypatch):
    from extractors import tribe_events
    monkeypatch.setattr(tribe_events.TribeEventsExtractor, "extract_detail",
                        lambda self, page, shell, llm: {"pricing_tiers": [{"tier_label": "x", "price_gbp": 400.0}]})
    shell = {"title": "EScoP Course on Uropathology", "start_date": "2027-04-10", "description_html": f"<p>{_HAEM}</p>"}
    out = EspPathologyExtractor.extract_detail(EspPathologyExtractor.__new__(EspPathologyExtractor), None, shell, None)
    assert "pricing_tiers" not in out
