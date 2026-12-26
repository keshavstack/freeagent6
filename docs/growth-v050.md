# Growth asset draft — v0.5.0 (DRAFT, NOT SENT)

Prepared for review only. Nothing here has been posted, submitted, or
sent anywhere. Every claim below is verifiable in this repo; update the
numbers from the actual release before using any of it. Follow
[docs/GROWTH.md](GROWTH.md): real users only, no fake engagement.

## Awesome-list entry (draft)

For an "awesome AI coding tools / terminal agents" style list, if the
list's contribution rules allow self-submission and the project meets
its maturity criteria at submission time:

```markdown
- [FreeAgent6](https://github.com/keshavstack/freeagent6) - Open-source
  terminal coding agent designed to cost $0: local Ollama models and
  legitimate free tiers (Gemini, Groq, OpenRouter `:free`) behind a
  free-first router with automatic fallback, a hard monthly budget
  guard that defaults to $0, and zero runtime dependencies
  (Python 3.10+ standard library only).
```

Checklist before submitting anywhere:

- [ ] Read that list's CONTRIBUTING rules; some require a minimum age,
      stars, or forbid self-submission — respect them as written.
- [ ] Confirm the repo link, install instructions, and licence resolve.
- [ ] One list at a time, with a genuine description; no mass PRs.

## Show HN draft (do not post without review)

Title options (keep factual, no hype):

- `Show HN: FreeAgent6 – a coding agent with a hard $0 budget guard`
- `Show HN: FreeAgent6 – local/free-tier coding agent, zero dependencies`

Draft body:

> I built FreeAgent6 because AI coding tools assume a paid API key.
> It routes to local Ollama models first, then legitimate free tiers
> (Gemini, Groq, OpenRouter `:free` models) with automatic fallback
> when a provider rate-limits, and it has a hard monthly budget
> guard that defaults to $0 — a paid provider is never called unless
> you explicitly raise the cap and supply your own key.
>
> It's Python standard library only (zero runtime dependencies), so
> it's auditable in an afternoon. Beyond ask/chat it has resumable
> sessions, diff-previewed confirm-gated edits, a secret scanner,
> and offline tools (`stats`, `todo`, `changelog`) that need no
> provider at all. v0.5.0 adds repo stats, config export/import
> between machines (key values are never exported), and budget
> alerts that warn before spend reaches your cap.
>
> Honest limits: free/local models are smaller than frontier models,
> free tiers have daily caps and can change, and the project is
> young and small compared with mature tools like Aider or OpenCode —
> if you have a paid key, those may serve you better. This is for
> people who can't or won't pay, and want a guaranteed $0 default.
>
> Repo: https://github.com/keshavstack/freeagent6
> Feedback welcome, especially on the router/budget-guard design.

Before posting: verify install from a clean environment, be present
to answer comments honestly, and do not ask anyone for upvotes.

## Release post snippet (draft, for the project's own channels)

> FreeAgent6 v0.5.0: `stats` for offline repo insight, config
> export/import between machines (never key values), and budget
> alerts that warn before spend reaches your cap — at the $0
> default, any recorded paid spend warns. Still zero dependencies,
> still $0 by default. Changelog: CHANGELOG.md

Fill in the real test count and release link at publish time; do not
post numbers that have not been verified in the released build.
