"""Example: checkpointed edits with undo/redo (same engine as the CLI).

    PYTHONPATH=. python3 examples/undo_checkpoint.py

Writes a file in a temp dir through the agent tools, then undoes and
redoes the edit — no API key, no network.
"""
import tempfile
from pathlib import Path

from freeagent6.checkpoints import CheckpointStore
from freeagent6.tools import Tools


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tools = Tools(tmp, auto_approve=True)
        print(tools.write_file("hello.py", "print('hi')\n"))
        print(tools.edit_file("hello.py", "hi", "hello, world"))
        store = CheckpointStore(tmp)
        print("undo:", store.undo()[0]["label"],
              "->", Path(tmp, "hello.py").read_text().strip())
        print("redo:", store.redo()[0]["label"],
              "->", Path(tmp, "hello.py").read_text().strip())


if __name__ == "__main__":
    main()
