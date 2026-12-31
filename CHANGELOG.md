# Changelog

All notable changes to FreeAgent6 are documented here. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
aims to follow [Semantic Versioning](https://semver.org/) (pre-1.0:
breaking CLI/config changes bump the minor version and are called out here).

## [Unreleased]

## [0.7.0] — 2026-12-31

Trust + fix loop: make the agent safe to let loose, then let it close
the loop on failing tests. Still stdlib-only, still $0 by default.
271 tests.

### Added

- **Edit checkpoints with `freeagent6 undo` / `redo`**: every confirmed
  write/edit/`apply_edits` transaction records before/after contents
  under `.freeagent6/checkpoints/` (last 50 kept). Undo/redo validate
  that files still match the expected state and refuse to clobber newer
  work unless `--force`; `--list`, `--steps N`, `--yes`, `--json`, and
  `/undo` + `/redo` in `chat`. Dry-run records nothing.
- **`freeagent6 fix`**: bounded test-fix loop — detect/run tests, feed
  the failure tail to the agent, re-run, repeat (`--max-rounds`,
  default 3). Passing tests make no model call. `--command`,
  `--timeout`, `--focus`, `--yes`, `--dry-run`, `--session`,
  `--context/--map`, `--json`. Stale `__pycache__` is cleared before
  re-runs so same-size edits cannot be masked by old bytecode.
- **`freeagent6 search PATTERN [path]`** and agent tool `search_code`:
  offline codebase search with `--glob`, `--regex`, `-i`,
  `--max-results`, `--json`; secret-bearing files are never read and
  results are capped.
- **`ask --stdin`**: pipe a diff/log/file into a task
  (`git diff | freeagent6 ask --stdin "review this"`); task text is
  optional when piping.
- **Context budget controls**: `--context-max-chars` and
  `--context-exclude` on `ask`/`chat`/`fix`, with a visible token
  estimate and truncation note.

### Hardened

- `--context` now refuses secret-bearing files (`.env*`, key material)
  instead of attaching them to a prompt.

## [0.6.0] — 2026-12-30

Catch-up release after a 2–3 day pause (last release 2026-12-27):
three days of backlog in one honest, dated release — no backdated
commits. The theme is small-model context and honest routing:
give local/free models a compact map and a tight brief, and show
which free routes actually answer. Still stdlib-only, still $0
by default. 252 tests.

### Added

- `freeagent6 map [path] [--max-files N] [--exclude GLOB]
  [--format markdown] [--output PATH] [--json]`: offline repo
  outline — files, line counts, and top-level symbols (Python via
  AST with class methods; JS/TS, Go, Rust, Java/Kotlin/C#, Ruby,
  PHP, shell, C/C++ via conservative declaration patterns), plus a
  labelled token estimate for the map itself. Secret-bearing files
  (`.env*`, key material) are named but never read, so a pasted map
  cannot carry a credential. `ask --map` / `chat --map` attach the
  outline as context for small local models.
- Prompt templates: `freeagent6 templates [show NAME]` and
  `ask --template NAME` (`review`, `tests`, `explain`, `fix`,
  `refactor`, `docs`) wrap a task in a tight, proven brief.
  Templates never widen permissions — confirmation gates, sandbox,
  and the $0 guard apply exactly as without them.
- `freeagent6 sessions rename OLD --as NEW`: rename a session
  preserving messages and timestamps; refuses to overwrite an
  existing session and refuses to rename a corrupt file.
- Per-provider usage stats: the router now records latency and
  failed attempts, and `usage` shows attempts, success rate, and
  average latency per provider (also in `--json` as `attempts`,
  `failures`, `success_rate`, `avg_latency_ms`; CSV gains trailing
  `ok,latency_ms` columns). Failed attempts count toward the local
  daily cap (providers count attempts too) but never as
  requests/tokens/spend.
- Quota-reset honesty: `usage` and `doctor` state when the local
  daily counter resets (local midnight, with timezone) and that
  providers reset their own quotas in their own timezone
  (`quota_reset` in `--json`).
- Example: `examples/repo_map.py`.

### Fixed / hardened

