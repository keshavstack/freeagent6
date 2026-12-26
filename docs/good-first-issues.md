# Good first issues (starter ideas)

Small, real, self-contained tasks for a first contribution. These are
**draft ideas, not filed issues** — pick one, open an issue saying you
are taking it (so two people don't duplicate work), then send a small PR
with tests and a changelog entry. See
[CONTRIBUTING.md](https://github.com/keshavstack/freeagent6/blob/main/CONTRIBUTING.md).

## Docs (no code risk)

1. Add a worked example to `docs/commands.md` for a command that lacks one.
2. Re-verify one provider's free-tier limits against its official page;
   update `docs/providers.md` with the source link and date checked.
3. Fix any stale command output you spot while following the README.

## Tests

4. Add a regression test for an edge case in `todo` filters
   (`--marker`, `--owner`, `--exclude` combinations).
5. Add a test that `changelog --output` refuses to clobber without
   `--force` on a path in a missing directory.

## Small features

6. Shell completion coverage for a flag added in the latest release.
7. A `--json` field that is documented but missing, or vice versa —
   make code and docs agree.

## Rules that keep it mergeable

- Zero runtime dependencies — stdlib only.
- No keys in code, tests, issues, or PRs. Ever.
- Provider claims need an official source + date checked.
- One change per PR, tests included, changelog updated.
