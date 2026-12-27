"""v0.5.1 tests: doctor exit codes for scripts/CI, finite-number flag
validation, and corrupt session files being reported instead of hidden."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from freeagent6.cli import main
from freeagent6.sessions import SessionStore


def run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class DoctorExitCodeTests(unittest.TestCase):
    """`doctor` is the command scripts gate on: 0 = a $0 route is ready,
    1 = none is. It used to exit 0 either way."""

    def unreachable_config(self, directory: str) -> str:
        path = Path(directory, "freeagent6.json")
        path.write_text(json.dumps({
            "providers": ["ollama"],
            "provider_overrides": {
                "ollama": {"base_url": "http://127.0.0.1:1"}}}))
        return str(path)

    def test_doctor_no_free_route_exits_1(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            cfg = self.unreachable_config(d)
            code, out, _ = run_cli(["doctor", "--config", cfg])
            self.assertEqual(code, 1)
            self.assertIn("No free route ready", out)

    def test_doctor_json_no_free_route_exits_1_with_ok_false(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            cfg = self.unreachable_config(d)
            code, out, _ = run_cli(["doctor", "--json", "--config", cfg])
            self.assertEqual(code, 1)
            payload = json.loads(out)  # stdout stays parseable on failure
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["ready_free_routes"], 0)


class FiniteFlagTests(unittest.TestCase):
    """nan/inf used to slip past `>= 0` checks (every comparison with nan
    is false), silently disabling the budget alert, and crashed `check`
    with a traceback on inf."""

    def test_alert_usd_nan_and_inf_rejected(self) -> None:
        for value in ("nan", "inf", "-inf"):
            code, _, err = run_cli(["usage", f"--alert-usd={value}"])
            self.assertEqual(code, 1, value)
            self.assertIn("--alert-usd must be a finite number", err)

    def test_max_file_mb_nan_and_inf_rejected_without_traceback(self) -> None:
        for value in ("nan", "inf", "-inf", "0", "-1"):
            code, _, err = run_cli(["check", ".", f"--max-file-mb={value}"])
            self.assertEqual(code, 1, value)
            self.assertIn("--max-file-mb must be a finite number", err)
            self.assertNotIn("Traceback", err)


class CorruptSessionTests(unittest.TestCase):
    def test_non_object_session_file_is_corrupt_not_a_crash(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            Path(d, "arr.json").write_text("[]")
            with self.assertRaisesRegex(ValueError, "corrupt session file"):
                SessionStore(d).load("arr")

    def test_list_reports_corrupt_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            store = SessionStore(d)
            store.save("good", [{"role": "user", "content": "hi"}])
            Path(d, "broken.json").write_text("not json{{{")
            self.assertEqual([s["id"] for s in store.list()], ["good"])
            corrupt = store.corrupt()
            self.assertEqual([c["id"] for c in corrupt], ["broken"])
            self.assertIn("corrupt session file", corrupt[0]["error"])
            # Reporting never deletes the file.
            self.assertTrue(Path(d, "broken.json").is_file())

    def test_sessions_list_cli_warns_about_corrupt(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            Path(d, "broken.json").write_text("not json{{{")
            with patch.dict(os.environ, {"FREEAGENT6_SESSION_DIR": d}):
                code, out, err = run_cli(["sessions", "list"])
                self.assertEqual(code, 0)
                self.assertNotIn("No saved sessions yet", out)
                self.assertIn("corrupt session file", err)
                code, out, _ = run_cli(["sessions", "list", "--json"])
                self.assertEqual(code, 0)
                payload = json.loads(out)
                self.assertEqual(payload["sessions"], [])
                self.assertEqual(
                    [c["id"] for c in payload["corrupt"]], ["broken"])


if __name__ == "__main__":
    unittest.main()
