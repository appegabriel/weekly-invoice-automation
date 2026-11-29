"""Tests for scripts/check_privacy.py. Every value here is fake."""
import importlib.util
import subprocess
from pathlib import Path

import pytest
import yaml

SCRIPT = Path(__file__).parent.parent / "scripts" / "check_privacy.py"
spec = importlib.util.spec_from_file_location("check_privacy", SCRIPT)
check_privacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_privacy)

NOREPLY = "1+someone@users.noreply.github.com"
CONFIG = {
    "supplier": {"name": "Sam Supplier", "email": "sam.fake@example.org"},
    "client": {"name": "Zebra Widgets Pty Ltd", "abn": "98 765 432 109"},
    "billing": {"annual_salary": 61234.00},
    "payment": {"account_name": "Sam Supplier", "bsb": "987-654", "account_number": "55512399"},
    "email": {"to": ["boss.fake@example.org"], "cc": [NOREPLY]},
}


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def make_repo(path, content, author=NOREPLY, filename="notes.md"):
    git(path, "init", "-q")
    (path / filename).write_text(content, encoding="utf-8")
    git(path, "add", filename)
    git(path, "-c", "user.name=T", "-c", f"user.email={author}", "-c", "commit.gpgsign=false",
        "commit", "-q", "-m", "x")
    return path


@pytest.fixture(autouse=True)
def fake_config(monkeypatch):
    monkeypatch.setenv("INVOICE_CONFIG", yaml.safe_dump(CONFIG))


def test_clean_repo_passes_and_supplier_name_is_allowed(tmp_path, capsys):
    repo = make_repo(tmp_path, f"By Sam Supplier. Contact {NOREPLY}. Fee 52000.00, id 1612340.\n")
    assert check_privacy.main(repo) == 0
    assert "passed" in capsys.readouterr().out


@pytest.mark.parametrize("leak, key", [
    ("invoice for zebra widgets\npty ltd", "client.name"),
    ("ABN 98765432109", "client.abn"),
    ("BSB 987654", "payment.bsb"),
    ("account 55512399.", "payment.account_number"),
    ("salary: 61234", "billing.annual_salary"),
    ("salary $61,234.00 a year", "billing.annual_salary"),
    ("mail BOSS.fake@example.org", "email.to"),
    ("mail sam.fake@example.org", "supplier.email"),
])
def test_leak_is_reported_by_key_and_file_never_by_value(tmp_path, capsys, leak, key):
    assert check_privacy.main(make_repo(tmp_path, leak)) == 1
    out = capsys.readouterr()
    assert f"{key} appears in notes.md" in out.err
    printed = (out.out + out.err).lower()
    for value in ("zebra", "765", "987", "55512399", "61234", "61,234", "fake@"):
        assert value not in printed


def test_private_value_in_a_file_name_is_not_echoed(tmp_path, capsys):
    repo = make_repo(tmp_path, "BSB 987-654", filename="Zebra Widgets Pty Ltd.md")
    assert check_privacy.main(repo) == 1
    err = capsys.readouterr().err
    assert "client.name" in err and "payment.bsb" in err
    assert "Zebra" not in err


def test_personal_commit_email_fails_without_printing_it(tmp_path, capsys):
    assert check_privacy.main(make_repo(tmp_path, "ok", author="real.person@example.org")) == 1
    err = capsys.readouterr().err
    assert "not a GitHub noreply address" in err
    assert "real.person" not in err


def test_skips_without_config(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("INVOICE_CONFIG")
    assert check_privacy.main(tmp_path) == 0
    assert "skipped: no config" in capsys.readouterr().out


def test_local_config_file_is_used_when_env_is_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("INVOICE_CONFIG", "")
    repo = make_repo(tmp_path, "BSB 987-654")
    (repo / "config.yml").write_text(yaml.safe_dump(CONFIG), encoding="utf-8")
    assert check_privacy.main(repo) == 1


def test_broken_config_does_not_leak(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("INVOICE_CONFIG", "client:\n  abn: [SECRET-ABN-123\n")
    assert check_privacy.main(tmp_path) == 1
    out = capsys.readouterr()
    assert "SECRET-ABN-123" not in out.out + out.err
