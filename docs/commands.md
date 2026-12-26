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
20 files / 60 KB), `--json`.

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

### `sessions [list|show|delete|export|import|prune]`
Persistent named sessions. `export <id> [--output FILE]` writes a
portable JSON file (messages only — never keys or config);
`import <file> [--as ID] [--force]` restores it on any machine and
refuses to overwrite an existing session without `--force`.
`prune --keep N` deletes all but the N most recently updated
sessions. `list` shows message and character counts.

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

### `usage [--days N] [--json] [--format csv] [--export PATH] [--month YYYY-MM]`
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
