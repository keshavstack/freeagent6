"""Tests for the v0.2.0 features: sessions, dry-run diffs, profiles, models,
config, completions, --json output, error hints, estimation, and health."""
import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))

from freeagent6 import __version__
from freeagent6.agent import Agent
from freeagent6.cli import build_parser, main
from freeagent6.completions import COMMAND_FLAGS, generate
from freeagent6.config import FREE_MODELS, Config, Provider
from freeagent6.providers import (
    MockProvider,
    ProviderError,
    Reply,
    estimate_cost,
    estimate_tokens,
    health,
    hint_for_error,
)
from freeagent6.router import AllProvidersFailed, Router, UsageLog
from freeagent6.sessions import SessionStore, list_sessions, load_session, save_session
from freeagent6.tools import ToolDenied, Tools

ROOT = Path(__file__).parent.parent
KEY_ENVS = ["GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY",
            "ANTHROPIC_API_KEY", "FREEAGENT6_PROFILE",
            "FREEAGENT6_MONTHLY_BUDGET_USD", "FREEAGENT6_SESSION_DIR"]


def provider(name="gemini", kind="openai", key_env="GEMINI_API_KEY", **kw):
    return Provider(name=name, kind=kind, base_url="http://x.test",
                    model=kw.pop("model", "m-1"), key_env=key_env, **kw)


class CleanEnvTestCase(unittest.TestCase):
    def setUp(self):
        self._saved = {k: os.environ.pop(k, None) for k in KEY_ENVS}

    def tearDown(self):
        for k, v in self._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class VersionTests(unittest.TestCase):
    def test_version_consistent_everywhere(self):
        pyproject = (ROOT / "pyproject.toml").read_text()
        self.assertIn(f'version = "{__version__}"', pyproject)
        self.assertIn("https://github.com/keshavstack/freeagent6", pyproject)
        self.assertIn("dependencies = []", pyproject)  # zero runtime deps

    def test_install_script_safe(self):
        script = ROOT / "install.sh"
        text = script.read_text()
        self.assertTrue(text.startswith("#!/bin/sh"),
                        "install.sh must keep its POSIX shebang")
        self.assertIn("pipx", text)
        self.assertIn("3, 10", text)
        self.assertNotIn("curl", text)
        self.assertNotIn("wget", text)
        if not os.access(script, os.X_OK):
            # GitHub web uploads strip the executable bit and there is no
            # way to restore it from the web UI; `sh install.sh` still
            # works and `pip install` is the primary install path. All
            # content checks above still ran; only the exec-bit check is
            # skipped, with this reason, never silently.
            self.skipTest("install.sh executable bit absent (web-uploaded "
                          "repos may strip it; pip install is primary)")


