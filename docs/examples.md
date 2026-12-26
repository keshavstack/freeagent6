# Examples gallery

![FreeAgent6 workflow](assets/workflow.svg)

Runnable, offline, $0 examples — no API key, no network. From the repo
root, either install first (`pip install -e .`) or prefix each command
with `PYTHONPATH=.` exactly as shown:

```bash
PYTHONPATH=. python ../examples/mock_agent.py
```

> Verified by running every example below. Outputs are real; dates and
> token counts in the usage export will differ on your machine.

## The agent loop, offline — `mock_agent.py`

The full agent loop + tool calls against the mock provider:

```console
$ PYTHONPATH=. python ../examples/mock_agent.py
Done — created hello.py.
print('hello from FreeAgent6')
```

## Automatic fallback on HTTP 429 — `router_fallback.py`

When a provider rate-limits you, the next route answers:

```console
$ PYTHONPATH=. python ../examples/router_fallback.py
fallback after route-a: HTTP 429: rate limited (mock)
Answered by the fallback route.
provider=mock model=mock-1 tokens=15 cost=$0.00
```

## Usage log as CSV — `usage_export.py`

Every call is recorded locally; export it for your own analysis:

```console
$ PYTHONPATH=. python ../examples/usage_export.py
date,provider,model,input_tokens,output_tokens,total_tokens,cost_usd
2026-12-26,mock,mock-1,163,34,197,0.0
```

## Offline diff review — `review_offline.py`

Deterministic review findings, no provider called:

```console
$ PYTHONPATH=. python ../examples/review_offline.py
[note] app.py: print() added — intended output?
[note] app.py: unresolved marker left in change
[error] app.py: dynamic code / shell execution — verify input is trusted
[note] : code changed without test changes
```

## The pre-commit gate from Python — `precommit_check.py`

Secrets always fail; FIXME warns normally and fails with `--strict`:

```console
$ PYTHONPATH=. python ../examples/precommit_check.py
work in progress (default): PASS
  [pass] secrets: no API keys/tokens/.env files found
  [warn] fixme: 1 FIXME marker(s) -- fix or downgrade to TODO before release
  ...
CI gate (--strict): FAIL
after adding a .env file: FAIL
```

## Where to go next

- [Command reference](commands.md) — every command and flag
- [Providers and free tiers](providers.md) — verified limits
- [Good first issues](good-first-issues.md) — small, real starter tasks
