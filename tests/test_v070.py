"""v0.7.0: checkpoints undo/redo, fix loop, search, stdin, context budget."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from freeagent6.checkpoints import CheckpointError, CheckpointStore
from freeagent6.cli import main
from freeagent6.project import load_context_files
from freeagent6.search import search_code
from freeagent6.tools import Tools


class CheckpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.store = CheckpointStore(self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_undo_redo_roundtrip(self) -> None:
        (self.root / "a.py").write_text("v2")
        self.store.record("edit a.py", [("a.py", "v1", "v2")])
        done = self.store.undo()
        self.assertEqual(done[0]["files"], ["a.py"])
        self.assertEqual((self.root / "a.py").read_text(), "v1")
        self.store.redo()
        self.assertEqual((self.root / "a.py").read_text(), "v2")

    def test_undo_created_file_removes_it(self) -> None:
        (self.root / "new.py").write_text("hello")
        self.store.record("write new.py", [("new.py", None, "hello")])
        self.store.undo()
        self.assertFalse((self.root / "new.py").exists())
        self.store.redo()
        self.assertEqual((self.root / "new.py").read_text(), "hello")

    def test_undo_refuses_over_newer_work(self) -> None:
        (self.root / "a.py").write_text("someone else edited")
        self.store.record("edit a.py", [("a.py", "v1", "v2")])
        with self.assertRaises(CheckpointError):
            self.store.undo()
        self.assertEqual((self.root / "a.py").read_text(),
                         "someone else edited")
        self.store.undo(force=True)
        self.assertEqual((self.root / "a.py").read_text(), "v1")

    def test_new_edit_clears_redo(self) -> None:
        (self.root / "a.py").write_text("v2")
        self.store.record("one", [("a.py", "v1", "v2")])
        self.store.undo()
        (self.root / "a.py").write_text("v3")
        self.store.record("two", [("a.py", "v1", "v3")])
        with self.assertRaises(CheckpointError):
            self.store.redo()

    def test_noop_records_nothing_and_empty_undo_errors(self) -> None:
        self.assertIsNone(self.store.record("noop", [("a.py", "x", "x")]))
        with self.assertRaises(CheckpointError):
            self.store.undo()

    def test_tools_checkpoint_writes(self) -> None:
        tools = Tools(self.root, auto_approve=True)
        tools.write_file("b.py", "one")
        tools.edit_file("b.py", "one", "two")
        entries = CheckpointStore(self.root).list_entries()
        self.assertEqual(len(entries["undo"]), 2)
        CheckpointStore(self.root).undo()
        self.assertEqual((self.root / "b.py").read_text(), "one")
        CheckpointStore(self.root).undo()
        self.assertFalse((self.root / "b.py").exists())

    def test_dry_run_records_nothing(self) -> None:
        tools = Tools(self.root, auto_approve=True, dry_run=True)
        tools.write_file("b.py", "one")
        self.assertEqual(
            CheckpointStore(self.root).list_entries()["undo"], [])


class SearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "a.py").write_text("def login():\n    return True\n")
        (self.root / "b.md").write_text("login docs\n")
        (self.root / ".env").write_text("login=secret\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_search_skips_secret_files(self) -> None:
        result = search_code("login", self.root)
        paths = {m["path"] for m in result["matches"]}
        self.assertEqual(paths, {"a.py", "b.md"})

    def test_search_glob_regex_case(self) -> None:
        result = search_code(r"def \w+", self.root, regex=True)
        self.assertEqual(len(result["matches"]), 1)
        result = search_code("LOGIN", self.root, ignore_case=True,
                             glob="*.md")
        self.assertEqual([m["path"] for m in result["matches"]], ["b.md"])

    def test_search_bad_regex_and_empty(self) -> None:
        with self.assertRaises(ValueError):
            search_code("(", self.root, regex=True)
        with self.assertRaises(ValueError):
            search_code("", self.root)

    def test_agent_tool_search(self) -> None:
        out = Tools(self.root).dispatch("search_code", {"pattern": "login"})
        self.assertIn("a.py:1", out)


class ContextBudgetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "a.py").write_text("x" * 500)
        (self.root / "b.py").write_text("y" * 500)
        (self.root / ".env").write_text("KEY=1")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_budget_truncates_and_estimates(self) -> None:
        ctx = load_context_files(["*.py"], root=self.root, max_chars=600)
        self.assertEqual(ctx["chars"], 600)
        self.assertTrue(ctx["truncated"])
        self.assertEqual(ctx["estimated_tokens"], 150)

    def test_exclude(self) -> None:
        ctx = load_context_files(["*.py"], root=self.root,
                                 exclude=["b.py"])
        self.assertEqual(ctx["files"], ["a.py"])

    def test_secret_context_refused(self) -> None:
        with self.assertRaises(ValueError):
            load_context_files([".env"], root=self.root)


class CliV070Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)

    def tearDown(self) -> None:
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def run_cli(self, argv: list[str]) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue() + err.getvalue()

    def test_undo_cli_yes_and_list_json(self) -> None:
        Path("a.py").write_text("v2")
        CheckpointStore(".").record("edit a.py", [("a.py", "v1", "v2")])
        code, out = self.run_cli(["undo", "--list", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["undo"]), 1)
        code, _ = self.run_cli(["undo", "--yes"])
        self.assertEqual(code, 0)
        self.assertEqual(Path("a.py").read_text(), "v1")
        code, _ = self.run_cli(["redo", "--yes"])
        self.assertEqual(code, 0)
        self.assertEqual(Path("a.py").read_text(), "v2")

    def test_search_cli_exit_codes(self) -> None:
        Path("a.py").write_text("needle\n")
        code, out = self.run_cli(["search", "needle"])
        self.assertEqual(code, 0)
        self.assertIn("a.py:1", out)
        code, _ = self.run_cli(["search", "absent-xyz"])
        self.assertEqual(code, 1)

    def test_fix_already_passing_makes_no_model_call(self) -> None:
        Path("test_ok.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n"
            "    def test_ok(self): self.assertTrue(True)\n")
        with mock.patch("freeagent6.cli._make_agent",
                        side_effect=AssertionError("model called")):
            code, out = self.run_cli(
                ["fix", "--command",
                 "python3 -m unittest test_ok -v"])
        self.assertEqual(code, 0)
        self.assertIn("already pass", out)

    def test_fix_loop_repairs_failing_test(self) -> None:
        Path("calc.py").write_text("def add(a, b):\n    return a - b\n")
        Path("test_calc.py").write_text(
            "import unittest\nfrom calc import add\n"
            "class T(unittest.TestCase):\n"
            "    def test_add(self): self.assertEqual(add(2, 3), 5)\n")

        class FakeAgent:
            def __init__(self, root: str) -> None:
                self.root = root
                self.messages: list = []

            def run(self, task: str, on_token=None, on_event=None) -> str:
                assert "failing" in task
                Tools(self.root, auto_approve=True).edit_file(
                    "calc.py", "a - b", "a + b")
                return "fixed add()"

        with mock.patch("freeagent6.cli._make_agent",
                        return_value=(FakeAgent("."), None)):
            code, out = self.run_cli(
                ["fix", "--command",
                 "python3 -m unittest test_calc -v", "--yes"])
        self.assertEqual(code, 0, out)
        self.assertIn("tests pass after 1 fix round", out)
        # and the fix is undoable
        code, _ = self.run_cli(["undo", "--yes"])
        self.assertEqual(code, 0)
        self.assertIn("a - b", Path("calc.py").read_text())

    def test_ask_stdin_requires_input(self) -> None:
        with mock.patch("sys.stdin", io.StringIO("")):
            code, out = self.run_cli(["ask", "--stdin", "review"])
        self.assertEqual(code, 2)
        self.assertIn("stdin was empty", out)


if __name__ == "__main__":
    unittest.main()
