# Examples gallery

Runnable, offline, $0 examples — no API key, no network. From the repo
root, either install first (`pip install -e .`) or prefix each command
with `PYTHONPATH=.` exactly as shown:

| Example | What it shows |
|---|---|
| `mock_agent.py` | The full agent loop + tool calls against the mock provider |
| `router_fallback.py` | Automatic fallback when a provider returns HTTP 429 |
| `usage_export.py` | Exporting the local usage log as CSV |
| `review_offline.py` | Deterministic offline diff-review findings |
| `repo_stats.py` | Offline repo stats: files/lines by language, largest files, test estimate |
| `budget_alert.py` | Budget-alert warnings, including paid spend at the $0 default |
| `quota_status.py` | Daily free-quota remaining per provider, and when the counter resets (local + UTC) |
| `precommit_check.py` | The `check` gate: secrets fail, FIXME warns (fails with `--strict`) |
| `doctor_gate.py` | Gating a script/CI job on $0 readiness via `doctor`'s exit code |
| `repo_map.py` | Compact repo outline: files + symbols, token estimate, secret files never read |
| `undo_checkpoint.py` | Checkpointed agent edits with undo/redo |

> Verified by running every example below. Outputs are real; dates and
> token counts in the usage export will differ on your machine.

## The agent loop, offline — `mock_agent.py`

The full agent loop + tool calls against the mock provider:

```console
$ PYTHONPATH=. python examples/mock_agent.py
Done — created hello.py.
print('hello from FreeAgent6')
```

## Automatic fallback on HTTP 429 — `router_fallback.py`

When a provider rate-limits you, the next route answers:

```console
$ PYTHONPATH=. python examples/router_fallback.py
fallback after route-a: HTTP 429: rate limited (mock)
Answered by the fallback route.
provider=mock model=mock-1 tokens=15 cost=$0.00
```

## Usage log as CSV — `usage_export.py`

Every call is recorded locally; export it for your own analysis:

```console
$ PYTHONPATH=. python examples/usage_export.py
date,provider,model,input_tokens,output_tokens,total_tokens,cost_usd,ok,latency_ms
2026-12-26,mock,mock-1,163,34,197,0.0,true,
```

## Offline diff review — `review_offline.py`

Deterministic review findings, no provider called:

```console
$ PYTHONPATH=. python examples/review_offline.py
[note] app.py: print() added — intended output?
[note] app.py: unresolved marker left in change
[error] app.py: dynamic code / shell execution — verify input is trusted
[note] : code changed without test changes
```

## The pre-commit gate from Python — `precommit_check.py`

Secrets always fail; FIXME warns normally and fails with `--strict`:

```console
$ PYTHONPATH=. python examples/precommit_check.py
work in progress (default): PASS
  [pass] secrets: no API keys/tokens/.env files found
  [warn] fixme: 1 FIXME marker(s) -- fix or downgrade to TODO before release
  ...
CI gate (--strict): FAIL
after adding a .env file: FAIL
```

## Repo stats, offline — `repo_stats.py`

Files/lines by language, largest files, and a labelled test estimate:

```console
$ PYTHONPATH=. python examples/repo_stats.py
83 files, 11,202 lines
  Python         30 files     6,749 lines
  Markdown       23 files     3,181 lines
  ...
~216 tests estimated in 10 test file(s)
```

## Budget alerts — `budget_alert.py`

Warnings when spend approaches your cap — and if any paid spend is
recorded while the guard is $0:

```console
$ PYTHONPATH=. python examples/budget_alert.py
$0 budget, no spend: no warning
$5 budget, $4.20 spent: month spend $4.2000 is approaching your $5.00 budget (84%)
$5 budget, alert at $1, $1.30 spent: month spend $1.3000 reached your alert threshold $1.00
```


## Daily quota and reset time — `quota_status.py`

How much free quota is left today on each route, and when the daily
counter resets — local midnight, with the UTC equivalent for
providers that reset at UTC midnight:

```console
$ PYTHONPATH=. python examples/quota_status.py
ollama: 0 requests today, no known daily cap
gemini: 0 requests today, no known daily cap
groq: 0/100 requests today, 100 left
openrouter: 0/50 requests today, 50 left
counter resets 2026-12-29T00:00:00+00:00 UTC (2026-12-29T00:00:00Z UTC)
```

(Your timezone and counts will differ; pass a usage-log path as the
first argument to read a specific log.)

## Where to go next

- [Command reference](../docs/commands.md) — every command and flag
- [Providers and free tiers](../docs/providers.md) — verified limits
- [Good first issues](../docs/good-first-issues.md) — small, real starter tasks

## Gate a pipeline on $0 readiness — `doctor_gate.py`

`doctor` exits 0 when a free route is ready, 1 when none is:

```console
$ PYTHONPATH=. python examples/doctor_gate.py
No $0 route ready yet. Run `freeagent6 setup`, or start Ollama: `ollama pull qwen3-coder && ollama serve`.
$ echo $?
1
```

(With Ollama running or a free-tier key set, it prints the ready
verdict and exits 0.)
