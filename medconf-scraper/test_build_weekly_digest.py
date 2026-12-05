"""build_weekly_digest: C1 off, C2/C3 delivery split, C5 idempotency, C7 empty skip, C12 selection."""
from datetime import date
from types import SimpleNamespace

import pytest

import build_weekly_digest as b
import email_templates as et

TODAY = date(2026, 12, 7)  # Monday, ISO week 2026-W50
TOK = {"u1": "aaaaaaaa-0000-0000-0000-000000000001", "u2": "aaaaaaaa-0000-0000-0000-000000000002",
       "u3": "aaaaaaaa-0000-0000-0000-000000000003"}


class Resp:
    def __init__(self, data=None): self.data = data


class Q:
    def __init__(self, db, table):
        self.db, self.table, self.op, self.row, self.kw = db, table, "select", None, {}
        self.f, self.rng = [], None

    def select(self, *a, **k): return self
    def upsert(self, row, **kw): self.op, self.row, self.kw = "upsert", row, kw; return self
    def eq(self, k, v): self.f.append((k, lambda x: x == v)); return self
    def gte(self, k, v): self.f.append((k, lambda x: x is not None and str(x) >= str(v))); return self
    def lte(self, k, v): self.f.append((k, lambda x: x is not None and str(x) <= str(v))); return self
    def in_(self, k, vs): self.f.append((k, lambda x: x in set(vs))); return self
    def order(self, *a): return self
    def range(self, a, z): self.rng = (a, z); return self

    def execute(self):
        if self.op == "upsert":
            self.db.upserts.append((self.table, self.row, self.kw))
            if self.table == "notification_preferences":  # DB defaults: switches off, token generated
                self.db.data[self.table].append({"id": self.row["id"], "email_digest": False, "email_reminders": False,
                                                 "email_token": "bbbbbbbb-0000-0000-0000-000000000009"})
            return Resp([self.row])
        rows = [r for r in self.db.data.get(self.table, []) if all(fn(r.get(k)) for k, fn in self.f)]
        if self.rng:
            rows = rows[self.rng[0]:self.rng[1] + 1]
        self.db.reads.append((self.table, self.rng, len(rows)))
        return Resp([dict(r) for r in rows])


class FakeDB:
    def __init__(self, **tables):
        self.data = {k: list(v) for k, v in tables.items()}
        self.upserts, self.reads, self.auth = [], [], SimpleNamespace(admin=SimpleNamespace(
            list_users=lambda page=1, per_page=1000: [{"id": "u2", "email": "Two@Example.com"}] if page == 1 else []))

    def table(self, name): return Q(self, name)


def conf(i, name="Event", spec="Oncology", created="2026-12-05T10:00:00+00:00", **kw):
    c = {"id": i, "conference_name": name, "specialty": spec, "event_type": "conference", "start_date": "2027-06-01",
         "city": "London", "is_non_clinical": False, "is_on_demand": False, "created_at": created,
         "abstract_deadline": None, "archived": False}
    c.update(kw)
    return c


def make_settings(mode="live"):
    return SimpleNamespace(mode=mode, base_url="https://medconf.example", sender="s", daily_cap=100, test_recipients=["x"])


def make_cfg(mode="live", testers=None, unmatched=0):
    def delivery_for(settings, uid, tst, opted_in):
        if settings.mode == "off":
            return "none"
        if settings.mode == "test":
            return "deliver" if uid in tst else ("would_send" if opted_in else "none")
        return "deliver" if opted_in else "none"
    return SimpleNamespace(get_settings=lambda: make_settings(mode), assert_mode_safe=lambda s: None,
                           resolve_testers=lambda sb, s: (dict(testers or {}), unmatched), delivery_for=delivery_for)


@pytest.fixture
def wire(monkeypatch, tmp_path):
    def go(mode="live", testers=None, unmatched=0):
        cfg = make_cfg(mode, testers, unmatched)
        monkeypatch.setattr(b, "email_config", cfg)
        monkeypatch.setattr(et, "email_config", cfg)
        return cfg, make_settings(mode)
    monkeypatch.setattr(et, "PREVIEW_DIR", str(tmp_path / "previews"))
    return go


