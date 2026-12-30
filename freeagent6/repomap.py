"""Repo map: a compact file/symbol outline for small local models.

``freeagent6 map`` answers "what is in this repo?" in a few hundred
tokens instead of dumping whole files into context. Python symbols
come from the AST (exact); other languages use conservative line
patterns for top-level declarations. Everything is offline and
deterministic: no provider, no network, no key. Stdlib only.

Secret-bearing files are never read: ``.env*`` (except the example)
and key material are listed by name only, with no symbols, so a map
pasted into a prompt cannot carry a credential with it.
"""
from __future__ import annotations

import ast
import fnmatch
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".mypy_cache", ".ruff_cache", ".pytest_cache",
    ".tox", "htmlcov", "target", ".freeagent6", ".next", "vendor",
}
MAX_BYTES = 1_000_000
CODE_EXT = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs",
    ".java", ".kt", ".swift", ".c", ".h", ".cpp", ".cc", ".hpp", ".cs",
    ".rb", ".php", ".sh", ".bash", ".zsh", ".lua", ".scala", ".ex",
    ".erl", ".clj", ".vue", ".svelte", ".sql",
}
# Files whose contents must never be read into a map.
_SECRET_NAMES = {".env", "id_rsa", "id_ed25519", "credentials.json"}
_SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}

# Conservative top-level declaration patterns per language family.
# These intentionally miss nested/anonymous definitions: a map is an
# outline, not a parser, and a false symbol is worse than a missing one.
_PATTERNS: list[tuple[set[str], re.Pattern[str], str]] = [
    ({".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue", ".svelte"},
     re.compile(r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?"
                r"(function|class|interface|type|enum)\s+([A-Za-z_$][\w$]*)"),
     "decl"),
    ({".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx"},
     re.compile(r"^(?:export\s+)?const\s+([A-Za-z_$][\w$]*)\s*=\s*"
                r"(?:async\s*)?(?:\(|function)"),
     "function"),
    ({".go"},
     re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Za-z_]\w*)"),
     "function"),
    ({".go"},
     re.compile(r"^type\s+([A-Za-z_]\w*)\s+(struct|interface)"),
     "decl-reversed"),  # Go writes `type Name struct`
    ({".rs"},
     re.compile(r"^(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?"
                r"(fn|struct|enum|trait|impl|mod)\s+([A-Za-z_]\w*)"),
     "decl"),
    ({".java", ".kt", ".cs", ".scala", ".swift"},
     re.compile(r"^(?:public\s+|private\s+|protected\s+|internal\s+|"
                r"abstract\s+|final\s+|sealed\s+|data\s+|open\s+)*"
                r"(class|interface|enum|object|struct|protocol|record)"
                r"\s+([A-Za-z_]\w*)"),
     "decl"),
    ({".rb"},
     re.compile(r"^(class|module|def)\s+([A-Za-z_][\w.:!?]*)"),
     "decl"),
    ({".php"},
     re.compile(r"^(?:abstract\s+|final\s+)?(class|interface|trait|function)"
                r"\s+([A-Za-z_]\w*)"),
     "decl"),
    ({".sh", ".bash", ".zsh"},
     re.compile(r"^(?:function\s+)?([A-Za-z_][\w-]*)\s*\(\)\s*\{"),
     "function"),
    ({".c", ".h", ".cpp", ".cc", ".hpp"},
     re.compile(r"^(class|struct|enum|namespace)\s+([A-Za-z_]\w*)"),
     "decl"),
]


def _is_secret_file(path: Path) -> bool:
    name = path.name
    if name == ".env.example":
        return False
    return (name in _SECRET_NAMES or name.startswith(".env.")
            or path.suffix.lower() in _SECRET_SUFFIXES)


