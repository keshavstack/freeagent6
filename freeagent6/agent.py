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
preview_edit(path, old, new), run_shell(command), git_diff().
Writes and non-read-only commands need user confirmation. Prefer small edits.
When done, reply with a plain summary and no tool block."""

TOOL_RE = re.compile(r"```tool\s*(\{.*?\})\s*```", re.DOTALL)


def parse_tool_call(text: str) -> dict[str, Any] | None:
    m = TOOL_RE.search(text)
    if not m:
        return None
    try:
        call = json.loads(m.group(1))
        return call if isinstance(call, dict) and "tool" in call else None
    except json.JSONDecodeError:
        return None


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

    def run(self, task: str, on_token: OnToken | None = None,
            on_event: Callable[[str], None] | None = None) -> str:
        self.messages.append({"role": "user", "content": task})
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
