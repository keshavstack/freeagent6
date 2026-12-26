# Contributing to FreeAgent6

Thanks for helping keep AI coding free for everyone. Contributions of code,
docs, provider research, triage, and answering questions are all valued.
Please read the [Code of Conduct](CODE_OF_CONDUCT.md) first; governance and
the path to maintainer live in [GOVERNANCE.md](GOVERNANCE.md).

## Project constraints (please design within these)

- **Python 3.10+, stdlib only.** No new runtime dependencies without a
  prior issue discussion — zero dependencies is a core feature.
- **$0 by default.** The budget guard defaults to $0; paid providers stay
  opt-in behind an explicitly raised budget.
- **Legitimate routes only.** Provider presets must be official free tiers,
  local runners, or clearly-paid routes. No promo abuse, account farming,
  leaked/shared keys, or ToS bypasses — PRs adding those will be closed.
- **Keys from environment variables only.** Never commit API keys, `.env`
  files, or personal data, in code, tests, docs, or fixtures.
- **Honest growth only.** No fake stars/downloads/reviews or spam, ever.

## Dev setup

```bash
git clone https://github.com/keshavstack/freeagent6.git
cd freeagent6
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
pip install ruff mypy coverage   # dev tools only; not runtime deps
./scripts/install-hooks.sh       # pre-commit secret scan
freeagent6 demo                  # offline smoke test, no key needed
```

No API key is needed to develop: the mock provider powers `demo` and the
test suite, and Ollama works fully locally if you want a real model.

## Checks to run before opening a PR

```bash
python -m unittest discover -s tests -v     # tests
coverage run -m unittest discover -s tests && coverage report
ruff check .                                 # lint
mypy freeagent6                              # types (config in pyproject.toml)
python -m freeagent6 scan-secrets .          # secret scan
```

CI runs the same checks on Python 3.10–3.14, plus CodeQL. A green local run
of the five commands above is the fastest path to a green PR.

## Making changes

1. **Open an issue first** for features, behaviour changes, new providers,
   or anything touching the security model/budget guard. Small fixes and
   docs can go straight to a PR.
2. **Keep PRs small and focused** — one change, with tests for new or
   changed behaviour and docs updated in the same PR.
3. **Update CHANGELOG.md** under `[Unreleased]` for any user-visible
   change.
4. **Provider/free-tier changes** must cite the official source and the
   date checked, in the PR and in `docs/providers.md` / `docs/RESEARCH.md`.
   Free tiers churn; undated claims will be sent back.
5. Fill in the PR template checklist honestly (tests, changelog, secret
   scan, no keys).
6. Respond to review feedback; maintainers aim to review in batches, so a
   clear summary and green CI help you get merged sooner.

## Daily improvement loop

FreeAgent6 improves in small, tested increments — including a daily loop
that lands one real improvement at a time: a fix, a test, a doc correction,
a re-verified provider limit. The rules that keep it honest:

- Every change is real, tested, and changelogged — no churn for its own
  sake, no cosmetic commit farming.
- Provider limits are re-checked against dated sources, not memory.
- Progress toward project milestones (PyPI release, downloads, dependent
  projects, contributors) is reported with real numbers only. See
  [docs/GROWTH.md](docs/GROWTH.md).

Contributors are welcome to join the loop: pick a small starter task from
[docs/good-first-issues.md](docs/good-first-issues.md), land it
cleanly, repeat. Sustained quality contributions are exactly how
contributors become maintainers (see GOVERNANCE.md).

## Reporting bugs and requesting features

Use the issue templates — they ask for version, OS, Python version, and
provider, which is what maintainers need to reproduce. **Never paste API
keys** into issues or PRs; if one was exposed, rotate it with the provider
immediately. Security vulnerabilities go through private reporting instead:
see [SECURITY.md](SECURITY.md). Questions belong in Discussions or
[SUPPORT.md](SUPPORT.md) routes, not bug reports.

## Licence

By contributing, you agree your contributions are licensed under the MIT
licence that covers the project (see LICENSE).
