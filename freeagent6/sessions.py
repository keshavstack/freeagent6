"""Named conversation sessions, stored as JSON under ``.freeagent6/sessions/``.

One file per session: ``.freeagent6/sessions/<id>.json`` containing
``{"id", "created_at", "updated_at", "messages": [{"role", "content"}, ...]}``.
The directory can be overridden with ``FREEAGENT6_SESSION_DIR`` (used by tests).
Session ids are restricted to a safe filename alphabet — no path traversal.
"""
from __future__ import annotations

import builtins
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .providers import Message

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
DEFAULT_DIR = ".freeagent6/sessions"


def default_root() -> Path:
    return Path(os.environ.get("FREEAGENT6_SESSION_DIR", DEFAULT_DIR))


def validate_session_id(session_id: str) -> str:
    if not _ID_RE.match(session_id) or ".." in session_id:
        raise ValueError(
            f"invalid session id {session_id!r}: use 1-64 chars of "
            "letters, digits, '.', '_' or '-', starting with a letter/digit")
    return session_id


@dataclass
class Session:
    id: str
    messages: list[Message] = field(default_factory=list)
    created_at: float = 0.0
    updated_at: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "created_at": self.created_at,
                "updated_at": self.updated_at, "messages": self.messages}

    def summary(self) -> dict[str, Any]:
        first_user = next((m.get("content", "") for m in self.messages
                           if m.get("role") == "user"), "")
        return {"id": self.id, "messages": len(self.messages),
                "created_at": self.created_at, "updated_at": self.updated_at,
                "chars": sum(len(m.get("content", ""))
                             for m in self.messages),
                "title": first_user[:80]}


class SessionStore:
    """Save/load/list sessions in one directory (default ``.freeagent6/sessions``)."""

    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root is not None else default_root()

    def path_for(self, session_id: str) -> Path:
        return self.root / f"{validate_session_id(session_id)}.json"

    def exists(self, session_id: str) -> bool:
        return self.path_for(session_id).is_file()

    def save(self, session_id: str, messages: list[Message]) -> Session:
        path = self.path_for(session_id)
        now = time.time()
        created = now
        if path.is_file():
            try:
                created = float(json.loads(path.read_text()).get("created_at", now))
            except (json.JSONDecodeError, OSError, TypeError, ValueError):
                created = now
        session = Session(id=session_id,
                          messages=[dict(m) for m in messages],
                          created_at=created, updated_at=now)
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(session.to_dict(), indent=2) + "\n")
        tmp.replace(path)  # atomic on POSIX and Windows
        return session

    def load(self, session_id: str) -> Session:
        path = self.path_for(session_id)
        if not path.is_file():
            raise FileNotFoundError(f"no such session: {session_id} ({path})")
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError as e:
            raise ValueError(f"corrupt session file {path}: {e}") from e
        if not isinstance(data, dict):
            raise ValueError(
                f"corrupt session file {path}: expected a JSON object")
        messages = data.get("messages", [])
        if not isinstance(messages, list) or not all(
                isinstance(m, dict) and "role" in m and "content" in m
                for m in messages):
            raise ValueError(f"corrupt session file {path}: bad messages")
        def _ts(key: str) -> float:
            try:
                return float(data.get(key, 0.0))
            except (TypeError, ValueError):
                return 0.0  # corrupt timestamp: keep the messages usable

        return Session(id=str(data.get("id", session_id)),
                       messages=[{"role": str(m["role"]),
                                  "content": str(m["content"])} for m in messages],
                       created_at=_ts("created_at"),
                       updated_at=_ts("updated_at"))

    def rename(self, old_id: str, new_id: str) -> Session:
        """Rename a session, updating the id stored inside the file.

        Refuses a missing or corrupt source and an existing target --
        rename must never silently overwrite or lose a session.
        Messages and timestamps are preserved exactly.
        """
        validate_session_id(old_id)
        validate_session_id(new_id)
        source = self.path_for(old_id)
        target = self.path_for(new_id)
        if not source.is_file():
            raise FileNotFoundError(
                f"no such session: {old_id} ({source})")
        if target.exists():
            raise ValueError(
                f"session {new_id!r} already exists; choose a "
                "different new id")
        session = self.load(old_id)  # corrupt source raises here
        renamed = Session(id=new_id, messages=session.messages,
                          created_at=session.created_at,
                          updated_at=session.updated_at)
        tmp = target.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(renamed.to_dict(), indent=2) + "\n")
        tmp.replace(target)  # atomic; source removed only after this
        source.unlink()
        return renamed

    def list(self) -> list[dict[str, Any]]:
        """Session summaries, most recently updated first."""
        if not self.root.is_dir():
            return []
        out: list[dict[str, Any]] = []
        for path in self.root.glob("*.json"):
            try:
                out.append(self.load(path.stem).summary())
            except (ValueError, FileNotFoundError):
                continue  # skip corrupt files rather than breaking the listing
        out.sort(key=lambda s: s["updated_at"], reverse=True)
        return out

    # builtins.list: the list() method above shadows the builtin in
    # annotations within this class body (mypy valid-type).
    def corrupt(self) -> builtins.list[dict[str, Any]]:
        """Session files that exist but cannot be loaded, with the reason.

        Listing must never silently hide these: a user whose only session
        is corrupt should learn that, not be told they have none. Corrupt
        files are reported, never deleted automatically.
        """
        if not self.root.is_dir():
            return []
        out: builtins.list[dict[str, Any]] = []
        for path in sorted(self.root.glob("*.json")):
            try:
                self.load(path.stem)
            except (ValueError, FileNotFoundError) as e:
                out.append({"id": path.stem, "file": str(path),
                            "error": str(e)})
        return out


