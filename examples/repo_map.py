"""Example: compact repo map (same engine as `freeagent6 map`).

    PYTHONPATH=. python3 examples/repo_map.py [path]

No API key, no network: files + top-level symbols in a few hundred
tokens, so a small local model gets the outline instead of whole
files. Secret-bearing files are named, never read.
"""
import sys

from freeagent6.repomap import render_map_text, repo_map


def main() -> None:
    root = sys.argv[1] if len(sys.argv) > 1 else "."
    result = repo_map(root, max_files=20)
    print(render_map_text(result), end="")
    print(f"{result['total_files']} file(s), "
          f"{result['total_symbols']} symbol(s), "
          f"~{result['estimated_tokens']} tokens (estimate)")


if __name__ == "__main__":
    main()
