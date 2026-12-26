# Releases

FreeAgent6 ships in small, tested increments. The full, dated history
lives in [CHANGELOG.md](https://github.com/keshavstack/freeagent6/blob/main/CHANGELOG.md);
downloadable releases are on
[GitHub Releases](https://github.com/keshavstack/freeagent6/releases).

## How to read a release

- **Added** — new commands or behaviour you can use today.
- **Fixed** — bugs found by the daily bug hunt, with regression tests.
- **Changed** — packaging, CI, or defaults; breaking changes are called
  out explicitly (pre-1.0, they bump the minor version).

## Recent highlights

| Version | Theme |
|---|---|
| Unreleased | Offline toolbox: `check` pre-commit gate, `todo` scanner, `changelog` generator |
| 0.4.0 | `review` + `test` runner, `--context` files, usage dashboard |
| 0.3.0 | `init` project context, streaming, atomic multi-file edits |
| 0.2.0 | Sessions, diff preview, shell completions, docs site |

Numbers on this page are version facts only — no download or star
claims. If a number is not in the changelog, it is not claimed here.

## Cutting your own notes

```bash
freeagent6 changelog --limit 20          # recent changes, grouped by type
freeagent6 changelog --output NOTES.md   # never clobbers without --force
```
