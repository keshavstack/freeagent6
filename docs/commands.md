# Command reference

Run `freeagent6 <command> --help` for the authoritative flags of your
version. Global flags: `--config PATH`, `--profile NAME`, `--version`.

## Agent

### `ask "<task>"`
One-shot agent task in the current project.
Flags: `--yes` (auto-approve writes/commands), `--session NAME`
(resume/save a named session), `--dry-run` (show diffs, change nothing),
`--stream` (print tokens as they arrive; cannot combine with `--json`),
`--context GLOB` (repeatable; attach matching files, capped at
20 files / 60 KB by default), `--context-max-chars N` (context budget),
`--context-exclude GLOB` (repeatable), `--map` (attach the compact repo
outline, see `map` below), `--template NAME` (wrap the task in a prompt
template, see `templates` below), `--stdin` (append piped input, e.g.
`git diff | freeagent6 ask --stdin "review this"`), `--json`.
Secret-bearing context files (`.env*`, key material) are refused.

### `chat`
Interactive session. Same flags as `ask` minus `--stream`/`--json`.
In-chat commands: `/compact` (shrink long history locally), `/undo`,
`/redo`, `/help`, `/exit`. Long histories also compact automatically.

### `init [path]`
Scaffold a project: creates `freeagent6.json` (free routes, $0 budget,
`offline`/`free-cloud` profiles), `AGENTS.md` (project instructions read
into every session), and adds `.freeagent6/` to `.gitignore`. Existing
files are kept unless `--force`. Supports `--json`.

### `commit-msg`
Generate a Conventional Commits message from your staged diff
(`--unstaged` for unstaged changes). Uses the normal free-first router;
if no provider answers — or with `--offline` — a deterministic local
heuristic writes the message instead, so it always works at $0.
Supports `--json`. It only prints the message; it never commits.

### `explain <file> [--focus TEXT] [--json]`
Plain-language tour of one file: what it does, its main parts, data
flow, and anything surprising or risky. `--focus` narrows the tour
(e.g. `--focus "error handling"`). Files over 200 KB are truncated
with a note. Read-only: `explain` never edits the file.

### `review [--unstaged] [--offline] [--strict] [--json]`
Review your staged diff (or `--unstaged`) before committing.
Deterministic offline checks always run — debug output, TODO
markers, hard-coded credential patterns, dynamic-code/shell
execution, secret-looking files, code changed without tests,
oversized changes — and an AI review via the free-first router is
added when a provider answers (`--offline` skips it). `--strict`
exits non-zero on error-severity findings, for CI hooks.

### `test [--command CMD] [--timeout N] [--json]`
Detect and run this project's tests: unittest (`tests/test_*.py`),
pytest, `npm test`, `cargo test`, `go test ./...`, or `make test`.
Prints the output tail and a pass/fail line; exit code mirrors the
test run. `--command` overrides detection.

### `fix [--command CMD] [--max-rounds N] [--focus TEXT] [--yes] [--dry-run] [--json]`
Test-fix loop: run the detected tests; if they fail, feed the failure
output to the agent, let it edit (same confirmation gates, sandbox, and
$0 guard as `ask`), then re-run — up to `--max-rounds` attempts
(default 3). Passing tests make no model call. Every edit is
checkpointed, so `undo` reverses it. Exit 0 only when tests pass.

### `undo [--steps N] [--list] [--yes] [--force] [--json]` / `redo ...`
Every agent write/edit/transaction records a checkpoint under
`.freeagent6/checkpoints/` (last 50). `undo` restores the exact
before-state, `redo` reapplies it. Both refuse when a file changed
since the checkpoint (newer work is never clobbered) unless `--force`.
`--list` shows both stacks without changing anything.

### `search PATTERN [path] [--glob GLOB] [--regex] [-i] [--max-results N] [--json]`
Offline codebase search. Secret-bearing files are never read, binary
and oversized files are skipped, results are capped (default 100).
Exit 0 when something matched, 1 when nothing did. The agent has the
same capability as the `search_code` tool.

### `sessions [list|show|delete|export|import|prune|rename]`
Persistent named sessions. `export <id> [--output FILE]` writes a
portable JSON file (messages only — never keys or config);
`import <file> [--as ID] [--force]` restores it on any machine and
refuses to overwrite an existing session without `--force`.
`prune --keep N` deletes all but the N most recently updated
sessions. `rename OLD NEW` (or `rename OLD --as NEW`) renames a
session (updating the id stored inside its file, preserving
messages and timestamps) and refuses a missing/corrupt source,
the same id, or an existing target; `--json` reports
`{"ok": true, "from": OLD, "to": NEW, ...}`. `list` shows message
and character counts, and warns about corrupt session files instead
of hiding them (they appear under `"corrupt"` in `--json` output
and are never deleted automatically).

## Diagnostics and configuration