def _python_symbols(text: str) -> list[dict[str, Any]]:
    """Top-level classes/functions (and class methods) via the AST."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []  # a broken file still appears in the map, symbol-free
    out: list[dict[str, Any]] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            methods = [n.name for n in node.body
                       if isinstance(n, (ast.FunctionDef,
                                         ast.AsyncFunctionDef))]
            out.append({"kind": "class", "name": node.name,
                        "line": node.lineno, "methods": methods})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.append({"kind": "function", "name": node.name,
                        "line": node.lineno})
    return out


def _pattern_symbols(text: str, suffix: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line or line[0] in " \t":
            continue  # top-level only
        for exts, pattern, kind in _PATTERNS:
            if suffix not in exts:
                continue
            match = pattern.match(line)
            if not match:
                continue
            if kind == "decl-reversed":
                name, sym_kind = match.group(1), match.group(2)
            elif kind == "decl" and match.lastindex and match.lastindex >= 2:
                sym_kind, name = match.group(1), match.group(2)
            else:
                sym_kind, name = kind, match.group(1)
            if (name, lineno) not in seen:
                seen.add((name, lineno))
                out.append({"kind": sym_kind, "name": name, "line": lineno})
            break
    return out


def _excluded(rel: str, patterns: Iterable[str]) -> bool:
    parts = Path(rel).parts
    return any(fnmatch.fnmatch(rel, pat)
               or any(fnmatch.fnmatch(part, pat) for part in parts)
               for pat in patterns)


def repo_map(root: str | Path = ".", max_files: int = 200,
             exclude: Iterable[str] = ()) -> dict[str, Any]:
    """Compact outline of the code under ``root`` (file or directory).

    Returns per-file line counts and top-level symbols, plus a rough
    token estimate for the rendered map (chars / 4, labelled an
    estimate wherever it is shown). Skips VCS/dependency/cache dirs,
    symlinks, binary and oversized files; secret-bearing files are
    named but never read. Raises ValueError for a missing path or a
    non-positive ``max_files`` so typos never look like an empty repo.
    """
    if max_files < 1:
        raise ValueError("max_files must be >= 1")
    root_path = Path(root)
    if not root_path.exists():
        raise ValueError(f"no such path: {root}")
    patterns = list(exclude)
    if root_path.is_file():
        candidates = [root_path]
        base = root_path.parent
    else:
        base = root_path
        candidates = []
        for path in sorted(root_path.rglob("*")):
            if any(part in SKIP_DIRS for part in path.parts):
                continue
            if path.is_symlink() or not path.is_file():
                continue
            candidates.append(path)
    files: list[dict[str, Any]] = []
    skipped_large = 0
    truncated = False
    for path in candidates:
        rel = str(path.relative_to(base)) if base != path else path.name
        if _excluded(rel, patterns):
            continue
        if _is_secret_file(path):
            files.append({"file": rel, "lines": 0, "symbols": [],
                          "secret_file": True})
        elif path.suffix.lower() not in CODE_EXT:
            continue
        else:
            try:
                if path.stat().st_size > MAX_BYTES:
                    skipped_large += 1
                    continue
                raw = path.read_bytes()
            except OSError:
                continue
            if b"\x00" in raw[:8192]:
                continue  # binary wearing a code extension
            text = raw.decode("utf-8", errors="replace")
            symbols = (_python_symbols(text)
                       if path.suffix.lower() == ".py"
                       else _pattern_symbols(text, path.suffix.lower()))
            files.append({"file": rel,
                          "lines": len(text.splitlines()),
                          "symbols": symbols, "secret_file": False})
        if len(files) >= max_files:
            truncated = True
            break
    result: dict[str, Any] = {
        "root": str(root), "files": files,
        "total_files": len(files),
        "total_symbols": sum(len(f["symbols"]) for f in files),
        "total_lines": sum(f["lines"] for f in files),
        "skipped_large": skipped_large, "truncated": truncated,
        "max_files": max_files,
    }
    rendered = render_map_text(result)
    result["estimated_tokens"] = max(1, len(rendered) // 4) if files else 0
    return result


def render_map_text(result: dict[str, Any]) -> str:
    """Human/agent-readable outline: one block per file."""
    lines: list[str] = []
    for entry in result["files"]:
        if entry["secret_file"]:
            lines.append(f"{entry['file']}  (secret-bearing; not read)")
            continue
        lines.append(f"{entry['file']}  ({entry['lines']} lines)")
        for sym in entry["symbols"]:
            methods = sym.get("methods") or []
            suffix = (f"  [{', '.join(methods)}]" if methods else "")
            lines.append(f"  {sym['kind']} {sym['name']}"
                         f"  (line {sym['line']}){suffix}")
    return "\n".join(lines) + ("\n" if lines else "")


def render_map_markdown(result: dict[str, Any]) -> str:
    """Markdown outline for pasting into an issue, PR, or AGENTS.md."""
    out = [f"## Repo map — `{result['root']}`", "",
           f"{result['total_files']} file(s), "
           f"{result['total_symbols']} top-level symbol(s), "
           f"{result['total_lines']:,} lines. "
           f"Map size ~{result['estimated_tokens']} tokens (estimate).",
           ""]
    for entry in result["files"]:
        if entry["secret_file"]:
            out.append(f"- `{entry['file']}` — secret-bearing; not read")
            continue
        out.append(f"- `{entry['file']}` ({entry['lines']} lines)")
        for sym in entry["symbols"]:
            methods = sym.get("methods") or []
            suffix = (f" — methods: {', '.join(methods)}" if methods else "")
            out.append(f"  - {sym['kind']} `{sym['name']}` "
                       f"(line {sym['line']}){suffix}")
    if result["truncated"]:
        out += ["", f"_Truncated at {result['max_files']} files; "
                "raise `--max-files` or narrow with `--exclude`._"]
    return "\n".join(out) + "\n"