- Secret scanner: new shapes for Groq, OpenRouter, GitLab, Stripe,
  npm, PyPI, Hugging Face, JWTs, Slack/Discord webhooks, credentials
  embedded in URLs, and PGP/encrypted private keys. One leaked key
  now reports once (most specific pattern) instead of once per
  matching pattern. Per-line `freeagent6:allow-secret` marker is
  the explicit escape hatch for fake fixtures — deliberately no
  file-wide allowlist.

## [0.5.2] — 2026-12-27

Sandbox hardening and honest local-model readiness: read-only shell
commands can no longer escape the project root or the confirmation
gate, and `doctor` only counts Ollama as a ready $0 route when the
configured model is actually pulled. Still stdlib-only, still $0 by
default.

### Added

- Ollama model guidance in `doctor`: when Ollama is unreachable or the
  configured model is not pulled, doctor suggests a coding model sized
  to the machine's RAM (e.g. `qwen2.5-coder:7b` on ~8 GB,
  `qwen3-coder` on 24 GB+). `--json` gains an `ollama_guidance` object
  (`ram_gb`, `suggested_model`, `pull_command`, `configured_model`,
  `model_installed`), and `doctor --fix` uses the RAM-sized model in
  its fastest-$0-route advice instead of a one-size-fits-all default.

### Fixed

- **Shell sandbox escapes:** a read-only command prefix used to be
  enough to run without confirmation, so `find . -delete` deleted
  files, `find . -exec ... +` executed arbitrary commands,
  `rg --pre ...` ran a preprocessor, and `cat ../secret` (or a symlink
  pointing outside) read files outside the project root. Safe commands
  are now parsed and validated: execution/deletion/write flags
  (`find -exec/-delete`, `rg --pre`, `grep -f`, `git --output`,
  `tail -f`, …) require confirmation, and every path argument must
  resolve inside the project root.
- `doctor` counted Ollama as a ready free route whenever the server
  answered, even if the configured model was never pulled and every
  chat would fail. It now checks the pulled-model list: status
  `model-missing`, `ready: false`, exit 1, with the exact
  `ollama pull …` fix. An unreadable model list degrades gracefully
  (previous behaviour, `model_installed: null`).
- Tool errors that used to crash with tracebacks: `edit_file`/
  `preview_edit` on a missing file, `write_file` onto a directory, and
  `apply_edits` repeating the same file in one transaction (which
  silently overwrote the first edit) now fail with clear messages;
  nothing is written when a transaction is rejected.

## [0.5.1] — 2026-12-27

Scriptable status: `doctor` now tells scripts and CI the truth through
its exit code, and corrupt local state is reported instead of hidden.
Still stdlib-only, still $0 by default.

### Added

- `freeagent6 doctor` exit codes: 0 when at least one free ($0) route
  is ready, 1 when none is — documented in `--help` and
  `docs/commands.md`, so pipelines can gate on $0 readiness. The
  `--json` payload gains an `"ok"` boolean carrying the same verdict
  alongside `ready_free_routes`; stdout stays parseable either way.
  Runnable example: `examples/doctor_gate.py`.

### Fixed

- `doctor` exited 0 even when no free route was ready, so a script
  checking `$?` believed $0 coding was available when it was not.
- `usage --alert-usd nan`/`inf` was silently accepted (every
  comparison with NaN is false), quietly disabling the budget alert;
  non-finite values now fail fast with a clear message.
- `check --max-file-mb inf` crashed with a traceback and `nan` gave a
  cryptic conversion error; both now fail with
  `--max-file-mb must be a finite number > 0`.
- `sessions list` silently hid corrupt session files — with only a
  corrupt session it claimed "No saved sessions yet". Corrupt files
  are now warned about by name (and listed under `"corrupt"` in
  `--json`), never deleted automatically. A session file containing
  valid JSON that is not an object (e.g. `[]`) also crashed with a
  traceback instead of the corrupt-session error; fixed.

## [0.5.0] — 2026-12-26

Repo insight, portable config, and budget alerts — plus a full
offline toolbox (`check`/`todo`/`changelog`) for the commands you run
every day. The agent is the headline, but before a commit, during a
cleanup pass, or when cutting a release you should not need a
provider, a network, or a cent. Still stdlib-only, still $0 by default.

### Added

- `freeagent6 check [path] [--strict] [--max-file-mb MB] [--json]`:
  one pre-commit gate instead of three separate habits. Secret
  findings always fail (remove and rotate); FIXME markers and
  oversized files warn so work in progress is not blocked, and
  `--strict` promotes FIXME to a failure for CI. Each check prints
  what to do next, not just a verdict.

