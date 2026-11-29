"""Fail if private config values reach this public repository.

Reads the real config (INVOICE_CONFIG env var, else local config.yml) and checks that
no client detail, bank number, salary or e-mail address from it appears in a tracked
file, and that every commit author uses a GitHub noreply address.

Logs are public: output names only config keys, files and commit hashes, never values.
The supplier's name is intentional (portfolio authorship) and is not checked.

Usage: python scripts/check_privacy.py
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml

EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
NOREPLY_DOMAIN = "@users.noreply.github.com"
BANK_KEY = re.compile(r"bsb|account_?(number|no)\b|iban|swift", re.IGNORECASE)
SALARY_KEY = "billing.annual_salary"
MIN_LENGTH = 3  # shorter values would match almost any file


def _leaves(node, key=""):
    """Yield (dotted key, value) for every scalar in the config."""
    if isinstance(node, dict):
        for name, child in node.items():
            yield from _leaves(child, f"{key}.{name}" if key else str(name))
    elif isinstance(node, list):
        for child in node:
            yield from _leaves(child, key)
    elif node is not None:
        yield key, node


def _text_pattern(value: str) -> re.Pattern:
    """Whole-value match, ignoring case and line wrapping."""
    body = r"\s+".join(re.escape(word) for word in value.split())
    return re.compile(rf"(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])", re.IGNORECASE)


def _number_pattern(digits: str) -> re.Pattern:
    """The same digits, however they are grouped with spaces or dashes."""
    body = r"[ \-]?".join(digits)
    return re.compile(rf"(?<![A-Za-z0-9]){body}(?![A-Za-z0-9])")


def _salary_pattern(value) -> re.Pattern | None:
    try:
        amount = Decimal(str(value).replace(",", "").replace("_", "")).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    whole, cents = str(amount).split(".")
    grouped = f"{int(whole):,}".split(",")
    body = "[,_ ]?".join(grouped)
    tail = r"(?:\.00)?" if cents == "00" else rf"\.{cents.rstrip('0')}0?"
    return re.compile(rf"(?<![A-Za-z0-9])(?<!\d\.){body}{tail}(?![A-Za-z0-9])(?!\.\d)")


def private_patterns(cfg: dict) -> list[tuple[str, re.Pattern]]:
    """The (config key, pattern) pairs that must not appear in the repository."""
    supplier = cfg.get("supplier")
    supplier_name = str(supplier.get("name", "")) if isinstance(supplier, dict) else ""
    patterns: list[tuple[str, re.Pattern]] = []

    for key, value in _leaves(cfg):
        text = str(value).strip()
        if key == SALARY_KEY:
            pattern = _salary_pattern(value)
            if pattern:
                patterns.append((key, pattern))
            continue

        for address in EMAIL.findall(text):
            if not address.lower().endswith(NOREPLY_DOMAIN):
                patterns.append((key, _text_pattern(address)))

        section, _, name = key.partition(".")
        is_bank = bool(BANK_KEY.search(key.rsplit(".", 1)[-1]))
        if not (section == "client" and name) and not is_bank:
            continue
        if len(text) < MIN_LENGTH or text.casefold() == supplier_name.casefold():
            continue
        if text.lower().endswith(NOREPLY_DOMAIN):
            continue
        patterns.append((key, _text_pattern(text)))
        digits = re.sub(r"[ \-()+]", "", text)
        if digits.isdigit() and len(digits) >= 6:
            patterns.append((key, _number_pattern(digits)))

    return patterns


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, check=True, text=True, encoding="utf-8", errors="replace",
    ).stdout


def find_problems(cfg: dict, repo: Path) -> list[str]:
    patterns = private_patterns(cfg)
    problems = set()

    for name in filter(None, _git(repo, "ls-files", "-z").split("\0")):
        path = repo / name
        if not path.is_file():
            continue
        content = path.read_bytes().decode("utf-8", errors="replace")
        # A file name can hold a private value too: never echo such a name.
        in_name = [key for key, pattern in patterns if pattern.search(name)]
        shown = "<file name withheld>" if in_name else name
        problems.update(f"{key} appears in the name of a tracked file" for key in in_name)
        problems.update(f"{key} appears in {shown}" for key, pattern in patterns if pattern.search(content))

    for line in _git(repo, "log", "--format=%h %ae").splitlines():
        commit, _, email = line.partition(" ")
        if not email.lower().endswith(NOREPLY_DOMAIN):
            problems.add(f"commit {commit} has an author e-mail that is not a GitHub noreply address")

    return sorted(problems)


def main(repo: Path | None = None) -> int:
    repo = repo or Path(__file__).resolve().parent.parent
    raw = os.environ.get("INVOICE_CONFIG")
    if not raw:
        local = repo / "config.yml"
        if not local.is_file():
            print("Privacy check skipped: no config")
            return 0
        raw = local.read_text(encoding="utf-8")

    # Exception messages can quote config lines or values: report only the type.
    try:
        cfg = yaml.safe_load(raw)
        if not isinstance(cfg, dict):
            print("Privacy check failed: the config is not a YAML mapping", file=sys.stderr)
            return 1
        problems = find_problems(cfg, repo)
    except Exception as error:
        print(f"Privacy check could not run ({type(error).__name__}); details hidden", file=sys.stderr)
        return 1

    if problems:
        print("Privacy check FAILED:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print("Privacy check passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
