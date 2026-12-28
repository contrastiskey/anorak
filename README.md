![liv: Let it vibe. Vibe coding with adult supervision built in.](assets/banner.jpg)

**All the benefits of vibe coding, without the slop. By engineers, for engineers.**

liv moves Claude Code toward determinism: industry-standard style, checks
instead of reminders, and fewer tokens wasted on noise. **If a script can check
it, a script does, the model only handles what needs judgment.**
Configurable and **runs on any Claude plan**, from $20 to $200.

## What it does

| | |
|---|---|
| **Industry-standard code** | Coding skills built on the guides engineers already trust, such as [Uber's for Go](https://github.com/uber-go/guide/blob/master/style.md) and [Google's for Python](https://google.github.io/styleguide/pyguide.html). |
| **Corrections become checks** | Correct Claude once and it offers a lint rule, test or hook that catches the mistake next time. |
| **Fewer tokens on noise** | Test, build and install output is cut to what matters, and errors still come through in full. Skills load only when a task needs them. |
| **A map of the codebase** | A file index and architecture overview, so Claude opens the right file instead of searching for it. In an app, a feature map too, from what users call a feature to its code and how to reach it in the UI. It's kept in sync with the repo. |
| **Curated skills** | Useful skills gathered from around the industry, ready for your workflow, such as [pstack](https://github.com/cursor/plugins/tree/main/pstack) and Jane Street's [Socratic tutor](https://github.com/janestreet/agent_skills). |
| **One-command setup** | `/liv:claude-code-setup` writes `CLAUDE.md`, permission rules and the overview, for the team or just for you. |
| **Deterministic checks and rules** | Linters enforce the style rules, every edit goes through the project's own formatter, and hooks catch misleading exit codes. |

## Two separate plugins, two separate modes

- **`liv`, you drive.** You work in your own session, with strict skills and
  checks, and approve every command and plan. Works in any repo.
- **`liv-factory`, it drives.** Label an issue `agent-ready` and it comes back
  implemented, checked, reviewed and merged. It needs a repo where an agent can
  prove things: real tests, lint, format and type checks.

## Install

From a terminal:

```bash
claude plugin marketplace add contrastiskey/let-it-vibe
claude plugin install liv@let-it-vibe
```

Or inside Claude Code:

```
/plugin marketplace add contrastiskey/let-it-vibe
/plugin install liv@let-it-vibe
```

Optional: [`ponytail`](https://github.com/DietrichGebert/ponytail) keeps
Claude on the simplest change that works. liv offers it at session start
until it's installed, and works fine without it:

```bash
claude plugin marketplace add DietrichGebert/ponytail
claude plugin install ponytail@ponytail
```

## Project setup

1. **Run setup.** In a Claude Code session in the repo, run:

   ```
   /liv:claude-code-setup
   ```

   It detects the stack, explores the code, shows you the files and writes
   them once you approve. It never reads secrets files and never commits.
   Choose **committed** to share `CLAUDE.md` and `.claude/` with your team, or
   **local** to keep your copies git-ignored.

2. **Accept what the readiness audit offers**, or skip it. Setup ends by
   checking for tests, coverage, lint, format, type checks, CI and the
   overview, and compares each with its stack's standard (Python, Rust, Go,
   TypeScript and Terraform each have one: coverage minimum, lint rules, formatter, type
   checker strictness, a security scanner such as bandit or gosec, CI steps; any repo with YAML or SQL files also gets
   yamllint's or SQLFluff's). It offers each missing piece and each
   difference as its own yes or no.

3. **Optional: share the plugin with your team.** Commit this to the project's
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

**Update:** `/plugin marketplace update let-it-vibe`, restart, then re-run
`/liv:claude-code-setup` to pick up template changes.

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

The factory builds on liv, so [install liv](#install) and run its
[project setup](#project-setup) first, then set up the factory once per repo.
After that, your only job is labelling issues. It runs on your own machine (macOS or Linux, with `git`, `jq`, `claude` and `gh`
logged in as the owner or an admin), and every run is billed to your Claude
account.

1. **Make the repo ready.** The project setup must run in **committed** mode,
   with everything the readiness audit offers accepted. The repo must allow
   squash or merge commits. Rebase merges are refused, because the factory
   can't revert one.

2. **Install the factory:**

   ```bash
   claude plugin install liv-factory@let-it-vibe
   ```

3. **Run its setup** in the repo with `/liv-factory:setup`. It writes the
   config (`.claude/liv-factory.json`), two agent definitions and the agent's
   deny rules, and creates the labels and the merge switch, turned off. Every
   setting lives in that config, so tweak it there and commit it. Merge those
   files to the default branch: the factory reads its rules from there, never
   from a pull request.

4. **Pass the gate, then start.** Setup ends with a table where every row
   must read `pass`. Once all of them do, set `"LIV_FACTORY_ENABLED": true` in the config,
   merge it, and setup offers to start. To do it
   yourself, from the repo's folder:

   ```bash
   F=$(ls -d ~/.claude/plugins/cache/let-it-vibe/liv-factory/*/scripts | sort -V | tail -1)
   bash "$F/check-setup.sh"     # the gate
   bash "$F/factory.sh" start   # run every 10 minutes (launchd or cron)
   ```

5. **Label issues** `agent-ready` plus one of `bug`, `maintenance`,
   `performance`, `security` or `feature`. `/liv:create-github-issue` writes
   one for you. Only issues from you, members and collaborators are picked up,
   and "Blocked by #12" in the issue makes it wait for #12.

**Every 10 minutes** it reverts any factory merge that turned the default
branch red and pauses merging, then takes up to 3 issues. An issue not yet in
`/liv:create-github-issue`'s format is first rewritten with
`/liv:spec-github-issue`; one that still needs your decision gets a single
comment with every question and leaves the queue. For each one, an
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
bash "$F/factory.sh" stop              # remove this machine's schedule
                                       # "LIV_FACTORY_ENABLED": false on the default branch stops it everywhere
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
| skill | `/liv:bro` | restates the last message in plain words. Vendored from [pstack](https://github.com/cursor/plugins/tree/main/pstack) @ `99559f2` (MIT) |
| skill | `/liv:in-your-own-words` | restates what Claude thinks your goal and problem are, so you can catch a misunderstanding early. Vendored from [pstack](https://github.com/cursor/plugins/tree/main/pstack) @ `dbf4981` (MIT) |
| skill | `/liv:sharpen` | makes a task deeper, not bigger: what a top professional would do, from what raw material, and what would prove it right, then rewrites your prompt. Vendored from [pstack](https://github.com/cursor/plugins/tree/main/pstack) @ `bf0c7cd` (MIT) |
| skill | `liv:how` | answers how a part of the codebase works, or what something in it is or means, from a subagent that reads it without editing. Loads on its own for those questions. Adapted from [pstack](https://github.com/cursor/plugins/tree/main/pstack) @ `bf0c7cd` (MIT) |
| skill | `/liv:no-prose` | audits `CLAUDE.md` and the skills: deletes what restates the code, turns what's enforceable into checks, and keeps the rest only if a blinded eval shows it helps. Asks before it runs any eval session. Adapted from [pstack](https://github.com/cursor/plugins/tree/main/pstack) @ `aa9d1df` (MIT) |
| hooks | `plugins/liv/hooks/` | test-output filter, output trimming, format on edit, pipe-status guard, overview-index check, Sonnet review agents, ponytail offer |
| skill | `/liv-factory:setup` | factory setup and gate |
| scripts | `plugins/liv-factory/scripts/` | `factory.sh` (queue), `checks.sh` (checks, proof and the guard that holds CI, hook and `.claude/` changes), `merge.sh` (merge and revert), `run-agent.sh` (the only model call) |

## Contributing

Issues and pull requests are welcome: support for a new language or
framework, a rule a skill is missing, or any other improvement you think
should be made.

- **Issues** follow the format of the
  [`create-github-issue`](plugins/liv/skills/create-github-issue/SKILL.md)
  skill. With liv installed, `/liv:create-github-issue` writes one for you.
- **Pull requests** follow the standard of the
  [`create-pr`](plugins/liv/skills/create-pr/SKILL.md) skill.
  `/liv:create-pr` opens one for you.

### Development

Before opening a PR, run what covers your change:

```bash
claude plugin validate . && claude plugin validate plugins/liv
python3 tests/test_hooks.py
python3 tests/test_factory.py                         # if you touched liv-factory
plugins/liv/evals/run.sh --case '<lang>-*' --runs 1   # real sessions, about $0.05–0.20 each
```

## Credits

The "move to determinism" philosophy comes from
[Lauren Tan (@poteto)](https://github.com/poteto)'s work (check out:
[All Code Is Slop (Except Mine)](https://youtu.be/O_zcc6Xl12g)), the rest
from the author's own AI setup and from engineers across the tech industry.

## Licence

MIT, see [LICENSE](LICENSE). The vendored skills keep their own MIT notices in
`plugins/liv/skills/security-audit/LICENSE`,
`plugins/liv/skills/socratic-tutor/LICENSE`,
`plugins/liv/skills/bro/LICENSE`,
`plugins/liv/skills/in-your-own-words/LICENSE`,
`plugins/liv/skills/sharpen/LICENSE`,
`plugins/liv/skills/how/LICENSE` and
`plugins/liv/skills/no-prose/LICENSE`.
