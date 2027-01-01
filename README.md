<p align="center">
  <img src="assets/hero-v5.svg" alt="FreeAgent6 — Claude-class AI coding for $0, local models and free tiers, 340 tests, MIT" width="100%">
</p>

<p align="center">
  <a href="https://github.com/keshavstack/freeagent6/actions"><img alt="CI" src="https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white"></a>
  <a href="LICENSE"><img alt="Licence: MIT" src="https://img.shields.io/badge/Licence-MIT-green.svg"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-blue.svg">
  <a href="https://github.com/keshavstack/freeagent6/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/keshavstack/freeagent6?style=flat"></a>
  <img alt="Default cost: $0" src="https://img.shields.io/badge/default%20cost-%240-brightgreen.svg">
  <a href="https://keshavstack.vercel.app"><img alt="Website" src="https://img.shields.io/badge/Website-keshavstack.vercel.app-2ee6a8"></a>
  <a href="https://www.instagram.com/keshavstack.dev/"><img alt="Instagram" src="https://img.shields.io/badge/Instagram-%40keshavstack.dev-E4405F?logo=instagram&logoColor=white"></a>
  <img alt="Runtime dependencies: none" src="https://img.shields.io/badge/runtime%20deps-none-lightgrey.svg">
  <a href="https://github.com/keshavstack/freeagent6/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/keshavstack/freeagent6?style=flat"></a>
  <a href="https://github.com/keshavstack/freeagent6/commits/main"><img alt="Last commit" src="https://img.shields.io/github/last-commit/keshavstack/freeagent6?style=flat"></a>
</p>

<p align="center">
  <strong>Claude-class AI coding for $0 — free forever with local models and free tiers.</strong><br>
  An open-source AI coding agent that is designed to cost you $0.<br>
  It runs on local models through Ollama and on legitimate free tiers you sign up
  for yourself, falls back automatically when a provider rate-limits you, and
  enforces a hard monthly budget guard that <strong>defaults to $0</strong> — so a
  paid provider is never called unless you explicitly raise the cap.
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#how-the-0-promise-works">How the $0 promise works</a> ·
  <a href="#features">Features</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#providers-and-free-tiers">Providers</a> ·
  <a href="#configuration">Configuration</a> ·
  <a href="#demo">Demo</a> ·
  <a href="#examples">Examples</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="#contributing">Contributing</a>
</p>

> **Honest up front:** FreeAgent6 does **not provide access to Claude**.
> Anthropic has no free API tier. This project gives you a Claude-*style*
> coding workflow — agent loop, file edits, shell commands, diffs,
> confirmations — powered by local and free-tier models, plus an optional
> paid Anthropic route using **your own key** under a budget cap you set.
> It is built for developers who can't pay for AI coding tools, and it does
> not bypass payment, abuse promotions, farm accounts, or use anyone
> else's keys. See [what "$0" actually means](#what-0-actually-means).


<p align="center">
  <img src="assets/terminal-demo.svg" alt="Animated terminal: freeagent6 doctor, check PASS, usage $0.0000 with budget guard on" width="92%">
</p>

## ⚡ Why FreeAgent6?

