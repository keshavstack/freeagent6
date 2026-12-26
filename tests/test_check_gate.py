"""Morning expansion: `check` gate, todo filters/markdown, changelog
limit/output. The point of these tests is the workflow a maintainer
actually runs before committing, not just the happy path."""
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
    render_todos_markdown,
    run_checks,
    scan_todos,
)


def run_cli(argv: list[str], cwd: str | None = None) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    old = os.getcwd()
    try:
        if cwd:
            os.chdir(cwd)
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
    finally:
        os.chdir(old)
    return code, out.getvalue(), err.getvalue()


class TodoFilterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "a.py").write_text(
            "# TODO(alice): write docs\n# FIXME: broken edge\n"
            "x = 'TODO in a string is not a marker'\n")
        (self.root / "notes.md").write_text("TODO: readme thing\n")
        (self.root / "vendor").mkdir()
        (self.root / "vendor" / "v.py").write_text("# TODO vendored\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_string_literal_is_not_a_marker_in_code(self) -> None:
        result = scan_todos(self.root / "a.py")
        self.assertEqual([i["marker"] for i in result["items"]],
                         ["TODO", "FIXME"])

    def test_prose_files_still_count_bare_markers(self) -> None:
        result = scan_todos(self.root / "notes.md")
        self.assertEqual(result["total"], 1)

    def test_marker_and_owner_filters(self) -> None:
        self.assertEqual(
            scan_todos(self.root, markers=["fixme"])["total"], 1)
        owned = scan_todos(self.root, owner="ALICE")
        self.assertEqual(owned["total"], 1)
        self.assertEqual(owned["filters"]["owner"], "ALICE")
        self.assertEqual(scan_todos(self.root, owner="bob")["total"], 0)

    def test_unknown_marker_is_a_clear_error(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown marker"):
            scan_todos(self.root, markers=["LATER"])

    def test_exclude_globs(self) -> None:
        result = scan_todos(self.root, exclude=["*.md", "vendor"])
        files = {i["file"] for i in result["items"]}
        self.assertEqual(files, {"a.py"})

    def test_markdown_checklist_groups_by_file(self) -> None:
        md = render_todos_markdown(scan_todos(self.root))
        self.assertIn("### `a.py`", md)
        self.assertIn("- [ ] line 1 — TODO (alice): write docs", md)
        self.assertIn("No TODO", render_todos_markdown(
            scan_todos(self.root, owner="nobody")))

    def test_cli_markdown_and_json_conflict(self) -> None:
        code, out, _ = run_cli(["todo", str(self.root),
                                "--format", "markdown"])
        self.assertEqual(code, 0)
        self.assertIn("- [ ]", out)
        code, _, err = run_cli(["todo", str(self.root), "--json",
                                "--format", "markdown"])
        self.assertEqual(code, 2)
        self.assertIn("cannot be combined", err)


class CheckGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_clean_tree_passes(self) -> None:
        (self.root / "a.py").write_text("x = 1  # TODO later\n")
        result = run_checks(self.root)
        self.assertTrue(result["ok"])
        self.assertTrue(all(c["status"] == "pass"
                            for c in result["checks"]))

    def test_fixme_warns_by_default_and_fails_strict(self) -> None:
        (self.root / "a.py").write_text("# FIXME broken\n")
        self.assertTrue(run_checks(self.root)["ok"])
        strict = run_checks(self.root, strict=True)
        self.assertFalse(strict["ok"])
        fixme = [c for c in strict["checks"] if c["name"] == "fixme"][0]
        self.assertEqual(fixme["status"], "fail")

    def test_fixme_in_prose_does_not_gate(self) -> None:
        (self.root / "CHANGELOG.md").write_text(
            "The FIXME gate fails CI when strict.\n")
        result = run_checks(self.root, strict=True)
        self.assertTrue(result["ok"])

    def test_secret_always_fails(self) -> None:
        (self.root / ".env").write_text("KEY=value\n")
        result = run_checks(self.root)
        self.assertFalse(result["ok"])
        secrets = [c for c in result["checks"]
                   if c["name"] == "secrets"][0]
        self.assertEqual(secrets["status"], "fail")

    def test_large_file_warns_but_passes(self) -> None:
        (self.root / "big.bin").write_bytes(b"x" * 2048)
        result = run_checks(self.root, large_file_bytes=1024)
        self.assertTrue(result["ok"])
        large = [c for c in result["checks"]
                 if c["name"] == "large-files"][0]
        self.assertEqual(large["status"], "warn")
        self.assertEqual(large["items"][0]["file"], "big.bin")

    def test_missing_path_and_bad_threshold_error(self) -> None:
        with self.assertRaisesRegex(ValueError, "no such path"):
            run_checks(self.root / "nope")
        with self.assertRaisesRegex(ValueError, "max-file-mb"):
            run_checks(self.root, large_file_bytes=0)

    def test_cli_exit_codes_and_json(self) -> None:
        (self.root / "a.py").write_text("# FIXME broken\n")
        code, out, _ = run_cli(["check", str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("[warn] fixme", out)
        self.assertIn("Check passed with warnings", out)
        code, _, err = run_cli(["check", str(self.root), "--strict"])
        self.assertEqual(code, 1)
        self.assertIn("Check FAILED", err)
        code, out, _ = run_cli(["check", str(self.root), "--json"])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["ok"])


class ChangelogExpansionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        env = {**os.environ, "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@t"}
        subprocess.run(["git", "init", "-q"], cwd=self.root, env=env,
                       check=True)
        for i, subject in enumerate(
                ["feat: first thing", "fix: second thing",
                 "docs: third thing"]):
            (self.root / f"f{i}.txt").write_text(str(i))
            subprocess.run(["git", "add", "."], cwd=self.root, env=env,
                           check=True)
            subprocess.run(["git", "commit", "-qm", subject],
                           cwd=self.root, env=env, check=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_limit_and_no_sha(self) -> None:
        result = generate_changelog(self.root, limit=2, include_sha=False)
        self.assertEqual(result["total"], 2)
        self.assertIn("third thing", result["markdown"])
        self.assertNotIn("first thing", result["markdown"])
        self.assertNotRegex(result["markdown"], r"\([0-9a-f]{7}\)")
        with self.assertRaisesRegex(ValueError, "--limit"):
            generate_changelog(self.root, limit=0)

    def test_output_refuses_to_clobber_without_force(self) -> None:
        target = self.root / "NOTES.md"
        code, out, _ = run_cli(
            ["changelog", "--output", str(target)], cwd=str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("Review before publishing", out)
        self.assertIn("first thing", target.read_text())
        code, _, err = run_cli(
            ["changelog", "--output", str(target)], cwd=str(self.root))
        self.assertEqual(code, 1)
        self.assertIn("--force", err)
        code, _, _ = run_cli(
            ["changelog", "--output", str(target), "--force", "--json"],
            cwd=str(self.root))
        self.assertEqual(code, 0)


class CompletionTests(unittest.TestCase):
    def test_check_command_completes_everywhere(self) -> None:
        self.assertIn("check", COMMAND_FLAGS)
        for shell in ("bash", "zsh", "fish"):
            self.assertIn("check", generate(shell))
        self.assertIn("--marker", generate("bash"))


if __name__ == "__main__":
    unittest.main()
