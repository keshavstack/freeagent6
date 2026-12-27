# Security model

FreeAgent6 is a coding agent: it reads your project, proposes edits, and can
run shell commands. The security model is built so that the safe path is the
default path. This page describes the model; to report a vulnerability, see
[SECURITY.md](https://github.com/keshavstack/freeagent6/blob/main/SECURITY.md)
(private vulnerability reporting — never a public issue).

## Secrets

- **Environment-only keys.** API keys are read only from environment
  variables (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`,
  `ANTHROPIC_API_KEY`). They are never written to disk by FreeAgent6, never
  logged, and never included in usage records or session files.
- **Secret scanner.** `freeagent6 scan-secrets [path]` scans for common
  key/token patterns, private keys, and `.env` files. A pre-commit hook
  (`scripts/install-hooks.sh`) runs it before commits, and CI runs it on
  every push and pull request.
- **No keys in config or profiles.** Configuration profiles hold non-secret
  settings only, so sharing a profile cannot leak a key.
- If a key is ever exposed — in a commit, issue, screenshot, or log —
  **rotate it with the provider immediately**. Deleting the post is not
  enough; assume it was copied.

## Agent actions

- **Confirmation gates.** File writes and non-read-only shell commands
  require explicit user confirmation, with a diff/command preview, before
  anything happens. `--dry-run` previews edits as a diff and writes
  nothing at all.
- **Project-root sandbox.** File tools are confined to the project root;
  path escapes (`../`, absolute paths outside the root, symlink tricks) are
  refused.
- **Shell allowlist.** Read-only commands can run without friction, but
  only after validation: flags that execute, delete, or write
  (`find -exec`/`-delete`, `rg --pre`, `grep -f`, `git --output`, …) and
  any path argument resolving outside the project root (including via
  symlinks) send the command to the confirmation gate, like anything
  else not on the allowlist.
- **Context hygiene.** Project context respects `.gitignore`, so ignored
  files (build output, local state, `.env`) are not indexed into prompts.

## Money

- **Budget guard defaults to $0.** Paid providers are never called at the
  default budget. Raising `FREEAGENT6_MONTHLY_BUDGET_USD` opts in
  explicitly, and spend hard-stops at the cap.
- Free tiers are used through your own accounts under each provider's
  terms. FreeAgent6 does not farm accounts, share keys, or bypass rate
  limits — fallback respects 429s by moving to the next provider.

## Supply chain

- **Zero runtime dependencies.** Stdlib-only Python: there is no dependency
  tree to compromise, and the whole codebase is auditable in an afternoon.
- CI runs tests on Python 3.10–3.13, ruff, mypy, the secret scanner, and
  CodeQL analysis; Dependabot keeps build tooling and GitHub Actions
  current.
- Releases are built by CI from tagged source; PyPI publishing (when
  enabled) uses Trusted Publishing (OIDC) instead of a stored API token.

## Threats we do not claim to solve

- A model can still propose a bad edit or command — confirmation gates mean
  **you** are the final reviewer. Read diffs before approving.
- Free-tier providers see the prompts you send them, under their terms
  (e.g. Gemini free-tier content may be used to improve Google products).
  For sensitive code, use Ollama locally.
- The scanner catches common patterns, not every possible secret format.
  Treat it as a safety net, not a guarantee.

## Reporting

Use GitHub private vulnerability reporting (Security tab) as described in
SECURITY.md. Do not include real keys in reports.
