"""ENT UK extractor: month-calendar parsing, date grammar, venue split, ticket tables, third-party relevance gate (offline fixtures, 2026-12-02)."""
import re
from datetime import date
from pathlib import Path

import pytest

from extractors import ent_uk

FIX = Path(__file__).parent / "test_fixtures"
TODAY = date(2026, 12, 2)


def _read(name):
    return (FIX / name).read_text()


def _event(name):
    return ent_uk.parse_event_page(_read(name), TODAY)


def test_month_cells_become_one_shell_per_event_id():
    evs = ent_uk.parse_month(_read("ent_uk_month_2027_03.html"))
    assert [e["id"] for e in evs] == ["373", "376", "372"]                      # multi-day events repeat in every day cell: deduped
    bsfps = evs[0]
    assert bsfps["title"] == "BSFPS (British Society of Facial Plastic Surgery) Juniors Day and Annual Meeting 2027"
    assert (bsfps["start_date"], bsfps["end_date"], bsfps["start_time"]) == ("2027-03-04", "2027-03-05", "08:00")
    assert bsfps["url"] == "https://www.entuk.org/events/373/bsfps_british_society_of_facial_plastic_surgery_juniors_day_and_annual_meeting_2027"
    assert (evs[1]["start_date"], evs[1]["end_date"]) == ("2027-03-17", None) and "courses" in evs[1]["classes"]


def test_december_month_has_webinar_and_single_day_conference():
    evs = ent_uk.parse_month(_read("ent_uk_month_2026_12.html"))
    assert [(e["id"], e["start_date"], e["start_time"]) for e in evs] == [("335", "2026-12-03", "11:30"), ("371", "2026-12-09", "19:00")]
    assert "&amp;" not in evs[0]["title"] and evs[1]["title"].endswith("Accidental Manager")          # ' - ' inside a title survives


def test_may_month_titles_with_entities_and_commas():
    evs = {e["id"]: e for e in ent_uk.parse_month(_read("ent_uk_month_2027_05.html"))}
    assert evs["386"]["title"] == "ENT UK National ENT Trauma Course 2027, London" and evs["386"]["start_date"] == "2027-05-10"
    assert "&" in evs["381"]["title"] and "&amp;" not in evs["381"]["title"]
    assert (evs["381"]["start_date"], evs["381"]["end_date"]) == ("2027-05-20", "2027-05-21")


def test_past_month_cells_parse_and_are_filtered_by_the_caller():
    evs = ent_uk.parse_month(_read("ent_uk_month_2026_10_past.html"))
    assert evs and all(e["end_date"] or e["start_date"] for e in evs)
    assert all((e["end_date"] or e["start_date"]) < TODAY.isoformat() for e in evs)


def test_third_party_filter_page_with_no_events_gives_no_ids():
    assert ent_uk.parse_third_party_ids(_read("ent_uk_month_2026_10_third_party_empty.html")) == set()


def test_date_grammar():
    p = ent_uk.parse_date_text
    assert p("3 Dec 2026 11:30AM – 5:00PM") == {"start": "2026-12-03", "end": None, "start_time": "11:30"}
    assert p("18 Mar 8:00AM – 19 Mar 6:00PM 2027") == {"start": "2027-03-18", "end": "2027-03-19", "start_time": "08:00"}
    assert p("28 Dec 2026 9:00AM – 2 Jan 5:00PM 2027")["end"] == "2027-01-02"                       # year only after the end time, crossing New Year
    assert p("19 Mar 2027")["start"] == "2027-03-19"
    assert p("18 Mar 8:00AM – 19 Mar 6:00PM") == {}                                                    # no year anywhere: never guessed
    assert p("") == {}


def test_venue_line_split():
    s = ent_uk.split_place
    assert s("Medical Education Centre for UCLH, 250 Euston Road, Euston, London NW1 2PB") == {
        "event_format": "in_person", "venue_name": "Medical Education Centre for UCLH", "city": "London", "region": "London"}
    derby = s("The Derby Conference Centre London Road, Derby, DE24 8UX")
    assert derby["city"] == "Derby" and derby["venue_name"] == "The Derby Conference Centre"        # 'London Road' is a street, not the city
    assert s("Council House, Victoria Square, Birmingham, B1 1BB")["city"] == "Birmingham"
    assert s("West Downs Centre - The University of Winchester, Romsey Road, Winchester, SO22 5FT")["venue_name"].startswith("West Downs Centre")
    assert s("Virtual Event on Teams") == {"event_format": "online"}
    assert s("West Midlands") == {"event_format": "in_person", "region": "West Midlands"}              # a region is not a venue
    assert s("") == {} and s("TBC") == {}


