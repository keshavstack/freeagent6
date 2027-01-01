"""Offline project tools: TODO scan, changelog, repo stats, and
the pre-commit ``check`` gate.

Everything here is deterministic and local: no provider, no network,
no API key. That is deliberate -- these are the commands you run in CI,
in a git hook, or on a plane, and they must behave identically every
time. Stdlib only.
"""
from __future__ import annotations

import fnmatch
import math
import os
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .secrets import scan_tree

# --- todo -----------------------------------------------------------------

MARKERS = ("TODO", "FIXME", "HACK", "XXX")
_MARKER_RE = re.compile(
    r"\b(" + "|".join(MARKERS) + r")\b\s*(?:\(([^)]*)\))?\s*:?[ \t]*")

TODO_SKIP_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv",
    "dist", "build", ".mypy_cache", ".ruff_cache", ".pytest_cache",
    ".tox", "htmlcov", "target", ".freeagent6",
}
TODO_MAX_BYTES = 1_000_000
# In code files a marker only counts inside a comment. Without this,
# any tool that *talks about* TODO/FIXME (help text, test fixtures,
# this scanner's own source) reports itself -- the fastest way to
# teach users to ignore the output. Prose files (.md/.txt/...) keep
# counting bare markers, where "TODO: ..." is the natural form.
_CODE_EXT = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".go", ".rs",
    ".java", ".kt", ".swift", ".c", ".h", ".cpp", ".cc", ".hpp", ".cs",
    ".rb", ".php", ".sh", ".bash", ".zsh", ".lua", ".pl", ".scala",
    ".hs", ".ex", ".erl", ".clj", ".vue", ".svelte", ".css", ".scss",
    ".sql", ".tf",
}
_COMMENT_STARTS = ("#", "//", "/*", "*", "<!--", "--", ";", "%")


def _scan_file(path: Path, rel: str, max_bytes: int) -> list[dict[str, Any]]:
    try:
        if path.stat().st_size > max_bytes:
            return []
        raw = path.read_bytes()
    except OSError:
        return []
    if b"\x00" in raw[:8192]:  # binary
        return []
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return []
    code = path.suffix.lower() in _CODE_EXT
    items: list[dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        matches = [m for m in _MARKER_RE.finditer(line)
                   if not code or any(
                       start in line[:m.start()]
                       for start in _COMMENT_STARTS)]
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) \
                else len(line)
            items.append({
                "file": rel,
                "line": lineno,
                "marker": match.group(1),
                "owner": (match.group(2) or "").strip() or None,
                "text": line[match.end():end].strip(" \t,;"),
            })
    return items


def _excluded(rel: str, patterns: Iterable[str]) -> bool:
    """True when a relative path matches an --exclude glob.

    Patterns match the whole relative path (``docs/*``) or any single
    path component (``*.md``, ``vendor``), because that is how people
    actually write excludes on a command line.
    """
    parts = Path(rel).parts
    return any(fnmatch.fnmatch(rel, pat)
               or any(fnmatch.fnmatch(part, pat) for part in parts)
               for pat in patterns)


def scan_todos(root: str | Path = ".",
               max_bytes: int = TODO_MAX_BYTES,
               markers: Iterable[str] | None = None,
               owner: str | None = None,
               exclude: Iterable[str] = ()) -> dict[str, Any]:
    """Find TODO/FIXME/HACK/XXX markers under ``root`` (file or directory).

    Skips VCS/dependency/cache directories, symlinks, binary files, and
    files larger than ``max_bytes``. Raises ValueError for a missing path
    so a typo can never look like a clean tree.

    ``markers`` keeps only those marker kinds (case-insensitive);
    ``owner`` keeps only markers tagged with a matching owner, e.g.
    ``TODO(alice)``; ``exclude`` drops paths matching any glob. Counts
    always describe the items actually returned, and the active filters
    are echoed back so JSON consumers can tell a filtered scan from a
    clean tree.
    """
    wanted: set[str] | None = None
    if markers:
        wanted = {str(m).upper() for m in markers}
        unknown = wanted - set(MARKERS)
        if unknown:
            raise ValueError(
                f"unknown marker(s): {', '.join(sorted(unknown))}; "
                f"choose from {', '.join(MARKERS)}")
    patterns = list(exclude)
    root = Path(root)
    if not root.exists():
        raise ValueError(f"no such path: {root}")
    items: list[dict[str, Any]] = []
    if root.is_file():
        items = _scan_file(root, str(root), max_bytes)
    else:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in TODO_SKIP_DIRS
                and not (Path(dirpath) / d).is_symlink())
            for name in sorted(filenames):
                path = Path(dirpath) / name
                if path.is_symlink() or not path.is_file():
                    continue
                rel = str(path.relative_to(root))
                if _excluded(rel, patterns):
                    continue
                items.extend(_scan_file(path, rel, max_bytes))
    if wanted is not None:
        items = [i for i in items if i["marker"] in wanted]
    if owner:
        needle = owner.lower()
        items = [i for i in items
                 if i["owner"] and needle in i["owner"].lower()]
    items.sort(key=lambda i: (i["file"], i["line"]))  # stable: keeps in-line order
    counts = {m: sum(1 for i in items if i["marker"] == m) for m in MARKERS}
    return {"root": str(root), "total": len(items), "counts": counts,
            "items": items,
            "filters": {"markers": sorted(wanted) if wanted else None,
                        "owner": owner, "exclude": patterns}}


