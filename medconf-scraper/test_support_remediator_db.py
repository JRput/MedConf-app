"""Test support (no tests): the bridge between the remediator tests' fake Supabase clients and database.py.

Since Brief F4 every remediator write goes through database.py (`remediator_patch`, `remediator_insert_tiers`,
`remediator_replace_tiers`, `replace_rpc_available`; docs/brief_f_db_api.md). The existing remediator tests stand a
fake client in for `runner._get_supabase` and assert on the compare-and-swap / RPC calls it receives; the bridge makes
those tests keep proving exactly that:

  * `database.supabase` becomes a proxy that forwards to whatever `runner._get_supabase()` returns at call time, so
    the real database.py functions (contract OFF = today's compare-and-swap / RPC logic) run against the fake client;
  * when database.py does not carry the F4 functions yet (the parallel ticket has not landed), a REFERENCE copy of
    today's logic (ported verbatim from the pre-F4 runner) is installed in their place. Once the real functions exist
    the reference is not used.

Use: `pytestmark = pytest.mark.usefixtures("remediator_db_bridge")` after
`from test_support_remediator_db import remediator_db_bridge  # noqa: F401`.
"""
import logging

import pytest

logger = logging.getLogger("remediator.runner")

REPLACE_TIERS_RPC = "remediator_replace_tiers_if_zero_or_generic"
_RPC_ABSENT_CODES = ("PGRST202", "42883")
F4_FUNCTIONS = ("remediator_patch", "remediator_insert_tiers", "remediator_replace_tiers", "replace_rpc_available")


def _sb():
    import database
    return database.supabase


def ref_replace_rpc_available() -> bool:
    try:
        _sb().rpc(REPLACE_TIERS_RPC, {"p_conference_id": 0, "p_tiers": []}).execute()
        return True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(c in text for c in _RPC_ABSENT_CODES) or "Could not find the function" in text:
            logger.warning("remediator: %s is not installed yet (migration 20261027000001 pending): "
                           "skipping zero/partial pricing rows this run", REPLACE_TIERS_RPC)
        else:
            logger.warning("remediator: %s probe failed (%s): skipping zero/partial pricing rows "
                           "this run", REPLACE_TIERS_RPC, str(e)[:120])
        return False


def _tier_rpc(name, conference_id, tiers) -> int:
    res = _sb().rpc(name, {"p_conference_id": conference_id, "p_tiers": tiers}).execute()
    n = res.data
    if isinstance(n, int) and not isinstance(n, bool):
        return n
    logger.warning(f"remediator: unexpected tier rpc result for {conference_id}: {repr(n)[:80]}")
    return 0


def ref_insert_tiers(conference_id, tiers, ctx, conf):
    return _tier_rpc("remediator_insert_tiers_if_empty", conference_id, tiers)


def ref_replace_tiers(conference_id, tiers, ctx, conf):
    return _tier_rpc(REPLACE_TIERS_RPC, conference_id, tiers)


def _location_companions(row, field, value):
    if not row:
        return {}
    try:
        import location
        merged = {**row, field: value}
        include_country = "country" in row
        res = location.normalise(merged.get("venue_name"), merged.get("city"), merged.get("region"),
                                 merged.get("address_text"), merged.get("event_format"), merged.get("conference_name"),
                                 prior_country=row.get("country"))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"remediator: location normaliser failed ({type(e).__name__}: {e}); plain {field} patch")
        return {}
    out = {}
    cols = ("city", "region") + (("country",) if include_country else ())
    for col in cols:
        new = getattr(res, col)
        if col == field:
            new = new or value
        if col != field and (new or None) == (row.get(col) or None):
            continue
        out[col] = (new, row.get(col))
    return out


def ref_patch(conference_id, field, value, expected, ctx, evidence_cols=None, existing=None, method="remediator"):
    sb = _sb()
    if field == "abstract_status":
        q = sb.table("conferences").update({**value, **(evidence_cols or {})}).eq("id", conference_id)
        src = expected if isinstance(expected, dict) else {}
        for col in ("abstract_open", "abstract_deadline", "abstract_deadline_note"):
            v = src.get(col)
            if v is None:
                q = q.is_(col, "null")
            else:
                q = q.eq(col, str(v).lower() if isinstance(v, bool) else v)
        return bool(q.execute().data)
    payload = {field: value}
    companions = {}
    if field in ("venue_name", "city"):
        payload.update(evidence_cols or {})
        companions = _location_companions(existing, field, value)
        for col, (new, _read) in companions.items():
            payload[col] = new
    q = sb.table("conferences").update(payload).eq("id", conference_id)
    if expected is None:
        q = q.is_(field, "null")
    else:
        q = q.eq(field, expected)
    for col, (_new, read) in companions.items():
        if col == field:
            continue
        q = q.is_(col, "null") if read is None else q.eq(col, read)
    return bool(q.execute().data)


class _ClientProxy:
    """database.supabase while a bridged test runs: whatever the runner's _get_supabase() returns now."""

    def __init__(self, real, runner):
        self._real, self._runner = real, runner

    def __getattr__(self, name):
        cur = self._runner._get_supabase()
        if cur is self:
            cur = self._real
        return getattr(cur, name)


@pytest.fixture
def remediator_db_bridge(monkeypatch):
    import database
    from remediator import runner
    monkeypatch.setattr(database, "supabase", _ClientProxy(database.supabase, runner))
    monkeypatch.setattr(database, "_REPLACE_RPC", {}, raising=False)      # the probe result is cached per process
    reference = {"remediator_patch": ref_patch, "remediator_insert_tiers": ref_insert_tiers,
                 "remediator_replace_tiers": ref_replace_tiers, "replace_rpc_available": ref_replace_rpc_available}
    for name in F4_FUNCTIONS:
        if not hasattr(database, name):
            monkeypatch.setattr(database, name, reference[name], raising=False)
    yield
