"""Example: offline repo statistics (same engine as `freeagent6 stats`).

    PYTHONPATH=. python3 examples/repo_stats.py [path]

No API key, no network: files/lines by language, largest files, and a
heuristic test-count estimate, skipping .git/dependencies/binaries.
"""
import sys

from freeagent6.offline import repo_stats


def main() -> None:
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    result = repo_stats(root, top=5)
    print(f"{result['total_files']} files, {result['total_lines']:,} lines")
    for row in result["languages"]:
        print(f"  {row['language']:<12} {row['files']:>4} files  "
              f"{row['lines']:>8,} lines")
    print("Largest files:")
    for row in result["largest_files"]:
        print(f"  {row['lines']:>7,} lines  {row['file']}")
    print(f"~{result['test_count_estimate']} tests estimated in "
          f"{result['test_files']} test file(s)")


if __name__ == "__main__":
    main()
