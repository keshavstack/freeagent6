"""Tests for retry/backoff, explain, corrupt session timestamps."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from freeagent6.cli import build_explain_prompt, build_parser
from freeagent6.config import Config, Provider
from freeagent6.providers import ProviderError, Reply
from freeagent6.router import AllProvidersFailed, Router, UsageLog
from freeagent6.sessions import SessionStore, export_session, import_session, prune_sessions


class FlakyClient:
    """Fails with `status` for the first `failures` calls, then answers."""

    def __init__(self, failures: int, status: int = 503) -> None:
        self.failures = failures
        self.status = status
        self.calls = 0

    def chat(self, messages, on_token=None):
        self.calls += 1
        if self.calls <= self.failures:
            raise ProviderError(f"HTTP {self.status}", status=self.status)
        return Reply(text="ok", provider="ollama", model="m",
                     input_tokens=1, output_tokens=1)


def make_router(client, free: bool = True, sleeps=None) -> Router:
    cfg = Config(providers=[Provider(
        name="ollama", base_url="http://localhost:11434", model="m",
        key_env=None, free=free, kind="ollama")])
    tmp = tempfile.mkdtemp()
    return Router(cfg, client_factory=lambda p: client,
                  usage=UsageLog(Path(tmp) / "usage.jsonl"),
                  sleep=(sleeps.append if sleeps is not None
                         else lambda s: None),
                  jitter=lambda: 0.0)


class TestRetryBackoff(unittest.TestCase):
    def test_transient_503_retried_then_succeeds(self) -> None:
        sleeps: list[float] = []
        client = FlakyClient(failures=2, status=503)
        reply = make_router(client, sleeps=sleeps).chat(
            [{"role": "user", "content": "hi"}])
        self.assertEqual(reply.text, "ok")
        self.assertEqual(client.calls, 3)
        self.assertEqual(sleeps, [0.5, 1.0])  # exponential, jitter=0

    def test_retries_bounded_then_fallback_error(self) -> None:
        client = FlakyClient(failures=99, status=500)
        with self.assertRaises(AllProvidersFailed):
            make_router(client).chat([{"role": "user", "content": "hi"}])
        self.assertEqual(client.calls, 1 + Router.MAX_RETRIES)

    def test_429_not_retried(self) -> None:
        client = FlakyClient(failures=99, status=429)
        with self.assertRaises(AllProvidersFailed):
            make_router(client).chat([{"role": "user", "content": "hi"}])
        self.assertEqual(client.calls, 1)

    def test_paid_route_never_retried(self) -> None:
        cfg_client = FlakyClient(failures=99, status=503)
        router = make_router(cfg_client, free=False)
        router.config.monthly_budget_usd = 10.0
        with self.assertRaises(AllProvidersFailed):
            router.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(cfg_client.calls, 1)


class TestExplain(unittest.TestCase):
    def test_prompt_includes_file_and_focus(self) -> None:
        msgs = build_explain_prompt("a.py", "x = 1", focus="the maths")
        self.assertIn("a.py", msgs[1]["content"])
        self.assertIn("x = 1", msgs[1]["content"])
        self.assertIn("the maths", msgs[1]["content"])

    def test_parser_has_explain(self) -> None:
        args = build_parser().parse_args(["explain", "a.py", "--json"])
        self.assertEqual(args.file, "a.py")
        self.assertTrue(args.json)


class TestCorruptSessionTimestamps(unittest.TestCase):
    def test_string_timestamps_do_not_crash_load(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            Path(d, "s1.json").write_text(json.dumps({
                "id": "s1", "created_at": "yesterday", "updated_at": None,
                "messages": [{"role": "user", "content": "hi"}]}))
            session = SessionStore(d).load("s1")
            self.assertEqual(session.created_at, 0.0)
            self.assertEqual(session.messages[0]["content"], "hi")
            self.assertEqual(len(SessionStore(d).list()), 1)


class TestSessionExportImportPrune(unittest.TestCase):
    def test_round_trip_and_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = SessionStore(d)
            store.save("work", [{"role": "user", "content": "hello"},
                                {"role": "assistant", "content": "hi"}])
            payload = export_session(store, "work")
            self.assertEqual(payload["format"], "freeagent6-session")
            self.assertNotIn("api_key", json.dumps(payload))
            with self.assertRaises(ValueError):  # exists, no force
                import_session(store, payload)
            imported = import_session(store, payload, new_id="copy")
            self.assertEqual(imported.messages[0]["content"], "hello")
            import_session(store, payload, overwrite=True)  # force ok

    def test_import_rejects_foreign_payload(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                import_session(SessionStore(d), {"format": "other"})
            with self.assertRaises(ValueError):
                import_session(SessionStore(d),
                               {"format": "freeagent6-session",
                                "messages": "nope"})

    def test_prune_keeps_most_recent(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = SessionStore(d)
            for i in range(4):
                store.save(f"s{i}", [{"role": "user",
                                      "content": f"m{i}"}])
            removed = prune_sessions(store, keep=2)
            self.assertEqual(len(removed), 2)
            self.assertEqual(len(store.list()), 2)
            with self.assertRaises(ValueError):
                prune_sessions(store, keep=-1)


if __name__ == "__main__":
    unittest.main()
