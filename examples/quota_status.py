"""Example: daily free-quota state and when the counter resets.

    PYTHONPATH=. python3 examples/quota_status.py [path-to-usage.jsonl]

Daily caps are counted by local calendar date, so the counter resets
at local midnight; the UTC time is shown too because many free tiers
reset their own quota at UTC midnight.
"""
import sys

from freeagent6.router import UsageLog, quota_status


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else ".freeagent6/usage.jsonl"
    status = quota_status(
        UsageLog(path), ["ollama", "gemini", "groq", "openrouter"])
    for name, state in status["providers"].items():
        cap = state["daily_cap"]
        if cap is None:
            print(f"{name}: {state['requests_today']} requests today, "
                  "no known daily cap")
        else:
            print(f"{name}: {state['requests_today']}/{cap} requests "
                  f"today, {state['remaining_today']} left")
    print(f"counter resets {status['resets_at_local']} "
          f"{status['timezone']} ({status['resets_at_utc']} UTC)")


if __name__ == "__main__":
    main()
