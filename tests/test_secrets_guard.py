"""RR-15: credential shapes in the tracked tree or reachable history fail the suite.

The release audit left the secrets scan unverified: no test or CI step looked for a credential in
the tree, and history was never checked. This guard walks every file `git ls-files` returns and
every reachable commit for provider token shapes and quoted credential assignments, with the same
placeholder, expression, path and digit rules the ship guard uses so names and docs do not cry
wolf. A finding names the file, line and rule, never the matched value.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TOKEN_SHAPES = {
    "aws-access-key": "AK" + "IA[0-9A-Z]{16}",
    "github-token": "ghp" + "_[A-Za-z0-9]{30,}",
    "github-pat": r"github_pat_[A-Za-z0-9_]{30,}",
    "slack-token": r"xox[baprs]-[A-Za-z0-9-]{10,}",
    "openai-key": "s" + "k-[A-Za-z0-9]{20,}",
    "google-api-key": "AI" + "za[0-9A-Za-z_-]{35}",
    "private-key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
}
TOKEN_RES = {name: re.compile(shape) for name, shape in TOKEN_SHAPES.items()}
ASSIGNMENT = re.compile(r"""(?i)(password|secret|api_key|token)[A-Za-z0-9_]*\s*[:=]\s*['"]([^'"]{8,})['"]""")
PLACEHOLDER = re.compile(r"^(<|\(|\{|\$\{|replace_with_|change_me|your_)", re.IGNORECASE)
EXPRESSION = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*[.(\[]")
SLASH = re.compile(r"^[/\\]")
DIGIT = re.compile(r"[0-9]")


def credential_in(line: str) -> list[str]:
    """The rules one line breaks, named without repeating the value."""
    found = [name for name, pattern in TOKEN_RES.items() if pattern.search(line)]
    for match in ASSIGNMENT.finditer(line):
        value = match.group(2)
        if len(value) < 8 or not DIGIT.search(value):
            continue
        if PLACEHOLDER.match(value) or EXPRESSION.match(value) or SLASH.match(value):
            continue
        found.append(f"quoted {match.group(1).lower()} assignment")
    return found


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def tracked_files(root: Path = ROOT) -> list[Path]:
    proc = git("ls-files", "-z") if root == ROOT else subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, f"git ls-files did not answer: {proc.stderr.strip()}"
    return [root / rel for rel in proc.stdout.split("\0") if rel]


def scan_file(path: Path, shown: str | None = None) -> list[str]:
    data = path.read_bytes()
    if b"\0" in data[:8000]:
        return []
    text = data.decode("utf-8", "replace")
    label = shown or path.name
    findings: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        for what in credential_in(line):
            findings.append(f"{label}:{number}: {what}")
    return findings


def scan_tree(root: Path = ROOT) -> list[str]:
    findings: list[str] = []
    for path in tracked_files(root):
        findings.extend(scan_file(path, path.relative_to(root).as_posix()))
    return findings


def token_shapes_in_history() -> tuple[list[str], list[str]]:
    combined = "|".join(f"({shape})" for shape in TOKEN_SHAPES.values())
    commits = git("log", "--all", "--format=%H", "-G", combined)
    assert commits.returncode == 0, f"git log did not answer: {commits.stderr.strip()}"
    messages = git("log", "--all", "--format=%B")
    assert messages.returncode == 0, f"git log did not answer: {messages.stderr.strip()}"
    message_hits = [
        line.strip()[:80]
        for line in messages.stdout.splitlines()
        if any(pattern.search(line) for pattern in TOKEN_RES.values())
    ]
    return [sha for sha in commits.stdout.split() if sha], message_hits


def assignment(name: str, value: str) -> str:
    return f'{name} = "{value}"'


def test_the_tracked_tree_carries_no_credential() -> None:
    findings = scan_tree()
    assert findings == [], "credential-shaped line(s) in the tree:\n" + "\n".join(findings)


def test_history_carries_no_provider_token() -> None:
    commits, messages = token_shapes_in_history()
    assert commits == [], f"commit(s) introduced a provider token shape: {commits}"
    assert messages == [], f"commit message carries a provider token shape: {messages}"


def test_a_planted_provider_token_is_found_without_its_value(tmp_path: Path) -> None:
    aws_key = "AK" + "IA" + "IOSFODNN7EXAMPLE"
    github_token = "ghp" + "_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
    key_header = "-----BEGIN RSA " + "PRIVATE KEY-----"
    planted = tmp_path / "leak.txt"
    planted.write_text(f"{aws_key}\n{github_token}\n{key_header}\n", encoding="utf-8")

    findings = scan_file(planted)

    assert len(findings) == 3, findings
    assert any("aws-access-key" in finding for finding in findings)
    assert any("github-token" in finding for finding in findings)
    assert any("private-key" in finding for finding in findings)
    assert aws_key not in "\n".join(findings)
    assert github_token not in "\n".join(findings)


def test_a_planted_assignment_is_found_and_benign_lines_are_not() -> None:
    planted = assignment("password", "Hunter2" + "-pass")
    assert credential_in(planted) == ["quoted password assignment"]
    assert credential_in(assignment("api_key", "replace_with_" + "1234")) == []
    assert credential_in(assignment("token", "loader(" + "123456)")) == []
    assert credential_in(assignment("TOKEN_KEY", "houndmind.token")) == []
    assert credential_in(assignment("secret", "/etc/hostname123")) == []
