---
name: setup
description: >
  Sets a repo up for the factory and reports whether it may be switched on:
  runs anorak's own setup in committed mode, writes the config, the two agent
  definitions and the agent's deny rules, adds the labels, both switches and the reviewer,
  then refuses to turn the factory on until the readiness audit passes in
  full, and once it does, offers to start it on a schedule.
  TRIGGER when: the user asks to set up, install, configure or switch on
  anorak-factory in a repo, or asks why the factory will not run there.
  DO NOT TRIGGER when: setting up Claude Code itself for a repo (use
  anorak:claude-code-setup), or running the factory's queue, which is
  `factory.sh run`.
metadata:
  version: "5.2.1"
---

# Factory setup

Installing the factory is not switching it on. This skill leaves a repo
configured and a switch set to `off`, and once `check-setup.sh` reports a full
pass it offers the owner one command that switches it on, turns merging on and
runs it every 10 minutes from then on. After that the owner's only job is
labelling issues `agent-ready`.

Everything here is written to the repo and committed, because the factory reads
the config, the agent definitions and `CLAUDE.md` from the default branch and
never from a pull request. A setting a PR could change is a setting an agent
could change.

## Steps

1. **Check both plugins load.** `anorak-factory` depends on `anorak` from the
   same marketplace:

   ```bash
   claude plugin marketplace add contrastiskey/anorak
   claude plugin install anorak@anorak anorak-factory@anorak
   claude plugin validate .            # in the repo being set up, if it has one
   ```

2. **Run `anorak:claude-code-setup` in committed mode first.** The factory
   needs what it writes — the project's `CLAUDE.md`, the File Index, the hooks
   and the permission rules. Do not continue until it has finished.

3. **Write the factory's own files** from
   `${CLAUDE_PLUGIN_ROOT}/templates/`:

   | From | To | What it is |
   |------|----|------------|
   | `anorak-factory.json` | `.claude/anorak-factory.json` | the numbers: categories, caps, size limits, check commands, protected paths |
   | `agents/factory-implementer.md` | `.claude/agents/factory-implementer.md` | the implementer, and the only thing that may declare a run unattended |
   | `agents/factory-reviewer.md` | `.claude/agents/factory-reviewer.md` | the reviewer |
   | `agent-settings.json` | `.claude/anorak-factory-agent.json` | the deny rules an agent run is started with |

   Fill in `checks` with the repo's own commands — tests, lint, format, types,
   and a smoke script or benchmark if it has one. A check with no command
   counts as failed, so leaving one empty keeps the factory from merging
   anything.

   **Read this before you switch anything on.** There is no sandbox. The profile
   is `permissions.deny` rules, which bind the Read and Edit tools and an obvious
   `cat`, and nothing else — a shell command reads whatever the process can read.
   The agent needs `python3`, `make` and `git`, each of which runs arbitrary code,
   so no list of allowed commands closes that either. **An agent run can read your
   credentials if it is steered into trying.**

4. **Add the labels.** One per category the config lists, plus `agent-ready`,
   which is the queue:

   ```bash
   for label in maintenance performance bug security feature agent-ready; do
     gh api repos/{owner}/{repo}/labels -f name="$label" -f color=0e8a16 \
       --jq .name 2>/dev/null || echo "$label exists"
   done
   ```

5. **Create the two switches, both off.** Repository variables, because they
   can be read and changed from anywhere without touching the repo. The runner
   writes `ANORAK_FACTORY_MERGING` itself, because pausing after a revert is
   the one thing it must be able to do without a person. Note what that means
   with the agent on the owner's own credentials: an agent run can write them
   too. Only a separate token without the Variables permission takes that
   away, and step 7 says when that is worth it:

   ```bash
   gh api repos/{owner}/{repo}/actions/variables -f name=ANORAK_FACTORY -f value=off
   gh api repos/{owner}/{repo}/actions/variables -f name=ANORAK_FACTORY_MERGING -f value=paused
   ```

   `ANORAK_FACTORY` governs whether anything runs at all. `ANORAK_FACTORY_MERGING`
   governs only the last step, so the factory can work through its queue and
   leave checked pull requests for a person while merging stays paused. Setup
   leaves it paused and step 8 turns it on with the factory; the speed limit,
   one merge an hour at first, is the ramp. A revert pauses it again, and only
   the owner clears that.
   If the runner cannot write the variable, a pause still holds through a local
   marker in the state directory and `merge.sh` says so loudly; clear it by
   resuming, not by deleting the file.

   Then the reviewer. `feature` is the one category the factory does not
   merge on its own evidence: it implements, checks and reviews a feature like
   any other issue, and once the pull request's CI is green it asks the person
   `ANORAK_PR_REVIEWER` names to review it — a review request, or an
   assignment when that person opened the PR, since GitHub refuses a review
   from the author. Nothing waits for the answer; once the PR is approved, a
   later run merges it like any other. An author cannot approve their own PR,
   so when the reviewer is also the account the agent opens PRs as, they merge
   features by hand.
   It defaults to the repo owner's handle, or to the logged-in account when an
   organisation owns the repo, because a review cannot be asked of one:

   ```bash
   reviewer=$(gh api repos/{owner}/{repo} --jq 'select(.owner.type == "User") | .owner.login')
   [ -n "$reviewer" ] || reviewer=$(gh api user --jq .login)
   gh api repos/{owner}/{repo}/actions/variables -f name=ANORAK_PR_REVIEWER -f value="$reviewer"
   ```

   Tell the owner who it is, and that `gh variable set ANORAK_PR_REVIEWER
   --body <handle>` changes it.

