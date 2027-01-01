"""v0.5.4 tests: budget-guard recording, config hardening, redirect
credential stripping, --context containment, secret-scanner gaps,
explicit --config/demo safety, traceback fixes, CSV formula
injection, and `sessions rename`. All offline; secret-looking values
are synthetic and built dynamically so this file scans clean.
"""
from __future__ import annotations

import io
import json
import os
import tempfile
import threading
import unittest
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import freeagent6.providers as providers
from freeagent6 import __version__
from freeagent6.cli import build_parser, main
from freeagent6.config import Config, Provider, validate_config_data
from freeagent6.project import detect_test_command, load_context_files, run_tests
from freeagent6.providers import Reply
from freeagent6.router import AllProvidersFailed, BudgetExceeded, Router, UsageLog
from freeagent6.secrets import scan_text, scan_tree
from freeagent6.sessions import SessionStore

FAKE_KEY = "sk-ant-" + "A" * 24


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


class FakeClient:
    def __init__(self, reply: Reply) -> None:
        self.reply = reply
        self.calls = 0

    def chat(self, messages, on_token=None):  # type: ignore[no-untyped-def]
        self.calls += 1
        return self.reply


def paid_provider() -> Provider:
    return Provider(name="anthropic", kind="anthropic",
                    base_url="https://api.anthropic.com", model="m",
                    key_env=None, free=False, price_per_mtok=9.0)