def basic_db(**extra):
    t = dict(
        notification_preferences=[{"id": "u1", "email_digest": True, "email_token": TOK["u1"]}],
        user_profiles=[{"id": "u1", "specialty": "oncology"}],
        conferences=[conf(1, "Fresh Onc"), conf(2, "Old Onc", created="2026-11-20T10:00:00+00:00"),
                     conf(3, "Fresh Cardio", spec="Cardiology")],
        saved_conferences=[], pricing_tiers=[], course_sessions=[], email_outbox=[])
    t.update(extra)
    return FakeDB(**t)


def run(db, settings, **kw):
    return b.build_digests(db, settings, today=TODAY, **kw)


def test_c1_off_exits_clean(monkeypatch, capsys):
    monkeypatch.setattr(b, "email_config", make_cfg("off"))
    monkeypatch.setattr(b, "_supabase", lambda: pytest.fail("must not connect when off"))
    assert b.main([]) == 0
    assert "EMAIL_MODE=off — nothing built" in capsys.readouterr().out


def test_c5_second_run_queues_once(wire):
    _, s = wire("live")
    db = basic_db()
    r1 = run(db, s)
    assert r1["queued"] == 1 and len(db.upserts) == 1
    tbl, row, kw = db.upserts[0]
    assert tbl == "email_outbox" and kw == {"on_conflict": "user_id,kind,period_key", "ignore_duplicates": True}
    assert row["kind"] == "digest" and row["period_key"] == "2026-W50" and row["status"] == "queued" and row["mode"] == "live"
    assert set(row["payload"]) == {"html", "text", "unsubscribe_url"}
    assert row["payload"]["unsubscribe_url"] == f"https://medconf.example/api/email/unsubscribe?t={TOK['u1']}&k=digest"
    # the stored row now exists: the next run queues nothing new
    db.data["email_outbox"] = [{"id": 1, "user_id": "u1", "kind": "digest", "period_key": "2026-W50"}]
    r2 = run(db, s)
    assert r2["queued"] == 0 and r2["already_queued"] == 1 and len(db.upserts) == 1


def test_c7_empty_digest_skipped(wire, capsys):
    _, s = wire("live")
    db = basic_db(conferences=[conf(2, "Old Onc", created="2026-11-20T10:00:00+00:00")])
    r = run(db, s)
    assert r["skipped_empty"] == 1 and not db.upserts
    assert "empty digest skipped (user u1\u2026)" in capsys.readouterr().out


def test_c12_specialty_expansion_and_new_window(wire):
    _, s = wire("live")
    confs = [conf(1, "Fresh Onc", spec="Oncology"), conf(2, "Fresh Clin Onc", spec="Clinical Oncology"),
             conf(3, "Fresh Cardio", spec="Cardiology"), conf(4, "Stale Onc", created="2026-11-29T23:59:59+00:00"),
             conf(5, "Archived Onc", archived=True)]
    db = basic_db(conferences=confs)
    week = b.load_week(db, TODAY)
    sel = b.select_for_user(week, b.Matcher("oncology"), set())
    names = {e["name"] for e in sel["new_events"]}
    assert "Fresh Onc" in names and "Fresh Cardio" not in names and "Stale Onc" not in names and "Archived Onc" not in names
    assert sel["new_total"] == len(names)
    assert b.Matcher("oncology").raw >= {"Oncology"}  # expansion comes from the taxonomy, not the literal slug


def test_c12_non_clinical_excluded_with_leadership_exception(wire):
    _, s = wire("live")
    db = basic_db(conferences=[conf(1, "Gala", spec="Medical Leadership", is_non_clinical=True),
                               conf(2, "Clinical Lead", spec="Medical Leadership", is_non_clinical=False),
                               conf(3, "NC Onc", spec="Oncology", is_non_clinical=True)])
    week = b.load_week(db, TODAY)
    onc = b.select_for_user(week, b.Matcher("oncology"), set())
    assert [e["name"] for e in onc["new_events"]] == []                      # NC Onc is excluded
    lead = b.select_for_user(week, b.Matcher("leadership-management"), set())
    assert {e["name"] for e in lead["new_events"]} == {"Gala", "Clinical Lead"}  # exception: sees non-clinical
    # a saved non-clinical event is still the user's own choice
    sav = b.select_for_user(b.load_week(basic_db(conferences=[conf(3, "NC Onc", is_non_clinical=True, abstract_deadline="2026-12-10")]), TODAY),
                            b.Matcher("oncology"), {3})
    assert [d["id"] for d in sav["deadlines"]] == [3]


