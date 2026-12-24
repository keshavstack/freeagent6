# Providers

FreeAgent6 routes free-first: local models and legitimate free tiers first,
automatic fallback on rate limits, and paid providers only behind an
explicitly raised budget guard.

!!! warning "Free tiers churn"
    Limits below were verified in **December 2026** against the sources in
    [Research](RESEARCH.md). Providers change allowances, model rosters,
    and terms without notice — re-check before depending on any number,
    and open a provider-update issue (with source + date) when one moves.

## Provider table

| Provider | Cost | Free allowance (Dec 2026) | Card? | Key env var | Notes |
|---|---|---|---|---|---|
| **Ollama** (local) | $0 | Unlimited, offline | No account | — | Quality depends on your hardware/model. The never-expires baseline. |
| **Gemini** (AI Studio) | $0 free tier | Flash / Flash-Lite free; per-model daily caps shown in the AI Studio dashboard (Google does not publish text-model numbers) | No | `GEMINI_API_KEY` | Free-tier content may be used to improve Google products. |
| **Groq** | $0 free plan | Reports conflict (Dec 2026): roughly 10–30 req/min, 100–1,000 req/day, 8K tok/min, 200K tok/day per model | No | `GROQ_API_KEY` | Daily token cap tends to bind first; limits were cut in Dec 2026. |
| **OpenRouter** `:free` | $0 | 20 req/min, 50 req/day (1,000/day after a $10 lifetime credit purchase) | No | `OPENROUTER_API_KEY` | Free model roster rotates; failed requests count against the cap. |
| **Anthropic** | Paid, optional | **No free API tier** (smallest credit purchase reported as $5, Dec 2026) | Yes | `ANTHROPIC_API_KEY` | Only called when you raise `FREEAGENT6_MONTHLY_BUDGET_USD` above 0. |
| ~~GitHub Models~~ | — | **Retired 2026-07-30** | — | — | Deliberately **excluded**: verified Dec 2026 that the service was retired; do not build on it. |

## How routing works

1. Providers are tried in free-first order (local, then free tiers, then —
   only if budget allows — paid).
2. A rate-limit (429) or provider error falls through to the next provider
   automatically; you see which provider answered.
3. The quota tracker counts daily requests per provider locally and skips
   routes that have hit their known daily cap.
4. The budget guard (`FREEAGENT6_MONTHLY_BUDGET_USD`, default `0`) blocks
   paid providers entirely at $0 and hard-stops spend at your cap.
5. Every call is written to the local usage log (`freeagent6 usage`) —
   provider, model, and counts, never keys or prompt secrets.

## Choosing a setup

- **No accounts, fully offline:** Ollama only. Unlimited and private;
  model quality is bounded by your machine.
- **Best $0 quality:** Ollama + all three free tiers. Fallback spreads
  load across daily resets — hundreds of agent turns a day even at
  conservative caps.
- **Occasional frontier quality:** add Anthropic with a small explicit
  budget cap. The guard makes overspend impossible; free routes still go
  first.

Run `freeagent6 setup` for official signup links (you create accounts
yourself; FreeAgent6 never sees your password), `freeagent6 doctor` to see
which routes are ready, and `freeagent6 models` to list configured models.

## Requesting a provider

New presets must be legitimate: an official free tier, a local runner, or a
clearly-paid API behind the budget guard. Use the provider-request issue
template and include the official source link, the allowance, card
requirement, data-use caveats, and the date you checked. Promo abuse,
account farming, and shared/leaked keys are out of scope and will be
closed.