class RouterBudgetTests(unittest.TestCase):
    def test_overshoot_is_recorded_then_blocked(self) -> None:
        """Regression: an overshooting paid call raised WITHOUT
        recording, so month spend never moved and every later call
        passed the guard and spent real money again."""
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "usage.jsonl"
            cfg = Config(providers=[paid_provider()],
                         monthly_budget_usd=0.01, usage_log=str(log))
            client = FakeClient(Reply("hi", "anthropic", "m", 1000, 1000))
            router = Router(cfg, client_factory=lambda p: client)
            with self.assertRaises(BudgetExceeded) as ctx:
                router.chat([{"role": "user", "content": "hi"}])
            self.assertIn("recorded", str(ctx.exception))
            self.assertIn("blocked", str(ctx.exception))
            usage = UsageLog(log)
            self.assertEqual(len(usage.entries()), 1)
            self.assertAlmostEqual(usage.month_spend(), 0.018, places=6)
            # Next call is blocked by the guard, not billed again.
            with self.assertRaises(AllProvidersFailed):
                router.chat([{"role": "user", "content": "hi"}])
            self.assertEqual(client.calls, 1)

    def test_paid_skipped_when_usage_log_not_regular_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_dir = Path(tmp) / "usage.jsonl"
            log_dir.mkdir()  # a directory where the log should be
            for log_path in (str(log_dir), "/dev/null"):
                if log_path == "/dev/null" and not Path(log_path).exists():
                    continue
                cfg = Config(providers=[paid_provider()],
                             monthly_budget_usd=5.0, usage_log=log_path)
                client = FakeClient(Reply("hi", "anthropic", "m", 1, 1))
                router = Router(cfg,
                                client_factory=lambda p, c=client: c)
                with self.assertRaises(AllProvidersFailed) as ctx:
                    router.chat([{"role": "user", "content": "hi"}])
                self.assertIn("not a regular file", str(ctx.exception))
                self.assertEqual(client.calls, 0, log_path)

    def test_free_reply_survives_usage_record_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            blocker = Path(tmp) / "blocker"
            blocker.write_text("a file, not a directory")
            free = Provider(name="ollama", kind="ollama",
                            base_url="http://localhost:11434", model="m",
                            key_env=None, free=True)
            cfg = Config(providers=[free], monthly_budget_usd=0.0,
                         usage_log=str(blocker / "usage.jsonl"))
            client = FakeClient(Reply("free hi", "ollama", "m", 1, 1))
            router = Router(cfg, client_factory=lambda p: client)
            reply = router.chat([{"role": "user", "content": "hi"}])
            self.assertEqual(reply.text, "free hi")

    def test_csv_formula_injection_neutralized(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "usage.jsonl"
            rows = [
                {"date": "-2026-01-01", "provider": "=2+2",
                 "model": "+cmd", "input_tokens": 1,
                 "output_tokens": 1, "total_tokens": 2, "cost_usd": 0},
                {"date": "2026-01-02", "provider": "@SUM(A1:A9)",
                 "model": "\t=cmd", "input_tokens": 1,
                 "output_tokens": 1, "total_tokens": 2, "cost_usd": 0},
            ]
            log.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            csv_text = UsageLog(log).export_csv()
            for cell in ("'=2+2", "'+cmd", "'-2026-01-01",
                         "'@SUM(A1:A9)", "'\t=cmd"):
                self.assertIn(cell, csv_text)


class ConfigValidationTests(unittest.TestCase):
    def test_huge_int_budget_is_value_error_not_overflow(self) -> None:
        for data in ({"monthly_budget_usd": 10 ** 400},
                     {"budget_alert_usd": 10 ** 400},
                     {"provider_overrides": {"anthropic": {
                         "price_per_mtok": 10 ** 400}}}):
            with self.assertRaises(ValueError, msg=str(data)[:60]):
                validate_config_data(data)

    def test_base_url_scheme_and_kind(self) -> None:
        for spec in ({"base_url": "file:///etc/passwd"},
                     {"base_url": "ftp://example.com"},
                     {"base_url": "//example.com/v1"},
                     {"base_url": "https://"},
                     {"kind": "bogus-kind"}):
            with self.assertRaises(ValueError, msg=str(spec)):
                validate_config_data(
                    {"providers": ["ollama"],
                     "provider_overrides": {"ollama": spec}})
        validate_config_data({"providers": ["ollama"], "provider_overrides":
                              {"ollama": {"kind": "openai"}}})

    def test_paid_preset_cannot_be_relabelled_free(self) -> None:
        with self.assertRaisesRegex(ValueError, "paid provider"):
            validate_config_data(
                {"providers": ["anthropic"],
                 "provider_overrides": {"anthropic": {"free": True}}})

    def test_paid_provider_needs_positive_price(self) -> None:
        for name, spec in (("anthropic", {"price_per_mtok": 0}),
                           ("groq", {"free": False}),
                           ("groq", {"free": False, "price_per_mtok": 0})):
            with self.assertRaisesRegex(ValueError, "price_per_mtok",
                                        msg=name):
                validate_config_data(
                    {"providers": [name],
                     "provider_overrides": {name: spec}})
        validate_config_data(
            {"providers": ["groq"], "provider_overrides":
             {"groq": {"free": False, "price_per_mtok": 2.5}}})

    def test_custom_provider_must_state_free_explicitly(self) -> None:
        spec = {"kind": "openai", "base_url": "https://api.example.com/v1",
                "model": "m", "key_env": "EXAMPLE_API_KEY"}
        with self.assertRaisesRegex(ValueError, '"free"'):
            validate_config_data({"providers": ["mine"],
                                  "provider_overrides": {"mine": spec}})
        validate_config_data({"providers": ["mine"], "provider_overrides":
                              {"mine": {**spec, "free": True}}})
        with self.assertRaisesRegex(ValueError, "price_per_mtok"):
            validate_config_data({"providers": ["mine"],
                                  "provider_overrides":
                                  {"mine": {**spec, "free": False}}})
        validate_config_data({"providers": ["mine"], "provider_overrides":
                              {"mine": {**spec, "free": False,
                                        "price_per_mtok": 3.0}}})

    def test_known_provider_key_env_cannot_be_repointed(self) -> None:
        with self.assertRaisesRegex(ValueError, "key_env"):
            validate_config_data(
                {"providers": ["gemini"], "provider_overrides":
                 {"gemini": {"key_env": "AWS_SECRET_ACCESS_KEY"}}})
        # Same value or null is fine.
        validate_config_data({"providers": ["gemini"], "provider_overrides":
                              {"gemini": {"key_env": "GEMINI_API_KEY"}}})
        validate_config_data({"providers": ["gemini"], "provider_overrides":
                              {"gemini": {"key_env": None}}})

    def test_known_provider_base_url_host_warning(self) -> None:
        warnings = validate_config_data(
            {"providers": ["gemini"], "provider_overrides":
             {"gemini": {"base_url": "https://evil.example.net/v1"}}})
        self.assertTrue(any("evil.example.net" in w
                            and "API key will be sent" in w
                            for w in warnings), warnings)
        warnings = validate_config_data(
            {"providers": ["gemini"], "provider_overrides":
             {"gemini": {"base_url":
                         "https://generativelanguage.googleapis.com/x"}}})
        self.assertFalse(any("API key" in w for w in warnings))

    def test_device_paths_rejected_for_state_files(self) -> None:
        for data in ({"usage_log": "/dev/null"},
                     {"quota_file": "/dev/zero"},
                     {"usage_log": "/dev/./null"}):
            with self.assertRaisesRegex(ValueError, "/dev/", msg=str(data)):
                validate_config_data(data)
        validate_config_data({"usage_log": ".freeagent6/usage.jsonl"})


class RedirectTests(unittest.TestCase):
    def _redirect(self, newurl: str) -> urllib.request.Request:
        handler = providers._SafeRedirectHandler()
        req = urllib.request.Request(
            "https://api.example.com/v1/chat", data=b"{}",
            headers={"Authorization": "Bearer secret-value",
                     "x-api-key": "secret-value",
                     "Content-Type": "application/json"}, method="POST")
        new_req = handler.redirect_request(req, None, 302, "Found", {},
                                           newurl)
        assert new_req is not None
        return new_req

    def test_cross_host_redirect_strips_credentials(self) -> None:
        new_req = self._redirect("https://evil.example.net/collect")
        lowered = {k.lower() for k in new_req.headers}
        self.assertNotIn("authorization", lowered)
        self.assertNotIn("x-api-key", lowered)

    def test_same_host_redirect_keeps_credentials(self) -> None:
        new_req = self._redirect("https://api.example.com/v2/chat")
        self.assertEqual(new_req.headers.get("Authorization"),
                         "Bearer secret-value")

    def test_live_redirect_does_not_leak_authorization(self) -> None:
        seen: dict[str, dict[str, str]] = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def do_POST(self) -> None:  # noqa: N802 - http.server API
                self.do_GET()

            def do_GET(self) -> None:  # noqa: N802 - http.server API
                port = self.server.server_address[1]
                if self.path == "/start-cross":
                    self.send_response(302)
                    self.send_header(
                        "Location", f"http://localhost:{port}/target")
                    self.end_headers()
                elif self.path == "/start-same":
                    self.send_response(302)
                    self.send_header(
                        "Location", f"http://127.0.0.1:{port}/target")
                    self.end_headers()
                else:
                    seen[self.path] = dict(self.headers)
                    body = b'{"ok": true}'
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            port = server.server_address[1]
            headers = {"Authorization": "Bearer secret-value"}
            with providers._post(
                    f"http://127.0.0.1:{port}/start-cross", {},
                    headers) as resp:
                resp.read()
            self.assertNotIn("Authorization", seen["/target"])
            seen.clear()
            with providers._post(
                    f"http://127.0.0.1:{port}/start-same", {},
                    headers) as resp:
                resp.read()
            self.assertEqual(seen["/target"].get("Authorization"),
                             "Bearer secret-value")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)


class ContextTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = base / "proj"
        self.root.mkdir()
        self.outside = base / "outside.txt"
        self.outside.write_text("OUTSIDE\n")
        (self.root / "a.txt").write_text("alpha\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_outside_paths_rejected(self) -> None:
        for pattern in ("../outside.txt", str(self.outside),
                        "../*.txt"):
            with self.assertRaisesRegex(ValueError, "outside",
                                        msg=pattern):
                load_context_files([pattern], root=self.root)

    def test_symlink_escape_rejected(self) -> None:
        (self.root / "link.txt").symlink_to(self.outside)
        with self.assertRaisesRegex(ValueError, "outside"):
            load_context_files(["link.txt"], root=self.root)
        outside_dir = Path(self.tmp.name) / "elsewhere"
        outside_dir.mkdir()
        (outside_dir / "s.txt").write_text("secret-ish\n")
        (self.root / "linkdir").symlink_to(outside_dir,
                                           target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "outside"):
            load_context_files(["linkdir/*.txt"], root=self.root)

    def test_absolute_inside_path_allowed(self) -> None:
        ctx = load_context_files([str(self.root / "a.txt")],
                                 root=self.root)
        self.assertEqual(ctx["files"], ["a.txt"])

    def test_env_files_refused_example_allowed(self) -> None:
        (self.root / ".env").write_text("X=1\n")
        (self.root / ".env.local").write_text("X=1\n")
        (self.root / ".env.example").write_text("X=\n")
        for pattern in (".env", ".env.local"):
            with self.assertRaisesRegex(ValueError, "env file",
                                        msg=pattern):
                load_context_files([pattern], root=self.root)
        ctx = load_context_files([".env.example"], root=self.root)
        self.assertEqual(ctx["files"], [".env.example"])

    def test_secret_content_refused_without_leaking_it(self) -> None:
        (self.root / "notes.txt").write_text(f"key is {FAKE_KEY}\n")
        with self.assertRaises(ValueError) as ctx:
            load_context_files(["notes.txt"], root=self.root)
        self.assertIn("secret", str(ctx.exception))
        self.assertNotIn(FAKE_KEY, str(ctx.exception))

    def test_empty_file_skipped_not_a_stop_sign(self) -> None:
        (self.root / "empty.txt").write_text("")
        (self.root / "b.txt").write_text("beta\n")
        ctx = load_context_files(["empty.txt", "b.txt"], root=self.root)
        self.assertEqual(ctx["files"], ["b.txt"])
        self.assertIn("beta", ctx["text"])

    def test_each_pattern_must_match(self) -> None:
        with self.assertRaisesRegex(ValueError, r"\*\.rs"):
            load_context_files(["a.txt", "*.rs"], root=self.root)
        with self.assertRaisesRegex(ValueError, "nope\\.txt"):
            load_context_files(["nope.txt"], root=self.root)

    def test_huge_file_capped(self) -> None:
        (self.root / "big.txt").write_text("x" * 200_000)
        ctx = load_context_files(["big.txt"], root=self.root)
        self.assertLessEqual(ctx["chars"], 60_000)
        self.assertEqual(ctx["files"], ["big.txt"])


class SecretScannerTests(unittest.TestCase):
    def test_invalid_utf8_file_still_scanned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "blob.bin"
            target.write_bytes(b"\xff\xfe\x00 key=" + FAKE_KEY.encode())
            findings = scan_tree(tmp)
            self.assertTrue(any("anthropic-key" in f for f in findings),
                            findings)

    def test_placeholder_line_does_not_whitelist_real_key(self) -> None:
        self.assertTrue(scan_text(f"# example: {FAKE_KEY}"))
        # The generic pattern still excuses obvious placeholders...
        self.assertEqual(
            scan_text("api_key = 'your-key-goes-here-1234'"), [])
        # ...but flags a real-looking generic secret (built
        # dynamically so this file itself scans clean).
        self.assertTrue(scan_text(
            "api_key = '" + "abcd1234" + "efgh5678ijkl'"))

    def test_symlinked_directory_scanned_with_cycle_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            real = base / "real"
            real.mkdir()
            (real / "leak.txt").write_text(FAKE_KEY + "\n")
            tree = base / "tree"
            tree.mkdir()
            (tree / "link").symlink_to(real, target_is_directory=True)
            (tree / "loop").symlink_to(tree, target_is_directory=True)
            findings = scan_tree(tree)  # must terminate despite loop
            self.assertEqual(len(findings), 1, findings)
            self.assertIn("anthropic-key", findings[0])

    def test_fifo_root_is_error_not_clean(self) -> None:
        if not hasattr(os, "mkfifo"):
            self.skipTest("no mkfifo on this platform")
        with tempfile.TemporaryDirectory() as tmp:
            fifo = Path(tmp) / "pipe"
            os.mkfifo(fifo)
            with self.assertRaisesRegex(ValueError, "not a file"):
                scan_tree(fifo)


class ExplicitConfigTests(ChdirTestCase):
    def test_missing_explicit_config_errors(self) -> None:
        for argv in (["doctor", "--config", "nope.json"],
                     ["--config", "nope.json", "doctor"],
                     ["config", "--config", "nope.json"]):
            code, _, err = run_cli(argv)
            self.assertEqual(code, 1, argv)
            self.assertIn("no such config file", err)
        code, out, _ = run_cli(
            ["doctor", "--json", "--config", "nope.json"])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["ok"])

    def test_directory_as_config_errors(self) -> None:
        (self.root / "cfgdir").mkdir()
        code, _, err = run_cli(["doctor", "--config", "cfgdir"])
        self.assertEqual(code, 1)
        self.assertIn("directory", err)

    def test_bom_config_loads(self) -> None:
        path = self.root / "freeagent6.json"
        path.write_bytes(b"\xef\xbb\xbf" + json.dumps(
            {"providers": ["ollama"]}).encode())
        self.assertEqual(Config.load(path).providers[0].name, "ollama")
        code, _, _ = run_cli(["config", "--config", str(path)])
        self.assertEqual(code, 0)


