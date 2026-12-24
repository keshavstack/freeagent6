"""Project scaffolding (`freeagent6 init`) and git helpers (`commit-msg`)."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .router import Router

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
