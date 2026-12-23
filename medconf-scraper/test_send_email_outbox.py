import json
from datetime import datetime, timezone

import httpx
import pytest

import email_config as ec
import send_email_outbox as so

NOW = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)
TEST = ec.EmailSettings(mode="test", sender="MedConf test <t@mediguide.co.uk>", daily_cap=100,
                        test_recipients=("tester@example.com",), base_url="https://x")
LIVE = ec.EmailSettings(mode="live", sender="MedConf <u@mail.medconf.example>", daily_cap=100, base_url="https://x")


class Res:
    def __init__(self, data=None, count=None):
        self.data, self.count = data, count


class Q:
    def __init__(self, db, name):
        self.db, self.name = db, name
        self.f, self.op, self.patch, self._order, self._limit, self._cols = [], "select", None, None, None, None

    def select(self, cols="*", count=None):
        self._cols = cols; return self
    def update(self, patch): self.op, self.patch = "update", patch; return self
    def eq(self, c, v): self.f.append(lambda r: r.get(c) == v); return self
    def gte(self, c, v): self.f.append(lambda r: (r.get(c) or "") >= v); return self
    def order(self, c, **k): self._order = c; return self
    def limit(self, n): self._limit = n; return self

    def execute(self):
        rows = [r for r in self.db.tables[self.name] if all(f(r) for f in self.f)]
        if self.op == "update":
            for r in rows:
                r.update(self.patch)
            return Res([])
        if self._order:
            rows = sorted(rows, key=lambda r: r[self._order])
        n = len(rows)
        if self._limit is not None:
            rows = rows[: self._limit]
        return Res([dict(r) for r in rows], n)


class FakeAdmin:
    def __init__(self, users): self.users = users
    def list_users(self, page=None, per_page=None):
        return self.users[(page - 1) * per_page: page * per_page] if page else self.users
    def get_user_by_id(self, uid):
        for u in self.users:
            if u.id == uid:
                return type("R", (), {"user": u})()
        raise KeyError(uid)


class FakeSb:
    def __init__(self, outbox, users, prefs=None):
        self.tables = {"email_outbox": outbox, "notification_preferences": prefs if prefs is not None else []}
        self.auth = type("A", (), {})()
        self.auth.admin = FakeAdmin(users)
    def table(self, name): return Q(self, name)


class U:
    def __init__(self, id, email): self.id, self.email = id, email


def row(i, kind="digest", user="u1", mode="test", status="queued", attempts=0, created=None, sent_at=None):
    return {"id": f"r{i}", "user_id": user, "kind": kind, "subject": f"[TEST] s{i}", "mode": mode, "status": status,
            "attempts": attempts, "created_at": created or (f"2026-12-07T0{i}:00:00+00:00" if kind == "reminder" else f"2026-12-0{i}T00:00:00+00:00"), "sent_at": sent_at, "error": None,
            "payload": {"html": "<p>x</p>", "text": "x", "unsubscribe_url": f"https://x/api/email/unsubscribe?t=tok{i}&k={kind}"}}


def client(handler):
    calls = []
    def wrapped(request):
        calls.append(request)
        return handler(request)
    return httpx.Client(transport=httpx.MockTransport(wrapped)), calls


def ok(request): return httpx.Response(200, json={"id": "msg_" + request.headers["Idempotency-Key"]})


def go(sb, settings, c, **kw):
    lines = []
    code = so.run(sb, settings, "key-not-real", c, now=NOW, out=lines.append, **kw)
    return code, lines


def by_id(sb, i): return next(r for r in sb.tables["email_outbox"] if r["id"] == i)


USERS = [U("u1", "tester@example.com"), U("u2", "other@example.com")]


def test_c1_off_exits_clean_and_touches_nothing(capsys):
    sb = FakeSb([row(1)], USERS)
    c, calls = client(ok)
    code, lines = go(sb, ec.EmailSettings(mode="off"), c)
    assert code == 0 and lines == ["EMAIL_MODE=off — nothing sent"] and calls == []
    assert by_id(sb, "r1")["status"] == "queued"


