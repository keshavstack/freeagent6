# Roadmap

Honest status labels: **shipped** means in a tagged release, **in progress**
means actively being built, **planned** means intended but not started.
Nothing here is a promise of dates. Priorities and decision process:
[GOVERNANCE.md](https://github.com/keshavstack/freeagent6/blob/main/GOVERNANCE.md).

## Shipped

### v0.7.0 — 2026-12-31
Undo/redo edit checkpoints, `fix` test-fix loop, offline codebase
`search` (+ agent `search_code` tool), `ask --stdin`, context budget
controls with secret-context refusal. 271 tests.

### v0.6.0 — 2026-12-30
Repo `map` (offline file/symbol outline, `ask --map`), prompt
templates (`templates`, `ask --template`), per-provider usage
stats (attempts/success/latency) with explicit quota-reset
reporting, secret-scanner hardening (more token shapes, one
finding per leak, per-line allow marker), and `sessions rename`.
Catch-up release after a 2–3 day pause; 252 tests.

### v0.5.2 — 2026-12-27
Shell-sandbox hardening and Ollama model guidance in `doctor`.

### v0.5.0 — 2026-12-26
Offline toolbox (`check`/`todo`/`changelog`/`stats`), portable
config (export/import/diff), budget alerts + forecast.

### v0.4.0 — 2026-12-25
Diff `review`, test runner, `--context` files, usage dashboard.

### v0.3.0 — 2026-12-24
Project scaffolding (`init` + `AGENTS.md` project instructions),
`commit-msg` generation with offline fallback, `ask --stream`, usage
CSV export, `doctor --fix` with latency reporting, strict config
validation (`config --check`), session show/delete, completion
install, atomic multi-file edit transactions with rollback, local
history compaction, shell-gate hardening, runnable offline examples,
command reference and PyPI publishing docs, CI on Python 3.10–3.14,
and a 100+ test suite.

### v0.1.0 — 2026-12-24
Agent CLI (`ask`/`chat`), free-first router with fallback, daily quota
tracker, hard $0-default budget guard, usage log; Ollama + Gemini/Groq/
OpenRouter free-tier presets and optional budget-capped Anthropic
(GitHub Models excluded — retired 2026-07-30); confirmation-gated tools,
project-root sandbox, secret scanner + hook + CI; `doctor`/`setup`/
`usage`/`demo`; researched provider/Claude-access docs.

### v0.2.0 — 2026-12-24
Professionalisation release: `models`, `config`, `sessions`, and
`completions` commands; `--json` output; `--session` save/resume;
`--dry-run` diff preview; `--profile` configuration profiles; expanded
test suite with ruff/mypy/coverage in CI across Python 3.10–3.13; release
automation (sdist/wheel, GitHub releases, gated PyPI trusted publishing);
CodeQL, Dependabot, labeler, stale bot; issue/PR templates, Code of
Conduct, support/governance docs; MkDocs documentation site.

## In progress

- **First PyPI release** — trusted publishing is wired but gated
  (`PUBLISH_TO_PYPI`) until the project is registered on PyPI; then
  `pip install freeagent6` becomes the primary install route.
- **Docs site publishing** — MkDocs Material site in-repo; hosted build to
  follow once the repository URL is final.
- **Daily improvement loop** — one small, real, tested improvement at a
  time (fixes, docs, provider-limit updates with dated sources), logged
  publicly. Quality compounds; nothing is faked.

## Planned — v0.3 and beyond

- **MCP / extensible tools:** let users plug in Model Context Protocol
  servers and custom tools behind the same confirmation gates and sandbox.
- **Editor integrations:** a lightweight editor bridge (starting with
  VS Code) that reuses the CLI core rather than forking the agent.
- **Richer context:** smarter repo-map/context selection for large
  codebases, still `.gitignore`-aware and local.
- **More legitimate providers:** additional official free tiers and local
  runners as they are verified (source + date required, per
  [Providers](providers.md)).
- **Session portability:** export/import sessions and profiles (secrets
  excluded by design).
- **Windows polish:** first-class PowerShell completions and path handling
  verified in CI.

## Explicitly not planned

- Promo abuse, account farming, shared/leaked keys, or any ToS bypass.
- Fake engagement (stars, downloads, reviews) of any kind — growth is
  genuine quality only. See the [growth plan](GROWTH.md).
- A paid tier of FreeAgent6 itself, or telemetry/phone-home of any kind.
- Dropping the $0-default budget guard or the stdlib-only rule without the
  public, principle-level process in GOVERNANCE.md.

## Suggesting roadmap items

Open a feature request issue. Items move to "planned" when maintainers agree
they fit the principles, and to "shipped" only when released, tested, and
documented.
