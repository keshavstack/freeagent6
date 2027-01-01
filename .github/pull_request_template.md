<!-- Thanks for contributing to FreeAgent6! Keep PRs small and focused. -->

## Summary

<!-- What does this change, and why? Link the issue it addresses, if any. -->

## Type of change

- [ ] Bug fix
- [ ] New feature
- [ ] Provider preset / free-tier update (source + check date included)
- [ ] Documentation
- [ ] CI / tooling
- [ ] Refactor (no behaviour change)

## Checklist

- [ ] Tests pass: `python -m unittest discover -s tests -v`
- [ ] New/changed behaviour has tests (or the PR explains why not)
- [ ] Lint clean: `ruff check .`
- [ ] Type check clean: `mypy freeagent6`
- [ ] Secret scan clean: `python -m freeagent6 scan-secrets .`
- [ ] No API keys, tokens, `.env` files, or personal data in the diff
- [ ] Keys still come from environment variables only
- [ ] Budget guard still defaults to $0; paid routes stay opt-in
- [ ] Stdlib only — no new runtime dependencies (or discussed in an issue first)
- [ ] `CHANGELOG.md` updated under Unreleased
- [ ] Docs updated if commands, flags, providers, or limits changed
- [ ] Free-tier claims cite a source and the date checked

## Notes for reviewers

<!-- Anything tricky, trade-offs, or follow-ups. Screenshots/output for CLI changes welcome (redact keys). -->
