# anorak

Shared Claude Code config for any project, packaged as the `anorak` plugin.
This repo is also its own marketplace (`anorak`).

For anyone using Claude Code on a Python, Rust, Go, TypeScript or Terraform
codebase (FastAPI, Django and plain repos alike). Install it, run one command,
and the project has conventions, a map of itself, formatting and permission
rules.
Nothing else is required of the repo: no tests, no CI, no particular layout.

## Summary

**The ultimate bootstrap, bang-for-your-buck Claude Code setup.** One install
and one command give any project a safe, consistent setup that cuts token usage
without cutting code quality. Claude writes simple code to the same high
standards in every repo, reads only what matters, and spends your budget on the
work instead of on noise.

- **Fewer tokens, same quality.** Test runs are cut to failures and the
  summary; installs, builds and lockfile diffs to the lines that matter.
  Skills load only when a task needs them and review agents run on Sonnet.
  Errors still reach Claude in full, and the style skills, formatter and
  conventions keep the code to standard.
- **Simple code, no over-engineering.** `ponytail`, the optional companion
  plugin anorak offers you, pushes Claude to the simplest solution that works:
  reuse what's there, standard library before new dependencies, no speculative
  abstractions. Less code to review and maintain, and fewer tokens spent
  writing it.
- **A map of the codebase.** Setup writes a `codebase-overview` skill: a
  complete file index (one line per file, saying what it's for) plus the
  architecture, data flows and external services, so Claude opens the right
  file instead of exploring. A script checks that the index matches the repo,
  and a hook asks Claude to fix it when it drifts. Commands and review rules go
  in `CLAUDE.md`; the repo's multi-step procedures go in a `project-procedures`
  skill, which loads only when one of those tasks comes up.
- **Same standards everywhere.** Industry-standard style for Python, Rust, Go
  and TypeScript (PEP 8, Google style guides, Rust API
  Guidelines, Effective Go), plus FastAPI, Django and git conventions. Change
  them here once and every project gets the update. A rule a linter can
  enforce isn't in the skill: it lives in a recommended `ruff` / clippy /
  `golangci-lint` / ESLint / TFLint config that setup offers (or whose
  missing rules it offers to add to the repo's own config), and in a
  `linted.md` the skill reads for whatever the repo's linter leaves out.
- **One-command setup.** `/anorak:claude-code-setup` writes a
  `.claude/settings.json` of permission rules, `CLAUDE.md`, the overview and the procedures skill
  once you approve them, committed for the team or kept local and git-ignored,
  and offers to install a status line in `~/.claude`. Secrets
  stay out of reach, and safe commands skip the prompt.
- **Corrections become checks.** Correct Claude once and it offers to make the
  mistake impossible: a type or API, a rule in the linter the repo already has,
  a test or a hook — proven to fail on what you just corrected, and with every
  other place the pattern already appears. Prose is for judgment calls only,
  because the next agent won't read it.
- **Auto-formatting.** Every file Claude edits goes through the project's own
  formatter (`ruff`, `rustfmt`, `gofmt`).
- **Tested.** Hook tests and skill-trigger evals check that each hook touches
  only what it should and each skill loads only for its language.

## Two modes

`anorak` comes in two modes, and you pick one per task. The second one asks far
more of the repo than the first.

| Mode | What it is | Status | What your repo needs |
|------|------------|--------|----------------------|
| **`anorak`, you drive** | You work in one session. Claude writes to the same standards everywhere, scripts catch what scripts can, and you approve every command and plan. | **Shipped** | Nothing. Any repo, any stack. |
| **`anorak-factory`, it drives** | You label an issue `agent-ready` and walk away. It implements on its own branch, opens the PR, reproduces the proof its category needs, holds anything that touches the rules an agent could bend, and merges it — slowly at first, faster as clean merges accumulate. A merge that turns the default branch red is reverted, and merging pauses until you resume it. Features are built, checked and merged the same way, with no approval asked for. | **Being built** ([#6](https://github.com/contrastiskey/anorak/issues/6)) | Tests, lint, format and type checks that pass and mean something; a readiness audit that passes in full. Public or private, it asks for no branch rules: by default it acts with your own `gh` and `git`, so it can push and merge what GitHub lets you — the setup skill says exactly what that covers. |

So don't install the first expecting the second: the factory is the mode that
needs a repo an agent can prove things in, and it says no until it has one.

Both are built and tested on a ~20 EUR Claude Pro subscription, and scale up
through configuration rather than a different design. One principle runs
through both: **if a script can check it, a script checks it; models only do
what needs judgment.** Script checks cost no tokens, so they are also what
makes a small budget go far.

## Contents

| Component | Name | Applies to |
|-----------|------|------------|
| skill | `anorak:git-conventions` | every repo: commit messages and branch names |
| skill | `anorak:create-pr` | any GitHub repo: owns the PR standard and opens the PR — a conforming title, the description filled in and a link to the issue it closes; shows the draft and pushes nothing until you approve |
| skill | `anorak:merge-pr` | any GitHub repo: merges an approved PR end to end — checks it is green and mergeable, rebases and resolves conflicts, merges with the repo's method, then the shipping steps the repo documents (version bump, tag, release, branch cleanup) instead of waiting to be told them |
| skill | `anorak:address-pr-feedback`, or `/anorak:address-pr-feedback [PR]` | any GitHub repo: collects a PR's unresolved review threads (human or bot), gives each comment one of two final verdicts — fix or reject — then pushes the fixes, replies in every thread tagging its author, and resolves the threads it answered; `anorak:merge-pr` runs it before merging |
| skill | `anorak:create-github-issue` | any GitHub repo: turns a request into a short, problem-oriented issue (Problem, Constraints, Acceptance criteria, and any approach marked as a suggestion) that leaves exploring and fixing to whoever picks it up, with the repo's labels plus `agent-ready` when an AI agent can take it; creates it only after you approve |
| skill | `anorak:spec-github-issue` | any GitHub repo: rewrites a vague existing issue into the same format, keeping every requirement and turning a prescribed solution into the problem behind it; edits it only after you approve |
| skill | `anorak:correct` | every repo: when you correct Claude, turns the correction into the strongest check that would have caught it — a type or API, a stock lint rule, a test or a hook — shown failing on the original mistake, plus every other place the pattern appears; changes nothing without your yes |
| skill | `anorak:python-code-style`, `anorak:python-tests` | Python |
| skill | `anorak:fastapi-patterns` | FastAPI projects |
| skill | `anorak:django-patterns` | Django / DRF projects |
| skill | `anorak:rust-code-style`, `anorak:rust-tests` | Rust |
| skill | `anorak:go-code-style`, `anorak:go-tests` | Go |
| skill | `anorak:typescript-code-style` | TypeScript / JavaScript |
| skill | `anorak:terraform-patterns` | Terraform: HashiCorp's recommended practices, style guide and module docs |
| skill | `/anorak-factory:setup` | any GitHub repo: sets a repo up for the factory and reports whether it may be switched on — writes the config, the two agent definitions and the agent's deny rules, adds the labels and both switches (off), then refuses until the readiness audit passes in full |
| script | `anorak-factory/scripts/factory.sh` | `start` switches it on and runs it every 10 minutes (launchd or cron), `stop` undoes that; the queue: the switch, the preflight before a token is spent, one repair attempt, one model review, the commit status, the per-issue log and one report |
| script | `anorak-factory/scripts/checks.sh` | what the runner reproduces for itself: the repo's own checks, the proof each category needs, and the tamper guard |
| script | `anorak-factory/scripts/merge.sh` | the only writer to the default branch, and the only thing that can take a merge back: the speed limit, one merge at a time, the revert when the branch turns red, and the pause only you can clear |
| script | `anorak-factory/scripts/run-agent.sh` | the only call to a model, so another harness swaps this one file |
| skill | `anorak:security-audit`, or `/anorak:security-audit <request>` | any repo: security questions, a diff/branch review, a threat model, or a full audit. Vendored unchanged from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) @ `b76cf16` (MIT) |
| skill | `/anorak:claude-code-setup` (user-invoked) | any repo: creates or re-standardizes `.claude/settings.json`, `CLAUDE.md` and the `codebase-overview` and `project-procedures` skills from the templates in `plugins/anorak/skills/claude-code-setup/templates/`, offers the detected stack's recommended lint config from `templates/lint/`, or the rules from it that an existing config lacks (the one file it writes outside `.claude/`, and only with your yes for it), then runs the readiness audit below and offers what it finds missing, including CI steps for checks the repo has but CI doesn't run |
| script | `plugins/anorak/skills/claude-code-setup/check-readiness.sh` | any repo: reports `pass`, `missing` or `unknown` for tests, coverage, lint, format, type checks, CI on pull requests (naming the configured checks the workflow doesn't run) and the codebase overview. No model calls; `--json` and an exit code (0 all pass, 1 something missing, 2 unknowns only) for scripts |
| skill | `/anorak:socratic-tutor` (user-invoked) | Structured Socratic tutoring when the user explicitly asks to be taught, quizzed, or drilled to mastery on a topic: diagnostic placement, a skill map with levels 0-5, spaced review, and a final assessment. Trigger phrases: 'teach me', 'tutor me', 'quiz me', 'drill me', 'help me master'. Not for one-off 'explain X' or 'what is X' questions. Vendored unchanged from [janestreet/agent_skills](https://github.com/janestreet/agent_skills) @ `7c6715c` (MIT) |
| hook | `plugins/anorak/hooks/filter-test-output.sh` | trims `pytest`, `python manage.py test` and `cargo test` / `cargo nextest run` output to failures and the summary, keeping the run's exit status |
| hook | `plugins/anorak/hooks/guard-pipe-status.sh` | refuses a command that pipes into `tail` and then branches on the exit status (`check \| tail -1 && git commit`), which is `tail`'s, until it sets `pipefail` |
| hook | `plugins/anorak/hooks/format-on-edit.sh` | formats each file Claude edits — and, after a shell command, every changed or new file in the repo, since a shell edit names no file — with the project's configured formatter: `ruff format` (`[tool.ruff]` / `ruff.toml`), `rustfmt` (Cargo projects), `gofmt` (Go modules, except `testdata/` and `vendor/`) |
| hook | `plugins/anorak/hooks/trim-output.sh` | shrinks what Claude sees from *successful* noisy commands: installs (`pip`, `uv`, `poetry`, `npm`, `pnpm`, `yarn`) and `docker build` keep their first/last lines plus warnings and summaries; `cargo build/check/clippy/doc` drop crate progress lines; git diffs/logs replace each lockfile's diff with one line |
| hook | `plugins/anorak/hooks/review-agents-on-sonnet.sh` | runs `/simplify`'s review agents (reuse, simplification, efficiency, altitude) on Sonnet instead of the session's model; other agents, and calls that already pick a model, are untouched |
| hook | `plugins/anorak/hooks/check-overview-index.sh` | `Stop`: in a project set up by `/anorak:claude-code-setup`, runs `.claude/skills/codebase-overview/check-index.sh`; when files are missing from the File Index or listed but gone, Claude fixes the index (once per session for the same report) |
| hook | `plugins/anorak/hooks/offer-ponytail.sh` | `SessionStart`: when the optional [`ponytail`](#optional-companion-ponytail) plugin isn't installed, shows you the one command that installs it. The message is yours only, never Claude's context, and nothing else changes |

The trim hook runs after the command (`PostToolUse`), so commands run
unchanged under the normal permission rules. Failed commands aren't trimmed,
so errors always reach Claude in full. It only trims a single command
(optionally after `cd <dir> &&`), never a chain like `uv sync && pytest`, and
it leaves a lockfile diff alone when the command names the lockfile.

The format hook never reformats a project that isn't already set up for that
formatter, and it skips silently when the formatter isn't installed (it checks
`.venv/bin` first, then `PATH`).

The test hook auto-approves the commands it rewrites, so it fails closed. It
only touches a *plain* test command, optionally prefixed with
`source .venv/bin/activate &&` / `uv run` / `poetry run`, whose every argument
is on its allowlist: known side-effect-free flags (e.g. `-q`, `-x`, `-k EXPR`,
`--lf`, `-p <crate>`) and test paths inside the project. Anything else
(chained, substituted, redirected, an unknown flag such as `--basetemp` or
`--config`, an absolute or `..` path) passes through unchanged
to the normal permission flow. Your deny and ask rules still apply to the
commands it approves.

The security-audit skill loads on its own for security questions, or run it
yourself, e.g. `/anorak:security-audit review this branch against main`. A full
audit starts many agents: upstream measures 1-2.5 hours and $17-51 for a
medium repo. The skill asks before it starts agents or fetches anything, and
its dependency check calls OSV, which is not on any allow rule, so that call
prompts too. Its scripts need Node.js 18+ and git.

Project-specific knowledge (architecture, fixtures, clients to mock, tooling
commands, permissions) stays in each project's CLAUDE.md, `codebase-overview`
and `project-procedures` skills and `.claude/settings.json`. Plugins can't ship
permissions or a status line.

## Set up a new project

Run `/anorak:claude-code-setup` in the project (optionally with notes, e.g.
`/anorak:claude-code-setup branching: commit on master`). It detects the stack,
explores the codebase, proposes the files and waits for your OK, then writes
them. It never reads secrets files and never commits.

It first asks for the mode. **Committed** writes `CLAUDE.md`,
`.claude/settings.json`, the overview and the procedures skill for you to commit
and share. **Local** writes `CLAUDE.local.md`, `.claude/settings.local.json`
and the two skills, and git-ignores them all: the only change
to commit is `.gitignore`. Local mode leaves a team's committed config as it
is; Claude Code loads your local files on top of it. To try it before the
plugin is enabled in that repo, start the session with
`claude --plugin-dir ~/IdeaProjects/anorak/plugins/anorak`.

The generated `.claude/settings.json` is permission rules, and they are the
whole fence: what runs without asking is commands that cannot execute another
program or write a file, plus `git add` / `git commit` and the stack's build
and test subcommands. `git push`, `reset`, `rebase`, `clean`, `checkout`,
`find`, `sed`, `awk` and anything else prompt. Reads and edits of `.env*`,
`secrets/` and the home credential stores (`~/.ssh`, `~/.aws`, `~/.config/gh`,
`~/.npmrc` and the rest) are denied.

**What a deny rule does not do:** it binds the Read and Edit tools and an
obvious `cat`, not a program. A script or a test that opens `.env` reads it.
There is no `sandbox` block, which is the one thing that would hold a command
rather than a tool call — the setup skill explains the trade.

It also offers to install a status line (model, branch, context bar, cost or
tokens, 5-hour usage with its reset time) as `~/.claude/statusline.sh`, set in
`~/.claude/settings.json` so every project on the machine shows it. It asks
first, works on macOS and Linux, and needs `jq`. Re-run
`/anorak:claude-code-setup` to pick up template changes; in projects set up
before, it removes the old per-project `.claude/statusline.sh`, which would
hide the home one.

At the end it runs the readiness audit
(`plugins/anorak/skills/claude-code-setup/check-readiness.sh`, also runnable on
its own) and offers to add what's missing, one file at a time, with a separate
yes for each: a lint, format or type-check config, a coverage minimum, and the
CI steps for checks the repo configures but its workflow doesn't run. The audit reads config only — it never runs your suite, so a
passing tests or coverage line means the command and the minimum are
configured, not that today's run meets them.

## Install

From a terminal, without opening Claude Code:

```bash
claude plugin marketplace add contrastiskey/anorak
claude plugin install anorak@anorak
```

For the factory, see [Set up and run the factory](#set-up-and-run-the-factory)
below.

Per project — commit this to the project's `.claude/settings.json` so everyone
who trusts the repo is prompted to install it:

```json
{
  "extraKnownMarketplaces": {
    "anorak": {
      "source": { "source": "github", "repo": "contrastiskey/anorak" }
    }
  },
  "enabledPlugins": { "anorak@anorak": true }
}
```

Or inside Claude Code:

```
/plugin marketplace add contrastiskey/anorak
/plugin install anorak@anorak
```

### Optional companion: ponytail

[`ponytail`](https://github.com/DietrichGebert/ponytail) keeps Claude on the
simplest change that works. `anorak` recommends it but doesn't require it:
everything here installs, loads and works without it, and each session shows
you the command below until you have it (that offer goes to you, not into
Claude's context). Install it from a terminal:

```bash
claude plugin marketplace add DietrichGebert/ponytail
claude plugin install ponytail@ponytail
```

## Set up and run the factory

You do this once per repo. After the last step, your only job is labelling
issues.

Run every command below from the repo's own folder (`cd` into it first): the
factory works on the repo it is started in. Each command finds the newest
installed version of the factory by itself, so they work as pasted, also after
an update. In a Claude Code session, put `!` in front to run one there.

**1. Check the machine.** The factory runs on your own computer, not in the
cloud, so pick one that is often awake: a schedule only fires while it is. It
needs macOS or Linux, `git`, `jq`, `claude`, and `gh` logged in as the repo's
owner or an admin (`gh auth status`). Every agent run is billed to your Claude
account.

**2. Make the repo ready.** The factory refuses a repo it can't check. That
means one test command with a coverage minimum, lint, format and type checks,
CI that runs the tests on pull requests, and a codebase overview. Run
`/anorak:claude-code-setup` in the repo, choose **committed** mode, and say yes
to what its readiness audit offers to add. The repo must allow squash merges,
or set `merge.method` to `merge` in the factory's config later. It refuses
rebase merges because it can't revert one.

**3. Install both plugins.**

```bash
claude plugin marketplace add contrastiskey/anorak
claude plugin install anorak@anorak
claude plugin install anorak-factory@anorak
```

**4. Run the factory's setup** in the repo: `/anorak-factory:setup`. It writes
`.claude/anorak-factory.json` (the config), two agent definitions in
`.claude/agents/` and the agent's deny rules, creates the labels, and creates
both switches turned off. Make sure those files end up on the default branch.
The factory reads its rules from there, never from a pull request, so a change
can't rewrite the rules that judge it.

**5. Get the gate to pass.** Setup ends with a table: one row per thing the
factory needs, each `pass`, `missing` or `unknown`. Fix each row that isn't
`pass`, usually a missing readiness item, until all of them pass. To check
again at any time:

```bash
bash "$(ls -d ~/.claude/plugins/cache/anorak/anorak-factory/*/scripts | sort -V | tail -1)/check-setup.sh"
```

**6. Start it.** Once the gate passes, setup offers to start the factory. Or
run it yourself:

```bash
bash "$(ls -d ~/.claude/plugins/cache/anorak/anorak-factory/*/scripts | sort -V | tail -1)/factory.sh" start
```

This switches the factory on, turns merging on, and schedules a run every 10
minutes: launchd on macOS, cron on Linux. A plugin update needs no restart,
because each run uses the newest installed version.

**7. Label issues.** Write an issue, or ask Claude to with
`/anorak:create-github-issue`, and give it the `agent-ready` label plus a
category: `bug`, `maintenance`, `performance`, `security` or `feature`.
With several, the strictest counts: feature, then security, bug, performance,
maintenance. A feature goes through all the same steps and merges the same
way, with no approval asked for. Only issues
written by you, a member or a collaborator are picked up. "Blocked by #12" in
the text makes it wait for #12.

**8. Let it work.** Every 10 minutes the factory:

1. reverts a factory merge that turned the default branch red, and pauses
   merging;
2. stops there if the switch is off;
3. merges pull requests it finished earlier but couldn't merge yet;
4. takes up to 3 new issues. For each one, an agent works in its own git
   worktree, a separate checkout made fresh from `master`, so your own checkout
   is never touched, and opens a pull request. The factory then runs your
   tests, lint, format and type checks itself, plus the proof the category
   needs (for a bug, a test that fails without the fix). It checks that nothing
   touched CI, hooks or `.claude/` (your project's skills under
   `.claude/skills/` are fine), gives the agent one try to repair a failure,
   has a second agent review the change, and merges it through
   `/anorak:merge-pr`, which answers every review comment first. The
   review's findings are posted on the pull request, and a failed proof or a
   blocking review goes back to the agent for one round of fixes before the
   pull request is checked again. Migrations, lockfiles and a manifest change
   that only adds or bumps dependencies are not held.

Merges start at one an hour. Every 5 merges that stay clean through their
category's waiting period add one more an hour, up to 5. The waiting period is
1 to 3 days. Spending stops at $20 a day and $20 per issue, both set in the
config. On a Claude subscription there is no daily cap, because the plan's own
usage limit stops the queue; the per-issue cap still holds.

**9. Check on it when you like.**

```bash
# the switch, merging, today's spend, and what happened to each issue
bash "$(ls -d ~/.claude/plugins/cache/anorak/anorak-factory/*/scripts | sort -V | tail -1)/factory.sh" report
# every run's output
tail -50 ~/.local/state/anorak-factory/*/factory.log
```

On GitHub, the factory's commits carry a `Co-Authored-By: anorak-factory` line;
`git log --grep='Co-Authored-By: anorak-factory'` finds them all.

**10. When it needs you.**

- **After a revert**, merging stays paused. Look at what broke, then turn
  merging back on:

  ```bash
  bash "$(ls -d ~/.claude/plugins/cache/anorak/anorak-factory/*/scripts | sort -V | tail -1)/merge.sh" resume
  ```

- **A revert that won't apply cleanly** stops and says so in the log.
- **A blocked issue** loses its label, and the report says why. Fix the issue
  and label it again.

**11. Stop it** whenever you like: see [Stopping the factory](#stopping-the-factory).

### Stopping the factory

**Stop it completely.** This switches the factory off and removes the
schedule, so nothing starts again until you run `start`:

```bash
bash "$(ls -d ~/.claude/plugins/cache/anorak/anorak-factory/*/scripts | sort -V | tail -1)/factory.sh" stop
```

A run that is already working finishes the issue it is on, then stops: the
switch is read before every issue.

**Stop it from anywhere**, without your machine: set the repository variable
`ANORAK_FACTORY` to `off` on GitHub, under **Settings → Secrets and variables
→ Actions → Variables**, or from any terminal in the repo:

```bash
gh variable set ANORAK_FACTORY --body off
```

The schedule keeps ticking, but each tick only checks for a merge to revert.
Run `stop` later to remove the schedule too, or `start` to switch it back on.

**Cut off a run that is working right now**, instead of letting it finish its
issue:

```bash
pkill -f anorak-factory
```

This ends every process whose command line names the factory: the run, its
agent and the agent's approver. The issue it was on keeps its `agent-ready`
label, and its branch `fix/issue-<number>` may hold half-done work; the next
run starts that issue over from a fresh checkout.

**Pause only merging.** The factory keeps turning issues into checked pull
requests, but merges none of them until you resume:

```bash
gh variable set ANORAK_FACTORY_MERGING --body paused
bash "$(ls -d ~/.claude/plugins/cache/anorak/anorak-factory/*/scripts | sort -V | tail -1)/merge.sh" resume    # later, to merge again
```

**Check that it's stopped.** `status` prints `on` or `off`, and the schedule
should be gone:

```bash
bash "$(ls -d ~/.claude/plugins/cache/anorak/anorak-factory/*/scripts | sort -V | tail -1)/factory.sh" status
launchctl list | grep anorak-factory    # macOS: prints nothing once removed
crontab -l | grep anorak-factory        # Linux: prints nothing once removed
```

**What it can reach.** The factory acts as you, with your own `gh` login, and
there is no sandbox. A run steered by a malicious issue could read your
credentials or merge its own pull request. The checks, the review and the speed
limit are rules it follows, not walls. That's acceptable because only members
can file the issues it picks up, it runs only while switched on, and everything
it does is in git. The setup skill spells out where that trade stops holding.

## Update

To get the latest release: `/plugin marketplace update anorak`, then
restart (or run `claude plugin update anorak@anorak`).

### Moving from `eetc`

The plugin used to be called `eetc`, in a marketplace called
`eetc-claude-code`. GitHub redirects the old repo paths, but the marketplace
id, the plugin id and the skill prefix all changed (`eetc:*` → `anorak:*`), and
ids don't follow a redirect. An existing install needs:

```bash
claude plugin uninstall eetc@eetc-claude-code
claude plugin marketplace remove eetc-claude-code
claude plugin marketplace add contrastiskey/anorak
claude plugin install anorak@anorak
```

Then, in each project that was set up before the rename: replace `eetc` and
`eetc-claude-code` in the committed `extraKnownMarketplaces` and
`enabledPlugins` (see [Install](#install)), and rename any `eetc:` skill
references in `CLAUDE.md` to `anorak:`. Re-running
`/anorak:claude-code-setup` does the same from the current templates.
`ponytail` is unaffected.

## Licence

MIT, see [LICENSE](LICENSE). The vendored skills keep their own MIT notices:
Cloudflare's in `plugins/anorak/skills/security-audit/LICENSE`, Jane Street's in
`plugins/anorak/skills/socratic-tutor/LICENSE`.