class SessionTests(unittest.TestCase):
    def test_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            msgs = [{"role": "system", "content": "s"},
                    {"role": "user", "content": "hello there"}]
            save_session("alpha", msgs, root=d)
            self.assertTrue((Path(d) / "alpha.json").is_file())
            loaded = load_session("alpha", root=d)
            self.assertEqual(loaded.messages, msgs)
            self.assertGreater(loaded.created_at, 0)

    def test_list_sorted_recent_first_with_title(self):
        with tempfile.TemporaryDirectory() as d:
            store = SessionStore(d)
            store.save("one", [{"role": "user", "content": "first task"}])
            store.save("two", [{"role": "user", "content": "second task"}])
            listing = list_sessions(root=d)
            self.assertEqual([s["id"] for s in listing], ["two", "one"])
            self.assertEqual(listing[0]["title"], "second task")
            self.assertEqual(listing[0]["messages"], 1)

    def test_created_at_preserved_on_resave(self):
        with tempfile.TemporaryDirectory() as d:
            store = SessionStore(d)
            first = store.save("s", [{"role": "user", "content": "a"}])
            second = store.save("s", [{"role": "user", "content": "b"}])
            self.assertEqual(first.created_at, second.created_at)
            self.assertGreaterEqual(second.updated_at, first.updated_at)

    def test_invalid_id_and_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in ("../escape", "a/b", "", "-leading", "has space"):
                with self.assertRaises(ValueError):
                    save_session(bad, [], root=d)

    def test_missing_and_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileNotFoundError):
                load_session("nope", root=d)
            Path(d, "bad.json").write_text("{not json")
            with self.assertRaises(ValueError):
                load_session("bad", root=d)
            self.assertEqual(list_sessions(root=d), [])  # corrupt skipped

    def test_agent_resumes_initial_messages(self):
        with tempfile.TemporaryDirectory() as d:
            history = [{"role": "system", "content": "sys"},
                       {"role": "user", "content": "earlier question"},
                       {"role": "assistant", "content": "earlier answer"}]
            cfg = Config(providers=[provider("ollama", kind="ollama",
                                             key_env=None)])
            router = Router(cfg, client_factory=lambda p: MockProvider(["ok"]),
                            usage=UsageLog(Path(d) / "u.jsonl"))
            agent = Agent(router, Tools(d), include_context=False,
                          initial_messages=history)
            self.assertEqual(agent.messages, history)
            agent.run("follow up")
            self.assertEqual(agent.messages[3]["content"], "follow up")


class ToolPreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_preview_write_new_and_existing(self):
        tools = Tools(self.root, confirm=lambda prompt: False)
        diff = tools.preview_write("a.py", "x = 1\n")
        self.assertIn("+++ b/a.py", diff)
        self.assertIn("+x = 1", diff)
        self.assertFalse((self.root / "a.py").exists())  # nothing applied
        (self.root / "a.py").write_text("x = 1\n")
        diff = tools.preview_write("a.py", "x = 2\n")
        self.assertIn("-x = 1", diff)
        self.assertIn("+x = 2", diff)

    def test_preview_edit_and_missing_target(self):
        (self.root / "a.py").write_text("x = 1\n")
        tools = Tools(self.root)
        self.assertIn("+x = 2", tools.preview_edit("a.py", "x = 1", "x = 2"))
        with self.assertRaises(ToolDenied):
            tools.preview_edit("a.py", "nope", "y")

    def test_dry_run_write_edit_shell_apply_nothing(self):
        (self.root / "a.py").write_text("x = 1\n")
        tools = Tools(self.root, confirm=lambda prompt: False, dry_run=True)
        out = tools.write_file("b.py", "y = 2\n")
        self.assertIn("[dry-run]", out)
        self.assertIn("+y = 2", out)
        self.assertFalse((self.root / "b.py").exists())
        out = tools.edit_file("a.py", "x = 1", "x = 9")
        self.assertIn("+x = 9", out)
        self.assertEqual((self.root / "a.py").read_text(), "x = 1\n")
        out = tools.run_shell("touch pwned")
        self.assertEqual(out, "[dry-run] would run: touch pwned")
        self.assertFalse((self.root / "pwned").exists())

    def test_dry_run_still_blocks_dangerous(self):
        tools = Tools(self.root, dry_run=True)
        with self.assertRaises(ToolDenied):
            tools.run_shell("rm -rf /")


