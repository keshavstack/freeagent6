# Configuration

FreeAgent6 is configured by environment variables (for secrets and the
budget) plus named **profiles** for non-secret settings. API keys are read
from the environment only — never from config files, so there is nothing
secret to accidentally commit.

## Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `FREEAGENT6_MONTHLY_BUDGET_USD` | Hard monthly budget guard. Paid providers are blocked at `0` and hard-stop at the cap. | `0` |
| `GEMINI_API_KEY` | Gemini free-tier key (AI Studio) | unset |
| `GROQ_API_KEY` | Groq free-plan key | unset |
| `OPENROUTER_API_KEY` | OpenRouter key (`:free` models) | unset |
| `ANTHROPIC_API_KEY` | Anthropic paid key (optional; budget-gated) | unset |

```bash
export GEMINI_API_KEY="..."
export FREEAGENT6_MONTHLY_BUDGET_USD=0    # the $0 default, stated explicitly
freeagent6 doctor                          # confirm what is ready
```

Ollama needs no key; it is reached locally when `ollama serve` is running.

## Profiles

Profiles bundle non-secret settings (preferred providers/models and CLI
defaults) under a name, so e.g. a fully-offline setup and a free-tier setup
can coexist:

```bash
freeagent6 config                 # show active configuration
freeagent6 --profile offline ask "explain this repo"
freeagent6 --profile freetier chat
```

Run `freeagent6 config --help` for the exact profile commands in your
version. Profiles never contain API keys — keys stay in environment
variables regardless of profile, and the secret scanner still applies.

## Sessions

Conversations can be saved and resumed by name:

```bash
freeagent6 chat --session refactor-auth     # start or resume
freeagent6 ask --session refactor-auth "now add tests for that"
freeagent6 sessions                          # list/manage saved sessions
```

Session state is stored locally. Treat session files like your code: they
can contain prompts and file contents, so do not commit them (the default
`.gitignore` covers local FreeAgent6 state).

## Output and preview flags

| Flag | Effect |
|---|---|
| `--json` | Machine-readable JSON output for scripting/CI (where supported) |
| `--dry-run` | Preview planned edits as a diff; write nothing |
| `--session <name>` | Save/resume a named conversation |
| `--profile <name>` | Use a named configuration profile |

```bash
freeagent6 ask --dry-run "rename getUser to fetchUser everywhere"
freeagent6 doctor --json
freeagent6 usage --json
```

`--dry-run` is the safe way to evaluate a task before letting the agent
write; normal runs still ask for confirmation before writes and
non-read-only shell commands (see [Security](security.md)).

## Inspecting state

```bash
freeagent6 doctor     # providers ready/missing, budget guard, spend so far
freeagent6 models     # configured providers and models
freeagent6 usage      # local usage log + daily quota/budget summary
freeagent6 config     # active configuration and profile
```

If something looks wrong, `doctor` output (with keys redacted — it never
prints them) is the most useful thing to attach to a bug report.