6. **Report, and refuse.** Run the gate and show its table:

   ```bash
   bash "${CLAUDE_PLUGIN_ROOT}/scripts/check-setup.sh"
   ```

   It finds `anorak`'s `check-readiness.sh` itself, beside this plugin in a
   checkout or under its version directory in the plugin cache. Pass
   `--readiness <path>` only when it reports that it cannot find it.

   Exit 0 is the only state in which the factory may be switched on. An
   `unknown` is not a pass: a rule nobody can read is a rule nobody is kept to.
   For each row that is not a pass, say what the owner has to do:

   - **readiness** — the repo is not ready for unattended work. Name the
     missing items; without real tests there is nothing standing between an
     agent and the default branch.
   - **token** — `missing` only when there is no agent token *and* `gh` is not
     logged in, which means nothing can reach GitHub at all. A token of its own
     is optional: see step 7.
   - **profile**, **config**, **agents** — step 3 did not finish.
   - **switch**, **reviewer** — step 5 did not finish.

   What stands in place of a sandbox, and it is worth knowing exactly what each
   one covers:

   - **GitHub's own permissions.** Whoever the agent runs as can push and
     merge exactly what GitHub lets that account push and merge, on a public
     repo or a private one. The factory does not check branch rules or ask for
     any: who may write to the default branch is the repo's business, not the
     factory's. Read the next paragraph before counting on them.
   - **The command list** (`agent.bash`). Not a fence of any kind. `python3 -c`
     can open a socket, `git -c alias.x='!<command>' x` runs a shell, and
     `make` runs whatever the Makefile says, so **a steered run can send what
     it reads to any host**. Leaving `curl` and `wget` off the list keeps a
     careless run from reaching for them and makes shell use legible in the
     log; it does not make exfiltration harder for a deliberate one. A config
     with no `agent.bash` at all is an unrestricted shell, and both
     `run-agent.sh` and the gate refuse it.
   - **The tamper guard.** CI, lint, hooks, `CLAUDE.md`, `.claude/` and the
     dependency manifests are held, so a run cannot quietly change what judges
     the next one. The repo's own skills under `.claude/skills/` are the
     exception: keeping the codebase overview and the project's skills up to
     date is part of the agent's work.
   - **Trusted rules.** The config, the definitions and this profile are read
     from the default branch, never from the branch the agent worked on.
   - **The switch.** Nothing runs until you turn it on, and merging is a second
     switch of its own.

   **What the rules do not cover, in the default setup.** With the agent on the
   owner's own credentials it can call GitHub as the owner, and `agent.bash`
   allows `gh *` because `anorak:create-pr` needs it. So a steered or badly
   confused run could merge its own pull request (a `pull_request` rule with no
   required approval permits the author to merge), set either switch to `on`,
   post its own commit status, or push to the default branch directly if the
   owner's account may. **In owner mode the review,
   the speed limit, the tamper guard and the pause are rules the factory
   follows, not walls it cannot cross.** They stop mistakes and they record
   what happened; they do not stop a run that has been steered into going
   around them.

   Three things make that an acceptable trade for a factory running on
   someone's own machine, and they are worth being honest about: the issues it
   acts on come only from members and collaborators, it runs only while the
   owner has switched it on, and everything it does is in git. If any of those
   does not hold for a repo — a public repo taking issues from anyone, a shared
   runner, a repo where an unreviewed merge would reach production — use a
   separate token (step 7) and, in GitHub's settings, require an approval on
   the default branch, which together do make them walls.

   One limit worth knowing: `--allowedTools` adds to whatever the loaded
   settings allow, so `run-agent.sh` passes `--setting-sources project` to keep
   the person's own `~/.claude/settings.json` out of the agent's session. The
   repo's own `.claude/settings.json` still loads — which is where the `anorak`
   plugin has to be enabled for the agent to have its skills — so a `Bash(...)`
   allow rule committed there widens the agent's shell too. The gate reports
   how many it found and passes anyway, since `anorak:claude-code-setup`
   commits such rules itself and the command list is no fence to widen. Don't
   suggest moving them to `settings.local.json`.

