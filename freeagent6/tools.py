"""Agent tools with confirmation gates, a project-root sandbox, and dry-run diffs."""
from __future__ import annotations

import difflib
import subprocess
from pathlib import Path
from collections.abc import Callable
from typing import Any


# Read-only commands allowed without confirmation. Everything else asks first.
SAFE_COMMANDS = {"ls", "pwd", "cat", "head", "tail", "wc", "grep", "rg", "find",
                 "git status", "git diff", "git log", "python3 --version"}
BLOCKED = ("rm -rf /", "mkfs", "dd if=", ":(){", "shutdown", "reboot")


class ToolDenied(Exception):
    pass


def _confirm_default(prompt: str) -> bool:
    try:
        return input(f"{prompt} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def unified_diff(old: str, new: str, path: str) -> str:
    return "".join(difflib.unified_diff(
        old.splitlines(True), new.splitlines(True),
        fromfile=f"a/{path}", tofile=f"b/{path}"))


class Tools:
    """Sandboxed tools. With ``dry_run=True`` nothing is written or executed:
    writes/edits return their unified diff and shell commands are only echoed."""

    def __init__(self, root: str | Path = ".",
                 confirm: Callable[[str], bool] | None = None,
                 auto_approve: bool = False,
                 dry_run: bool = False) -> None:
        self.root = Path(root).resolve()
        self.confirm = confirm or _confirm_default
        self.auto_approve = auto_approve
        self.dry_run = dry_run

    def _path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if self.root not in p.parents and p != self.root:
            raise ToolDenied(f"path escapes project root: {rel}")
        return p

    def _gate(self, what: str) -> None:
        if not self.auto_approve and not self.confirm(f"Allow {what}?"):
            raise ToolDenied(f"user declined: {what}")

    def read_file(self, path: str) -> str:
        return self._path(path).read_text(errors="replace")[:50_000]

    def list_files(self, path: str = ".") -> str:
        base = self._path(path)
        return "\n".join(sorted(str(p.relative_to(self.root))
                                for p in base.rglob("*") if p.is_file())[:500])

    def preview_write(self, path: str, content: str) -> str:
        """Unified diff of writing ``content`` to ``path``; applies nothing."""
        p = self._path(path)
        old = p.read_text(errors="replace") if p.is_file() else ""
        return unified_diff(old, content, path) or f"(no changes to {path})\n"

    def preview_edit(self, path: str, old: str, new: str) -> str:
        """Unified diff of replacing ``old`` with ``new``; applies nothing."""
        text = self._path(path).read_text(errors="replace")
        if old not in text:
            raise ToolDenied(f"edit target not found in {path}")
        return unified_diff(text, text.replace(old, new, 1), path)

    def write_file(self, path: str, content: str) -> str:
        diff = self.preview_write(path, content)
        if self.dry_run:
            return f"[dry-run] would write {path}:\n{diff}"
        self._gate(f"write {path}\n{diff[:2000]}")
        p = self._path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return f"wrote {path} ({len(content)} chars)"

    def edit_file(self, path: str, old: str, new: str) -> str:
        diff = self.preview_edit(path, old, new)
        if self.dry_run:
            return f"[dry-run] would edit {path}:\n{diff}"
        text = self._path(path).read_text(errors="replace")
        self._gate(f"edit {path}\n{diff[:2000]}")
        self._path(path).write_text(text.replace(old, new, 1))
        return f"edited {path}"

    def run_shell(self, command: str) -> str:
        if any(b in command for b in BLOCKED):
            raise ToolDenied("blocked command pattern")
        if self.dry_run:
            return f"[dry-run] would run: {command}"
        safe = any(command.strip() == s or command.strip().startswith(s + " ")
                   for s in SAFE_COMMANDS)
        if not safe:
            self._gate(f"run shell: {command}")
        proc = subprocess.run(command, shell=True, cwd=self.root,
                              capture_output=True, text=True, timeout=120)
        out = (proc.stdout + proc.stderr)[:20_000]
        return f"exit={proc.returncode}\n{out}"

    def git_diff(self) -> str:
        return self.run_shell("git diff")

    def dispatch(self, name: str, args: dict[str, Any]) -> str:
        fn: Callable[..., str] | None = {
            "read_file": self.read_file, "list_files": self.list_files,
            "write_file": self.write_file, "edit_file": self.edit_file,
            "run_shell": self.run_shell, "git_diff": self.git_diff,
            "preview_write": self.preview_write,
            "preview_edit": self.preview_edit,
        }.get(name)
        if fn is None:
            raise ToolDenied(f"unknown tool: {name}")
        return fn(**args)
