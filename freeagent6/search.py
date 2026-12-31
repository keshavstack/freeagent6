"""Offline codebase search: the agent's grep, without a shell.

Read-only, project-root sandboxed, secret-bearing files are never read
(same rule as the repo map), results are capped so a broad pattern cannot
flood a small model's context.
"""
from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import Any

from .repomap import SKIP_DIRS, _is_secret_file

MAX_FILE_BYTES = 512_000
DEFAULT_MAX_RESULTS = 100


def search_code(pattern: str, root: str | Path = ".",
                glob: str | None = None, regex: bool = False,
                ignore_case: bool = False,
                max_results: int = DEFAULT_MAX_RESULTS) -> dict[str, Any]:
    """Search text files under ``root`` for ``pattern``.

    Returns {pattern, matches: [{path, line, text}], truncated, files_scanned}.
    Raises ValueError for an empty pattern or invalid regex.
    """
    if not pattern:
        raise ValueError("search pattern must not be empty")
    if max_results < 1:
        raise ValueError("max_results must be >= 1")
    flags = re.IGNORECASE if ignore_case else 0
    try:
        rx = re.compile(pattern if regex else re.escape(pattern), flags)
    except re.error as e:
        raise ValueError(f"invalid regex {pattern!r}: {e}") from e
    root = Path(root).resolve()
    matches: list[dict[str, Any]] = []
    scanned = 0
    truncated = False
    for path in sorted(root.rglob("*")):
        if truncated:
            break
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS or part.startswith(".freeagent6")
               for part in rel.parts[:-1]):
            continue
        if _is_secret_file(path):
            continue
        if glob and not (fnmatch.fnmatch(str(rel), glob)
                         or fnmatch.fnmatch(path.name, glob)):
            continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:8192]:
            continue  # binary
        scanned += 1
        for lineno, line in enumerate(
                raw.decode("utf-8", errors="replace").splitlines(), 1):
            if rx.search(line):
                matches.append({"path": str(rel), "line": lineno,
                                "text": line.strip()[:300]})
                if len(matches) >= max_results:
                    truncated = True
                    break
    return {"pattern": pattern, "matches": matches,
            "truncated": truncated, "files_scanned": scanned}


def render_search_text(result: dict[str, Any]) -> str:
    lines = [f"{m['path']}:{m['line']}: {m['text']}"
             for m in result["matches"]]
    if not lines:
        lines = [f"no matches for {result['pattern']!r} "
                 f"({result['files_scanned']} file(s) scanned)"]
    if result["truncated"]:
        lines.append(f"... truncated at {len(result['matches'])} matches; "
                     "narrow the pattern or use --glob")
    return "\n".join(lines)
