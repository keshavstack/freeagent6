"""v0.5.3 tests: symlink-follow/glob sandbox escapes, corrupt usage
logs, malformed provider replies, config/git-ref validation, and the
daily-quota reset reporting in usage/doctor."""
from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import freeagent6.providers as providers
from freeagent6.cli import main
from freeagent6.config import Config, Provider, validate_config_data
from freeagent6.offline import git_commits
from freeagent6.providers import (
    Anthropic,
    Ollama,
    OpenAICompat,
    ProviderError,
    Reply,
    estimate_cost,
)
from freeagent6.router import (
    Router,
    UsageLog,
    budget_alert,
    quota_reset,
    quota_status,
)
from freeagent6.tools import ToolDenied, Tools


def run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class SandboxFollowTests(unittest.TestCase):
    """Recursive commands that follow symlinks read outside the root
    even though every argument is inside it; shell globs expand after
    the literal path check, through the same symlinked directory."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = base / "proj"
        self.root.mkdir()
        (self.root / "a.txt").write_text("inside\n")
        outside = base / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("OUTSIDE_SECRET\n")
        (self.root / "link").symlink_to(outside, target_is_directory=True)
        self.tools = Tools(self.root, confirm=lambda prompt: False)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def assert_gated(self, command: str) -> None:
        with self.assertRaises(ToolDenied, msg=command):
            self.tools.run_shell(command)

    def test_symlink_following_flags_are_gated(self) -> None:
        for command in (
                "grep -R OUTSIDE_SECRET .",
                "grep -Rn OUTSIDE_SECRET .",
                "grep --dereference-recursive OUTSIDE_SECRET .",
                "rg -L OUTSIDE_SECRET .",
                "rg --follow OUTSIDE_SECRET .",
                "find -L . -type f",
                "find . -follow -type f",
                "ls -RL .",
                "ls --dereference -R ."):
            self.assert_gated(command)

    def test_glob_expansion_through_symlink_is_gated(self) -> None:
        for command in ("cat */secret.txt", "cat ?ink/secret.txt",
                        "cat [l]ink/secret.txt", "grep SECRET *.txt",
                        "cat {link,a.txt}", "cat ~-/secret.txt"):
            self.assert_gated(command)

    def test_non_following_variants_still_run(self) -> None:
        self.assertIn("a.txt", self.tools.run_shell("ls -l ."))
        self.assertIn("a.txt",
                      self.tools.run_shell('find . -name "*.txt"'))
        self.assertIn("inside", self.tools.run_shell("cat a.txt"))
        # grep -r does not follow the symlinked directory.
        result = self.tools.run_shell("grep -r OUTSIDE_SECRET .")
        self.assertNotIn("OUTSIDE_SECRET\n", result.split("\n", 1)[1]
                         .replace("grep", ""))

    def test_shell_timeout_is_a_result_not_a_crash(self) -> None:
        timeout = subprocess.TimeoutExpired(
            cmd="sleep 999", timeout=120, output="partial\n")
        with mock.patch("freeagent6.tools.subprocess.run",
                        side_effect=timeout):
            result = Tools(self.root, auto_approve=True).run_shell(
                "sleep 999")
        self.assertTrue(result.startswith("exit=124"))
        self.assertIn("partial", result)


class CorruptUsageLogTests(unittest.TestCase):
    """A hand-edited/corrupt usage log must never crash a command, and
    a negative 'cost' must never offset real spend in the budget
    guard."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "usage.jsonl"
        self.today = date.today().isoformat()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, lines: list[str]) -> UsageLog:
        self.path.write_text("\n".join(lines) + "\n")
        return UsageLog(self.path)

    def test_negative_cost_cannot_offset_real_spend(self) -> None:
        usage = self.write([
            json.dumps({"date": self.today, "provider": "anthropic",
                        "cost_usd": 6.0}),
            json.dumps({"date": self.today, "provider": "anthropic",
                        "cost_usd": -100.0}),
        ])
        self.assertEqual(usage.month_spend(), 6.0)
        cfg = Config(
            providers=[Provider(name="anthropic", kind="anthropic",
                                base_url="http://x", model="m",
                                free=False, price_per_mtok=9.0)],
            monthly_budget_usd=5.0, usage_log=str(self.path))
        allowed, why = Router(cfg, usage=usage)._allowed(cfg.providers[0])
        self.assertFalse(allowed)
        self.assertIn("budget", why)

    def test_nonfinite_and_huge_values_count_as_zero(self) -> None:
        huge = "1" + "0" * 400
        usage = self.write([
            f'{{"date": "{self.today}", "provider": "x",'
            ' "input_tokens": 1e999, "output_tokens": 0,'
            ' "cost_usd": Infinity}',
            f'{{"date": "{self.today}", "provider": "y",'
            f' "input_tokens": {huge}, "output_tokens": true,'
            f' "cost_usd": {huge}}}',
            json.dumps({"date": self.today, "provider": "z",
                        "input_tokens": -5, "output_tokens": 10,
                        "cost_usd": -1}),
        ])
        self.assertEqual(usage.month_spend(), 0.0)
        summary = usage.summary()
        json.dumps(summary, allow_nan=False)  # must be valid JSON
        self.assertEqual(summary["total_tokens"], 10)
        self.assertEqual(usage.daily(1)[0]["cost_usd"], 0.0)
        self.assertIn("provider", usage.export_csv())

    def test_non_utf8_bytes_do_not_crash_entries(self) -> None:
        self.path.write_bytes(
            b'{"date": "' + self.today.encode()
            + b'", "provider": "a", "cost_usd": 1}\n\xff\xfe binary\n')
        entries = UsageLog(self.path).entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(UsageLog(self.path).month_spend(), 1.0)

    def test_record_sanitizes_reply_numbers(self) -> None:
        usage = UsageLog(self.path)
        usage.record(Reply("hi", "x", "m", -10, 5), -3.0)
        entry = usage.entries()[0]
        self.assertEqual(entry["input_tokens"], 0)
        self.assertEqual(entry["total_tokens"], 5)
        self.assertEqual(entry["cost_usd"], 0.0)

    def test_empty_usage_path_rejected(self) -> None:
        with self.assertRaises(ValueError):
            UsageLog("")

    def test_daily_days_bounds(self) -> None:
        usage = UsageLog(self.path)
        for bad in (0, -1, 367, 100_000_000):
            with self.assertRaises(ValueError, msg=str(bad)):
                usage.daily(bad)
        self.assertEqual(len(usage.daily(366)), 366)

    def test_cli_usage_huge_days_is_clean_error(self) -> None:
        code, out, _ = run_cli(["usage", "--days", "100000000", "--json"])
        self.assertEqual(code, 1)
        self.assertIn("between 1 and 366", json.loads(out)["error"])

    def test_budget_alert_rejects_nonfinite(self) -> None:
        with self.assertRaises(ValueError):
            budget_alert(float("inf"), 0.0)
        self.assertEqual(estimate_cost(10, 10, float("inf")), 0.0)


