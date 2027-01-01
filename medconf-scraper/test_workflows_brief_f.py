"""Brief F wiring in the two nightly workflows: the one contract switch (a repository variable, never a literal), the accuracy sample,
contradiction scan, source-health and quarantine-purge jobs, the cron slots and the matrices. Reads the YAML only."""
import os
import re
from pathlib import Path

import yaml

# WORKFLOWS_DIR lets the failing-then-passing proof run the same test against the pre-change copies.
WORKFLOWS = Path(os.environ.get("WORKFLOWS_DIR") or Path(__file__).resolve().parent.parent / ".github" / "workflows")
SCRAPE = yaml.safe_load((WORKFLOWS / "scrape-daily.yml").read_text())
REMEDIATOR = yaml.safe_load((WORKFLOWS / "remediator-daily.yml").read_text())
SWITCH = "${{ vars.DATA_CONTRACT_SOURCES }}"
RUN_ID = "${{ github.run_id }}-${{ github.run_attempt }}"


def _step(job, needle):
    hits = [s for s in job["steps"] if needle in str(s.get("run", ""))]
    assert len(hits) == 1, (needle, [s.get("name") for s in hits])
    return hits[0]


def _groups(wf, job):
    return {g["group"]: g["source_ids"] for g in wf["jobs"][job]["strategy"]["matrix"]["include"]}


# ------------------------------------------------------------------ the one contract switch

def test_scrape_group_step_takes_the_switch_from_the_repository_variable():
    step = _step(SCRAPE["jobs"]["scrape"], "main.py --run-now")
    assert step["env"].get("DATA_CONTRACT_SOURCES") == SWITCH


def test_every_remediator_run_step_takes_the_switch_from_the_repository_variable():
    steps = [s for name in ("remediate", "remediate-community") for s in REMEDIATOR["jobs"][name]["steps"]
             if "python -m remediator" in str(s.get("run", ""))]
    assert len(steps) == 2, [s.get("name") for s in steps]
    for s in steps:
        assert s["env"].get("DATA_CONTRACT_SOURCES") == SWITCH, s.get("name")


def test_trial_quarantine_copies_are_kept_90_days_in_every_writer_step():
    """FW4: the holding-table copies made during the trial must outlive the owner's review (default is 30 days)."""
    steps = [_step(SCRAPE["jobs"]["scrape"], "main.py --run-now")]
    steps += [s for name in ("remediate", "remediate-community") for s in REMEDIATOR["jobs"][name]["steps"]
              if "python -m remediator" in str(s.get("run", ""))]
    assert len(steps) == 3
    for s in steps:
        assert str(s["env"].get("QUARANTINE_DAYS")) == "90", s.get("name")


def test_every_measurement_and_description_step_that_reads_the_contract_takes_the_switch():
    """Security review V1b M3: without the variable the freshness gate (coverage-check), the source-health payload and the two
    description jobs saw the contract as OFF while the scrape and the remediator ran it."""
    wanted = [(SCRAPE, "coverage-check", "coverage_report.py"), (SCRAPE, "source-health", "source_health_report.py"),
              (REMEDIATOR, "description-fact-check", "description_fact_check.py"),
              (REMEDIATOR, "description-safety-net", "description_safety_net.py")]
    for wf, job, needle in wanted:
        step = _step(wf["jobs"][job], needle)
        assert step["env"].get("DATA_CONTRACT_SOURCES") == SWITCH, (job, needle)


def test_source_health_job_is_serialised():
    """Security review V1b L2: two overlapping runs must not both insert the Monday notification."""
    conc = SCRAPE["jobs"]["source-health"].get("concurrency")
    assert conc and conc.get("group") and conc.get("cancel-in-progress") is False, conc


def test_the_switch_is_never_a_literal_anywhere():
    for p in WORKFLOWS.glob("*.yml"):
        for line in p.read_text().splitlines():
            m = re.match(r"\s*DATA_CONTRACT_SOURCES:\s*(.*)$", line)
            if m:
                assert m.group(1).strip() == SWITCH, (p.name, line)


# ------------------------------------------------------------------ the three new jobs

def _gate_env(step):
    assert step["env"].get("ACCURACY_GATE") == "${{ vars.ACCURACY_GATE }}"
    assert '[ "$ACCURACY_GATE" != "on" ]' in step["run"] and 'NOFAIL="--no-fail"' in step["run"]
    assert step["run"].rstrip().endswith("$NOFAIL")


def test_accuracy_sample_job():
    job = SCRAPE["jobs"]["accuracy-sample"]
    assert job["needs"] == "scrape" and job["runs-on"] == "ubuntu-latest" and job["timeout-minutes"] == 60
    assert "always()" in str(job["if"]) and not job.get("continue-on-error")
    assert job["strategy"]["matrix"]["shard"] == [0, 1]
    step = _step(job, "accuracy_report.py")
    assert ("python accuracy_report.py --sources all --shard ${{ matrix.shard }}/2 --budget-seconds 2700 "
            f"--run-id acc-gh{RUN_ID}") in step["run"]
    _gate_env(step)
    assert set(step["env"]) == {"SUPABASE_URL", "SUPABASE_KEY", "ACCURACY_GATE"}
    assert any("playwright install" in str(s.get("run", "")) for s in job["steps"])
    up = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/upload-artifact")]
    assert len(up) == 1 and up[0]["with"]["retention-days"] == 3 and up[0]["with"]["path"].startswith("reports/accuracy")


