"""fire_reminders: Brief B copy, date re-sync of manual reminders, resync RPC, archived cancel, dry-run."""
from datetime import date

import fire_reminders as f

TODAY = date(2026, 12, 4)


class Resp:
    def __init__(self, data=None):
        self.data = data


class Q:
    def __init__(self, db, table):
        self.db, self.table, self.op, self.row, self.eqs = db, table, "select", None, []
        self.in_f, self.rng = None, None
        db.selects.append(table)

    def select(self, *a, **k): self.op = "select"; return self
    def insert(self, row): self.op = "insert"; self.row = row; return self
    def update(self, row): self.op = "update"; self.row = row; return self
    def upsert(self, row, **kw): self.op = "upsert"; self.row = row; self.kw = kw; return self
    def eq(self, k, v): self.eqs.append((k, v)); return self
    def lte(self, *a): return self
    def gte(self, *a): return self
    def in_(self, col, ids): self.in_f = (col, set(ids)); return self
    def order(self, *a): return self
    def limit(self, *a): return self
    def range(self, a, b): self.rng = (a, b); return self

    def execute(self):
        if self.op == "insert":
            self.db.inserts.append(self.row); return Resp([self.row])
        if self.op == "upsert":
            self.db.upserts.append((self.table, self.row, self.kw))
            if self.table == "notification_preferences":
                self.db.data[self.table].append({"id": self.row["id"], "email_reminders": False, "email_token": _TOKEN})
            return Resp([self.row])
        if self.op == "update":
            self.db.updates.append((self.table, self.row, self.eqs)); return Resp([])
        rows = self.db.data.get(self.table, [])
        if self.in_f:
            rows = [r for r in rows if r.get(self.in_f[0]) in self.in_f[1]]
        if self.rng:
            rows = rows[self.rng[0]:self.rng[1] + 1]
        self.db.ranges.append((self.table, self.rng, len(rows)))
        return Resp(list(rows))


class RPC:
    def __init__(self, db, name): self.db, self.name = db, name

    def execute(self):
        self.db.rpcs.append(self.name)
        if self.db.rpc_fail:
            raise RuntimeError("rpc boom")
        return Resp([{"updated": 2, "cancelled": 1}])


class FakeDB:
    def __init__(self, reminders, confs, tiers=(), sessions=(), rpc_fail=False):
        self.data = {"user_reminders": list(reminders), "conferences": list(confs),
                     "pricing_tiers": list(tiers), "course_sessions": list(sessions)}
        self.inserts, self.updates, self.rpcs, self.rpc_fail = [], [], [], rpc_fail
        self.selects, self.ranges, self.upserts = [], [], []

    def table(self, name): return Q(self, name)
    def rpc(self, name, params=None): return RPC(self, name)


def rem(rtype, target, lead=7, source="auto", rid="r1", sched="2026-12-04"):
    return {"id": rid, "user_id": "u1", "conference_id": 1, "reminder_type": rtype,
            "lead_time_days": lead, "target_date": target, "scheduled_for": sched, "source": source}


def conf(**kw):
    c = {"id": 1, "conference_name": "ESMO 2027", "archived": False, "abstract_deadline": None,
         "start_date": "2027-03-01", "city": "Madrid", "event_format": "in_person"}
    c.update(kw)
    return c


def run(db, **kw):
    return f.fire_due_reminders(db, today=TODAY, **kw)


def tier(price, cur="EUR", dl="2026-12-11", eb=True, i=1):
    return {"id": i, "conference_id": 1, "tier_label": "x", "price_gbp": price, "currency": cur,
            "is_early_bird": eb, "early_bird_deadline": dl}


def test_early_bird_copy_cheapest_tier():
    db = FakeDB([rem("registration_deadline", "2026-12-11")], [conf()],
                tiers=[tier(450, i=1), tier(300.5, i=2), tier(100, dl="2026-12-20", i=3), tier(50, eb=False, i=4)])
    run(db)
    n = db.inserts[0]
    assert n["title"] == "Early-bird price for ESMO 2027 ends in 7 days"
    assert n["body"] == "11 Dec 2026 — from 300.50 EUR (early-bird)"
    assert n["type"] == "reminder" and n["conference_id"] == 1 and n["reminder_id"] == "r1"


