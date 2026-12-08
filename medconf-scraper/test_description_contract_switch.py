"""Description pipeline x data contract switch (Brief F3): for a row whose source the contract is ON for, every publishing / scanning
path judges with the strict rule (row 1654: a sentence that only says when / where the event takes place is not a description);
with the switch off nothing changes. Fixture rows: test_fixtures/contract/rows.json."""
import json
import os

import pytest

import data_contract as dc
import description_backup
import description_quality as dq

F = os.path.join(os.path.dirname(__file__), "test_fixtures", "contract")
ROWS = {r["id"]: r for r in json.load(open(os.path.join(F, "rows.json"), encoding="utf-8"))["rows"]}
R1654 = ROWS[1654]


@pytest.fixture(autouse=True)
def _off(monkeypatch):
    monkeypatch.delenv(dc.ENV_SWITCH, raising=False)


def test_the_gap_is_open_while_the_switch_is_off_and_closed_when_on(monkeypatch):
    assert dq.describes_event(R1654["description"], R1654).ok                          # today's behaviour, byte for byte
    monkeypatch.setenv(dc.ENV_SWITCH, str(R1654["source_id"]))
    res = dq.describes_event(R1654["description"], R1654)
    assert not res.ok and res.reason == "venue_or_date_only"
    monkeypatch.setenv(dc.ENV_SWITCH, "99999")                                         # another source: still off
    assert dq.describes_event(R1654["description"], R1654).ok


@pytest.mark.parametrize("city", [None, "Mawgan Porth"])
def test_the_whole_place_phrase_is_filler_with_and_without_a_stored_city(monkeypatch, city):
    monkeypatch.setenv(dc.ENV_SWITCH, "all")
    row = {**R1654, "city": city}
    assert dq.describes_event("The course takes place at Bedruthan Hotel & Spa in Mawgan Porth, Cornwall, on 12 and 13 January 2027.",
                              row).reason == "venue_or_date_only"
    assert dq.describes_event("This event will be held at the Dragonara Hotel in Hampton Wick, Middlesex on 3 March 2027.",
                              {**row, "conference_name": "Spring Meeting"}).reason == "venue_or_date_only"


@pytest.mark.parametrize("rid", [883, 3319, 1934, 3653])
def test_real_descriptions_still_describe_when_on(monkeypatch, rid):
    monkeypatch.setenv(dc.ENV_SWITCH, "all")
    r = ROWS[rid]
    assert dq.describes_event(r["description"], r).ok and dq.describes_event_gated(r["description"], r).ok


def test_a_takes_place_sentence_with_real_content_still_passes(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "all")
    row = {"conference_name": "Paediatric Asthma Update", "city": "Leeds", "source_id": 1}
    text = ("A one-day course on inhaler technique, biologics and acute asthma care in children, "
            "which takes place in Leeds on 12 January 2027.")
    assert dq.describes_event(text, row).ok


def test_gated_check_uses_the_strict_rule_only_for_contract_on_sources(monkeypatch):
    calls = []
    real = dc.describes_event_strict
    monkeypatch.setattr(dc, "describes_event_strict", lambda t, r=None: calls.append(1) or real(t, r))
    assert dq.describes_event_gated(R1654["description"], R1654).ok and calls == []
    monkeypatch.setenv(dc.ENV_SWITCH, str(R1654["source_id"]))
    assert not dq.describes_event_gated(R1654["description"], R1654).ok and calls == [1]


def test_trim_for_publish_final_check_is_strict_when_on(monkeypatch):
    assert dq.trim_for_publish(R1654["description"], R1654).text == R1654["description"]
    monkeypatch.setenv(dc.ENV_SWITCH, str(R1654["source_id"]))
    res = dq.trim_for_publish(R1654["description"], R1654)
    assert res.text is None and res.reason == "venue_or_date_only"


def test_description_writer_check_is_strict_when_on(monkeypatch):
    assert description_backup._describes(R1654["description"], R1654).ok
    monkeypatch.setenv(dc.ENV_SWITCH, str(R1654["source_id"]))
    res = description_backup._describes(R1654["description"], R1654)
    assert not res.ok and res.reason == "venue_or_date_only"


def test_safety_net_scan_is_strict_when_on(monkeypatch):
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "tools"))
    import description_safety_net as net
    rows = [dict(R1654)]
    assert net.failing_rows(rows)[0] == []
    monkeypatch.setenv(dc.ENV_SWITCH, str(R1654["source_id"]))
    bad, errors = net.failing_rows(rows)
    assert errors == [] and [(r["id"], v.reason) for r, v in bad] == [(1654, "venue_or_date_only")]