def test_contradiction_scan_job():
    job = SCRAPE["jobs"]["contradiction-scan"]
    assert job["needs"] == "scrape" and job["runs-on"] == "ubuntu-latest" and job["timeout-minutes"] == 10
    assert "always()" in str(job["if"]) and not job.get("continue-on-error")
    step = _step(job, "contradiction_scan.py")
    assert f"python contradiction_scan.py --run-id con-gh{RUN_ID}" in step["run"]
    _gate_env(step)
    assert set(step["env"]) == {"SUPABASE_URL", "SUPABASE_KEY", "ACCURACY_GATE"}
    up = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/upload-artifact")]
    assert all(s["with"]["retention-days"] == 3 for s in up)


def test_source_health_job_reports_and_never_gates():
    job = SCRAPE["jobs"]["source-health"]
    assert sorted(job["needs"]) == ["accuracy-sample", "contradiction-scan"]
    assert "always()" in str(job["if"]) and job["runs-on"] == "ubuntu-latest" and job["timeout-minutes"] == 15
    health, purge = _step(job, "source_health_report.py"), _step(job, "purge_quarantine.py")
    assert health["run"].strip() == "python source_health_report.py"
    assert purge["run"].strip() == "python tools/purge_quarantine.py --apply"
    assert health.get("continue-on-error") is True and purge.get("continue-on-error") is True
    assert job["steps"].index(health) < job["steps"].index(purge)
    assert set(health["env"]) == {"SUPABASE_URL", "SUPABASE_KEY", "DATA_CONTRACT_SOURCES"}
    assert set(purge["env"]) == {"SUPABASE_URL", "SUPABASE_KEY"}


def test_new_jobs_use_no_secret_beyond_supabase():
    for name in ("accuracy-sample", "contradiction-scan", "source-health"):
        text = yaml.dump(SCRAPE["jobs"][name])
        assert set(re.findall(r"secrets\.(\w+)", text)) == {"SUPABASE_URL", "SUPABASE_KEY"}, name


# ------------------------------------------------------------------ crons, matrices, rewrite switch

def test_no_cron_on_the_top_of_the_hour_and_the_two_slots_are_unchanged():
    for p in WORKFLOWS.glob("*.yml"):
        wf = yaml.safe_load(p.read_text())
        for c in (wf.get(True) or wf.get("on") or {}).get("schedule", []):
            assert c["cron"].split()[0] != "0", (p.name, c["cron"])
    assert (SCRAPE.get(True) or SCRAPE["on"])["schedule"] == [{"cron": "41 1 * * *"}]
    assert (REMEDIATOR.get(True) or REMEDIATOR["on"])["schedule"] == [{"cron": "47 3 * * *"}]


def test_scrape_and_remediator_groups_are_the_same():
    s, r = _groups(SCRAPE, "scrape"), _groups(REMEDIATOR, "remediate")
    assert s.keys() == r.keys() | {"T", "U", "V", "W", "X", "Y", "Z", "AA", "BB", "CC", "DD", "EE", "FF", "GG", "HH", "II", "JJ",
                                    "KK", "LL", "MM", "NN", "OO", "PP", "QQ", "RR", "SS", "TT", "UU", "VV",
                                    "WW", "XX", "YY", "ZZ", "AB", "AC", "AD", "AE", "AF", "AG", "AH", "AI", "AJ"}                 # masterlist v2 readers: nothing may search other pages for them
    for g in r:
        # Diabetes UK 169 is deliberately absent from the remediator (its fees live on a site whose terms bar scraping)
        want = [i for i in s[g].split(",") if not (g == "S" and i == "169")]
        assert r[g].split(",") == want, g


def test_existing_job_timeouts_are_unchanged():
    # wave FR (2026-12-11): 350 only for a manual recheck_all dispatch; scheduled and plain runs keep 120
    assert SCRAPE["jobs"]["scrape"]["timeout-minutes"] == "${{ inputs.recheck_all && 350 || 120 }}"
    assert REMEDIATOR["jobs"]["remediate"]["timeout-minutes"] == 90


def test_description_rewrite_is_still_off_everywhere():
    for p in WORKFLOWS.glob("*.yml"):
        wf = yaml.safe_load(p.read_text())
        envs = [wf.get("env") or {}]
        for job in (wf.get("jobs") or {}).values():
            envs.append(job.get("env") or {})
            envs += [s.get("env") or {} for s in job.get("steps", [])]
        assert all("DESCRIPTION_REWRITE" not in e for e in envs), p.name


def test_scrape_runs_are_serialised_and_never_cancelled():
    # FR4-b: a nightly run queues behind a long manual recheck instead of overlapping it (tier replace is not CAS)
    assert SCRAPE["concurrency"] == {"group": "scrape-sources", "cancel-in-progress": False}
