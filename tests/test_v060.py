"""v0.6.0 tests: repo map, prompt templates, session rename, secret
scanner hardening, and per-provider usage stats (latency/success,
quota-reset honesty). All offline; secret fixtures are constructed,
never literal."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from freeagent6 import __version__
from freeagent6.cli import main
from freeagent6.completions import generate
from freeagent6.config import Config, Provider
from freeagent6.providers import MockProvider, Reply
from freeagent6.repomap import render_map_markdown, repo_map
from freeagent6.router import Router, UsageLog, quota_reset_info
from freeagent6.secrets import scan_text
from freeagent6.sessions import SessionStore, rename_session
from freeagent6.templates import apply_template, get_template, list_templates


def run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class RepoMapTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "app.py").write_text(
            "class Auth:\n    def login(self):\n        pass\n"
            "    def logout(self):\n        pass\n\n"
            "def main():\n    pass\n")
        (self.root / "web.ts").write_text(
            "export function render() {}\n"
            "export class Widget {}\n"
            "const helper = () => 1;\n"
            "  function nested() {}\n")
        (self.root / "main.go").write_text(
            "package main\nfunc Run() {}\ntype Server struct {}\n")
        (self.root / "lib.rs").write_text(
            "pub fn start() {}\npub struct Engine;\n")
        (self.root / "notes.md").write_text("# not code\n")
        (self.root / ".env").write_text("SECRET=do-not-read-me\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_python_symbols_and_methods(self) -> None:
        result = repo_map(self.root)
        app = next(f for f in result["files"] if f["file"] == "app.py")
        self.assertEqual([s["name"] for s in app["symbols"]],
                         ["Auth", "main"])
        self.assertEqual(app["symbols"][0]["methods"], ["login", "logout"])
        self.assertGreater(result["estimated_tokens"], 0)

    def test_other_languages_top_level_only(self) -> None:
        result = repo_map(self.root)
        by_file = {f["file"]: [s["name"] for s in f["symbols"]]
                   for f in result["files"]}
        self.assertEqual(by_file["web.ts"], ["render", "Widget", "helper"])
        self.assertEqual(by_file["main.go"], ["Run", "Server"])
        self.assertEqual(by_file["lib.rs"], ["start", "Engine"])
        self.assertNotIn("notes.md", by_file)

    def test_secret_file_named_never_read(self) -> None:
        result = repo_map(self.root)
        env = next(f for f in result["files"] if f["file"] == ".env")
        self.assertTrue(env["secret_file"])
        self.assertEqual(env["symbols"], [])
        self.assertNotIn("do-not-read-me", render_map_markdown(result))

    def test_exclude_max_files_and_missing_path(self) -> None:
        result = repo_map(self.root, exclude=["*.ts", "*.go"])
        names = {f["file"] for f in result["files"]}
        self.assertNotIn("web.ts", names)
        self.assertNotIn("main.go", names)
        capped = repo_map(self.root, max_files=2)
        self.assertEqual(capped["total_files"], 2)
        self.assertTrue(capped["truncated"])
        with self.assertRaises(ValueError):
            repo_map(self.root / "nope")
        with self.assertRaises(ValueError):
            repo_map(self.root, max_files=0)

    def test_broken_python_still_listed(self) -> None:
        (self.root / "broken.py").write_text("def nope(:\n")
        result = repo_map(self.root)
        broken = next(f for f in result["files"]
                      if f["file"] == "broken.py")
        self.assertEqual(broken["symbols"], [])

    def test_cli_json_markdown_and_output_guard(self) -> None:
        code, out, _ = run_cli(["map", str(self.root), "--json"])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["ok"])
        code, out, _ = run_cli(
            ["map", str(self.root), "--format", "markdown"])
        self.assertEqual(code, 0)
        self.assertIn("Repo map", out)
        target = self.root / "MAP.md"
        code, _, _ = run_cli(
            ["map", str(self.root), "--output", str(target)])
        self.assertEqual(code, 0)
        code, _, err = run_cli(
            ["map", str(self.root), "--output", str(target)])
        self.assertEqual(code, 1)  # never clobber without --force
        self.assertIn("--force", err)
        code, _, _ = run_cli(["map", str(self.root), "--json",
                              "--format", "markdown"])
        self.assertEqual(code, 2)


class TemplateTests(unittest.TestCase):
    def test_list_show_apply(self) -> None:
        names = [t["name"] for t in list_templates()]
        self.assertEqual(names, ["docs", "explain", "fix", "refactor",
                                 "review", "tests"])
        wrapped = apply_template("fix", "login 500s")
        self.assertIn("reproduce", wrapped.lower())
        self.assertIn("login 500s", wrapped)
        self.assertEqual(get_template("REVIEW")["name"], "review")

    def test_unknown_and_empty(self) -> None:
        with self.assertRaises(ValueError) as ctx:
            apply_template("nope", "x")
        self.assertIn("review", str(ctx.exception))
        with self.assertRaises(ValueError):
            apply_template("fix", "   ")

    def test_cli(self) -> None:
        code, out, _ = run_cli(["templates"])
        self.assertEqual(code, 0)
        self.assertIn("review", out)
        code, out, _ = run_cli(["templates", "show", "tests", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["name"], "tests")
        code, _, err = run_cli(["templates", "show"])
        self.assertEqual(code, 2)
        code, _, err = run_cli(["ask", "--template", "nope", "hi"])
        self.assertEqual(code, 1)
        self.assertIn("unknown template", err)


class SessionRenameTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = SessionStore(Path(self.tmp.name))
        self.store.save("old", [{"role": "user", "content": "hello"}])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_rename_preserves_messages_and_timestamps(self) -> None:
        before = self.store.load("old")
        renamed = rename_session(self.store, "old", "new-name")
        self.assertEqual(renamed.messages, before.messages)
        self.assertEqual(renamed.created_at, before.created_at)
        self.assertFalse(self.store.exists("old"))
        self.assertEqual(self.store.load("new-name").id, "new-name")

    def test_rename_refuses_overwrite_same_and_corrupt(self) -> None:
        self.store.save("taken", [])
        with self.assertRaises(ValueError):
            rename_session(self.store, "old", "taken")
        with self.assertRaises(ValueError):
            rename_session(self.store, "old", "old")
        (Path(self.tmp.name) / "bad.json").write_text("{not json")
        with self.assertRaises(ValueError):
            rename_session(self.store, "bad", "fresh")
        with self.assertRaises(FileNotFoundError):
            rename_session(self.store, "ghost", "fresh")

    def test_cli_rename(self) -> None:
        with mock.patch.dict(os.environ,
                             {"FREEAGENT6_SESSION_DIR": self.tmp.name}):
            code, out, _ = run_cli(
                ["sessions", "rename", "old", "--as", "renamed"])
            self.assertEqual(code, 0)
            self.assertIn("renamed", out)
            code, _, _ = run_cli(["sessions", "rename", "renamed"])
            self.assertEqual(code, 2)


class SecretHardeningTests(unittest.TestCase):
    def fake(self, prefix: str, n: int = 40) -> str:
        return prefix + "aB3" * (n // 3 + 1)

    def test_new_token_shapes(self) -> None:
        cases = [
            ("groq-key", self.fake("gsk_")),
            ("openrouter-key", self.fake("sk-or-v1-")),
            ("gitlab-token", self.fake("glpat-", 24)),
            ("stripe-key", self.fake("sk_live_", 24)),
            ("npm-token", self.fake("npm_")),
            ("pypi-token", self.fake("pypi-", 60)),
            ("huggingface-token", self.fake("hf_", 34)),
            ("jwt", "eyJ" + "a" * 12 + ".eyJ" + "b" * 12 + "." + "c" * 12),
            ("slack-webhook",
             "https://hooks.slack.com/services/T" + "A" * 24),
            ("discord-webhook",
             "https://discord.com/api/webhooks/123456/" + "a" * 44),
            ("url-credentials",
             "postgres://user:" + "s3cret" + "pass@db.internal/x"),
            ("private-key",
             "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----"),
        ]
        for name, value in cases:
            findings = scan_text(f"value = {value}")
            self.assertEqual(len(findings), 1, (name, findings))
            self.assertIn(name, findings[0])

    def test_one_leak_one_finding(self) -> None:
        line = "api_key = '" + self.fake("gsk_") + "'"
        self.assertEqual(len(scan_text(line)), 1)

    def test_allow_marker_is_per_line(self) -> None:
        fake = self.fake("gsk_")
        text = (f"fixture = '{fake}'  # freeagent6:allow-secret\n"
                f"real = '{fake}'\n")
        findings = scan_text(text)
        self.assertEqual(len(findings), 1)
        self.assertIn(":2:", findings[0])


class UsageStatsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.log = UsageLog(Path(self.tmp.name) / "usage.jsonl")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_latency_success_and_failure_accounting(self) -> None:
        self.log.record(Reply("ok", "groq", "m", 10, 5), 0.0,
                        latency_ms=100.0)
        self.log.record(Reply("ok", "groq", "m", 10, 5), 0.0,
                        latency_ms=300.0)
        self.log.record_failure("groq", "m", latency_ms=50.0, status=429)
        summary = self.log.summary()
        groq = summary["by_provider"]["groq"]
        self.assertEqual(summary["requests"], 2)  # successes only
        self.assertEqual(groq["attempts"], 3)
        self.assertEqual(groq["failures"], 1)
        self.assertAlmostEqual(groq["success_rate"], 2 / 3, places=3)
        self.assertEqual(groq["avg_latency_ms"], 150.0)
        self.assertEqual(self.log.today_requests("groq"), 3)  # attempts
        self.assertEqual(self.log.daily(1)[0]["requests"], 2)
        csv_text = self.log.export_csv()
        self.assertIn("ok,latency_ms", csv_text.splitlines()[0])
        self.assertIn("false", csv_text)

    def test_legacy_entries_still_count(self) -> None:
        path = Path(self.tmp.name) / "usage.jsonl"
        path.write_text(json.dumps(
            {"date": "2999-01-01", "provider": "ollama", "model": "m",
             "input_tokens": 1, "output_tokens": 2, "cost_usd": 0}) + "\n")
        summary = self.log.summary(month="2999-01")
        self.assertEqual(summary["requests"], 1)
        self.assertIsNone(
            summary["by_provider"]["ollama"]["avg_latency_ms"])

    def test_quota_reset_info_is_explicit(self) -> None:
        info = quota_reset_info(
            datetime(2026, 12, 30, 16, 51, tzinfo=timezone.utc))
        self.assertEqual(info["today"], "2026-12-30")
        self.assertTrue(info["local_reset_at"].startswith("2026-12-31"))
        self.assertIn("provider", info["note"])

    def test_router_records_failure_then_success(self) -> None:
        def provider(name: str) -> Provider:
            return Provider(name=name, kind="openai", base_url="http://x",
                            model="m", key_env=None, free=True)
        cfg = Config(providers=[provider("groq"), provider("gemini")])
        mocks = {"groq": MockProvider(fail_first=99),
                 "gemini": MockProvider(["from gemini"])}
        router = Router(cfg, client_factory=lambda p: mocks[p.name],
                        usage=self.log)
        self.assertEqual(
            router.chat([{"role": "user", "content": "hi"}]).text,
            "from gemini")
        entries = self.log.entries()
        self.assertEqual([e["ok"] for e in entries], [False, True])
        self.assertTrue(all("latency_ms" in e for e in entries))


class WiringTests(unittest.TestCase):
    def test_version_and_completions(self) -> None:
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")
        for shell in ("bash", "zsh", "fish"):
            script = generate(shell)
            self.assertIn("map", script)
            self.assertIn("templates", script)
        self.assertIn("--template", generate("bash"))


if __name__ == "__main__":
    unittest.main()
