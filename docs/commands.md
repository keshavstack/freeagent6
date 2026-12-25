# Command reference

Run `freeagent6 <command> --help` for the authoritative flags of your
version. Global flags: `--config PATH`, `--profile NAME`, `--version`.

## Agent

### `ask "<task>"`
One-shot agent task in the current project.
Flags: `--yes` (auto-approve writes/commands), `--session NAME`
(resume/save a named session), `--dry-run` (show diffs, change nothing),
`--stream` (print tokens as they arrive; cannot combine with `--json`),
`--json`.

### `chat`
Interactive session. Same flags as `ask` minus `--stream`/`--json`.
In-chat commands: `/compact` (shrink long history locally), `/help`,
`/exit`. Long histories also compact automatically.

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

## Diagnostics and configuration

### `doctor [--live] [--fix] [--json]`
Which routes are ready, budget state, daily quota usage, and your $0
runway. `--live` probes remote providers and reports latency.
`--fix` prints a concrete fix for every unready route and creates the
local state directory.

### `setup [--non-interactive]`
Guided links to legitimate free-tier sign-ups. You sign up yourself;
keys go in environment variables, never in the repo.

### `models [--provider NAME] [--json]`
Free ($0) model catalog per provider, marking the configured model.

### `config [--check] [--json]`
Show the effective configuration (key values are never printed).
`--check` validates the config — unknown keys (typos), wrong types,
unknown providers, negative budgets, out-of-range `max_steps` — and
exits non-zero with a clear message on problems. The same validation
runs on every command.

### `usage [--json] [--format csv] [--export PATH] [--month YYYY-MM]`
Token usage, cost estimates, and quota state for the current month.
`--format csv` prints one row per recorded call; `--export PATH`
writes that CSV to a file.

## Sessions and shell

### `sessions [list|show ID|delete ID] [--yes] [--json]`
List saved sessions (default), print one session's messages, or delete
one (asks first unless `--yes`).

### `completions <bash|zsh|fish> [--install]`
Print the completion script, or `--install` it to the standard path
for your shell.

### `scan-secrets [path]`
Scan a tree for API keys, tokens, private keys, and `.env` files.
Exits non-zero on findings. Also runs in CI and as a pre-commit hook.

### `demo`
Offline mock demo — no key, no network. Shows the tool-call shape.

## Project instructions (AGENTS.md)

If your project contains `AGENTS.md` (created by `freeagent6 init`),
`FREEAGENT6.md`, or `.freeagent6/context.md`, its contents (capped at
12,000 characters) are included in the agent's context alongside the
`.gitignore`-aware file index. Describe your stack, test command, and
conventions there once; every session picks it up.
