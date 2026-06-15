"""Tests for nous.security — credential scanning.

Test fixtures use deliberately fake credential patterns that match our scanner's
regexes but are obviously not real secrets.
"""

from pathlib import Path

from nous.security import scan_for_secrets, scan_file, run_check

# Build fake patterns at runtime so static scanners don't flag the source file.
_FAKE_AWS_KEY = "AKIA" + "TESTFAKEKEY01234"  # 20 chars total, matches AKIA[0-9A-Z]{16}
_FAKE_GH_PREFIX = "ghp_"
_FAKE_GH_SUFFIX = "T" * 36  # 36 chars, matches gh[pousr]_[A-Za-z0-9_]{36,}
_FAKE_GH_TOKEN = _FAKE_GH_PREFIX + _FAKE_GH_SUFFIX
_FAKE_PK_HEADER = "-----BEGIN " + "RSA PRIVATE KEY" + "-----"
_FAKE_BEARER = "Authorization: Bearer " + "e" * 30


def test_detects_aws_access_key():
    text = f"aws_key = {_FAKE_AWS_KEY}"
    findings = scan_for_secrets(text)
    assert any("AWS Access Key" in f[0] for f in findings)


def test_detects_github_token():
    text = f"token: {_FAKE_GH_TOKEN}"
    findings = scan_for_secrets(text)
    assert any("GitHub Token" in f[0] for f in findings)


def test_detects_private_key():
    findings = scan_for_secrets(_FAKE_PK_HEADER)
    assert any("Private Key" in f[0] for f in findings)


def test_detects_bearer_token():
    findings = scan_for_secrets(_FAKE_BEARER)
    assert any("Bearer" in f[0] for f in findings)


def test_clean_text_passes():
    text = "This is a normal markdown document.\nNo secrets here.\n"
    assert scan_for_secrets(text) == []


def test_long_snippet_truncated():
    text = "token = '" + "A" * 70 + "'"
    findings = scan_for_secrets(text)
    assert len(findings) > 0
    for _, _, snippet in findings:
        assert len(snippet) <= 60


def test_scan_file(tmp_path):
    f = tmp_path / "doc.md"
    f.write_text(f"key = {_FAKE_AWS_KEY}\n")
    findings = scan_file(f)
    assert len(findings) >= 1
    assert findings[0][0] == f


def test_scan_file_missing():
    findings = scan_file(Path("/nonexistent/file.md"))
    assert findings == []


def test_run_check_clean(tmp_path):
    proj = tmp_path / "projects" / "test"
    proj.mkdir(parents=True)
    (proj / "doc.md").write_text("# Clean document\nNo secrets.\n")
    assert run_check(tmp_path) == []


def test_run_check_finds_secrets(tmp_path):
    proj = tmp_path / "projects" / "test"
    proj.mkdir(parents=True)
    (proj / "doc.md").write_text(f"key = {_FAKE_AWS_KEY}\n")
    findings = run_check(tmp_path)
    assert len(findings) >= 1
