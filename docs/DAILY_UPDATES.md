# Daily updates — the improvement loop

FreeAgent6 grows the legitimate way or not at all (see
[GROWTH.md](GROWTH.md)). The engine of that growth is boring and reliable:
**every day, ship one real improvement, verify it, record it, and report it.**
This document is the specification for that daily loop, whether a human or
an automated assistant runs it. Scheduling itself (cron, reminders, CI) is
set up separately by the maintainer; this file defines *what* each run does.

> **Quality bar:** no empty commits, no trivial churn (whitespace-only
> edits, version bumps with nothing in them, README badge shuffling) dressed
> up as progress, and no fake activity of any kind. If a day's change would
> not matter to a user, a contributor, or the project's correctness, it does
> not ship — pick a real item from the backlog instead.

---

## The daily loop

Run once per day, in order. Timebox the whole loop; a small finished
improvement beats a large half-finished one.

### 1. Check metrics and issues (10 minutes)

- Record today's numbers next to yesterday's: GitHub stars, forks,
  dependent repositories, PyPI downloads (monthly figure), open issues,
  open PRs. Note the deltas; they go in the daily report.
- Triage new issues and PRs: label, reproduce bugs where feasible, and give
  every new issue a first response within 48 hours — even if the response is
  "reproduced, queued" or a clarifying question.
- Check CI status on the default branch. A red default branch outranks
  everything else in this loop until it is green again.
- Scan for provider changes that affect presets: free-tier limit changes,
  model retirements, new `:free` models. A dead preset is a bug.

### 2. Ship ONE real improvement

Pick exactly one, in this priority order:

1. **A user-reported bug fix** (highest value; unblocks a real person).
2. **A provider/free-tier update** — preset changes verified against the
   provider's own pages, with sources and dates updated in
   `docs/RESEARCH.md`.
3. **A backlog feature** (see the prioritised list below), scoped to land
   complete in one day. If it cannot land complete, split it and land the
   first complete slice.
4. **Tests** that cover a real gap: an untested error path, a regression
   test for a fixed bug, sandbox/secret-scanner edge cases.
5. **Documentation** that removes real confusion: a missing example, an
   undocumented flag, a stale claim corrected with a date.

Rules for the change itself:

- Standard library only; no new runtime dependencies.
- The $0 default, budget guard, confirmation gates, and secret-handling
  rules are invariants — no improvement may weaken them.
- No promo abuse, account farming, leaked keys, or terms-of-service
  bypasses, in code or docs, ever.
- Small, reviewable diff. One improvement, one logical change.

### 3. Verify before calling it done

- Run the full test suite (no network, no keys required):
  `python -m unittest discover -s tests -v`
- Run the secret scan on the whole tree:
  `python -m freeagent6 scan-secrets .`
- Exercise the changed behaviour manually at least once (the `demo` command
  and `--dry-run` exist for exactly this), and confirm error messages still
  carry their fix hints.
- If docs changed, re-read the rendered result; if free-tier numbers
  changed, confirm each one against a dated source.

### 4. Record it

- Add a changelog entry under an **Unreleased** heading in `CHANGELOG.md`,
  written for users ("Sessions can now be exported…"), not for the author
  ("refactored session module").
- **Version bump only when warranted:** a user-facing feature or fix that
  users should receive is a patch/minor bump at release time (see weekly
  release); docs-only and test-only days do not bump the version. Never bump
  a version just to look active.
- Commit with a message that says what changed and why. No "daily update"
  commit messages, no empty commits to keep a streak alive — the streak is
  the work, not the graph.

### 5. Report to the user

Send the daily report (template below): what shipped, metrics with deltas,
issues status, and tomorrow's candidate improvement. Keep it short and
factual. Bad news (a provider cut its free tier, CI broke, growth is flat)
is reported with the same prominence as good news.

### If the day is blocked

If the chosen improvement is blocked (waiting on a provider, a reviewer, or
information only the maintainer has), do not manufacture a trivial commit.
Pick the next real backlog item that is unblocked, ship that, and note the
blocker in the report. If genuinely nothing real can ship, report exactly
why — an honest "blocked on X" is worth more than a cosmetic commit.

---

## Weekly release

Once a week, on a fixed day, if the week's changes warrant it:

- [ ] Roll the changelog's Unreleased section into a dated version section.
- [ ] Bump the version (semver: features → minor, fixes → patch) in the one
      place it is defined; tag the release.
- [ ] Full test suite + secret scan green; CI green on the tag.
- [ ] Build and publish to PyPI via trusted publishing; verify
      `pipx install freeagent6` (and an upgrade) from a clean environment.
- [ ] GitHub release notes: highlights, upgrade notes, one concrete example,
      thanks to contributors by name/handle as they appear in the repo.