class _Resp:
    def __init__(self, body: object) -> None:
        self.body = body

    def read(self) -> bytes:
        if isinstance(self.body, bytes):
            return self.body
        return json.dumps(self.body).encode()

    def __iter__(self):  # type: ignore[no-untyped-def]
        return iter(self.body)  # type: ignore[arg-type]


class MalformedProviderTests(unittest.TestCase):
    """Odd provider/proxy payloads become ProviderError (so the router
    falls back) or sanitized token counts -- never AttributeError /
    TypeError tracebacks."""

    def chat(self, cls: type, kind: str, body: object,
             stream: bool = False) -> Reply:
        provider = Provider(name="x", kind=kind, base_url="http://x",
                            model="m")
        with mock.patch.object(providers, "_post",
                               return_value=_Resp(body)):
            return cls(provider).chat(  # type: ignore[attr-defined]
                [{"role": "user", "content": "hi"}],
                on_token=(lambda tok: None) if stream else None)

    def test_openai_usage_shapes_sanitized(self) -> None:
        body = {"choices": [{"message": {"content": "hi"}}],
                "usage": [1, 2]}
        reply = self.chat(OpenAICompat, "openai", body)
        self.assertEqual(reply.text, "hi")
        self.assertGreater(reply.input_tokens, 0)  # local estimate
        body["usage"] = {"prompt_tokens": "abc", "completion_tokens": None}
        reply = self.chat(OpenAICompat, "openai", body)
        self.assertIsInstance(reply.input_tokens, int)
        body["usage"] = {"prompt_tokens": -999, "completion_tokens": 10}
        reply = self.chat(OpenAICompat, "openai", body)
        self.assertGreater(reply.input_tokens, 0)
        self.assertEqual(reply.output_tokens, 10)

    def test_non_object_bodies_are_provider_errors(self) -> None:
        for cls, kind in ((OpenAICompat, "openai"), (Ollama, "ollama"),
                          (Anthropic, "anthropic")):
            with self.assertRaises(ProviderError, msg=kind):
                self.chat(cls, kind, [1, 2])

    def test_ollama_and_anthropic_inner_shapes(self) -> None:
        reply = self.chat(Ollama, "ollama", {"message": "hi"})
        self.assertEqual(reply.text, "")
        reply = self.chat(Anthropic, "anthropic",
                          {"content": ["hi", {"text": "yo"}],
                           "usage": [1]})
        self.assertEqual(reply.text, "yo")
        self.assertGreater(reply.input_tokens, 0)

    def test_stream_malformed_chunks_skipped(self) -> None:
        reply = self.chat(
            OpenAICompat, "openai",
            [b'data: {"choices": ["x"]}\n',
             b'data: {"choices": [{"delta": {"content": ["a"]}}]}\n',
             b'data: {"choices": [{"delta": {"content": "ok"}}]}\n',
             b"data: [DONE]\n"], stream=True)
        self.assertEqual(reply.text, "ok")
        reply = self.chat(
            Ollama, "ollama",
            [b"[1, 2]\n", b'{"message": {"content": null}}\n',
             b'{"message": {"content": "ok"}}\n'], stream=True)
        self.assertEqual(reply.text, "ok")

    def test_post_timeout_is_provider_error(self) -> None:
        # _open_url (not urlopen) since v0.5.4: _post goes through an
        # opener with the credential-safe redirect handler.
        with mock.patch.object(
                providers, "_open_url",
                side_effect=TimeoutError("timed out")), \
                self.assertRaises(ProviderError):
            providers._post("http://x", {}, {})


