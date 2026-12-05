import pytest

import email_config as ec


def S(**kw):
    base = dict(mode="live", sender="MedConf <updates@mail.medconf.example>", daily_cap=100, test_recipients=(), base_url="https://x")
    base.update(kw)
    return ec.EmailSettings(**base)


def test_defaults_are_off_and_cap_100():
    s = ec.get_settings({})
    assert (s.mode, s.daily_cap, s.test_recipients, s.sender) == ("off", 100, (), "")
    assert s.base_url == "https://medconf.vercel.app"


def test_env_parsing_lowercases_and_dedupes_testers():
    s = ec.get_settings({"EMAIL_MODE": "TEST", "EMAIL_FROM": "a@b.c", "EMAIL_DAILY_CAP": "3",
                         "EMAIL_TEST_RECIPIENTS": " A@x.io, b@x.io ,a@x.io,", "SITE_URL": "https://s.example/"})
    assert s.mode == "test" and s.daily_cap == 3
    assert s.test_recipients == ("a@x.io", "b@x.io")
    assert s.base_url == "https://s.example"


def test_bad_mode_and_cap_raise():
    with pytest.raises(ec.EmailConfigError):
        ec.get_settings({"EMAIL_MODE": "maybe"})
    with pytest.raises(ec.EmailConfigError):
        ec.get_settings({"EMAIL_DAILY_CAP": "lots"})


def test_c4_live_refuses_test_only_sender_domains():
    for sender in ("MedConf <x@resend.dev>", "MedConf test <t@mediguide.co.uk>", "t@MEDIGUIDE.co.uk", "t@mail.mediguide.co.uk"):
        with pytest.raises(ec.EmailConfigError):
            ec.assert_mode_safe(S(sender=sender))


def test_c4_live_refuses_while_test_recipients_set():
    with pytest.raises(ec.EmailConfigError):
        ec.assert_mode_safe(S(test_recipients=("a@x.io",)))


def test_live_refuses_missing_sender_and_test_needs_sender():
    with pytest.raises(ec.EmailConfigError):
        ec.assert_mode_safe(S(sender=""))
    with pytest.raises(ec.EmailConfigError):
        ec.assert_mode_safe(S(mode="test", sender=""))


def test_c4_valid_configs_pass():
    ec.assert_mode_safe(S())  # live, own domain
    ec.assert_mode_safe(S(mode="test", sender="T <t@mediguide.co.uk>", test_recipients=("a@x.io",)))
    ec.assert_mode_safe(S(mode="off", sender=""))


class U:
    def __init__(self, id, email):
        self.id, self.email = id, email


class FakeAuth:
    def __init__(self, users):
        self.users, self.calls = users, []
        self.admin = self

    def list_users(self, page=None, per_page=None):
        self.calls.append(page)
        return self.users[(page - 1) * per_page: page * per_page]


class FakeSb:
    def __init__(self, users):
        self.auth = FakeAuth(users)


def test_resolve_testers_matches_case_insensitively_and_counts_unknown():
    sb = FakeSb([U("u1", "Alice@Example.com"), U("u2", "bob@example.com"), U("u3", "other@example.com"), U("u4", None)])
    s = S(mode="test", test_recipients=("alice@example.com", "bob@example.com", "ghost@example.com"))
    testers, unknown = ec.resolve_testers(sb, s)
    assert testers == {"u1": "alice@example.com", "u2": "bob@example.com"}
    assert unknown == 1


def test_resolve_testers_paginates():
    users = [U(f"u{i}", f"n{i}@x.io") for i in range(450)] + [U("t", "tester@x.io")]
    sb = FakeSb(users)
    testers, unknown = ec.resolve_testers(sb, S(mode="test", test_recipients=("tester@x.io",)))
    assert testers == {"t": "tester@x.io"} and unknown == 0
    assert sb.auth.calls == [1, 2, 3]


def test_resolve_testers_without_list_makes_no_call():
    sb = FakeSb([])
    assert ec.resolve_testers(sb, S(mode="test")) == ({}, 0)
    assert sb.auth.calls == []


def test_delivery_for_matrix():
    t = {"u1": "a@x.io"}
    assert ec.delivery_for(S(mode="off"), "u1", t, True) == "none"
    assert ec.delivery_for(S(mode="test"), "u1", t, False) == "deliver"
    assert ec.delivery_for(S(mode="test"), "u2", t, True) == "would_send"
    assert ec.delivery_for(S(mode="test"), "u2", t, False) == "none"
    assert ec.delivery_for(S(mode="live"), "u2", {}, True) == "deliver"
    assert ec.delivery_for(S(mode="live"), "u2", {}, False) == "none"


def test_live_refuses_the_hyphenated_test_domain_and_its_subdomains():
    """medi-guide.co.uk (hyphen) is the verified Resend domain used for TEST sends; live must refuse it."""
    for sender in ("MedConf test <medconf-test@medi-guide.co.uk>", "t@MEDI-GUIDE.co.uk", "t@send.medi-guide.co.uk"):
        with pytest.raises(Exception):
            ec.assert_mode_safe(S(mode="live", sender=sender, test_recipients=()))
    # a look-alike that is NOT a subdomain is not caught by the suffix rule
    assert "medi-guide.co.uk" in ec.TEST_ONLY_DOMAINS


def test_test_mode_accepts_the_hyphenated_test_domain():
    ec.assert_mode_safe(S(mode="test", sender="MedConf test <medconf-test@medi-guide.co.uk>", test_recipients=("a@x.io",)))