def test_early_bird_without_price_clause():
    db = FakeDB([rem("registration_deadline", "2026-12-05")], [conf()], tiers=[tier(None)])
    run(db)
    assert db.inserts[0]["title"] == "Early-bird price for ESMO 2027 ends tomorrow"
    assert db.inserts[0]["body"] == "5 Dec 2026"


def test_abstract_copy_and_today_tomorrow():
    out = []
    for tgt in ("2026-12-11", "2026-12-05", "2026-12-04"):
        db = FakeDB([rem("abstract_deadline", tgt)], [conf(abstract_deadline=tgt)])
        run(db)
        out.append((db.inserts[0]["title"], db.inserts[0]["body"]))
    assert out[0] == ("Abstract deadline for ESMO 2027 in 7 days", "11 Dec 2026")
    assert out[1][0] == "Abstract deadline for ESMO 2027 is tomorrow"
    assert out[2][0] == "Abstract deadline for ESMO 2027 is today"


def test_abstract_opens_on_the_day_confirmed_and_moved():
    r = rem("abstract_opens", "2026-12-04", lead=0)
    for is_open, title in ((False, "Abstract submissions for ESMO 2027 are due to open today"),
                           (True, "Abstract submissions for ESMO 2027 are open")):
        db = FakeDB([dict(r)], [conf(abstract_opens="2026-12-04", abstract_open=is_open)])
        run(db)
        assert (db.inserts[0]["title"], db.inserts[0]["body"]) == (title, "4 Dec 2026")
    # the organiser moved the day: a reminder the user turned back on (manual) waits for the new one
    db = FakeDB([rem("abstract_opens", "2026-12-04", lead=0, source="manual")], [conf(abstract_opens="2026-12-20")])
    run(db)
    assert not db.inserts
    assert any(row.get("scheduled_for") == "2026-12-20" for _t, row, _ in db.updates)


def test_start_copy_city_online_unknown():
    r = rem("conference_start", "2026-12-07", lead=3)
    for c, body in ((conf(start_date="2026-12-07"), "Madrid"),
                    (conf(start_date="2026-12-07", event_format="online"), "Online"),
                    (conf(start_date="2026-12-07", city=None), "")):
        db = FakeDB([dict(r)], [c])
        run(db)
        assert db.inserts[0]["title"] == "ESMO 2027 starts in 3 days"
        assert db.inserts[0]["body"] == body


def test_manual_reminder_date_moved_updates_target_and_notes():
    db = FakeDB([rem("abstract_deadline", "2026-12-08", source="manual")], [conf(abstract_deadline="2026-12-11")])
    run(db)
    assert db.inserts[0]["title"] == "Abstract deadline for ESMO 2027 in 7 days"
    assert db.inserts[0]["body"] == "11 Dec 2026 (date changed)"
    assert any(t == "user_reminders" and row.get("target_date") == "2026-12-11" for t, row, _ in db.updates)


def test_manual_unchanged_has_no_suffix_and_auto_is_not_retargeted():
    db = FakeDB([rem("abstract_deadline", "2026-12-08", source="manual")], [conf(abstract_deadline="2026-12-08")])
    run(db)
    assert "changed" not in db.inserts[0]["body"]
    db = FakeDB([rem("abstract_deadline", "2026-12-08", source="auto")], [conf(abstract_deadline="2026-12-15")])
    run(db)
    assert db.inserts[0]["body"] == "8 Dec 2026" and not any("target_date" in r for _, r, _ in db.updates)


def test_resync_called_first_and_failure_tolerated():
    db = FakeDB([rem("abstract_deadline", "2026-12-11")], [conf(abstract_deadline="2026-12-11")], rpc_fail=True)
    s = run(db)
    assert db.rpcs == ["resync_auto_reminders"]
    assert s["fired"] == 1 and s["errors"] == 1  # still fires, but the run is red (finding 4)