EXPORT_FORMAT = "freeagent6-session"
EXPORT_VERSION = 1


def export_session(store: SessionStore, session_id: str) -> dict[str, Any]:
    """Portable export payload. Messages only — never keys or config."""
    session = store.load(session_id)
    return {"format": EXPORT_FORMAT, "version": EXPORT_VERSION,
            "id": session.id, "created_at": session.created_at,
            "updated_at": session.updated_at,
            "messages": [dict(m) for m in session.messages]}


def import_session(store: SessionStore, payload: Any,
                   new_id: str | None = None,
                   overwrite: bool = False) -> Session:
    """Import an export payload; validates shape, refuses silent overwrite."""
    if not isinstance(payload, dict) \
            or payload.get("format") != EXPORT_FORMAT:
        raise ValueError("not a FreeAgent6 session export "
                         f"(expected format={EXPORT_FORMAT!r})")
    messages = payload.get("messages")
    if not isinstance(messages, list) or not all(
            isinstance(m, dict) and "role" in m and "content" in m
            for m in messages):
        raise ValueError("session export has bad messages")
    session_id = validate_session_id(
        new_id or str(payload.get("id", "imported")))
    if store.exists(session_id) and not overwrite:
        raise ValueError(f"session {session_id!r} already exists; "
                         "pass --force to overwrite or choose a new id")
    return store.save(session_id,
                      [{"role": str(m["role"]),
                        "content": str(m["content"])} for m in messages])


def rename_session(store: SessionStore, old_id: str,
                   new_id: str) -> Session:
    """Rename a session, preserving messages and timestamps.

    Refuses to overwrite an existing session and refuses to rename a
    corrupt file (renaming must never launder broken state into a
    fresh-looking id). The stored ``id`` is updated to match.
    """
    validate_session_id(old_id)
    validate_session_id(new_id)
    if old_id == new_id:
        raise ValueError("new session id is the same as the old one")
    session = store.load(old_id)  # raises for missing/corrupt
    if store.exists(new_id):
        raise ValueError(f"session {new_id!r} already exists; "
                         "choose another id or delete it first")
    renamed = Session(id=new_id, messages=session.messages,
                      created_at=session.created_at,
                      updated_at=session.updated_at)
    target = store.path_for(new_id)
    store.root.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(renamed.to_dict(), indent=2) + "\n")
    tmp.replace(target)
    store.path_for(old_id).unlink()
    return renamed


def prune_sessions(store: SessionStore, keep: int) -> list[str]:
    """Delete all but the `keep` most recently updated sessions."""
    if keep < 0:
        raise ValueError("keep must be >= 0")
    removed = []
    for summary in store.list()[keep:]:
        store.path_for(summary["id"]).unlink(missing_ok=True)
        removed.append(summary["id"])
    return removed


def save_session(session_id: str, messages: list[Message],
                 root: str | Path | None = None) -> Session:
    return SessionStore(root).save(session_id, messages)


def load_session(session_id: str, root: str | Path | None = None) -> Session:
    return SessionStore(root).load(session_id)


def list_sessions(root: str | Path | None = None) -> list[dict[str, Any]]:
    return SessionStore(root).list()
