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
| 0.7.1 | Merge release: v0.7.0 features (undo/redo, `fix`, `search`, map, templates) plus the v0.5.3/v0.5.4 sandbox/budget/config/secret hardening |
| 0.7.0 | Undo/redo checkpoints, `fix` test-fix loop, codebase `search`, `ask --stdin`, context budgets |
| 0.6.0 | Repo `map` + prompt templates, per-provider usage stats, secret-scanner hardening, session rename (catch-up release) |
| 0.5.4 | Sessions rename, budget/config/context/secret hardening |
| 0.5.3 | Daily-quota reset reporting (local + UTC) in `usage`/`doctor`, corrupt-usage-log and malformed-provider hardening, more sandbox escapes closed |
| 0.5.2 | Shell-sandbox hardening, `doctor` Ollama model-pulled check + RAM-sized model guidance |
| 0.5.1 | Scriptable `doctor` exit codes, corrupt-session reporting, finite-number flag validation |
| 0.5.0 | Repo `stats`, portable config (export/import/diff), budget alerts + forecast, offline toolbox (`check`/`todo`/`changelog`) |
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
