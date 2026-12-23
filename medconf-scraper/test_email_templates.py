"""email_templates: banner/[TEST] only in test mode, footer + one-click URL, escaping, text twin, no tracking."""
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

import email_templates as et

TOKEN = "11111111-2222-3333-4444-555555555555"


def settings(mode="live"):
    return SimpleNamespace(mode=mode, base_url="https://medconf.example", sender="x", daily_cap=100,
                           test_recipients=[])


@pytest.fixture
def cfg(monkeypatch):
    def set_mode(mode):
        monkeypatch.setattr(et, "email_config", SimpleNamespace(get_settings=lambda: settings(mode)))
    set_mode("live")
    return set_mode


def dctx(**kw):
    c = {"token": TOKEN, "specialty_label": "Oncology", "specialty_slug": "oncology",
         "new_total": 12, "new_events": [{"id": 7, "name": "ESMO <b>2027</b>", "start_date": date(2027, 3, 1), "city": "Madrid"}],
         "deadlines": [{"id": 8, "name": "SABCS & Co", "kind": "abstract", "date": date(2026, 12, 10)},
                       {"id": 9, "name": "ASCO", "kind": "early_bird", "date": "2026-12-12"}],
         "starting": [{"id": 10, "name": "BOA Annual", "date": date(2026, 12, 20), "city": "Leeds"}]}
    c.update(kw)
    return c


def test_banner_and_test_prefix_only_in_test_mode(cfg):
    cfg("live")
    s, h, t = et.render_digest(dctx())
    assert not s.startswith("[TEST] ") and et.TEST_BANNER not in h and et.TEST_BANNER not in t
    cfg("test")
    s, h, t = et.render_digest(dctx())
    assert s.startswith("[TEST] ")
    assert "Test email from MediCon." in h
    assert et.TEST_BANNER in t
    s, h, t = et.render_reminder({"token": TOKEN, "title": "T", "body": "B", "conference_id": 3})
    assert s == "[TEST] T" and et.TEST_BANNER in h


def test_footer_links_and_one_click_url(cfg):
    s, h, t = et.render_digest(dctx())
    for body in (h, t):
        assert "https://medconf.example/settings" in body
        assert f"https://medconf.example/email/unsubscribe?t={TOKEN}&k=digest" in body.replace("&amp;", "&")
        assert "hellomedicon@gmail.com" in body
    u = et.unsubscribe_urls("https://medconf.example", TOKEN, "reminders")
    assert u["post"] == f"https://medconf.example/api/email/unsubscribe?t={TOKEN}&k=reminders"
    _, h2, t2 = et.render_reminder({"token": TOKEN, "title": "T", "body": "B", "conference_id": 3})
    assert f"/email/unsubscribe?t={TOKEN}&amp;k=reminders" in h2 and "Want to stop these emails?" in h2 and "https://medconf.example/settings" in h2 and "Want to stop these emails?" in t2 and "k=reminders" in t2


def test_escaping_of_scraped_strings(cfg):
    s, h, t = et.render_digest(dctx())
    assert "ESMO <b>2027</b>" not in h and "ESMO &lt;b&gt;2027&lt;/b&gt;" in h
    assert "SABCS &amp; Co" in h
    _, h2, _ = et.render_reminder({"token": TOKEN, "title": "<script>x</script>", "body": 'a"b', "conference_id": 3})
    assert "<script>" not in h2 and "&lt;script&gt;" in h2


def test_plain_text_twin_and_event_links(cfg):
    s, h, t = et.render_digest(dctx())
    assert "ESMO <b>2027</b> (1 Mar 2027 · Madrid)" in t        # text is not HTML-escaped
    assert "https://medconf.example/conferences/7" in t and "https://medconf.example/conferences/7" in h
    assert "and 11 more: https://medconf.example/conferences?sort=newest&specialty=oncology" in t
    assert "Abstract deadline: 10 Dec 2026" in t and "Early-bird price ends: 12 Dec 2026" in t
    assert "<" not in re.sub(r"<b>|</b>", "", t.replace("ESMO <b>2027</b>", "ESMO"))
    assert s == "Your MediCon digest: 12 new Oncology events, 2 deadlines, 1 starting soon"