def render_todos_markdown(result: dict[str, Any]) -> str:
    """Markers as a Markdown checklist grouped by file.

    Made for pasting into an issue or PR description when you are
    planning a cleanup pass: one checkbox per marker, owner kept.
    """
    items = result["items"]
    if not items:
        return "No TODO/FIXME/HACK/XXX markers found.\n"
    lines = [f"## Markers ({result['total']})", ""]
    current: str | None = None
    for item in items:
        if item["file"] != current:
            current = item["file"]
            lines += [f"### `{current}`", ""]
        owner = f" ({item['owner']})" if item["owner"] else ""
        text = f": {item['text']}" if item["text"] else ""
        lines.append(f"- [ ] line {item['line']} — "
                     f"{item['marker']}{owner}{text}")
    return "\n".join(lines) + "\n"


# --- changelog ------------------------------------------------------------

# Conventional-commit type -> release-notes heading, in display order.
CHANGELOG_GROUPS: list[tuple[str, str]] = [
    ("feat", "Features"),
    ("fix", "Bug Fixes"),
    ("perf", "Performance"),
    ("refactor", "Refactoring"),
    ("docs", "Documentation"),
    ("test", "Tests"),
    ("build", "Build"),
    ("ci", "Continuous Integration"),
    ("style", "Style"),
    ("chore", "Chores"),
    ("revert", "Reverts"),
]
_CONVENTIONAL_RE = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(?:\(([^)]+)\))?(!)?:\s*(.+)$")


def parse_commit(subject: str) -> dict[str, Any]:
    """Parse one commit subject into type/scope/breaking/description."""
    match = _CONVENTIONAL_RE.match(subject.strip())
    if not match:
        return {"type": "other", "scope": None, "breaking": False,
                "description": subject.strip()}
    return {"type": match.group(1), "scope": match.group(2),
            "breaking": bool(match.group(3)),
            "description": match.group(4).strip()}


def group_commits(commits: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group parsed commits by type, breaking changes first."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for commit in commits:
        if commit.get("breaking"):
            groups.setdefault("breaking", []).append(commit)
        groups.setdefault(str(commit["type"]), []).append(commit)
    ordered: dict[str, list[dict[str, Any]]] = {}
    if "breaking" in groups:
        ordered["breaking"] = groups.pop("breaking")
    for kind, _heading in CHANGELOG_GROUPS:
        if kind in groups:
            ordered[kind] = groups.pop(kind)
    ordered.update(groups)  # "other" (and anything unexpected) last
    return ordered


def render_changelog(commits: list[dict[str, Any]],
                     since: str | None = None,
                     include_sha: bool = True) -> str:
    """Markdown release notes grouped by conventional-commit type."""
    title = f"## Changes since {since}" if since else "## Unreleased"
    if not commits:
        return f"{title}\n\nNo changes.\n"
    headings = dict(CHANGELOG_GROUPS)
    headings["breaking"] = "Breaking Changes"
    headings["other"] = "Other Changes"
    lines = [title, ""]
    for kind, group in group_commits(commits).items():
        lines.append(f"### {headings.get(kind, kind.title())}")
        lines.append("")
        for commit in group:
            scope = f"**{commit['scope']}:** " if commit.get("scope") else ""
            sha = (f" ({str(commit['sha'])[:7]})"
                   if include_sha and commit.get("sha") else "")
            lines.append(f"- {scope}{commit['description']}{sha}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def git_commits(root: str | Path = ".",
                since: str | None = None,
                limit: int | None = None) -> list[dict[str, Any]]:
    """Commits from ``git log`` (``since..HEAD``, else all), newest first.

    ``limit`` caps the result at the newest N commits -- handy for a
    "recent changes" note in a repo whose full history is years long.
    """
    if limit is not None and limit < 1:
        raise ValueError("--limit must be >= 1")
    if since is not None and (
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/~^:@{}+-]*", since)
            or ".." in since or since.endswith(("/", "."))):
        # `since` becomes a git-log argument: "--output=/tmp/x" used
        # to be parsed by git as an option and write a file. Only a
        # plain ref (tag/branch/sha, optionally with ~ ^ @{} suffixes)
        # is accepted.
        raise ValueError(
            f"invalid --since ref {since!r}: use a tag, branch, or "
            "commit sha (no leading '-', spaces, or '..')")
    rev = f"{since}..HEAD" if since else "HEAD"
    args = ["git", "log", "--no-merges", "--date=short",
            "--pretty=format:%H%x1f%s%x1f%ad"]
    if limit is not None:
        args.append(f"--max-count={limit}")
    args.append(rev)
    try:
        proc = subprocess.run(args, cwd=root, capture_output=True,
                              text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"could not run git log: {e}") from e
    if proc.returncode != 0:
        detail = proc.stderr.strip()[:300]
        if since:
            raise ValueError(
                f"git log failed for --since {since!r} "
                f"(unknown tag/ref?): {detail or proc.returncode}")
        raise ValueError(
            "git log failed (is this a git repository with commits?): "
            + (detail or f"exit {proc.returncode}"))
    commits: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        if not line.strip():
            continue
        sha, _, rest = line.partition("\x1f")
        subject, _, date = rest.partition("\x1f")
        commits.append({"sha": sha, "subject": subject, "date": date,
                        **parse_commit(subject)})
    return commits