def test_archived_cancels():
    db = FakeDB([rem("abstract_deadline", "2026-12-11")], [conf(archived=True)])
    s = run(db)
    assert s["skipped_archived"] == 1 and not db.inserts
    assert db.updates[0][1]["status"] == "cancelled"


def test_dry_run_writes_nothing():
    db = FakeDB([rem("abstract_deadline", "2026-12-11"), rem("conference_start", "2026-12-07", rid="r2"),
                 rem("abstract_deadline", "2026-12-11", rid="r3")], [conf(), ])
    db.data["conferences"][0]["archived"] = False
    s = run(db, dry_run=True)
    assert not db.inserts and not db.updates and not db.rpcs
    assert s["fired"] == 3


# ---- UX-B FB-py findings ----
def sess(d, i=1):
    return {"id": i, "course_id": 1, "start_date": d}


def test_f1_manual_session_pick_not_retargeted_while_session_exists():
    # picked the 19 Dec session; the 12 Dec one is nearer. Old code moved it to 12 Dec and said "date changed".
    db = FakeDB([rem("conference_start", "2026-12-19", lead=7, source="manual", sched="2026-12-12")],
                [conf(start_date="2026-12-12")], sessions=[sess("2026-12-12", 1), sess("2026-12-19", 2)])
    s = run(db)
    assert not db.inserts and s["retargeted"] == 0 and not db.updates


def test_f1_session_gone_retargets_to_nearest_future_or_cancels():
    db = FakeDB([rem("conference_start", "2026-12-01", lead=3, source="manual", sched="2026-11-28")],
                [conf(start_date="2026-12-12")], sessions=[sess("2026-12-04", 1), sess("2026-12-19", 2)])
    s = run(db)
    assert s["retargeted"] == 1 and "starts today" in db.inserts[0]["title"]
    assert "date changed" in db.inserts[0]["body"]
    db = FakeDB([rem("conference_start", "2026-12-01", lead=3, source="manual", sched="2026-11-28")],
                [conf()], sessions=[sess("2026-11-20")])
    s = run(db)
    assert not db.inserts and db.updates[0][1]["status"] == "cancelled"


def test_f2_manual_not_yet_due_moved_later_is_rescheduled_silently():
    # reminder due 11 Dec (target 18, lead 7); event moved to 1 Jan -> must not fire; scheduled_for = 25 Dec
    db = FakeDB([rem("abstract_deadline", "2026-12-18", source="manual", sched="2026-12-11")],
                [conf(abstract_deadline="2027-01-01")])
    s = run(db)
    assert not db.inserts and s["retargeted"] == 1
    upd = [row for t, row, _ in db.updates if t == "user_reminders"][0]
    assert upd["target_date"] == "2027-01-01" and upd["scheduled_for"] == "2026-12-25"


def test_f2_manual_not_yet_due_moved_earlier_fires_today_with_note():
    db = FakeDB([rem("abstract_deadline", "2027-01-20", source="manual", sched="2027-01-13")],
                [conf(abstract_deadline="2026-12-08")])
    s = run(db)
    assert s["fired"] == 1 and db.inserts[0]["body"] == "8 Dec 2026 (date changed)"
    upd = [row for t, row, _ in db.updates if t == "user_reminders"][0]
    assert upd["scheduled_for"] == "2026-12-04"


def test_f2_manual_disappeared_date_stays_scheduled_and_archived_cancels():
    db = FakeDB([rem("abstract_deadline", "2026-12-18", source="manual", sched="2026-12-11")],
                [conf(abstract_deadline=None)])
    s = run(db)
    assert not db.inserts and not db.updates
    db = FakeDB([rem("abstract_deadline", "2026-12-18", source="manual", sched="2026-12-11")], [conf(archived=True)])
    s = run(db)
    assert s["skipped_archived"] == 1


def test_f3_date_changed_body_shows_date_once():
    db = FakeDB([rem("abstract_deadline", "2026-12-08", source="manual")], [conf(abstract_deadline="2026-12-11")])
    run(db)
    assert db.inserts[0]["body"].count("11 Dec 2026") == 1


