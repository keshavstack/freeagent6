"""Offline example: run the agent loop against the mock provider.

No API key, no network, no cost. Run from the repo root:

    PYTHONPATH=. python3 examples/mock_agent.py
"""
import tempfile
from pathlib import Path

from freeagent6.agent import Agent
from freeagent6.config import Config
from freeagent6.providers import MockProvider
from freeagent6.router import Router
from freeagent6.tools import Tools


def main() -> None:
    script = [
        'Creating the file now.\n```tool\n'
        '{"tool": "write_file", "args": {"path": "hello.py", '
        '"content": "print(\'hello from FreeAgent6\')\\n"}}\n```',
        "Done — created hello.py.",
    ]
    with tempfile.TemporaryDirectory() as workdir:
        cfg = Config.load(None)
        router = Router(cfg, client_factory=lambda p: MockProvider(script))
        agent = Agent(router, Tools(workdir, auto_approve=True),
                      include_context=False)
        print(agent.run("create hello.py"))
        print(Path(workdir, "hello.py").read_text(), end="")


if __name__ == "__main__":
    main()