- `freeagent6 stats [path] [--top N] [--json]`: offline repo
  statistics — files/lines/code-lines by language with share, largest
  files, and a heuristic test-count estimate. Skips `.git`,
  dependency/cache dirs, symlinks, binary and oversized files.
- `freeagent6 config --export PATH` / `--import PATH [--force]`:
  move your config (providers, budgets, profiles) between machines.
  Key values are never exported (keys live in environment variables),
  and both directions refuse secret-looking values — known key/token
  patterns, secret-named fields, and credentials embedded in URLs.
  Import validates the full config, including unselected profiles,
  and refuses to overwrite without `--force`.
- Budget alerts: `freeagent6 usage --alert-usd X` (or
  `budget_alert_usd` in config / `FREEAGENT6_BUDGET_ALERT_USD`) warns
  when month spend reaches your threshold (`0` = any paid spend).
  Without a threshold, `usage`/`doctor` warn at 80% and 100% of a
  positive budget — and at the $0 default, if any paid spend is
  recorded at all. Warnings go to stderr / the JSON `alert` field;
  CSV stdout stays pure.
- `freeagent6 config --diff PATH`: preview an import before applying
  it — added/removed/changed settings, one line each, profiles
  included; exit 1 when configs differ. Both sides are secret-checked
  first, because a diff prints values.
- `freeagent6 usage --forecast`: straight-line month-end spend
  projection with a warning if the current pace would hit your
  budget guard. Labelled an estimate, because it is one.
- `stats` grew `--exclude GLOB` (code-only / production-only views)
  and `--format markdown` (README-ready table, test count still
  labelled an estimate).
- Examples: `examples/repo_stats.py` and `examples/budget_alert.py`.
- `freeagent6 todo [path] [--json] [--strict]`: offline scan for
  TODO/FIXME/HACK/XXX markers with `file:line` output and per-marker
  counts; skips `.git`, dependency/cache dirs, symlinks, binary and
  >1 MB files. `--strict` exits non-zero if any FIXME is found (CI gate).
  Filters compose — `--marker FIXME`, `--owner alice` for
  `TODO(alice)`, `--exclude '*.md'` — and `--format markdown` prints
  a checklist grouped by file for pasting into an issue or PR. In
  code files a marker only counts inside a comment, so help text
  that merely mentions TODO does not report itself.
- `freeagent6 changelog [--since TAG] [--json]`: offline Markdown
  release notes generated from `git log`, grouped by Conventional
  Commits type with breaking changes first; no provider is called.
  `--limit N` for recent-changes notes, `--no-sha` for clean copy,
  and `--output PATH` to write the file (never clobbering existing
  notes without `--force`).
- `examples/precommit_check.py`: the gate from Python, for hooks.

### Fixed

- `scan-secrets` on a missing path (or a single file) reported
  "clean" without scanning anything; missing paths now error and
  single files are actually scanned.
- `test --timeout 0`/negative values produced a bogus "timed out"
  result; invalid timeouts now fail fast with a clear error.
- Filesystem errors such as `init` under an existing file crashed
  with a traceback; they now print a clean `error: ...` and exit 1.
- Config validation only checked profile *keys*: an unselected
  profile with a negative budget or unknown provider passed
  `config --check` (and would have passed import). Profile values
  and provider-override field types are now validated up front.

### Changed

- CI/release workflows bumped to current action majors on the
  Node 24 runtime (checkout/setup-python/upload-artifact v7,
  download-artifact v8, CodeQL v4, labeler v7, stale v11,
  action-gh-release v3), avoiding the Node 20 deprecation.
- PyPI readiness: SPDX `license = "MIT"` (PEP 639, setuptools>=77),
  `py.typed` now ships in the wheel (matching the `Typing :: Typed`
  classifier), `MANIFEST.in` includes docs/examples/assets in the
  sdist, and `build`/`twine` joined the dev extras. Verified locally:
  sdist + wheel build and `twine check` pass.

## [0.4.0] — 2026-12-25

The biggest update yet: code review, a test runner, attachable
context files, and a usage dashboard — on top of the morning's
explain/retry work and session portability. Still stdlib-only,
still $0 by default.