- [ ] Record the weekly metrics row (see the dashboard in
      [GROWTH.md](GROWTH.md#metrics-dashboard)) — GitHub traffic data only
      keeps 14 days, so this is the moment to capture it.
- [ ] Re-verify free-tier presets against provider pages; date the check in
      `docs/RESEARCH.md` even if nothing changed.
- [ ] One piece of content published or progressed (tutorial, benchmark
      update, release write-up) — see content ideas in GROWTH.md.

A week with no user-facing change gets no release. Releases are for users,
not for the activity graph.

---

## Daily report template

Copy, fill in, keep it tight:

```markdown
## FreeAgent6 daily update — YYYY-MM-DD

**Shipped:** <one line: the improvement, in user terms>
**Type:** bug fix | feature | provider update | tests | docs
**Verified:** tests ✅ (<n> cases) · secret scan ✅ · manual check: <what>
**Changelog:** entry added under Unreleased <· version bump: x.y.z, if any>

### Metrics
| Metric | Today | Δ vs yesterday |
|---|---|---|
| Stars | | |
| Forks | | |
| Dependent repos | | |
| PyPI downloads (monthly) | | |
| Open issues / PRs | | |

**Issues:** <new / answered / closed; anything waiting on the maintainer>
**Blockers:** <none, or the specific blocker>
**Tomorrow:** <next candidate improvement from the backlog>
**Growth metrics:** <stars · monthly downloads · contributors ·
dependent projects — genuine usage only, per docs/GROWTH.md>
```

---

## Backlog — 30 concrete improvements, prioritised

Work top-down unless a user bug or a dead provider preset jumps the queue.
Each item is scoped to land (or land a complete first slice) in a day.

### P0 — correctness, safety, and the $0 promise

1. **Provider preset freshness check** — a documented, dated re-verification
   pass over every free-tier number in `docs/RESEARCH.md` against provider
   pages, with stale presets removed. Repeat monthly.
2. **Quota reset handling** — make daily quota resets explicit about
   timezone (provider-local vs UTC) and cover the boundary with tests.
   *(Done in v0.5.3: `usage`/`doctor` report the local-midnight reset
   in local time and UTC with per-provider remaining counts; boundary
   tests cover IST, UTC, year-end, exact midnight, and DST.)*
3. **Retry/backoff policy** — bounded exponential backoff with jitter on
   transient 5xx responses, distinct from 429 fallback; never retry a paid
   route into unexpected spend.
4. **Sandbox escape tests** — symlink, `..`, absolute-path, and
   case-sensitivity cases for the project-root sandbox, with fixes for any
   gap found.
5. **Secret scanner hardening** — more token shapes, entropy checks with a
   false-positive allowlist, and tests using obviously-fake fixtures only.
6. **Budget guard audit tests** — prove paid routes are unreachable at $0
   under every profile/flag combination, including `--json` and resumed
   sessions.
7. **Config validation with fix hints** — invalid profile/provider/budget
   values fail fast with a message naming the exact correction.
8. **`doctor` exit codes** — documented non-zero exit when no route is
   ready, so scripts and CI can rely on it; `--json` shape stabilised and
   documented.

### P1 — user-facing capability

9. **Session export/import** — export a session to a portable file and
   import it on another machine; no keys or secrets in the export, ever.
10. **Session housekeeping** — `sessions` gains rename/delete/prune with
    confirmation, plus size and last-used display.
11. **Undo last edit** — revert the most recent agent write from the diff
    that was previewed, with its own confirmation.
12. **`--dry-run` patch output** — optionally write the previewed changes as
    a unified diff file for review or `git apply`.
13. **Ollama model guidance** — `doctor` suggests a coding model sized to
    available RAM and warns when the configured model is not pulled.
14. **Usage export** — `usage --json` plus CSV export of the local usage
    log for personal cost auditing.
15. **Per-provider latency/success stats** — `usage` shows which free
    routes actually answer, informing router order.
16. **Context budget controls** — visible token estimate for project
    context, with include/exclude patterns beyond `.gitignore`.
17. **Repo map summary** — a compact, cached file/symbol outline so small
    local models get better context for fewer tokens.
18. **Prompt templates** — built-in task templates (review, test-writing,
    explain) selectable by flag, editable by the user.
19. **Non-interactive mode guardrails** — a documented `--yes` path that
    still refuses writes outside the sandbox and never raises the budget.
20. **Shell allowlist configuration** — user-configurable read-only command
    allowlist, defaulting to the current safe set.

### P2 — polish, reach, and ecosystem

21. **Man page + `--help` examples** — every command's help gains one real
    example; completions regenerated and tested for bash/zsh/fish.
22. **`NO_COLOR` / accessibility pass** — honour `NO_COLOR`, avoid
    colour-only meaning in `doctor`/diff output.
23. **Windows path handling** — audit path, shell, and completion behaviour
    on Windows; document what is supported.
24. **Large-repo performance** — profile context indexing on a big tree;
    cache incrementally so `ask` stays fast.
25. **Honest benchmark suite** — a small, published task set with raw
    transcripts, run per release; methodology per GROWTH.md.
26. **More verified free-tier presets** — add newly appeared legitimate
    free tiers (and only those), each with dated sources.
27. **Model alias table** — stable aliases mapping to current provider
    model IDs, so a provider rename is a one-line update.
28. **Packaging polish** — signed release tags, reproducible build notes,
    and install verification for pipx/pip/uv in CI.
29. **Example gallery** — three end-to-end example projects (bug fix,
    refactor, test generation) with real, labelled transcripts.
30. **Contributor on-ramp** — scoped "good first issue" set, architecture
    tour in docs, and a provider-preset contribution checklist.

---

## What this loop never does

- No fake stars, downloads, dependents, accounts, or engagement — growth is
  genuine or it does not count (full list in
  [GROWTH.md](GROWTH.md#what-not-to-do)).
- No spam posts, vote solicitation, or undisclosed self-promotion.
- No empty/trivial commits, streak-keeping, or version bumps without
  user-facing change.
- No weakening of the $0 default, budget guard, confirmation gates, or
  secret handling in the name of convenience.
- No silent failures: if metrics drop, a provider dies, or a day is
  blocked, the report says so plainly.

Ship one real thing a day, tell the truth about the numbers, and let
compounding do the rest.
