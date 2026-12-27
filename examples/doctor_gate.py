"""Example: gate a script/CI job on $0 readiness with `doctor`.

    PYTHONPATH=. python3 examples/doctor_gate.py

`freeagent6 doctor` exits 0 when at least one free ($0) route is ready
and 1 when none is; `--json` carries the same verdict as "ok". This
example runs it, prints the verdict in plain words, and exits with the
same code so a pipeline can stop early instead of failing mid-task.
No API key is needed; Ollama is pinged on localhost only.
"""
import json
import subprocess
import sys


def main() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "freeagent6", "doctor", "--json"],
        capture_output=True, text=True)
    payload = json.loads(proc.stdout)
    if payload["ok"]:
        print(f"$0 route ready ({payload['ready_free_routes']} free "
              "route(s)); safe to run the agent.")
    else:
        print("No $0 route ready yet. Run `freeagent6 setup`, or start "
              "Ollama: `ollama pull qwen3-coder && ollama serve`.")
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
