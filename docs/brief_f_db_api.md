# Wave 2 fixed database.py API (T4a implements exactly; T4b/T4c call exactly; all new kwargs optional so old callers keep working)
All gating via data_contract.contract_on(source_id). When the contract is ON for the row's source and ctx is None -> raise database.ContractRequired (fail closed). When OFF -> today's behaviour byte-for-byte (ctx ignored).

- class ContractRequired(RuntimeError)
- set_run_id(run_id: str) / current_run_id() -> str   # quarantine run id; default f"{writer}-{YYYYMMDD}" when unset
- insert_conference(data: dict, ctx=None) -> Optional[int]          # None when the contract rejects the row (logged + counted)
- update_conference(conference_id: int, data: dict, ctx=None, existing: Optional[dict]=None) -> None
      # contract ON: reads the existing row when not given, runs check_conference(patch, existing, ctx),
      # quarantines every rejected/replaced value (old_value), writes verdict.row + field_evidence merge, recomputed classification
- insert_pricing_tiers(conference_id: int, tiers: list, ctx=None, conf: Optional[dict]=None) -> None
      # contract ON: check_tiers; stored tiers that will be replaced are quarantined (table pricing_tiers, old_value = tier json) before delete; kept tiers carry evidence_text
- insert_course_sessions(course_id: int, sessions: list, ctx=None, conf: Optional[dict]=None) -> list
- delete_pricing_tiers(conference_id, ctx=None, reason: str = "replaced") / delete_course_sessions(course_id, ctx=None, reason="replaced")   # quarantine first when contract ON
- mark_detail_read(conference_id: int, outcome: str, detail_hash: Optional[str]=None, seen: bool=True) -> None
      # outcome in ok|failed|blocked|error_page; always sets last_detail_attempt_at=now, last_detail_outcome;
      # ok -> last_detail_at=now (+ last_seen_at=now when seen) (+ detail_hash when given). Bookkeeping only: no contract.
- unarchive_conference(conference_id: int, reason: str, ctx) -> bool   # logs + quarantines old archived=True
- source_facts(source_id: int) -> dict   # {'abstract_deadline_counts': {iso: n_live_events}}; cached per run
- flagged_fields(conference_id: int, days: int = 30) -> set[str]   # fields the contract refused for this row (data_quarantine, not restored)
- remediator_patch(conference_id: int, field: str, value, expected, ctx, evidence_cols: Optional[dict]=None, existing: Optional[dict]=None, method: str="remediator") -> bool
      # compare-and-swap exactly as remediator/runner._patch_row does today (expected None => IS NULL), plus contract (writer='remediator', ctx.flagged), location.normalise companions, field_evidence {method}. Returns True only if it landed.
- remediator_insert_tiers(conference_id: int, tiers: list, ctx, conf: dict) -> int    # RPC remediator_insert_tiers_if_empty after check_tiers
- remediator_replace_tiers(conference_id: int, tiers: list, ctx, conf: dict) -> int   # RPC remediator_replace_tiers_if_zero_or_generic after check_tiers (+ quarantine of the replaced tiers)
- replace_rpc_available() -> bool
- publish_description(conference_id: int, new_description, expected_old, quality: str, extra: Optional[dict]=None) -> bool   # the description writer's CAS update (moved from description_backup.py); only callable by description_backup
- stamp_remediation_attempt(conference_id: int) -> None   # fix wave 1: the remediator's row-rotation bookkeeping; sets `remediation_attempted_at` = now (UTC), unconditionally: no contract, no ctx, no compare-and-swap, no quarantine (a timestamp about the remediator's visit, never a value about the event). remediator/runner.py uses it instead of `remediator_patch(..., "remediation_attempted_at", ...)`.

## Fix wave 1 additions (no change to the signatures above)
- insert_conference / update_conference: `organiser_name` (new plain column) is written only when it is a non-empty string and the column exists (probed once per process, like `country`); a NULL / empty / not-yet-storable value is dropped from the write, contract on or off, so a read that names no organiser never changes a row.
- data_quarantine.row_id is TEXT: conference / tier ids are stored as their decimal string, a course_sessions row by its UUID (`quarantine.make_row` stringifies). `quarantine.expired(client)` / `quarantine.delete_ids(client, ids)` are the retention purge (`tools/purge_quarantine.py`, dry run by default): copies past `expires_at`, and copies restored more than 30 days ago.
- data_contract.remediator_value_unset(field, row): for writer='remediator' a stored `abstract_open = False` with no abstract_deadline and no abstract_deadline_note counts as unset (CONTRACT_VERSION 2026-12-08.2).
