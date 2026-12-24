# Changelog

All notable changes to FreeAgent6 are documented here. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
aims to follow [Semantic Versioning](https://semver.org/) (pre-1.0:
breaking CLI/config changes bump the minor version and are called out here).

## [Unreleased]

## [0.2.0] — 2026-12-24

Professionalisation release: a fuller CLI, scriptable output, sessions and
profiles, and complete community/release automation. The $0 promise is
unchanged — budget guard still defaults to $0, keys still come from
environment variables only, still stdlib-only.

### Added

- New commands: `models` (configured providers/models), `config`
  (inspect/validate configuration and profiles), `sessions` (list/manage
  saved sessions), and `completions` (shell completion generation).
- `--json` machine-readable output on supported commands, for scripting
  and CI.
- `--session <name>` to save and resume named conversations across
  `ask`/`chat` runs.
- `--dry-run` diff preview: see planned edits without writing anything.
- `--profile <name>` configuration profiles for non-secret settings
  (keys remain environment-only in every profile).
- Documentation site (MkDocs Material): install, providers, configuration,
  security model, architecture (with diagram), FAQ, and roadmap pages,
  alongside the existing research and Claude-access guides.
- Community files: Code of Conduct (Contributor Covenant 2.1), SUPPORT.md,
  GOVERNANCE.md, issue forms (bug / feature / provider request), and a PR
  template with a tests/changelog/secret-scan checklist.
- GitHub automation: CI across Python 3.10–3.13 with ruff, mypy, coverage
  artifact upload, and the secret scanner; tag-driven release workflow
  building sdist + wheel and creating GitHub releases with changelog
  notes; PyPI trusted publishing wired but gated behind
  `PUBLISH_TO_PYPI` until the project is registered on PyPI; CodeQL
  analysis; path-based PR labeler; gentle stale bot (pinned/security
  exempt); Dependabot for pip and GitHub Actions.
- Claude for Open Source growth milestones in docs/CLAUDE_ACCESS.md:
  PyPI release, awesome lists, 1k monthly downloads, dependent repos,
  then apply — with stars explicitly noted as not the threshold and fake
  engagement ruled out.

### Changed

- CONTRIBUTING.md expanded: dev setup, ruff/mypy/test/coverage workflow,
  PR process, and the daily improvement loop.
- SECURITY.md expanded: supported versions and private vulnerability
  reporting process.

## [0.1.0] — 2026-12-24

- Initial release: agent CLI (ask/chat), free-first provider router with
  fallback, daily quota tracker, hard $0-default budget guard, usage log.
- Providers: Ollama (local), Gemini/Groq/OpenRouter free-tier presets,
  optional budget-capped Anthropic. GitHub Models excluded (retired 2026).
- Confirmation-gated file/shell tools, project-root sandbox, .gitignore-aware
  context, git-diff awareness, streaming OpenAI-compatible transport.
- Secret scanner + pre-commit hook + CI; doctor/setup/usage/demo commands.
- Docs: researched comparison (docs/RESEARCH.md) and legitimate free Claude
  access guide incl. Claude for Open Source 6-month program.

[Unreleased]: https://github.com/keshavsurname98-web/freeagent6/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/keshavsurname98-web/freeagent6/releases/tag/v0.2.0
[0.1.0]: https://github.com/keshavsurname98-web/freeagent6/releases/tag/v0.1.0
