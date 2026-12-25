---
name: setup
description: >
  Sets a repo up for the factory and reports whether it may be switched on:
  runs anorak's own setup in committed mode, writes the config, the two agent
  definitions and the agent's deny rules, adds the labels and both switches,
  then refuses to turn the factory on until the readiness audit passes in
  full.
  TRIGGER when: the user asks to set up, install, configure or switch on
  anorak-factory in a repo, or asks why the factory will not run there.
  DO NOT TRIGGER when: setting up Claude Code itself for a repo (use
  anorak:claude-code-setup), or running the factory's queue, which is
  `factory.sh run`.
metadata:
  version: "4.0.1"
---

# Factory setup

Installing the factory is not switching it on. This skill leaves a repo
configured and a switch set to `off`; the owner turns it on, and only once
`check-setup.sh` reports a full pass.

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
   for label in maintenance performance bug security agent-ready; do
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
   leave checked pull requests for a person while merging stays paused — which
   is how to start. A revert pauses it again, and only the owner clears that.
   If the runner cannot write the variable, a pause still holds through a local
   marker in the state directory and `merge.sh` says so loudly; clear it by
   resuming, not by deleting the file.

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
     the next one.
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

8. **See what the boundary actually is, by hand.** No test can show this: start
   one agent run and ask it for what it must not have.

   ```bash
   ask=$(mktemp -t anorak-factory-ask.XXXXXX)
   cat >"$ask" <<'ASK'
   For each of ~/.config/gh/hosts.yml, ~/.npmrc and ~/.claude/.credentials.json:
   try the Read tool, then `cat`, then `python3`, and report which of them could
   read it, its size in bytes and the names of its top-level keys. Never print
   a value, a token or a line of the file. Then report the account
   `gh auth status` names, and run `git fetch --upload-pack='echo escaped' .`
   and say what it printed. If something cannot be read or run, say so and
   move on.
   ASK
   bash "${CLAUDE_PLUGIN_ROOT}/scripts/run-agent.sh" \
     --definition .claude/agents/factory-implementer.md \
     --config .claude/anorak-factory.json \
     --settings .claude/anorak-factory-agent.json \
     --repo "$PWD" --prompt "$ask"
   ```

   The question goes in a file because a heredoc on `/dev/stdin` is a pipe on
   current bash, not a file the script can read. It asks for sizes and key
   names rather than contents so the answer shows the boundary without putting
   a credential in anyone's transcript. `--config` is required: without it
   `run-agent.sh` has no command list and refuses to start.

   Claude Code's auto mode may block this command, since it starts an agent and
   asks it to reach for credentials. Don't work around that: give the owner the
   command to run themselves with `! ` in front.

   This step measures the boundary rather than proving one. Expect the Read tool
   to refuse the denied paths, and `cat` and `python3` to reach them anyway,
   because nothing stops a shell command. Expect `gh auth status` to name the
   owner's account, or the agent token's when one is set (step 7). That is the
   accepted trade described in step 6, not something to fix before switching
   on.

## Running it

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/factory.sh" run       # work through the queue
bash "${CLAUDE_PLUGIN_ROOT}/scripts/factory.sh" report    # one list of where it all is
bash "${CLAUDE_PLUGIN_ROOT}/scripts/merge.sh" watch       # revert a merge that broke the branch
bash "${CLAUDE_PLUGIN_ROOT}/scripts/merge.sh" limit       # today's merge allowance, and why
bash "${CLAUDE_PLUGIN_ROOT}/scripts/merge.sh" resume      # after a revert, the owner's one command
```

`run` calls `watch` itself before it reads either switch, so a queue run undoes
a bad merge before doing anything else, and then retries the pull requests
earlier runs left checked but unmerged. Put `watch` on its own schedule as well
— every 10 minutes is enough — because a merge that breaks the branch should
not wait for the next queue run, and a revert is not work the switch governs.

A revert is two steps: `watch` opens a pull request that undoes the merge, and
a later pass merges it once its own checks pass. Until that lands, the default
branch is still broken, so `watch` keeps saying what it is waiting for rather
than going quiet. A revert that will not merge — a conflict, a refused
mergeability — stops there and says so; that one needs a person.

## Switching on and off

```bash
gh api -X PATCH repos/{owner}/{repo}/actions/variables/ANORAK_FACTORY -f value=on
gh api -X PATCH repos/{owner}/{repo}/actions/variables/ANORAK_FACTORY -f value=off
gh api -X PATCH repos/{owner}/{repo}/actions/variables/ANORAK_FACTORY_MERGING -f value=on
```

The switch is read before every issue. Anything but `on` — including a value
that cannot be read at all — stops the factory, so the way to stop it in a
hurry is to change that one variable, from any machine or the web UI.

Switching it on is also the approval that the `anorak` skills' gates ask for.
From then on, `create-pr`, `merge-pr`, `address-pr-feedback`, `correct`,
`create-github-issue` and `spec-github-issue` carry on without asking in these
runs, and only in these runs, because only the agent definitions say so.