class ProfileConfigTests(CleanEnvTestCase):
    def write_config(self, d):
        path = Path(d) / "freeagent6.json"
        path.write_text(json.dumps({
            "providers": ["ollama", "gemini"],
            "monthly_budget_usd": 0,
            "max_steps": 25,
            "provider_overrides": {"ollama": {"model": "base-model"}},
            "profiles": {
                "local": {"providers": ["ollama"], "max_steps": 7,
                          "provider_overrides": {"ollama": {"model": "tiny"}}},
                "cloud": {"providers": ["groq"], "monthly_budget_usd": 2},
            },
        }))
        return str(path)

    def test_profile_overrides_everything(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Config.load(self.write_config(d), profile="local")
            self.assertEqual(cfg.profile, "local")
            self.assertEqual([p.name for p in cfg.providers], ["ollama"])
            self.assertEqual(cfg.providers[0].model, "tiny")
            self.assertEqual(cfg.max_steps, 7)
            self.assertEqual(cfg.profiles, ["cloud", "local"])

    def test_profile_from_env_and_budget(self):
        with tempfile.TemporaryDirectory() as d:
            os.environ["FREEAGENT6_PROFILE"] = "cloud"
            cfg = Config.load(self.write_config(d))
            self.assertEqual([p.name for p in cfg.providers], ["groq"])
            self.assertEqual(cfg.monthly_budget_usd, 2.0)

    def test_unknown_profile_clean_error(self):
        with tempfile.TemporaryDirectory() as d, \
                self.assertRaisesRegex(ValueError, "available profiles"):
            Config.load(self.write_config(d), profile="nope")

    def test_public_dict_never_contains_key_value(self):
        os.environ["GEMINI_API_KEY"] = "super-secret-value-123"
        cfg = Config.load("/nonexistent.json")
        blob = json.dumps(cfg.to_public_dict())
        self.assertNotIn("super-secret-value-123", blob)
        gemini = next(p for p in cfg.to_public_dict()["providers"]
                      if p["name"] == "gemini")
        self.assertTrue(gemini["key_set"])
        self.assertEqual(gemini["key_env"], "GEMINI_API_KEY")


class EstimationTests(unittest.TestCase):
    def test_estimate_tokens_text_and_messages(self):
        self.assertEqual(estimate_tokens(""), 0)
        self.assertEqual(estimate_tokens("abcd"), 1)
        self.assertEqual(estimate_tokens("a" * 41), 11)
        msgs = [{"role": "user", "content": "abcd"},
                {"role": "assistant", "content": "abcdefgh"}]
        self.assertEqual(estimate_tokens(msgs), (4 + 1) + (4 + 2))

    def test_estimate_cost_free_and_paid(self):
        self.assertEqual(estimate_cost(1_000_000, 1_000_000, 0.0), 0.0)
        self.assertAlmostEqual(estimate_cost(500_000, 500_000, 9.0), 9.0)
        reply = Reply("hi", "anthropic", "m", 1000, 1000)
        self.assertEqual(reply.total_tokens, 2000)
        self.assertAlmostEqual(reply.estimated_cost(10.0), 0.02)

    def test_usage_summary_tokens_and_cost(self):
        with tempfile.TemporaryDirectory() as d:
            log = UsageLog(Path(d) / "u.jsonl")
            log.record(Reply("a", "groq", "m", 100, 50), 0.0)
            log.record(Reply("b", "anthropic", "m", 1000, 500), 0.0135)
            summary = log.summary()
            self.assertEqual(summary["requests"], 2)
            self.assertEqual(summary["total_tokens"], 1650)
            self.assertAlmostEqual(summary["estimated_cost_usd"], 0.0135)
            self.assertEqual(summary["by_provider"]["groq"]["requests_today"], 1)
            self.assertEqual(summary["by_provider"]["anthropic"]["input_tokens"],
                             1000)


class HintTests(CleanEnvTestCase):
    def test_401_hint_mentions_key_env(self):
        hint = hint_for_error(401, provider())
        self.assertIn("GEMINI_API_KEY", hint)
        self.assertIn("check your API key", hint)

    def test_429_hint_mentions_fallback(self):
        self.assertIn("falls back", hint_for_error(429, provider()))

    def test_connection_hint_ollama_serve(self):
        ollama = provider("ollama", kind="ollama", key_env=None)
        self.assertIn("ollama serve", hint_for_error(None, ollama))

    def test_404_hint_ollama_pull(self):
        ollama = provider("ollama", kind="ollama", key_env=None, model="qwen3-coder")
        self.assertIn("ollama pull qwen3-coder", hint_for_error(404, ollama))
        self.assertIn("freeagent6 models", hint_for_error(404, provider()))

    def test_router_failure_carries_hints(self):
        with tempfile.TemporaryDirectory() as d:
            class Denied:
                def chat(self, messages, on_token=None):
                    raise ProviderError("HTTP 401: bad key", status=401)
            cfg = Config(providers=[provider()])
            os.environ["GEMINI_API_KEY"] = "whatever"
            router = Router(cfg, client_factory=lambda p: Denied(),
                            usage=UsageLog(Path(d) / "u.jsonl"))
            with self.assertRaises(AllProvidersFailed) as ctx:
                router.chat([{"role": "user", "content": "hi"}])
            self.assertTrue(ctx.exception.hints)
            self.assertIn("Hints:", str(ctx.exception))
            self.assertIn("GEMINI_API_KEY", ctx.exception.hints[0])


class FakeResponse:
    def __init__(self, status=200):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class HealthTests(CleanEnvTestCase):
    def test_ollama_ping_via_injected_opener(self):
        seen = []

        def opener(req, timeout=None):
            seen.append(req.full_url)
            return FakeResponse(200)

        ollama = provider("ollama", kind="ollama", key_env=None)
        ollama.base_url = "http://localhost:11434"
        info = health(ollama, opener=opener)
        self.assertTrue(info["ready"])
        self.assertEqual(info["status"], "running")
        self.assertEqual(seen, ["http://localhost:11434/api/tags"])

    def test_ollama_unreachable_hint(self):
        def opener(req, timeout=None):
            raise urllib.error.URLError("refused")

        ollama = provider("ollama", kind="ollama", key_env=None)
        info = health(ollama, opener=opener)
        self.assertFalse(info["ready"])
        self.assertIn("ollama serve", info["hint"])

    def test_remote_configured_without_network(self):
        os.environ["GEMINI_API_KEY"] = "whatever"

        def opener(req, timeout=None):  # must not be called when not live
            raise AssertionError("network used")

        info = health(provider(), opener=opener)
        self.assertEqual(info["status"], "configured")
        self.assertTrue(info["ready"])

    def test_remote_missing_key(self):
        info = health(provider())
        self.assertEqual(info["status"], "missing-key")
        self.assertFalse(info["ready"])

    def test_remote_live_check_and_401(self):
        os.environ["GEMINI_API_KEY"] = "whatever"
        ok = health(provider(), live=True,
                    opener=lambda req, timeout=None: FakeResponse(200))
        self.assertEqual(ok["status"], "ok")
        bad = health(provider(), live=True,
                     opener=lambda req, timeout=None: FakeResponse(401))
        self.assertEqual(bad["status"], "error")
        self.assertIn("GEMINI_API_KEY", bad["hint"])


class ModelsCompletionsTests(unittest.TestCase):
    def test_free_models_catalog(self):
        self.assertIn("ollama", FREE_MODELS)
        self.assertNotIn("anthropic", FREE_MODELS)  # no free API tier
        for models in FREE_MODELS.values():
            self.assertTrue(models)
            for m in models:
                self.assertTrue(m["free"])
                self.assertTrue(m["model"])

    def test_completions_cover_commands_and_flags(self):
        for shell in ("bash", "zsh", "fish"):
            script = generate(shell)
            for cmd, flags in COMMAND_FLAGS.items():
                self.assertIn(cmd, script, f"{shell} missing {cmd}")
                for flag in flags:
                    self.assertIn(flag.lstrip("-"), script,
                                  f"{shell} missing {flag}")
        self.assertIn("complete -F _freeagent6 freeagent6", generate("bash"))
        self.assertIn("#compdef freeagent6", generate("zsh"))
        with self.assertRaises(ValueError):
            generate("powershell")

    def test_completions_spec_matches_parser(self):
        parser = build_parser()
        sub = next(a for a in parser._actions
                   if isinstance(a, type(parser._subparsers._group_actions[0])))
        for cmd, subparser in sub.choices.items():
            flags = {opt for action in subparser._actions
                     for opt in action.option_strings if opt.startswith('--')}
            self.assertEqual(flags, set(COMMAND_FLAGS[cmd]),
                             f"completion spec drifted for {cmd}")
        self.assertEqual(set(sub.choices), set(COMMAND_FLAGS))


class FakeOllama:
    """Local HTTP stand-in for Ollama so CLI tests need no network or keys."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.payloads = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                # Configured default model is pulled, so doctor counts
                # this route ready (v0.5.2: running-but-not-pulled is not).
                body = b'{"models": [{"name": "qwen3-coder:latest"}]}'
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                outer.payloads.append(json.loads(self.rfile.read(length)))
                text = outer.replies.pop(0) if outer.replies else "done"
                body = json.dumps({
                    "message": {"role": "assistant", "content": text},
                    "prompt_eval_count": 100, "eval_count": 25,
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()
        return False


class CliTests(CleanEnvTestCase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.tmp.name)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()
        super().tearDown()

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(argv)
        return code, out.getvalue(), err.getvalue()

    def write_ollama_config(self, fake, extra=None):
        data = {"providers": ["ollama"],
                "provider_overrides": {"ollama": {"base_url": fake.base_url}}}
        if extra:
            data.update(extra)
        Path("freeagent6.json").write_text(json.dumps(data))

    def test_models_json_and_human(self):
        code, out, _ = self.run_cli(["models", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertIn("qwen3-coder",
                      [m["model"] for m in payload["providers"]["ollama"]["models"]])
        code, out, _ = self.run_cli(["models", "--provider", "groq"])
        self.assertEqual(code, 0)
        self.assertIn("openai/gpt-oss-120b", out)
        code, _, err = self.run_cli(["models", "--provider", "anthropic"])
        self.assertEqual(code, 1)
        self.assertIn("no free API tier", err)

    def test_config_json_never_prints_key(self):
        os.environ["GEMINI_API_KEY"] = "super-secret-value-123"
        code, out, _ = self.run_cli(["config", "--json"])
        self.assertEqual(code, 0)
        self.assertNotIn("super-secret-value-123", out)
        payload = json.loads(out)
        self.assertEqual(payload["monthly_budget_usd"], 0.0)
        code, out, _ = self.run_cli(["config"])
        self.assertNotIn("super-secret-value-123", out)
        self.assertIn("GEMINI_API_KEY=set", out)

    def test_config_profile_flag_and_env(self):
        Path("freeagent6.json").write_text(json.dumps({
            "providers": ["ollama", "gemini"],
            "profiles": {"local": {"providers": ["ollama"], "max_steps": 3}}}))
        code, out, _ = self.run_cli(["--profile", "local", "config", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["profile"], "local")
        self.assertEqual(payload["max_steps"], 3)
        self.assertEqual(len(payload["providers"]), 1)
        code, out, _ = self.run_cli(["config", "--profile", "local", "--json"])
        self.assertEqual(json.loads(out)["profile"], "local")
        code, _, err = self.run_cli(["config", "--profile", "nope"])
        self.assertEqual(code, 1)
        self.assertIn("unknown profile", err)
        self.assertNotIn("Traceback", err)

    def test_sessions_empty_json(self):
        code, out, _ = self.run_cli(["sessions", "--json"])
        self.assertEqual(code, 0)
        # "corrupt" (v0.5.1) lists unreadable session files; empty here.
        self.assertEqual(json.loads(out), {"sessions": [], "corrupt": []})
        code, out, _ = self.run_cli(["sessions"])
        self.assertIn("No saved sessions", out)

    def test_completions_command(self):
        for shell in ("bash", "zsh", "fish"):
            code, out, _ = self.run_cli(["completions", shell])
            self.assertEqual(code, 0)
            self.assertIn("freeagent6", out)
            self.assertIn("sessions", out)

    def test_ask_session_resume_and_usage_json(self):
        with FakeOllama(["first answer", "second answer"]) as fake:
            self.write_ollama_config(fake)
            code, out, _ = self.run_cli(
                ["ask", "--json", "--session", "work", "first question"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(out)["answer"], "first answer")
            session_file = Path(".freeagent6/sessions/work.json")
            self.assertTrue(session_file.is_file())

            code, out, _ = self.run_cli(
                ["ask", "--session", "work", "follow", "up"])
            self.assertEqual(code, 0)
            self.assertIn("second answer", out)
            # The resumed request carried the earlier exchange.
            sent = [m["content"] for m in fake.payloads[1]["messages"]]
            self.assertIn("first question", sent)
            self.assertIn("first answer", sent)

            code, out, _ = self.run_cli(["sessions", "--json"])
            sessions = json.loads(out)["sessions"]
            self.assertEqual(sessions[0]["id"], "work")
            self.assertEqual(sessions[0]["title"], "first question")

            code, out, _ = self.run_cli(["usage", "--json"])
            usage = json.loads(out)
            self.assertEqual(usage["requests"], 2)
            self.assertEqual(usage["total_tokens"], 250)
            self.assertEqual(usage["estimated_cost_usd"], 0.0)
            code, out, _ = self.run_cli(["usage"])
            self.assertIn("250 tokens", out)
            self.assertIn("est. cost $0.0000", out)

    def test_ask_dry_run_writes_nothing(self):
        tool = ('```tool\n{"tool": "write_file", "args": '
                '{"path": "new.py", "content": "x = 1\\n"}}\n```')
        with FakeOllama([tool, "previewed only"]) as fake:
            self.write_ollama_config(fake)
            code, out, _ = self.run_cli(["ask", "--dry-run", "make new.py"])
            self.assertEqual(code, 0)
            self.assertIn("previewed only", out)
            self.assertFalse(Path("new.py").exists())
            tool_result = fake.payloads[1]["messages"][-1]["content"]
            self.assertIn("[dry-run] would write new.py", tool_result)
            self.assertIn("+x = 1", tool_result)

    def test_chat_session_saved(self):
        with FakeOllama(["chat answer"]) as fake:
            self.write_ollama_config(fake)
            inputs = iter(["hello chat"])
            def fake_input(prompt=""):
                try:
                    return next(inputs)
                except StopIteration:
                    raise EOFError from None
            with mock.patch("builtins.input", fake_input):
                code, out, _ = self.run_cli(["chat", "--session", "chatty"])
            self.assertEqual(code, 0)
            self.assertIn("chat answer", out)
            saved = json.loads(Path(".freeagent6/sessions/chatty.json").read_text())
            contents = [m["content"] for m in saved["messages"]]
            self.assertIn("hello chat", contents)
            self.assertIn("chat answer", contents)

    def test_doctor_json_with_fake_ollama(self):
        with FakeOllama([]) as fake:
            self.write_ollama_config(fake)
            code, out, _ = self.run_cli(["doctor", "--json"])
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["version"], __version__)
            self.assertEqual(payload["ready_free_routes"], 1)
            self.assertEqual(payload["providers"][0]["status"], "running")
            code, out, _ = self.run_cli(["doctor", "--live"])
            self.assertEqual(code, 0)
            self.assertIn("free route(s) ready", out)

    def test_ask_failure_json_has_hints_no_traceback(self):
        Path("freeagent6.json").write_text(json.dumps({
            "providers": ["ollama"],
            "provider_overrides": {"ollama": {"base_url": "http://127.0.0.1:1"}}}))
        code, out, err = self.run_cli(["ask", "--json", "hello"])
        self.assertEqual(code, 1)
        payload = json.loads(out)  # stdout stays parseable on failure
        self.assertFalse(payload["ok"])
        self.assertTrue(any("ollama serve" in h for h in payload["hints"]))
        self.assertNotIn("Traceback", err)
        code, _, err = self.run_cli(["ask", "hello"])
        self.assertEqual(code, 1)
        self.assertIn("error:", err)
        self.assertIn("ollama serve", err)


if __name__ == "__main__":
    unittest.main()
