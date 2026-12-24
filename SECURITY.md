# Security Policy

FreeAgent6 is a coding agent that can read projects, propose edits, and run
shell commands, so security reports are taken seriously and handled
privately. The full security model is documented in
[docs/security.md](docs/security.md).

## Supported versions

| Version | Supported |
|---|---|
| 0.2.x | ✅ Security fixes |
| 0.1.x | ❌ Please upgrade to 0.2.x |
| < 0.1 | ❌ |

Only the latest minor release line receives security fixes while the
project is pre-1.0. Fixes ship as patch releases with a changelog entry;
there are no silent security fixes.

## Reporting a vulnerability

**Do not open a public issue for a vulnerability.**

1. Use GitHub **private vulnerability reporting**: repository
   **Security tab → Report a vulnerability**
   (https://github.com/keshavsurname98-web/freeagent6/security/advisories/new).
   This opens a private advisory visible only to you and the maintainers.
2. Include: affected version, OS/Python version, provider in use, a
   minimal reproduction, and the impact you believe it has.
3. **Never include real API keys, tokens, or personal data** in a report.
   If a key was exposed, rotate it with the provider immediately — do not
   wait for a reply.
4. Maintainers will acknowledge, investigate, and coordinate a fix and
   disclosure timeline with you through the advisory. Please give a
   reasonable window to fix before any public disclosure.

If private reporting is unavailable for any reason, open a minimal public
issue saying only that you have a security report and asking a maintainer
to open a private advisory — with no technical details or secrets.

## Security model summary

- API keys are read **only from environment variables** and are never
  written to disk by FreeAgent6, logged, or included in usage records,
  sessions, or config profiles.
- `freeagent6 scan-secrets`, the pre-commit hook, and CI block common
  key/token patterns, private keys, and `.env` files from being committed.
- Agent writes and non-read-only shell commands require user confirmation
  (diff/command preview; `--dry-run` writes nothing). File tools are
  sandboxed to the project root and shell commands are allowlist-checked.
- The budget guard defaults to $0, so paid providers are never called
  unless the user explicitly raises it.
- Zero runtime dependencies (stdlib-only Python); CI runs tests on
  Python 3.10–3.13, ruff, mypy, the secret scanner, and CodeQL;
  Dependabot tracks build tooling and GitHub Actions. PyPI publishing,
  when enabled, uses Trusted Publishing (OIDC), not a stored token.

## Scope notes

- A model proposing a bad edit that the user then approves is a quality
  issue, not a vulnerability — but a way to **bypass** confirmation gates,
  the sandbox, the shell allowlist, the secret scanner, or the budget
  guard absolutely is. Report those.
- Free-tier providers process prompts under their own terms; that is
  documented in docs/providers.md. For sensitive code, use Ollama locally.
- The secret scanner catches common patterns, not every format. Bypasses
  with realistic key formats are in scope for reports.
