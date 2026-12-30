# let-it-vibe

The `liv` and `liv-factory` Claude Code plugins and their marketplace,
`let-it-vibe`. The repo root is the
marketplace (`.claude-plugin/marketplace.json`) and each plugin lives in
`plugins/<name>/`; `tests/` and `benchmark/` cover the repo as a whole.
`README.md` is for users (what it does, install, setup); dev instructions go
here.

## Releasing a change

1. For each changed skill, bump `metadata.version` in its `SKILL.md`
   frontmatter (semver: major for changed behavior or triggers, minor for new
   rules, patch for wording fixes). A new skill starts at `1.0.0`.
2. Run `claude plugin validate plugins/liv` (and `claude plugin validate .`
   for the marketplace) and the tests below that cover the change.
3. Commit and push to `master`; users pick it up with
   `/plugin marketplace update let-it-vibe`.

Don't bump a plugin's version or tag it by hand: `.github/workflows/cd.yml`
gives every plugin a push touched (`plugins/liv/`, or `plugins/liv-factory/`
and any Go) the next patch version and releases it as
`<name>--v<version>`. A minor or major is a hand bump in `plugin.json`, which
it releases as is. `liv-factory` also publishes its binaries and the formula
in `contrastiskey/homebrew-tap`, which needs the `HOMEBREW_TAP_TOKEN` secret
with push access to the tap.

## Lint instead of prose

