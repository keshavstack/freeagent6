"""Morning pack: todo + changelog commands, CI bumps, PyPI readiness,
and the scan-secrets / timeout / OSError bug fixes. All offline."""
from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from freeagent6.cli import main
from freeagent6.completions import COMMAND_FLAGS, generate
from freeagent6.offline import (
    generate_changelog,
    group_commits,
    parse_commit,
    render_changelog,
    scan_todos,
)
from freeagent6.project import run_tests
from freeagent6.secrets import scan_tree

ROOT = Path(__file__).resolve().parent.parent


def run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class TodoScanTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_finds_markers_with_file_and_line(self) -> None:
        (self.root / "a.py").write_text("# TODO: write docs\nx = 1  # FIXME broken\n")
        (self.root / "sub").mkdir()
        (self.root / "sub" / "b.py").write_text("# HACK(alice): workaround\n# XXX revisit\n")
        result = scan_todos(self.root)
        self.assertEqual(result["total"], 4)
        self.assertEqual(result["counts"],
                         {"TODO": 1, "FIXME": 1, "HACK": 1, "XXX": 1})
        first = result["items"][0]
        self.assertEqual((first["file"], first["line"], first["marker"]),
                         ("a.py", 1, "TODO"))
        hack = [i for i in result["items"] if i["marker"] == "HACK"][0]
        self.assertEqual(hack["owner"], "alice")
        self.assertEqual(hack["text"], "workaround")

    def test_multiple_markers_on_one_line(self) -> None:
        (self.root / "a.py").write_text("# TODO first, FIXME second\n")
        result = scan_todos(self.root)
        self.assertEqual([i["marker"] for i in result["items"]],
                         ["TODO", "FIXME"])
        self.assertEqual(result["items"][0]["text"], "first")

    def test_skips_git_binary_and_large_files(self) -> None:
        (self.root / ".git").mkdir()
        (self.root / ".git" / "config").write_text("# TODO hidden\n")
        (self.root / "bin.dat").write_bytes(b"\x00\x01 TODO binary")
        (self.root / "big.txt").write_text("TODO " + "x" * 5000)
        (self.root / "ok.py").write_text("# TODO visible\n")
        result = scan_todos(self.root, max_bytes=1000)
        self.assertEqual([i["file"] for i in result["items"]], ["ok.py"])

    def test_single_file_and_missing_path(self) -> None:
        target = self.root / "one.py"
        target.write_text("# FIXME only\n")
        self.assertEqual(scan_todos(target)["total"], 1)
        with self.assertRaises(ValueError):
            scan_todos(self.root / "nope")

    def test_cli_json_and_strict_exit_codes(self) -> None:
        (self.root / "a.py").write_text("# TODO later\n")
        code, out, _ = run_cli(["todo", str(self.root), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["counts"]["TODO"], 1)
        code, _, _ = run_cli(["todo", str(self.root), "--strict"])
        self.assertEqual(code, 0)  # TODO alone does not fail strict
        (self.root / "b.py").write_text("# FIXME now\n")
        code, out, err = run_cli(["todo", str(self.root), "--strict"])
        self.assertEqual(code, 1)
        self.assertIn("b.py:1: FIXME", out)
        self.assertIn("strict", err)

    def test_cli_clean_tree(self) -> None:
        (self.root / "a.py").write_text("x = 1\n")
        code, out, _ = run_cli(["todo", str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("No TODO", out)


class ChangelogTests(unittest.TestCase):
    def test_parse_conventional(self) -> None:
        parsed = parse_commit("feat(cli)!: add todo command")
        self.assertEqual(parsed, {"type": "feat", "scope": "cli",
                                  "breaking": True,
                                  "description": "add todo command"})
        self.assertEqual(parse_commit("random subject")["type"], "other")
        self.assertEqual(parse_commit("fix: typo")["scope"], None)

    def test_render_groups_in_order(self) -> None:
        commits = [
            {"sha": "a" * 40, **parse_commit("chore: tidy")},
            {"sha": "b" * 40, **parse_commit("feat: new thing")},
            {"sha": "c" * 40, **parse_commit("fix(core): crash")},
            {"sha": "d" * 40, **parse_commit("feat!: drop old flag")},
            {"sha": "e" * 40, **parse_commit("unstructured")},
        ]
        md = render_changelog(commits, since="v0.4.0")
        self.assertTrue(md.startswith("## Changes since v0.4.0"))
        order = [md.index(h) for h in ("### Breaking Changes", "### Features",
                                       "### Bug Fixes", "### Chores",
                                       "### Other Changes")]
        self.assertEqual(order, sorted(order))
        self.assertIn("- **core:** crash (ccccccc)", md)
        self.assertEqual(list(group_commits(commits))[0], "breaking")

    def test_render_empty(self) -> None:
        self.assertIn("No changes.", render_changelog([]))

    def _git_repo(self, root: Path) -> None:
        env = {**os.environ, "GIT_AUTHOR_NAME": "Test",
               "GIT_AUTHOR_EMAIL": "test@example.com",
               "GIT_COMMITTER_NAME": "Test",
               "GIT_COMMITTER_EMAIL": "test@example.com"}
        def git(*args: str) -> None:
            subprocess.run(["git", *args], cwd=root, env=env, check=True,
                           capture_output=True)
        git("init", "-q")
        (root / "a.txt").write_text("1\n")
        git("add", ".")
        git("commit", "-qm", "feat: first")
        git("tag", "v0.1.0")
        (root / "a.txt").write_text("2\n")
        git("add", ".")
        git("commit", "-qm", "fix: second")

    def test_generate_since_tag_and_all(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._git_repo(root)
            since = generate_changelog(root, since="v0.1.0")
            self.assertEqual(since["total"], 1)
            self.assertIn("### Bug Fixes", since["markdown"])
            self.assertEqual(generate_changelog(root)["total"], 2)
            with self.assertRaises(ValueError):
                generate_changelog(root, since="v9.9.9")

    def test_cli_changelog_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._git_repo(root)
            cwd = os.getcwd()
            os.chdir(root)
            try:
                code, out, _ = run_cli(["changelog", "--since", "v0.1.0",
                                        "--json"])
            finally:
                os.chdir(cwd)
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["total"], 1)
            self.assertIn("fix", payload["groups"])


class BugFixTests(unittest.TestCase):
    def test_scan_secrets_missing_path_is_not_clean(self) -> None:
        with self.assertRaises(ValueError):
            scan_tree("/nonexistent-freeagent6-path")
        code, _, err = run_cli(["scan-secrets", "/nonexistent-freeagent6-path"])
        self.assertEqual(code, 1)
        self.assertIn("no such path", err)

    def test_scan_secrets_single_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "leak.py"
            target.write_text('key = "sk-ant-' + "a" * 30 + '"\n')
            self.assertTrue(scan_tree(target))

    def test_run_tests_rejects_bad_timeout(self) -> None:
        for bad in (0, -1):
            with self.assertRaises(ValueError):
                run_tests(".", command="true", timeout=bad)

    def test_init_under_a_file_is_clean_error_not_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "file"
            blocker.write_text("x")
            code, _, err = run_cli(["init", str(blocker / "sub")])
            self.assertEqual(code, 1)
            self.assertIn("error:", err)


class PackagingAndCiTests(unittest.TestCase):
    def test_completions_cover_new_commands(self) -> None:
        self.assertIn("--strict", COMMAND_FLAGS["todo"])
        self.assertIn("--since", COMMAND_FLAGS["changelog"])
        for shell in ("bash", "zsh", "fish"):
            script = generate(shell)
            self.assertIn("todo", script)
            self.assertIn("changelog", script)

    def test_py_typed_ships_and_metadata(self) -> None:
        self.assertTrue((ROOT / "freeagent6" / "py.typed").is_file())
        pyproject = (ROOT / "pyproject.toml").read_text()
        self.assertIn('license = "MIT"', pyproject)
        self.assertIn('"py.typed"', pyproject)
        self.assertIn("Typing :: Typed", pyproject)
        self.assertTrue((ROOT / "MANIFEST.in").is_file())

    def test_workflows_use_current_action_majors(self) -> None:
        workflows = "\n".join(
            p.read_text() for p in (ROOT / ".github/workflows").glob("*.yml"))
        for current in ("actions/checkout@v7", "actions/setup-python@v7",
                        "actions/upload-artifact@v7",
                        "actions/download-artifact@v8",
                        "github/codeql-action/init@v4",
                        "actions/labeler@v7", "actions/stale@v11",
                        "softprops/action-gh-release@v3"):
            self.assertIn(current, workflows)
        for stale in ("actions/checkout@v4", "actions/setup-python@v5",
                      "actions/upload-artifact@v4", "codeql-action/init@v3"):
            self.assertNotIn(stale, workflows)


if __name__ == "__main__":
    unittest.main()
