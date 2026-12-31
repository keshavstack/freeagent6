# FreeAgent6

**Claude-class AI coding for $0 — free forever with local models and free tiers.**

FreeAgent6 is an open-source AI coding agent and free-tier router written in
stdlib-only Python (zero dependencies). It runs on local open models via
[Ollama](https://ollama.com) and on legitimate free tiers you sign up for
yourself (Gemini, Groq, OpenRouter `:free`), falls back automatically when a
provider rate-limits you, tracks your daily quotas, and enforces a **hard
budget guard that defaults to $0** — paid providers are never called unless
you explicitly raise the budget.

!!! note "What this is not"
    FreeAgent6 is not affiliated with Anthropic and does not provide
    access to Claude, bypass payment, or abuse promos. Anthropic has no
    free API tier; the optional Anthropic route uses your own paid key
    under a budget cap you set. FreeAgent6 exists for developers who
    can't pay for AI coding tools: local models first, legitimate free
    tiers second, $0 by default.

![FreeAgent6 workflow: ask, route, confirm, check, commit](assets/workflow.svg)

## Quickstart

```bash
git clone https://github.com/keshavstack/freeagent6.git
cd freeagent6
pip install -e .            # zero dependencies, stdlib only
freeagent6 setup            # guided legitimate free signups (links only)
freeagent6 doctor           # which free routes are ready + $0 runway
freeagent6 ask "add input validation to app.py and run the tests"
freeagent6 chat             # interactive session
freeagent6 demo             # offline mock demo, no key needed
```

Fastest $0 start, no accounts at all:

```bash
# install Ollama from https://ollama.com/download
ollama pull qwen3-coder && ollama serve
freeagent6 ask "explain this repo"
```

See [Install](install.md) for details and other install routes.

## How the $0 promise works

1. **Ollama local** — unlimited, offline, no account. Never expires.
2. **Free tiers** (Gemini / Groq / OpenRouter `:free`) — reset daily. Even
   at conservative Dec-2026 caps that is hundreds of agent turns a day.
   See the [provider table](providers.md) for verified limits and caveats.
3. **Router fallback** — a 429 (rate limit) on one provider means the next
   one answers, automatically.
4. **Quota tracker** — daily request counts per provider; capped routes are
   skipped instead of retried into a wall.
5. **Budget guard** — `FREEAGENT6_MONTHLY_BUDGET_USD` defaults to `0`.
   Paid providers (optional Anthropic with your own key) are blocked at $0
   and hard-stop at your cap. Accidental spend is impossible by design.
6. **Usage log** — every call recorded locally for `freeagent6 usage`.

## Commands at a glance

| Command | What it does |
|---|---|
| `freeagent6 ask "<task>"` | One-shot agent task in the current project |
| `freeagent6 chat` | Interactive agent session |
| `freeagent6 doctor` | Provider readiness, keys present/missing, budget state |
| `freeagent6 setup` | Guided links to legitimate free signups |
| `freeagent6 usage` | Local usage log and quota/budget summary |
| `freeagent6 scan-secrets [path]` | Scan for committed keys/tokens/`.env` files |
| `freeagent6 demo` | Offline mock demo, no key or network needed |
| `freeagent6 models` | List configured providers and models |
| `freeagent6 config` | Inspect/validate configuration and profiles |
| `freeagent6 sessions` | List and manage saved sessions |
| `freeagent6 completions` | Generate shell completions |
| `freeagent6 init` | Set up project config + AGENTS.md context |
| `freeagent6 review [--offline]` | Review the current diff; blocks leaked secrets |
| `freeagent6 test` | Detect and run the project's test command |
| `freeagent6 explain <file>` | Explain a file or symbol |
| `freeagent6 check [--strict]` | Pre-commit gate: secrets fail, FIXME warns |
| `freeagent6 todo` | Scan TODO/FIXME/HACK markers |
| `freeagent6 changelog` | Draft release notes from git history |
| `freeagent6 stats [path]` | Offline repo stats by language; `--exclude`, `--format markdown` |
| `freeagent6 config --export/--import/--diff` | Move config between machines, secret-safe, preview first |
| `freeagent6 usage --alert-usd X --forecast` | Budget alerts + month-end spend projection |
| `freeagent6 commit-msg` | Draft a conventional commit message |
| `freeagent6 map [path]` | Compact repo outline: files + symbols, offline; attach with `ask --map` |
| `freeagent6 templates` | Prompt templates for `ask --template NAME` |
| `freeagent6 fix` | Test-fix loop: run tests, agent fixes, re-run |
| `freeagent6 undo` / `redo` | Checkpointed agent edits, safely reversible |
| `freeagent6 search PATTERN` | Offline codebase search; secret files never read |

Useful flags everywhere they apply: `--json` for machine-readable output,
`--session <name>` to save/resume a conversation, `--dry-run` to preview
edits as a diff without writing, and `--profile <name>` to switch
configuration profiles. See [Configuration](configuration.md).

## Safety defaults

- Keys come **only from environment variables** — never config files in git,
  never logged, never in usage records.
- `scan-secrets` + a pre-commit hook + CI block keys from being committed.
- Writes and non-read-only shell commands **ask for confirmation** first,
  with a diff preview.
- File tools are sandboxed to the project root; path escapes are refused.
- Project context respects `.gitignore`; `git diff` awareness is built in.

Full model: [Security](security.md). Design: [Architecture](architecture.md).
Questions: [FAQ](faq.md). Direction: [Roadmap](roadmap.md).


## Explore

- [Examples gallery](examples.md) — runnable offline examples with verified output
- [Releases](releases.md) — what shipped, version by version
- [Good first issues](good-first-issues.md) — small starter tasks for contributors