def test_c12_deadline_and_start_windows(wire):
    old = "2026-01-01T00:00:00+00:00"
    confs = [
        conf(1, "Saved abstract in", created=old, spec="Cardiology", abstract_deadline="2026-12-21"),   # day 14: in
        conf(2, "Saved abstract out", created=old, spec="Cardiology", abstract_deadline="2026-12-22"),  # day 15: out
        conf(3, "Saved abstract past", created=old, spec="Cardiology", abstract_deadline="2026-12-06"),
        conf(4, "Spec abstract", created=old, spec="Oncology", abstract_deadline="2026-12-10"),
        conf(5, "Unsaved other", created=old, spec="Cardiology", abstract_deadline="2026-12-10"),
        conf(6, "Saved EB", created=old, spec="Cardiology"),
        conf(7, "Saved starts in", created=old, spec="Cardiology", start_date="2027-01-06"),            # day 30: in
        conf(8, "Saved starts out", created=old, spec="Cardiology", start_date="2027-01-07"),           # day 31: out
        conf(9, "Unsaved starts", created=old, spec="Cardiology", start_date="2026-12-20"),
        conf(10, "On demand", created=old, spec="Cardiology", start_date="2026-12-20", is_on_demand=True),
        conf(11, "Course", created=old, spec="Cardiology", start_date=None),
    ]
    tiers = [{"id": 1, "conference_id": 6, "is_early_bird": True, "early_bird_deadline": "2026-12-15"},
             {"id": 2, "conference_id": 6, "is_early_bird": True, "early_bird_deadline": "2026-12-12"},
             {"id": 3, "conference_id": 6, "is_early_bird": False, "early_bird_deadline": "2026-12-09"},
             {"id": 4, "conference_id": 2, "is_early_bird": True, "early_bird_deadline": "2027-02-01"}]
    sessions = [{"id": 1, "course_id": 11, "start_date": "2026-12-30"}, {"id": 2, "course_id": 11, "start_date": "2026-12-20"}]
    db = basic_db(conferences=confs, pricing_tiers=tiers, course_sessions=sessions)
    sel = b.select_for_user(b.load_week(db, TODAY), b.Matcher("oncology"), {1, 2, 3, 6, 7, 8, 10, 11})
    dl = {(d["id"], d["kind"], d["date"].isoformat()) for d in sel["deadlines"]}
    assert dl == {(1, "abstract", "2026-12-21"), (4, "abstract", "2026-12-10"), (6, "early_bird", "2026-12-12")}
    assert [(e["id"], e["date"].isoformat()) for e in sel["starting"]] == [(11, "2026-12-20"), (7, "2027-01-06")]
    assert [d["date"] for d in sel["deadlines"]] == sorted(d["date"] for d in sel["deadlines"])


def test_c2_c3_tester_delivers_nontester_would_send_no_address(wire, capsys):
    _, s = wire("test", testers={"u2": "Two@Example.com"}, unmatched=1)
    db = basic_db(
        notification_preferences=[{"id": "u1", "email_digest": True, "email_token": TOK["u1"]},
                                  {"id": "u2", "email_digest": False, "email_token": TOK["u2"]}],
        user_profiles=[{"id": "u1", "specialty": "oncology"}, {"id": "u2", "specialty": "oncology"}])
    r = run(db, s)
    out = capsys.readouterr().out
    assert r["queued"] == 1 and r["would_send"] == 1 and r["testers_without_account"] == 1
    assert [u[1]["user_id"] for u in db.upserts] == ["u2"]                     # only the tester is queued
    assert db.upserts[0][1]["subject"].startswith("[TEST] ") and db.upserts[0][1]["mode"] == "test"
    assert et.TEST_BANNER in db.upserts[0][1]["payload"]["html"]
    assert "would send: digest for user u1\u2026" in out
    assert "Your MedConf digest" not in out and "Fresh Onc" not in out        # no subject, no event title
    assert "@" not in out and "example.com" not in out.lower()


def test_dry_run_writes_nothing_but_previews(wire, tmp_path):
    _, s = wire("live")
    db = basic_db()
    r = run(db, s, dry_run=True)
    assert r["queued"] == 1 and not db.upserts
    pv = tmp_path / "previews" / "digest-1.html"
    assert pv.exists() and not et._EMAIL_RE.search(pv.read_text()) and TOK["u1"] not in pv.read_text()


