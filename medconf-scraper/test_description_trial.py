"""Trial runner: stratification, dry run writes nothing, apply uses write_with_backup, report format."""
import json
from types import SimpleNamespace as NS

from tools import description_trial as T

SOCS = ["ESMO", "AACR", "EANM", "Advance HE", "RCGP", "RCR", "SAM", "SCCM", "BSGE", "ERS", "RCEM", "BIA", "BTS", "RCOG", "BOPA", "FPH"]


def world(per=6):
    soc, rows, i = {}, [], 0
    for sid, s in enumerate(SOCS, 1):
        soc[sid] = s
        for k in range(per):
            i += 1
            rows.append({"id": i, "source_id": sid, "conference_name": f"{s} event {k}", "description": f"old {i}"})
    return rows, soc


def passes(r):
    return r["id"] % 5 == 0


def fake_process(row, source):
    if row["id"] % 7 == 0:
        return NS(action="blank", new_text=None, reason="no_source_text", model=None, tokens=0,
                  page=NS(outcome="no_text", text="", url=None, how=None, detail=None))
    if row["id"] % 3 == 0:
        return NS(action="unchanged_ok", new_text=None, reason=None, model=None, tokens=0, page=NS(outcome="ok", text="t", url="https://x/y", how="httpx", detail=None))
    return NS(action="rewritten", new_text=f"New text {row['id']}.", reason="ok", model="m", tokens=100,
              page=NS(outcome="ok", text="t", url=f"https://x/{row['id']}", how="browser", detail=None))


def test_stratification_named_sources_and_size():
    rows, soc = world()
    picked, info = T.select_sample(rows, soc, passes, 50, seed=1)
    assert len(picked) == 50 and len({r["id"] for r in picked}) == 50
    for s in T.REQUIRED:
        assert sum(1 for r in picked if soc[r["source_id"]] == s) >= 2
    assert len({soc[r["source_id"]] for r in picked}) > len(T.REQUIRED)       # others spread in
    assert sum(1 for r in picked if passes(r)) >= T.MIN_PASSING
    assert info["required_missing"] == []
    assert [r["id"] for r in picked] == [r["id"] for r in T.select_sample(rows, soc, passes, 50, seed=1)[0]]   # deterministic
    assert [r["id"] for r in picked] != [r["id"] for r in T.select_sample(rows, soc, passes, 50, seed=2)[0]]


def test_missing_required_source_reported():
    rows, soc = world()
    rows = [r for r in rows if soc[r["source_id"]] != "SAM"]
    _, info = T.select_sample(rows, soc, passes, 50, seed=1)
    assert info["required_missing"] == ["SAM"]


def test_dry_run_writes_nothing(tmp_path):
    rows, soc = world()
    calls = []
    s, items = T.run_trial(object(), rows, soc, passes, fake_process, seed=7, apply=False, out_dir=tmp_path,
                           writer=lambda *a, **k: calls.append(1), workers=1, today=__import__("datetime").date(2026, 12, 6))
    assert calls == [] and s["written"] == 0 and s["applied"] is False
    assert s["run_id"] == "trial-2026-12-06-7"


def test_apply_writes_via_backup_under_one_run_id(tmp_path):
    rows, soc = world()
    calls = []

    def writer(client, cid, **kw):
        calls.append((cid, kw))
        return True
    s, items = T.run_trial(object(), rows, soc, passes, fake_process, seed=7, apply=True, out_dir=tmp_path, writer=writer, workers=1)
    assert {kw["run_id"] for _, kw in calls} == {s["run_id"]}
    assert len(calls) == s["actions"].get("rewritten", 0) + s["actions"].get("blank", 0)
    blank = [kw for _, kw in calls if kw["new_text"] is None]
    assert blank and all(kw["new_quality"] == "blanked" for kw in blank)
    assert all(kw["old_text"].startswith("old ") for _, kw in calls)
    assert s["written"] == len(calls)


def test_report_files(tmp_path):
    rows, soc = world()
    s, items = T.run_trial(object(), rows, soc, passes, fake_process, seed=3, apply=False, out_dir=tmp_path, writer=None, workers=1)
    md = (tmp_path / "trial_50.md").read_text()
    assert md.startswith("# Description trial") and f"run_id: `{s['run_id']}`" in md and "seed 3" in md
    assert "## Blanks" in md and "no_source_text" in md and "NVIDIA tokens: " in md and "per source:" in md
    assert "### " in md and "- page: https://x/" in md and "(read via browser)" in md and "- old: old " in md and "- new: New text" in md
    js = json.loads((tmp_path / "trial_50.json").read_text())
    assert js["summary"]["n"] == 50 and len(js["rows"]) == 50
    assert {"id", "title", "source", "url", "old", "new", "action", "reason"} <= set(js["rows"][0])


def test_process_error_is_recorded_not_raised(tmp_path):
    rows, soc = world()

    def bad(row, src):
        raise RuntimeError("boom")
    s, items = T.run_trial(object(), rows, soc, passes, bad, seed=1, apply=True, out_dir=tmp_path,
                           writer=lambda *a, **k: 1 / 0, workers=1)
    assert s["actions"] == {"error": 50} and s["written"] == 0