7. **Decide whose credentials the agent uses.** By default it uses the owner's
   own `gh` and `git` — nothing to create, nothing to rotate, and the normal
   shape for a factory running on someone's own machine.

   The repo's owner authors the work either way, and the agent co-authors it:
   `run-agent.sh` passes the repo's configured `user.name` and `user.email` as
   the author and committer, and the implementer's definition ends every commit
   message with `Co-Authored-By: anorak-factory
   <anorak-factory@users.noreply.github.com>`. That keeps the person answerable
   for what lands while `git log --grep='Co-Authored-By: anorak-factory'` still
   finds everything a run wrote. Change the trailer by editing the definition
   in `.claude/agents/`, which is where the owner's own wording belongs.

   A separate token is worth setting where the factory runs somewhere shared,
   or on a repo where a mistaken push to another repository would matter: a
   fine-grained token for this repo only, **Contents: write** and **Pull
   requests: write** and nothing else, exported as
   `ANORAK_FACTORY_AGENT_TOKEN`. `run-agent.sh` then gives the agent that and
   nothing else — no stored login, a throwaway `gh` config directory, and a
   credential helper read from the environment — and refuses an `ssh` origin,
   which a token cannot use.

   What a separate token is **not**, with no sandbox in the way: a security
   boundary. A shell command can read `~/.config/gh` and act as the owner
   whatever the environment says. It stops a confused run from reaching another
   repo by accident and it makes agent work legible. It does not stop a steered
   one; only what GitHub lets that account do does.

8. **Offer to start it.** Only once the gate exits 0, ask the owner once with
   AskUserQuestion: start the factory now, or leave it off. Starting it is the
   owner's call, and the one approval the factory needs. On yes:

   ```bash
   bash "${CLAUDE_PLUGIN_ROOT}/scripts/factory.sh" start
   ```

   `start` runs the gate again and refuses below a full pass. Then it sets
   `ANORAK_FACTORY` to `on`, turns merging on unless a revert paused it, and
   installs a schedule (launchd on macOS, cron elsewhere) that runs
   `factory.sh run` in this repo every 10 minutes, logging to the state
   directory's `factory.log`. Say plainly what that means: from now on an
   issue labelled `agent-ready` becomes a merged pull request without anyone
   in between, at the speed limit's pace, while this machine is awake.

   Don't add a manual trial run, a first-PR review or a boundary test on top.
   What the agent can reach is stated in step 6, and the speed limit and the
   revert are what make the first merges safe to leave alone.

## Running it

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/factory.sh" start     # switch on, merge, run every 10 minutes
bash "${CLAUDE_PLUGIN_ROOT}/scripts/factory.sh" stop      # switch off, remove the schedule
bash "${CLAUDE_PLUGIN_ROOT}/scripts/factory.sh" report    # one list of where it all is
bash "${CLAUDE_PLUGIN_ROOT}/scripts/merge.sh" limit       # the hourly merge allowance, and why
bash "${CLAUDE_PLUGIN_ROOT}/scripts/merge.sh" resume      # after a revert, the owner's one command
bash "${CLAUDE_PLUGIN_ROOT}/scripts/factory.sh" run       # one pass by hand; the schedule does this
```

Each scheduled `run` calls `watch` before it reads either switch, so a bad
merge comes back out before anything else, and then retries the pull requests
earlier runs left checked but unmerged. One run works at a time: a tick that
finds another still working only runs `watch`, with that run's rules from the
default branch, so a revert never waits for a long run to finish. The schedule
finds the newest installed `factory.sh` on every tick, so a plugin update
needs no re-install.

A revert is two steps: `watch` opens a pull request that undoes the merge, and
a later pass merges it once its own checks pass. Until that lands, the default
branch is still broken, so `watch` keeps saying what it is waiting for rather
than going quiet. A revert that will not merge — a conflict, a refused
mergeability — stops there and says so; that one needs a person.

## Switching on and off

`factory.sh start` and `stop` are the normal way. To stop it in a hurry from
anywhere, without this machine:

```bash
gh api -X PATCH repos/{owner}/{repo}/actions/variables/ANORAK_FACTORY -f value=off
```

The switch is read before every issue. Anything but `on` — including a value
that cannot be read at all — stops the factory, so the way to stop it in a
hurry is to change that one variable, from any machine or the web UI. The
schedule keeps ticking while it is off, so a revert still happens.

Switching it on is also the approval that the `anorak` skills' gates ask for.
From then on, `create-pr`, `merge-pr`, `address-pr-feedback`, `correct`,
`create-github-issue` and `spec-github-issue` carry on without asking in these
runs, and only in these runs, because only the agent definitions say so.