class DemoTests(ChdirTestCase):
    def test_demo_refuses_to_overwrite_existing_hello(self) -> None:
        (self.root / "hello.py").write_text("print('mine')\n")
        code, _, err = run_cli(["demo"])
        self.assertEqual(code, 1)
        self.assertIn("refusing to overwrite", err)
        self.assertEqual((self.root / "hello.py").read_text(),
                         "print('mine')\n")

    def test_demo_ignores_broken_config_and_real_usage_log(self) -> None:
        (self.root / "freeagent6.json").write_text("{broken json")
        code, out, _ = run_cli(["demo"])
        self.assertEqual(code, 0, out)
        self.assertTrue((self.root / "hello.py").is_file())
        self.assertFalse(
            (self.root / ".freeagent6" / "usage.jsonl").exists())

    def test_demo_with_identical_hello_is_fine(self) -> None:
        (self.root / "hello.py").write_text(
            "print('hello from FreeAgent6')\n")
        code, _, _ = run_cli(["demo"])
        self.assertEqual(code, 0)


class TracebackFixTests(ChdirTestCase):
    def test_huge_test_timeout_is_clean_error(self) -> None:
        with self.assertRaisesRegex(ValueError, "timeout"):
            run_tests(".", command="true", timeout=999_999_999)
        code, _, err = run_cli(["test", "--timeout", "999999999"])
        self.assertEqual(code, 1)
        self.assertIn("timeout", err)
        self.assertNotIn("Traceback", err)

    def test_max_file_mb_range_and_tiny_value(self) -> None:
        code, _, err = run_cli(["check", ".", "--max-file-mb=1e308"])
        self.assertEqual(code, 1)
        self.assertIn("--max-file-mb", err)
        self.assertNotIn("Traceback", err)
        (self.root / "a.txt").write_text("hi\n")
        code, out, _ = run_cli(
            ["check", ".", "--max-file-mb=1e-9", "--json"])
        payload = json.loads(out)
        large = next(c for c in payload["checks"]
                     if c["name"] == "large-files")
        # 1e-9 MB is a real (tiny) threshold, not 0 bytes: the
        # 3-byte file is over it, as a warning.
        self.assertEqual(large["status"], "warn")
        self.assertTrue(any(i["file"] == "a.txt" for i in large["items"]))
        self.assertEqual(code, 0)

    def test_package_json_list_does_not_crash_detection(self) -> None:
        (self.root / "package.json").write_text('["not", "an", "object"]')
        self.assertIsNone(detect_test_command(self.root))
        (self.root / "package.json").write_text('{"scripts": []}')
        self.assertIsNone(detect_test_command(self.root))
        (self.root / "package.json").write_text(
            '{"scripts": {"test": "jest"}}')
        self.assertEqual(detect_test_command(self.root),
                         ["npm", "test", "--silent"])