def test_main_off_does_not_need_supabase(monkeypatch, capsys):
    monkeypatch.delenv("EMAIL_MODE", raising=False)
    monkeypatch.setattr(so, "_supabase", lambda: pytest.fail("must not connect when off"))
    assert so.main([]) == 0
    assert "EMAIL_MODE=off — nothing sent" in capsys.readouterr().out


@pytest.mark.parametrize("settings", [
    ec.EmailSettings(mode="live", sender="a@resend.dev"),
    ec.EmailSettings(mode="live", sender="MedConf <a@mediguide.co.uk>"),
    ec.EmailSettings(mode="live", sender="a@mail.medconf.example", test_recipients=("t@x.io",)),
    ec.EmailSettings(mode="test", sender=""),
])
def test_c4_unsafe_config_exits_non_zero_without_sending(settings):
    sb = FakeSb([row(1)], USERS)
    c, calls = client(ok)
    code, lines = go(sb, settings, c)
    assert code == 1 and lines[0].startswith("REFUSED") and calls == []


def test_c4_valid_live_config_sends():
    sb = FakeSb([row(1, mode="live")], USERS, prefs=[{"id": "u1", "email_digest": True}])
    c, calls = client(ok)
    code, _ = go(sb, LIVE, c)
    assert code == 0 and len(calls) == 1 and by_id(sb, "r1")["status"] == "sent"


def test_c6_cap_three_of_five_reminders_first_oldest_first_then_next_day():
    outbox = [row(1, "digest"), row(2, "digest"), row(3, "reminder"), row(4, "reminder"), row(5, "digest")]
    sb = FakeSb(outbox, USERS)
    s = ec.EmailSettings(**{**TEST.__dict__, "daily_cap": 3})
    c, calls = client(ok)
    code, _ = go(sb, s, c)
    assert code == 0
    sent = sorted(r["id"] for r in outbox if r["status"] == "sent")
    assert sent == ["r1", "r3", "r4"]            # both reminders, then the oldest digest
    assert [r["id"] for r in outbox if r["status"] == "queued"] == ["r2", "r5"]
    # same day again: budget is 0, nothing more goes
    c2, calls2 = client(ok)
    go(sb, s, c2)
    assert calls2 == []
    # next day: the two leftovers go
    tomorrow = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
    c3, calls3 = client(ok)
    so.run(sb, s, "k", c3, now=tomorrow, out=lambda *_: None)
    assert len(calls3) == 2 and all(r["status"] == "sent" for r in outbox)


def test_budget_counts_all_kinds_sent_today():
    outbox = [row(1, "reminder", status="sent", sent_at=NOW.isoformat()), row(2, "digest")]
    sb = FakeSb(outbox, USERS)
    s = ec.EmailSettings(**{**TEST.__dict__, "daily_cap": 1})
    c, calls = client(ok)
    go(sb, s, c)
    assert calls == [] and by_id(sb, "r2")["status"] == "queued"


def test_test_mode_non_tester_is_skipped_and_never_sent():
    sb = FakeSb([row(1, user="u2")], USERS)
    c, calls = client(ok)
    go(sb, TEST, c)
    r = by_id(sb, "r1")
    assert calls == [] and r["status"] == "skipped" and r["error"] == "not a tester in test mode"


def test_mode_mismatch_is_skipped():
    sb = FakeSb([row(1, mode="live")], USERS)
    c, calls = client(ok)
    go(sb, TEST, c)
    assert calls == [] and by_id(sb, "r1")["status"] == "skipped"


def test_live_skips_user_who_unsubscribed_since_queueing():
    sb = FakeSb([row(1, mode="live")], USERS, prefs=[{"id": "u1", "email_digest": False}])
    c, calls = client(ok)
    go(sb, LIVE, c)
    assert calls == [] and by_id(sb, "r1")["status"] == "skipped"