def test_preview_is_synthetic_never_a_real_users_row(wire, tmp_path, monkeypatch):
    _, s = wire("live")
    seen = []
    real = et.render_digest
    monkeypatch.setattr(et, "render_digest", lambda ctx: (seen.append(ctx), real(ctx))[1])
    ids = [f"u{i}" for i in range(8)]
    db = basic_db(
        notification_preferences=[{"id": u, "email_digest": True, "email_token": f"{i + 1:08d}-0000-0000-0000-000000000000"} for i, u in enumerate(ids)],
        user_profiles=[{"id": u, "specialty": "cardiology"} for u in ids],
        saved_conferences=[{"id": 1, "user_id": "u0", "conference_id": 3}])
    run(db, s, dry_run=True)
    assert sorted(p.name for p in (tmp_path / "previews").iterdir()) == ["digest-1.html"]   # one preview, not one per user
    preview_ctx = [c for c in seen if c["token"] == b.PLACEHOLDER_TOKEN]
    assert len(preview_ctx) == 1 and preview_ctx[0]["specialty_label"] == "Oncology"        # not the users' Cardiology
    assert not any(c["token"] in {f"{i + 1:08d}-0000-0000-0000-000000000000" for i in range(8)} for c in preview_ctx)
    html = (tmp_path / "previews" / "digest-1.html").read_text()
    assert "Fresh Onc" in html and "Fresh Cardio" not in html.split("New in Oncology")[0] and "u0" not in html


def test_preview_written_even_with_no_candidates_and_in_a_real_run(wire, tmp_path):
    _, s = wire("live")
    db = basic_db(notification_preferences=[])
    run(db, s)
    assert (tmp_path / "previews" / "digest-1.html").exists() and not db.upserts


def test_log_lines_hold_short_ids_only(wire, capsys):
    _, s = wire("live")
    uid = "5f3c9a1e-7777-4b1a-9d0e-123456789abc"
    db = basic_db(notification_preferences=[{"id": uid, "email_digest": True, "email_token": TOK["u1"]}],
                  user_profiles=[{"id": uid, "specialty": "oncology"}])
    run(db, s)
    run(db, s, dry_run=True)
    out = capsys.readouterr().out
    assert "5f3c9a1e\u2026" in out and "7777-4b1a" not in out
    assert "Fresh Onc" not in out and "Your MedConf digest" not in out


UID2 = "22222222-2222-4222-8222-222222222222"


def test_only_user_id_restricts_and_rejects_non_uuid(wire, capsys):
    _, s = wire("live")
    db = basic_db(
        notification_preferences=[{"id": "u1", "email_digest": True, "email_token": TOK["u1"]},
                                  {"id": UID2, "email_digest": True, "email_token": TOK["u2"]}],
        user_profiles=[{"id": "u1", "specialty": "oncology"}, {"id": UID2, "specialty": "oncology"}])
    r = run(db, s, only_user_id=UID2.upper())
    assert [u[1]["user_id"] for u in db.upserts] == [UID2] and r["candidates"] == 1
    assert UID2 not in capsys.readouterr().out
    for bad in ("two@example.com", "not-a-uuid", "u2", ""):
        with pytest.raises(ValueError):
            b.parse_user_id(bad)
    with pytest.raises(SystemExit) as e:
        b._parse_args(["--only-user-id", "two@example.com"])
    assert e.value.code == 2
    assert "example.com" not in capsys.readouterr().err
    assert b._parse_args(["--only-user-id", UID2.upper()]).only_user_id == UID2


def test_old_address_flag_is_rejected():
    with pytest.raises(SystemExit):
        b._parse_args(["--only-user-email", "x@example.com"])


def test_reads_page_past_1000_rows(wire):
    _, s = wire("live")
    confs = [conf(i, f"E{i}") for i in range(1, 2502)]
    db = basic_db(conferences=confs)
    week = b.load_week(db, TODAY)
    assert len(week["new"]) == 2501
    assert [n for t, rg, n in db.reads if t == "conferences" and rg and rg[0] == 0][:1] == [1000]


def test_iso_week_key_year_edges():
    assert b.iso_week_key(date(2026, 12, 7)) == "2026-W50"
    assert b.iso_week_key(date(2027, 1, 1)) == "2026-W53"   # ISO year, not calendar year
    assert b.iso_week_key(date(2024, 12, 30)) == "2025-W01"


def _tester_no_row_db():
    return basic_db(notification_preferences=[], user_profiles=[{"id": "u2", "specialty": "oncology"}])


