"""VP4 (owner 2026-12-11, item 5): the alarm when a source's venues get shorter or lose building names (shape.venue_metrics /
venue_shortenings / venue_alarms, wired into source_health_report as the optional `venue` payload key)."""
import shape
import source_health_report as sh
from test_source_health_report import NOW, TODAY, conf, payloads


def vrow(i, venue, city="Leeds", **kw):
    return {"id": i, "source_id": 1, "venue_name": venue, "city": city, "country": "United Kingdom", "region": "Yorkshire",
            "event_format": "in_person", "archived": False, **kw}


def hist(named, words, n=20, nights=5):
    return [{"n": n, "named_pct": named, "median_words": words} for _ in range(nights)]


# ---------------------------------------------------------------- the metric
def test_metric_counts_named_buildings_only_and_skips_online_and_hubs():
    rows = [vrow(1, "Leeds Town Hall"), vrow(2, "Leeds"), vrow(3, "12 Park Row"), vrow(4, None),
            vrow(5, "The Royal College of Physicians"), vrow(6, "Zoom", event_format="online"), vrow(7, "X Hall", schedule_type="local_centres"),
            vrow(8, "Hub Hall", location_count=4), vrow(9, "Past Hall", archived=True)]
    m = shape.venue_metrics(rows)
    assert (m["n"], m["named"], m["named_pct"]) == (5, 2, 40.0)
    assert m["median_words"] == 4.0                                    # 'Leeds Town Hall' (3), 'The Royal College of Physicians' (5)


def test_metric_empty_source():
    assert shape.venue_metrics([]) == {"n": 0, "named": 0, "named_pct": None, "median_words": None}


# ---------------------------------------------------------------- the alarm
def test_alarm_fires_when_named_share_drops_and_stays_quiet_otherwise():
    h = hist(90.0, 4.0)
    assert shape.venue_alarms({"n": 20, "named_pct": 88.0, "median_words": 4.0}, h) == []              # noise
    amber = shape.venue_alarms({"n": 20, "named_pct": 78.0, "median_words": 4.0}, h)
    assert [lv for lv, _ in amber] == ["amber"] and "venue_named_drop" in amber[0][1]
    red = shape.venue_alarms({"n": 20, "named_pct": 60.0, "median_words": 4.0}, h)
    assert [lv for lv, _ in red] == ["red"]


def test_alarm_fires_when_venues_get_shorter():
    h = hist(90.0, 5.0)
    a = shape.venue_alarms({"n": 20, "named_pct": 90.0, "median_words": 4.0}, h)       # -20 %
    assert [lv for lv, _ in a] == ["amber"] and "venue_shorter" in a[0][1]
    assert [lv for lv, _ in shape.venue_alarms({"n": 20, "named_pct": 90.0, "median_words": 3.0}, h)] == ["red"]    # -40 %
    assert shape.venue_alarms({"n": 20, "named_pct": 90.0, "median_words": 5.5}, h) == []                             # longer = quiet


def test_alarm_is_quiet_with_little_history_or_few_rows():
    assert shape.venue_alarms({"n": 20, "named_pct": 10.0, "median_words": 1.0}, hist(90.0, 5.0, nights=2)) == []
    assert shape.venue_alarms({"n": 3, "named_pct": 0.0, "median_words": 1.0}, hist(90.0, 5.0)) == []
    assert shape.venue_alarms({"n": 20, "named_pct": 10.0, "median_words": 1.0}, hist(90.0, 5.0, n=2)) == []   # history of tiny nights


def copy(field, old, new, reason="replaced", source_id=1, **kw):
    return {"source_id": source_id, "field": field, "old_value": old, "new_value": {"written": new, "proposed": new},
            "reason_code": reason, "restored_at": None, **kw}


def test_shortened_copies_are_counted_and_deliberate_removals_are_not():
    copies = [
        copy("venue_name", "the European Heart House in Sophia Antipolis, France", "Sophia Antipolis"),     # ESC: town only
        copy("city", "Newcastle upon Tyne", "Newcastle"),                                                   # BSR
        copy("venue_name", "European Society of Pathology Headquarters, Brussels", "Sq. de Meeûs 18"),     # ESP: street only
        copy("venue_name", "Leeds Town Hall", "Leeds Town Hall, Calverley Street"),                         # longer: not a shortening
        copy("venue_name", "Hotel X", None),                                                                # emptied: not counted here
        copy("venue_name", "Leeds Town Hall", "Leeds", reason="location_city_as_venue"),                    # specific rule
        copy("city", "London", "Online", reason="location_marker_venue"),
        copy("venue_name", "Old Hall, Leeds", "Old Hall", restored_at="2026-12-12T00:00:00Z"),              # already restored
        copy("venue_name", "Grand Hotel Manchester", "Grand Hotel", source_id=2),
        copy("venue_name", "RCGP30 Euston Square", "RCGP"),                                                 # glued text fixed: new words differ
    ]
    got = shape.venue_shortenings(copies)
    assert got == {1: 3, 2: 1}


def test_shortened_copies_raise_amber_then_red():
    assert shape.venue_alarms(None, [], 1)[0][0] == "amber"
    assert shape.venue_alarms(None, [], 3)[0][0] == "red"
    assert shape.venue_alarms(None, [], 0) == []


# ---------------------------------------------------------------- wired into the source health payload
def test_payload_carries_the_venue_object_and_the_reason_only_when_asked():
    confs = [conf(i, venue_name="Leeds Town Hall", city="Leeds") for i in range(1, 9)]
    plain = payloads(confs)[1]
    assert "venue" not in plain and sh.payload_schema_violations(plain) == []          # the shared fixture shape is unchanged
    p = payloads(confs, venue_metric=True, venue_history={1: hist(100.0, 3.0, n=8)}, venue_shortened={1: 4})[1]
    assert set(p["venue"]) == {"n", "named", "named_pct", "median_words", "shortened_recent", "alarms"}
    assert p["venue"]["n"] == 8 and p["venue"]["shortened_recent"] == 4
    assert sh.payload_schema_violations(p) == []
    assert p["rag"] == "red" and any(r.startswith("venue_shortened") for r in p["rag_reasons"])


def test_a_stable_source_stays_green_with_the_metric_on():
    confs = [conf(i, venue_name="Leeds Town Hall", city="Leeds") for i in range(1, 9)]
    p = payloads(confs, venue_metric=True, venue_history={1: hist(100.0, 3.0, n=8)}, venue_shortened={})[1]
    assert p["venue"]["alarms"] == [] and not any("venue" in r for r in p["rag_reasons"])


def test_a_named_share_drop_turns_the_source_amber_or_red():
    confs = [conf(i, venue_name=("Leeds" if i > 2 else "Leeds Town Hall"), city="Leeds") for i in range(1, 9)]   # 2 of 8 named
    p = payloads(confs, venue_metric=True, venue_history={1: hist(100.0, 3.0, n=8)})[1]
    assert p["rag"] == "red" and any("venue_named_drop" in r for r in p["rag_reasons"])
