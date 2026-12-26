# Architecture

FreeAgent6 is deliberately small: stdlib-only Python, zero runtime
dependencies, and modules with one job each. You can audit the whole thing
in an afternoon — that is a feature, not a limitation.

## Overview

![FreeAgent6 architecture: CLI drives an agent loop calling a free-first router — Ollama, Gemini, Groq, OpenRouter free tiers, optional paid Anthropic route blocked at $0 budget — with sandboxed tools, sessions, usage tracking and secret scanning supporting the loop](assets/architecture.svg)

```mermaid
flowchart TD
    CLI["cli.py<br/>ask / chat / doctor / setup / usage<br/>scan-secrets / demo / models / config<br/>sessions / completions"]
    CFG["config.py<br/>provider presets, profiles<br/>keys from env only"]
    CTX["context.py<br/>.gitignore-aware project index<br/>git diff awareness"]
    AGENT["agent.py<br/>agent loop, tool blocks<br/>confirmation gates, --dry-run diffs"]
    ROUTER["router.py<br/>free-first fallback, quota tracker<br/>$0 budget guard, usage log"]
    PROV["providers.py<br/>Ollama / OpenAI-compatible streaming<br/>Anthropic / mock"]
    TOOLS["tools.py<br/>read / write / edit / shell / git-diff<br/>project-root sandbox, shell allowlist"]
    SEC["secrets.py<br/>secret scanner"]
    SESS["sessions<br/>named save / resume (--session)"]

    CLI --> CFG
    CLI --> AGENT
    CLI --> SEC
    AGENT --> CTX
    AGENT --> ROUTER
    AGENT --> TOOLS
    AGENT --> SESS
    ROUTER --> PROV
    CFG --> ROUTER
```

## Modules

| Module | Responsibility |
|---|---|
| `cli.py` | Command parsing and output (`--json`, `--profile`, `--session`, `--dry-run`); no business logic of its own |
| `agent.py` | The agent loop: prompt assembly, tool-call blocks, confirmation gates, dry-run diff preview |
| `router.py` | Free-first provider ordering, fallback on 429/errors, daily quota tracking, hard budget guard, local usage log |
| `providers.py` | Transports: Ollama local, OpenAI-compatible streaming (Gemini/Groq/OpenRouter presets), Anthropic, and an offline mock for `demo`/tests |
| `tools.py` | File/shell/git tools confined to the project root, with a shell allowlist and confirmation for writes |
| `context.py` | `.gitignore`-aware project indexing and `git diff` awareness for prompts |
| `config.py` | Legitimate free-tier presets and named profiles; keys from environment variables only |
| `secrets.py` | Scanner for key/token patterns, private keys, and `.env` files (CLI, pre-commit hook, CI) |

## Request flow

1. `ask`/`chat` loads the active profile and (optionally) resumes a named
   session.
2. The agent builds context from the project index (respecting
   `.gitignore`) plus current `git diff`.
3. The router picks the first ready free provider; on a rate limit or
   error it falls back to the next. Paid providers are skipped entirely
   while the budget guard is $0.
4. Model tool calls are validated: file paths must stay inside the project
   root, shell commands must pass the allowlist, and writes/non-read-only
   commands wait for user confirmation (or render as a `--dry-run` diff).
5. Results feed back into the loop; the call is recorded in the local usage
   log (provider/model/counts — never keys) and the session is saved.

## Design choices

- **Stdlib only.** No dependency tree, no supply-chain surface, installs
  anywhere Python 3.10+ runs. The cost — hand-rolled HTTP/streaming — is
  contained in `providers.py`.
- **Router as the $0 enforcement point.** Budget, quotas, and fallback live
  in one place, so no code path can call a paid provider around the guard.
- **Mock provider.** `demo` and the test suite run fully offline with no
  keys, which keeps CI honest and the first-run experience instant.
- **Project instructions.** `AGENTS.md` (scaffolded by `freeagent6 init`)
  is read into context alongside the file index, so conventions are
  stated once per project instead of once per prompt.
- **Transactions and compaction.** Multi-file edits apply atomically
  with rollback on failure; long histories compact locally and
  deterministically, with no extra model call (and no extra cost).
- **Confirmation over autonomy.** The agent proposes; the user disposes.
  This mirrors what larger tools (Cline, Aider) learned about trust — see
  [Research](RESEARCH.md) for the comparison that informed these choices.
