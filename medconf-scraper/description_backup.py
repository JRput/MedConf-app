"""30-day backup + restore around description writes (TICKET_DESCRIPTIONS owner update 2026-12-05).

THE ONE PUBLISH PATH (owner update 3, 2026-12-06): this module is the only code that writes `conferences.description`
(test_description_single_writer.py scans every module and fails on any other writer). Extractors, the remediator, the
community path and every tool store what they find as source text (description_store.save_source_text) and the description
writer publishes from it through write_with_backup(). A text is published only if description_quality.describes_event()
says it positively describes the event; a refused text is not written, not backed up, and write_with_backup returns False.
A NULL new text (a blanking) is always allowed, and still backed up.
For a row whose source the data contract is ON for (data_contract.contract_on), the check is the stricter
data_contract.describes_event_strict (a sentence that only says when / where the event is does not describe it).
THE UPDATE ITSELF is database.publish_description (Brief F3 "one gate": database.py is the only module that writes
`conferences`); this module decides WHETHER a text may be published, backs the old one up, and calls it.

write_with_backup(): the backup row is inserted FIRST, then the conference update runs as a compare-and-swap on
the old text; a CAS miss deletes the backup row again (nothing was replaced, so nothing to restore) and returns
False. If the backup cannot be written the conference is not touched.
restore(): puts old_description / old_quality back only where the current text still equals the text we wrote.
purge_expired(): deletes backups past expires_at (tools/purge_description_backups.py).
Table: public.description_backups (migration 20261205000007, service role only).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

TABLE = "description_backups"
from description_quality import REWRITTEN

# The owner coded these rows by hand after a wrong-information finding: nothing writes them again (FV-B H2).
PROTECTED_QUALITY = "blanked_wrong_info"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_row(client, conference_id: int) -> Optional[dict]:
    """The stored conference row (the columns the positive check and the protection rule need), or None when it cannot be read."""
    try:
        d = client.table("conferences").select("*").eq("id", conference_id).execute().data
        return dict(d[0]) if d else None
    except Exception as e:  # noqa: BLE001
        logger.warning("row %s could not be read for the description check: %s", conference_id, e)
        return None


def _describes(text: str, row: dict):
    """description_quality.describes_event(text, row): an object with .ok / .reason / .detail. Imported at call time. For a row
    whose source the data contract is ON for, data_contract.describes_event_strict (row-1654 rule) instead. If the check
    cannot be loaded or crashes, the text is refused (fail closed: nothing unchecked is published)."""
    try:
        if _contract_on_for_row(row):
            from data_contract import describes_event_strict
            return describes_event_strict(text, row)
        from description_quality import describes_event
        return describes_event(text, row)
    except Exception as e:  # noqa: BLE001
        class _Refused:
            ok, reason, detail = False, "check_unavailable", f"{type(e).__name__}: {e}"
        return _Refused()


def _contract_on_for_row(row: dict) -> bool:
    """True when the data contract is ON for the row's source (env DATA_CONTRACT_SOURCES)."""
    import data_contract
    return bool(data_contract.contract_on((row or {}).get("source_id")))


