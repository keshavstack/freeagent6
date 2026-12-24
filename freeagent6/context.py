"""Project context: .gitignore-aware file index (no external deps)."""
from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".freeagent6"}
TEXT_EXT = {".py", ".js", ".ts", ".tsx", ".md", ".txt", ".json", ".toml", ".yaml",
            ".yml", ".html", ".css", ".rs", ".go", ".java", ".c", ".cpp", ".h", ".sh"}


def _ignore_patterns(root: Path) -> list[str]:
    pats: list[str] = []
    gi = root / ".gitignore"
    if gi.is_file():
        for line in gi.read_text(errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                pats.append(line.rstrip("/"))
    return pats


def _ignored(rel: str, pats: list[str]) -> bool:
    parts = rel.split("/")
    return any(fnmatch.fnmatch(rel, p) or fnmatch.fnmatch(rel, p + "/*") or
               any(fnmatch.fnmatch(part, p) for part in parts) for p in pats)


def index_project(root: str | Path = ".", max_files: int = 200) -> list[str]:
    root = Path(root).resolve()
    pats = _ignore_patterns(root)
    out: list[str] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file() or any(d in p.parts for d in SKIP_DIRS):
            continue
        rel = str(p.relative_to(root))
        if _ignored(rel, pats) or p.suffix not in TEXT_EXT:
            continue
        out.append(rel)
        if len(out) >= max_files:
            break
    return out


def context_summary(root: str | Path = ".") -> str:
    files = index_project(root)
    lines = [f"Project files ({len(files)}):"] + [f"  {f}" for f in files[:100]]
    try:
        diff = subprocess.run(["git", "diff", "--stat"], cwd=root, capture_output=True,
                              text=True, timeout=10).stdout.strip()
        if diff:
            lines += ["", "Uncommitted changes:", diff[:2000]]
    except Exception:
        pass
    return "\n".join(lines)
