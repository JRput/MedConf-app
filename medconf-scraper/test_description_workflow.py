"""FV-B L4: the description-fact-check job has read-only repository permissions (it uses only the Supabase secrets)."""
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "remediator-daily.yml"


def test_description_fact_check_job_is_read_only():
    wf = yaml.safe_load(WORKFLOW.read_text())
    job = wf["jobs"]["description-fact-check"]
    assert job.get("permissions") == {"contents": "read"}
