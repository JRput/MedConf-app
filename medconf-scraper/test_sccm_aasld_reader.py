"""22 Dec 2026 held changes: SCCM gave every calendar card the FIRST "Hosted by" sentence on the shared calendar page
(27 events "the Florida Chapter", before that "the New Jersey Chapter"); AASLD all-day items (00:00 - 23:59, shown as
"12:00 am - 11:59 pm") got a start time."""
from pathlib import Path

from extractors.aasld import _start_time
from extractors.sccm import parse_cards

FIX = Path(__file__).parent / "test_fixtures" / "pricing_pilot" / "52" / "listing.html"


def _card(desc: str, title: str = "Course") -> str:
    return (f'<div class="filterData list-item"><a href="https://host.example/x"></a>'
            f'<h4>1/10/2099</h4><div class="event-bar-details"><h3>{title}</h3><p>{desc}</p>'
            f'<p><span class="btn btn-primary btn-sm">Learn More</span></p></div><hr class="my-0">')


def test_sccm_host_only_from_the_cards_own_sentence():
    html = _card("A day on firearm injury.<br> <br> Hosted by the New Jersey Chapter.", "Firearm Day") + \
        _card("FCCS course for nurses.", "FCCS") + \
        _card("REVIVE, hosted by Penn Medicine's Center for Resuscitation Science, is a one-day conference.", "REVIVE")
    html += _card("Objectives:<ul><li>Recognise sedation risks</li><li>Plan rescue</li></ul> Hosted by the Florida Chapter.",
                  "Pediatric Sedation")
    html += _card("Learn<ul><li>Neuro monitoring</li></ul>Hosted by the Neuroscience Section", "Neuro Day")
    cards = {c["title"]: c for c in parse_cards(html)}
    assert cards["Pediatric Sedation"]["host"] == "the Florida Chapter"
    assert cards["Neuro Day"]["host"] == "the Neuroscience Section"
    assert cards["Firearm Day"]["host"] == "the New Jersey Chapter"
    assert cards["FCCS"]["host"] is None           # no sentence -> no organiser (never another card's)
    assert cards["REVIVE"]["host"] is None         # prose, not a "Hosted by X." sentence


def test_sccm_saved_listing_gives_one_host_not_every_card():
    cards = parse_cards(FIX.read_text(), today=__import__("datetime").date(2026, 12, 1))
    hosts = [c["host"] for c in cards if c["host"]]
    assert len(cards) > 20
    assert hosts == ["the New Jersey Chapter"]     # one card names a host; the other 67 get none (were all given it)


def test_sccm_card_detail_marks_organiser_not_from_page():
    from extractors.sccm import SccmExtractor
    ex = SccmExtractor.__new__(SccmExtractor)
    res = ex._card_detail({"title": "FCCS"}, {"types": ["Hosted Training"], "host": None, "location": ""}, lambda p: None)
    assert res["organiser_name"] is None and res["_organiser_not_from_page"] is True
    res = ex._card_detail({"title": "Day"}, {"types": [], "host": "the Midwest Chapter", "location": ""}, lambda p: None)
    assert res["organiser_name"] == "the Midwest Chapter"


def test_organiser_hook_skips_shared_page_when_marked():
    import llm_agent
    agent = llm_agent.AgentLoop.__new__(llm_agent.AgentLoop)
    agent.extractor = None
    page = "<main><p>" + "x " * 150 + "</p><p>Hosted by the Florida Chapter</p></main>"
    merged = {"conference_name": "FCCS", "organiser_name": None, "_organiser_not_from_page": True}
    agent._contract_soft_fields(merged, {}, page)
    assert merged.get("organiser_name") is None and "_organiser_not_from_page" not in merged
    merged = {"conference_name": "FCCS", "organiser_name": None}
    agent._contract_soft_fields(merged, {}, page)
    assert merged.get("organiser_name")


def test_aasld_all_day_has_no_start_time():
    assert _start_time("2027-03-05T00:00:00-05:00") is None
    assert _start_time("2027-03-05T12:00:00-05:00") == "12:00"
    assert _start_time("2027-03-05") is None
    assert _start_time(None) is None


def test_held_changes_event_filter_keeps_whole_groups():
    from tools.held_changes import filter_conferences
    rows = [{"conference_id": 6102, "field": "organiser_name"}, {"conference_id": 6108, "field": "organiser_name"},
            {"conference_id": 6108, "field": "conference_name"}]
    assert [r["conference_id"] for r in filter_conferences(rows, only=[6102])] == [6102]
    assert len(filter_conferences(rows, skip=[6102])) == 2
    assert filter_conferences(rows) == rows


def test_repair_plan_clears_only_rows_whose_own_card_disagrees():
    from tools.repair_sccm_aasld_20261222 import plan_sccm
    base = "https://sccm.org/education-center/conference-calendar#evt-"
    hosts = {"a": "the Florida Chapter", "b": None, "c": "the Midwest Chapter"}
    rows = [{"id": 1, "organiser_name": "the Florida Chapter", "source_url": base + "a"},
            {"id": 2, "organiser_name": "the New Jersey Chapter", "source_url": base + "b"},
            {"id": 3, "organiser_name": "the New Jersey Chapter", "source_url": base + "c"},
            {"id": 4, "organiser_name": "the New Jersey Chapter", "source_url": base + "zz"},
            {"id": 5, "organiser_name": None, "source_url": base + "b"}]
    assert [r["id"] for r in plan_sccm(rows, hosts)] == [2, 3]
