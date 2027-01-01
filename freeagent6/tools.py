"""Agent tools with confirmation gates, a project-root sandbox, and dry-run diffs."""
from __future__ import annotations

import contextlib
import difflib
import re
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .checkpoints import CheckpointStore
from .search import render_search_text, search_code

# Read-only commands allowed without confirmation. Everything else asks first.
# A safe prefix alone is NOT enough: `find . -delete`, `find . -exec ... +`,
# `rg --pre ...`, and `cat ../secret` all start with a "safe" word yet delete
# files, execute commands, or read outside the sandbox. _is_safe_readonly
# therefore also rejects dangerous flags and requires every path-like
# argument to resolve inside the project root.
SAFE_COMMANDS = {"ls", "pwd", "cat", "head", "tail", "wc", "grep", "rg", "find",
                 "git status", "git diff", "git log", "python3 --version"}
BLOCKED = ("rm -rf /", "mkfs", "dd if=", ":(){", "shutdown", "reboot")
# Shell metacharacters: a "safe" read-only prefix must never smuggle a second
# command, substitution, or redirection past the confirmation gate.
# ``{``/``~+``/``~-`` count too: on shells where /bin/sh is bash they
# expand to paths the literal argument check never saw. Glob characters
# are checked per-token in _is_safe_readonly (``cat */secret.txt`` is a
# literal path inside the root until the shell expands ``*`` through a
# symlinked directory), with one exception for find pattern arguments.
SHELL_META = (";", "&", "|", ">", "<", "$", "`", "\n", "\r", "\\",
              "{", "~+", "~-")
_GLOB_CHARS = ("*", "?", "[")
# find flags whose argument is a name pattern, not a path: the shell
# expanding it (or not, when quoted) cannot make find read outside.
_FIND_PATTERN_FLAGS = ("-name", "-iname", "-path", "-ipath", "-lname",
                       "-ilname", "-regex", "-iregex", "-wholename",
                       "-iwholename")

# Flags that turn a read-only command into execution, deletion, or a write,
# per base command. Matched exactly, as ``--flag=value``, or (for the short
# ``-f`` pattern-file flag) attached: ``-fFILE``. The symlink-following
# flags (``grep -R``, ``rg -L``, ``find -L``, ``ls -L``) are here because
# recursive traversal through a symlinked directory reads outside the
# project root even though every argument on the command line is inside
# it; their short forms are also caught inside clusters (``-Rn``, ``-RL``).
_DANGEROUS_FLAGS: dict[str, tuple[str, ...]] = {
    "find": ("-exec", "-execdir", "-ok", "-okdir", "-delete",
             "-fprint", "-fprint0", "-fprintf", "-fls", "-L", "-follow"),
    "grep": ("-f", "--file", "--open-files-in-pager",
             "-R", "--dereference-recursive"),
    "rg": ("-f", "--file", "--pre", "--pre-glob", "-L", "--follow"),
    "ls": ("-L", "--dereference"),
    "wc": ("--files0-from",),
    "git": ("--output", "--ext-diff", "--textconv"),
    "head": ("--follow",),
    "tail": ("--follow",),
}

