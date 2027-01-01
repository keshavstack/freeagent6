"""Project scaffolding (`freeagent6 init`) and git helpers (`commit-msg`)."""
from __future__ import annotations

import json
import re
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any

from .router import Router
from .secrets import scan_text

DEFAULT_CONFIG: dict[str, Any] = {
    "providers": ["ollama", "gemini", "groq", "openrouter"],
    "monthly_budget_usd": 0,
    "max_steps": 25,
    "profiles": {
        "offline": {"providers": ["ollama"], "monthly_budget_usd": 0},
        "free-cloud": {
            "providers": ["ollama", "gemini", "groq", "openrouter"],
            "monthly_budget_usd": 0,
        },
    },
}

AGENTS_TEMPLATE = """# Project instructions for AI coding agents

FreeAgent6 reads this file (AGENTS.md) into every session in this project.
Edit it to describe your project; keep it short and specific.

## About this project
- What it does:
- Language / stack:
- How to run it:
- How to run the tests:

## Conventions
- Code style:
- Things to never change without asking:

## Notes
- API keys belong in environment variables only, never in this repo.
"""

GITIGNORE_ENTRY = ".freeagent6/"


def init_project(root: str | Path = ".", force: bool = False) -> dict[str, Any]:
    """Create freeagent6.json + AGENTS.md and ignore local state.

    Existing files are kept unless ``force`` is set. Returns a report dict
    with ``created`` / ``skipped`` lists (relative paths).
    """
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    created: list[str] = []
    skipped: list[str] = []
    files = {
        "freeagent6.json": json.dumps(DEFAULT_CONFIG, indent=2) + "\n",
        "AGENTS.md": AGENTS_TEMPLATE,
    }
    for rel, content in files.items():
        target = root / rel
        if target.exists() and not force:
            skipped.append(rel)
            continue
        target.write_text(content)
        created.append(rel)
    gitignore = root / ".gitignore"
    existing = gitignore.read_text(errors="replace") if gitignore.is_file() else ""
    if GITIGNORE_ENTRY not in existing.splitlines():
        with gitignore.open("a") as f:
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write(GITIGNORE_ENTRY + "\n")
        created.append(".gitignore (entry added)")
    else:
        skipped.append(".gitignore")
    return {"created": created, "skipped": skipped}