def test_tester_without_prefs_row_gets_minimal_row_then_queued(wire):
    _, s = wire("test", testers={"u2": "x"})
    db = _tester_no_row_db()
    r = run(db, s)
    pref = [u for u in db.upserts if u[0] == "notification_preferences"]
    assert len(pref) == 1 and pref[0][1] == {"id": "u2"}
    out = [u for u in db.upserts if u[0] == "email_outbox"]
    assert r["queued"] == 1 and out[0][1]["user_id"] == "u2" and "bbbbbbbb-0000-0000-0000-000000000009" in out[0][1]["payload"]["unsubscribe_url"]


def test_tester_without_prefs_row_dry_run_writes_nothing(wire, capsys):
    _, s = wire("test", testers={"u2": "x"})
    db = _tester_no_row_db()
    r = run(db, s, dry_run=True)
    assert db.upserts == [] and r["queued"] == 1 and "placeholder token" in capsys.readouterr().out


def test_non_tester_without_prefs_row_gets_no_row(wire):
    _, s = wire("test", testers={})
    db = basic_db(notification_preferences=[])
    run(db, s, only_user_id=UID2)
    assert db.upserts == []


def _many_week(n_dl=26, dup=True):
    old = "2026-01-01T00:00:00+00:00"
    confs = [conf(i, f"Onc deadline {i:02d}", created=old, abstract_deadline=f"2026-12-{8 + i % 12:02d}") for i in range(1, n_dl + 1)]
    if dup:  # same title, later date, different id: must collapse into the soonest one
        confs.append(conf(900, "Onc deadline 01", created=old, abstract_deadline="2026-12-20"))
    return b.load_week(basic_db(conferences=confs), TODAY)


def test_deadlines_capped_sorted_deduped_with_full_totals():
    sel = b.select_for_user(_many_week(), b.Matcher("oncology"), set())
    assert sel["deadlines_total"] == 26 and len(sel["deadlines"]) == 10
    dates = [d["date"] for d in sel["deadlines"]]
    assert dates == sorted(dates)
    assert [d["id"] for d in sel["deadlines"] if d["name"] == "Onc deadline 01"] == [1]   # duplicate title collapsed


def test_deadline_ties_saved_first_then_title():
    old = "2026-01-01T00:00:00+00:00"
    confs = [conf(1, "Zeta", created=old, abstract_deadline="2026-12-10"), conf(2, "Alpha", created=old, abstract_deadline="2026-12-10"),
             conf(3, "Mid", created=old, spec="Cardiology", abstract_deadline="2026-12-10")]
    sel = b.select_for_user(b.load_week(basic_db(conferences=confs), TODAY), b.Matcher("oncology"), {3})
    assert [d["name"] for d in sel["deadlines"]] == ["Mid", "Alpha", "Zeta"]


def test_same_event_abstract_and_early_bird_both_kept():
    c = [conf(1, "One", created="2026-01-01T00:00:00+00:00", abstract_deadline="2026-12-10")]
    t = [{"id": 1, "conference_id": 1, "is_early_bird": True, "early_bird_deadline": "2026-12-12"}]
    sel = b.select_for_user(b.load_week(basic_db(conferences=c, pricing_tiers=t), TODAY), b.Matcher("oncology"), set())
    assert [d["kind"] for d in sel["deadlines"]] == ["abstract", "early_bird"]


def test_starting_capped_and_deduped():
    old = "2026-01-01T00:00:00+00:00"
    confs = [conf(i, f"Start {i:02d}", created=old, start_date=f"2026-12-{10 + i % 15:02d}") for i in range(1, 16)]
    confs.append(conf(99, "Start 01", created=old, start_date="2026-12-30"))
    sel = b.select_for_user(b.load_week(basic_db(conferences=confs), TODAY), b.Matcher("oncology"), set(range(1, 16)) | {99})
    assert sel["starting_total"] == 15 and len(sel["starting"]) == 10


def test_digest_email_has_more_links_and_full_subject_counts(wire):
    _, s = wire("live")
    db = basic_db(conferences=[conf(i, f"Onc {i:02d}", created="2026-01-01T00:00:00+00:00", abstract_deadline=f"2026-12-{8 + i % 12:02d}") for i in range(1, 23)])
    run(db, s)
    row = db.upserts[0][1]
    assert row["subject"] == "Your MedConf digest: 22 deadlines"
    assert "and 12 more deadlines" in row["payload"]["html"]
    assert "and 12 more deadlines: https://medconf.example/conferences?sort=deadline" in row["payload"]["text"]