### `doctor [--live] [--fix] [--json]`
Which routes are ready, budget state, daily quota usage, and your $0
runway. The report states when the daily free-quota counter resets —
local time and UTC, with the wait — and each configured route shows
how many free requests are left today under its known daily cap
(`quota`, `remaining_today`, and `cap_reached` in `--json`; see
`usage` below for the reset basis). `--live` probes remote providers
and reports latency.
`--fix` prints a concrete fix for every unready route and creates the
local state directory. Ollama counts as ready only when the configured
model is actually pulled — a running server without it reports
`model-missing` with the exact `ollama pull …` fix, plus a coding-model
suggestion sized to your machine's RAM (`ollama_guidance` in `--json`,
with `ram_gb`, `suggested_model`, and `model_installed`).

**Exit code (for scripts and CI):** 0 when at least one free ($0)
route is ready, 1 when none is. `--json` carries the same verdict as
`"ok"` (boolean) alongside `ready_free_routes` (count), so a pipeline
can gate on $0 readiness without parsing the human report:

```bash
freeagent6 doctor --json > doctor.json || echo "no $0 route ready"
```

### `setup [--non-interactive]`
Guided links to legitimate free-tier sign-ups. You sign up yourself;
keys go in environment variables, never in the repo.

### `models [--provider NAME] [--json]`
Free ($0) model catalog per provider, marking the configured model.

### `config [--check] [--profiles] [--export PATH] [--import PATH] [--diff PATH] [--json]`
Show the effective configuration (key values are never printed).
`--check` validates the config — unknown keys (typos), wrong types,
unknown providers, negative budgets, out-of-range `max_steps`,
including values inside unselected profiles — and exits non-zero with
a clear message on problems. The same validation runs on every
command. `--profiles` lists profiles with the active one marked.

`--export PATH` writes the whole config file (all profiles) for
moving between machines; with no config file it exports the $0
defaults. Key values are never included (keys live in environment
variables), and secret-looking values — known key/token patterns,
secret-named fields, credentials embedded in URLs — are refused.
`--import PATH` validates the same way and writes `freeagent6.json`
(or the `--config` path), refusing to overwrite without `--force`.
Import runs before the current config is loaded, so it can replace a
broken config. `--diff PATH` previews an import: added, removed, and
changed settings (profiles included, one line each), exiting 1 when
the configs differ and 0 when identical. Both sides are
secret-checked before anything is printed.

### `usage [--days N] [--alert-usd X] [--forecast] [--json] [--format csv] [--export PATH] [--month YYYY-MM]`
Token usage, cost estimates, and quota state for the current month.
`--format csv` prints one row per recorded call; `--export PATH`
writes that CSV to a file. `--days N` (1–366) shows a per-day
dashboard.

Daily quota: each provider line shows requests today and, where a
free daily cap is known (Groq ~100/day, OpenRouter 50/day), how many
are left. The report ends with when the daily counter resets, in
local time and UTC. FreeAgent6 counts daily caps by **local calendar
date**, so its counter resets at local midnight; a provider's own
reset may differ (many free tiers reset at UTC midnight), which is
why both clocks are shown rather than one being implied. `--json`
carries a `quota` object — `basis` (`"local-midnight"`), `date`,
`timezone`, `utc_offset`, `resets_at_local`, `resets_at_utc`,
`seconds_until_reset`, and per-provider `requests_today`,
`daily_cap`, `remaining_today`, `cap_reached` — and each
`by_provider` bucket repeats `daily_cap`/`remaining_today`/
`cap_reached` so scripts need no join. `doctor --json` carries the
same `quota` object. Runnable example: `examples/quota_status.py`.

Budget alerts: `--alert-usd X` (or `budget_alert_usd` in config, or
`FREEAGENT6_BUDGET_ALERT_USD`) warns when month spend reaches $X;
`0` warns on any paid spend. Without a threshold, warnings fire at
80% and 100% of a positive budget, and at the $0 default budget if
any paid spend is recorded. Warnings go to stderr (CSV stdout stays
pure) and to the `alert` field in `--json` output; `doctor` shows
the same warning. Alerts only report — the hard budget guard is
unchanged.

Per-provider attempts, success rate, and average latency are
shown when recorded (failed attempts count toward the local daily
cap, never as requests/tokens/spend), and the report states when
the local daily quota counter resets — local midnight, with
timezone; providers reset their own quotas in their own timezone
(`quota_reset` in `--json`, same in `doctor`).

`--forecast` projects month-end spend at your current pace
(spend so far ÷ days elapsed × days in month) and warns if that pace
would hit a positive budget guard before month end. It is a
straight-line estimate — one heavy day early in the month skews it —
and it says so. Past months forecast as their actual total; future
months are an error, not a guess.

## Sessions and shell

### `sessions [list|show ID|delete ID|rename OLD NEW] [--yes] [--json]`
List saved sessions (default), print one session's messages, delete
one (asks first unless `--yes`), or rename one with
`sessions rename OLD NEW` (refuses an existing target; `--json`
supported).