def generate_changelog(root: str | Path = ".",
                       since: str | None = None,
                       limit: int | None = None,
                       include_sha: bool = True) -> dict[str, Any]:
    """Release-notes payload: grouped commits plus rendered markdown."""
    commits = git_commits(root, since=since, limit=limit)
    return {
        "since": since,
        "limit": limit,
        "total": len(commits),
        "groups": group_commits(commits),
        "commits": commits,
        "markdown": render_changelog(commits, since=since,
                                     include_sha=include_sha),
    }


# --- check ----------------------------------------------------------------
# One gate to run before committing. Each check reports pass/warn/fail;
# only "fail" makes the command exit non-zero, so warnings (a stray
# FIXME, a 6 MB file you probably did not mean to add) stay visible
# without blocking work in progress. --strict promotes FIXME to fail
# for CI. Secret findings always fail: that is the whole point.

LARGE_FILE_BYTES = 5_000_000


def _large_files(root: Path, threshold: float) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if root.is_file():
        candidates = [(root, str(root))]
    else:
        candidates = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in TODO_SKIP_DIRS
                and not (Path(dirpath) / d).is_symlink())
            for name in sorted(filenames):
                path = Path(dirpath) / name
                if path.is_symlink() or not path.is_file():
                    continue
                candidates.append((path, str(path.relative_to(root))))
    for path, rel in candidates:
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size > threshold:
            found.append({"file": rel, "bytes": size})
    return sorted(found, key=lambda f: -f["bytes"])