def write_with_backup(client, conference_id: int, *, old_text: Optional[str], new_text: Optional[str],
                      new_quality: str, run_id: str, reason: str, row: Optional[dict] = None) -> bool:
    """Back up `old_text`, then set description = new_text (CAS on old_text). True only if the row was written.

    A non-null `new_text` must pass description_quality.describes_event(new_text, row) first; refused: nothing is written, no
    backup row is made, False is returned and the reason is logged. `row` = the conference fields the check needs
    (conference_name, start_date, end_date, city, venue_name, region, country, source_id); when absent (or when the stored row
    is unreadable and so cannot supply them) they are fetched. A NULL `new_text` is always allowed."""
    if old_text == new_text:
        return False
    if new_text is not None and new_quality == "ok":
        new_quality = REWRITTEN               # a written rewrite is protected from the nightly scrape
    stored = _load_row(client, conference_id)
    old_quality = stored.get("description_quality") if stored else None
    if old_quality == PROTECTED_QUALITY:
        logger.info("row %s is coded %s: not written", conference_id, PROTECTED_QUALITY)
        return False
    if new_text is not None:
        check_row = {**(stored or {}), **(row or {}), "id": conference_id}
        verdict = _describes(new_text, check_row)
        if not verdict.ok:
            logger.info("row %s: text refused, not a description of the event (%s: %s) %r", conference_id,
                        verdict.reason, getattr(verdict, "detail", None), new_text[:80])
            return False
    try:
        ins = client.table(TABLE).insert({
            "conference_id": conference_id, "run_id": run_id, "old_description": old_text,
            "new_description": new_text, "new_quality": new_quality, "reason": reason,
            "old_quality": old_quality,
        }).execute().data
    except Exception as e:  # noqa: BLE001
        logger.error("backup insert failed for %s, row left untouched: %s", conference_id, e)
        return False
    backup_id = ins[0]["id"] if ins else None
    if backup_id is None:
        logger.error("backup insert returned no id for %s, row left untouched", conference_id)
        return False
    try:
        # the quality guard sits in the update itself: a recode that lands after the read above cannot slip through
        import database          # lazy: importing it opens the Supabase client
        got = database.publish_description(conference_id, new_text, old_text, new_quality, client=client)
    except Exception as e:  # noqa: BLE001
        logger.error("conference update failed for %s: %s", conference_id, e)
        # the update may have committed before the error surfaced: look before dropping the backup
        try:
            cur = client.table("conferences").select("description").eq("id", conference_id).execute().data
        except Exception as e2:  # noqa: BLE001
            logger.error("re-read of %s failed (%s): backup %s kept", conference_id, e2, backup_id)
            return False
        if cur and cur[0].get("description") == new_text:
            return True                           # it did commit: the backup stays
        if not cur or cur[0].get("description") != old_text:
            logger.error("row %s is neither old nor new text after an error: backup %s kept", conference_id, backup_id)
            return False
        got = None
    if got:
        return True
    _drop_backup(client, backup_id)               # not applied: the row changed since it was read
    return False


def _drop_backup(client, backup_id) -> None:
    try:
        client.table(TABLE).delete().eq("id", backup_id).execute()
    except Exception as e:  # noqa: BLE001
        logger.warning("could not delete unused backup %s (%s); marking it not applied", backup_id, e)
        try:
            client.table(TABLE).update({"reason": "NOT_APPLIED", "restored_at": _now()}).eq("id", backup_id).execute()
        except Exception:  # noqa: BLE001
            pass


def restore(client, *, run_id: Optional[str] = None, ids: Optional[List[int]] = None, dry_run: bool = True) -> Dict:
    """Restore backed-up rows of `run_id` and/or conference `ids`. CAS: only where the current text still equals
    the text the run wrote; rows edited since are skipped. Dry run (default) writes nothing."""
    if run_id is None and not ids:
        raise ValueError("restore needs run_id and/or ids")
    q = client.table(TABLE).select("*").is_("restored_at", "null")
    if run_id is not None:
        q = q.eq("run_id", run_id)
    if ids:
        q = q.in_("conference_id", list(ids))
    backups = sorted(q.execute().data or [], key=lambda b: b["id"], reverse=True)   # newest first
    out = {"dry_run": dry_run, "candidates": len(backups), "restored": 0, "would_restore": 0,
           "skipped_changed": 0, "skipped_missing": 0, "rows": []}
    seen = set()
    for b in backups:
        cid = b["conference_id"]
        if cid in seen:                                     # older backup of a row already handled this call
            continue
        seen.add(cid)
        cur = client.table("conferences").select("id,description").eq("id", cid).execute().data
        if not cur:
            out["skipped_missing"] += 1
            out["rows"].append({"id": cid, "backup_id": b["id"], "status": "skipped_missing"})
            continue
        if cur[0].get("description") != b.get("new_description"):
            out["skipped_changed"] += 1
            out["rows"].append({"id": cid, "backup_id": b["id"], "status": "skipped_changed"})
            continue
        if dry_run:
            out["would_restore"] += 1
            out["rows"].append({"id": cid, "backup_id": b["id"], "status": "would_restore"})
            continue
        import database
        got = database.publish_description(cid, b.get("old_description"), b.get("new_description"), b.get("old_quality"),
                                           client=client, guard_protected=False)
        if got:
            client.table(TABLE).update({"restored_at": _now()}).eq("id", b["id"]).execute()
            out["restored"] += 1
            out["rows"].append({"id": cid, "backup_id": b["id"], "status": "restored"})
        else:
            out["skipped_changed"] += 1
            out["rows"].append({"id": cid, "backup_id": b["id"], "status": "skipped_changed"})
    return out


def purge_expired(client, *, dry_run: bool = True) -> Dict:
    """Delete backups past expires_at."""
    now = _now()
    rows = client.table(TABLE).select("id").lt("expires_at", now).execute().data or []
    if not dry_run and rows:
        client.table(TABLE).delete().lt("expires_at", now).execute()
    return {"dry_run": dry_run, "expired": len(rows), "deleted": 0 if dry_run else len(rows)}
