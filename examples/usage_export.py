"""Example: export the local usage log as CSV.

    PYTHONPATH=. python3 examples/usage_export.py [path-to-usage.jsonl]
"""
import sys

from freeagent6.router import UsageLog


def main() -> None:
    path = sys.argv[1] if len(sys.argv) > 1 else ".freeagent6/usage.jsonl"
    sys.stdout.write(UsageLog(path).export_csv())


if __name__ == "__main__":
    main()