| | |
|---|---|
| 💸 **$0 by design** | Hard budget guard defaults to **$0** — paid routes are never called unless you raise the cap |
| 🧭 **Free-first router** | Ollama → Gemini → Groq → OpenRouter `:free`, automatic fallback on rate limits |
| 🔐 **Safe by default** | Secret scanner, pre-commit `check` gate, diff preview, confirm-gated sandboxed tools |
| 🪶 **Zero dependencies** | Pure Python 3.10+ stdlib — nothing to install, nothing to break |
| 🧪 **340 tests** | Offline commands, CI on Python 3.10–3.14, secret scan on every push |
| 🔁 **Built in public** | Updates twice a day by [Keshav](https://keshavstack.vercel.app) — bug hunts first, then features |

<p align="center">
  <img src="assets/router.svg" alt="How the $0 router works: Ollama, Gemini, Groq and OpenRouter behind a $0 budget guard" width="100%">
</p>

> Rate-limited on one route? The next one answers. That is the whole trick —
> legitimate free tiers, stacked, with a guard that refuses to spend.

---

## What "$0" actually means

Plainly: **FreeAgent6 is designed to cost you $0, long-term.** Local Ollama
models are unlimited and offline, and they never expire. On top of that,
the router can use legitimate free tiers (Gemini, Groq, OpenRouter `:free`
models) that reset daily. When one provider rate-limits you, the next one
answers. The budget guard defaults to $0, which means paid providers are
simply never called. That combination is what makes long-term $0 coding
realistic, as long as those providers keep offering free tiers. Free tiers
do churn, so the router is built to adapt; see
[docs/RESEARCH.md](docs/RESEARCH.md) for the verified December 2026 numbers
and the honest maths.

FreeAgent6 is built for developers who can't pay for AI coding tools —
students, hobbyists, and anyone without a subscription budget. The goal is
to become a genuinely useful, dependable open-source project that real
people rely on every day: real users, real downloads, real contributors.
There are no shortcuts in this repo — no fake stars, downloads, accounts,
or engagement, ever. The growth plan is written down in
[docs/GROWTH.md](docs/GROWTH.md), including what *not* to do.

## What's new in v0.7.1

Merge release: the v0.7.0 features below plus the v0.5.3/v0.5.4
hardening that had not shipped with them — sandbox escapes closed,
paid overspend recorded before it is reported, config files that
cannot quietly repoint a provider or its key, `--context` containment,
stricter secret scanning, and quota-reset reporting with
remaining-today counts. Both `sessions rename OLD NEW` and
`sessions rename OLD --as NEW` work. 340 tests.

## What's new in v0.7.0

Trust + the fix loop — the two things that make an agent safe to let
loose on a real repo:

- **`freeagent6 undo` / `redo`** — every agent write/edit/transaction
  is checkpointed (`.freeagent6/checkpoints/`). Undo restores the exact
  before-state and refuses to clobber newer work; `--list`, `--steps`,
  `--force`, `--json`, plus `/undo` and `/redo` inside `chat`.
- **`freeagent6 fix`** — runs your tests, feeds failures to the agent,
  re-runs, loops (default 3 rounds). Passing tests = no model call.
  `--command`, `--max-rounds`, `--focus`, `--dry-run`, `--json`. Every
  edit is checkpointed, so a bad fix is one `undo` away from gone.
- **`freeagent6 search`** + agent `search_code` tool — offline codebase
  search (glob/regex/case options), secret files never read, results
  capped so small models are not flooded.
- **Pipe anything in** — `git diff | freeagent6 ask --stdin "review this"`.
- **Context budget controls** — `--context-max-chars`,
  `--context-exclude`, visible token estimate, and secret-bearing
  context files are now refused outright.

## What's new in v0.6.0

Catch-up release after a 2–3 day pause — three days of backlog in one
honest, dated release. Small-model context + honest routing:

- **`freeagent6 map`** — offline repo outline (files + top-level
  symbols, Python via AST) in a few hundred tokens, with a labelled
  token estimate. Secret-bearing files are named, never read.
  `ask --map` attaches it so small local models get the outline
  instead of whole files.
- **Prompt templates** — `freeagent6 templates` lists tight briefs
  (`review`, `tests`, `explain`, `fix`, `refactor`, `docs`);
  `ask --template fix "..."` wraps your task in one. Permissions
  never widen.
- **Which free routes actually answer** — `usage` now shows
  per-provider attempts, success rate, and average latency, and
  states when the daily quota counter resets (local midnight;
  providers reset in their own timezone).
- **Secret scanner hardened** — Groq/OpenRouter/GitLab/Stripe/npm/
  PyPI/Hugging Face/JWT/webhook/URL-credential shapes, one finding
  per leaked key, per-line `freeagent6:allow-secret` for fixtures.
- **`sessions rename`** — rename preserving messages/timestamps,
  refusing overwrites and corrupt files.
## What's new in v0.5.3

- **Daily quota reset, stated plainly** — `usage` and `doctor` now say
  when the daily free-quota counter resets, in your local time *and*
  UTC, with how long is left. Caps are counted by local calendar date,
  so the counter resets at local midnight; many providers reset their
  own free tier at UTC midnight, which is why both clocks are shown.
  `--json` gains a `quota` object (`resets_at_local`, `resets_at_utc`,
  `seconds_until_reset`, per-provider `remaining_today`/`cap_reached`),
  and each provider line shows how many free requests are left today.
- **More sandbox escapes closed** — recursive commands that follow
  symlinks (`grep -R`, `rg -L`, `find -L`, `ls -RL`) and shell globs
  (`cat */secret.txt`) could read outside the project root without
  confirmation. They now ask first; `find -name "*.txt"` still runs.
- **Corrupt state can't defeat the budget guard** — a negative or
  non-finite `cost_usd` in a hand-edited usage log used to offset real
  spend (or crash `usage`/`doctor`); corrupt values now count as 0,
  malformed provider replies fall back instead of tracebacks, and
  `changelog --since` can no longer be parsed as a git option.

## What's new in v0.5.2

- **Shell sandbox escapes closed** — a "safe" read-only prefix used to
  be enough to run without confirmation, so `find . -delete`,
  `find . -exec ... +`, `rg --pre ...`, and `cat ../secret` all slipped
  past the gate. Safe commands are now validated properly: dangerous
  flags are rejected and every path argument must stay inside the
  project root (symlinks included), or the command asks first.
- **`doctor` checks the Ollama model is actually pulled** — a running
  server with no model used to count as a ready $0 route. It now reports
  `model-missing`, exits 1, and suggests a coding model sized to your
  machine's RAM (`ollama_guidance` in `--json`).
- **Cleaner tool errors** — editing a missing file, writing to a
  directory, or repeating a file in one `apply_edits` transaction now
  fails with a clear message instead of a traceback or a silent overwrite.

## What's new in v0.5.1

- **`doctor` exit codes for scripts/CI** — exits 0 when a free ($0)
  route is ready, 1 when none is; `--json` carries the same verdict
  as `"ok"` plus `ready_free_routes`. Gate a pipeline on $0 readiness.
- **Corrupt sessions are reported, not hidden** — `sessions list`
  warns about unreadable session files (and lists them under
  `"corrupt"` in `--json`) instead of claiming you have none.
- **Finite-number flag validation** — `--alert-usd nan` no longer
  silently disables the budget alert, and `check --max-file-mb inf`
  fails with a clear message instead of a traceback.

## What's new in v0.5.0

- **`freeagent6 check`** — the pre-commit gate: secrets always fail,
  FIXME and oversized files warn (`--strict` for CI). Offline.
- **`freeagent6 stats`** — offline repo statistics: files/lines by
  language, largest files, test-count estimate. `--exclude '*.md'`
  for a code-only view, `--format markdown` for your README.
- **`freeagent6 config --export/--import/--diff`** — move your config
  between machines and preview exactly what an import would change;
  key values are never exported and secret-looking values are
  refused in every direction.
- **Budget alerts + forecast** — `usage --alert-usd X` warns as spend
  approaches your cap (at the $0 default, any paid spend warns), and
  `usage --forecast` projects month-end spend at your current pace.
- Plus `freeagent6 todo` (filter by marker/owner, Markdown checklist)
  and `freeagent6 changelog` (release notes from `git log`, offline,
  `--output` writes the file without clobbering your notes).

## Features

**Free-first routing**

- Provider chain: **Ollama (local) → Gemini free → Groq free → OpenRouter
  `:free` → optional Anthropic (paid, opt-in)**.
- Automatic fallback on rate limits (HTTP 429) and provider errors.
- Daily quota tracking per provider; capped routes are skipped, not retried
  into a wall.
- **Hard budget guard, $0 by default.** Paid routes are blocked at $0 and
  hard-stop at whatever monthly cap you set. Accidental spend is impossible
  by design, not by vigilance.
- Local usage log with token counts and cost *estimates* (estimates only —
  your provider's billing page is the source of truth).

**A real coding agent**

- `ask` for one-shot tasks, `chat` for interactive sessions.
- Persistent, resumable sessions (`--session <name>`, `sessions`
  list/show/delete), with local history compaction for long chats.
- `freeagent6 init` scaffolds a project: config with offline/free-cloud
  profiles plus an `AGENTS.md` instruction file read into every session.
- Atomic multi-file edit transactions with rollback, and
  `freeagent6 commit-msg` for diff-based commit messages (offline
  fallback included).
- Confirm-gated tools: file read/write/edit, shell, git, and codebase
  search, sandboxed to your project root. Path escapes are refused.
- **Undo/redo checkpoints** for every agent edit, and a bounded
  **test-fix loop** (`freeagent6 fix`) that re-runs your tests after
  each attempt.
- **Diff preview before writes**, plus `--dry-run` to see exactly what would
  change without touching a file.
- `.gitignore`-aware project context and `git diff` awareness.
- Streaming responses (`ask --stream`) on Ollama and OpenAI-compatible
  transports.

**Developer experience**

- `doctor` shows which routes are ready and your $0 runway;
  `doctor --live` probes provider health with latency, `doctor --fix`
  prints the exact fix for every unready route.
- `models` lists the configured model for every route.
- `config` shows your effective configuration; named **profiles**
  (`--profile <name>`) switch provider order and budget per context —
  e.g. fully-offline at home, free-cloud on a laptop.
- `--json` output for scripting and CI.
- Actionable error messages with fix hints ("no key — set `GROQ_API_KEY`…")
  instead of bare stack traces.
- Strict config validation (`config --check`) — typos fail fast with a
  clear message instead of being silently ignored.
- Usage export to CSV (`usage --format csv` / `--export PATH`), plus
  budget alerts (`usage --alert-usd X`) that warn before spend reaches
  your cap — and on any paid spend at the $0 default.
- Offline project insight: `stats` (files/lines by language, largest
  files, test estimate), `todo` (marker scan), `changelog` (release
  notes from git log) — no provider, no key, no network.
- Portable config: `config --export/--import` moves settings between
  machines without ever carrying key values.
- Shell completions for **bash, zsh, and fish**, with `--install`.
- Built-in secret scanner (`scan-secrets`) plus a pre-commit hook, so API
  keys and `.env` files do not end up in git.
- **Zero runtime dependencies.** Python 3.10+ standard library only —
  auditable in an afternoon, runnable anywhere Python runs.

## How it compares

FreeAgent6 is young and small. The projects below are far more mature, have
much larger communities, and do many things FreeAgent6 does not. If you want
the most capable terminal agent today, use one of them — the same free keys
work there too. FreeAgent6's niche is narrower and specific: a **guaranteed
$0 default**, a free-tier router with quota tracking, and zero dependencies.

| | FreeAgent6 | OpenCode | Aider | Cline | Continue |
|---|---|---|---|---|---|
| Maturity / community | New, small | Very large (~235k stars, Dec 2026) | Large, established | Large, established | Large, established |
| Licence | MIT | MIT | Apache-2.0 | Apache-2.0 | Apache-2.0 |
| Runtime | Python stdlib, 0 deps | TypeScript | Python | TypeScript / IDE + CLI | IDE extensions |
| Surface | Terminal CLI | Terminal + desktop | Terminal | Editor-first | Editor-first |
| Hard budget guard, $0 default | **Yes — core design** | No | No | No | No |
| Free-tier presets + quota tracking | **Built in** | Bring your own config | Bring your own config | Bring your own config | Bring your own config |
| Local Ollama route | Yes, first in chain | Yes | Yes | Yes | Yes |
| Secret scanner + pre-commit hook | **Built in** | No | No | No | No |
| Best for | Guaranteed-$0 coding, minimal footprint | Full-featured terminal agent | Git-native pair programming | In-editor agent with approvals | Custom in-editor assistants |

Star counts and the wider landscape (OpenHands, goose, LiteLLM, Ollama) are
researched with sources in [docs/RESEARCH.md](docs/RESEARCH.md). FreeAgent6
copies no code from any of these projects; it is a small clean-room CLI
inspired by their proven patterns, and it is designed to complement them, not
replace them.

## Quickstart

You need Python 3.10 or newer. There is nothing else to install — no runtime
dependencies, ever.

### 1. Install FreeAgent6

With [pipx](https://pipx.pypa.io/) (recommended, once published to PyPI):

```bash
pipx install freeagent6
```

Or with pip / [uv](https://docs.astral.sh/uv/):

```bash
pip install freeagent6        # or: uv tool install freeagent6
```

Or from source, which also gives you the `install.sh` helper:

```bash
git clone https://github.com/keshavstack/freeagent6.git
cd freeagent6
./install.sh                  # read it first — it is short on purpose
# equivalent manual route:
pip install -e .
```

### 2. Fastest $0 start — no accounts at all

Install [Ollama](https://ollama.com/download), pull a coding model your RAM
can handle, and go:

```bash
ollama pull qwen3-coder
ollama serve                  # if it is not already running
freeagent6 doctor             # check which routes are ready
freeagent6 ask "explain this repo"
```

That is a complete $0 setup: unlimited, offline, no sign-up, no expiry.

### 3. Add legitimate free tiers (optional, still $0)

Free tiers give you larger hosted models on top of your local one. Sign up
yourself at each provider, then export the keys — keys are read **only from
environment variables**, never from config files:

```bash
export GEMINI_API_KEY="<your-key>"       # Google AI Studio free tier
export GROQ_API_KEY="<your-key>"         # Groq free plan
export OPENROUTER_API_KEY="<your-key>"   # OpenRouter :free models
freeagent6 setup                         # guided links to each sign-up
freeagent6 doctor --live                 # verify routes + provider health
```

### 4. Code

```bash
freeagent6 ask "add input validation to app.py and run the tests"
freeagent6 chat --session my-project     # interactive, resumable later
freeagent6 demo                          # offline mock demo, no key needed
```

## Demo

Example transcript from the built-in demo. This uses the **offline mock
provider** — no key, no network, no model — so it shows the tool-call shape,
not model quality:

```console
$ freeagent6 demo
[tool: write_file {'path': 'hello.py', 'content': "print('hello from FreeAgent6')\n"}]
Done — created hello.py. Run it with: python3 hello.py
$ python3 hello.py
hello from FreeAgent6
```

And a health check on a machine with nothing configured yet:

```console
$ freeagent6 doctor
FreeAgent6 doctor
Monthly budget guard: $0.00 (spent this month: $0.0000)
  ollama      FREE  qwen3-coder                  not running (start: ollama serve)
  gemini      FREE  gemini-3.5-flash-lite        no key — set GEMINI_API_KEY
  groq        FREE  openai/gpt-oss-120b          no key — set GROQ_API_KEY
  openrouter  FREE  openrouter/free              no key — set OPENROUTER_API_KEY
  anthropic   PAID  claude-sonnet-4-5            no key — set ANTHROPIC_API_KEY
```

Every "not ready" line tells you the exact fix. That is deliberate.

## Examples

<p align="center">
  <img src="assets/workflow.svg" alt="Workflow: ask, free-first route, confirm diff, check gate, commit — $0 budget guard" width="100%">
</p>

Five runnable, offline, $0 examples — verified outputs in the
[examples gallery](examples/README.md):

| Example | Shows |
|---|---|
| `mock_agent.py` | Full agent loop + tool calls, offline |
| `router_fallback.py` | Automatic fallback when a provider returns HTTP 429 |
| `usage_export.py` | Local usage log exported as CSV |
| `review_offline.py` | Deterministic offline diff-review findings |
| `precommit_check.py` | The `check` gate: secrets fail, FIXME warns |

```bash
PYTHONPATH=. python examples/router_fallback.py
# fallback after route-a: HTTP 429: rate limited (mock)
# Answered by the fallback route.  cost=$0.00
```

New here? Start with the gallery, then the
[command reference](docs/commands.md) and
[good first issues](docs/good-first-issues.md).

## Usage

Run `freeagent6 --help` or `freeagent6 <command> --help` for the authoritative
flags for your version. The essentials:

| Command | What it does |
|---|---|
| `freeagent6 ask "<task>"` | One-shot agent task in the current project |
| `freeagent6 chat` | Interactive session |
| `freeagent6 chat --session <name>` | Start or resume a named persistent session |
| `freeagent6 init` | Scaffold `freeagent6.json` + `AGENTS.md` in a project |
| `freeagent6 commit-msg` | Commit message from your staged diff (offline fallback) |
| `freeagent6 explain <file> [--focus X]` | Plain-language tour of a file |
| `freeagent6 review [--offline] [--strict]` | Review your diff: offline checks + AI review |
| `freeagent6 test` | Detect and run this project's tests |
| `freeagent6 ask --context 'src/*.py' "..."` | Attach files as agent context |
| `freeagent6 usage --days 7` | Per-day usage dashboard |
| `freeagent6 sessions [show\|delete\|export\|import\|prune\|rename]` | List, inspect, export/import, prune, rename saved sessions |
| `freeagent6 doctor` | Which routes are ready, budget, $0 runway |
| `freeagent6 doctor --live` | As above, plus live provider health probes |
| `freeagent6 models` | Configured model for every provider route |
| `freeagent6 config [--check]` | Show/validate effective configuration and profile |
| `freeagent6 setup` | Guided links to legitimate free-tier sign-ups |
| `freeagent6 usage [--format csv]` | Token usage, cost estimates, quota state, CSV export |
| `freeagent6 check [--strict]` | Pre-commit gate: secrets (always fail), FIXME, oversized files — offline |
| `freeagent6 todo [path] [--strict]` | Scan TODO/FIXME/HACK/XXX markers, offline; filter by `--marker`/`--owner`, `--format markdown` for issues |
| `freeagent6 changelog [--since TAG]` | Markdown release notes from git log, grouped by type, offline; `--output` writes a file |
| `freeagent6 stats [path] [--top N]` | Files/lines by language, largest files, test estimate, offline; `--exclude`, `--format markdown` |
| `freeagent6 config --export/--import/--diff PATH` | Move config between machines, preview changes (never key values) |
| `freeagent6 usage --alert-usd X` | Warn when month spend reaches $X; `--forecast` projects month end |
| `freeagent6 map [path]` | Compact repo outline: files + symbols, offline; `--format markdown`, `--output`, attach with `ask --map` |
| `freeagent6 templates [show NAME]` | Prompt templates for `ask --template NAME` (review/tests/explain/fix/refactor/docs) |
| `freeagent6 scan-secrets [path]` | Scan for API keys/tokens/`.env` files before committing |
| `freeagent6 completions <bash\|zsh\|fish>` | Print shell completions |
| `freeagent6 demo` | Offline mock demo, no key or network needed |

Useful flags, composable across commands where they make sense:

```bash
# Preview every change as a diff; write nothing
freeagent6 ask --dry-run "rename the config loader and update its callers"

# Named session you can resume tomorrow
freeagent6 ask --session refactor "start by mapping the auth module"
freeagent6 chat --session refactor

# Profiles: offline-only vs free-cloud (see Configuration)
freeagent6 --profile offline ask "review this diff"
freeagent6 --profile free-cloud chat

# Machine-readable output for scripts and CI
freeagent6 doctor --json
freeagent6 models --json
freeagent6 usage --json
```

Before you commit — the offline gate (no provider, no network, $0):

```bash
freeagent6 check            # secrets fail; FIXME/oversized files warn
freeagent6 check --strict   # CI version: FIXME fails too
freeagent6 todo --marker FIXME --format markdown   # cleanup checklist
freeagent6 changelog --since v0.4.0 --output NOTES.md
```

Shell completions:

```bash
# bash
eval "$(freeagent6 completions bash)"
# zsh
eval "$(freeagent6 completions zsh)"
# fish
freeagent6 completions fish | source
```

Add the line for your shell to its startup file to make it permanent.

## Providers and free tiers

Verified December 2026; free tiers churn, so re-check before depending on any
number. Full sources and caveats: [docs/RESEARCH.md](docs/RESEARCH.md).

| Route | Cost | Allowance (Dec 2026) | Card? | Catch |
|---|---|---|---|---|
| **Ollama** (local) | Free | Unlimited, offline | No account | Your hardware; smaller models than frontier hosted ones |
| **Gemini** (AI Studio) | Free tier | Flash / Flash-Lite free; per-model daily caps shown in the AI Studio dashboard (Google does not publish text-model numbers) | No | Free-tier content may be used to improve Google products |
| **Groq** | Free plan | Reports conflict after Dec 2026 limit cuts: roughly 10–30 req/min, 100–1,000 req/day, 8K tok/min, 200K tok/day per model | No | Daily token cap usually binds first |
| **OpenRouter** `:free` | Free | 20 req/min, 50 req/day; 1,000/day after a $10 lifetime credit purchase | No | Free roster rotates; failed requests count |
| **Anthropic** | **Paid, opt-in** | No free API tier; smallest credit purchase reported as $5 | Yes | Only ever called if you set a key *and* raise the budget above $0 |

Deliberately **not** a preset: GitHub Models, which was retired on
30 July 2026. Building on dead free tiers is how $0 tools quietly stop being
$0, so presets are re-verified and stale ones are removed.

Even at the most conservative reported caps, the three free tiers plus
unlimited local Ollama add up to hundreds of agent turns a day at $0 — every
day, with daily resets. Model quality varies by route; the router prefers
local first, so hosted free quota is spent only when local is unavailable or
you configure a different order.

## How the $0 promise works

1. **Ollama local first** — unlimited, offline, no account, never expires.
2. **Free tiers next** — Gemini, Groq, and OpenRouter `:free`, resetting daily.
3. **Automatic fallback** — a 429 or error on one provider moves to the next.
4. **Quota tracking** — daily request counts per provider; capped routes are
   skipped until they reset.
5. **Budget guard** — `FREEAGENT6_MONTHLY_BUDGET_USD` defaults to `0`. The
   optional paid Anthropic route is blocked at $0 and hard-stops at your cap.
6. **Usage log** — every call is recorded locally (`.freeagent6/usage.jsonl`)
   with token counts and cost estimates, so you can audit the $0 claim
   yourself.

## Configuration

Most people need no config file at all: export keys, run `doctor`, code.
Configuration exists for provider order, budgets, and profiles.

Environment variables:

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Gemini free-tier key (optional) |
| `GROQ_API_KEY` | Groq free-plan key (optional) |
| `OPENROUTER_API_KEY` | OpenRouter key for `:free` models (optional) |
| `ANTHROPIC_API_KEY` | Anthropic key for the optional paid route |
| `FREEAGENT6_MONTHLY_BUDGET_USD` | Hard monthly cap for paid routes. **Defaults to `0`** |
| `FREEAGENT6_BUDGET_ALERT_USD` | Warn when month spend reaches this amount (or set `budget_alert_usd` in config) |

Profiles let one machine behave differently per context. Put this in
`freeagent6.json` in your project (or `~/.config/freeagent6/config.json`);
run `freeagent6 config` to see your effective configuration. API keys never
belong in this file — environment variables only:

```json
{
  "monthly_budget_usd": 0,
  "profiles": {
    "offline":     { "providers": ["ollama"], "monthly_budget_usd": 0 },
    "free-cloud":  { "providers": ["ollama", "gemini", "groq", "openrouter"],
                     "monthly_budget_usd": 0 },
    "capped-paid": { "providers": ["ollama", "gemini", "groq", "openrouter",
                                   "anthropic"],
                     "monthly_budget_usd": 5 }
  }
}
```

```bash
freeagent6 --profile offline ask "explain this module"
freeagent6 config            # confirm what is actually in effect
```

## Security

- **Keys come only from environment variables** — never config files, never
  written to disk by FreeAgent6, never logged, never in usage records.
- `freeagent6 scan-secrets .` plus the pre-commit hook
  (`scripts/install-hooks.sh`) block common key/token patterns, private keys,
  and `.env` files from being committed. CI runs the same scan.
- **Writes and non-read-only shell commands ask for confirmation**, with a
  diff preview. `--dry-run` shows the plan and changes nothing.
- File tools are **sandboxed to the project root**; path escapes are refused.
- Project context respects `.gitignore`, so ignored files stay out of prompts.
- The budget guard is a security control too: a leaked config or a runaway
  loop cannot spend money that was never authorised.

Found a vulnerability? Please use a private GitHub security advisory rather
than a public issue, and never include real keys in a report. See
[SECURITY.md](SECURITY.md).

## Architecture

<p align="center">
  <img src="assets/architecture.svg" alt="FreeAgent6 architecture: CLI drives an agent loop, which calls a free-first router trying Ollama, Gemini, Groq, OpenRouter free tiers, then an optional paid Anthropic route blocked while the budget is $0. Tools, sessions, usage tracking, configuration and safety controls support the loop." width="100%">
</p>

```mermaid
flowchart LR
    CLI["CLI<br/>ask · chat · doctor · models<br/>sessions · config · completions"] --> Agent["Agent loop<br/>context · tool calls<br/>diff preview · confirmations"]
    Agent --> Router["Router<br/>fallback · quota tracking<br/>budget guard ($0 default)"]
    Router --> Ollama["1 · Ollama<br/>local · free"]
    Router --> Gemini["2 · Gemini<br/>free tier"]
    Router --> Groq["3 · Groq<br/>free tier"]
    Router --> OpenRouter["4 · OpenRouter<br/>:free models"]
    Router -. "blocked at $0" .-> Anthropic["5 · Anthropic<br/>paid · opt-in"]
    Agent --> Tools["Tools<br/>files · shell · git<br/>project-root sandbox"]
    Agent --> Sessions["Sessions<br/>persistent · resumable"]
    Router --> Usage["Usage &amp; cost<br/>tokens · estimates · quotas"]
```

The codebase mirrors the diagram: a CLI layer, an agent loop with
confirmation-gated tools, a free-first router (fallback, quotas, budget
guard, usage log), provider transports (Ollama, OpenAI-compatible streaming,
Anthropic, offline mock), `.gitignore`-aware context, environment-only
configuration, and the secret scanner. Standard library only, throughout.

Brand assets live in [`assets/`](assets/): [`logo.svg`](assets/logo.svg),
[`banner.svg`](assets/banner.svg), and
[`architecture.svg`](assets/architecture.svg).

## Roadmap

Direction, not promises — dates move, and honest scope beats hype:

- **Now (v0.7.1):** everything from v0.2.0 (sessions, diff preview +
  `--dry-run`, profiles, completions, `--json`, fix hints, `doctor --live`)
  plus `init`/`AGENTS.md` project instructions, `commit-msg`, streaming,
  usage CSV export, `doctor --fix`, strict config validation, atomic
  multi-file edits, history compaction, and runnable offline examples —
  plus review/test/context/usage-dashboard (v0.4.0) and
  stats/config-portability/budget-alerts/todo/changelog (v0.5.0), and
  scriptable `doctor` exit codes + corrupt-session reporting (v0.5.1), and
  shell-sandbox hardening + Ollama model guidance in `doctor` (v0.5.2),
  repo `map` + prompt templates + per-provider usage stats +
  undo/redo checkpoints + `fix` loop + codebase `search` +
  daily-quota reset reporting and the v0.5.3/v0.5.4
  sandbox/budget/config/secret hardening (v0.7.1 merge).
- **Next:** more verified free-tier presets as they appear (and removal of
  dead ones), better small-model prompting for local Ollama models, richer
  session management, and packaging polish (PyPI releases, signed tags).
- **Later:** MCP-style tool extensibility, headless/CI mode recipes, and
  editor integrations — only if they can be done without breaking the $0
  default or the zero-dependency rule.
- **The long goal:** become a dependable, widely used open-source tool —
  growing real users, downloads, dependent projects, and contributors,
  with sustainable maintenance. Tracked openly in
  [docs/GROWTH.md](docs/GROWTH.md); daily progress discipline is in
  [docs/DAILY_UPDATES.md](docs/DAILY_UPDATES.md).

## FAQ

**Does this give me access to Claude?**
No. Anthropic has no free API tier, and this project does not provide Claude
access, bypass payment, or abuse promotions. It is a coding-agent workflow
powered by local and free-tier models, with an optional budget-capped
Anthropic route using your own key.

**Then what does "6" mean?**
It's part of the project's name and branding — not a claim about duration,
access, or any third-party offer. What the name promises is in the first
word: free. The tool runs at $0 long-term via local models and legitimate
free tiers, for developers who can't pay for AI coding tools.

**Can it really stay at $0 long-term?**
Yes, with honest caveats. Ollama never expires and is unlimited; free tiers
reset daily but their limits and rosters change, and hosted model quality
varies. The budget guard means the failure mode is "slower or smaller model",
never "surprise bill". See the maths in [docs/RESEARCH.md](docs/RESEARCH.md).

**Why not just use OpenCode / Aider / Cline?**
You absolutely can — they are more mature and feature-rich, and the same free
keys work in them. Choose FreeAgent6 if the guaranteed $0 default, built-in
free-tier routing with quotas, secret scanner, and zero-dependency footprint
matter more to you than a larger feature set. Or use both.

**Will my keys leak?**
Keys are read only from environment variables and are never written to disk
or logs by FreeAgent6. The secret scanner, pre-commit hook, and CI scan block
commits containing common key patterns or `.env` files. No tool can make
leaks impossible — rotate any key you suspect is exposed.

**Which Ollama model should I pull?**
A coding model your RAM allows. The default preset is `qwen3-coder`; on
modest hardware, pull a smaller variant and point the Ollama route at it.
`freeagent6 models` shows what is configured, and `freeagent6 doctor` tells
you whether it is reachable.

**What happens when every free route is rate-limited?**
The router falls back through the chain, skips routes whose daily quota is
used up, and tells you plainly when everything is capped — with local Ollama
still available if it is running. It never silently switches to a paid route:
at the default $0 budget, paid providers are not called at all.

**Does it phone home or track me?**
No telemetry. Usage records are a local file you can read or delete. Network
traffic goes only to the providers you configured (and nowhere at all in
offline/`demo` use). Note that free-tier providers have their own data
policies — for example, Gemini free-tier content may be used to improve
Google products — so read each provider's terms before sending sensitive code.

## Contributing

<p align="center"><a href="https://github.com/keshavstack/freeagent6"><img src="assets/cta.svg" alt="Star FreeAgent6 — help developers find $0 AI coding" width="100%"></a></p>

Contributions are welcome — especially verified free-tier updates, small-model
prompting improvements, tests, and docs. Please read
[CONTRIBUTING.md](CONTRIBUTING.md) first. The ground rules that keep this
project what it is:

- Python 3.10+, **standard library only** — no new runtime dependencies
  without discussion.
- Provider presets must be legitimate free tiers or clearly-paid routes.
  No promo abuse, account farming, leaked keys, or terms-of-service bypasses;
  pull requests adding those will be closed.
- Cite sources and check dates when updating free-tier limits.
- Never commit API keys, `.env` files, or personal data; run
  `freeagent6 scan-secrets .` before committing.

Changelog: [CHANGELOG.md](CHANGELOG.md) ·
Research: [docs/RESEARCH.md](docs/RESEARCH.md) ·
Providers: [docs/providers.md](docs/providers.md) ·
Growth plan: [docs/GROWTH.md](docs/GROWTH.md) ·
Daily updates: [docs/DAILY_UPDATES.md](docs/DAILY_UPDATES.md)

## Licence

[MIT](LICENSE). Use it, fork it, ship it — keeping AI coding free for everyone
is the point. If it saves you money, a star on
[GitHub](https://github.com/keshavstack/freeagent6) helps other people
find it, and genuine usage by real developers is the only growth this
project will ever pursue.

## Disclaimer

FreeAgent6 is an independent open-source project. It is **not affiliated
with, endorsed by, or sponsored by Anthropic**. "Claude" is a trademark of
Anthropic. FreeAgent6 does not provide access to Claude, bypass payment, or
abuse promotions. Free-tier limits quoted here were verified in December
2026 and will
drift; check each provider before depending on them. Cost figures shown by
the tool are estimates, not billing records.

---

<p align="center">
  Built in public by <a href="https://keshavstack.vercel.app">Keshav</a> ·
  <a href="https://www.instagram.com/keshavstack.dev/">@keshavstack.dev</a> ·
  <a href="https://github.com/keshavstack/freeagent6">github.com/keshavstack/freeagent6</a><br>
  <sub>$0 by design · Real numbers only · No fake stars, downloads, or engagement — ever</sub>
</p>
