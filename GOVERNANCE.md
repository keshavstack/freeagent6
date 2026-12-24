# Governance

FreeAgent6 is maintained in the open. This document describes who decides
what, how decisions are made, and how contributors become maintainers — so
the project never depends on one person's memory.

## Principles (non-negotiable)

These define the project and change only by explicit, public maintainer
consensus with a changelog entry:

1. **$0 by default.** The budget guard defaults to $0; paid providers are
   never called unless the user explicitly raises the budget.
2. **Legitimate routes only.** Local models and official free tiers users
   sign up for themselves, plus clearly-paid optional routes. No promo
   abuse, account farming, leaked/shared keys, or terms-of-service bypasses.
3. **Keys from the environment only.** Never stored in config files, logs,
   usage records, or the repository.
4. **Stdlib-only Python.** Zero runtime dependencies, auditable in an
   afternoon, runnable anywhere Python 3.10+ runs.
5. **Genuine growth only.** No fake stars, downloads, reviews, or spam —
   ever, for any program or threshold. See
   [docs/CLAUDE_ACCESS.md](docs/CLAUDE_ACCESS.md).

## Roles

### Users
Anyone running FreeAgent6. Feedback via issues and Discussions shapes the
roadmap.

### Contributors
Anyone who opens an issue, answers questions, improves docs, or lands a PR.
No permission needed to start; see [CONTRIBUTING.md](CONTRIBUTING.md).

### Maintainers
Contributors with merge rights and release responsibility. Maintainers:

- Triage issues/PRs, review code, and keep CI green.
- Cut releases (tag → GitHub release; PyPI when trusted publishing is on).
- Enforce the Code of Conduct and handle security reports privately.
- Keep provider/free-tier docs dated and sourced.

### Lead maintainer
While the project is small, one lead maintainer has final say on roadmap and
releases, exercised in public (issues, PRs, changelog) rather than privately.
As the maintainer group grows, decisions move to maintainer consensus as
below, and this section is updated to match reality.

## Decision process

- **Small changes** (bug fixes, docs, tests, provider-limit updates with a
  dated source): one maintainer approval, CI green, merge.
- **Features and behaviour changes:** open an issue first for anything
  non-trivial; discuss, then PR. One maintainer approval minimum; the PR
  author does not merge their own PR without a review unless they are the
  sole active maintainer, in which case CI + changelog + a cooling-off note
  in the PR substitute.
- **Principle-level changes** (anything touching the five principles above,
  licence, or security model): public issue, explicit maintainer consensus,
  changelog entry explaining the change.
- **Disagreements:** discuss in the issue/PR on technical merits; if stuck,
  the lead maintainer decides and records the reasoning in the thread.
  Decisions can be revisited with new evidence.

## Roadmap process

The public roadmap lives in [docs/roadmap.md](docs/roadmap.md). Items move
from "planned" to a release only when implemented, tested, and documented —
the roadmap never claims shipped features that are not in a release.
Priorities, in order: correctness/security, $0 reliability (providers,
fallback, quotas), agent quality, then new surfaces (editor/MCP
integrations).

## Becoming a maintainer

There is no application form. The path is sustained, visible contribution:

1. Land several quality PRs (code, docs, or triage help) over time.
2. Review others' PRs constructively; help answer issues/Discussions.
3. Show judgment on the principles above — especially security and
   legitimate-provider rules.
4. An existing maintainer nominates you in a public issue; with no
   maintainer objection after a reasonable window, you are added with merge
   rights, starting with the areas you know best.

Maintainers who become inactive can step back to contributor status without
ceremony and return the same way. Access is reviewed when roles change.

## Releases and daily improvements

The project improves in small, tested increments — including a daily
improvement loop that lands one real, tested change at a time (see
CONTRIBUTING.md). Releases are tagged `vX.Y.Z`, built by CI, and published
with changelog notes. Versioning is semantic in spirit: breaking CLI/config
changes bump the minor version while the project is pre-1.0 and are called
out in the changelog.

## Conduct and security

Conduct: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Security reports:
[SECURITY.md](SECURITY.md) (private vulnerability reporting). Support
expectations: [SUPPORT.md](SUPPORT.md).
