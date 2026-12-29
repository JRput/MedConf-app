"""The ACPGBI calendar is one page per year. In late December the current year is empty while next year is full:
from 20 Dec 2026 the walk stopped at the empty 2026 page and read nothing (source failed every night)."""
import datetime
import types

from extractors import acpgbi


def _walk(monkeypatch, pages, today=datetime.date(2026, 12, 29)):
    asked = []

    def fetch(url, browser=None, **_):
        year = int(url.rstrip("/").rsplit("/", 1)[1][:4])
        asked.append(year)
        return pages.get(year, "empty")

    monkeypatch.setattr(acpgbi, "fetch_html", fetch)
    monkeypatch.setattr(acpgbi, "date", types.SimpleNamespace(today=lambda: today))
    monkeypatch.setattr(acpgbi, "_parse_listing", lambda html: [] if html == "empty" else [{"booking_url": u} for u in html.split()])
    shells = acpgbi.ACPGBIExtractor.list_shells_override(types.SimpleNamespace(browser=None))
    return [s["booking_url"] for s in shells], asked


def test_empty_current_year_does_not_hide_next_year(monkeypatch):
    urls, asked = _walk(monkeypatch, {2027: "a b"})
    assert urls == ["a", "b"] and asked[:2] == [2026, 2027]


def test_an_empty_future_year_still_ends_the_walk(monkeypatch):
    urls, asked = _walk(monkeypatch, {2026: "a", 2028: "never"})
    assert urls == ["a"] and asked == [2026, 2027]


def test_nothing_listed_anywhere_reads_as_nothing(monkeypatch):
    urls, asked = _walk(monkeypatch, {})
    assert urls == [] and asked == [2026, 2027]
