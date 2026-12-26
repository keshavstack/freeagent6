# Examples

Runnable, offline, $0 examples. From the repo root (after
`pip install -e .`, or with `PYTHONPATH=.`):

| Example | What it shows |
|---|---|
| `mock_agent.py` | The full agent loop + tool calls against the mock provider |
| `router_fallback.py` | Automatic fallback when a provider returns HTTP 429 |
| `usage_export.py` | Exporting the local usage log as CSV |
| `review_offline.py` | Deterministic offline diff-review findings |
| `precommit_check.py` | The `check` gate: secrets fail, FIXME warns (fails with `--strict`) |

None of these need an API key or network access.
