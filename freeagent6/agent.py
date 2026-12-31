"""Agent loop: model replies may contain ```tool JSON blocks; results feed back."""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from .context import context_summary
from .providers import Message, OnToken
from .router import Router
from .tools import ToolDenied, Tools

SYSTEM = """You are FreeAgent6, an AI coding assistant running on free/local models.
To use a tool, emit exactly one fenced block:
```tool
{"tool": "read_file", "args": {"path": "src/main.py"}}
```
Tools: read_file(path), list_files(path), write_file(path, content),
edit_file(path, old, new), preview_write(path, content),
preview_edit(path, old, new), search_code(pattern, glob?, regex?,
ignore_case?), apply_edits(edits=[{path, content} or {path, old, new},
...]) for atomic multi-file changes, run_shell(command),
git_diff().
Writes and non-read-only commands need user confirmation. Prefer small edits.
When done, reply with a plain summary and no tool block."""

TOOL_RE = re.compile(r"```tool\s*(\{.*?\})\s*```", re.DOTALL)


def parse_tool_call(text: str) -> dict[str, Any] | None:
    """Extract the first ```tool JSON object.

    Uses a JSON decoder from the first ``{`` so string values containing
    braces or fences (e.g. file content) do not truncate the call.
    """
    fence = text.find("```tool")
    if fence == -1:
        return None
    start = text.find("{", fence)
    if start == -1:
        return None
    try:
        call, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError:
        m = TOOL_RE.search(text)
        if not m:
            return None
        try:
            call = json.loads(m.group(1))
        except json.JSONDecodeError:
            return None
    return call if isinstance(call, dict) and "tool" in call else None


def compact_messages(messages: list[Message],
                     max_chars: int = 60_000,
                     keep_recent: int = 12) -> list[Message]:
    """Deterministically compact a long history without a model call.

    System messages and the most recent ``keep_recent`` messages are kept
    verbatim; older tool results are truncated and older turns are replaced
    by a one-line-per-turn digest. Returns the input unchanged when it is
    already within ``max_chars``.
    """
    total = sum(len(m.get("content", "")) for m in messages)
    if total <= max_chars or len(messages) <= keep_recent + 1:
        return [dict(m) for m in messages]
    system = [dict(m) for m in messages if m.get("role") == "system"]
    rest = [m for m in messages if m.get("role") != "system"]
    old, recent = rest[:-keep_recent], rest[-keep_recent:]
    digest_lines = []
    for m in old:
        content = " ".join(m.get("content", "").split())
        digest_lines.append(f"- {m.get('role', '?')}: {content[:160]}")
    digest = ("Summary of earlier conversation (compacted locally, "
              f"{len(old)} messages):\n" + "\n".join(digest_lines))
    return system + [{"role": "system", "content": digest}] + \
        [dict(m) for m in recent]


class Agent:
    """One conversation. Pass ``initial_messages`` to resume a saved session."""

    def __init__(self, router: Router, tools: Tools, max_steps: int = 25,
                 root: str = ".", include_context: bool = True,
                 initial_messages: list[Message] | None = None) -> None:
        self.router = router
        self.tools = tools
        self.max_steps = max_steps
        if initial_messages:
            # Resumed session: its history already carries system/context.
            self.messages: list[Message] = [dict(m) for m in initial_messages]
        else:
            self.messages = [{"role": "system", "content": SYSTEM}]
            if include_context:
                self.messages.append(
                    {"role": "system", "content": context_summary(root)})

    def compact(self, max_chars: int = 60_000) -> bool:
        """Compact history in place; True if anything was compacted."""
        before = len(self.messages)
        self.messages = compact_messages(self.messages, max_chars=max_chars)
        return len(self.messages) != before

    def run(self, task: str, on_token: OnToken | None = None,
            on_event: Callable[[str], None] | None = None) -> str:
        self.messages.append({"role": "user", "content": task})
        self.compact()
        for _ in range(self.max_steps):
            reply = self.router.chat(self.messages, on_token=on_token)
            self.messages.append({"role": "assistant", "content": reply.text})
            call = parse_tool_call(reply.text)
            if call is None:
                return reply.text
            if on_event:
                on_event(f"tool: {call['tool']} {call.get('args', {})}")
            try:
                result = self.tools.dispatch(str(call["tool"]),
                                             call.get("args", {}) or {})
            except (ToolDenied, OSError, TypeError, KeyError) as e:
                result = f"ERROR: {e}"
            self.messages.append(
                {"role": "user",
                 "content": f"Tool result ({call['tool']}):\n{result}"})
        return "Stopped: max steps reached. Ask me to continue."