def test_trauma_course_fee_sentence_when_there_is_no_prices_tab():
    e = _event("ent_uk_event_trauma_course.html")
    assert (e["start_date"], e["start_time"], e["city"], e["venue_name"]) == ("2027-05-10", "08:00", "London", "Medical Education Centre for UCLH")
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in e["pricing_tiers"]] == [("Registration · Course fee", 500.0, "GBP")]
    assert e["description"].startswith("The ENT UK National ENT Trauma Course")


def test_free_webinar_is_one_zero_tier_and_online():
    e = _event("ent_uk_event_webinar_free.html")
    assert e["event_format"] == "online" and e["start_time"] == "19:00"
    assert [(t["tier_label"], t["price_gbp"]) for t in e["pricing_tiers"]] == [("Registration · All delegates", 0.0)]


def test_ticket_table_is_authoritative_and_dinner_is_not_a_tier():
    e = _event("ent_uk_event_bsfps.html")
    tiers = e["pricing_tiers"]
    labels = {t["tier_label"] for t in tiers}
    assert "Registration · Member - Consultant · Advance booking" in labels and "Registration · Non Member - ST7-8 · Late booking" in labels
    assert not any("inner" in l for l in labels)                                                       # networking dinner is an add-on
    adv = next(t for t in tiers if t["tier_label"] == "Registration · Member - Consultant · Advance booking")
    late = next(t for t in tiers if t["tier_label"] == "Registration · Member - Consultant · Late booking")
    assert (adv["price_gbp"], adv["is_early_bird"], adv["early_bird_deadline"]) == (160.0, True, "2027-01-14")
    assert (late["price_gbp"], late["is_early_bird"], late["early_bird_deadline"]) == (195.0, False, None)
    assert {t["currency"] for t in tiers} == {"GBP"} and len({(t["tier_label"], t["price_gbp"]) for t in tiers}) == len(tiers)
    assert (e["abstract_deadline"], e["abstract_open"]) == ("2026-12-15", True)
    assert (e["start_date"], e["end_date"], e["city"]) == ("2027-03-04", "2027-03-05", "Winchester")


def test_single_price_column_table_has_no_timeframe_segment():
    tiers = _event("ent_uk_event_balance_course.html")["pricing_tiers"]
    assert [(t["tier_label"], t["price_gbp"], t["is_early_bird"]) for t in tiers] == [
        ("Registration · Member delegate fee (all grades)", 250.0, False), ("Registration · Non-member delegate fee (all grades)", 310.0, False)]


def test_member_only_zero_pound_ticket_is_kept_as_a_zero_tier():
    e = _event("ent_uk_event_sfo_webinar.html")
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in e["pricing_tiers"]] == [
        ("Registration · Student and Foundation Doctors (SFO) Members Only", 0.0, "GBP")]
    assert e["event_format"] == "online"


def test_event_name_suffix_is_stripped_from_ticket_categories():
    labels = {t["tier_label"] for t in _event("ent_uk_event_bso.html")["pricing_tiers"]}
    assert "Registration · Allied Professional Member Delegate fee · Advance booking" in labels
    assert not any("2027" in l for l in labels)
    assert (_event("ent_uk_event_bso.html")["abstract_deadline"]) == "2026-12-06"


def test_closed_abstracts_cpd_points_and_no_tiers():
    e = _event("ent_uk_event_bshent.html")
    assert e["pricing_tiers"] == [] and e["abstract_open"] is False and "abstract_deadline" not in e
    assert e["abstract_deadline_note"] == "Call for oral abstract submissions have now closed."
    assert e["cpd_points"] == 3.0 and e["cpd_accredited"] is True
    assert (e["venue_name"], e["city"]) == ("Royal Society of Medicine", "London")


def test_abstract_text_variants():
    p = lambda *l: ent_uk.parse_abstract(list(l), TODAY)
    assert p("Abstracts", "BRS 2027 abstract submission portal is now open. Deadline to submit your abstract is 17th Jan 2027, 23:59 hrs",
             "Submit your abstract") == {"abstract_deadline": "2027-01-17", "abstract_open": True}
    assert p("Abstracts", "Deadline to submit your abstract is 17t h Jan 2027") == {"abstract_deadline": "2027-01-17", "abstract_open": True}
    assert p("Abstracts", "Call for oral abstract submissions have now closed.") == {"abstract_open": False, "abstract_deadline_note": "Call for oral abstract submissions have now closed."}
    assert p("Abstracts", "Deadline for abstracts: 1st November 2026") == {"abstract_deadline": "2026-11-01", "abstract_open": False}
    assert p("Programme", "TBC") == {}