def git_diff(root: str | Path = ".", staged: bool = True) -> str:
    """Unified diff of staged (default) or unstaged changes; '' if none."""
    args = ["git", "diff", "--cached"] if staged else ["git", "diff"]
    try:
        proc = subprocess.run(args, cwd=root, capture_output=True, text=True,
                              timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ValueError(f"could not run git diff: {e}") from e
    if proc.returncode != 0:
        raise ValueError(
            "git diff failed (is this a git repository?): "
            + (proc.stderr.strip()[:300] or f"exit {proc.returncode}"))
    return proc.stdout


def fallback_commit_message(diff: str) -> str:
    """Deterministic conventional-commit-style message from a diff.

    Used when no provider is available, so `commit-msg` still works at $0
    with nothing configured.
    """
    files: list[str] = []
    added = removed = 0
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            files.append(line[6:])
        elif line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    if not files:
        return "chore: update project files"
    scope = files[0].split("/")[0] if "/" in files[0] else ""
    kind = "docs" if all(f.endswith((".md", ".rst")) for f in files) \
        else "test" if all("test" in f for f in files) else "feat"
    subject_files = ", ".join(files[:3]) + (
        f" and {len(files) - 3} more" if len(files) > 3 else "")
    prefix = f"{kind}({scope})" if scope and scope not in (".",) else kind
    return (f"{prefix}: update {subject_files}\n\n"
            f"{len(files)} file(s) changed, +{added}/-{removed} lines.")


def generate_commit_message(diff: str, router: Router | None = None) -> str:
    """Ask the router for a commit message; fall back to a local heuristic."""
    if not diff.strip():
        raise ValueError("no changes to describe (stage files with `git add` "
                         "or pass --unstaged)")
    if router is not None:
        try:
            reply = router.chat([
                {"role": "system", "content":
                 "Write a Conventional Commits message for this diff. "
                 "Subject line <= 72 chars, then a blank line, then a short "
                 "body explaining why. Output only the message."},
                {"role": "user", "content": diff[:20_000]},
            ])
            text = reply.text.strip()
            if text:
                return text
        except Exception:
            pass  # any provider failure -> deterministic local fallback
    return fallback_commit_message(diff)


# --- v0.4.0: review, test runner, context files ---------------------------


_REVIEW_RULES: list[tuple[str, str, str]] = [
    (r"\b(TODO|FIXME|XXX|HACK)\b", "note", "unresolved marker left in change"),
    (r"console\.log\(|debugger\b|breakpoint\(\)", "warn",
     "debug output added"),
    (r"except\s*:\s*$|except Exception\s*:\s*pass", "warn",
     "bare/broad exception handling may hide failures"),
    (r"\beval\(|\bexec\(|shell=True|os\.system\(", "error",
     "dynamic code / shell execution — verify input is trusted"),
    (r"password\s*=|api[_-]?key\s*=|secret\s*=", "error",
     "possible hard-coded credential (use environment variables)"),
    (r"verify=False|InsecureRequestWarning", "warn",
     "TLS verification disabled"),
]


def diff_stats(diff: str) -> dict[str, Any]:
    """File/line counts for a unified diff."""
    files: list[str] = []
    added = removed = 0
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            files.append(line[6:])
        elif line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    return {"files": files, "files_changed": len(files),
            "added": added, "removed": removed}


def offline_review(diff: str) -> list[dict[str, str]]:
    """Deterministic review findings from added lines (no provider needed)."""
    findings: list[dict[str, str]] = []
    current = ""
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            if current.endswith((".env", ".pem", ".key")) or "/.env" in current:
                findings.append({"severity": "error", "file": current,
                                 "message": "secret-looking file in diff"})
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        added = line[1:]
        if ("print(" in added and not current.endswith(
                ("cli.py", "__main__.py"))):
            findings.append({"severity": "note", "file": current,
                             "message": "print() added — intended output?",
                             "line": added.strip()[:120]})
        for pattern, severity, message in _REVIEW_RULES:
            if re.search(pattern, added):
                findings.append({"severity": severity, "file": current,
                                 "message": message,
                                 "line": added.strip()[:120]})
        if len(added) > 200:
            findings.append({"severity": "note", "file": current,
                             "message": "very long added line (>200 chars)"})
    stats = diff_stats(diff)
    if stats["added"] > 400:
        findings.append({"severity": "note", "file": "",
                         "message": f"large change (+{stats['added']} lines); "
                                    "consider splitting"})
    test_files = [f for f in stats["files"] if "test" in f]
    code_files = [f for f in stats["files"]
                  if f.endswith((".py", ".js", ".ts", ".go", ".rs"))
                  and "test" not in f]
    if code_files and not test_files:
        findings.append({"severity": "note", "file": "",
                         "message": "code changed without test changes"})
    return findings


def review_diff(diff: str, router: Router | None = None) -> dict[str, Any]:
    """Offline findings + optional AI review through the free-first router."""
    if not diff.strip():
        raise ValueError("no changes to review (stage files with `git add` "
                         "or pass --unstaged)")
    result: dict[str, Any] = {"stats": diff_stats(diff),
                              "findings": offline_review(diff),
                              "ai_review": None}
    if router is not None:
        try:
            reply = router.chat([
                {"role": "system", "content":
                 "You are a senior code reviewer. Review this diff: bugs, "
                 "security, edge cases, missing tests. Be specific, cite "
                 "files, rank by severity, keep it brief. If it looks "
                 "good, say so plainly."},
                {"role": "user", "content": diff[:30_000]},
            ])
            if reply.text.strip():
                result["ai_review"] = reply.text.strip()
                result["provider"] = reply.provider
                result["model"] = reply.model
        except Exception:
            pass  # offline findings still stand at $0
    return result


def detect_test_command(root: str | Path = ".") -> list[str] | None:
    """Best-guess test command for a project; None if nothing recognised."""
    root = Path(root)
    if (root / "tests").is_dir() and any((root / "tests").glob("test_*.py")):
        return ["python3", "-m", "unittest", "discover", "-s", "tests"]
    if (root / "pytest.ini").is_file() or (root / "conftest.py").is_file():
        return ["python3", "-m", "pytest", "-q"]
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(errors="replace"))
        except (OSError, json.JSONDecodeError):
            data = {}
        # A package.json that is a JSON list/string is malformed, not
        # a reason to crash test detection with AttributeError.
        scripts = data.get("scripts", {}) if isinstance(data, dict) else {}
        if isinstance(scripts, dict) and "test" in scripts:
            return ["npm", "test", "--silent"]
    if (root / "Cargo.toml").is_file():
        return ["cargo", "test"]
    if (root / "go.mod").is_file():
        return ["go", "test", "./..."]
    if (root / "Makefile").is_file() and "test:" in (
            root / "Makefile").read_text(errors="replace"):
        return ["make", "test"]
    return None


def run_tests(root: str | Path = ".", command: str | None = None,
              timeout: int = 600) -> dict[str, Any]:
    """Run the project's tests; return exit code, duration, output tail."""
    if isinstance(timeout, bool) or not isinstance(timeout, int) \
            or not 1 <= timeout <= 86_400:
        # The cap also stops absurd values (999999999) from dying in
        # subprocess with OverflowError instead of a clear message.
        raise ValueError("timeout must be between 1 and 86400 seconds")
    argv = shlex.split(command) if command else detect_test_command(root)
    if not argv:
        raise ValueError("no test command detected (looked for tests/, "
                         "pytest, npm test, cargo, go, make test); "
                         "pass --command \"...\"")
    started = time.monotonic()
    try:
        proc = subprocess.run(argv, cwd=root, capture_output=True,
                              text=True, timeout=timeout)
        output = (proc.stdout or "") + (proc.stderr or "")
        return {"command": argv, "exit_code": proc.returncode,
                "passed": proc.returncode == 0,
                "duration_s": round(time.monotonic() - started, 2),
                "output_tail": "\n".join(output.splitlines()[-40:])}
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode(errors="replace") if isinstance(
            e.stdout, bytes) else (e.stdout or "")
        return {"command": argv, "exit_code": 124, "passed": False,
                "duration_s": round(time.monotonic() - started, 2),
                "output_tail": f"timed out after {timeout}s\n" + out[-2000:]}
    except OSError as e:
        raise ValueError(f"could not run {argv[0]}: {e}") from e


