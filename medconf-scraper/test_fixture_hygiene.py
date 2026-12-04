"""Saved live pages must not carry anybody's credentials.

Fixtures under test_fixtures/ are verbatim copies of organiser pages. Those pages
sometimes embed the organiser's own third-party keys (2026-12-04: britishhipsociety.com's
Google Maps key sat in an EasyDNN `eds__GmapsInitData` meta tag on three BHS fixtures),
and a careless save could also leak one of ours. This test fails the suite if any fixture
contains a recognisable key or token. Redact with a `REDACTED_*` placeholder when saving.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "test_fixtures"

# name -> pattern. Keep the patterns specific enough not to fire on ordinary HTML.
SECRET_PATTERNS = {
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{35}"),
    "Supabase secret key": re.compile(r"sb_secret_[0-9A-Za-z_-]{10,}"),
    "Supabase access token": re.compile(r"sbp_[0-9a-fA-F]{20,}"),
    "NVIDIA API key": re.compile(r"nvapi-[0-9A-Za-z_-]{20,}"),
    "GitHub token": re.compile(r"gh[pousr]_[0-9A-Za-z]{36,}|github_pat_[0-9A-Za-z_]{22,}"),
    "AWS access key id": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "Stripe live key": re.compile(r"\b[sr]k_live_[0-9A-Za-z]{10,}"),
    "Slack token": re.compile(r"\bxox[abprs]-[0-9A-Za-z-]{10,}"),
    "private key header": re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY"),
}

TEXT_SUFFIXES = {".html", ".htm", ".txt", ".json", ".xml", ".rss", ".csv", ".md", ".ics", ".js", ".css"}


def _fixture_files():
    return sorted(p for p in FIXTURES.rglob("*") if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES)


def test_fixture_directory_exists():
    assert FIXTURES.is_dir()
    assert _fixture_files(), "no text fixtures found — path wrong?"


@pytest.mark.parametrize("path", _fixture_files(), ids=lambda p: p.name)
def test_fixture_has_no_secrets(path: Path):
    text = path.read_text(encoding="utf-8", errors="replace")
    hits = []
    for name, rx in SECRET_PATTERNS.items():
        for m in rx.finditer(text):
            token = m.group(0)
            hits.append(f"{name}: {token[:8]}…{token[-4:]} (len {len(token)})")
    assert not hits, (
        f"{path.relative_to(FIXTURES.parent)} contains credential-shaped strings — redact them "
        f"(e.g. REDACTED_THIRD_PARTY_GOOGLE_MAPS_KEY) before committing:\n  " + "\n  ".join(hits)
    )


def test_patterns_catch_known_shapes():
    """Self-check so a loosened pattern cannot silently stop matching."""
    samples = {
        "Google API key": "AIza" + "A" * 35,
        "Supabase secret key": "sb_secret_" + "x" * 20,
        "Supabase access token": "sbp_" + "a" * 40,
        "NVIDIA API key": "nvapi-" + "b" * 30,
        "GitHub token": "ghp_" + "c" * 36,
        "AWS access key id": "AKIA" + "D" * 16,
        "Stripe live key": "sk_live_" + "e" * 24,
        "Slack token": "xoxb-" + "f" * 20,
        "private key header": "-----BEGIN RSA PRIVATE KEY-----",
    }
    for name, sample in samples.items():
        assert SECRET_PATTERNS[name].search(sample), name
    assert not any(rx.search("<meta name='x' content='REDACTED_THIRD_PARTY_GOOGLE_MAPS_KEY'>") for rx in SECRET_PATTERNS.values())
