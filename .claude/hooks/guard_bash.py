"""PreToolUse guard for Bash and PowerShell commands.

Blocks (exit code 2, message goes back to the agent):
- force pushes;
- commits made with a gmail.com author e-mail (use the GitHub noreply e-mail instead);
- commits whose staged changes add secrets or gmail addresses.

Every message says what to do instead, so the agent fixes the root cause.
Logged in docs/correcoes.md. Tests: tests/test_guard_bash.py.
"""
from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys

SECRET_PATTERNS = {
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    "Anthropic API key": re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),
    "OpenAI-style API key": re.compile(r"\bsk-(?!ant-)[A-Za-z0-9_\-]{20,}"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Google API key": re.compile(r"\bAIza[0-9A-Za-z_\-]{35}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "gmail address": re.compile(r"[A-Za-z0-9._%+\-]+@gmail\.com", re.IGNORECASE),
}

# Outward-facing commands that need Gabriel's confirmation. settings.json covers them for the
# Bash tool with permissions.ask; this covers every other shell tool (e.g. PowerShell).
NEEDS_CONFIRMATION = re.compile(
    r"\bgit\b[^;&|]*\bpush\b"
    r"|\bgh\s+(repo\s+(create|edit|delete)|pr\s+(create|merge)|workflow\s+run|secret\s+set|release\s+create)\b"
)

FORCE_PUSH = re.compile(r"\bgit\b[^;&|]*\bpush\b[^;&|]*(\s--force(-with-lease)?\b|\s-f\b|\s\+\S)")
GIT_COMMIT = re.compile(r"\bgit\b[^;&|]*\bcommit\b")


def _git(repo: str, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", repo, *args], capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    return result.stdout if result.returncode == 0 else ""


def _repo_dir(command: str, cwd: str) -> str:
    """Use `git -C <path>` when the command gives one, otherwise the session cwd."""
    try:
        parts = shlex.split(command, posix=True)
    except ValueError:
        return cwd
    for i, part in enumerate(parts[:-1]):
        if part == "-C" and i > 0 and parts[i - 1].endswith("git"):
            return parts[i + 1]
    return cwd


def _added_lines(diff: str):
    current_file = "?"
    for line in diff.splitlines():
        if line.startswith("+++ "):
            current_file = line[6:] if line.startswith("+++ b/") else line[4:]
        elif line.startswith("+") and not line.startswith("+++"):
            yield current_file, line[1:]


def check(command: str, cwd: str) -> str | None:
    """Return a blocking message, or None when the command may run."""
    if FORCE_PUSH.search(command):
        return (
            "Blocked: force push rewrites published history. Push normally, or ask Gabriel to "
            "do it himself if a rewrite is really needed."
        )

    if not GIT_COMMIT.search(command):
        return None

    repo = _repo_dir(command, cwd)
    email = _git(repo, "config", "user.email").strip()
    if email.lower().endswith("@gmail.com"):
        return (
            "Blocked: this repo would commit with a personal gmail.com address. Set the GitHub "
            "noreply e-mail for this repo first: git config user.email "
            "<id>+<login>@users.noreply.github.com (get <id> with: gh api user --jq .id)."
        )

    diff = _git(repo, "diff", "--cached", "-U0")
    if re.search(r"\scommit\b[^;&|]*\s(-a\b|--all\b|-am\b)", command):
        diff += _git(repo, "diff", "-U0")

    findings = sorted(
        {f"{name} in {path}" for path, text in _added_lines(diff)
         for name, pattern in SECRET_PATTERNS.items() if pattern.search(text)}
    )
    if findings:
        return (
            "Blocked: the staged changes add private data: " + "; ".join(findings) + ". "
            "Remove it from the file (keep real values in git-ignored config or GitHub secrets), "
            "re-stage, then commit."
        )
    return None


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    command = (payload.get("tool_input") or {}).get("command") or ""
    message = check(command, payload.get("cwd") or ".")
    if message:
        print(message, file=sys.stderr)
        return 2
    if payload.get("tool_name") != "Bash" and NEEDS_CONFIRMATION.search(command):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": "Outward-facing command (push, repo, PR, workflow or "
                                        "secret): Gabriel confirms each one.",
        }}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