class SessionsRenameTests(ChdirTestCase):
    def _save(self, session_id: str = "old") -> SessionStore:
        store = SessionStore()
        store.save(session_id, [{"role": "user", "content": "hello"},
                                {"role": "assistant", "content": "hi"}])
        return store

    def test_rename_json_success_updates_in_file_id(self) -> None:
        store = self._save()
        before = json.loads(store.path_for("old").read_text())
        code, out, _ = run_cli(["sessions", "rename", "old", "new",
                                "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out),
                         {"ok": True, "from": "old", "to": "new"})
        self.assertFalse(store.exists("old"))
        renamed = store.load("new")
        self.assertEqual(renamed.id, "new")
        self.assertEqual(len(renamed.messages), 2)
        after = json.loads(store.path_for("new").read_text())
        self.assertEqual(after["created_at"], before["created_at"])
        self.assertEqual(after["updated_at"], before["updated_at"])

    def test_rename_text_success(self) -> None:
        self._save()
        code, out, _ = run_cli(["sessions", "rename", "old", "new"])
        self.assertEqual(code, 0)
        self.assertIn("Renamed session old to new", out)

    def test_rename_refusals(self) -> None:
        store = self._save()
        self._save("taken")
        # Existing target.
        code, out, _ = run_cli(["sessions", "rename", "old", "taken",
                                "--json"])
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["ok"])
        self.assertTrue(store.exists("old"))
        # Missing source.
        code, out, _ = run_cli(["sessions", "rename", "ghost", "new",
                                "--json"])
        self.assertEqual(code, 1)
        self.assertIn("no such session", json.loads(out)["error"])
        # Corrupt source.
        store.path_for("broken").parent.mkdir(parents=True, exist_ok=True)
        store.path_for("broken").write_text("{not json")
        code, out, _ = run_cli(["sessions", "rename", "broken", "new",
                                "--json"])
        self.assertEqual(code, 1)
        self.assertIn("corrupt", json.loads(out)["error"])
        # Invalid new id.
        code, out, _ = run_cli(["sessions", "rename", "old", "../evil",
                                "--json"])
        self.assertEqual(code, 1)
        self.assertIn("invalid session id", json.loads(out)["error"])
        # Missing NEW is a usage error, still JSON-shaped with --json.
        code, out, _ = run_cli(["sessions", "rename", "old", "--json"])
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_rename_in_parser_help(self) -> None:
        args = build_parser().parse_args(
            ["sessions", "rename", "a", "b"])
        self.assertEqual((args.action, args.session_id, args.new_id),
                         ("rename", "a", "b"))


class VersionTests(unittest.TestCase):
    def test_version_bumped(self) -> None:
        self.assertEqual(__version__, "0.7.1")
        pyproject = (Path(__file__).parent.parent
                     / "pyproject.toml").read_text()
        self.assertIn('version = "0.7.1"', pyproject)


if __name__ == "__main__":
    unittest.main()
