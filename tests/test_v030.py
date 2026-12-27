"""v0.3.0 tests: config validation, shell-gate hardening, transactions,
init/commit-msg, compaction, usage export, sessions show/delete, streaming."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from freeagent6 import __version__
from freeagent6.agent import Agent, compact_messages, parse_tool_call
from freeagent6.cli import main
from freeagent6.config import Config, validate_config_data
from freeagent6.context import context_summary, project_instructions
from freeagent6.project import fallback_commit_message, generate_commit_message, init_project
from freeagent6.providers import MockProvider, ProviderError, Reply
from freeagent6.router import Router, UsageLog
from freeagent6.sessions import SessionStore
from freeagent6.tools import ToolDenied, Tools


def run_cli(argv: list[str]) -> tuple[int, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue() + err.getvalue()


class VersionTests(unittest.TestCase):
    def test_version_is_semver(self) -> None:
        parts = __version__.split(".")
        self.assertEqual(len(parts), 3)
        self.assertTrue(all(part.isdigit() for part in parts))


class ConfigValidationTests(unittest.TestCase):
    def load(self, data: dict) -> Config:
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "freeagent6.json"
            path.write_text(json.dumps(data))
            with patch.dict(os.environ, {}, clear=False):
                os.environ.pop("FREEAGENT6_MONTHLY_BUDGET_USD", None)
                os.environ.pop("FREEAGENT6_PROFILE", None)
                return Config.load(path)

    def test_typo_key_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown config key"):
            self.load({"monthly_budjet_usd": 5})

    def test_providers_string_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "list of provider names"):
            self.load({"providers": "ollama"})

    def test_unknown_provider_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown provider"):
            self.load({"providers": ["nope"]})

    def test_custom_provider_needs_fields(self) -> None:
        with self.assertRaisesRegex(ValueError, "custom provider must define"):
            self.load({"providers": ["mine"],
                       "provider_overrides": {"mine": {"model": "x"}}})

    def test_custom_provider_complete_ok(self) -> None:
        cfg = self.load({"providers": ["mine"], "provider_overrides": {
            "mine": {"kind": "openai", "base_url": "http://localhost:9/v1",
                     "model": "m", "key_env": None, "free": True}}})
        self.assertEqual(cfg.providers[0].name, "mine")

    def test_negative_budget_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, ">= 0"):
            self.load({"monthly_budget_usd": -5})

    def test_bool_budget_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "must be a number"):
            self.load({"monthly_budget_usd": True})

    def test_max_steps_bounds(self) -> None:
        for bad in (0, -1, 1001, "many", 2.5):
            with self.assertRaises(ValueError):
                self.load({"max_steps": bad})

    def test_overrides_must_be_object(self) -> None:
        with self.assertRaisesRegex(ValueError, "must be an object"):
            self.load({"provider_overrides": []})

    def test_unknown_override_field_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown field"):
            self.load({"provider_overrides": {"ollama": {"modle": "x"}}})

    def test_duplicate_providers_warn(self) -> None:
        warnings = validate_config_data({"providers": ["ollama", "ollama"]})
        self.assertTrue(any("duplicate" in w for w in warnings))

    def test_bad_env_budget_clear_error(self) -> None:
        with patch.dict(os.environ,
                        {"FREEAGENT6_MONTHLY_BUDGET_USD": "lots"}), \
                self.assertRaisesRegex(ValueError, "FREEAGENT6_MONTHLY"):
            Config.load("/nonexistent/freeagent6.json")


class ShellGateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.tools = Tools(self.tmp.name, confirm=lambda prompt: False)
        Path(self.tmp.name, "a.txt").write_text("hello\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_substitution_needs_confirmation(self) -> None:
        with self.assertRaises(ToolDenied):
            self.tools.run_shell("ls $(echo pwned)")

    def test_chaining_needs_confirmation(self) -> None:
        with self.assertRaises(ToolDenied):
            self.tools.run_shell("ls && echo pwned")

    def test_redirection_needs_confirmation(self) -> None:
        with self.assertRaises(ToolDenied):
            self.tools.run_shell("cat a.txt > b.txt")

    def test_plain_safe_command_runs(self) -> None:
        self.assertIn("a.txt", self.tools.run_shell("ls"))

    def test_read_directory_clear_error(self) -> None:
        with self.assertRaisesRegex(ToolDenied, "is a directory"):
            self.tools.read_file(".")

    def test_list_missing_clear_error(self) -> None:
        with self.assertRaisesRegex(ToolDenied, "no such path"):
            self.tools.list_files("nope")

    def test_empty_edit_rejected(self) -> None:
        with self.assertRaisesRegex(ToolDenied, "must not be empty"):
            self.tools.preview_edit("a.txt", "", "X")

    def test_dispatch_bad_args_is_tool_denied(self) -> None:
        with self.assertRaises(ToolDenied):
            self.tools.dispatch("read_file", {"wrong": 1})
        with self.assertRaises(ToolDenied):
            self.tools.dispatch("read_file", "a.txt")  # type: ignore[arg-type]


class TransactionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "a.txt").write_text("alpha\n")
        self.tools = Tools(self.root, auto_approve=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_apply_edits_writes_all(self) -> None:
        result = self.tools.apply_edits([
            {"path": "a.txt", "old": "alpha", "new": "beta"},
            {"path": "sub/b.txt", "content": "new file\n"},
        ])
        self.assertIn("a.txt", result)
        self.assertEqual((self.root / "a.txt").read_text(), "beta\n")
        self.assertEqual((self.root / "sub/b.txt").read_text(), "new file\n")

    def test_invalid_edit_writes_nothing(self) -> None:
        with self.assertRaises(ToolDenied):
            self.tools.apply_edits([
                {"path": "a.txt", "old": "alpha", "new": "beta"},
                {"path": "missing.txt", "old": "x", "new": "y"},
            ])
        self.assertEqual((self.root / "a.txt").read_text(), "alpha\n")

    def test_dry_run_writes_nothing(self) -> None:
        tools = Tools(self.root, dry_run=True)
        out = tools.apply_edits([{"path": "a.txt", "content": "changed\n"}])
        self.assertIn("[dry-run]", out)
        self.assertEqual((self.root / "a.txt").read_text(), "alpha\n")

    def test_empty_edits_rejected(self) -> None:
        with self.assertRaises(ToolDenied):
            self.tools.apply_edits([])


class InitAndContextTests(unittest.TestCase):
    def test_init_creates_files_and_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            first = init_project(d)
            self.assertIn("freeagent6.json", first["created"])
            self.assertIn("AGENTS.md", first["created"])
            self.assertIn(".freeagent6/",
                          Path(d, ".gitignore").read_text())
            second = init_project(d)
            self.assertEqual(second["created"], [])
            self.assertIn("freeagent6.json", second["skipped"])
            cfg = Config.load(Path(d) / "freeagent6.json")
            self.assertEqual(cfg.monthly_budget_usd, 0.0)

    def test_agents_md_read_into_context(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            Path(d, "AGENTS.md").write_text("Always run the tests.\n")
            self.assertIn("Always run the tests", project_instructions(d))
            self.assertIn("Always run the tests", context_summary(d))

    def test_no_context_file_is_empty(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(project_instructions(d), "")


class CommitMsgTests(unittest.TestCase):
    DIFF = ("diff --git a/docs/guide.md b/docs/guide.md\n"
            "--- a/docs/guide.md\n+++ b/docs/guide.md\n"
            "@@ -1 +1 @@\n-old\n+new\n+more\n")

    def test_fallback_docs_message(self) -> None:
        msg = fallback_commit_message(self.DIFF)
        self.assertTrue(msg.startswith("docs"))
        self.assertIn("docs/guide.md", msg)

    def test_offline_generation(self) -> None:
        self.assertIn("guide.md", generate_commit_message(self.DIFF))

    def test_empty_diff_rejected(self) -> None:
        with self.assertRaises(ValueError):
            generate_commit_message("  ")

    def test_provider_failure_falls_back(self) -> None:
        cfg = Config.load("/nonexistent/freeagent6.json")
        router = Router(cfg, client_factory=lambda p: MockProvider(
            fail_first=99))
        self.assertIn("guide.md",
                      generate_commit_message(self.DIFF, router=router))


class CompactionTests(unittest.TestCase):
    def test_short_history_unchanged(self) -> None:
        msgs = [{"role": "system", "content": "s"},
                {"role": "user", "content": "hi"}]
        self.assertEqual(compact_messages(msgs), msgs)

    def test_long_history_compacted_keeps_recent(self) -> None:
        msgs = [{"role": "system", "content": "sys"}] + [
            {"role": "user", "content": f"message {i} " + "x" * 500}
            for i in range(40)]
        out = compact_messages(msgs, max_chars=5_000, keep_recent=4)
        self.assertLess(len(out), len(msgs))
        self.assertEqual(out[0]["content"], "sys")
        self.assertIn("compacted", out[1]["content"])
        self.assertEqual(out[-1]["content"], msgs[-1]["content"])

    def test_agent_compact(self) -> None:
        cfg = Config.load("/nonexistent/freeagent6.json")
        agent = Agent(Router(cfg, client_factory=lambda p: MockProvider()),
                      Tools("."), include_context=False)
        agent.messages += [{"role": "user", "content": "x" * 1000}
                           for _ in range(30)]
        self.assertTrue(agent.compact(max_chars=1_000))


class ParseToolCallTests(unittest.TestCase):
    def test_braces_inside_content(self) -> None:
        text = ('```tool\n{"tool": "write_file", "args": {"path": "a.py", '
                '"content": "x = {1: 2}\\n"}}\n```')
        call = parse_tool_call(text)
        self.assertIsNotNone(call)
        assert call is not None
        self.assertEqual(call["args"]["content"], "x = {1: 2}\n")

    def test_no_tool_block(self) -> None:
        self.assertIsNone(parse_tool_call("plain answer"))


class UsageExportTests(unittest.TestCase):
    def test_csv_export_and_corrupt_rows(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            log = UsageLog(Path(d) / "usage.jsonl")
            log.record(Reply("hi", "ollama", "m", 10, 5), 0.0)
            with open(log.path, "a") as f:
                f.write('{"date": "2026-12-01", "provider": "x",'
                        ' "input_tokens": "abc", "cost_usd": "zz"}\n')
            csv_text = log.export_csv()
            self.assertIn("date,provider,model", csv_text)
            self.assertIn("ollama", csv_text)
            summary = log.summary()  # corrupt numbers must not crash
            self.assertGreaterEqual(summary["requests"], 1)


class SessionCliTests(unittest.TestCase):
    def test_show_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as d, \
                patch.dict(os.environ, {"FREEAGENT6_SESSION_DIR": d}):
            SessionStore().save("demo", [
                {"role": "user", "content": "hello there"}])
            code, out = run_cli(["sessions", "show", "demo"])
            self.assertEqual(code, 0)
            self.assertIn("hello there", out)
            code, out = run_cli(["sessions", "delete", "demo", "--yes"])
            self.assertEqual(code, 0)
            self.assertFalse(SessionStore().exists("demo"))
            code, _ = run_cli(["sessions", "delete", "demo", "--yes"])
            self.assertEqual(code, 1)


class CliV030Tests(unittest.TestCase):
    def test_init_cli_json(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            code, out = run_cli(["init", d, "--json"])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(out)["ok"])
            self.assertTrue(Path(d, "AGENTS.md").is_file())

    def test_config_check_ok(self) -> None:
        code, out = run_cli(["config", "--check"])
        self.assertEqual(code, 0)
        self.assertIn("Config OK", out)

    def test_usage_csv_cli(self) -> None:
        code, out = run_cli(["usage", "--format", "csv"])
        self.assertEqual(code, 0)
        self.assertIn("date,provider,model", out)

    def test_doctor_fix_suggestions(self) -> None:
        code, out = run_cli(["doctor", "--fix"])
        # Exit code now reports readiness (0 = a free route is ready,
        # 1 = none is), which depends on the machine running the tests;
        # the deterministic cases live in test_v051.py.
        self.assertIn(code, (0, 1))
        self.assertIn("Fix suggestions", out)

    def test_stream_and_json_rejected(self) -> None:
        code, out = run_cli(["ask", "--stream", "--json", "hi"])
        self.assertEqual(code, 2)
        self.assertIn("cannot be combined", out)

    def test_commit_msg_offline_no_repo(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd()
            os.chdir(d)
            try:
                code, out = run_cli(["commit-msg", "--offline"])
            finally:
                os.chdir(cwd)
            self.assertEqual(code, 1)
            self.assertIn("git", out.lower())


class ProviderRobustnessTests(unittest.TestCase):
    def test_mock_429_is_provider_error(self) -> None:
        with self.assertRaises(ProviderError):
            MockProvider(fail_first=1).chat([{"role": "user",
                                              "content": "hi"}])


if __name__ == "__main__":
    unittest.main()
