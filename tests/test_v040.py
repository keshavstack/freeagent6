"""v0.4.0: review, test runner, --context, usage dashboard, month fix."""
from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from freeagent6.cli import build_parser
from freeagent6.project import (
    detect_test_command,
    diff_stats,
    load_context_files,
    offline_review,
    review_diff,
    run_tests,
)
from freeagent6.router import UsageLog

DIFF = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1 +1,3 @@
-old
+print("debug")  # TODO remove
+password = "hunter2"
+eval(user_input)
"""


class ReviewTests(unittest.TestCase):
    def test_diff_stats(self):
        stats = diff_stats(DIFF)
        self.assertEqual(stats["files"], ["app.py"])
        self.assertEqual((stats["added"], stats["removed"]), (3, 1))

    def test_offline_review_severities(self):
        findings = offline_review(DIFF)
        severities = {f["severity"] for f in findings}
        self.assertIn("error", severities)
        self.assertIn("note", severities)

    def test_offline_review_secret_file(self):
        findings = offline_review("+++ b/.env\n+KEY=1\n")
        self.assertTrue(any("secret" in f["message"] for f in findings))

    def test_offline_review_clean_diff(self):
        diff = "+++ b/tests/test_x.py\n+def test_x():\n+    assert True\n"
        self.assertEqual(offline_review(diff), [])

    def test_review_diff_empty_raises(self):
        with self.assertRaises(ValueError):
            review_diff("  ")

    def test_review_diff_offline(self):
        result = review_diff(DIFF)
        self.assertIsNone(result["ai_review"])
        self.assertGreater(len(result["findings"]), 0)

    def test_print_in_cli_not_flagged(self):
        findings = offline_review("+++ b/pkg/cli.py\n+print('hi')\n")
        self.assertFalse(any("print" in f["message"] for f in findings))


class TestRunnerTests(unittest.TestCase):
    def test_detect_unittest(self):
        with tempfile.TemporaryDirectory() as tmp:
            tests = Path(tmp) / "tests"
            tests.mkdir()
            (tests / "test_a.py").write_text("import unittest\n")
            self.assertIn("unittest", detect_test_command(tmp))

    def test_detect_npm(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "package.json").write_text(
                json.dumps({"scripts": {"test": "node t.js"}}))
            self.assertEqual(detect_test_command(tmp)[0], "npm")

    def test_detect_cargo_go_make(self):
        for name, content, first in [
                ("Cargo.toml", "", "cargo"), ("go.mod", "", "go"),
                ("Makefile", "test:\n\techo ok\n", "make")]:
            with tempfile.TemporaryDirectory() as tmp:
                Path(tmp, name).write_text(content)
                self.assertEqual(detect_test_command(tmp)[0], first)

    def test_detect_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(detect_test_command(tmp))

    def test_run_tests_pass_and_fail(self):
        ok = run_tests(".", command="python3 -c 'print(1)'")
        self.assertTrue(ok["passed"])
        bad = run_tests(".", command="python3 -c 'raise SystemExit(3)'")
        self.assertFalse(bad["passed"])
        self.assertEqual(bad["exit_code"], 3)

    def test_run_tests_no_command_raises(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            run_tests(tmp)


class ContextTests(unittest.TestCase):
    def test_glob_and_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "a.py").write_text("x = 1\n")
            Path(tmp, "b.py").write_text("y = 2\n")
            Path(tmp, "c.md").write_text("hi\n")
            ctx = load_context_files(["*.py"], root=tmp)
            self.assertEqual(ctx["files"], ["a.py", "b.py"])
            self.assertIn("x = 1", ctx["text"])

    def test_no_match_raises(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            load_context_files(["*.rs"], root=tmp)

    def test_dedupes(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "a.py").write_text("x\n")
            ctx = load_context_files(["a.py", "*.py"], root=tmp)
            self.assertEqual(ctx["files"], ["a.py"])


class UsageTests(unittest.TestCase):
    def _log(self, tmp: str) -> UsageLog:
        path = Path(tmp) / "usage.jsonl"
        today = date.today().isoformat()
        rows = [
            {"date": today, "provider": "groq", "model": "m",
             "input_tokens": 10, "output_tokens": 5, "cost_usd": 0},
            {"date": "2020-01-01", "provider": "groq", "model": "m",
             "input_tokens": 1, "output_tokens": 1, "cost_usd": 0},
        ]
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        return UsageLog(path)

    def test_invalid_month_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = self._log(tmp)
            for bad in ("2026-13", "2026-00", "Dec", "2026-1"):
                with self.assertRaises(ValueError):
                    log.export_csv(month=bad)
                with self.assertRaises(ValueError):
                    log.summary(month=bad)

    def test_daily_dashboard(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = self._log(tmp).daily(3)
            self.assertEqual(len(rows), 3)
            self.assertEqual(rows[-1]["requests"], 1)
            self.assertEqual(rows[-1]["total_tokens"], 15)

    def test_daily_rejects_zero(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            self._log(tmp).daily(0)


class ParserTests(unittest.TestCase):
    def test_new_commands_parse(self):
        parser = build_parser()
        self.assertEqual(parser.parse_args(["review", "--offline"]).cmd,
                         "review")
        self.assertEqual(parser.parse_args(["test"]).cmd, "test")
        args = parser.parse_args(
            ["ask", "--context", "*.py", "--context", "README.md", "hi"])
        self.assertEqual(args.context, ["*.py", "README.md"])
        self.assertEqual(parser.parse_args(["usage", "--days", "7"]).days, 7)
        self.assertTrue(parser.parse_args(["config", "--profiles"]).profiles)

    def test_completions_cover_new_commands(self):
        from freeagent6.completions import COMMAND_FLAGS, generate
        self.assertIn("review", COMMAND_FLAGS)
        self.assertIn("test", COMMAND_FLAGS)
        self.assertIn("--context", COMMAND_FLAGS["ask"])
        for shell in ("bash", "zsh", "fish"):
            self.assertIn("review", generate(shell))


if __name__ == "__main__":
    unittest.main()


class CliV040Tests(unittest.TestCase):
    def run_cli(self, argv):
        import io
        from contextlib import redirect_stderr, redirect_stdout

        from freeagent6.cli import main
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue() + err.getvalue()

    def test_usage_days_cli(self):
        code, out = self.run_cli(["usage", "--days", "2", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["days"]), 2)

    def test_usage_bad_month_cli(self):
        code, out = self.run_cli(["usage", "--month", "2026-13"])
        self.assertEqual(code, 1)
        self.assertIn("invalid month", out)

    def test_test_command_cli_json(self):
        code, out = self.run_cli(
            ["test", "--command", "python3 -c 'print(2)'", "--json"])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["passed"])

    def test_config_profiles_cli(self):
        code, out = self.run_cli(["config", "--profiles", "--json"])
        self.assertEqual(code, 0)
        self.assertIn("profiles", json.loads(out))

    def test_review_no_changes_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            import os
            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                code, out = self.run_cli(["review", "--offline"])
            finally:
                os.chdir(cwd)
        self.assertEqual(code, 1)  # not a git repo / no diff: clean error

    def test_context_no_match_cli(self):
        code, out = self.run_cli(
            ["ask", "--context", "*.definitely-missing", "hi"])
        self.assertEqual(code, 1)
        self.assertIn("no files matched", out)
