"""probe_models.evaluate(): live>=2 / exactly 1 / 0, and 410 counts as dead (HTTP mocked)."""
import sys
import types
from unittest import mock

import probe_models as pm
from probe_models import ProbeResult


def R(chain, model, status):
    return ProbeResult(chain, model, status, 0.1, "")


def test_two_live_is_healthy(capsys):
    res = [R("text", "a", "LIVE"), R("text", "b", "LIVE"), R("vision", "v", "LIVE"), R("vision", "w", "LIVE")]
    code, deg = pm.evaluate(res, ["text", "vision"])
    assert code == 0 and deg == []
    assert "DEGRADED" not in capsys.readouterr().err


def test_exactly_one_live_is_degraded_but_exit_zero(capsys):
    res = [R("text", "a", "LIVE"), R("text", "b", "DEAD"), R("text", "c", "ERROR"),
           R("vision", "v", "LIVE"), R("vision", "w", "LIVE")]
    code, deg = pm.evaluate(res, ["text", "vision"])
    assert code == 0 and len(deg) == 1 and "text" in deg[0] and "'a'" in deg[0]
    assert "::warning::" in capsys.readouterr().err


def test_zero_live_is_red():
    res = [R("text", "a", "DEAD"), R("text", "b", "DEAD"), R("vision", "v", "LIVE"), R("vision", "w", "LIVE")]
    code, _ = pm.evaluate(res, ["text", "vision"])
    assert code == 1


def test_dead_primary_with_two_live_backups_only_warns(capsys):
    res = [R("vision", "v", "DEAD"), R("vision", "w", "LIVE"), R("vision", "x", "LIVE")]
    code, deg = pm.evaluate(res, ["vision"])
    assert code == 0 and deg == []
    assert "primary 'vision' model 'v'" in capsys.readouterr().err


def test_410_counts_as_dead_and_drives_degraded():
    class Gone(Exception):
        status_code = 410

    class Client:
        class chat:
            class completions:
                @staticmethod
                def create(model, **kw):
                    if model == "live":
                        m = types.SimpleNamespace(content="ok")
                        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=m, finish_reason="stop")])
                    raise Gone("gone")

    dead = pm._probe_text(Client, "gone-model")
    live = pm._probe_text(Client, "live")
    assert dead.status == "DEAD" and live.status == "LIVE"
    code, deg = pm.evaluate([live, dead], ["text"])
    assert code == 0 and deg


def test_degraded_outputs_written(tmp_path, monkeypatch):
    s, o = tmp_path / "s.md", tmp_path / "o.txt"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(s))
    monkeypatch.setenv("GITHUB_OUTPUT", str(o))
    pm._write_degraded_outputs(["text chain only one"])
    assert "DEGRADED" in s.read_text() and "degraded=true" in o.read_text()
    o.write_text("")
    pm._write_degraded_outputs([])
    assert "degraded=false" in o.read_text()