def test_f4_resync_failure_counts_error_and_stale_auto_not_fired():
    db = FakeDB([rem("abstract_deadline", "2026-12-04", lead=7),
                 rem("registration_deadline", "2026-12-04", rid="r2")],
                [conf(abstract_deadline=None)], rpc_fail=True)  # both dates are gone
    s = run(db)
    assert s["errors"] == 1 and s["fired"] == 0 and not db.inserts
    assert sum(1 for t, row, _ in db.updates if row.get("status") == "cancelled") == 2


def test_f4_resync_failure_retargets_moved_auto_row_instead_of_firing_stale():
    db = FakeDB([rem("abstract_deadline", "2026-12-04")], [conf(abstract_deadline="2027-01-30")], rpc_fail=True)
    s = run(db)
    assert not db.inserts and s["retargeted"] == 1 and s["errors"] == 1


def test_f5_missing_source_column_is_logged(capsys):
    class NoSrc(FakeDB):
        def table(self, name):
            q = Q(self, name)
            orig = q.select
            def sel(cols, *a, **k):
                if name == "user_reminders" and "source" in cols:
                    raise RuntimeError("column user_reminders.source does not exist")
                return orig(cols, *a, **k)
            q.select = sel
            return q
    db = NoSrc([{k: v for k, v in rem("abstract_deadline", "2026-12-11").items() if k != "source"}], [conf()])
    s = run(db)
    out = capsys.readouterr().out
    assert "source" in out and "does not exist" in out and s["fired"] == 1


def test_f6_no_currency_no_price_clause():
    db = FakeDB([rem("registration_deadline", "2026-12-11")], [conf()], tiers=[tier(300, cur=None)])
    run(db)
    assert db.inserts[0]["body"] == "11 Dec 2026"


def test_f7_start_body_falls_back_to_venue_name():
    r = rem("conference_start", "2026-12-07", lead=3)
    db = FakeDB([r], [conf(start_date="2026-12-07", city=None, venue_name="ExCeL Hall 3")])
    run(db)
    assert db.inserts[0]["body"] == "ExCeL Hall 3"


def test_f8_fetch_in_pages_past_1000_rows():
    tiers = [dict(tier(10, i=i), conference_id=1) for i in range(1, 2501)]
    db = FakeDB([rem("registration_deadline", "2026-12-11")], [conf()], tiers=tiers)
    got = f._fetch_in(db, "pricing_tiers", "*", "conference_id", [1])
    assert len(got) == 2500
    assert [n for t, rg, n in db.ranges if t == "pricing_tiers"] == [1000, 1000, 500]


def test_f9_today_is_a_valid_target():
    c = conf(abstract_deadline="2026-12-04", start_date="2026-12-04")
    assert f.current_target(c, [tier(1, dl="2026-12-04")], [], "abstract_deadline", TODAY) == TODAY
    assert f.current_target(c, [tier(1, dl="2026-12-04")], [], "registration_deadline", TODAY) == TODAY
    assert f.current_target(c, [], [], "conference_start", TODAY) == TODAY
    assert f.current_target(c, [], [sess("2026-12-04")], "conference_start", TODAY) == TODAY
    assert f.current_target(conf(start_date="2026-12-03"), [], [], "conference_start", TODAY) is None