def test_no_tracking_and_dark_mode_support(cfg):
    for h in (et.render_digest(dctx())[1], et.render_reminder({"token": TOKEN, "title": "T", "body": "", "conference_id": 1})[1]):
        imgs = re.findall(r'<img src="([^"]+)"', h)   # the header picture only, never a tracking pixel
        assert len(imgs) == h.lower().count("<img") == 1 and "?" not in imgs[0] and imgs[0].startswith(et.ASSETS)
        assert re.findall(r"url\(([^)]+)\)", h) == [et.ASSETS + "/inter-latin.woff2"]
        assert 'name="color-scheme" content="light dark"' in h and "prefers-color-scheme: dark" in h
        assert 'width="600"' in h
        hrefs = re.findall(r'href="([^"]+)"', h)
        assert all(x.startswith(("https://medconf.example", "mailto:")) for x in hrefs)


def test_preview_redaction(tmp_path, cfg):
    _, h, _ = et.render_digest(dctx())
    p = et.write_preview("digest", 1, h, str(tmp_path))
    out = open(p, encoding="utf-8").read()
    assert not et._EMAIL_RE.search(out) and "[email removed]" in out and TOKEN not in out and "t=TOKEN" in out


def test_test_banner_says_testers_keep_receiving_while_listed(cfg):
    sentence = "Testers keep receiving test emails while they are on the test list."
    cfg("test")
    _, h, t = et.render_digest(dctx())
    assert sentence in h and sentence in t
    _, h, t = et.render_reminder({"token": TOKEN, "title": "T", "body": "B", "conference_id": 3})
    assert sentence in h and sentence in t
    cfg("live")
    _, h, t = et.render_digest(dctx())
    assert sentence not in h and sentence not in t


def test_more_links_and_subject_use_full_totals(cfg):
    dl = [{"id": i, "name": f"E{i}", "kind": "abstract", "date": date(2026, 12, 10)} for i in range(1, 11)]
    st = [{"id": 50 + i, "name": f"S{i}", "date": date(2026, 12, 20), "city": None} for i in range(1, 11)]
    s, h, t = et.render_digest({"token": TOKEN, "deadlines": dl, "deadlines_total": 26, "starting": st, "starting_total": 13})
    assert s == "Your MediCon digest: 26 deadlines, 13 starting soon"
    assert "and 16 more deadlines: https://medconf.example/conferences?sort=deadline" in t
    assert "and 3 more saved events: https://medconf.example/saved" in t
    assert "and 16 more deadlines" in h and 'sort=deadline' in h
    s2, h2, t2 = et.render_digest({"token": TOKEN, "deadlines": dl, "starting": []})
    assert "more deadlines" not in t2 and s2 == "Your MediCon digest: 10 deadlines"


@pytest.mark.parametrize("rtype,header", [("abstract_deadline", "abstract"), ("registration_deadline", "early-bird"),
                                          ("conference_start", "start"), (None, "reminder")])
def test_each_reminder_type_has_its_own_header(cfg, rtype, header):
    _, h, t = et.render_reminder({"token": TOKEN, "title": "T", "body": "B", "conference_id": 3, "reminder_type": rtype})
    assert f"/{header}-header.png" in h and et.HEADERS[header].split()[0] in h.replace("&#x27;", "'")
    assert "Hello," in t and "The MediCon team" in t and "MedConf" not in h + t


def test_every_header_picture_exists():
    pics = Path(__file__).parent.parent / "medconf-website/public/brand/email"
    assert all((pics / f"{n}-header.png").is_file() for n in et.HEADERS)


def test_reminder_detail_line(cfg):
    def r(rtype, body):
        return et.render_reminder({"token": TOKEN, "title": "T", "body": body, "conference_id": 3,
                                   "reminder_type": rtype, "target_date": date(2027, 1, 18)})[2]
    assert "\n18 Jan 2027 \u00b7 from \u00a3295\n" in r("registration_deadline", "18 Jan 2027 \u2014 from 295 GBP (early-bird)")
    assert "\n18 Jan 2027 \u00b7 from 295 CHF\n" in r("registration_deadline", "18 Jan 2027 \u2014 from 295 CHF (early-bird)")
    assert "\n18 Jan 2027 \u00b7 London\n" in r("conference_start", "London")
    assert "\n18 Jan 2027\n" in r("conference_start", "")
    assert "\nLondon (date changed to 18 Jan 2027)\n" in r("conference_start", "London (date changed to 18 Jan 2027)")