### Added

- `freeagent6 review [--unstaged] [--offline] [--strict] [--json]`:
  review your diff before committing. Deterministic offline checks
  (debug output, TODO markers, hard-coded credential patterns,
  dynamic-code/shell execution, secret-looking files, code without
  tests, oversized changes) always run at $0; an AI review through
  the free-first router is added when a provider answers.
  `--strict` exits non-zero on error-severity findings, for CI.
- `freeagent6 test [--command CMD] [--timeout N] [--json]`: detects
  and runs this project's tests (unittest, pytest, npm, cargo, go,
  make) with a timeout and a clean pass/fail summary.
- `ask`/`chat --context GLOB` (repeatable): attach matching files
  (capped at 20 files / 60 KB) as agent context, e.g.
  `freeagent6 ask --context 'src/*.py' "where is auth handled?"`.
- `usage --days N`: per-day dashboard (requests, tokens, cost, bar)
  for the last N days; `usage --month YYYY-MM` now also applies to
  the text/JSON summary, not only CSV.
- `config --profiles`: list config profiles with the active one
  marked.

- `freeagent6 explain <file> [--focus TEXT] [--json]`: plain-language
  tour of a file through the normal free-first router; read-only,
  truncates files over 200 KB with a note.
- Session portability: `sessions export/import` (portable JSON,
  messages only, overwrite refused without `--force`) and
  `sessions prune --keep N`; `sessions list` now shows character
  counts.
- Bounded retry with exponential backoff + jitter for transient
  provider failures (408/409/425/500/502/503/504) on free routes.
  Rate limits (429) still fall back immediately, paid routes are
  never retried, and streaming never retries after tokens were
  emitted, so output is never duplicated.

### Fixed

- `usage --month 2026-13` (and other malformed months) silently
  matched nothing; invalid months now fail fast with a clear error.
- Session files with corrupt (non-numeric) timestamps no longer crash
  loading; messages stay usable and the timestamp reads as 0.
- CI: ruff-clean codebase (import sorting, line length, nested-`with`,
  exception chaining) and mypy-clean dispatch/client factories.
- `install.sh` test no longer fails when the executable bit was stripped
  by a GitHub web upload: the shebang and content safety checks always
  run, and only the exec-bit assertion is skipped with a stated reason
  (`sh install.sh` still works; `pip install` is the primary path).

## [0.3.0] — 2026-12-24

Detail release: project scaffolding, stricter safety and validation,
more scriptable output, and a 100+ test suite. The $0 promise is
unchanged — budget guard still defaults to $0, keys still come from
environment variables only, still stdlib-only.

### Added

- `freeagent6 init [path]`: scaffolds `freeagent6.json` (free routes,
  $0 budget, offline/free-cloud profiles), an `AGENTS.md` project
  instruction file, and a `.gitignore` entry for local state.
  `AGENTS.md` / `FREEAGENT6.md` / `.freeagent6/context.md` are read
  into agent context (capped) alongside the file index.
- `freeagent6 commit-msg`: Conventional Commits message from the
  staged diff (`--unstaged`, `--json`); deterministic offline fallback
  when no provider answers, so it always works at $0. Prints only —
  never commits.
- `ask --stream`: print tokens as they arrive (Ollama and
  OpenAI-compatible transports).
- Usage CSV export: `usage --format csv`, `--export PATH`,
  `--month YYYY-MM`.
- `doctor --fix` fix suggestions and provider latency reporting on
  live checks.
- `config --check` plus strict config validation everywhere: unknown
  keys (typos), wrong types, unknown/incomplete providers, negative or
  non-finite budgets, and out-of-range `max_steps` fail fast with
  clear messages instead of being silently ignored or crashing.
- `sessions show/delete` alongside list; `completions --install`;
  chat `/compact`, `/help`, `/exit` commands.
- Atomic multi-file edit transactions (`apply_edits` tool) with
  all-diffs-first confirmation and rollback on failure.
- Deterministic local history compaction for long sessions (no extra
  model call), automatic in the agent loop.
- Runnable offline examples in `examples/` (mock agent, router
  fallback, usage export), a command reference
  (`docs/commands.md`), a PyPI trusted-publishing maintainer guide
  (`docs/publishing.md`), repository label definitions, and CI on
  Python 3.10–3.14.

