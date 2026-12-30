"""Built-in prompt templates for repeatable agent tasks.

Small free/local models do noticeably better with a tight brief than
with a bare one-liner. ``freeagent6 templates`` lists the briefs;
``freeagent6 ask --template review "src/auth.py"`` wraps your task in
one. Templates never widen permissions: the confirmation gates, the
sandbox, and the $0 budget guard apply exactly as without them.
Stdlib only.
"""
from __future__ import annotations

TEMPLATES: dict[str, dict[str, str]] = {
    "review": {
        "summary": "Review code for bugs, security issues, and missing tests",
        "prompt": (
            "Review the following for correctness bugs, security issues "
            "(injection, leaked secrets, unsafe shell/file use), and "
            "missing tests. Report findings most-severe first, each with "
            "file:line and a concrete fix. Say plainly if you find "
            "nothing serious; do not invent issues to look thorough.\n\n"
            "Task: {task}"),
    },
    "tests": {
        "summary": "Write tests for existing behaviour, including edge cases",
        "prompt": (
            "Write tests for the following. Cover the happy path, edge "
            "cases (empty, boundary, invalid input), and error paths. "
            "Match the project's existing test style and framework; do "
            "not change production code unless a test exposes a real "
            "bug, and call that out separately if it does.\n\n"
            "Task: {task}"),
    },
    "explain": {
        "summary": "Explain code plainly: what, how, and what is risky",
        "prompt": (
            "Explain the following for a developer seeing it first time: "
            "what it does, its main parts, how data flows through it, "
            "and anything surprising or risky. Be concrete and brief; "
            "name real files and functions instead of speaking in "
            "generalities.\n\nTask: {task}"),
    },
    "fix": {
        "summary": "Fix a bug: reproduce first, smallest change, prove it",
        "prompt": (
            "Fix the following bug. First reproduce it (a failing test "
            "or a minimal script), then make the smallest change that "
            "fixes the root cause, then re-run the reproduction and the "
            "relevant existing tests to prove it. Explain the root "
            "cause in two sentences or fewer.\n\nTask: {task}"),
    },
    "refactor": {
        "summary": "Refactor without changing behaviour; tests prove it",
        "prompt": (
            "Refactor the following without changing observable "
            "behaviour. Keep the diff small and reviewable, preserve "
            "public names/signatures unless the task says otherwise, "
            "and run the existing tests before and after. If tests are "
            "missing for the touched code, say so before refactoring.\n\n"
            "Task: {task}"),
    },
    "docs": {
        "summary": "Write or update documentation from the actual code",
        "prompt": (
            "Write or update documentation for the following, based on "
            "the actual code — never invent flags, commands, or "
            "behaviour. Include one runnable example, keep claims "
            "honest about limits, and match the project's existing "
            "docs style.\n\nTask: {task}"),
    },
}


def list_templates() -> list[dict[str, str]]:
    """Template names + one-line summaries, alphabetical."""
    return [{"name": name, "summary": TEMPLATES[name]["summary"]}
            for name in sorted(TEMPLATES)]


def get_template(name: str) -> dict[str, str]:
    """One template by name; ValueError listing valid names if unknown."""
    key = name.strip().lower()
    if key not in TEMPLATES:
        raise ValueError(
            f"unknown template {name!r}; choose one of: "
            + ", ".join(sorted(TEMPLATES))
            + " (see `freeagent6 templates`)")
    return {"name": key, **TEMPLATES[key]}


def apply_template(name: str, task: str) -> str:
    """Wrap ``task`` in the named template's brief."""
    task = task.strip()
    if not task:
        raise ValueError("template task must not be empty")
    return get_template(name)["prompt"].format(task=task)
