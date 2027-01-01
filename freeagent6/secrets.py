"""Secret scanner: find API keys/tokens before they reach git. Stdlib only.

Patterns are ordered most-specific first; a line reports only its
first (most specific) match, so one leaked key is one finding, not
three. A line carrying ``freeagent6:allow-secret`` is skipped — the
explicit, greppable escape hatch for obviously-fake fixtures and
documentation examples. It is per-line on purpose: there is no
file-wide or config-wide allowlist to hide a real leak behind.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("anthropic-key", re.compile(r"sk-ant-[A-Za-z0-9\-_]{20,}")),
    ("openrouter-key", re.compile(r"sk-or-(?:v1-)?[A-Za-z0-9\-_]{32,}")),
    ("openai-key", re.compile(r"sk-(?:proj-)?[A-Za-z0-9\-_]{32,}")),
    ("groq-key", re.compile(r"gsk_[A-Za-z0-9]{32,}")),
    ("github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("github-pat", re.compile(r"github_pat_[A-Za-z0-9_]{40,}")),
    ("gitlab-token", re.compile(r"glpat-[A-Za-z0-9\-_]{20,}")),
    ("aws-access-key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("google-api-key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("slack-token", re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}")),
    ("slack-webhook", re.compile(
        r"https://hooks\.slack\.com/services/T[A-Za-z0-9/]{20,}")),
    ("discord-webhook", re.compile(
        r"https://(?:discord|discordapp)\.com/api/webhooks/\d+/"
        r"[A-Za-z0-9\-_]{40,}")),
    ("stripe-key", re.compile(r"[sr]k_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("npm-token", re.compile(r"npm_[A-Za-z0-9]{36,}")),
    ("pypi-token", re.compile(r"pypi-[A-Za-z0-9\-_]{50,}")),
    ("huggingface-token", re.compile(r"hf_[A-Za-z0-9]{30,}")),
    ("jwt", re.compile(
        r"eyJ[A-Za-z0-9\-_]{10,}\.eyJ[A-Za-z0-9\-_]{10,}\."
        r"[A-Za-z0-9\-_]{10,}")),
    ("private-key", re.compile(
        r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?"
        r"PRIVATE KEY(?: BLOCK)?-----")),
    ("url-credentials", re.compile(
        r"[a-z][a-z0-9+.-]*://[^/\s:@]+:[^/\s:@]{4,}@")),
    ("generic-secret", re.compile(
        r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][A-Za-z0-9\-_./+]{16,}['\"]")),
]
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}
PLACEHOLDERS = ("your-", "your_", "placeholder", "example", "xxxx", "changeme", "<")
ALLOW_MARKER = "freeagent6:allow-secret"


def scan_text(text: str, where: str = "<text>") -> list[str]:
    findings: list[str] = []
    for i, line in enumerate(text.splitlines(), 1):
        if ALLOW_MARKER in line:
            continue
        placeholder = any(p in line.lower() for p in PLACEHOLDERS)
        for name, pat in PATTERNS:
            # The placeholder heuristic only excuses the generic
            # pattern ("api_key = 'your-key-here'"). A high-confidence
            # match (a real-shaped anthropic/github/aws key) is a
            # finding even on a line that also says "example" --
            # otherwise one word whitelists a leaked key.
            if placeholder and name == "generic-secret":
                continue
            if pat.search(line):
                findings.append(f"{where}:{i}: possible {name}")
                break  # most specific match only; one leak, one finding
    return findings


def _scan_file(path: Path) -> list[str]:
    if path.name == ".env" or (path.name.startswith(".env.")
                               and path.name != ".env.example"):
        return [f"{path}: env file must never be committed"]
    try:
        # errors="replace": a key in a file with invalid UTF-8 bytes
        # elsewhere must still be found, not skipped as clean.
        text = path.read_text(errors="replace")
    except OSError:
        return []
    return scan_text(text, str(path))


def scan_tree(root: str | Path = ".") -> list[str]:
    root = Path(root)
    if not root.exists():
        # A typo'd path must never report "clean".
        raise ValueError(f"no such path: {root}")
    if root.is_file():
        return _scan_file(root)
    if not root.is_dir():
        # FIFO/socket/device: exists, but there is nothing scannable;
        # reporting "clean" would be a lie (and opening it could block).
        raise ValueError(f"not a file or directory: {root}")
    findings: list[str] = []
    # Follow symlinked directories (a secret behind a symlink is still
    # a secret in the tree), with a visited-realpath guard so symlink
    # cycles terminate and the same directory is never scanned twice.
    visited: set[str] = {os.path.realpath(root)}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        kept: list[str] = []
        for name in sorted(dirnames):
            if name in SKIP_DIRS:
                continue
            real = os.path.realpath(Path(dirpath) / name)
            if real in visited:
                continue
            visited.add(real)
            kept.append(name)
        dirnames[:] = kept
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if path.is_file():  # skips FIFOs/sockets/broken symlinks
                findings += _scan_file(path)
    return findings
