"""Evening expansion: stats exclude/markdown, config --diff, usage
forecast. Each test mirrors the real moment: measuring production
code only, previewing a config import, asking "will I hit my cap?"."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from pathlib import Path

from freeagent6.cli import main
from freeagent6.completions import generate
from freeagent6.config import diff_configs
from freeagent6.offline import render_stats_markdown, repo_stats
from freeagent6.router import UsageLog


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


class StatsExpansionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "app.py").write_text("x = 1\ny = 2\n")
        (self.root / "README.md").write_text("# hi\n\nwords\n")
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_app.py").write_text(
            "def test_one():\n    assert True\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_exclude_for_code_only_and_production_views(self) -> None:
        code_only = repo_stats(self.root, exclude=["*.md"])
        langs = {row["language"] for row in code_only["languages"]}
        self.assertNotIn("Markdown", langs)
        prod = repo_stats(self.root, exclude=["tests"])
        self.assertEqual(prod["test_files"], 0)
        self.assertEqual(repo_stats(self.root)["test_files"], 1)

    def test_markdown_table_keeps_estimate_label(self) -> None:
        md = render_stats_markdown(repo_stats(self.root))
        self.assertIn("| Language | Files | Lines | Code | Share |", md)
        self.assertIn("| Python |", md)
        self.assertIn("~1 estimated", md)
        self.assertIn("heuristic", md)

    def test_cli_markdown_and_conflict(self) -> None:
        code, out, _ = run_cli(["stats", str(self.root),
                                "--format", "markdown"])
        self.assertEqual(code, 0)
        self.assertIn("## Repository stats", out)
        code, _, err = run_cli(["stats", str(self.root), "--json",
                                "--format", "markdown"])
        self.assertEqual(code, 2)
        self.assertIn("cannot be combined", err)


class ConfigDiffTests(unittest.TestCase):
    def test_added_removed_changed_and_profiles(self) -> None:
        before = {"monthly_budget_usd": 0, "max_steps": 25,
                  "profiles": {"offline": {"monthly_budget_usd": 0}}}
        after = {"monthly_budget_usd": 5,
                 "profiles": {"offline": {"monthly_budget_usd": 0},
                              "cloud": {"monthly_budget_usd": 2}}}
        result = diff_configs(before, after)
        self.assertFalse(result["identical"])
        self.assertEqual([r["key"] for r in result["added"]],
                         ["profiles.cloud.monthly_budget_usd"])
        self.assertEqual([r["key"] for r in result["removed"]],
                         ["max_steps"])
        self.assertEqual(result["changed"],
                         [{"key": "monthly_budget_usd", "from": 0, "to": 5}])
        self.assertTrue(diff_configs(before, before)["identical"])

    def test_cli_diff_exit_codes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "freeagent6.json").write_text(json.dumps(
                {"providers": ["ollama"], "monthly_budget_usd": 0}))
            other = root / "other.json"
            other.write_text(json.dumps(
                {"providers": ["ollama"], "monthly_budget_usd": 5}))
            code, out, _ = run_cli(["config", "--diff", str(other)],
                                   cwd=tmp)
            self.assertEqual(code, 1)
            self.assertIn("~ monthly_budget_usd: 0 -> 5", out)
            self.assertIn("--import", out)
            same = root / "same.json"
            same.write_text((root / "freeagent6.json").read_text())
            code, out, _ = run_cli(["config", "--diff", str(same)],
                                   cwd=tmp)
            self.assertEqual(code, 0)
            self.assertIn("identical", out)

    def test_diff_refuses_secret_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root / "bad.json"
            bad.write_text(json.dumps(
                {"providers": ["ollama"], "usage_log": "sk-" + "x" * 40}))
            code, _, err = run_cli(["config", "--diff", str(bad)], cwd=tmp)
            self.assertEqual(code, 1)
            self.assertIn("secret", err)
            self.assertNotIn("sk-" + "x" * 40, err)


class ForecastTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.log = UsageLog(Path(self.tmp.name) / "usage.jsonl")
        Path(self.tmp.name, "usage.jsonl").write_text(
            json.dumps({"date": "2026-12-10", "provider": "x",
                        "cost_usd": 1.0}) + "\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_straight_line_projection(self) -> None:
        result = self.log.forecast("2026-12", today=date(2026, 12, 10))
        self.assertEqual(result["days_elapsed"], 10)
        self.assertEqual(result["days_in_month"], 31)
        self.assertAlmostEqual(result["projected_month_end_usd"], 3.1)

    def test_past_month_forecasts_as_actual(self) -> None:
        result = self.log.forecast("2026-12", today=date(2027, 1, 5))
        self.assertEqual(result["projected_month_end_usd"], 1.0)
        self.assertEqual(result["days_elapsed"], 31)

    def test_future_month_is_an_error_not_a_guess(self) -> None:
        with self.assertRaisesRegex(ValueError, "future month"):
            self.log.forecast("2027-02", today=date(2026, 12, 10))

    def test_completions_cover_new_flags(self) -> None:
        bash = generate("bash")
        for flag in ("--forecast", "--diff", "--exclude", "--format"):
            self.assertIn(flag, bash)


if __name__ == "__main__":
    unittest.main()
