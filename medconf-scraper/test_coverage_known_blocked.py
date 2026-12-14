"""EV-F2: KNOWN_BLOCKED sources never turn the coverage gate red; unknown stale sources still do."""
import coverage_report as cr


def _cur(stale_sid):
    fresh = {"median": 30.0, "max": 60.0, "stale_n": 3, "oldest_id": 9, "n": 5}
    src = {"events": 5, "name": "S", "fees_pct": 80.0, "abstracts_pct": 80.0, "venue_pct": 80.0, "city_pct": 80.0,
           "freshness_age_days": fresh}
    return {"sources": {str(stale_sid): src}, "totals": {"events": 5, "fees_pct": 80.0, "abstracts_pct": 80.0, "venue_pct": 80.0, "city_pct": 80.0, "freshness_age_days": fresh}}


ALL = lambda sid: True  # noqa: E731


def test_known_blocked_stale_is_not_red():
    for sid in (69, 78):
        probs, adv = cr.evaluate(None, _cur(sid), [], enforced=ALL)
        assert probs == []
        assert any(a.startswith(cr.KNOWN_BLOCKED_PREFIX) and f"source {sid} " in a for a in adv)


def test_unknown_stale_is_still_red():
    probs, adv = cr.evaluate(None, _cur(52), [], enforced=ALL)
    assert len(probs) == 1 and probs[0].startswith("source 52 ")
    assert not any(a.startswith(cr.KNOWN_BLOCKED_PREFIX) for a in adv)


def test_report_shows_known_blocked_line():
    cur = _cur(78)
    probs, adv = cr.evaluate(None, cur, [], enforced=ALL)
    md = cr.render_markdown(cur, probs, "2026-12-14", adv)
    assert "**Known blocked (never red):** source 78" in md
    assert "**Regressions:** none" in md
    assert "known blocked: " not in md


def test_known_blocked_ids_documented():
    assert {69, 78, 147, 159, 160, 164, 53, 42} <= set(cr.KNOWN_BLOCKED)
    assert all(isinstance(v, str) and v for v in cr.KNOWN_BLOCKED.values())