### Fixed

- Shell confirmation gate could be bypassed with substitution,
  chaining, or redirection after a read-only prefix
  (e.g. `ls $(...)`); any shell metacharacter now requires
  confirmation.
- Incomplete custom-provider config crashed with a bare `TypeError`;
  it now reports exactly which fields are missing.
- Corrupt numeric fields in the usage log crashed summaries; they are
  now treated as zero.
- Malformed provider responses raised bare `KeyError`/`JSONDecodeError`
  instead of a provider error with a fix hint and fallback.
- Tool calls whose file content contains braces could be truncated by
  the parser; parsing now uses a real JSON decoder.
- `read_file` on a directory, `list_files` on a missing path, empty
  `edit_file` targets, and bad tool arguments now produce clear
  tool errors the agent can recover from.

### Changed

- Redesigned the README banner: restrained dark hero with a terminal
  demo card; removed the PyPI badge until the package is published.
- Repositioned project messaging around $0 local/free-tier coding for
  developers who can't pay for AI tools: unified tagline across README,
  docs, package metadata, and CLI; removed the standalone access-guide
  page and folded its legitimate-routes content into the provider docs.

## [0.2.0] — 2026-12-24

Professionalisation release: a fuller CLI, scriptable output, sessions and
profiles, and complete community/release automation. The $0 promise is
unchanged — budget guard still defaults to $0, keys still come from
environment variables only, still stdlib-only.

### Added

- New commands: `models` (configured providers/models), `config`
  (inspect/validate configuration and profiles), `sessions` (list/manage
  saved sessions), and `completions` (shell completion generation).
- `--json` machine-readable output on supported commands, for scripting
  and CI.
- `--session <name>` to save and resume named conversations across
  `ask`/`chat` runs.
- `--dry-run` diff preview: see planned edits without writing anything.
- `--profile <name>` configuration profiles for non-secret settings
  (keys remain environment-only in every profile).
- Documentation site (MkDocs Material): install, providers, configuration,
  security model, architecture (with diagram), FAQ, and roadmap pages,
  alongside the existing research and growth-plan guides.
- Community files: Code of Conduct (Contributor Covenant 2.1), SUPPORT.md,
  GOVERNANCE.md, issue forms (bug / feature / provider request), and a PR
  template with a tests/changelog/secret-scan checklist.
- GitHub automation: CI across Python 3.10–3.13 with ruff, mypy, coverage
  artifact upload, and the secret scanner; tag-driven release workflow
  building sdist + wheel and creating GitHub releases with changelog
  notes; PyPI trusted publishing wired but gated behind
  `PUBLISH_TO_PYPI` until the project is registered on PyPI; CodeQL
  analysis; path-based PR labeler; gentle stale bot (pinned/security
  exempt); Dependabot for pip and GitHub Actions.
- Growth milestones in docs/GROWTH.md: PyPI release, awesome lists,
  monthly downloads, dependent projects, and contributors — genuine
  usage only, fake engagement ruled out.

### Changed

- CONTRIBUTING.md expanded: dev setup, ruff/mypy/test/coverage workflow,
  PR process, and the daily improvement loop.
- SECURITY.md expanded: supported versions and private vulnerability
  reporting process.

## [0.1.0] — 2026-12-24

- Initial release: agent CLI (ask/chat), free-first provider router with
  fallback, daily quota tracker, hard $0-default budget guard, usage log.
- Providers: Ollama (local), Gemini/Groq/OpenRouter free-tier presets,
  optional budget-capped Anthropic. GitHub Models excluded (retired 2026).
- Confirmation-gated file/shell tools, project-root sandbox, .gitignore-aware
  context, git-diff awareness, streaming OpenAI-compatible transport.
- Secret scanner + pre-commit hook + CI; doctor/setup/usage/demo commands.
- Docs: researched comparison (docs/RESEARCH.md), provider guide, and
  legitimate growth plan (docs/GROWTH.md).

[Unreleased]: https://github.com/keshavstack/freeagent6/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/keshavstack/freeagent6/releases/tag/v0.3.0
[0.2.0]: https://github.com/keshavstack/freeagent6/releases/tag/v0.2.0
[0.1.0]: https://github.com/keshavstack/freeagent6/releases/tag/v0.1.0