def test_success_records_sent_message_id_and_digest_timestamp():
    prefs = [{"id": "u1", "email_digest": True, "digest_last_sent_at": None}]
    sb = FakeSb([row(1, "digest")], USERS, prefs=prefs)
    c, _ = client(ok)
    go(sb, TEST, c)
    r = by_id(sb, "r1")
    assert r["status"] == "sent" and r["sent_at"] and r["provider_message_id"] == "msg_r1" and r["attempts"] == 1
    assert prefs[0]["digest_last_sent_at"]


def test_reminder_success_does_not_touch_digest_timestamp():
    prefs = [{"id": "u1", "digest_last_sent_at": None}]
    sb = FakeSb([row(1, "reminder")], USERS, prefs=prefs)
    c, _ = client(ok)
    go(sb, TEST, c)
    assert by_id(sb, "r1")["status"] == "sent" and prefs[0]["digest_last_sent_at"] is None


@pytest.mark.parametrize("code", [429, 500, 503])
def test_transient_retries_twice_then_fails(code):
    sb = FakeSb([row(1)], USERS)
    c, calls = client(lambda r: httpx.Response(code))
    go(sb, TEST, c)
    assert (by_id(sb, "r1")["status"], by_id(sb, "r1")["attempts"]) == ("queued", 1)
    go(sb, TEST, c)
    assert (by_id(sb, "r1")["status"], by_id(sb, "r1")["attempts"]) == ("queued", 2)
    go(sb, TEST, c)
    r = by_id(sb, "r1")
    assert (r["status"], r["attempts"], r["error"]) == ("failed", 3, f"http {code}")
    go(sb, TEST, c)
    assert len(calls) == 3  # a failed row is never retried


def test_network_error_is_transient():
    def boom(request): raise httpx.ConnectError("no route")
    sb = FakeSb([row(1)], USERS)
    c, _ = client(boom)
    go(sb, TEST, c)
    r = by_id(sb, "r1")
    assert r["status"] == "queued" and r["attempts"] == 1 and r["error"] == "network ConnectError"


def test_permanent_failure_redacts_address_from_message():
    sb = FakeSb([row(1)], USERS)
    c, _ = client(lambda r: httpx.Response(422, json={"message": "invalid to tester@example.com"}))
    go(sb, TEST, c)
    r = by_id(sb, "r1")
    assert r["status"] == "failed" and r["error"] == "http 422: [message withheld]"


