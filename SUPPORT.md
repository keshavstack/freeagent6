# Support

FreeAgent6 is a small, volunteer-maintained open-source project. Support is
best-effort, and good reports get answered fastest.

## Before asking

1. Run `freeagent6 doctor` — it shows which providers are ready, which keys
   are missing, and the state of your budget guard.
2. Try `freeagent6 demo` — it runs offline with a mock provider, no key
   needed, and confirms the CLI itself works.
3. Check the docs: [install](docs/install.md),
   [providers](docs/providers.md), [configuration](docs/configuration.md),
   [security](docs/security.md), and the [FAQ](docs/faq.md).
4. Search existing issues and discussions for the same problem.

## Where to go

| Need | Where |
|---|---|
| Bug in FreeAgent6 | Open a bug report issue (template asks for version, OS, provider) |
| Feature idea | Open a feature request issue |
| New free-tier provider preset | Open a provider request issue, with source + date checked |
| Usage question / idea / show-and-tell | GitHub Discussions: https://github.com/keshavsurname98-web/freeagent6/discussions |
| Security vulnerability | Private vulnerability reporting — see [SECURITY.md](SECURITY.md). Never a public issue |
| Conduct concern | See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) |

## What to include

- FreeAgent6 version (`freeagent6 --version`), OS, Python version
- Provider in use (Ollama / Gemini / Groq / OpenRouter / Anthropic / mock)
- The exact command, what you expected, and what happened
- Relevant output, e.g. `freeagent6 doctor` or `--json` output

**Never include API keys, tokens, `.env` contents, or personal data.** If a
key was exposed, rotate it with the provider immediately — deleting the post
is not enough.

## What support cannot do

- Provide API keys, accounts, or free Claude access. FreeAgent6 routes to
  local models and free tiers you sign up for yourself; see
  [docs/CLAUDE_ACCESS.md](docs/CLAUDE_ACCESS.md) for legitimate free Claude
  programs.
- Override a provider's rate limits or terms. Free tiers churn; if a limit
  changed, a provider-request/update issue with a dated source is the fix.
- Guarantee response times. Maintainers triage in batches; a clear,
  reproducible report is the best way to move up the queue.

## Helping others

Answering questions in Discussions, improving docs, and confirming whether a
bug reproduces on your setup are all real contributions — see
[CONTRIBUTING.md](CONTRIBUTING.md) and [GOVERNANCE.md](GOVERNANCE.md) for how
contributors grow into maintainers.
