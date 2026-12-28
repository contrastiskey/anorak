![liv: Let it vibe. Vibe coding with adult supervision built in.](assets/banner.jpg)

Skills, hooks and scripts for Claude Code that make it write code engineers
would merge. Python, Rust, Go, TypeScript and Terraform; FastAPI, Django or
plain repos. Your repo doesn't need tests, CI or any particular layout.

**If a script can check it, a script checks it. Models only do what needs
judgment.** Script checks cost no tokens, which is how all of this runs on a
~20 EUR Claude Pro plan.

## What it does

| | |
|---|---|
| **Code to an industry standard** | Per-language style skills built on [Uber's Go guide](https://github.com/uber-go/guide/blob/master/style.md), Google's [Python](https://google.github.io/styleguide/pyguide.html) and [TypeScript](https://google.github.io/styleguide/tsguide.html) guides, the [Rust API Guidelines](https://rust-lang.github.io/api-guidelines/), [HashiCorp's Terraform style](https://developer.hashicorp.com/terraform/language/style) and a [Dispatch](https://github.com/Netflix/dispatch)-style FastAPI layout. A rule a linter can enforce goes into a recommended `ruff` / clippy / `golangci-lint` / ESLint / TFLint config rather than into prose. |
| **Corrections become checks** | Correct Claude once and `liv:correct` offers the strongest check that would have caught it (a type, a lint rule, a test or a hook), shows it failing on the mistake, and lists every other place the pattern appears. |
| **Fewer tokens on noise** | Hooks cut test runs to failures plus the summary, and installs, builds and lockfile diffs to the lines that matter. A failed command is never trimmed. Skills load only when a task needs them, and `/simplify`'s review agents run on Sonnet. |
| **A map of the codebase** | Setup writes a `codebase-overview` skill: one line per file plus the architecture, so Claude opens the right file instead of exploring. A hook makes Claude fix the index when it drifts from the repo. |
| **Auto-formatting** | Every file Claude edits goes through the project's own `ruff format`, `rustfmt` or `gofmt`, and only when the project already uses it. |
| **One-command setup** | `/liv:claude-code-setup` writes `CLAUDE.md`, permission rules, the overview and a readiness audit, committed for the team or kept local. |

## Two modes

- **`liv`, you drive.** You work in your own session, with strict skills and
  checks, and approve every command and plan. Works in any repo. **Shipped.**
- **`liv-factory`, it drives.** Label an issue `agent-ready` and it comes back
  implemented, checked, reviewed and merged. It needs a repo where an agent can
  prove things: real tests, lint, format and type checks. **Being built**
  ([#6](https://github.com/contrastiskey/let-it-vibe/issues/6)).

## Install

1. **Add the marketplace and install `liv`** from a terminal:

   ```bash
   claude plugin marketplace add contrastiskey/let-it-vibe
   claude plugin install liv@let-it-vibe
   ```

   (Inside Claude Code, the same commands start with `/plugin`.)

2. **Set up the project.** In a Claude Code session in the repo, run:

   ```
   /liv:claude-code-setup
   ```

   It detects the stack, explores the code, shows you the files and writes
   them once you approve. It never reads secrets files and never commits.
   Choose **committed** to share `CLAUDE.md` and `.claude/` with your team, or
   **local** to keep your copies git-ignored.

3. **Accept what the readiness audit offers**, or skip it. Setup ends by
   checking for tests, coverage, lint, format, type checks, CI and the
   overview. It offers each missing piece as its own yes or no.

4. **Optional: share the plugin with your team.** Commit this to the project's
   `.claude/settings.json`, and everyone who trusts the repo is prompted to
   install it:

   ```json
   {
     "extraKnownMarketplaces": {
       "let-it-vibe": { "source": { "source": "github", "repo": "contrastiskey/let-it-vibe" } }
     },
     "enabledPlugins": { "liv@let-it-vibe": true }
   }
   ```

5. **Optional: [`ponytail`](https://github.com/DietrichGebert/ponytail)**
   keeps Claude on the simplest change that works. liv offers it at session
   start until it's installed, and works fine without it:

   ```bash
   claude plugin marketplace add DietrichGebert/ponytail
   claude plugin install ponytail@ponytail
   ```

**Update:** `/plugin marketplace update let-it-vibe`, then restart.

### What the permission rules do and don't do

Safe, read-only commands and the stack's build and test commands run without
asking. `git push`, `reset`, `rebase` and anything that can run another
program or write a file still prompt. Reads and edits of `.env*`, `secrets/`
and `~/.ssh`, `~/.aws`, `~/.config/gh` and the other credential stores are
denied.

A deny rule binds Claude's Read and Edit tools and an obvious `cat`. It does
not bind a program: a script or a test that opens `.env` reads it. There is
no sandbox.

## The factory

Set this up once per repo. After that, your only job is labelling issues. It
runs on your own machine (macOS or Linux, with `git`, `jq`, `claude` and `gh`
logged in as the owner or an admin), and every run is billed to your Claude
account.

1. **Make the repo ready.** Run `/liv:claude-code-setup` in **committed**
   mode and accept everything the readiness audit offers. The repo must allow
   squash or merge commits. Rebase merges are refused, because the factory
   can't revert one.

2. **Install the factory:**

   ```bash
   claude plugin install liv-factory@let-it-vibe
   ```

3. **Run its setup** in the repo with `/liv-factory:setup`. It writes the
   config (`.claude/liv-factory.json`), two agent definitions and the agent's
   deny rules, and creates the labels and both switches, turned off. Merge
   those files to the default branch: the factory reads its rules from there,
   never from a pull request.

4. **Pass the gate, then start.** Setup ends with a table where every row
   must read `pass`. Once all of them do, it offers to start. To do it
   yourself, from the repo's folder:

   ```bash
   F=$(ls -d ~/.claude/plugins/cache/let-it-vibe/liv-factory/*/scripts | sort -V | tail -1)
   bash "$F/check-setup.sh"     # the gate
   bash "$F/factory.sh" start   # switch on, and run every 10 minutes (launchd or cron)
   ```

5. **Label issues** `agent-ready` plus one of `bug`, `maintenance`,
   `performance`, `security` or `feature`. `/liv:create-github-issue` writes
   one for you. Only issues from you, members and collaborators are picked up,
   and "Blocked by #12" in the issue makes it wait for #12.

**Every 10 minutes** it reverts any factory merge that turned the default
branch red and pauses merging, then takes up to 3 issues. For each one, an
agent works in a fresh worktree (your checkout is never touched) and opens a
PR. The factory then reruns your checks itself, along with the proof the
issue's category needs (for a bug, a test that fails without the fix). It
holds any change to CI, hooks or `.claude/`, gives the agent one round to fix
a failure, posts a second agent's review on the PR, and merges through
`/liv:merge-pr`.

Merges start at one an hour, and every 5 merges that stay clean add one more,
up to 5 an hour. Spending stops at $20 a day and $20 per issue, both set in
the config.

**Day to day:**

```bash
bash "$F/factory.sh" report            # switch, merging, spend, each issue's outcome
bash "$F/merge.sh" resume              # turn merging back on after a revert
bash "$F/factory.sh" stop              # switch off and remove the schedule
gh variable set LIV_FACTORY --body off # stop it from anywhere
pkill -f liv-factory                   # cut off a run mid-issue
```

The factory's commits carry a `Co-Authored-By: liv-factory` trailer, so
`git log --grep='Co-Authored-By: liv-factory'` lists them all.

> [!WARNING]
> **What it can reach.** The factory acts as you, with your own `gh` login,
> and there is no sandbox. A run steered by a malicious issue could read your
> credentials or merge its own pull request. The checks, the review and the
> speed limit are rules it follows, not walls it can't cross. The risk is
> acceptable here because only members can file the issues it picks up, it
> runs only while switched on, and everything it does is in git.
> `/liv-factory:setup` explains where that stops holding.

## Contents

| Kind | Name | Does |
|------|------|------|
| skill | `liv:<lang>-code-style`, `liv:<lang>-tests` | Python, Rust, Go (style and tests), TypeScript (style) |
| skill | `liv:fastapi-patterns`, `liv:django-patterns`, `liv:terraform-patterns` | framework and Terraform architecture |
| skill | `liv:git-conventions`, `liv:create-pr`, `liv:merge-pr`, `liv:address-pr-feedback` | commits, branches and the PR lifecycle. Shows you the draft before it pushes |
| skill | `liv:create-github-issue`, `liv:spec-github-issue` | short, problem-oriented issues an agent can pick up |
| skill | `liv:correct` | turns a correction into a check |
| skill | `/liv:claude-code-setup` | project setup and the readiness audit (`check-readiness.sh`) |
| skill | `liv:security-audit` | vendored from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) @ `b76cf16` (MIT). A full audit starts many agents and asks first |
| skill | `/liv:socratic-tutor` | vendored from [janestreet/agent_skills](https://github.com/janestreet/agent_skills) @ `7c6715c` (MIT) |
| hooks | `plugins/liv/hooks/` | test-output filter, output trimming, format on edit, pipe-status guard, overview-index check, Sonnet review agents, ponytail offer |
| skill | `/liv-factory:setup` | factory setup and gate |
| scripts | `plugins/liv-factory/scripts/` | `factory.sh` (queue), `checks.sh` (checks, proof and the guard that holds CI, hook and `.claude/` changes), `merge.sh` (merge and revert), `run-agent.sh` (the only model call) |

## Contributing

Dev notes, test commands and the release steps live in
[`.claude/CLAUDE.md`](.claude/CLAUDE.md). Open an issue first for anything
bigger than a fix.

**Adding a language** touches these places. Copy an existing one (Go is the
most complete) and follow it:

1. `plugins/liv/skills/<lang>-code-style/SKILL.md` (and `<lang>-tests/` if
   tests need their own conventions). Name the sources it follows, and keep the
   `TRIGGER when` / `DO NOT TRIGGER when` lines tight so it never loads for
   another language. Start at `metadata.version: "1.0.0"`.
2. `linted.md` in the same folder, plus a recommended config in
   `plugins/liv/skills/claude-code-setup/templates/lint/`. Before you move a
   rule from prose into the linter, run the linter on a file that breaks the
   rule and confirm the rule code fires.
3. Stack detection in `claude-code-setup/SKILL.md` (Step 1), plus the test,
   lint, format and type patterns in `claude-code-setup/check-readiness.sh`.
4. The formatter in `plugins/liv/hooks/format-on-edit.sh`, run only when the
   project already configures it.
5. An eval case in `plugins/liv/evals/<lang>-code-style/` that must load the
   new skill and skip the others. Add a `skips-<lang>-code-style` grader to
   every other language's case too.
6. Cases in `tests/test_hooks.py` for the hook and audit changes.

**Adding a framework** works the same way, with fewer steps: a
`<framework>-patterns` skill, its detection signal in Step 1, and an eval case
that loads it and not its neighbours (see `fastapi-patterns` and
`django-patterns`).

**Before you open a PR:**

```bash
claude plugin validate . && claude plugin validate plugins/liv
python3 tests/test_hooks.py
python3 tests/test_factory.py                         # if you touched liv-factory
plugins/liv/evals/run.sh --case '<lang>-*' --runs 1   # real sessions, about $0.05–0.20 each
```

Bump `version` in the plugin's `plugin.json` and `metadata.version` in each
changed `SKILL.md`: major for changed behaviour or triggers, minor for new
rules, patch for wording.

## Licence

MIT, see [LICENSE](LICENSE). The vendored skills keep their own MIT notices in
`plugins/liv/skills/security-audit/LICENSE` and
`plugins/liv/skills/socratic-tutor/LICENSE`.
