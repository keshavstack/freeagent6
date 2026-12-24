# Legitimate ways to get Claude free (checked Dec 2026)

No exploits, no promo abuse, no fake accounts. These are Anthropic's own
programs, per reporting checked against Anthropic's pages in Nov–Dec 2026.
Programs change — verify on Anthropic's site before planning around them.

| Route | What you get | Who qualifies | Status (Dec 2026) |
|---|---|---|---|
| **Claude Free plan** | $0 web/desktop/mobile, Sonnet + Haiku, search, files, memory, Artifacts; limits reset every 5h + weekly | Anyone 18+ | Open |
| **Claude for Open Source** | **6 months of Claude Ultra free** | Maintainers/contributors meeting a published threshold (e.g. 500+ dependent repos or 200k+ monthly downloads) | Open |
| Guest pass | 7 days of Pro incl. Claude Code | New to paid plans, invited by an eligible subscriber | Open |
| Claude for Education | Pro-level access via your university | Students/staff at universities with an agreement | Depends on school |
| Claude Campus / Builder Clubs | $3,600 stipend for leads; members may share API credits | Students 18+ | 2026-27 applications closed |
| Team plan for scientists | Free Standard seats, 12 months | Grad students/postdocs added by an eligible PI | Limited |
| AI for Science | Up to $20,000 API credits for 6 months | Academic/nonprofit researchers | Reviewed monthly |
| Claude for Teachers | Free premium access incl. Claude Code | Verified US K-12 educators | Open |
| Startup credits | API credits via VC partner network (up to $100K reported); AWS Activate credits usable on Claude via Bedrock | Founders/startups | Cohort full; AWS Activate open |

There is **no student discount** on Pro and **no free API tier** (smallest
credit purchase reported as $5).

Sources:
- https://startupcredits.fyi/blog/is-claude-free/ (checked 5 Dec 2026)
- https://startupcredits.fyi/blog/claude-student-discount/ (checked 15 Dec 2026)
- https://plimbo.com/blog/claude-credits (checked Nov 2026)
- https://scalr.sg/blog/claude-free-for-students/ (checked 28 Nov 2026)

## The 6-month roadmap this repo is built for

"Claude for Open Source" is the one program that literally grants **6 months
free** — to maintainers of projects people actually depend on. FreeAgent6 is
designed to be that project:

1. Publish it, keep CI green, answer issues, ship small releases.
2. Grow real usage: good README, demo, docs, provider presets people want.
3. Track the published thresholds (dependent repos / monthly downloads).
4. Apply when you qualify — legitimately, with a project that earned it.

Until then, FreeAgent6 itself gives you $0 AI coding every day via local
models + free tiers, so you're never blocked waiting on a grant.

## Growth milestones toward qualifying

Important framing: **stars are not the threshold.** The published-example
thresholds for Claude for Open Source are about real dependence — e.g.
**500+ dependent repositories or 200k+ monthly downloads** (see the table
above; thresholds are Anthropic's to set and change, so always verify the
current criteria on Anthropic's site before applying). Milestones like
100 / 1k / 10k stars are community-health signals only; they do not qualify
anyone by themselves.

The honest path is genuine quality and real adoption, in roughly this order:

1. **PyPI release** — `pip install freeagent6` works; releases are tagged,
   CI-built, and changelogged (trusted publishing, no stored tokens).
2. **Docs + demo polish** — install guide, provider table with dated
   sources, FAQ, and an offline demo that works in under a minute.
3. **Awesome-list submissions** — propose FreeAgent6 to relevant curated
   lists (AI coding tools, free-tier resources) through their normal PR
   process, only where it genuinely fits their criteria.
4. **1k monthly downloads** — first real-adoption signal; track it from
   PyPI stats, publish the number honestly in project updates.
5. **Dependent repositories** — other projects actually depending on or
   embedding FreeAgent6; track via GitHub's dependency graph. This, with
   downloads, is what the published thresholds measure.
6. **Sustained maintenance** — issues answered, provider limits re-verified
   with dated sources, small tested releases, daily improvements logged.
7. **Apply** — when the published criteria are genuinely met, apply to
   Claude for Open Source with the real numbers. If not yet, keep building;
   the $0 router means there is no deadline pressure.

Rules that never bend: **no fake stars, downloads, dependents, reviews, or
spam** — not bought, not farmed, not reciprocal-ring. Apart from being
against the spirit (and likely the letter) of the program, inflated numbers
would not survive Anthropic's review and would destroy the trust the
project runs on. If FreeAgent6 earns the grant, it earns it the way the
program intends: by being genuinely useful to people who depend on it.
