"""Description-page hooks for transport failures (ticket R1): each hook reads the event text the way the
scraper reads that source. Network and browser are injected; fixtures are structural copies of live data
(no personal data, no keys)."""
import json
from pathlib import Path

import pytest

import description_pages as P

PAGES = Path(__file__).parent / "test_fixtures" / "descriptions" / "pages"
ALLOW = lambda u: True  # noqa: E731


def fx(name: str) -> str:
    return (PAGES / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _clean_caches():
    P._PAGE_CACHE.clear()
    yield
    P._PAGE_CACHE.clear()


def row(**kw):
    r = {"id": 1, "conference_name": "Governance CPD: Leading the Board", "source_id": 53,
         "source_url": "https://advance-he.ac.uk/programmes-events/governance-continuous-professional-development/leading-board/",
         "booking_url": None, "organiser_url": None, "start_date": "2027-02-03"}
    r.update(kw)
    return r


def world(source_id=53):
    from collections import Counter
    return P.World({source_id: []}, Counter())


def read(r, fetch, browser=lambda u: None, robots_ok=ALLOW):
    return P.get_event_page(r, source={"id": r["source_id"]}, browser=browser, world=world(r["source_id"]),
                            robots_ok=robots_ok, fetch=fetch)


# ---------------------------------------------------------------- Advance HE: /programmes-events/ pages

def _advance_fetch(seen):
    def fetch(url):
        seen.append(url)
        if "wp-json/wp/v2/pages" in url:
            return fx("r1_advance_he_pages_feed.json")
        return None                                   # the page itself answers a Cloudflare challenge
    return fetch


def test_advance_he_programme_page_is_read_from_the_pages_feed():
    seen = []
    res = read(row(), _advance_fetch(seen))
    assert res.outcome == "ok" and res.how == "extractor:advance_he_pages_feed"
    assert "new to leading" in res.text and "three 90-minute" in res.text
    assert "placeholder page" not in res.text            # the same-slug page under another parent is not this one
    assert res.url == row()["source_url"]
    assert any("/wp-json/wp/v2/pages?slug=leading-board" in u for u in seen)


def test_advance_he_programme_page_with_no_matching_path_falls_through_to_the_page_path():
    r = row(source_url="https://advance-he.ac.uk/programmes-events/some-other-programme/leading-board/")
    res = read(r, _advance_fetch([]))
    assert res.how != "extractor:advance_he_pages_feed"


def test_advance_he_pages_feed_fetch_is_robots_gated():
    seen = []
    res = read(row(), _advance_fetch(seen), robots_ok=lambda u: False)
    assert res.outcome == "refused" and not seen


def test_advance_he_events_pages_without_prose_say_why():
    feed = json.dumps([{"slug": "aurora-x", "link": "https://advance-he.ac.uk/events/aurora-x/",
                        "title": {"rendered": "Aurora X"},
                        "content": {"rendered": "<h2>Event type</h2><p>Aurora</p><h2>Event times</h2><p>Mon 11 Jan 2027</p>"}}])
    r = row(source_url="https://advance-he.ac.uk/events/aurora-x/", conference_name="Aurora X")
    res = read(r, lambda u: feed if "wp-json/wp/v2/events" in u else None)
    assert res.outcome == "no_usable_text" and "no content beyond event type / times / prices" in res.detail