# Short flags that follow symlinks, per base command, matched anywhere in
# a cluster: grep -R (but -r is safe), rg/ls -L (but -l is safe).
_FOLLOW_CLUSTER: dict[str, str] = {"grep": "R", "rg": "L", "ls": "L"}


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
                 dry_run: bool = False,
                 checkpoints: bool = True) -> None:
        self.root = Path(root).resolve()
        self.confirm = confirm or _confirm_default
        self.auto_approve = auto_approve
        self.dry_run = dry_run
        self.checkpoints = checkpoints

    def _checkpoint(self, label: str,
                    files: list[tuple[str, str | None, str | None]]) -> None:
        """Record an undo checkpoint; never let bookkeeping break an edit."""
        if not self.checkpoints or self.dry_run:
            return
        with contextlib.suppress(OSError):
            CheckpointStore(self.root).record(label, files)

    def _path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if self.root not in p.parents and p != self.root:
            raise ToolDenied(f"path escapes project root: {rel}")
        return p

    def _gate(self, what: str) -> None:
        if not self.auto_approve and not self.confirm(f"Allow {what}?"):
            raise ToolDenied(f"user declined: {what}")

    def read_file(self, path: str) -> str:
        p = self._path(path)
        if p.is_dir():
            raise ToolDenied(f"{path} is a directory; use list_files")
        if not p.is_file():
            raise ToolDenied(f"no such file: {path}")
        return p.read_text(errors="replace")[:50_000]

    def list_files(self, path: str = ".") -> str:
        base = self._path(path)
        if not base.exists():
            raise ToolDenied(f"no such path: {path}")
        if base.is_file():
            return str(base.relative_to(self.root))
        return "\n".join(sorted(str(p.relative_to(self.root))
                                for p in base.rglob("*") if p.is_file())[:500])

    def preview_write(self, path: str, content: str) -> str:
        """Unified diff of writing ``content`` to ``path``; applies nothing."""
        p = self._path(path)
        if p.is_dir():
            raise ToolDenied(f"{path} is a directory; write to a file inside it")
        old = p.read_text(errors="replace") if p.is_file() else ""
        return unified_diff(old, content, path) or f"(no changes to {path})\n"

    def preview_edit(self, path: str, old: str, new: str) -> str:
        """Unified diff of replacing ``old`` with ``new``; applies nothing."""
        if not old:
            raise ToolDenied("edit_file 'old' must not be empty")
        p = self._path(path)
        if not p.is_file():
            raise ToolDenied(f"no such file: {path}")
        text = p.read_text(errors="replace")
        if old not in text:
            raise ToolDenied(f"edit target not found in {path}")
        return unified_diff(text, text.replace(old, new, 1), path)

    def write_file(self, path: str, content: str) -> str:
        diff = self.preview_write(path, content)
        if self.dry_run:
            return f"[dry-run] would write {path}:\n{diff}"
        self._gate(f"write {path}\n{diff[:2000]}")
        p = self._path(path)
        before = p.read_text(errors="replace") if p.is_file() else None
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        self._checkpoint(f"write {path}", [(path, before, content)])
        return f"wrote {path} ({len(content)} chars) [undo: freeagent6 undo]"

    def edit_file(self, path: str, old: str, new: str) -> str:
        diff = self.preview_edit(path, old, new)
        if self.dry_run:
            return f"[dry-run] would edit {path}:\n{diff}"
        text = self._path(path).read_text(errors="replace")
        self._gate(f"edit {path}\n{diff[:2000]}")
        after = text.replace(old, new, 1)
        self._path(path).write_text(after)
        self._checkpoint(f"edit {path}", [(path, text, after)])
        return f"edited {path} [undo: freeagent6 undo]"

    def apply_edits(self, edits: list[dict[str, Any]]) -> str:
        """Apply several write/edit operations as one transaction.

        All diffs are computed (and shown) first; if any operation fails
        validation, nothing is written. If a write fails mid-transaction,
        already-written files are rolled back to their original content
        (newly created files are removed).
        """
        if not isinstance(edits, list) or not edits:
            raise ToolDenied("apply_edits needs a non-empty list of edits")
        plan: list[tuple[Path, str, str | None, str]] = []  # path, rel, old, new
        seen: set[Path] = set()
        for i, edit in enumerate(edits):
            if not isinstance(edit, dict) or "path" not in edit:
                raise ToolDenied(f"edit #{i} must be an object with a 'path'")
            rel = str(edit["path"])
            p = self._path(rel)
            if p in seen:
                raise ToolDenied(
                    f"edit #{i} repeats {rel}; one edit per file per "
                    "transaction (combine them into a single edit)")
            seen.add(p)
            if p.is_dir():
                raise ToolDenied(f"{rel} is a directory; edit a file inside it")
            old = p.read_text(errors="replace") if p.is_file() else None
            if "content" in edit:
                new = str(edit["content"])
            elif "old" in edit and "new" in edit:
                if old is None:
                    raise ToolDenied(f"edit target file not found: {rel}")
                if not edit["old"] or str(edit["old"]) not in old:
                    raise ToolDenied(f"edit target not found in {rel}")
                new = old.replace(str(edit["old"]), str(edit["new"]), 1)
            else:
                raise ToolDenied(
                    f"edit #{i} needs either 'content' or 'old'+'new'")
            plan.append((p, rel, old, new))
        diffs = "\n".join(unified_diff(old or "", new, rel)
                          for _, rel, old, new in plan)
        if self.dry_run:
            return f"[dry-run] would apply {len(plan)} edit(s):\n{diffs}"
        self._gate(f"apply {len(plan)} edit(s)\n{diffs[:3000]}")
        written: list[tuple[Path, str | None]] = []
        try:
            for p, _rel, old, new in plan:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(new)
                written.append((p, old))
        except OSError as e:
            for p, old in reversed(written):
                try:
                    if old is None:
                        p.unlink(missing_ok=True)
                    else:
                        p.write_text(old)
                except OSError:
                    pass
            raise ToolDenied(f"transaction rolled back: {e}") from e
        self._checkpoint(
            f"apply_edits ({len(plan)} file(s))",
            [(rel, old, new) for _p, rel, old, new in plan])
        return ("applied edits: " + ", ".join(rel for _, rel, _, _ in plan)
                + " [undo: freeagent6 undo]")

    def _arg_inside_root(self, token: str) -> bool:
        """True when ``token``, read as a path, stays in the project root.

        Applied to every non-flag argument of a safe command — including
        search patterns, which is a deliberate false positive: a pattern
        that looks like an outside path (``grep /etc/passwd notes.txt``)
        asks for confirmation instead of running silently.
        """
        p = Path(token).expanduser()
        if not p.is_absolute():
            p = self.root / p
        p = p.resolve()
        return p == self.root or self.root in p.parents

    def _is_safe_readonly(self, command: str) -> bool:
        """May ``command`` run without confirmation?

        All of: no shell metacharacters, an allowlisted read-only base
        command, no flag that executes/deletes/writes (``find -exec``,
        ``rg --pre``, ``git --output`` …), and every argument that could
        be a path resolves inside the project root (so ``cat ../secret``
        and ``cat link-to-outside`` ask first, like any other command).
        """
        if any(m in command for m in SHELL_META):
            return False
        try:
            argv = shlex.split(command)
        except ValueError:
            return False
        if not argv:
            return False
        if argv == ["python3", "--version"]:
            return True
        if argv[0] == "git":
            if len(argv) < 2 or argv[1] not in ("status", "diff", "log"):
                return False
            base, args = "git", argv[2:]
        elif argv[0] in SAFE_COMMANDS:
            base, args = argv[0], argv[1:]
        else:
            return False
        dangerous = _DANGEROUS_FLAGS.get(base, ())
        paths_only = False
        previous = ""
        for token in args:
            if token == "--" and not paths_only:
                paths_only = True
                previous = token
                continue
            if token == "-":
                return False  # stdin: would hang waiting for input
            if any(g in token for g in _GLOB_CHARS) and not (
                    base == "find" and previous in _FIND_PATTERN_FLAGS):
                # The shell expands globs after this check: `cat
                # */secret.txt` or `grep SECRET *.txt` can reach
                # through a symlinked dir/file to outside the root.
                # find -name/-path patterns are the exception: they
                # only match names, they never open the matched path.
                return False
            previous = token
            if not paths_only and token.startswith("-"):
                flag, eq, value = token.partition("=")
                if any(flag == d for d in dangerous):
                    return False
                # grep/rg `-f` reads patterns from a file, including in a
                # cluster (`-nf`) or attached (`-fFILE`); `-F` is safe.
                if base in ("grep", "rg") and re.match(r"^-[a-zA-Z]*f", flag):
                    return False
                # Symlink-following short flags inside a cluster:
                # `grep -Rn`, `rg -Ln`, `ls -RL` all traverse symlinked
                # directories out of the root. Case matters: grep -r,
                # rg -l and ls -l do not follow and stay safe.
                follow = _FOLLOW_CLUSTER.get(base)
                if follow and re.fullmatch(r"-[a-zA-Z]+", flag) \
                        and follow in flag[1:]:
                    return False
                # `tail -f`/`tail -fn 20` would follow forever.
                if base == "tail" and re.fullmatch(r"-[a-zA-Z]*f[a-zA-Z]*",
                                                   flag):
                    return False
                if eq and value and not self._arg_inside_root(value):
                    return False
                continue
            if not self._arg_inside_root(token):
                return False
        return True

    def run_shell(self, command: str) -> str:
        if any(b in command for b in BLOCKED):
            raise ToolDenied("blocked command pattern")
        if self.dry_run:
            return f"[dry-run] would run: {command}"
        if not self._is_safe_readonly(command):
            self._gate(f"run shell: {command}")
        try:
            proc = subprocess.run(command, shell=True, cwd=self.root,
                                  capture_output=True, text=True,
                                  errors="replace", timeout=120)
        except subprocess.TimeoutExpired as e:
            # A timeout is a tool result the agent can react to, not a
            # crash: TimeoutExpired is not an OSError, so it used to
            # escape the agent loop as a traceback.
            partial = e.stdout or ""
            if isinstance(partial, bytes):
                partial = partial.decode(errors="replace")
            return f"exit=124\ntimed out after 120s\n{partial[:20_000]}"
        except OSError as e:
            raise ToolDenied(f"could not run shell command: {e}") from e
        out = (proc.stdout + proc.stderr)[:20_000]
        return f"exit={proc.returncode}\n{out}"

    def git_diff(self) -> str:
        return self.run_shell("git diff")

    def search_code(self, pattern: str, glob: str | None = None,
                    regex: bool = False, ignore_case: bool = False) -> str:
        """Read-only codebase search; secret files are never read."""
        try:
            result = search_code(pattern, self.root, glob=glob,
                                 regex=regex, ignore_case=ignore_case)
        except ValueError as e:
            raise ToolDenied(str(e)) from e
        return render_search_text(result)

    def dispatch(self, name: str, args: dict[str, Any]) -> str:
        table: dict[str, Callable[..., str]] = {
            "read_file": self.read_file, "list_files": self.list_files,
            "write_file": self.write_file, "edit_file": self.edit_file,
            "run_shell": self.run_shell, "git_diff": self.git_diff,
            "preview_write": self.preview_write,
            "preview_edit": self.preview_edit,
            "apply_edits": self.apply_edits,
            "search_code": self.search_code,
        }
        fn = table.get(name)
        if fn is None:
            raise ToolDenied(f"unknown tool: {name}")
        if not isinstance(args, dict):
            raise ToolDenied(f"tool {name} args must be an object")
        try:
            return fn(**args)
        except TypeError as e:
            raise ToolDenied(f"bad arguments for {name}: {e}") from e
