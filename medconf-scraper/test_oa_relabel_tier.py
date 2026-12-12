"""Wave OA: database.relabel_pricing_tier - short ticket label, CAS on the read label, holding copy first, contract ON only."""
import database
import data_contract


class _Q:
    def __init__(self, log, data):
        self.log, self.data = log, data
    def update(self, row): self.log.append(("update", row)); return self
    def eq(self, k, v): self.log.append(("eq", k, v)); return self
    def execute(self): return type("R", (), {"data": self.data})()


def _setup(monkeypatch, on=True, data=({"id": 1},)):
    log, copies = [], []
    monkeypatch.setattr(database, "_contract_on_for", lambda cid, ctx=None, **k: (on, 116))
    monkeypatch.setattr(database, "_quarantine_stored_tiers",
                        lambda ctx, sid, cid, reason, ids: copies.append((cid, reason, list(ids))) or ([9], list(ids)))
    monkeypatch.setattr(database.supabase, "table", lambda name: _Q(log, list(data)))
    return log, copies


def test_relabel_copies_first_and_cas_on_old_label(monkeypatch):
    log, copies = _setup(monkeypatch)
    ctx = data_contract.ContractContext(source_id=116, writer="tool:oa_apply")
    old = "To attend this course, there is a registration fee of"
    assert database.relabel_pricing_tier(4028, 107590, "Registration fee", expected_label=old, ctx=ctx)
    assert copies == [(4028, "tier_relabelled", [107590])]
    assert ("update", {"tier_label": "Registration fee"}) in log and ("eq", "tier_label", old) in log


def test_relabel_refuses_non_ticket_label_contract_off_and_changed_row(monkeypatch):
    ctx = data_contract.ContractContext(source_id=116, writer="tool:oa_apply")
    _log, copies = _setup(monkeypatch)
    assert not database.relabel_pricing_tier(1, 2, "Hotel accommodation", expected_label="x", ctx=ctx) and copies == []
    _log, copies = _setup(monkeypatch, on=False)
    assert not database.relabel_pricing_tier(1, 2, "Registration fee", expected_label="x", ctx=ctx) and copies == []
    _log, _c = _setup(monkeypatch, data=())
    assert not database.relabel_pricing_tier(1, 2, "Registration fee", expected_label="x", ctx=ctx)   # label changed since read
