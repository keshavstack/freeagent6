# Troubleshooting

Start with the built-in checks — they answer most problems without guessing:

```bash
freeagent6 doctor          # routes, keys present?, budget guard, config
freeagent6 doctor --json   # same, machine-readable (paste into bug reports)
freeagent6 config --check  # validate config without calling any provider
freeagent6 usage           # recorded spend + daily quota use
```

Never paste API keys into issues, logs, or screenshots. `doctor` reports
only whether a key is present, never its value.

## "No provider available" / every route skipped

1. Run `freeagent6 doctor`. It lists each route and why it is not ready
   (missing key, quota reached, budget guard, Ollama unreachable).
2. Local baseline: is Ollama running? `ollama serve`, then pull a model,
   e.g. `ollama pull qwen3-coder`. FreeAgent6 talks to it on
   `http://localhost:11434` by default.
3. Free-cloud routes need their key in the environment of the *same*
   terminal: `GEMINI_API_KEY`, `GROQ_API_KEY`, or `OPENROUTER_API_KEY`.
   A key exported in another window or only in your IDE will not be seen.
4. If quotas are exhausted for today, that is expected behaviour — the
   router skips capped routes instead of failing mid-task. Ollama still
   works; cloud quotas reset daily. See [Providers](providers.md).

## Rate limited (HTTP 429)

Normal on free tiers. The router automatically falls back to the next
ready provider and records the cap so it stops retrying a dead route.
If you see 429s from every cloud route, use Ollama until quotas reset —
do not create extra accounts to dodge limits; that violates provider
terms and is not something this project supports.

## It refuses to call Anthropic / a paid model

That is the budget guard working. `FREEAGENT6_MONTHLY_BUDGET_USD`
defaults to `0`, and at $0 paid providers are never called. Raise it
deliberately if you want the optional paid route; spend then hard-stops
at your cap. Check state any time with `freeagent6 usage`.

## Config errors

Config is validated strictly: unknown keys, wrong types, unknown
providers, and negative budgets fail fast with a message naming the
problem. Run `freeagent6 config --check`, fix the named key, re-run.
`freeagent6 init` regenerates a known-good starter config in a new
project.

## Edits or shell commands are blocked

By design: file tools are confined to the project root, shell commands
must pass an allowlist, and writes/non-read-only commands wait for your
confirmation. Use `--dry-run` to preview a diff without writing. If a
legitimate command is blocked, open an issue with the exact command —
allowlist additions are reviewed case by case, not blanket-enabled.

## Secret scanner flagged my commit

`freeagent6 scan-secrets` (and the pre-commit gate) block key/token
patterns, private keys, and `.env` files. If the match is a real key:
rotate it first, then remove it from the diff and history. If it is a
false positive (a test fixture, a documented example), say so in an
issue with the pattern shape — never the real value.

## Slow or weak answers from the local model

Local quality is bounded by your hardware and model size. Pull the
largest coding model your RAM allows, keep prompts focused, and let
free-cloud routes handle bigger tasks when quotas allow. Smaller
models are fine for explain/commit-msg style work.

## Session will not resume

Sessions are local files named by `--session`. `freeagent6 sessions`
lists what exists; check you are in the same project directory and
using the same session name. Corrupt session files are reported, not
silently loaded — delete the named session and start fresh if needed.
Session state can contain prompts and file contents: never commit it.

## Still stuck?

Open a [GitHub issue](https://github.com/keshavstack/freeagent6/issues)
with: your OS + Python version, the exact command, the error text, and
`freeagent6 doctor --json` output (keys are never included). Questions
and ideas belong in
[Discussions](https://github.com/keshavstack/freeagent6/discussions).
