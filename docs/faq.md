# FAQ

## Does this give me access to Claude?

No. Anthropic has no free API tier, and FreeAgent6 is not affiliated with
Anthropic. It provides a Claude-*style* coding workflow — an agent loop
with tools, edits, and shell — on local and free-tier models, plus an
optional budget-capped Anthropic route with your own paid key.

## Can it really stay at $0 long-term?

Yes, with honest caveats. Ollama locally is unlimited and never expires.
The Gemini, Groq, and OpenRouter `:free` tiers reset daily, so even at
conservative Dec-2026 caps the router has hundreds of agent turns a day to
spread across providers. Quality and limits vary by provider and hardware,
and free tiers can change — the [provider table](providers.md) and
[research notes](RESEARCH.md) show the verified numbers and sources.

## What happens when a free tier rate-limits me?

The router falls back to the next ready provider automatically, and the
quota tracker skips routes that have hit their known daily cap. If every
route is capped, local Ollama still works — that is why it is the baseline.

## Will it ever spend my money by accident?

The budget guard (`FREEAGENT6_MONTHLY_BUDGET_USD`) defaults to `0`, and at
$0 paid providers are never called. If you raise it, spend hard-stops at
your cap. `freeagent6 doctor` and `freeagent6 usage` show the guard state
and recorded spend at any time.

## Where do my API keys live?

In environment variables only. FreeAgent6 never writes keys to disk, logs
them, or puts them in usage records, sessions, or config profiles. The
`scan-secrets` command, pre-commit hook, and CI block key patterns and
`.env` files from being committed. See the [security model](security.md).

## Which Ollama model should I pull?

A coding model your RAM allows — the default preset is `qwen3-coder`;
smaller variants suit modest hardware. `freeagent6 models` shows what is
configured, and `--profile` lets you keep different setups side by side.

## How is this different from OpenCode, Aider, or Cline?

Those are excellent, larger tools (TypeScript/Rust, IDE or Docker surfaces).
FreeAgent6's niche is the $0 guarantee itself: stdlib-only Python,
free-first routing, a hard $0-default budget guard, quota tracking, and a
secret scanner — auditable in an afternoon. The same free keys work in
those tools too; use whichever UI you prefer. Full comparison:
[FreeAgent6 vs the alternatives](comparison.md) and [Research](RESEARCH.md).

## Why is GitHub Models not a provider?

It was retired on 2026-07-30 (verified Dec 2026), so building on it would
break. It is deliberately excluded from the presets.

## Can I use it in scripts or CI?

Yes: `--json` gives machine-readable output on supported commands,
`--dry-run` previews edits without writing, and the offline `demo`/mock
provider lets CI smoke-test without keys. Confirmation gates still apply
to real writes — review diffs before approving automated changes.

## How do I resume a conversation?

Name it: `freeagent6 chat --session my-task`, then resume later with the
same `--session` name. `freeagent6 sessions` lists and manages saved
sessions. Session state is local and can contain prompts/file contents, so
do not commit it.

## How do I set up a project?

Run `freeagent6 init` in your project. It creates `freeagent6.json`
(free routes, $0 budget, offline/free-cloud profiles), an `AGENTS.md`
where you describe your stack and test command once — FreeAgent6 reads
it into every session — and ignores local state in `.gitignore`.

## My config has a typo. What happens?

Config is validated strictly: unknown keys, wrong types, unknown
providers, and negative budgets fail fast with a message naming the
problem, instead of being silently ignored. `freeagent6 config --check`
validates without running anything else.

## Can it write my commit messages?

Yes: stage your changes and run `freeagent6 commit-msg`. It uses the
free-first router, and if no provider is available (or with
`--offline`) a local heuristic writes a conventional-commit message
from the diff. It only prints the message — committing stays yours.

## How can I help?

Use it, report bugs with `doctor` output, improve docs, or add a legitimate
provider preset with a dated source. See
[CONTRIBUTING.md](https://github.com/keshavstack/freeagent6/blob/main/CONTRIBUTING.md)
and [GOVERNANCE.md](https://github.com/keshavstack/freeagent6/blob/main/GOVERNANCE.md).
Growth is genuine quality only — no fake stars, downloads, or spam, ever.

## Something is broken. Where do I start?

[Troubleshooting](troubleshooting.md) — `freeagent6 doctor` first, then
the symptom list (no provider, 429s, budget guard, config, blocked
tools, secret scanner, sessions).