def test_headers_and_body_for_resend():
    sb = FakeSb([row(1, "reminder")], USERS)
    c, calls = client(ok)
    go(sb, TEST, c)
    req = calls[0]
    body = json.loads(req.content)
    assert req.url == httpx.URL("https://api.resend.com/emails")
    assert req.headers["Authorization"] == "Bearer key-not-real" and req.headers["Idempotency-Key"] == "r1"
    assert body["headers"]["List-Unsubscribe"] == "<https://x/api/email/unsubscribe?t=tok1&k=reminder>"
    assert body["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert body["from"] == TEST.sender and body["to"] == ["tester@example.com"]
    assert body["reply_to"] == "hellomedicon@gmail.com"
    assert body["subject"] == "[TEST] s1" and body["html"] and body["text"] == "x"


def test_payload_without_html_fails_permanently_without_a_call():
    bad = row(1); bad["payload"] = {"text": "x"}
    sb = FakeSb([bad], USERS)
    c, calls = client(ok)
    go(sb, TEST, c)
    assert calls == [] and by_id(sb, "r1")["status"] == "failed"


def test_no_address_in_any_printed_line_or_stored_error(capsys):
    outbox = [row(1), row(2, user="u2"), row(3, "reminder"), row(4, mode="live")]
    sb = FakeSb(outbox, USERS + [U("u3", "x@example.com")])
    n = {"i": 0}
    def flaky(request):
        n["i"] += 1
        return httpx.Response(500) if n["i"] == 1 else ok(request)
    c, _ = client(flaky)
    _, lines = go(sb, TEST, c)
    assert lines and all("@" not in l for l in lines)
    assert all("@" not in (r["error"] or "") for r in outbox)
    assert "@" not in capsys.readouterr().out


def test_main_prints_no_address(monkeypatch, capsys):
    sb = FakeSb([row(1), row(2, user="u2")], USERS)
    monkeypatch.setenv("EMAIL_MODE", "test"); monkeypatch.setenv("EMAIL_FROM", TEST.sender)
    monkeypatch.setenv("EMAIL_TEST_RECIPIENTS", "tester@example.com"); monkeypatch.setenv("RESEND_API_KEY", "k")
    monkeypatch.setattr(so, "_supabase", lambda: sb)
    real = so.httpx.Client
    monkeypatch.setattr(so.httpx, "Client", lambda *a, **k: real(transport=httpx.MockTransport(ok)))
    assert so.main([]) == 0
    out = capsys.readouterr()
    assert "@" not in out.out and "@" not in out.err and by_id(sb, "r1")["status"] == "sent"


def test_dry_run_sends_and_writes_nothing():
    sb = FakeSb([row(1), row(2, user="u2")], USERS)
    code, lines = go(sb, TEST, None, dry_run=True)
    assert code == 0 and any("would send" in l for l in lines)
    assert all(r["status"] == "queued" for r in sb.tables["email_outbox"])


def test_missing_api_key_refuses():
    sb = FakeSb([row(1)], USERS)
    lines = []
    assert so.run(sb, TEST, None, None, now=NOW, out=lines.append) == 1
    assert "RESEND_API_KEY" in lines[0]


def test_classify_status():
    assert [so.classify_status(c) for c in (200, 202, 400, 401, 404, 422, 429, 500, 502)] == [
        "sent", "sent", "permanent", "permanent", "permanent", "permanent", "transient", "transient", "transient"]


def test_stale_reminder_is_skipped_never_sent_days_late():
    old = row(1, "reminder", created="2026-12-04T08:00:00+00:00")      # 3 days before NOW
    fresh = row(2, "reminder", created="2026-12-06T10:00:00+00:00")    # 23 h before NOW
    digest = row(3, "digest", created="2026-12-01T00:00:00+00:00")     # digests are never stale
    sb = FakeSb([old, fresh, digest], USERS)
    c, calls = client(ok)
    go(sb, TEST, c)
    assert by_id(sb, "r1")["status"] == "skipped" and by_id(sb, "r1")["error"] == "stale"
    assert by_id(sb, "r2")["status"] == "sent" and by_id(sb, "r3")["status"] == "sent"
    assert len(calls) == 2


def test_skipped_rows_do_not_consume_the_budget():
    outbox = [row(1, "digest", user="u2"), row(2, "digest"), row(3, "digest"), row(4, "digest")]
    for i, r in enumerate(outbox):          # distinct, ordered creation times
        r["created_at"] = f"2026-12-0{i + 1}T00:00:00+00:00"
    sb = FakeSb(outbox, USERS)               # u2 is not a tester: its row is skipped
    s = ec.EmailSettings(**{**TEST.__dict__, "daily_cap": 2})
    c, calls = client(ok)
    go(sb, s, c)
    assert len(calls) == 2
    assert by_id(sb, "r1")["status"] == "skipped"
    assert [r["status"] for r in outbox] == ["skipped", "sent", "sent", "queued"]


def test_dry_run_skipped_rows_do_not_consume_the_budget_either():
    outbox = [row(1, "digest", user="u2"), row(2, "digest"), row(3, "digest"), row(4, "digest")]
    sb = FakeSb(outbox, USERS)
    s = ec.EmailSettings(**{**TEST.__dict__, "daily_cap": 2})
    code, lines = go(sb, s, None, dry_run=True)
    assert code == 0 and sum("would send" in l for l in lines) == 2 and all(r["status"] == "queued" for r in outbox)


def test_digest_timestamp_is_written_by_the_preferences_id_column():
    prefs = [{"id": "u1", "digest_last_sent_at": None}, {"id": "u2", "digest_last_sent_at": None}]
    sb = FakeSb([row(1, "digest")], USERS, prefs=prefs)
    c, _ = client(ok)
    go(sb, TEST, c)
    assert prefs[0]["digest_last_sent_at"] and prefs[1]["digest_last_sent_at"] is None


def test_log_holds_no_user_id_subject_or_title():
    uid = "5f3c9a1e-7777-4b1a-9d0e-123456789abc"
    users = [U(uid, "tester@example.com")]
    outbox = [row(1, "reminder", user=uid), row(2, "digest", user=uid), row(3, "digest", user="gone")]
    sb = FakeSb(outbox, users)
    c, _ = client(ok)
    _, lines = go(sb, TEST, c)
    blob = "\n".join(lines)
    assert "5f3c9a1e" not in blob and "[TEST]" not in blob and "example.com" not in blob


def test_403_body_is_stored_and_printed_redacted_with_name():
    body = {"statusCode": 403, "name": "validation_error",
            "message": "You can only send testing emails to your own email address (owner@example.com). Verify a domain."}
    sb = FakeSb([row(1)], USERS)
    c, _ = client(lambda r: httpx.Response(403, json=body))
    _, lines = go(sb, TEST, c)
    err = by_id(sb, "r1")["error"]
    assert err == "http 403 validation_error: [message withheld]"
    assert any("failed (http 403 validation_error)" in l for l in lines)
    assert all("testing emails" not in l and "@" not in l for l in lines)


def test_error_text_is_capped_and_non_json_is_code_only():
    long = httpx.Response(400, json={"name": "n", "message": "x" * 500})
    assert len(so.error_text(long)) == 200
    assert so.error_text(httpx.Response(502, text="<html>bad gateway a@b.io</html>")) == "http 502"
    assert so.public_error(httpx.Response(502, text="x")) == "http 502"
    assert so.error_text(httpx.Response(400, json=["a@b.io"])) == "http 400"
    assert so.error_text(httpx.Response(400, json={"x": 1})) == "http 400"


def test_transient_error_also_carries_name():
    sb = FakeSb([row(1)], USERS)
    c, _ = client(lambda r: httpx.Response(429, json={"name": "rate_limit_exceeded", "message": "slow down"}))
    go(sb, TEST, c)
    assert by_id(sb, "r1")["error"] == "http 429 rate_limit_exceeded: slow down"


@pytest.mark.parametrize("variant", ["a@b.io", "a%40b.io", "a%40B.io", "a\uff20b.io", "a&#64;b.io"])
def test_message_with_any_at_variant_is_withheld(variant):
    r = httpx.Response(403, json={"name": "x_y", "message": f"cannot send to {variant}"})
    assert so.error_text(r) == "http 403 x_y: [message withheld]"
    assert variant not in so.error_text(r) and variant not in so.public_error(r)


def test_control_chars_and_newlines_stripped_from_stored_message():
    r = httpx.Response(400, json={"name": "bad", "message": "line1\nline2\r\x1b[31mred\x00end"})
    out = so.error_text(r)
    assert "\n" not in out and "\r" not in out and "\x1b" not in out and "\x00" not in out
    assert out.startswith("http 400 bad: line1 line2")


@pytest.mark.parametrize("name", ["Validation Error", "has space", "UPPER", "a" * 65, "x1", "a\nb"])
def test_public_name_allow_list_rejects(name):
    r = httpx.Response(403, json={"name": name, "message": "m"})
    assert so.public_error(r) == "http 403"


def test_public_name_allow_list_accepts_snake_case():
    assert so.public_error(httpx.Response(403, json={"name": "validation_error"})) == "http 403 validation_error"


def test_printed_line_has_no_message_text():
    sb = FakeSb([row(1)], USERS)
    c, _ = client(lambda r: httpx.Response(422, json={"name": "invalid_to", "message": "secret provider words"}))
    _, lines = go(sb, TEST, c)
    assert all("secret provider words" not in l for l in lines)
    assert "secret provider words" in by_id(sb, "r1")["error"]
