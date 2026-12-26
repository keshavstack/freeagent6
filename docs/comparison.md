# FreeAgent6 vs the alternatives — honestly

FreeAgent6 is small and new. The tools below are excellent, mature, and
used by far more people. This page exists so you can pick the right one
— including when that is not FreeAgent6. Background and dated sources:
[Research](RESEARCH.md) (checked Dec 2026; star counts approximate).

| | FreeAgent6 | OpenCode | Aider | Cline | goose | Continue |
|---|---|---|---|---|---|---|
| Surface | Terminal CLI | Terminal + desktop | Terminal | IDE + CLI | Local agent + extensions | IDE assistant |
| Stack | Python, stdlib only, zero runtime deps | TypeScript | Python | TypeScript | Rust | TypeScript |
| $0 by design | **Yes — hard budget guard defaults to $0; paid routes never called** | Bring your own provider/key | Bring your own key | Bring your own key | Bring your own provider | Bring your own provider |
| Free-tier routing | Built in: Ollama → Gemini → Groq → OpenRouter `:free`, quota tracking, auto-fallback | Provider-agnostic, you configure | Model choice per run | Provider choice in UI | Provider choice | Config-as-code |
| Local models | Ollama baseline, offline | Yes | Yes | Yes | Yes | Yes |
| Approvals before writes/commands | Yes, confirmation gates + `--dry-run` diffs | Yes | Git-commit based flow | Yes, a core strength | Yes | IDE-native |
| Extensibility | Deliberately small; no plugin/MCP surface yet | LSP, subagents | Repo map, voice, lint/test loops | MCP tools | MCP-first extensions | Custom assistants, MCP |
| Maturity | New, 1 maintainer, daily updates | Very large community | Large community | Large community | Large community | Large community |

## Choose FreeAgent6 when

- You cannot or will not pay for AI coding tools, and want a guarantee —
  not a setting you hope you configured right — that spend stays $0.
- You want something auditable in an afternoon: stdlib-only Python, no
  dependency tree, keys only from environment variables.
- Free-tier quotas keep interrupting you and you want automatic
  fallback across providers plus a local Ollama baseline.

## Choose something else when

- You want an IDE-integrated experience (Cline, Continue), MCP tools
  (Cline, goose), LSP/subagents (OpenCode), or Aider's mature
  git-commit pair-programming flow.
- You already pay for a frontier model and want the richest harness
  around it. FreeAgent6's optional paid route is budget-capped and
  deliberately secondary.
- You need a big community, plugins, or enterprise support today.

The same legitimate free keys work in those tools too. FreeAgent6
complements them; it does not need to replace them to be useful.

## What FreeAgent6 will not do

- It is not Claude and gives no access to Anthropic's models for free —
  Anthropic has no free API tier.
- No promo abuse, fake accounts, shared keys, or payment bypass, ever.
- No fake stars, downloads, or engagement. Growth claims in this repo
  are real numbers or they are not made.
