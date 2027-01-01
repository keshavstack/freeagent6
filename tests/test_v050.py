"""v0.5.0: stats, config export/import, budget alerts, profile validation.

All offline; secret-looking values below are synthetic test strings.
"""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout, suppress
from datetime import date
from pathlib import Path
from unittest import mock

from freeagent6.cli import build_parser, main
from freeagent6.completions import COMMAND_FLAGS, generate
from freeagent6.config import (
    Config,
    check_portable_config,
    exportable_config,
    find_secret_values,
    validate_config_data,
)
from freeagent6.offline import repo_stats
from freeagent6.router import budget_alert


def run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class ChdirTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self._cwd = os.getcwd()
        os.chdir(self.root)

    def tearDown(self) -> None:
        os.chdir(self._cwd)
        self.tmp.cleanup()


class StatsTests(ChdirTestCase):
    def test_languages_lines_and_largest(self) -> None:
        (self.root / "a.py").write_text("x = 1\n\ny = 2\n")
        (self.root / "b.py").write_text("z = 3\n")
        (self.root / "README.md").write_text("# Hi\ntext\n")
        result = repo_stats(self.root, top=2)
        self.assertEqual(result["total_files"], 3)
        self.assertEqual(result["total_lines"], 6)
        python = result["languages"][0]
        self.assertEqual(
            (python["language"], python["files"], python["lines"],
             python["code_lines"], python["blank_lines"]),
            ("Python", 2, 4, 3, 1))
        self.assertEqual(result["largest_files"][0]["file"], "a.py")
        self.assertEqual(len(result["largest_files"]), 2)

    def test_skips_git_deps_binary_and_symlinks(self) -> None:
        for skipped in (".git", "node_modules", "__pycache__", ".venv"):
            (self.root / skipped).mkdir()
            (self.root / skipped / "x.py").write_text("hidden = 1\n" * 50)
        (self.root / "blob.bin").write_bytes(b"\x00\x01\x02" * 100)
        (self.root / "real.py").write_text("visible = 1\n")
        with suppress(OSError):
            (self.root / "link.py").symlink_to(self.root / "real.py")
        result = repo_stats(self.root)
        self.assertEqual(result["total_files"], 1)
        self.assertEqual(result["skipped_binary"], 1)

    def test_test_count_estimate(self) -> None:
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_a.py").write_text(
            "def test_one():\n    pass\n\n"
            "async def test_two():\n    pass\n\n"
            "def helper():\n    pass\n")
        (self.root / "app.test.js").write_text(
            "test('works', () => {});\nit('also', () => {});\n")
        (self.root / "main.py").write_text("def test_not_counted():\n    pass\n")
        result = repo_stats(self.root)
        self.assertEqual(result["test_files"], 2)
        self.assertEqual(result["test_count_estimate"], 4)

    def test_single_file_missing_and_bad_top(self) -> None:
        target = self.root / "one.go"
        target.write_text("package main\n")
        result = repo_stats(target)
        self.assertEqual(result["languages"][0]["language"], "Go")
        with self.assertRaises(ValueError):
            repo_stats(self.root / "nope")
        with self.assertRaises(ValueError):
            repo_stats(self.root, top=0)

    def test_empty_dir_and_cli(self) -> None:
        code, out, _ = run_cli(["stats", str(self.root), "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["total_files"], 0)
        (self.root / "a.py").write_text("x = 1\n")
        code, out, _ = run_cli(["stats", str(self.root)])
        self.assertEqual(code, 0)
        self.assertIn("Python", out)
        self.assertIn("estimated", out)
        code, _, err = run_cli(["stats", str(self.root / "nope")])
        self.assertEqual(code, 1)
        self.assertIn("no such path", err)


class ConfigPortabilityTests(ChdirTestCase):
    def write_config(self, data: dict) -> Path:
        path = self.root / "freeagent6.json"
        path.write_text(json.dumps(data))
        return path

    def test_export_round_trip_with_profiles(self) -> None:
        self.write_config({
            "providers": ["ollama", "groq"], "monthly_budget_usd": 0,
            "budget_alert_usd": 1.5,
            "profiles": {"local": {"providers": ["ollama"]}}})
        exported = self.root / "export.json"
        code, out, _ = run_cli(["config", "--export", str(exported),
                                "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["profiles"], ["local"])
        data = json.loads(exported.read_text())
        self.assertEqual(data["budget_alert_usd"], 1.5)
        # Import it into a fresh directory.
        other = self.root / "other"
        other.mkdir()
        os.chdir(other)
        code, _, _ = run_cli(["config", "--import", str(exported)])
        self.assertEqual(code, 0)
        cfg = Config.load(other / "freeagent6.json")
        self.assertEqual([p.name for p in cfg.providers],
                         ["ollama", "groq"])
        self.assertEqual(cfg.budget_alert_usd, 1.5)

    def test_export_defaults_without_config_file(self) -> None:
        with mock.patch.dict(os.environ,
                             {"GEMINI_API_KEY": "synthetic-value"}):
            data = exportable_config()
        self.assertEqual(data["monthly_budget_usd"], 0)
        self.assertNotIn("synthetic-value", json.dumps(data))

    def test_export_refuses_secret_looking_values(self) -> None:
        self.write_config({
            "providers": ["ollama"],
            "provider_overrides": {"ollama": {
                "note": "sk-ant-" + "a" * 30}}})
        target = self.root / "export.json"
        code, _, err = run_cli(["config", "--export", str(target)])
        self.assertEqual(code, 1)
        self.assertIn("secret-looking", err)
        self.assertFalse(target.exists())

    def test_import_refuses_secrets_and_bad_json(self) -> None:
        bad = self.root / "bad.json"
        bad.write_text(json.dumps(
            {"providers": ["ollama"], "api_key": "synthetic"}))
        code, _, err = run_cli(["config", "--import", str(bad)])
        self.assertEqual(code, 1)
        self.assertTrue(err)
        self.assertFalse((self.root / "freeagent6.json").exists())
        bad.write_text("{not json")
        code, _, err = run_cli(["config", "--import", str(bad)])
        self.assertEqual(code, 1)
        self.assertIn("cannot read config import", err)
        with self.assertRaises(ValueError):
            check_portable_config({"providers": ["ollama"],
                                   "provider_overrides": {"ollama": {
                                       "base_url":
                                       "https://user:pass@example.com"}}})  # freeagent6:allow-secret (fake fixture)

    def test_import_overwrite_and_same_file_guards(self) -> None:
        source = self.root / "source.json"
        source.write_text(json.dumps({"providers": ["ollama"]}))
        self.write_config({"providers": ["groq"]})
        code, _, err = run_cli(["config", "--import", str(source)])
        self.assertEqual(code, 1)
        self.assertIn("--force", err)
        code, _, _ = run_cli(["config", "--import", str(source), "--force"])
        self.assertEqual(code, 0)
        code, _, err = run_cli(
            ["config", "--import", "freeagent6.json", "--force"])
        self.assertEqual(code, 1)
        self.assertIn("same file", err)

    def test_key_env_name_is_not_a_secret(self) -> None:
        # "free" is explicit since v0.5.4: a custom provider must say
        # whether it costs $0 instead of defaulting to free.
        data = {"providers": ["custom"], "provider_overrides": {"custom": {
            "kind": "openai", "base_url": "https://example.com/v1",
            "model": "m", "key_env": "CUSTOM_API_KEY", "free": True}}}
        self.assertEqual(find_secret_values(data), [])
        self.assertEqual(check_portable_config(data), data)

    def test_conflicting_config_flags(self) -> None:
        code, _, err = run_cli(["config", "--export", "x.json", "--check"])
        self.assertEqual(code, 2)
        self.assertIn("cannot be combined", err)


class ProfileValidationTests(unittest.TestCase):
    """Regression: unselected profile values used to pass validation."""

    def test_unselected_profile_bad_budget_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "monthly_budget_usd"):
            validate_config_data(
                {"profiles": {"x": {"monthly_budget_usd": -1}}})

    def test_unselected_profile_bad_provider_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown provider"):
            validate_config_data(
                {"profiles": {"x": {"providers": ["nope"]}}})

    def test_override_field_types_rejected(self) -> None:
        for spec in ({"model": 42}, {"free": "yes"},
                     {"price_per_mtok": -1}, {"key_env": 7}):
            with self.assertRaises(ValueError, msg=str(spec)):
                validate_config_data({"providers": ["ollama"],
                                      "provider_overrides":
                                      {"ollama": spec}})

    def test_budget_alert_config_and_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "freeagent6.json"
            path.write_text(json.dumps({"budget_alert_usd": 2}))
            self.assertEqual(Config.load(path).budget_alert_usd, 2.0)
            with mock.patch.dict(
                    os.environ, {"FREEAGENT6_BUDGET_ALERT_USD": "3.5"}):
                self.assertEqual(Config.load(path).budget_alert_usd, 3.5)
            path.write_text(json.dumps({"budget_alert_usd": -1}))
            with self.assertRaises(ValueError):
                Config.load(path)


class BudgetAlertTests(unittest.TestCase):
    def test_zero_budget_warns_on_any_paid_spend(self) -> None:
        self.assertIsNone(budget_alert(0.0, 0.0))
        alert = budget_alert(0.25, 0.0)
        assert alert is not None
        self.assertEqual(alert["level"], "paid-spend-at-zero-budget")

    def test_approaching_and_reached(self) -> None:
        self.assertIsNone(budget_alert(3.9, 5.0))
        approaching = budget_alert(4.0, 5.0)
        reached = budget_alert(5.0, 5.0)
        assert approaching is not None and reached is not None
        self.assertEqual(approaching["level"], "approaching-budget")
        self.assertEqual(reached["level"], "budget-reached")

    def test_explicit_threshold(self) -> None:
        self.assertIsNone(budget_alert(0.5, 5.0, alert_usd=1.0))
        alert = budget_alert(1.0, 5.0, alert_usd=1.0)
        assert alert is not None
        self.assertEqual(alert["level"], "alert-threshold")
        self.assertIsNone(budget_alert(0.0, 0.0, alert_usd=0.0))
        self.assertIsNotNone(budget_alert(0.01, 0.0, alert_usd=0.0))


class UsageAlertCliTests(ChdirTestCase):
    def setUp(self) -> None:
        super().setUp()
        log = self.root / ".freeagent6" / "usage.jsonl"
        log.parent.mkdir()
        today = date.today().isoformat()
        log.write_text(json.dumps({
            "date": today, "provider": "anthropic", "model": "m",
            "input_tokens": 10, "output_tokens": 5, "total_tokens": 15,
            "cost_usd": 0.5}) + "\n")

    def test_zero_budget_warning_text_and_json(self) -> None:
        code, _, err = run_cli(["usage"])
        self.assertEqual(code, 0)
        self.assertIn("WARNING", err)
        self.assertIn("$0", err)
        code, out, _ = run_cli(["usage", "--json"])
        payload = json.loads(out)
        self.assertEqual(payload["alert"]["level"],
                         "paid-spend-at-zero-budget")

    def test_alert_usd_flag_and_config_threshold(self) -> None:
        code, out, _ = run_cli(["usage", "--alert-usd", "1", "--json"])
        self.assertEqual(code, 0)
        self.assertIsNone(json.loads(out)["alert"])  # 0.5 < 1
        (self.root / "freeagent6.json").write_text(
            json.dumps({"budget_alert_usd": 0.5}))
        code, out, _ = run_cli(["usage", "--json"])
        self.assertEqual(json.loads(out)["alert"]["level"],
                         "alert-threshold")
        code, _, err = run_cli(["usage", "--alert-usd", "-1"])
        self.assertEqual(code, 1)
        self.assertIn("--alert-usd", err)

    def test_csv_stdout_stays_pure(self) -> None:
        code, out, err = run_cli(["usage", "--format", "csv"])
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("date,provider"))
        self.assertIn("WARNING", err)


class ParserAndCompletionsTests(unittest.TestCase):
    def test_new_flags_parse(self) -> None:
        parser = build_parser()
        self.assertEqual(parser.parse_args(["stats", "--top", "3"]).top, 3)
        self.assertEqual(
            parser.parse_args(["usage", "--alert-usd", "2"]).alert_usd, 2.0)
        args = parser.parse_args(["config", "--import", "x.json"])
        self.assertEqual(args.import_path, "x.json")

    def test_completions_cover_new_surface(self) -> None:
        self.assertIn("stats", COMMAND_FLAGS)
        self.assertIn("--alert-usd", COMMAND_FLAGS["usage"])
        self.assertIn("--export", COMMAND_FLAGS["config"])
        self.assertIn("--import", COMMAND_FLAGS["config"])
        for shell in ("bash", "zsh", "fish"):
            self.assertIn("stats", generate(shell))


if __name__ == "__main__":
    unittest.main()
