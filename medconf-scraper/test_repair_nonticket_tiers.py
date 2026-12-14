"""tools/repair_nonticket_tiers.py (ticket R-T2 / Q1): the hard-coded review, the plan, and the apply order (holding copy
first, compare-and-swap, only the reviewed ids). Fake database / client, no network."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))

import fee_rules  # noqa: E402
import repair_nonticket_tiers as R  # noqa: E402


def _stored(cid):
    sid, _v, reviewed = R.REVIEWED[cid]
    return [{"id": r["id"], "conference_id": cid, "tier_label": r["tier_label"], "price_gbp": r["price_gbp"],
             "currency": r["currency"], "created_at": "2026-10-13T21:26:34+00:00", "written_by": None,
             "evidence_text": None, "session_id": None} for r in reviewed]


def _state(cids=None):
    cids = list(cids or R.REVIEWED)
    confs = {c: {"id": c, "source_id": R.REVIEWED[c][0], "conference_name": f"event {c}", "archived": False} for c in cids}
    return confs, {c: _stored(c) for c in cids}


def _plan(confs, tiers, **kw):
    return R.plan_events(confs, tiers, only=set(confs), **kw)


# ------------------------------------------------------------------------------------------------ the review itself

def test_review_covers_the_eighteen_events_and_75_tiers():
    assert sorted(R.REVIEWED) == sorted([2786, 2787, 2788, 3469, 3068, 2030, 3007, 3010, 3011, 3012, 3014,
                                         2563, 2564, 2565, 2566, 2567, 2943, 2944])
    ids = [r["id"] for _s, _v, rs in R.REVIEWED.values() for r in rs]
    assert len(ids) == 75 and len(set(ids)) == 75
    assert {c for c, (_s, v, _r) in R.REVIEWED.items() if not v} == {2786, 2787, 2788}     # ERA: no readable page


def test_charge_labels_are_refused_by_the_fixed_gate():
    """The cancellation / hold / nonrefundable tiers are exactly what fee_rules now refuses on a stored tier."""
    for _sid, _v, reviewed in R.REVIEWED.values():
        for r in reviewed:
            if r["reason"] in (R.REFUND, R.DEPOSIT):
                ok, code, _ = fee_rules.label_verdict(r["tier_label"], in_fee_table=True)
                assert not ok and code == r["reason"], r


# ------------------------------------------------------------------------------------------------ plan

def test_plan_deletes_verified_events_and_holds_unverified():
    plan = R.plan_events(*_state())
    act = {ev["conference_id"]: ev["action"] for ev in plan}
    assert {c for c, a in act.items() if a == "hold"} == {2786, 2787, 2788}
    assert {c for c, a in act.items() if a == "delete"} == set(R.REVIEWED) - {2786, 2787, 2788}
    s = R.summary(plan)
    assert s["tiers_removed"] == 57 and s["tiers_relabelled"] == 0 and s["events_left_without_tiers"] == 15
    assert s["tiers_kept"] == 18                                       # the held ERA tiers


def test_include_unverified_deletes_era_too():
    s = R.summary(R.plan_events(*_state(), include_unverified=True))
    assert s["tiers_removed"] == 75 and s["events_held"] == 0 and s["events_left_without_tiers"] == 18


def test_drifted_tier_skips_the_event_and_other_tiers_are_kept():
    confs, tiers = _state([2943])
    tiers[2943][0]["tier_label"] = "Full Access · Physician · Early bird"          # changed since the review
    tiers[2943].append({"id": 99999, "conference_id": 2943, "tier_label": "Delegate", "price_gbp": 10, "currency": "USD"})
    ev = _plan(confs, tiers)[0]
    assert ev["action"] == "skip" and ev["drift"] == [69429]
    assert {t["id"] for t in ev["keep"]} == {69429, 69430, 69432, 69433, 99999}   # nothing deleted on a skipped event


def test_extra_tier_written_since_is_kept():
    confs, tiers = _state([2565])
    tiers[2565].append({"id": 99998, "conference_id": 2565, "tier_label": "ACEP Member", "price_gbp": 1395,
                        "currency": "USD"})
    ev = _plan(confs, tiers)[0]
    assert ev["action"] == "delete" and [t["id"] for t in ev["keep"]] == [99998]
    assert [r["id"] for r in ev["delete"]] == [68593, 68594]


@pytest.mark.parametrize("change", [{"archived": True}, {"source_id": 1}])
def test_archived_or_moved_event_is_skipped(change):
    confs, tiers = _state([2030])
    confs[2030].update(change)
    assert _plan(confs, tiers)[0]["action"] == "skip"


def test_only_filter():
    plan = R.plan_events(*_state(), only={2563})
    assert [ev["conference_id"] for ev in plan] == [2563]


# ------------------------------------------------------------------------------------------------ apply

class _Q:
    def __init__(self, sb, table):
        self.sb, self.table, self.filters, self.op = sb, table, [], "select"

    def select(self, *_a):
        return self

    def eq(self, col, v):
        self.filters.append((col, v))
        return self

    def in_(self, col, vs):
        self.filters.append((col, tuple(vs)))
        return self

    def execute(self):
        rows = self.sb.rows[self.table]
        out = [r for r in rows if all((r.get(c) in v) if isinstance(v, tuple) else r.get(c) == v for c, v in self.filters)]
        return SimpleNamespace(data=[dict(r) for r in out])


class _SB:
    def __init__(self, confs, tiers):
        self.rows = {"conferences": list(confs.values()), "pricing_tiers": [t for ts in tiers.values() for t in ts]}

    def table(self, name):
        return _Q(self, name)


def _fake_db(sb, log, contract_on=False):
    def delete_where(cid, ids, ctx=None, reason="repair", expected_labels=None):
        log.append(("delete", reason, tuple(ids)))
        before = len(sb.rows["pricing_tiers"])
        sb.rows["pricing_tiers"] = [t for t in sb.rows["pricing_tiers"]
                                    if not (t["id"] in ids and t["tier_label"] == expected_labels[t["id"]])]
        return before - len(sb.rows["pricing_tiers"])
    return SimpleNamespace(
        tool_context=lambda name, sid: SimpleNamespace(writer=f"tool:{name}", source_id=sid),
        _contract_on_for=lambda cid, *h, ctx=None: (contract_on, 80),
        _qrow=lambda ctx, sid, table, reason, row_id=None, conference_id=None, old=None: {"row_id": row_id, "reason": reason},
        delete_pricing_tiers_where=delete_where)


def test_apply_copies_first_then_deletes_only_reviewed_ids(monkeypatch):
    import quarantine
    confs, tiers = _state([2943])
    tiers[2943].append({"id": 99999, "conference_id": 2943, "tier_label": "Delegate", "price_gbp": 10, "currency": "USD"})
    sb, log = _SB(confs, tiers), []
    monkeypatch.setattr(quarantine, "record", lambda client, rows: log.append(("copy", tuple(r["row_id"] for r in rows))) or [1])
    ev = _plan(confs, tiers)[0]
    n, note = R.apply_event(_fake_db(sb, log), sb, ev)
    assert (n, note) == (4, "ok")
    assert [t["id"] for t in sb.rows["pricing_tiers"]] == [99999]
    # per reason: copy, then delete of the same ids
    for i in range(0, len(log), 2):
        assert log[i][0] == "copy" and log[i + 1][0] == "delete" and log[i][1] == log[i + 1][2]
    assert {x[1] for x in log if x[0] == "delete"} == {R.DEPOSIT, R.OTHER_EDITION, R.REFUND}


def test_apply_with_contract_on_leaves_the_copy_to_database(monkeypatch):
    import quarantine
    confs, tiers = _state([2563])
    sb, log = _SB(confs, tiers), []
    monkeypatch.setattr(quarantine, "record", lambda *a, **k: log.append(("copy",)) or [1])
    n, note = R.apply_event(_fake_db(sb, log, contract_on=True), sb, _plan(confs, tiers)[0])
    assert (n, note) == (2, "ok") and ("copy",) not in log


def test_apply_refuses_when_a_tier_changed_after_planning(monkeypatch):
    import quarantine
    confs, tiers = _state([3011])
    sb, log = _SB(confs, tiers), []
    monkeypatch.setattr(quarantine, "record", lambda *a, **k: log.append(("copy",)) or [1])
    ev = _plan(confs, tiers)[0]
    sb.rows["pricing_tiers"][0]["price_gbp"] = 999                     # changed between the plan and the write
    n, note = R.apply_event(_fake_db(sb, log), sb, ev)
    assert n == 0 and note.startswith("skipped") and log == []
    assert len(sb.rows["pricing_tiers"]) == 6
