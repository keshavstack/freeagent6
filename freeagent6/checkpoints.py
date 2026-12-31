"""Edit checkpoints: undo/redo for agent writes.

Every confirmed write/edit/transaction records the before/after content of
each touched file under ``.freeagent6/checkpoints/`` (project-local, like
sessions). ``undo`` restores the before state, ``redo`` reapplies the after
state. Both refuse when a file no longer matches the state they expect
(someone edited it since), unless ``force`` is given -- undo must never
silently clobber newer work.

Checkpoint files contain file contents, so they live in the project tree
next to the code they protect and are never uploaded anywhere. Add
``.freeagent6/`` to .gitignore (``freeagent6 init`` already suggests it).
"""
from __future__ import annotations

import hashlib
import json
import time
import uuid
from pathlib import Path
from typing import Any

MAX_CHECKPOINTS = 50


def _sha(text: str | None) -> str | None:
    if text is None:
        return None
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


class CheckpointError(Exception):
    pass


class CheckpointStore:
    """Stack of edit checkpoints for one project root."""

    def __init__(self, root: str | Path = ".") -> None:
        self.root = Path(root).resolve()
        self.dir = self.root / ".freeagent6" / "checkpoints"

    # -- storage ---------------------------------------------------------
    def _index_path(self) -> Path:
        return self.dir / "index.json"

    def _load_index(self) -> dict[str, Any]:
        p = self._index_path()
        if not p.is_file():
            return {"undo": [], "redo": []}
        try:
            data = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError):
            return {"undo": [], "redo": []}
        if not isinstance(data, dict):
            return {"undo": [], "redo": []}
        return {"undo": list(data.get("undo", [])),
                "redo": list(data.get("redo", []))}

    def _save_index(self, index: dict[str, Any]) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.dir / "index.json.tmp"
        tmp.write_text(json.dumps(index, indent=2))
        tmp.replace(self._index_path())

    def _entry_path(self, entry_id: str) -> Path:
        return self.dir / f"{entry_id}.json"

    def _load_entry(self, entry_id: str) -> dict[str, Any]:
        p = self._entry_path(entry_id)
        try:
            data = json.loads(p.read_text())
        except (OSError, json.JSONDecodeError) as e:
            raise CheckpointError(f"checkpoint {entry_id} is unreadable: {e}") from e
        if not isinstance(data, dict) or not isinstance(data.get("files"), list):
            raise CheckpointError(f"checkpoint {entry_id} is corrupt")
        return data

    # -- recording -------------------------------------------------------
    def record(self, label: str,
               files: list[tuple[str, str | None, str | None]]) -> str | None:
        """Record one edit: [(relpath, before|None, after|None), ...].

        No-op edits (before == after for every file) record nothing.
        Returns the checkpoint id, or None when nothing changed.
        """
        changed = [(rel, before, after) for rel, before, after in files
                   if before != after]
        if not changed:
            return None
        entry_id = f"{int(time.time() * 1000)}-{uuid.uuid4().hex[:8]}"
        entry = {
            "id": entry_id, "label": label, "ts": time.time(),
            "files": [{"path": rel, "before": before, "after": after,
                       "before_sha": _sha(before), "after_sha": _sha(after)}
                      for rel, before, after in changed],
        }
        self.dir.mkdir(parents=True, exist_ok=True)
        self._entry_path(entry_id).write_text(json.dumps(entry))
        index = self._load_index()
        index["undo"].append(entry_id)
        # A new edit invalidates the redo stack (standard undo semantics).
        for stale in index["redo"]:
            self._entry_path(stale).unlink(missing_ok=True)
        index["redo"] = []
        while len(index["undo"]) > MAX_CHECKPOINTS:
            self._entry_path(index["undo"].pop(0)).unlink(missing_ok=True)
        self._save_index(index)
        return entry_id

    # -- inspection ------------------------------------------------------
    def list_entries(self) -> dict[str, list[dict[str, Any]]]:
        index = self._load_index()
        out: dict[str, list[dict[str, Any]]] = {"undo": [], "redo": []}
        for stack in ("undo", "redo"):
            for entry_id in index[stack]:
                try:
                    e = self._load_entry(entry_id)
                except CheckpointError:
                    continue
                out[stack].append({
                    "id": entry_id, "label": e.get("label", ""),
                    "ts": e.get("ts"),
                    "files": [f["path"] for f in e["files"]]})
        return out

    # -- undo / redo -----------------------------------------------------
    def _apply(self, entry: dict[str, Any], direction: str,
               force: bool) -> list[str]:
        """Restore before (undo) or after (redo) contents. Returns paths."""
        src, dst = ("after", "before") if direction == "undo" \
            else ("before", "after")
        # Validate everything before writing anything.
        plan: list[tuple[Path, str, str | None]] = []
        for f in entry["files"]:
            rel = str(f["path"])
            p = (self.root / rel).resolve()
            if self.root not in p.parents and p != self.root:
                raise CheckpointError(f"checkpoint path escapes root: {rel}")
            current = p.read_text(errors="replace") if p.is_file() else None
            if not force and _sha(current) != f.get(f"{src}_sha"):
                raise CheckpointError(
                    f"{rel} changed since the checkpoint; refusing to "
                    f"{direction} over newer work (use --force to override)")
            plan.append((p, rel, f.get(dst)))
        done: list[str] = []
        for p, rel, content in plan:
            if content is None:
                p.unlink(missing_ok=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content)
            done.append(rel)
        return done

    def undo(self, steps: int = 1, force: bool = False) -> list[dict[str, Any]]:
        return self._move("undo", "redo", steps, force)

    def redo(self, steps: int = 1, force: bool = False) -> list[dict[str, Any]]:
        return self._move("redo", "undo", steps, force)

    def _move(self, src_stack: str, dst_stack: str, steps: int,
              force: bool) -> list[dict[str, Any]]:
        if steps < 1:
            raise CheckpointError("steps must be >= 1")
        index = self._load_index()
        if not index[src_stack]:
            raise CheckpointError(f"nothing to {src_stack}")
        results: list[dict[str, Any]] = []
        for _ in range(min(steps, len(index[src_stack]))):
            entry_id = index[src_stack][-1]
            entry = self._load_entry(entry_id)
            files = self._apply(entry, src_stack, force)
            index[src_stack].pop()
            index[dst_stack].append(entry_id)
            self._save_index(index)
            results.append({"id": entry_id, "label": entry.get("label", ""),
                            "files": files})
        return results