### `completions <bash|zsh|fish> [--install]`
Print the completion script, or `--install` it to the standard path
for your shell.

### `check [path] [--strict] [--max-file-mb MB] [--json]`
The pre-commit gate. Four offline checks, each reported as
pass/warn/fail with a line you can act on:

- **secrets** — API keys/tokens/`.env` files. Always fails the gate;
  that is the point. Remove the secret and rotate anything real.
- **fixme** — `FIXME` markers in code (prose mentioning FIXME in
  docs/changelogs does not count). Warns by default so work in
  progress is not blocked; `--strict` makes it fail, for CI.
- **large-files** — files over `--max-file-mb` (default 5). Warns:
  committed binaries bloat every clone; use Git LFS or ignore them.
- **todo** — total marker counts, for awareness; never gates.

Exit code is 1 only when a check fails. Run it before every commit,
or wire `--strict --json` into a hook/CI job.

### `todo [path] [--marker KIND] [--owner NAME] [--exclude GLOB] [--format text|markdown] [--strict] [--json]`
Scan a file or tree for `TODO` / `FIXME` / `HACK` / `XXX` markers and
print them as `file:line: MARKER: text` with per-marker counts. Fully
offline. Skips `.git`, dependency/cache directories, symlinks, binary
files, and files over 1 MB. In code files a marker only counts inside
a comment, so help text and string literals that merely *mention*
TODO do not report themselves; prose files still count bare markers.

Filters compose: `--marker FIXME` (repeatable) for the urgent ones,
`--owner alice` for `TODO(alice)` items, `--exclude '*.md'` /
`--exclude vendor` to skip paths. `--format markdown` prints a
checklist grouped by file, ready to paste into an issue or PR.
`--strict` exits non-zero when any `FIXME` is found. A missing path
is an error, never a clean result.

### `changelog [--since TAG] [--limit N] [--no-sha] [--output PATH] [--force] [--json]`
Generate Markdown release notes from `git log`, grouped by
Conventional Commits type (Features, Bug Fixes, …, Other Changes;
breaking `!` commits first). Without `--since` it covers all commits;
with `--since v0.4.0` only commits after that tag/ref. `--limit N`
keeps the newest N (a "recent changes" note for long histories),
`--no-sha` drops the short hashes, and `--output PATH` writes the
notes to a file — refusing to overwrite hand-written notes unless
`--force`. Fully offline; `--json` adds the grouped commits. Generated
notes are a draft: read them before publishing.

### `stats [path] [--top N] [--exclude GLOB] [--format text|markdown] [--json]`
Offline repo statistics: files, lines, and code lines by language
(with share), the `--top` largest files (default 5), and a heuristic
test-count estimate from test definitions in test files. Skips
`.git`, dependency/cache directories, symlinks, binary files, and
files over 5 MB (reported as skipped). `--exclude` (repeatable) drops
paths matching a glob — `--exclude '*.md'` for a code-only view,
`--exclude tests` for production size. `--format markdown` prints a
table ready for a README or release note, with the test count still
labelled an estimate. A missing path is an error.

### `map [path] [--max-files N] [--exclude GLOB] [--format text|markdown] [--output PATH] [--force] [--json]`
Compact offline repo outline: files, line counts, and top-level
symbols (Python via AST, including class methods; JS/TS, Go, Rust,
Java/Kotlin/C#, Ruby, PHP, shell, and C/C++ via conservative
declaration patterns), plus a labelled token estimate for the map
itself. Skips VCS/dependency/cache directories, symlinks, binary
and oversized files. Secret-bearing files (`.env*`, key material)
are named but never read. `--output` refuses to overwrite without
`--force`. Attach the outline to a task with `ask --map "..."` so
small local models get the map instead of whole files.

### `templates [list|show NAME] [--json]`
Built-in prompt templates: `review`, `tests`, `explain`, `fix`,
`refactor`, `docs`. `templates show fix` prints the full brief;
`ask --template fix "<task>"` wraps your task in it. Templates
never widen permissions — confirmation gates, the sandbox, and
the $0 budget guard apply exactly as without them.

### `scan-secrets [path]`
Scan a tree for API keys, tokens, private keys, and `.env` files
(including Groq/OpenRouter/GitLab/Stripe/npm/PyPI/Hugging Face
shapes, JWTs, Slack/Discord webhooks, and credentials embedded in
URLs; one finding per leaked key). A line carrying
`freeagent6:allow-secret` is skipped — the per-line escape hatch
for obviously-fake fixtures. Exits non-zero on findings. Also
runs in CI and as a pre-commit hook.

### `demo`
Offline mock demo — no key, no network. Shows the tool-call shape.

## Project instructions (AGENTS.md)

If your project contains `AGENTS.md` (created by `freeagent6 init`),
`FREEAGENT6.md`, or `.freeagent6/context.md`, its contents (capped at
12,000 characters) are included in the agent's context alongside the
`.gitignore`-aware file index. Describe your stack, test command, and
conventions there once; every session picks it up.
