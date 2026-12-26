"""Secret scanner: find API keys/tokens before they reach git. Stdlib only."""
from __future__ import annotations

import re
from pathlib import Path

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("anthropic-key", re.compile(r"sk-ant-[A-Za-z0-9\-_]{20,}")),
    ("openai-key", re.compile(r"sk-(?:proj-)?[A-Za-z0-9\-_]{32,}")),
    ("github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("github-pat", re.compile(r"github_pat_[A-Za-z0-9_]{40,}")),
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("google-api-key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("slack-token", re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}")),
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("generic-secret", re.compile(
        r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9\-_./+]{16,}['\"]")),
]
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}
PLACEHOLDERS = ("your-", "your_", "placeholder", "example", "xxxx", "changeme", "<")


def scan_text(text: str, where: str = "<text>") -> list[str]:
    findings: list[str] = []
    for i, line in enumerate(text.splitlines(), 1):
        if any(p in line.lower() for p in PLACEHOLDERS):
            continue
        for name, pat in PATTERNS:
            if pat.search(line):
                findings.append(f"{where}:{i}: possible {name}")
    return findings


def scan_tree(root: str | Path = ".") -> list[str]:
    root = Path(root)
    if not root.exists():
        # A typo'd path must never report "clean".
        raise ValueError(f"no such path: {root}")
    findings: list[str] = []
    paths = [root] if root.is_file() else sorted(root.rglob("*"))
    for p in paths:
        if not p.is_file() or any(d in p.parts for d in SKIP_DIRS):
            continue
        if p.name == ".env" or (p.name.startswith(".env.") and p.name != ".env.example"):
            findings.append(f"{p}: env file must never be committed")
            continue
        try:
            text = p.read_text(errors="strict")
        except (UnicodeDecodeError, OSError):
            continue
        findings += scan_text(text, str(p))
    return findings