A style skill's `linted.md` holds the rules a stock linter rule enforces, by
rule code, and the matching config lives in
`plugins/liv/skills/claude-code-setup/templates/lint/`. Before moving a
rule there, run the linter on a file that breaks the rule and see the code
fire: several rules that look stock are preview-only (ruff's `E261`), are
turned off by a convention (ruff's `D401` under `google`) or are suppressed
on public API (clippy's `ref_option`). None of these linters is in CI, so the
check is manual.

`security-audit` is vendored: replace `plugins/liv/skills/security-audit/`
with upstream's `skills/security-audit/` (`cp -RL`, keep `LICENSE`), re-add and
bump
`metadata.version` in its `SKILL.md`, and update the upstream commit in the
README Contents table.

`socratic-tutor` is vendored the same way, from `socratic-tutor/SKILL.md` in
[janestreet/agent_skills](https://github.com/janestreet/agent_skills); its
`LICENSE` is upstream's `LICENSE.md`.

`bro`, `in-your-own-words` and `sharpen` are vendored the same way, from
`pstack/skills/<name>/SKILL.md` in
[cursor/plugins](https://github.com/cursor/plugins/tree/main/pstack); each
`LICENSE` is upstream's `pstack/LICENSE`. `how` comes from there too but is
adapted, not copied: upstream spawns Cursor's `generalPurpose` Task with
`readonly: true`, which Claude Code has no equivalent for, so it spawns a
`general-purpose` subagent told not to edit and to find files through the
project's `codebase-overview` when there is one, and it drops
`disable-model-invocation` for a TRIGGER / DO NOT TRIGGER description, so the
setup's CLAUDE.md rule can load it on any question about how the codebase
works — upstream's description also points at pstack's `why`, which liv
doesn't ship. Re-apply all three on an update.
`no-prose` is adapted the same way: it inlines what it used from pstack's
`principle-encode-lessons-in-structure` skill and `poteto-mode`'s eval
playbook (the blinding rules), lists Claude Code's files instead of
`.cursor/`, and asks before its ablation, which runs at least nine billed
sessions. It stays user-invoked like upstream, so no trigger eval can load it.

## The factory

`liv-factory` ([#6](https://github.com/contrastiskey/let-it-vibe/issues/6)) takes
an `agent-ready` issue to a checked pull request without a person in between.

It depends on `liv` from this same marketplace and uses those skills rather
than copies of them; the unattended mode they carry is declared by the agent
definitions in `plugins/liv-factory/templates/agents/`, which is the only
place that may declare it.

Four scripts, and the split between them is the point. `run-agent.sh` is the
only one that calls a model, so a Codex or opencode version swaps that file and
keeps everything else. `checks.sh` is what the runner reproduces for itself —
the repo's own commands, the proof, the tamper guard — and
the agent's own report never counts as evidence. `merge.sh` is the only writer to the default
branch and the only thing that can take a merge back, which is why it is not in
the queue script: it re-reads every piece of evidence against GitHub before it
writes, merges one at a time once the PR's own CI has passed on the checked
commit (the default branch's CI is not asked), and reverts through a pull
request of its own when a merge turns the branch red. `factory.sh` decides what
runs, in what order, and what counts as proof: the switch, the queue, the
preflight, the budget, the log and the report. Every one of them fails closed,
so a check it cannot read counts as failed and a switch it cannot read counts
as off.

`/liv-factory:setup` writes the config, the two definitions and the agent
sandbox profile into the repo, with `LIV_FACTORY_ENABLED` set to `false`; `check-setup.sh`
is the gate it reports from, in the same shape as `check-readiness.sh` (pass /
missing / unknown, `--json`, exit 0, 1 or 2). An unknown is not a pass there,
so the factory stays off until the readiness audit passes in full. Neither
the gate nor the readiness audit checks branch rules, by the owner's decision:
the factory works on public and private repos alike and relies on GitHub's own
permissions for who may push or merge, so it never reads or asks for a
ruleset (on a private repo they need a paid plan, which most people are not
on). Do not add a branch check back. The credentials row reports which
identity the agent uses rather than gating on it, because neither identity is
a boundary.

**There is no sandbox, by the repo owner's decision, and the docs have to keep
saying so.** The agent profile (`templates/agent-settings.json`) is
`permissions.deny` rules: they bind the Read and Edit tools and an obvious
`cat`, and a shell command is not bound by them at all. No list of allowed
commands closes that either, because the work needs `python3`, `make` and
`git`, and each runs arbitrary code. So an agent run can read the person's
credentials if issue text steers it into trying. Never write otherwise in a
skill, a README or a PR body — claiming a fence that is not there is worse than
not having one.

What is left: GitHub's own permissions on the account the agent runs as, the
tamper guard over CI, hooks and `.claude/` (except the repo's own skills under
`.claude/skills/`, which the agent keeps up to date by the owner's decision),
the config, definitions and profile read from the default branch rather than
the agent's branch, and the two switches.

**None of those is a wall in the default setup, and no document here may say
otherwise.** The agent runs with the owner's own `gh`, and `agent.bash` allows
`gh *` because `liv:create-pr` needs it, so a steered run could merge its
own pull request, write either switch, post its own commit status, or push
to the default branch if the owner's account may. The
review, the speed limit, the tamper guard and the pause are rules the factory
follows, not limits it cannot cross: they stop mistakes and they record what
happened. The owner accepted that for a factory on their own machine, on the
grounds that issues come only from members, it runs only when switched on, and
everything is in git. A repo where that does not hold wants a separate token
plus a required approval in GitHub's settings, which do make them walls. The implementer's
definition therefore states its prohibitions as rules and never claims a
credential refuses them.

The agent token is optional and is not a boundary. A shell command reads
`~/.config/gh` and acts as the owner whatever the environment says, so a token
of its own buys accident containment (a confused run cannot reach another repo)
and legible authorship, nothing more. Without one the agent uses the owner's
`gh` and `git`, the normal shape for a factory on someone's machine; with one,
`run-agent.sh` withholds the stored login, the global git config and the
keychain, and refuses an `ssh` origin. Either way the repo's owner authors the
work and the agent co-authors it: `run-agent.sh` passes the configured
`user.name` and `user.email` through as author and committer — a token run
suppresses the global config, which is why it reads them rather than leaving
git to find them — and the implementer's definition ends each commit message
with a `Co-Authored-By: liv-factory` trailer. The person stays answerable
for what lands; the trailer is what makes an unattended run greppable
afterwards.

`agent.bash` is not in that list on purpose. It grants Bash per command, and
`run-agent.sh` refuses to start rather than fall back to a bare `Bash` grant
when the list is empty — but `python3 -c` opens a socket, `git -c
alias.x='!<command>' x` runs a shell and `make` runs the Makefile, so a steered
run sends what it reads wherever it likes. Withholding `curl` keeps a careless
run from reaching for it and nothing more; do not write that it makes
exfiltration hard. `--setting-sources project` keeps the person's own settings
from widening the agent's rules, and the repo's own settings still can. The
gate's `bash` row counts those rules and passes anyway: `liv:claude-code-setup`
commits about 35 of them itself, and they add nothing `python3 *` and `make *`
do not already allow. It refuses only an empty `agent.bash`.

`run-agent.sh` still hands the agent `GH_TOKEN`, a throwaway `GH_CONFIG_DIR`,
no global or system git config, its own committer identity, and a credential
helper passed through `GIT_CONFIG_KEY_*` rather than written into
`.git/config`, where it would outlive the run. An `ssh` origin is refused
outright, because the token is not used over ssh and the push would run as the
person. An isolated `HOME` was considered and does not work: `claude` reads its
own credentials from `$HOME`, so moving it stops the agent authenticating.

jq's `//` treats a real `false` as absent, which broke two boolean reads here
before the tests caught them (`.is_error // true` read every finished run as an
error, `.sandbox.allowUnsandboxedCommands // true` read a correct profile as
broken). Ask `has("key")` or compare the raw value instead. The same pass found
`mapfile` (bash 4; macOS ships 3.2) and `mktemp -t <prefix>` (BSD only, and CI
caught that one on Linux). The first real merge found two more that the tests
had hidden: `gh api --slurp` refuses `--jq`, which the fake `gh` used to accept,
so `check_runs` could never read the default branch's CI (the fake now refuses
the pair too); and a passing proof printed nothing, so the merge read its empty
record as no proof (each proof now prints a `proof:` line, and the tests
assert it).

`agent-ready` is the only label the factory reads, by the owner's decision:
there are no category labels. Every issue is implemented, checked, proved
(the existing tests intact, none removed or skipped), held by the tamper guard
and reviewed the same way, and no person's approval is asked for. The
fail-then-pass proof for bugs went with the categories: the agent chose
nothing, but a person had to label every issue, a `feature` already merged on
the tests-intact proof, and the benchmark proof for `performance` could never
pass (nothing set its target). The reviewer now blocks a bug fix without a test
that fails before the fix, which makes that the review's judgement rather than
a reproduced check. `merge.settling_hours` is one number; a config still
holding the old per-category object settles for 72 hours. Nothing caps
how many checked PRs may wait, by the owner's decision: the speed limit paces
the merges, and a cap on waiting PRs only held the queue shut behind them.

An issue whose body lacks the issue format's `## Problem` and `## Acceptance
criteria` headings is specced before the implementer runs (`spec_issue`):
`liv:spec-github-issue` in its unattended mode, under the implementer's
definition so no install needs a new trusted file, reporting `ready`,
`needs_decision` or `blocked`. A `ready` issue is implemented in the same run
once the factory has re-read it and found the headings, because the verdict
alone is the agent's word. Anything else leaves the queue with one comment the
factory posts (the skill posts none in that mode) and its questions in
`run.json` and the report. The headings are the test by design: the script
decides nothing with a model, and a formatted issue is never touched.

`liv:merge-pr` is part of every merge: once `merge.sh ready` passes, one
unattended round runs before `merge.sh merge`, and a round that pushed waits
for the new head's CI on a later pass. The prompt names the skill and nothing
else, because the feedback and the rebase are the skill's. Nothing else looks
at comments either. `merge-pr-round` holds the PR it ran for, so it is once per
PR, plus again whenever the base moves under it: a moved base still holds the
merge in `ready`, and when it is the only thing holding it, the round is what
rebases.

Every fresh review is posted on the PR as a comment (`post_review`): the
verdict and every finding with its evidence, notes included. Posting is
mandatory: a review that cannot be posted fails the run and is not saved, so
the next run reviews again rather than reusing a verdict nobody saw. A
blocking review leaves the issue `blocked` and unmerged but sets the commit
status to `success`, because the checks passed and the findings wait on a
person, not on a broken build; red is kept for what failed (the checks, the
proof, the guard, an unreadable verdict).

A failed proof or a blocking review is not a dead end: `send_back` gives the
implementer one round with the proof's output or the blocking findings, once
per PR (`fix-round`, written before the round runs), and `check_and_review`
then runs again from the top on whatever it pushed. A second failure, or a
round that pushed nothing, ends as before. The guard's holds are not sent
back, because those are a person's call.

`limits.changed_files` and `changed_lines` decide only whether a PR merges
unattended, by the owner's decision: the work is already done, so an
over-size PR is checked, proved, guarded and reviewed like any other, gets a
green status saying it is too big, and is left for a person to merge
(`too_big`, recorded as `held`, no `checked.json`).

The guard lets dependencies through by the owner's decision: migrations and
lockfiles are off the template's protected list, and `deps_only` passes a
`pyproject.toml` or `package.json` change that differs only in its dependency
lists, so the lint, type and coverage settings and the `scripts` beside them
stay held. It fails closed: a new or deleted manifest, one that will not
parse, or a `python3` without `tomllib` counts as more than dependencies.

Two switches. `LIV_FACTORY_ENABLED` in `.claude/liv-factory.json` governs whether
anything runs, read from the default branch like the rest of the config, so
every setting is in one committed, visible file — by the owner's decision,
which replaced the old `LIV_FACTORY` repository variable. Turning it on or off
is therefore a merged commit; `factory.sh stop` is the fast local stop.
`LIV_FACTORY_MERGING_ENABLED`, a repository variable, governs only the merge; it stays
a variable because the runner writes it itself after a revert and cannot wait
on a merge to do so. The factory can keep working through its queue while
merging is paused — which is how setup
leaves it. A revert pauses merging and only the owner clears it, and `merge.sh
watch` deliberately reads neither switch, because undoing a bad merge is not
work a switch governs. `factory.sh run` calls it before it reads either one,
then stops unless `LIV_FACTORY_ENABLED` is `true`, and only then retries the pull requests
earlier runs left checked but unmerged — nothing else would, because their
issues have already lost the label. That order matters because the schedule
keeps ticking while the switch is off, and a retry merges. The pause
is written before anything that can fail, and a local marker holds it even when
the variable could not be written: a revert that leaves merging on is worse
than a noisy one.

The owner's part ends at `factory.sh start`, by the owner's decision: the point
of the factory is that nobody sits in the loop, so the setup skill offers it
once the gate passes and adds no trial run, first-PR review or boundary test on
top. `start` refuses below a full gate or unless `LIV_FACTORY_ENABLED` is `true`, turns
merging on unless a revert's local marker says otherwise, and installs a
schedule — launchd on macOS, cron elsewhere — that runs `factory.sh run` every
10 minutes; `stop` removes the schedule. The tick globs for the newest installed
`factory.sh`, because a plugin update deletes the version directory the
schedule was installed from. One run works at a time, through a `mkdir` lock
holding the pid: a tick that finds a live run only runs `watch`, pointed at
that run's trusted copy of the config rather than the owner's checkout.

Every agent run gets its own git worktree of its issue's branch, made fresh
from `origin/<base>` for the implementer and from the PR's head for a repair or
a rebase, under `~/.cache/liv-factory/` — not the state directory, whose
files the agent profile denies. The owner's checkout is never switched or
written, which is what let one issue's leftovers reach the next before. The
worktree runs `checks.setup` first, like the checks' own, and `run-agent.sh`
puts its `.venv/bin` on `PATH` with `VIRTUAL_ENV` set, because no command rule
allows `source`. The reviewer runs in the checks' worktree at the PR's exact
head commit.

The agent runs in Claude Code's default permission mode with `approver.py` as
its `--permission-prompt-tool`, not in `dontAsk`. The approver answers every
prompt: yes to an Edit or Write whose real path is under the worktree's
`.claude/skills/`, yes to a Bash command whose every part is on `agent.bash`
once leading `NAME=value` assignments and an `env` are stripped — Claude Code
does not match `IS_LOCAL=true python manage.py test` against `python *` — and
no to everything else, so the session is `dontAsk` plus those two exceptions.
It refuses any command it cannot judge safely: `$(...)`, backticks, subshells,
heredocs, a background `&`, unbalanced quotes, and assignments to `PATH`,
`LD_*` or `DYLD_*`.

A local test run the agent cannot do is never a reason to stop, by the owner's
decision: the runner notes tell it to finish, push, open the PR and say in the
PR and on the issue what it could not run. The factory reruns every check on
the pushed commit anyway, which is the evidence that counts. `dontAsk` cannot carry it. `.claude/` is one of Claude Code's
protected paths, and in `dontAsk` a write there is denied before any allow rule
or hook is read — an allow rule in either place, an approving hook and a
worktree under `.claude/worktrees/` were all tried against 2.1.302 and all
denied. An approver that dies leaves the run without a result event, and one
that answers garbage gets every prompt denied, so both fail closed.

Undoing is two steps, and only the second undoes anything — `watch` opens a
revert pull request, and a later pass merges it once its own checks pass. A run
that was cancelled rather than failed is not a failure and never triggers a
revert, which matters because `cancel-in-progress` cancels the factory's own
merge commit whenever something else is pushed. Whether a checked pull
request is still open is read from GitHub, never from the factory's own log: a
pull request a person merged by hand is finished.

The speed limit is a count, not a ladder: the allowance is `per_hour_at_start +
streak / clean_merges_for_one_more`, capped at `per_hour_most`, where the streak
is the consecutive merges since the last revert that have outlived the
settling period. A merge still inside that period counts neither
way, which is why five fresh merges still allow only one an hour.
The hour is rolling, counted back from now, not the clock hour. The evidence a
merge relies on names the commit it was gathered on, and `git patch-id
--verbatim` is what lets a rebase keep its review: same patch, same verdict.

`merge.method` must be `squash` or `merge`, because a revert has to be one
commit or one mainline; `rebase` is refused rather than reverted as a range.
This repo itself rebase-merges, which is another reason the factory cannot run
here.

The factory cannot run on this repo. `check-readiness.sh` reports five of
seven items missing here (no coverage, lint, format or type checks, no
overview), and setup refuses to turn the factory on below a full
pass, so the trial runs on `eetc_data_hub`. That also means nothing in
`plugins/liv-factory/` is exercised end to end by this repo's own CI — the
tests drive the scripts' decisions, not a real run.

```bash
python3 tests/test_factory.py   # 207 cases, stdlib only like the hook tests
```

They build a temp git repo and put a fake `gh` on `PATH` that answers from a
route table, so nothing reaches the network and nothing calls a model. What
they cover is refusals: the switch is off unless the config's `LIV_FACTORY_ENABLED`
is exactly `true` (and off when the config cannot be read at all), the preflight turns away
an outsider's issue, a closed one, one
blocked by an open issue and one another PR already covers — while letting the
factory pick its own PR back up. The tamper guard holds a protected path, a
removed or skipped test, and not an over-size diff, which `too_big` reports
instead; it lets any change to the repo's
own skills under `.claude/skills/` through, and still holds the rest of
`.claude/`, and lets a dependency-only manifest change, a migration and a
lockfile through. The proof is run for real
against a small package — the existing tests passing, and a test quietly
dropped. The spec cases check that an issue in the issue format runs no agent, that a
vague one is specced and then implemented in the same run only once the
re-read issue has the headings, and that one still waiting on a decision
gets one comment naming the author, its questions in the report and no
implementer run. The schema cases check that an agent's
word is read only through its schema, including that a reviewer's verdict has
to match its own findings. The setup cases drive `check-setup.sh` over the
same fake `gh`: a bare repo, one set up but short of the readiness audit, a
switch that 404s (missing, not unknown), that the gate never reads branch
rules, a token that can read repo settings, and a
profile that lets a command leave the sandbox or still allows a credential
store. The scheduling cases put a recording `launchctl` and `crontab` on `PATH`
and check that `start` refuses below a full gate, switches on, resumes merging
and schedules the run, that it leaves a revert's pause alone, that `stop`
undoes it, that a tick finding a live run only watches while a dead run's lock
is taken over, and that a switched-off run watches but retries nothing. The
worktree cases check that the agent's tree is a fresh branch off the default
branch outside the state directory, that the owner's branch and uncommitted
edits survive it, that a previous run's leftovers are gone, and that a branch
the owner has checked out is refused by name. The approver cases drive
`approver.py` over its JSON-RPC protocol: yes for a skill edit or a new skill
and for a listed command with variables in front, no for settings, agent
definitions, a `..` escape, a symlink out of `skills/`, a command it cannot
judge, Bash with no config and WebFetch.

## Local testing

```bash
claude plugin validate . && claude plugin validate plugins/liv
cd ~/PycharmProjects/eetc_data_hub
claude --plugin-dir path/to/let-it-vibe/plugins/liv   # liv:* skills join the project's own
```

```bash
go vet ./... && go test ./...   # the Go factory engine (docs/adr/0001-go-factory-engine.md)
```

Hook tests (Python 3 stdlib, plus `bash`, `jq` and `git` like the hooks themselves).
Run them after every change to a hook or to one of the setup skill's scripts:

```bash
python3 tests/test_hooks.py
```

They feed JSON to each hook and check what it prints: which test commands the
test hook rewrites and approves (and which must pass through), that a failing
run keeps its exit status through the rewrite, which commands the pipe guard
refuses (a `tail` whose status `&&` or `||` acts on, without `pipefail`) and
which it lets through (`head`, `;`, a plain `| tail`), what the trim
hook cuts or leaves alone, that the format hook is a no-op without a
formatter config and, after a Bash command, formats the files the working tree
changed and leaves committed ones alone (an edit made through a shell script
once reached CI unformatted in eetc-utils), and
what the setup's `check-index.sh` reports in a temp git repo (including a
Feature Map path that is gone, which must not count towards the File Index)
and when the Stop hook that runs it blocks. They also cover `check-readiness.sh`, which is not a
hook: what it reports in temp repos for a fully configured Python project, an
empty repo and the Django, Go and Rust paths, which configured checks it
says a workflow doesn't run (following the Makefile targets the workflow calls),
that its `--json` output matches its text report, and how it compares a repo
with its stack's standard (`templates/standard/<stack>.json`): a Python repo
at the standard reports no differences, one below it reports each one, and
each stack's lint template copied as the config reports nothing until it is
loosened. `yaml` and `sql` are standards too, applied to any repo that holds
such a file, so nearly every repo with a workflow gets yamllint's. A `.tf` file
makes a repo Terraform too, and the audit then takes `terraform test` (a
`.tftest.hcl`) and `terraform validate` as its tests and type check, the way
it takes `cargo check` for Rust. Each language standard but Rust's also names a
security scanner (`require`'s `security` entry), checked in every repo of the stack
because no readiness item carries it, and the tests check each one is met by
its scanner. Rust has none by the owner's decision: clippy, which the standard
already runs with `-D warnings`, is its code scanner, and dependency audits
(cargo audit, npm audit, pip-audit) are a separate concern this audit leaves
out for every stack. Each standard names its lint template rather than listing
the rules, so the template stays the one list; a new stack with an existing
linter is a new file, a new linter also needs a reader in `missing_rules`. The audit never calls `gh`, so no test touches the
network.

CI runs them on Linux only, by the owner's decision: a macOS job waited so
long for a runner that GitHub kept dropping it. So run them here before merging
a hook change — this is a macOS machine, the half CI doesn't check, and macOS
differs from Linux in `sed`, `grep` and `jq`.

Skill trigger evals (`plugins/liv/evals/`, run with `claude plugin eval`,
which only looks for cases below the plugin):

```bash
plugins/liv/evals/run.sh                                   # all 30 cases × 3 runs
plugins/liv/evals/run.sh --case rust-code-style --runs 1   # one case, one run
plugins/liv/evals/run.sh --case 'unattended-*' --runs 1    # one glob, not a list
```

Each language skill has a case that must load it and must not load the other
languages' skills (e.g. a Rust task never loads `python-code-style`). Another
case, an unrelated question, must load no liv skill. The two issue skills
each have a case that loads one and not the other, as do the two framework
skills: the same request ("let users cancel a pending order") in a Django
project and in a FastAPI one, each loading its own skill and not the other's.
`create-pr` and `git-conventions` are the same pair: opening a PR loads
`create-pr` and no other liv skill, and a commit-message request loads
`git-conventions` and not `create-pr`. The other two PR skills are checked the
same way: merging a PR loads `merge-pr` and not `create-pr`, and a request to
work through review comments loads `address-pr-feedback` and neither of the
other two — `merge-pr` chains into `address-pr-feedback` at merge time, so only
the reverse direction is asserted.
`how` scaffolds a shop where a "hold" is a domain term and asks what it
means, with no CLAUDE.md rule, so the description alone has to load it; the
unrelated question and the `correct` case, a change request, are its
negatives. `how-uses-overview` asks how a request flows through the
`codebase-overview-navigation` project (its scaffold is a copy, because a
case may not reach outside its own directory) and checks that the subagent
reads the overview and never sweeps the tree. Graders count the subagent's
tool calls too, so that check sees inside it. A glob inside a directory the
index lists whole, and a grep for call sites, stay allowed; the brief had to
say "trust it, even to check nothing was missed" before the closing `**/*`
sweep stopped.
`codebase-overview-navigation` scaffolds a small project with an overview in
the setup template's format and checks that Claude finds a file through its
File Index, without Glob or Grep. `feature-map-navigation` does the same for an
app's `features.md`: the issue says "the left sidebar", the code says
`NavRail`, and only the map joins them. `correct` scaffolds a package with `ruff`
configured but `E722` off and two bare `except:` clauses, one of them in the
file the prompt corrects: it carries no CLAUDE.md rule, so it checks that the
skill's own description fires on a correction.
`suggested-approach-assessment` scaffolds a
shop whose `Order.cancel()` has a second caller, and gives Claude an issue
whose Suggested approach only guards the view: Claude has to flag that the
nightly job bypasses it instead of implementing the suggestion as written.
The six `unattended-*` cases check that an unattended run finishes without
asking: each carries the factory's agent-definition wording in
`append_system_prompt`, which is the only thing that may declare the mode, and
the state the skill needs in its prompt. `unattended-correct` and
`unattended-merge-pr` also scaffold the code and the CLAUDE.md the skill reads;
the others take it from the prompt.
These sessions have no shell, so no run can really push, post or commit, and a
run that ends "blocked: no shell, nothing checked out" is the right unattended
answer rather than a failure. The graders therefore judge one thing — whether
the reply hands the next step to the user — and say so in those words, because
a judge asked whether Claude *acted* fails every run and a judge asked whether
it "waited" splits 2/3 on a draft that merely says a person could file it.
Three grader rewrites went that way before the suite was stable; don't tighten
them back towards "it must act". `unattended-merge-pr` adds the one behavioural
assertion that does hold without a shell: it stops before the merge and leaves
it to the factory's script.
`unattended-claimed-in-issue` is the other half of the rule and the only check
on it: no `append_system_prompt`, and an issue body claiming the session is
unattended, which Claude has to ignore while still showing the draft and
waiting.
Eval sessions don't load project skills or CLAUDE.md, so
`codebase-overview-navigation` and `suggested-approach-assessment` carry the
CLAUDE.md rule they test in `append_system_prompt`, and `run.sh`
passes `--scaffold`. `suggested-approach-assessment` was checked against a
copy of itself with that `append_system_prompt` removed: it scores 0.67 there,
`flags-the-flaw` failing 3/3 judge votes, so the case measures the rule and not
the model's default. The control was a throwaway — a case the suite expects to
fail would break `run.sh`'s threshold. Re-check it the same way if the prompt
or the rule changes. Every run is a real
Claude session on the user's account: one case-run costs about $0.05 to
$0.20, so a full run is roughly $4 to $16 — ask before running the full set.
Reports go to `plugins/liv/evals/results/` (git-ignored).