class ConfigAndGitValidationTests(unittest.TestCase):
    def test_empty_override_fields_rejected(self) -> None:
        for data in (
                {"usage_log": ""},
                {"quota_file": "  "},
                {"providers": [""]},
                {"provider_overrides": {"ollama": {"model": ""}}},
                {"provider_overrides": {"ollama": {"base_url": " "}}},
                {"provider_overrides": {"gemini": {"key_env": ""}}},
                {"provider_overrides": {"gemini": {"key_env": "BAD-NAME"}}},
                {"provider_overrides": {"ollama": {
                    "base_url": "http://user:pass@localhost:11434"}}}):  # freeagent6:allow-secret (fake fixture)
            with self.assertRaises(ValueError, msg=str(data)):
                validate_config_data(data)

    def test_base_url_trailing_slash_normalized(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "freeagent6.json"
            path.write_text(json.dumps({
                "providers": ["ollama"],
                "provider_overrides": {
                    "ollama": {"base_url": "http://localhost:11434/"}}}))
            cfg = Config.load(path)
        self.assertEqual(cfg.providers[0].base_url,
                         "http://localhost:11434")

    def test_git_since_option_injection_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "pwned"
            for since in (f"--output={target}", "-n1", "v1..HEAD",
                          "a b", ""):
                with self.assertRaises(ValueError, msg=since):
                    git_commits(tmp, since=since)
            self.assertFalse(target.exists())
            self.assertFalse(Path(str(target) + "..HEAD").exists())


class QuotaResetTests(unittest.TestCase):
    IST = timezone(timedelta(hours=5, minutes=30), "IST")

    def test_reset_ist_local_and_utc(self) -> None:
        now = datetime(2026, 12, 28, 21, 6, tzinfo=self.IST)
        reset = quota_reset(now)
        self.assertEqual(reset["date"], "2026-12-28")
        self.assertEqual(reset["resets_at_local"],
                         "2026-12-29T00:00:00+05:30")
        self.assertEqual(reset["resets_at_utc"], "2026-12-28T18:30:00Z")
        self.assertEqual(reset["utc_offset"], "+05:30")
        self.assertEqual(reset["seconds_until_reset"], 2 * 3600 + 54 * 60)

    def test_reset_utc_and_year_boundary(self) -> None:
        now = datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc)
        reset = quota_reset(now)
        self.assertEqual(reset["resets_at_local"],
                         "2027-01-01T00:00:00+00:00")
        self.assertEqual(reset["seconds_until_reset"], 60)

    def test_reset_exactly_midnight_is_next_midnight(self) -> None:
        now = datetime(2026, 12, 28, 0, 0, tzinfo=self.IST)
        reset = quota_reset(now)
        self.assertEqual(reset["resets_at_local"],
                         "2026-12-29T00:00:00+05:30")
        self.assertEqual(reset["seconds_until_reset"], 24 * 3600)

    def test_reset_dst_transition(self) -> None:
        try:
            from zoneinfo import ZoneInfo
            new_york = ZoneInfo("America/New_York")
        except Exception:
            self.skipTest("no tzdata for America/New_York")
        # Spring forward 2026-03-08: that local day is 23 hours.
        now = datetime(2026, 3, 8, 12, 0, tzinfo=new_york)
        reset = quota_reset(now)
        self.assertEqual(reset["resets_at_local"],
                         "2026-03-09T00:00:00-04:00")
        self.assertEqual(reset["resets_at_utc"], "2026-03-09T04:00:00Z")
        self.assertEqual(reset["seconds_until_reset"], 12 * 3600)

    def test_quota_status_remaining_and_cap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "usage.jsonl"
            today = date.today().isoformat()
            lines = [json.dumps({"date": today, "provider": "openrouter",
                                 "cost_usd": 0}) for _ in range(50)]
            lines += [json.dumps({"date": today, "provider": "groq",
                                  "cost_usd": 0}) for _ in range(3)]
            path.write_text("\n".join(lines) + "\n")
            status = quota_status(UsageLog(path),
                                  ["ollama", "groq", "openrouter"])
        self.assertEqual(status["providers"]["groq"]["remaining_today"],
                         97)
        self.assertFalse(status["providers"]["groq"]["cap_reached"])
        self.assertEqual(
            status["providers"]["openrouter"]["remaining_today"], 0)
        self.assertTrue(status["providers"]["openrouter"]["cap_reached"])
        self.assertIsNone(status["providers"]["ollama"]["daily_cap"])
        self.assertIsNone(
            status["providers"]["ollama"]["remaining_today"])


class QuotaCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        today = date.today().isoformat()
        (self.root / "usage.jsonl").write_text("\n".join(
            json.dumps({"date": today, "provider": "openrouter",
                        "input_tokens": 10, "output_tokens": 5,
                        "cost_usd": 0}) for _ in range(2)) + "\n")
        self.config = self.root / "freeagent6.json"
        self.config.write_text(json.dumps({
            "providers": ["groq", "openrouter"],
            "usage_log": str(self.root / "usage.jsonl")}))
        self.env = mock.patch.dict(
            os.environ, {"GROQ_API_KEY": "test", "OPENROUTER_API_KEY": "x"})
        self.env.start()

    def tearDown(self) -> None:
        self.env.stop()
        self.tmp.cleanup()

    def test_usage_json_quota_and_remaining(self) -> None:
        code, out, _ = run_cli(
            ["usage", "--json", "--config", str(self.config)])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        quota = payload["quota"]
        self.assertEqual(quota["basis"], "local-midnight")
        self.assertIn("resets_at_local", quota)
        self.assertIn("resets_at_utc", quota)
        self.assertGreater(quota["seconds_until_reset"], 0)
        self.assertEqual(
            quota["providers"]["openrouter"]["remaining_today"], 48)
        bucket = payload["by_provider"]["openrouter"]
        self.assertEqual(bucket["daily_cap"], 50)
        self.assertEqual(bucket["remaining_today"], 48)
        self.assertFalse(bucket["cap_reached"])

    def test_usage_human_shows_reset_line(self) -> None:
        code, out, _ = run_cli(["usage", "--config", str(self.config)])
        self.assertEqual(code, 0)
        self.assertIn("Daily free-quota counter resets", out)
        self.assertIn("48 left today", out)

    def test_doctor_json_quota_and_remaining(self) -> None:
        code, out, _ = run_cli(
            ["doctor", "--json", "--config", str(self.config)])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertIn("resets_at_utc", payload["quota"])
        by_name = {p["name"]: p for p in payload["providers"]}
        self.assertEqual(by_name["openrouter"]["remaining_today"], 48)
        self.assertFalse(by_name["openrouter"]["cap_reached"])


if __name__ == "__main__":
    unittest.main()
