import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from freeagent6.agent import Agent, parse_tool_call
from freeagent6.config import Config, Provider
from freeagent6.context import index_project
from freeagent6.providers import MockProvider
from freeagent6.router import AllProvidersFailed, Router, UsageLog
from freeagent6.secrets import scan_text, scan_tree
from freeagent6.tools import ToolDenied, Tools


def provider(name, free=True, key_env=None, price=0.0):
    return Provider(name=name, kind="openai", base_url="http://x", model="m",
                    key_env=key_env, free=free, price_per_mtok=price)


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.usage = UsageLog(Path(self.tmp.name) / "usage.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def test_fallback_on_rate_limit(self):
        cfg = Config(providers=[provider("groq"), provider("gemini")])
        mocks = {"groq": MockProvider(fail_first=99),
                 "gemini": MockProvider(["from gemini"])}
        router = Router(cfg, client_factory=lambda p: mocks[p.name], usage=self.usage)
        reply = router.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(reply.text, "from gemini")

    def test_budget_guard_blocks_paid_at_zero(self):
        cfg = Config(providers=[provider("anthropic", free=False)], monthly_budget_usd=0.0)
        router = Router(cfg, client_factory=lambda p: MockProvider(["paid"]),
                        usage=self.usage)
        with self.assertRaises(AllProvidersFailed):
            router.chat([{"role": "user", "content": "hi"}])

    def test_paid_allowed_within_budget_and_logged(self):
        cfg = Config(providers=[provider("anthropic", free=False, price=10.0)],
                     monthly_budget_usd=5.0)
        router = Router(cfg, client_factory=lambda p: MockProvider(["ok"]),
                        usage=self.usage)
        router.chat([{"role": "user", "content": "hi"}])
        self.assertGreater(self.usage.month_spend(), 0)
        self.assertLess(self.usage.month_spend(), 5.0)

    def test_unconfigured_skipped(self):
        os.environ.pop("NOPE_API_KEY", None)
        cfg = Config(providers=[provider("gemini", key_env="NOPE_API_KEY"),
                                provider("ollama")])
        router = Router(cfg, client_factory=lambda p: MockProvider(["local"]),
                        usage=self.usage)
        self.assertEqual(router.chat([{"role": "user", "content": "hi"}]).text, "local")


class ConfigTests(unittest.TestCase):
    def test_env_budget_and_presets(self):
        os.environ["FREEAGENT6_MONTHLY_BUDGET_USD"] = "3"
        try:
            cfg = Config.load("/nonexistent.json")
        finally:
            del os.environ["FREEAGENT6_MONTHLY_BUDGET_USD"]
        self.assertEqual(cfg.monthly_budget_usd, 3.0)
        self.assertEqual(cfg.providers[0].name, "ollama")
        self.assertNotIn("github", [p.name for p in cfg.providers])  # retired 2026


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_write_requires_confirmation(self):
        tools = Tools(self.root, confirm=lambda prompt: False)
        with self.assertRaises(ToolDenied):
            tools.write_file("a.py", "x=1")
        self.assertFalse((self.root / "a.py").exists())

    def test_write_and_edit_with_confirmation(self):
        tools = Tools(self.root, confirm=lambda prompt: True)
        tools.write_file("a.py", "x = 1\n")
        tools.edit_file("a.py", "x = 1", "x = 2")
        self.assertEqual((self.root / "a.py").read_text(), "x = 2\n")

    def test_path_escape_blocked(self):
        tools = Tools(self.root, confirm=lambda prompt: True)
        with self.assertRaises(ToolDenied):
            tools.read_file("../secret.txt")

    def test_shell_confirmation_and_safe(self):
        tools = Tools(self.root, confirm=lambda prompt: False)
        self.assertIn("exit=0", tools.run_shell("pwd"))
        with self.assertRaises(ToolDenied):
            tools.run_shell("touch pwned")


class SecretTests(unittest.TestCase):
    def test_detects_keys(self):
        fake = "key = 'sk-ant-" + "a" * 30 + "'"
        self.assertTrue(scan_text(fake))
        self.assertTrue(scan_text("token: 'ghp_" + "b" * 40 + "'"))

    def test_placeholders_clean(self):
        self.assertEqual(scan_text("export GEMINI_API_KEY=your-key-here"), [])

    def test_env_file_flagged(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, ".env").write_text("X=1")
            Path(d, ".env.example").write_text("X=your-key-here")
            findings = scan_tree(d)
            self.assertEqual(len(findings), 1)


class AgentTests(unittest.TestCase):
    def test_parse_tool_call(self):
        call = parse_tool_call('```tool\n{"tool": "read_file", "args": {"path": "a.py"}}\n```')
        self.assertEqual(call["tool"], "read_file")
        self.assertIsNone(parse_tool_call("plain answer"))

    def test_agent_loop_writes_file(self):
        with tempfile.TemporaryDirectory() as d:
            script = ['```tool\n{"tool": "write_file", "args": '
                      '{"path": "hello.py", "content": "print(1)\\n"}}\n```',
                      "Done."]
            cfg = Config(providers=[provider("ollama")])
            router = Router(cfg, client_factory=lambda p: MockProvider(script),
                            usage=UsageLog(Path(d) / "u.jsonl"))
            agent = Agent(router, Tools(d, confirm=lambda prompt: True),
                          include_context=False)
            self.assertEqual(agent.run("make hello.py"), "Done.")
            self.assertTrue(Path(d, "hello.py").is_file())


class ContextTests(unittest.TestCase):
    def test_gitignore_respected(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, ".gitignore").write_text("ignored.py\n")
            Path(d, "ignored.py").write_text("x")
            Path(d, "kept.py").write_text("x")
            files = index_project(d)
            self.assertIn("kept.py", files)
            self.assertNotIn("ignored.py", files)


if __name__ == "__main__":
    unittest.main()
