"""Run the pre-commit gate from Python -- e.g. inside your own hook.

Builds a throwaway project with a FIXME and a .env file, then shows
how the verdict changes: warnings pass, secrets always fail, and
--strict promotes FIXME to a failure for CI.

Run:  PYTHONPATH=. python3 examples/precommit_check.py
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from freeagent6.offline import run_checks


def show(label: str, result: dict) -> None:
    print(f"\n{label}: {'PASS' if result['ok'] else 'FAIL'}")
    for check in result["checks"]:
        print(f"  [{check['status']:4}] {check['name']}: {check['detail']}")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "app.py").write_text("# FIXME: handle empty input\n")
        show("work in progress (default)", run_checks(root))
        show("CI gate (--strict)", run_checks(root, strict=True))
        (root / ".env").write_text("KEY=do-not-commit\n")
        show("after adding a .env file", run_checks(root))


if __name__ == "__main__":
    main()