CONTEXT_MAX_FILES = 20
CONTEXT_MAX_BYTES = 60_000


def load_context_files(patterns: list[str],
                       root: str | Path = ".",
                       max_chars: int = CONTEXT_MAX_BYTES,
                       exclude: list[str] | None = None) -> dict[str, Any]:
    """Expand --context globs into capped file contents for the agent.

    Context is sent to a provider, so it gets the same containment
    as the tools sandbox: every matched file must resolve inside
    the project root (no ``../``, absolute paths outside, or
    symlink escapes), ``.env`` and other secret-bearing files are
    refused, and content matching the secret scanner is refused
    rather than uploaded. Each pattern must match at least one
    file, so a typo'd pattern cannot silently attach nothing
    while a later pattern masks it. ``max_chars`` is the visible
    context budget (the caller reports it and the token
    estimate); ``exclude`` globs drop matches.
    """
    import fnmatch as _fnmatch

    from .repomap import _is_secret_file

    if isinstance(max_chars, bool) or not isinstance(max_chars, int) \
            or max_chars < 1:
        raise ValueError("--context-max-chars must be >= 1")
    # The hard cap still applies however large a budget is asked for.
    max_chars = min(max_chars, CONTEXT_MAX_BYTES)
    root_resolved = Path(root).resolve()
    seen: list[Path] = []  # resolved paths, deduped, in match order
    for pattern in patterns:
        if any(c in pattern for c in "*?["):
            pattern_path = Path(pattern)
            if pattern_path.is_absolute():
                anchor = Path(pattern_path.anchor)
                matches = sorted(anchor.glob(
                    str(pattern_path.relative_to(anchor))))
            else:
                matches = sorted(Path(root).glob(pattern))
        else:
            matches = [Path(root) / pattern]
        matched_files = 0
        for match in matches:
            if not match.is_file():
                continue
            matched_files += 1
            resolved = match.resolve()
            if not resolved.is_relative_to(root_resolved):
                raise ValueError(
                    f"--context file {match} resolves outside the "
                    f"project root ({root_resolved}); refusing to "
                    "attach files from outside the project")
            for name in {match.name, resolved.name}:
                if name == ".env" or (name.startswith(".env.")
                                      and name != ".env.example"):
                    raise ValueError(
                        f"--context refuses env file {match}: secrets "
                        "must never be sent to a provider "
                        "(.env.example is allowed)")
            if resolved not in seen:
                seen.append(resolved)
        if not matched_files:
            raise ValueError(
                f"no files matched --context pattern {pattern!r}")
    if exclude:
        seen = [p for p in seen if not any(
            _fnmatch.fnmatch(str(p.relative_to(root_resolved)), pat)
            or _fnmatch.fnmatch(p.name, pat) for pat in exclude)]
    secret = [str(p.relative_to(root_resolved)) for p in seen
              if _is_secret_file(p)]
    if secret:
        raise ValueError(
            "refusing to attach secret-bearing file(s) as context: "
            + ", ".join(secret)
            + " (keys belong in the environment, never in a prompt)")
    if patterns and not seen:
        raise ValueError("no files matched --context pattern(s): "
                         + ", ".join(patterns))
    chunks: list[str] = []
    total = 0
    used: list[str] = []
    truncated = False
    for path in seen:
        if len(used) >= CONTEXT_MAX_FILES or total >= max_chars:
            truncated = truncated or len(seen) > len(used)
            break
        # Read at most the budget from disk; never load a huge file
        # whole just to truncate it afterwards.
        with path.open("rb") as f:
            raw = f.read(max_chars)
        text = raw.decode("utf-8", errors="replace")
        rel = str(path.relative_to(root_resolved))
        findings = scan_text(text, rel)
        if findings:
            raise ValueError(
                f"--context refuses {rel}: content matches the secret "
                f"scanner ({ '; '.join(findings)}); remove the secret "
                "or do not attach this file")
        if total + len(text) > max_chars:
            text = text[:max(0, max_chars - total)]
            truncated = True
        if not text:
            continue  # an empty file is skipped, not a stop sign
        chunks.append(f"--- {rel} ---\n{text}")
        used.append(rel)
        total += len(text)
        if total >= max_chars:
            truncated = truncated or len(seen) > len(used)
            break
    return {"files": used, "chars": total,
            "estimated_tokens": max(1, (total + 3) // 4) if total else 0,
            "truncated": truncated,
            "text": "\n\n".join(chunks)}