@pytest.mark.parametrize("title,keep", [
    ("BSHENT Annual Meeting", True), ("Rhinoplasty Masterclass", True), ("Head and Neck Cancer Symposium", True),
    ("Cadaveric Temporal Bone Dissection Course", True), ("Paediatric ENT Study Day", True),
    ("Exhibitor stand booking for ENT Expo", False), ("ENT Committee AGM", False), ("Leadership in Healthcare Summit", False),
    ("Cardiology Update 2027", False), ("Charity golf day for ENT", False)])
def test_third_party_relevance_gate(title, keep):
    assert ent_uk.is_relevant_third_party(title) is keep


def test_third_party_gate_uses_lead_text_when_title_is_silent():
    assert ent_uk.is_relevant_third_party("Cadaveric Dissection Course") is False
    assert ent_uk.is_relevant_third_party("Cadaveric Dissection Course", "A hands-on dissection course for ENT surgeons covering sinus surgery.") is True
    assert ent_uk.is_relevant_third_party("Wellbeing Day", "A day of talks on resilience.") is False


def test_month_walk_is_bounded_and_ordered():
    seq = ent_uk.month_sequence(TODAY)
    assert len(seq) == ent_uk.MONTHS_AHEAD and seq[0] == (2026, 12) and seq[1] == (2027, 1) and seq[-1] == (2028, 2)
    assert ent_uk.month_url(2027, 3) == "https://www.entuk.org/events/calendar/date/2027/3?view=month"
    assert ent_uk.month_url(2027, 3, third_party=True).endswith("&type=89")


_NOV_2027 = ('<div class="calendar"><div class="calendar_week"><a title="Global Health Conference 2027 - 12 Nov 2027 8:00AM \u2013 7:00PM" class="calendar_event conferences&amp;meetings" '
             'href="/events/382/global_health_conference_2027">Global Health Conference 2027</a></div></div>')


_EMPTY = "<html><body><div class='calendar'><div class='calendar_week'></div></div></body></html>"


class _Ext(ent_uk.EntUkExtractor):
    """Serves the saved calendar months offline (plus one synthetic Nov 2027 cell); every other month is empty."""
    def __init__(self, third_party_ids=(), fail_third_party=False):
        super().__init__({"id": 171})
        self.tp_ids, self.fail_tp, self.requested = set(third_party_ids), fail_third_party, []

    def _get(self, url):
        self.requested.append(url)
        if "&type=89" in url:
            if self.fail_tp:
                return None
            return _NOV_2027 if ("/2027/11?" in url and "382" in self.tp_ids) else (_EMPTY if not self.tp_ids else _read("ent_uk_month_2027_05.html"))
        for ym, html in (("2026/12", _read("ent_uk_month_2026_12.html")), ("2027/3", _read("ent_uk_month_2027_03.html")),
                         ("2027/5", _read("ent_uk_month_2027_05.html")), ("2027/11", _NOV_2027)):
            if f"/date/{ym}?" in url:
                return html
        return _EMPTY


def _frozen(monkeypatch):
    class D(date):
        @classmethod
        def today(cls):
            return TODAY
    monkeypatch.setattr(ent_uk, "date", D)
    monkeypatch.setattr(ent_uk.time, "sleep", lambda s: None)
    monkeypatch.setattr(ent_uk.robots_gate, "allowed", lambda url: "/events/376/" not in url)


def _ids(shells):
    return [s["booking_url"].split("/")[4] for s in shells]


def test_month_walk_stays_inside_the_cap(monkeypatch):
    _frozen(monkeypatch)
    ext = _Ext()
    ext.list_shells_override()
    months = [u for u in ext.requested if "&type=89" not in u]
    assert len(months) == ent_uk.MONTHS_AHEAD                                        # one request per month, nothing beyond the cap
    assert not any("2028/3" in u for u in months)


def test_listing_keeps_ent_uk_events_refuses_robots_ids_and_orders_by_date(monkeypatch):
    _frozen(monkeypatch)
    shells = _Ext().list_shells_override()
    assert _ids(shells) == ["335", "371", "373", "372", "386", "381", "382"]     # 376 refused by robots_gate; Nov 2027 'Global Health' is ENT UK's own
    by = dict(zip(_ids(shells), shells))
    assert by["371"]["category"] == "webinar" and by["386"]["category"] == "course" and by["372"]["category"] == "conference"
    assert by["372"]["end_date"] == "2027-03-19" and not any(s["third_party"] for s in shells)


