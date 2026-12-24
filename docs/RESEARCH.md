# Research — open-source coding agents & free tiers (checked 24 Dec 2026)

## Existing open-source projects compared

Star counts are approximate, from GitHub-API-based roundups dated Dec 2026
(sources below). FreeAgent6 copies no code from any of them; it is a small,
clean-room Python CLI inspired by their proven patterns.

| Project | Licence | Stars (Dec 2026) | Architecture | What we learned |
|---|---|---|---|---|
| OpenCode | MIT | ~235k | TypeScript terminal/desktop agent, any provider, LSP, subagents | Provider-agnostic routing is the winning default |
| OpenHands | MIT | ~96k | Python/TS autonomous agent in Docker sandbox, LiteLLM routing | Sandboxing + headless runs matter for autonomy |
| Cline | Apache-2.0 | ~72k | VS Code/JetBrains/CLI agent, MCP tools, approvals | Approval gates before writes/commands build trust |
| goose | Apache-2.0 | ~57k | Rust local agent, MCP-first extensions | Local-first + extensible tools |
| Aider | Apache-2.0 | ~51k | Python terminal pair programmer, repo map, git commits | Git-aware context, small focused edits |
| Continue | Apache-2.0 | ~37k | IDE assistant, custom assistants, MCP | Config-as-code per project |
| LiteLLM | MIT core (enterprise/ separate) | ~65k | Proxy/SDK: one OpenAI-shaped API, budgets, fallbacks | Budget caps + fallback chains at the router layer |
| Ollama | MIT | ~189k | Local model runner, OpenAI-compatible API on :11434 | Zero-cost, offline, no-account baseline |

Sources:
- https://www.xerj.org/compare/claude-code-alternatives-2026
- https://amux.io/lists/open-source-ai-coding-tools-2026/
- https://www.pondero.ai/agents/guides/top-open-source-ai-tools-github-ranked/
- https://blog.elest.io/open-source-claude-code-alternatives-you-can-self-host-in-2027/

**Why build our own small CLI instead of forking:** the giants are excellent
but heavy (TypeScript/Rust, IDE or Docker surfaces). FreeAgent6's niche is the
$0 guarantee itself: stdlib-only Python, free-first routing, a hard budget
guard that defaults to $0, quota tracking, and a secret scanner — auditable
in an afternoon, runnable anywhere Python runs. It complements, not replaces,
OpenCode/Aider/Cline: point any of them at the same free providers if you
prefer their UI.

## Free tiers verified (Dec 2026)

Free tiers churn — re-check before depending on any number.

| Route | Free allowance | Card? | Catch |
|---|---|---|---|
| Ollama (local) | Unlimited, offline | No account | Your hardware; smaller models than frontier |
| Gemini API (AI Studio) | Flash/Flash-Lite free; per-model daily caps in AI Studio dashboard (Google doesn't publish text-model numbers) | No | Free-tier content may be used to improve Google products |
| Groq | Free plan; Dec 2026 reports conflict: 10–30 req/min, 100–1,000 req/day, 8K tok/min, 200K tok/day per model | No | Daily token cap binds first; limits were cut in Dec 2026 |
| OpenRouter `:free` models | 20 req/min, 50 req/day; 1,000/day after $10 lifetime credit purchase | No | Roster rotates; failed requests count |
| GitHub Models | **Retired 30 Jul 2026** — not available | — | Do not build on it |
| Anthropic API | **No free tier**; smallest credit purchase $5 (per Dec 2026 reporting) | Yes | Optional paid route here, budget-capped |

Sources:
- https://freevpslab.com/posts/free-ai-api-tiers-compared-2026/ (checked 20 Dec 2026)
- https://www.masaischool.com/resources/tools/free-llm-apis-for-developers (checked 23 Dec 2026)
- https://continuumcode.ai/guides/free-llm-api/ (checked 30 Nov 2026)
- https://decodethefuture.org/en/best-free-llm-apis-2026/

## The honest $0 / 6-months math

- Ollama alone: $0 forever, unlimited — quality depends on your machine.
- Plus three free tiers resetting daily: even at the most conservative
  reported caps (Groq ~100 req/day + OpenRouter 50/day + Gemini Flash-Lite
  daily cap), that's hundreds of agent turns a day at $0, every day, for
  6 months and beyond — as long as providers keep free tiers.
- The router falls back automatically on 429s, tracks daily quota use, and
  the budget guard (default $0) makes accidental spend impossible: paid
  providers are simply never called.
- What this is **not**: free Claude. Anthropic has no free API tier and this
  project does not bypass payment, abuse promos, or use anyone else's keys.
  For legitimate free Claude routes, see CLAUDE_ACCESS.md.

## v0.2.0 update (24 Dec 2026)

The research above still stands as checked. v0.2.0 turned its conclusions
into project infrastructure: the provider presets and limits are now also
summarised for users in [providers.md](providers.md) (same Dec-2026
verification, GitHub Models still excluded as retired 2026-07-30), the
confirmation-gate/sandbox patterns borrowed from Cline/Aider are documented
in [security.md](security.md) and [architecture.md](architecture.md), and
the Claude for Open Source path gained explicit growth milestones in
[CLAUDE_ACCESS.md](CLAUDE_ACCESS.md) — dependent repos and monthly
downloads, not stars. Free-tier numbers must be re-verified with dated
sources before each release that touches provider presets; when a number
changes, update this file and providers.md together.
