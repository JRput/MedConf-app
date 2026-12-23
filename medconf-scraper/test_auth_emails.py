"""Supabase account emails: the committed files match scripts/build_auth_emails.py and keep their placeholders."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_auth_emails as b  # noqa: E402
import supabase_auth_setup as setup  # noqa: E402

TYPES = {"confirm_signup": "signup", "recovery": "recovery&next=%2Fauth%2Freset-password", "magic_link": "magiclink",
         "email_change": "email_change", "invite": "invite"}


def test_committed_files_are_up_to_date():
    for name, body in b.build().items():
        assert (ROOT / "supabase/templates" / name).read_text(encoding="utf-8") == body, f"re-run build_auth_emails.py ({name})"


@pytest.mark.parametrize("name,kind", TYPES.items())
def test_links(name, kind):
    files = b.build()
    url = "{{ .SiteURL }}/auth/callback?token_hash={{ .TokenHash }}&type=" + kind
    assert files[name + ".html"].replace("&amp;", "&").count(url) == 2      # button and copy-paste link
    assert url in files[name + ".txt"]


def test_code_and_new_address():
    files = b.build()
    assert "{{ .Token }}" in files["reauthentication.html"] and "{{ .Token }}" in files["reauthentication.txt"]
    assert "{{ .NewEmail }}" in files["email_change.html"]
    assert not any("{{ .Email }}" in f for f in files.values())      # owner: don't repeat the reader's own address
    assert not any("MedConf" in f or "{{{" in f for f in files.values())


def test_subjects_match_the_uploader():
    assert {(f + ".html", s) for f, s, *_ in b.EMAILS} == {(f, s) for _, f, s in setup.TEMPLATES}