def test_irrelevant_third_party_row_is_dropped_but_ent_uk_rows_stay(monkeypatch):
    _frozen(monkeypatch)
    without = _ids(_Ext().list_shells_override())
    assert "382" in without                                                             # not third party: kept although the title names no ENT cue
    shells = _Ext(third_party_ids={"382"}).list_shells_override()
    assert "382" not in _ids(shells) and {"335", "371", "373", "372", "386", "381"} <= set(_ids(shells))


def test_failed_third_party_request_keeps_the_months_rows_ungated(monkeypatch):
    _frozen(monkeypatch)
    warnings = []
    monkeypatch.setattr(ent_uk.logger, "warning", lambda msg, *a, **k: warnings.append(str(msg)))
    shells = _Ext(fail_third_party=True).list_shells_override()
    got = _ids(shells)
    assert "382" in got                                                                 # ENT UK's own row without an ENT word is no longer dropped
    assert "335" in got and "372" in got and not any(s["third_party"] for s in shells)
    assert any("third-party filter unavailable for 2027-11; rows kept ungated" in w for w in warnings)


def test_extract_detail_stamps_provenance_and_maps_event_type(monkeypatch):
    html = _read("ent_uk_event_bsfps.html")
    monkeypatch.setattr(ent_uk, "fetch_html", lambda *a, **k: html)
    monkeypatch.setattr(ent_uk.robots_gate, "allowed", lambda url: True)
    url = "https://www.entuk.org/events/373/bsfps_x"
    out = ent_uk.EntUkExtractor({"id": 171}).extract_detail(None, {"title": "BSFPS Juniors Day and Annual Meeting 2027", "booking_url": url,
                                                                    "start_date": "2027-03-04", "category": "conference"}, lambda p: None)
    assert out["society"] == "ENT UK" and out["specialty"] == "ENT" and out["event_type"] == "conference"
    assert all(t["evidence_url"] == url and t["evidence_identity"] == "own_page" for t in out["pricing_tiers"]) and out["pricing_tiers"]
    assert out["venue_evidence_identity"] == "own_page" and out["abstract_evidence_identity"] == "own_page"
    web = ent_uk.EntUkExtractor({"id": 171}).extract_detail(None, {"title": "SFO Webinar: x", "booking_url": url, "start_date": "2027-02-01",
                                                                    "category": "webinar"}, lambda p: None)
    assert web["event_type"] == "workshop"


def test_extract_detail_refused_url_falls_back_to_shell_dates(monkeypatch):
    monkeypatch.setattr(ent_uk.robots_gate, "allowed", lambda url: False)
    out = ent_uk.EntUkExtractor({"id": 171}).extract_detail(None, {"title": "X Course", "booking_url": "https://www.entuk.org/events/594/old",
                                                                    "start_date": "2027-01-05", "end_date": None, "category": "course"}, lambda p: None)
    assert out["start_date"] == "2027-01-05" and out["pricing_tiers"] == [] and out["event_type"] == "course"


class _Page:
    def __init__(self, url, html):
        self.url, self._html = url, html

    def content(self):
        return self._html


def test_error_page_is_not_used_as_the_loaded_page():
    assert ent_uk.usable_loaded_page(None) is None
    assert ent_uk.usable_loaded_page(_Page("chrome-error://chromewebdata/", "<html><body>This site can't be reached</body></html>")) is None
    good = _Page("https://www.entuk.org/events/373/x", _read("ent_uk_event_bsfps.html"))
    assert ent_uk.usable_loaded_page(good) is good


def test_month_fetch_is_retried_and_a_page_without_the_calendar_grid_is_not_a_success(monkeypatch):
    _frozen(monkeypatch)
    calls = []

    class Flaky(ent_uk.EntUkExtractor):
        def _get(self, url):
            calls.append(url)
            return "<html>half rendered</html>" if len(calls) < 3 else _EMPTY
    assert Flaky({"id": 171})._get_month("https://www.entuk.org/events/calendar/date/2027/1?view=month") == _EMPTY and len(calls) == 3

    class Dead(ent_uk.EntUkExtractor):
        def _get(self, url):
            return None
    assert Dead({"id": 171}).list_shells_override() is None                           # no month at all -> None, never an empty success