def run_checks(root: str | Path = ".", strict: bool = False,
               large_file_bytes: float = LARGE_FILE_BYTES) -> dict[str, Any]:
    """Pre-commit gate: secrets, FIXME markers, oversized files.

    Returns ``{"ok": bool, "checks": [...]}`` where each check has a
    name, a pass/warn/fail status, a one-line detail a human can act
    on, and the raw items. Raises ValueError for a missing path or a
    non-positive/non-finite size threshold. The threshold is a float
    so a tiny ``--max-file-mb`` (1e-9) means a tiny threshold instead
    of truncating to 0 bytes.
    """
    if isinstance(large_file_bytes, bool) \
            or not math.isfinite(large_file_bytes) \
            or large_file_bytes <= 0:
        raise ValueError("--max-file-mb must be a finite number > 0")
    root = Path(root)
    if not root.exists():
        raise ValueError(f"no such path: {root}")
    secrets = scan_tree(root)
    todos = scan_todos(root)
    # Prose mentioning FIXME (docs, changelog, this file's own help
    # text in Markdown) is not a code marker; gating on it would make
    # `check` cry wolf on every documented project. `todo` still
    # lists those when asked directly.
    prose = {".md", ".rst", ".txt"}
    fixmes = [i for i in todos["items"] if i["marker"] == "FIXME"
              and Path(i["file"]).suffix.lower() not in prose]
    large = _large_files(root, large_file_bytes)
    checks: list[dict[str, Any]] = [
        {"name": "secrets",
         "status": "fail" if secrets else "pass",
         "detail": (f"{len(secrets)} possible secret(s) found -- "
                    "remove them and rotate anything real"
                    if secrets else "no API keys/tokens/.env files found"),
         "items": secrets},
        {"name": "fixme",
         "status": ("fail" if strict else "warn") if fixmes else "pass",
         "detail": (f"{len(fixmes)} FIXME marker(s)"
                    + (" (strict: failing)" if strict else
                       " -- fix or downgrade to TODO before release")
                    if fixmes else "no FIXME markers"),
         "items": fixmes},
        {"name": "large-files",
         "status": "warn" if large else "pass",
         "detail": (f"{len(large)} file(s) over "
                    f"{large_file_bytes / 1_000_000:g} MB -- committed "
                    "binaries bloat every clone; use Git LFS or ignore"
                    if large else
                    f"no files over {large_file_bytes / 1_000_000:g} MB"),
         "items": large},
        {"name": "todo",
         "status": "pass",
         "detail": (f"{todos['total']} marker(s) total "
                    f"({todos['counts']['TODO']} TODO, "
                    f"{todos['counts']['HACK']} HACK, "
                    f"{todos['counts']['XXX']} XXX) -- "
                    "`freeagent6 todo` lists them"),
         "items": []},
    ]
    return {"root": str(root), "strict": strict,
            "ok": all(c["status"] != "fail" for c in checks),
            "checks": checks}



# --- stats ----------------------------------------------------------------

# Extension -> display language. Unknown text files group by extension so
# nothing is silently dropped; extensionless text is "Other".
LANGUAGES: dict[str, str] = {
    ".py": "Python", ".pyi": "Python", ".js": "JavaScript",
    ".mjs": "JavaScript", ".cjs": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".jsx": "JavaScript", ".go": "Go",
    ".rs": "Rust", ".java": "Java", ".kt": "Kotlin", ".swift": "Swift",
    ".c": "C", ".h": "C", ".cpp": "C++", ".cc": "C++", ".hpp": "C++",
    ".cs": "C#", ".rb": "Ruby", ".php": "PHP", ".sh": "Shell",
    ".bash": "Shell", ".zsh": "Shell", ".fish": "Shell",
    ".html": "HTML", ".htm": "HTML", ".css": "CSS", ".scss": "CSS",
    ".md": "Markdown", ".rst": "reStructuredText", ".txt": "Text",
    ".json": "JSON", ".toml": "TOML", ".yaml": "YAML", ".yml": "YAML",
    ".xml": "XML", ".svg": "SVG", ".sql": "SQL", ".lua": "Lua",
    ".pl": "Perl", ".r": "R", ".scala": "Scala", ".hs": "Haskell",
    ".ex": "Elixir", ".erl": "Erlang", ".clj": "Clojure",
    ".vue": "Vue", ".svelte": "Svelte", ".tf": "Terraform",
}
_SPECIAL_NAMES = {"Dockerfile": "Dockerfile", "Makefile": "Makefile",
                  "CMakeLists.txt": "CMake", "LICENSE": "Text",
                  "README": "Markdown"}
STATS_SKIP_DIRS = TODO_SKIP_DIRS | {
    ".next", ".nuxt", "vendor", ".idea", ".vscode", "coverage",
    ".eggs", "site-packages", "Pods", "DerivedData",
}
# Heuristic test-definition patterns per language family. This is an
# estimate (parametrized/generated tests are not expanded), labelled as
# such in every output.
_TEST_PATTERNS = [
    re.compile(r"^\s*(?:async\s+)?def\s+test_\w+\s*\("),          # Python
    re.compile(r"^\s*func\s+Test\w*\s*\("),                        # Go
    re.compile(r"^\s*#\[test\]"),                                  # Rust
    re.compile(r"^\s*(?:it|test|describe)\s*\("),                   # JS/TS
    re.compile(r"^\s*(?:public\s+)?void\s+[Tt]est\w*\s*\("),       # Java/C#
    re.compile(r"^\s*def\s+test_\w+"),                             # Ruby
]


def _is_test_file(rel: str) -> bool:
    parts = Path(rel).parts
    name = parts[-1].lower()
    if any(p in ("tests", "test", "__tests__", "spec") for p in parts[:-1]):
        return True
    return (name.startswith("test_") or name.endswith("_test.py")
            or name.endswith("_test.go") or ".test." in name
            or ".spec." in name or name.endswith("_spec.rb"))


