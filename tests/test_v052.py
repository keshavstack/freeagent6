"""v0.5.2 tests: shell-sandbox escapes, clean tool errors, and doctor
Ollama model guidance (running-but-not-pulled is not a ready $0 route)."""
from __future__ import annotations

import io
import json
import tempfile
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from freeagent6.cli import main
from freeagent6.config import Provider
from freeagent6.providers import (
    health,
    ollama_model_installed,
    suggest_ollama_model,
    system_ram_gb,
)
from freeagent6.tools import ToolDenied, Tools


def run_cli(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class ShellSandboxTests(unittest.TestCase):
    """A 'safe' prefix used to be enough: `find . -delete` deleted files,
    `find . -exec ... +` ran commands, and `cat ../secret` read outside
    the project root — all without the confirmation gate."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.root = base / "proj"
        self.root.mkdir()
        (self.root / "a.txt").write_text("hi\n")
        self.outside = base / "secret.txt"
        self.outside.write_text("SECRET\n")
        # The user declines every confirmation prompt.
        self.tools = Tools(self.root, confirm=lambda prompt: False)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def assert_gated(self, command: str) -> None:
        with self.assertRaises(ToolDenied, msg=command):
            self.tools.run_shell(command)

    def test_find_delete_and_exec_are_gated(self) -> None:
        self.assert_gated("find . -delete")
        self.assert_gated("find . -exec echo PWNED {} +")
        self.assert_gated("find . -execdir echo PWNED {} +")
        self.assertTrue((self.root / "a.txt").is_file())

    def test_reading_outside_root_is_gated(self) -> None:
        self.assert_gated("cat ../secret.txt")
        self.assert_gated(f"cat {self.outside}")
        self.assert_gated("ls /")
        self.assert_gated("head -c 10 ~/.bashrc")
        self.assert_gated("grep SECRET ../secret.txt")

    def test_symlink_to_outside_is_gated(self) -> None:
        (self.root / "link.txt").symlink_to(self.outside)
        self.assert_gated("cat link.txt")

    def test_dangerous_flags_are_gated(self) -> None:
        self.assert_gated("rg --pre echo hi a.txt")
        self.assert_gated("grep -f ../secret.txt hi")
        self.assert_gated("grep -nf ../secret.txt hi")
        self.assert_gated("git log --output=/tmp/x.txt -1")
        self.assert_gated("git diff --ext-diff")
        self.assert_gated("tail -f a.txt")
        self.assert_gated("cat -")

    def test_plain_readonly_commands_still_run(self) -> None:
        self.assertIn("a.txt", self.tools.run_shell("ls"))
        self.assertIn("hi", self.tools.run_shell("cat a.txt"))
        self.assertIn("hi", self.tools.run_shell("cat ./a.txt"))
        self.assertIn("hi", self.tools.run_shell(
            f"cat {self.root / 'a.txt'}"))
        self.assertIn("hi", self.tools.run_shell("grep hi a.txt"))
        self.assertIn("hi", self.tools.run_shell("grep -F hi a.txt"))
        self.assertIn("a.txt", self.tools.run_shell('find . -name "*.txt"'))
        self.assertIn("hi", self.tools.run_shell("head -n 1 a.txt"))
        self.assertIn("exit=0", self.tools.run_shell("python3 --version"))


class ToolErrorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "a.txt").write_text("hi\n")
        self.tools = Tools(self.root, auto_approve=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_preview_edit_missing_file_is_clean_error(self) -> None:
        with self.assertRaisesRegex(ToolDenied, "no such file"):
            self.tools.preview_edit("nope.txt", "a", "b")
        with self.assertRaisesRegex(ToolDenied, "no such file"):
            self.tools.edit_file("nope.txt", "a", "b")

    def test_write_to_directory_is_clean_error(self) -> None:
        with self.assertRaisesRegex(ToolDenied, "is a directory"):
            self.tools.write_file(".", "x")

    def test_apply_edits_duplicate_path_rejected_atomically(self) -> None:
        with self.assertRaisesRegex(ToolDenied, "repeats"):
            self.tools.apply_edits([
                {"path": "a.txt", "content": "1"},
                {"path": "./a.txt", "content": "2"},
            ])
        self.assertEqual((self.root / "a.txt").read_text(), "hi\n")


class FakeTagsResponse:
    def __init__(self, body: bytes | None, status: int = 200) -> None:
        self._body = body
        self.status = status

    def __enter__(self) -> FakeTagsResponse:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def read(self) -> bytes:
        if self._body is None:
            raise OSError("unreadable")
        return self._body


def ollama_provider(model: str = "qwen3-coder") -> Provider:
    return Provider(name="ollama", kind="ollama",
                    base_url="http://localhost:11434", model=model)


def tags_opener(names: list[str]):
    body = json.dumps({"models": [{"name": n} for n in names]}).encode()
    return lambda req, timeout=None: FakeTagsResponse(body)


class OllamaHealthTests(unittest.TestCase):
    def test_running_but_model_not_pulled_is_not_ready(self) -> None:
        info = health(ollama_provider(), opener=tags_opener([]))
        self.assertFalse(info["ready"])
        self.assertEqual(info["status"], "model-missing")
        self.assertFalse(info["model_installed"])
        self.assertIn("ollama pull qwen3-coder", info["hint"])

    def test_other_models_pulled_still_not_ready(self) -> None:
        info = health(ollama_provider(),
                      opener=tags_opener(["llama3.1:latest"]))
        self.assertFalse(info["ready"])
        self.assertIn("llama3.1:latest", info["detail"])

    def test_pulled_model_is_ready_via_latest_tag(self) -> None:
        info = health(ollama_provider(),
                      opener=tags_opener(["qwen3-coder:latest"]))
        self.assertTrue(info["ready"])
        self.assertEqual(info["status"], "running")
        self.assertTrue(info["model_installed"])

    def test_unreadable_model_list_degrades_gracefully(self) -> None:
        info = health(ollama_provider(),
                      opener=lambda req, timeout=None: FakeTagsResponse(None))
        self.assertTrue(info["ready"])  # cannot verify; old behaviour
        self.assertIsNone(info["model_installed"])

    def test_model_matching_rules(self) -> None:
        self.assertTrue(ollama_model_installed("m", ["m:latest"]))
        self.assertTrue(ollama_model_installed("m:7b", ["m:7b"]))
        self.assertFalse(ollama_model_installed("m", ["m:7b"]))
        self.assertFalse(ollama_model_installed("m:7b", ["m:latest"]))

    def test_ram_sized_suggestions(self) -> None:
        self.assertEqual(suggest_ollama_model(4), "qwen2.5-coder:1.5b")
        self.assertEqual(suggest_ollama_model(8), "qwen2.5-coder:7b")
        self.assertEqual(suggest_ollama_model(16), "qwen2.5-coder:14b")
        self.assertEqual(suggest_ollama_model(32), "qwen3-coder")
        self.assertEqual(suggest_ollama_model(None), "qwen2.5-coder:7b")
        ram = system_ram_gb()
        self.assertTrue(ram is None or ram > 0)


class DoctorGuidanceTests(unittest.TestCase):
    def serve_tags(self, names: list[str]) -> ThreadingHTTPServer:
        body = json.dumps({"models": [{"name": n} for n in names]}).encode()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def do_GET(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return server

    def config_for(self, directory: str, base_url: str) -> str:
        path = Path(directory, "freeagent6.json")
        path.write_text(json.dumps({
            "providers": ["ollama"],
            "provider_overrides": {"ollama": {"base_url": base_url}}}))
        return str(path)

    def test_doctor_model_missing_exits_1_with_guidance(self) -> None:
        server = self.serve_tags([])
        url = f"http://127.0.0.1:{server.server_address[1]}"
        with tempfile.TemporaryDirectory() as d:
            cfg = self.config_for(d, url)
            code, out, _ = run_cli(["doctor", "--json", "--config", cfg])
            self.assertEqual(code, 1)
            payload = json.loads(out)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["providers"][0]["status"],
                             "model-missing")
            guidance = payload["ollama_guidance"]
            self.assertEqual(guidance["configured_model"], "qwen3-coder")
            self.assertFalse(guidance["model_installed"])
            self.assertTrue(guidance["pull_command"].startswith(
                "ollama pull "))
            code, out, _ = run_cli(["doctor", "--config", cfg])
            self.assertEqual(code, 1)
            self.assertIn("not pulled", out)
            self.assertIn("guidance:", out)

    def test_doctor_model_pulled_exits_0(self) -> None:
        server = self.serve_tags(["qwen3-coder:latest"])
        url = f"http://127.0.0.1:{server.server_address[1]}"
        with tempfile.TemporaryDirectory() as d:
            cfg = self.config_for(d, url)
            code, out, _ = run_cli(["doctor", "--json", "--config", cfg])
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertTrue(payload["ok"])
            self.assertTrue(
                payload["ollama_guidance"]["model_installed"])


if __name__ == "__main__":
    unittest.main()
