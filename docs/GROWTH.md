# Growth plan — legitimate only

FreeAgent6 has a long-term goal: one day qualify for Anthropic's
**"Claude for Open Source"** program, which grants **6 months of Claude Ultra
free** to maintainers of projects meeting published thresholds — for example
**500+ dependent repositories** or **200k+ monthly downloads** (verify the
current criteria on Anthropic's site before relying on any number; programs
change). Those thresholds measure *real dependence by real people*. This
document is the plan to earn that, and the lines that will never be crossed
to fake it.

> **The rule:** every star, download, dependent repo, and contributor must be
> a real person who chose this project because it helped them. No fake
> engagement of any kind — see [What NOT to do](#what-not-to-do). If a tactic
> would embarrass us if described in public, it is not a tactic we use.

---

## Positioning

**One-liner:** *AI coding for $0 — local models and legitimate free tiers,
with a hard budget guard that defaults to zero.*

**Who it is for**

- Developers who cannot or will not pay for AI coding tools: students,
  hobbyists, developers in regions where card payments are hard, and anyone
  whose employer has not approved a subscription.
- Local-first / privacy-conscious developers who want Ollama as the default
  route, not an afterthought.
- Minimalists who want a coding agent they can audit in an afternoon:
  Python standard library, zero runtime dependencies.
- People burned by a surprise API bill who want a *hard* $0 default, not a
  dashboard they have to watch.

**Who it is not for (say so honestly)**

- Anyone who needs frontier-model quality on every turn — free and local
  models are smaller, and we say that plainly.
- Teams needing a hosted gateway, SSO, or support contracts.
- Anyone looking for free Claude. That is not what this is, and pretending
  otherwise would destroy trust (and violate Anthropic's terms).

**Differentiators (the only claims we make)**

1. **$0 guarantee by design** — budget guard defaults to $0; paid providers
   are never called unless the user raises the cap.
2. **Free-tier router** — Ollama → Gemini free → Groq free → OpenRouter
   `:free`, with automatic fallback and daily quota tracking.
3. **Zero dependencies** — Python 3.10+ stdlib only; installs anywhere.
4. **Safety built in** — confirmation-gated writes with diff preview,
   project-root sandbox, secret scanner + pre-commit hook.

**Honest framing vs. the giants.** OpenCode (~235k stars, Dec 2026), Cline,
Aider, Continue, OpenHands, and goose are more mature, more feature-rich,
and backed by much larger communities. We never claim overall superiority.
The pitch is: *"If $0-by-default and zero dependencies matter more to you
than the largest feature set, this is built for you — and the same free keys
work in the bigger tools if you outgrow it."* Recommending competitors when
they fit better is good for users and, long-term, for credibility.

**Message discipline**

- Always: "$0 via local Ollama + legitimate free tiers."
- Never: "free Claude", "Claude for free", "unlimited Claude", or anything
  implying Anthropic affiliation or endorsement. "Claude" is Anthropic's
  trademark; the disclaimer stays in the README.
- Always date free-tier numbers ("verified Dec 2026") and link sources.
- Always label mock/demo output as mock/offline.

---

## Launch checklist

### Before any public post

- [ ] Replace every `keshavsurname98-web` placeholder in the README with the real GitHub
      owner; click every badge and link to confirm it resolves.
- [ ] README renders correctly on GitHub (banner, badges, tables, Mermaid,
      architecture SVG) in both light and dark mode.
- [ ] Quickstart tested from a clean environment: fresh clone → install →
      `doctor` → `demo` → one real `ask` against Ollama.
- [ ] CI green on the default branch; secret scan passing.
- [ ] `LICENSE`, `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md` present and
      current; version tagged (e.g. `v0.2.0`) with release notes.
- [ ] Issue templates (bug / feature / free-tier-limit-update) and a
      "good first issue" label with a few genuinely scoped starter issues.
- [ ] A real demo recording or transcript (labelled with the model/provider
      used; mock output labelled as mock). No staged "results" that a user
      cannot reproduce.
- [ ] PyPI: confirm the `freeagent6` name, publish via trusted publishing
      from CI, verify `pipx install freeagent6` from a clean machine, and
      confirm the PyPI page renders the README.
- [ ] `install.sh` reviewed line-by-line; README tells users to read it
      before running it.

### GitHub repository setup

- **Description (suggested):**
  `AI coding agent for $0 — local Ollama + legitimate free tiers, free-first router, hard $0-default budget guard. Python stdlib, zero dependencies.`
- **Topics (suggested, ≤20):** `ai`, `coding-agent`, `cli`, `ollama`,
  `llm`, `local-llm`, `developer-tools`, `python`, `open-source`,
  `free-tier`, `ai-agent`, `terminal`, `budget`, `zero-dependencies`.
- Website field: docs or PyPI page once they exist — never a placeholder.
- Social preview image: use `assets/banner.svg` exported to PNG at
  1280×640.
- Pin the repo on the maintainer profile; enable Discussions only if someone
  will actually answer there (an empty forum is worse than none).
- Enable private vulnerability reporting (Security tab) to match
  `SECURITY.md`.

### Launch channels — rules first, post second

General principles for every channel: disclose that you are the maintainer,
lead with the problem and honest limits, link the repo once, stay to answer
questions, and never ask for upvotes/stars. One thoughtful post per channel;
no copy-paste blasts.

**Show HN (Hacker News)**

- Title format: `Show HN: FreeAgent6 – AI coding agent that defaults to $0`
  (no hype words, no "revolutionary").
- Link the GitHub repo (or a page where people can try it immediately).
- First comment from the maintainer: what it does, how the $0 routing works,
  what it does *not* do (not free Claude, smaller models), and what feedback
  you want.
- Follow HN guidelines: no vote solicitation anywhere (including "support us
  on HN" posts elsewhere), no voting rings, be present in the thread, answer
  criticism technically and without defensiveness.
- Post when you can monitor the thread for several hours. A Show HN you
  abandon does more harm than waiting a week.

**Reddit (e.g. r/LocalLLaMA, r/Python, and similar)**

- Read each subreddit's self-promotion rules *before* posting; several
  require a participation history, a flair, a specific post format, or
  mod approval. If the rules say no, the answer is no.
- Earn standing first: answer questions and share useful findings unrelated
  to the project. A drive-by promo post from a new account will be removed
  and remembered.
- Frame posts as a useful write-up ("how I route between Ollama and free
  tiers with a $0 budget guard, with numbers") with the repo linked as the
  implementation — not as an ad.
- Disclose affiliation in the post. Never use alt accounts, never ask
  friends to upvote or comment, never cross-post the same text everywhere
  on the same day.

**dev.to / Hashnode / personal blog**

- Publish genuinely useful tutorials (see content ideas below), not launch
  announcements dressed as articles. Cross-post with canonical URLs set to
  the original.
- Include real commands, real output (labelled by provider/model), and the
  failure cases. Tutorials that save people money get bookmarked and shared
  for months; launch posts decay in a day.

**Product Hunt**

- Only launch when the product is genuinely usable by a stranger in under
  five minutes and the maintainer can respond all day.
- Maker comment: honest story, $0 mechanism, limits, roadmap.
- Never beg for upvotes, offer incentives for votes, or coordinate voting —
  it violates Product Hunt rules and gets launches buried or removed.
  Notify existing real users once, factually, if at all.

**Other legitimate surfaces**

- GitHub Trending is an outcome, not a tactic — it follows real interest.
- Conference/meetup lightning talks and local Python/LLM meetups: demo the
  $0 workflow live; small rooms convert better than big feeds.
- Answer relevant questions (Stack Overflow, GitHub Discussions in adjacent
  projects) helpfully, mentioning FreeAgent6 only when it truly fits and
  always disclosing affiliation. Check each community's self-promo policy.

---

## Awesome-list and directory targets

Being listed where developers already look is durable, compounding
discovery. Candidate categories (verify each list still exists, is
maintained, and what its current criteria are before submitting):

- Awesome LLM apps / agents lists (e.g. "awesome-llm-apps",
  "awesome-ai-agents" style lists).
- Awesome Ollama / local-LLM lists.
- Awesome Python CLI / developer-tools lists.
- Free-tier / free-API resource lists (our verified-limits research is a
  genuine contribution there).
- Terminal-agent / AI-coding-tool comparison lists and directories.

**PR etiquette — non-negotiable**

1. Read the list's contributing guide and inclusion criteria in full. If the
   project does not meet them yet (minimum stars, age, documentation,
   licence, activity), wait until it does. Do not argue criteria.
2. One list per PR; match the existing format, ordering, and description
   style exactly. Keep the description factual and in the list's voice —
   no marketing superlatives, no "$0 forever!!!" claims.
3. Disclose in the PR that you are the maintainer.
4. Do not submit to dozens of lists in one day; stagger submissions and
   respond to maintainer feedback promptly and graciously.
5. If a PR is declined, thank the maintainer and move on. Never re-submit
   unchanged, never lobby in other channels.
6. Keep entries accurate afterwards: if a listed claim stops being true,
   open a PR to fix or remove it.

---

## Content ideas

Content is the growth engine that does not depend on launch-day luck. Every
piece must teach something real, with reproducible commands.

**Tutorials & guides**

1. "A $0 AI coding setup: Ollama + free tiers + a budget guard" — the full
   walkthrough, with the doctor output at each step.
2. "Never get a surprise LLM bill again" — budget guards, quota tracking,
   and usage logs, using FreeAgent6 as the example implementation.
3. "Which free tier should you use in <month>?" — updated, sourced,
   dated comparison (the RESEARCH.md discipline, published).
4. "Running a coding agent fully offline" — model choice by RAM, honest
   quality notes, `--profile offline`.
5. "Diff preview and dry-run: letting an agent edit without fear."
6. "Sessions that survive your terminal" — persistent agent context.
7. "Secret-scanning your repo before your keys leak" — scanner + hook setup.
8. "Scripting your coding agent with `--json`" — CI recipes.
9. Provider deep-dives as presets change: what changed, what we updated,
   what users should do.
10. "What we learned building an agent with zero dependencies" — stdlib
    patterns, trade-offs, what we would not do again.

**Benchmarks — honest or not at all**

- Publish the task suite, prompts, models, provider, hardware, date, and
  raw transcripts. Report failures and timeouts, not just wins.
- Compare like-for-like: same model through FreeAgent6 vs. the same model
  through another tool, where the claim is about routing/UX — never imply a
  small free model beats a frontier model.
- Report cost honestly ($0 routes vs. paid routes) and latency honestly
  (local hardware varies; say what machine).
- Re-run and re-date benchmarks when models or presets change; archive old
  results instead of silently overwriting them.
- No cherry-picked tasks, no undisclosed retries, no "benchmark" that is
  really an advertisement. If a competitor wins a category, publish that.

**Release content**

- Every release gets notes a user can act on: what changed, why, upgrade
  notes, and one concrete example. Weekly cadence (see
  [DAILY_UPDATES.md](DAILY_UPDATES.md)) beats rare mega-releases.
- Short demo clips/GIFs of *real* runs, labelled with provider and model.

---

## Metrics dashboard

Track weekly (same day each week), in a simple table kept with the project
notes. The point is trend and honesty, not vanity.

| Metric | Where from | Why it matters |
|---|---|---|
| GitHub stars | Repo | Discovery signal; weak proxy for real use |
| Forks | Repo | People building on it, not just bookmarking |
| Unique cloners / views | GitHub traffic (14-day window — record weekly or lose it) | Actual evaluation interest |
| PyPI downloads (monthly) | PyPI stats (e.g. pypistats) | **Threshold metric** (200k+/month example) |
| Dependent repositories | GitHub dependency graph | **Threshold metric** (500+ example) |
| Contributors (total / active 90d) | Repo insights | Community health |
| Issues opened / closed, median first-response time | Repo | Support quality; aim < 48h first response |
| PRs merged from non-maintainers | Repo | External investment |
| Releases shipped | Repo | Momentum and maintenance signal |
| Docs/README referral sources | GitHub traffic referrers | Which content actually works |

Notes on integrity:

- PyPI download counts include mirrors and CI; report them as PyPI reports
  them, note the caveat, and never inflate them (no download scripts, no
  CI loops pulling the package, no dependency stuffing into other projects).
- Dependent repos must be genuine projects that chose the dependency.
  Creating shell repos that depend on FreeAgent6 to pad the count is fraud
  against the program's intent and is prohibited here.
- Stars from real users who found the project useful: welcome. Stars from
  exchanges, bots, purchased services, or "star for star" schemes:
  prohibited, and they would be visible to any reviewer anyway.

### Distance to the Claude for Open Source thresholds

| Threshold (example, verify current terms) | Target | Current | Gap |
|---|---|---|---|
| Dependent repositories | 500+ | _record weekly_ | _compute_ |
| Monthly downloads | 200k+ | _record weekly_ | _compute_ |

Be realistic in public and in private: from a standing start, these are
multi-quarter (or longer) goals that require the tool to become genuinely
depended upon — e.g. other tools embedding the router, tutorials standardising
on it, distributions packaging it. The daily/weekly discipline in
[DAILY_UPDATES.md](DAILY_UPDATES.md) is how the gap closes: ship real
improvements, answer users fast, publish useful content, repeat.

Intermediate milestones worth celebrating (and reporting honestly):
first external contributor → 100 stars → 1,000 monthly downloads →
first dependent repo that is not ours → 10 dependent repos → first
awesome-list inclusion → first conference/meetup talk → 10k monthly
downloads → 100 dependent repos → threshold range.

---

## Weekly cadence

- **Daily:** the loop in [DAILY_UPDATES.md](DAILY_UPDATES.md) — one real
  improvement, metrics/issues check, report.
- **Weekly (fixed day):** record the metrics table; triage all issues/PRs;
  ship the weekly release if the week's changes warrant it; publish or
  progress one piece of content; review free-tier presets for changes.
- **Monthly:** re-verify every free-tier number against provider pages and
  update RESEARCH.md with dates; review positioning against competitor
  releases; prune stale docs; check awesome-list entries for accuracy.
- **Quarterly:** honest public progress post — metrics, what shipped, what
  failed, what's next, distance to thresholds. Transparency is itself a
  growth asset for a project whose pitch is honesty.

## What NOT to do

These are prohibited, permanently, regardless of how slow growth feels:

- ❌ Fake stars, forks, downloads, dependents, contributors, or accounts —
  bought, botted, exchanged ("star4star"), or self-created.
- ❌ Download inflation: scripts, CI loops, mirror gaming, or adding
  FreeAgent6 as a dependency to projects that do not need it.
- ❌ Spam: mass issues/PRs/comments, unsolicited DMs/emails, posting the
  same promo across communities, or hijacking other projects' threads.
- ❌ Vote manipulation on HN, Reddit, Product Hunt, or anywhere else;
  no asking for upvotes, no coordinated voting, no alt accounts.
- ❌ Promo abuse or terms-of-service bypasses in the product itself:
  account farming, leaked/shared keys, scraping free tiers beyond their
  terms, or anything that makes "$0" mean "someone else pays".
- ❌ Misleading claims: "free Claude", implied Anthropic affiliation,
  undated free-tier numbers, staged demos, cherry-picked benchmarks.
- ❌ Astroturfing: undisclosed maintainer posts posing as users, fake
  testimonials, or reviews written by the project.
- ❌ Applying to "Claude for Open Source" (or any program) before genuinely
  meeting its criteria, or misrepresenting metrics in an application.

Why so strict? Because the entire value of the goal — and of this project's
reputation — is that it was earned. Anthropic can see dependency graphs and
download patterns; communities can smell astroturf; and a project caught
faking growth loses the trust that makes developers depend on it in the
first place. Genuine growth only.

---

## Application readiness checklist

Do not apply until every box is honestly ticked:

- [ ] Current "Claude for Open Source" criteria re-read on Anthropic's site
      (thresholds, eligibility, what counts as a dependent repo/download).
- [ ] At least one published threshold met with genuine usage, sustained
      (not a one-week spike): e.g. 500+ dependent repositories **or**
      200k+ monthly downloads, per current terms.
- [ ] Metrics evidence assembled: dependency graph, PyPI download history,
      release history, contributor list — all reproducible by a reviewer.
- [ ] Project health visible: green CI, recent releases, issues answered,
      security policy, clear licence (MIT), no unresolved critical issues.
- [ ] README and docs accurate, dated, and free of placeholder URLs.
- [ ] No growth tactic in this document's prohibited list has ever been
      used; if asked how the project grew, the honest answer is a good one.
- [ ] Application written factually: what the project does, who depends on
      it, how the grant would be used to maintain/improve it.

If the answer is "not yet", that is fine. Keep shipping. The tool already
does the thing that matters most: it lets people code with AI for $0, today,
without waiting for anyone's permission.