def _language_for(path: Path) -> str:
    if path.name in _SPECIAL_NAMES:
        return _SPECIAL_NAMES[path.name]
    suffix = path.suffix.lower()
    if suffix in LANGUAGES:
        return LANGUAGES[suffix]
    return suffix[1:].upper() if suffix else "Other"


def repo_stats(root: str | Path = ".", top: int = 5,
               max_bytes: int = 5_000_000,
               exclude: Iterable[str] = ()) -> dict[str, Any]:
    """Offline repo statistics: files/lines by language, largest files,
    and a test-count estimate.

    Skips VCS/dependency/cache directories, symlinks, binary files, and
    files over ``max_bytes`` (counted in ``skipped_large``). ``exclude``
    drops paths matching any glob (``--exclude '*.md'`` for a code-only
    view, ``--exclude tests`` to see production size). Raises
    ValueError for a missing path or a non-positive ``top``.
    """
    if top < 1:
        raise ValueError("top must be >= 1")
    root = Path(root)
    if not root.exists():
        raise ValueError(f"no such path: {root}")
    candidates: list[tuple[Path, str]] = []
    if root.is_file():
        candidates = [(root, str(root))]
    else:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in STATS_SKIP_DIRS
                and not (Path(dirpath) / d).is_symlink())
            for name in sorted(filenames):
                path = Path(dirpath) / name
                if path.is_symlink() or not path.is_file():
                    continue
                rel = str(path.relative_to(root))
                if _excluded(rel, exclude):
                    continue
                candidates.append((path, rel))
    by_language: dict[str, dict[str, Any]] = {}
    files: list[dict[str, Any]] = []
    skipped_binary = skipped_large = 0
    test_files = test_estimate = 0
    for path, rel in candidates:
        try:
            size = path.stat().st_size
            if size > max_bytes:
                skipped_large += 1
                continue
            raw = path.read_bytes()
        except OSError:
            continue
        if b"\x00" in raw[:8192]:
            skipped_binary += 1
            continue
        text = raw.decode("utf-8", errors="replace")
        lines = text.splitlines()
        blank = sum(1 for line in lines if not line.strip())
        language = _language_for(path)
        bucket = by_language.setdefault(
            language, {"language": language, "files": 0, "lines": 0,
                       "code_lines": 0, "blank_lines": 0, "bytes": 0})
        bucket["files"] += 1
        bucket["lines"] += len(lines)
        bucket["code_lines"] += len(lines) - blank
        bucket["blank_lines"] += blank
        bucket["bytes"] += size
        files.append({"file": rel, "language": language,
                      "lines": len(lines), "bytes": size})
        if _is_test_file(rel):
            test_files += 1
            for line in lines:
                if any(pat.search(line) for pat in _TEST_PATTERNS):
                    test_estimate += 1
    languages = sorted(by_language.values(),
                       key=lambda b: (-b["lines"], b["language"]))
    largest = sorted(files, key=lambda f: (-f["lines"], -f["bytes"],
                                           f["file"]))[:top]
    return {
        "root": str(root),
        "total_files": len(files),
        "total_lines": sum(f["lines"] for f in files),
        "total_bytes": sum(f["bytes"] for f in files),
        "languages": languages,
        "largest_files": largest,
        "test_files": test_files,
        "test_count_estimate": test_estimate,
        "skipped_binary": skipped_binary,
        "skipped_large": skipped_large,
    }


def render_stats_markdown(result: dict[str, Any]) -> str:
    """Repo stats as a Markdown table, for a README or release note.

    The test count keeps its "estimate" label in every rendering --
    a heuristic must never harden into a claimed fact by being pasted
    somewhere official-looking.
    """
    lines = ["## Repository stats", "",
             f"{result['total_files']} files, "
             f"{result['total_lines']:,} lines.", "",
             "| Language | Files | Lines | Code | Share |",
             "|---|---:|---:|---:|---:|"]
    for row in result["languages"]:
        share = (100 * row["lines"] / result["total_lines"]
                 if result["total_lines"] else 0.0)
        lines.append(f"| {row['language']} | {row['files']} | "
                     f"{row['lines']:,} | {row['code_lines']:,} | "
                     f"{share:.1f}% |")
    if result["largest_files"]:
        lines += ["", "Largest files:", ""]
        lines += [f"- `{row['file']}` — {row['lines']:,} lines"
                  for row in result["largest_files"]]
    lines += ["", f"Tests: ~{result['test_count_estimate']} estimated "
              f"in {result['test_files']} test file(s) "
              "(heuristic count of test definitions)."]
    return "\n".join(lines) + "\n"