def _run_backfill(monkeypatch, capsys, apply):
    import sys as _sys
    from tools import backfill_auto_reminders as b
    saves = [{"user_id": "u1", "conference_id": 1}, {"user_id": "u2", "conference_id": 1}]
    db = FakeDB([{"id": "x", "user_id": "u1", "conference_id": 1, "status": "cancelled", "source": "auto"}],
                [conf(abstract_deadline="2027-02-01", start_date="2027-03-01")], tiers=[])
    db.data["saved_conferences"] = saves
    db.data["notification_preferences"] = []
    calls = []

    class R:
        def __init__(self, p): self.p = p
        def execute(self): calls.append(self.p); return Resp(2)
    db.rpc = lambda name, params=None: R(params)
    monkeypatch.setattr(b, "create_client", lambda *a, **k: db)
    monkeypatch.setattr(b, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setenv("SUPABASE_URL", "x"); monkeypatch.setenv("SUPABASE_KEY", "y")
    monkeypatch.setattr(_sys, "argv", ["backfill"] + (["--apply"] if apply else []))
    b.main()
    return calls, capsys.readouterr().out


def test_f10_backfill_apply_skips_pairs_with_any_reminder_row(monkeypatch, capsys):
    calls, out = _run_backfill(monkeypatch, capsys, apply=True)
    assert calls == [{"p_user": "u2", "p_conference": 1}]  # u1 switched its reminders off: never revived
    assert "skipped" in out and ": 1" in out.split("skipped")[1].splitlines()[0]


def test_f10_backfill_dry_run_reports_same_skip(monkeypatch, capsys):
    calls, out = _run_backfill(monkeypatch, capsys, apply=False)
    assert not calls and "users touched: 1" in out
    assert ": 1" in out.split("skipped")[1].splitlines()[0]


# ---- UX Brief C: reminder emails ------------------------------------------------------------
from types import SimpleNamespace  # noqa: E402

import pytest  # noqa: E402

import email_templates as _et  # noqa: E402

_TOKEN = "aaaaaaaa-0000-0000-0000-000000000001"


def _email_cfg(monkeypatch, tmp_path, mode, testers=None):
    settings = SimpleNamespace(mode=mode, base_url="https://medconf.example")

    def delivery_for(st, uid, tst, opted_in):
        if st.mode == "off":
            return "none"
        if st.mode == "test":
            return "deliver" if uid in tst else ("would_send" if opted_in else "none")
        return "deliver" if opted_in else "none"
    cfg = SimpleNamespace(get_settings=lambda: settings, delivery_for=delivery_for,
                          resolve_testers=lambda sb, st: (dict(testers or {}), 0))
    import sys
    monkeypatch.setitem(sys.modules, "email_config", cfg)
    monkeypatch.setattr(_et, "email_config", cfg)
    monkeypatch.setattr(_et, "PREVIEW_DIR", str(tmp_path / "pv"))


def _email_db(opted_in=True):
    db = FakeDB([rem("abstract_deadline", "2026-12-07")], [conf(abstract_deadline="2026-12-07")])
    db.data["notification_preferences"] = [{"id": "u1", "email_reminders": opted_in, "email_token": _TOKEN}]
    return db


def test_c_reminder_email_enqueued_only_for_deliver(monkeypatch, tmp_path, capsys):
    _email_cfg(monkeypatch, tmp_path, "live")
    db = _email_db(opted_in=True)
    run(db)
    n = db.inserts[0]                                  # in-app notification unchanged
    assert n["type"] == "reminder"
    [(tbl, row, kw)] = db.upserts
    assert tbl == "email_outbox" and kw == {"on_conflict": "user_id,kind,period_key", "ignore_duplicates": True}
    assert row["kind"] == "reminder" and row["period_key"] == "r1" and row["user_id"] == "u1" and row["mode"] == "live"
    assert row["subject"] == n["title"]
    assert n["body"] in row["payload"]["html"] and "https://medconf.example/conferences/1" in row["payload"]["text"]
    assert row["payload"]["unsubscribe_url"] == f"https://medconf.example/api/email/unsubscribe?t={_TOKEN}&k=reminders"
    assert not (tmp_path / "pv" / "reminder-1.html").exists()          # previews are synthetic, not per reminder


def test_c_reminder_email_not_queued_when_not_opted_in_or_off(monkeypatch, tmp_path):
    _email_cfg(monkeypatch, tmp_path, "live")
    db = _email_db(opted_in=False)
    run(db)
    assert db.upserts == [] and len(db.inserts) == 1
    _email_cfg(monkeypatch, tmp_path, "off")
    db = _email_db(opted_in=True)
    run(db)
    assert db.upserts == [] and len(db.inserts) == 1 and db.updates[-1][1]["status"] == "sent"


def test_c_reminder_email_test_mode_tester_delivers_other_would_send(monkeypatch, tmp_path, capsys):
    _email_cfg(monkeypatch, tmp_path, "test", testers={"u1": "t@example.com"})
    db = _email_db(opted_in=False)                     # tester need not be opted in
    run(db)
    assert len(db.upserts) == 1 and db.upserts[0][1]["subject"].startswith("[TEST] ")
    _email_cfg(monkeypatch, tmp_path, "test", testers={})
    db = _email_db(opted_in=True)
    run(db)
    out = capsys.readouterr().out
    assert db.upserts == [] and "would send: reminder for user u1\u2026" in out and "@" not in out.split("would send")[-1]
    assert "[TEST]" not in out.split("would send")[-1] and "ESMO" not in out.split("would send")[-1]


def test_c_reminder_email_failure_does_not_undo_in_app(monkeypatch, tmp_path):
    _email_cfg(monkeypatch, tmp_path, "live")
    db = _email_db()
    orig = Q.execute

    def boom(self):
        if self.op == "upsert":
            raise RuntimeError("db down")
        return orig(self)
    monkeypatch.setattr(Q, "execute", boom)
    out = run(db)
    assert len(db.inserts) == 1 and db.updates[-1][1]["status"] == "sent" and out["errors"] == 1


def test_c_dry_run_queues_no_email(monkeypatch, tmp_path):
    _email_cfg(monkeypatch, tmp_path, "live")
    db = _email_db()
    run(db, dry_run=True)
    assert db.upserts == [] and db.inserts == []


def test_c_reminder_tester_without_prefs_row_gets_minimal_row(monkeypatch, tmp_path):
    _email_cfg(monkeypatch, tmp_path, "test", testers={"u1": "t@example.com"})
    db = _email_db()
    db.data["notification_preferences"] = []
    run(db)
    assert db.upserts[0][0] == "notification_preferences" and db.upserts[0][1] == {"id": "u1"}
    assert db.upserts[1][0] == "email_outbox"
    _email_cfg(monkeypatch, tmp_path, "test", testers={"u1": "t@example.com"})
    db = _email_db()
    db.data["notification_preferences"] = []
    run(db, dry_run=True)
    assert db.upserts == []


def test_c_previews_are_synthetic_one_per_kind_from_a_public_event(monkeypatch, tmp_path):
    _email_cfg(monkeypatch, tmp_path, "test", testers={"u1": "t@example.com"})
    db = _email_db(opted_in=True)
    db.data["conferences"][0]["conference_name"] = "Public Congress 2027"
    run(db)
    pv = tmp_path / "pv"
    assert sorted(p.name for p in pv.iterdir()) == [
        "reminder-abstract-opens.html", "reminder-abstract.html", "reminder-early-bird.html", "reminder-start.html"]
    for p in pv.iterdir():
        text = p.read_text()
        assert "Public Congress 2027" in text and _TOKEN not in text and not _et._EMAIL_RE.search(text)
    assert "Abstract deadline" in (pv / "reminder-abstract.html").read_text()
    assert "due to open today" in (pv / "reminder-abstract-opens.html").read_text()
    assert "Early-bird price" in (pv / "reminder-early-bird.html").read_text()
    assert "starts" in (pv / "reminder-start.html").read_text()


def test_c_previews_off_mode_writes_nothing_and_fall_back_to_sample_event(monkeypatch, tmp_path):
    _email_cfg(monkeypatch, tmp_path, "off")
    run(_email_db())
    assert not (tmp_path / "pv").exists()
    _email_cfg(monkeypatch, tmp_path, "live")
    db = _email_db()
    db.data["conferences"] = [conf(abstract_deadline="2026-12-07")]
    orig = Q.execute

    def no_lookup(self):                       # the preview event lookup (a select with no id filter) fails
        if self.table == "conferences" and not self.in_f:
            raise RuntimeError("db down")
        return orig(self)
    monkeypatch.setattr(Q, "execute", no_lookup)
    f.write_synthetic_previews(db, TODAY)
    assert "Sample Congress 2027" in (tmp_path / "pv" / "reminder-start.html").read_text()


def test_c_email_setup_failure_disables_email_but_in_app_still_fires(monkeypatch, tmp_path, capsys):
    _email_cfg(monkeypatch, tmp_path, "test", testers={"u1": "t@example.com"})
    import sys

    def boom(sb, st):
        raise RuntimeError("auth admin down for secret@example.com")
    monkeypatch.setattr(sys.modules["email_config"], "resolve_testers", boom)
    db = _email_db()
    out = run(db)
    printed = capsys.readouterr().out
    assert len(db.inserts) == 1 and db.updates[-1][1]["status"] == "sent" and out["errors"] == 0
    assert db.upserts == [] and "email: disabled for this run (RuntimeError)" in printed
    assert "secret@example.com" not in printed and "auth admin down" not in printed


def test_c_prefs_fetch_failure_also_disables_email(monkeypatch, tmp_path, capsys):
    _email_cfg(monkeypatch, tmp_path, "live")
    db = _email_db()
    orig = Q.execute

    def boom(self):
        if self.table == "notification_preferences":
            raise RuntimeError("prefs down")
        return orig(self)
    monkeypatch.setattr(Q, "execute", boom)
    out = run(db)
    assert len(db.inserts) == 1 and out["errors"] == 0 and db.upserts == []
    assert "email: disabled for this run (RuntimeError)" in capsys.readouterr().out


def test_c_fire_log_has_no_titles_or_full_user_ids(monkeypatch, tmp_path, capsys):
    uid = "5f3c9a1e-7777-4b1a-9d0e-123456789abc"
    _email_cfg(monkeypatch, tmp_path, "test", testers={})
    db = _email_db()
    db.data["user_reminders"][0]["user_id"] = uid
    db.data["notification_preferences"] = [{"id": uid, "email_reminders": True, "email_token": _TOKEN}]
    run(db, dry_run=True)
    out = capsys.readouterr().out
    assert "ESMO" not in out and "7777-4b1a" not in out and "[TEST]" not in out


# ---- D4-FEED: a may-be-cancelled event's reminders carry the notice (in-app + email); unflagged unchanged ----
_NOTICE = "this event may have been cancelled, check the organiser's site"


def test_d4_flagged_event_reminder_carries_notice_in_app():
    db = FakeDB([rem("abstract_deadline", "2026-12-11")], [conf(abstract_deadline="2026-12-11", cancel_notice="Cancelled due to X")])
    run(db)
    n = db.inserts[0]
    assert n["title"] == "Abstract deadline for ESMO 2027 in 7 days"
    assert n["body"] == f"11 Dec 2026 — {_NOTICE}"


def test_d4_flagged_event_with_empty_body_and_unflagged_unchanged():
    r = rem("conference_start", "2026-12-07", lead=3)
    db = FakeDB([dict(r)], [conf(start_date="2026-12-07", city=None, cancel_notice="x")])
    run(db)
    assert db.inserts[0]["body"] == _NOTICE.capitalize()
    for c in (conf(start_date="2026-12-07"), conf(start_date="2026-12-07", cancel_notice=None)):
        db = FakeDB([dict(r)], [c])
        run(db)
        assert db.inserts[0]["body"] == "Madrid"


def test_d4_flagged_event_email_carries_notice(monkeypatch, tmp_path):
    _email_cfg(monkeypatch, tmp_path, "live")
    db = _email_db(opted_in=True)
    db.data["conferences"][0]["cancel_notice"] = "Cancelled due to X"
    run(db)
    [(_, row, _kw)] = db.upserts
    assert _NOTICE in row["payload"]["text"]
    assert "may have been cancelled" in row["payload"]["html"]
    assert row["subject"] == db.inserts[0]["title"]


def test_d4_unflagged_event_email_has_no_notice(monkeypatch, tmp_path):
    _email_cfg(monkeypatch, tmp_path, "live")
    db = _email_db(opted_in=True)
    run(db)
    [(_, row, _kw)] = db.upserts
    assert "cancelled" not in row["payload"]["text"] and "cancelled" not in row["payload"]["html"]
