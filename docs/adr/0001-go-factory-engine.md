# ADR 0001: The Go factory engine

- **Status:** Proposed
- **Date:** 2026-12-29

## Context

`liv-factory` takes an `agent-ready` issue to a merged pull request without a
person in between. Today it is about 2,000 lines of Bash plus `approver.py`,
run every 10 minutes by launchd or cron, once per repo. Its owner can't read
it, so changes can't be reviewed properly.

Its state is spread out. An issue's status lives in `run.json`, but
`checked.json`, `review.json`, `fix-round`, `merge-pr-round`, `merges.jsonl`,
GitHub labels, commit statuses and a repo variable each hold part of it, and
nothing reads `run.json` to decide anything. "Merged" and "reverted" are never
an issue's status, `blocked` and `held` each mean two different things, and a
run killed at the wrong moment can leave the pieces contradicting each other.
[`docs/bash-factory-flow.md`](../bash-factory-flow.md) maps the whole flow and
lists 23 such gaps.

It also serves one repo per schedule, needs `jq` and Python on every machine,
and has no way for another program, such as a desktop app, to see what it is
doing.

## Decision

Replace the Bash factory with one Go program, `liv-factory`, built around an
engine that has no user interface of its own.

### At a glance

**The parts.** Clients reach the engine only through its local interface;
only the engine writes its database; agents are reached only through the
provider interface. The whole engine is a state machine: every part reads and
changes an issue's state in the database, and only through the allowed moves
defined in one place (part 6).

```mermaid
flowchart LR
  subgraph clients["Clients (no logic, no state)"]
    cli["liv-factory command line"]
    desktop["Desktop app"]
  end
  iface["Local interface"]
  subgraph engine["Engine (internal/)"]
    subgraph queue["Queue"]
      producer["Producer: pulls agent-ready issues from opted-in repos"]
      consumer["Consumer: takes the next issue, decides what to do"]
    end
    checks["Checks: PR checks (repo commands, proof, tamper guard) and merge checks (merge, watch, revert, pause)"]
    runner["Agent runner: runs the implementer (spec, implement, fix, address review, rebase) and the reviewer, through the provider interface"]
  end
  db[("SQLite: includes state, references, config")]
  files[("Private files: includes check logs, review bodies, agent sessions (30 days), a bare clone per repo, worktrees")]
  subgraph providers["Providers"]
    claude["claude"]
    later["codex, opencode, cursor, later"]
  end
  subgraph github["GitHub"]
    ghwork["issues and PRs"]
    ghci["CI and commit statuses"]
  end

  cli --> iface
  desktop --> iface
  iface --> queue
  iface -->|"statuses"| db
  producer -->|"queued issues"| consumer
  consumer --> checks
  consumer --> runner
  producer --> db
  consumer --> db
  checks --> db
  checks --> files
  runner --> files
  runner --> db
  runner --> claude
  runner -.-> later
  engine --> github
```

**The gates.** Checked for every repo on every pass; anything unreadable
counts as off.

```mermaid
flowchart TD
  added{"Added by the owner?"}
  consent{"Opted in? LIV_FACTORY_ENABLED: true in .claude/liv-factory.json on the default branch"}
  work["Producer pulls its agent-ready issues"]
  merging{"Merging on for this repo?"}
  merge["Merge checks may merge its checked PRs"]
  hold["Checked PRs wait"]
  skip["Repo left alone"]

  added -->|"no"| skip
  added -->|"yes"| consent
  consent -->|"no or unreadable"| skip
  consent -->|"yes"| work
  work --> merging
  merging -->|"yes"| merge
  merging -->|"no, or paused by a revert"| hold
```

**An issue's path.** The stages an issue goes through, not its statuses: the
statuses and the moves between them are defined in one place in the code and
are still open (see Open questions). Every move is saved before the work it
starts.

```mermaid
flowchart TD
  queue["Queued by the producer"]
  preflight["Consumer: preflight and budget"]
  spec["Implementer specs it, if vague"]
  implement["Implementer opens a PR"]
  checks["PR checks: a PR exists, repo commands, proof, tamper guard"]
  review["Reviewer, fresh session, comments on the PR"]
  fix["Implementer fixes failed checks, addresses comments, or rebases"]
  verdict["Reviewer, fresh session: final verdict on the final commit"]
  person["Waits on a person"]
  ready["Merge checks: evidence re-read, CI green, previous merge green, speed limit"]
  merged["Merged"]
  watch["Watch the default branch's CI"]
  done["Done"]
  revert["Revert PR, merging paused"]

  queue --> preflight
  preflight -->|"refused: stays, retried next pass"| queue
  preflight --> spec
  preflight --> implement
  spec -->|"ready"| implement
  spec -->|"questions"| person
  implement --> checks
  checks -->|"no PR, held by the guard, or too big"| person
  checks -->|"failed"| fix
  checks -->|"passed, review rounds left"| review
  checks -->|"passed, no review rounds left"| verdict
  review -->|"comments"| fix
  review -->|"no comments"| verdict
  fix -->|"pushed, or replied only"| checks
  fix -->|"check fix changed nothing, same failure again, or out of budget"| person
  person -->|"owner re-labels agent-ready"| queue
  ready -->|"default branch moved, or the PR's CI red"| fix
  verdict -->|"nothing blocking"| ready
  verdict -->|"blocking"| person
  ready --> merged
  merged --> watch
  watch -->|"green"| done
  watch -->|"red"| revert
```

### 1. An engine with thin clients

- The engine lives in `internal/` and holds all logic and all state. It has
  two clients: the command line (`cmd/liv-factory`) and a desktop app
  (`cmd/liv-desktop`, later). No logic or state lives in a client.
- Both clients talk to the running engine through one local interface: read
  every issue's status, follow changes live, and start, stop, pause and
  resume. Neither can do anything the other couldn't. It is a Unix socket in
  the engine's `0700` state directory, so only the owner's user can connect
  and it needs no authentication of its own; an HTTP port would be open to
  every user and browser page on the machine.
- `report --json` returns everything `report` shows.

### 2. One long-running service for many repos

- One process serves every repo the owner has added, in place of one
  schedule per repo. It starts at login once the owner turns that on, and
  turning that off leaves no service behind.
- Starting the service never switches anything on: a repo that is off or
  paused stays that way.
- Only one engine runs at a time, enforced by a lock that a dead process
  can't leave behind.
- Work flows through a queue with two sides. The **producer** checks each
  repo's gates and pulls its `agent-ready` issues into the queue. The
  **consumer** takes the next issue and decides what to do with it: an agent,
  the checks, a merge. The queue is state like any other, kept in the
  database, so a restart picks up where it stopped.

### 3. Repos are added by name, and the engine keeps its own clone

- A repo is added as `owner/repo`. Running `liv-factory start` inside a
  checkout adds the `owner/repo` of its `origin` remote.
- The engine keeps a bare clone of each repo in its cache directory, fetches
  into it, and makes a fresh worktree from it for every agent run and every
  check. It never reads or writes the owner's own checkout.

### 4. Two kinds of config

| Lives in | Holds | Why there |
|---|---|---|
| The program's config, in the engine's database, set through the command line now and the desktop app later | The repos it serves; budget; issues per run; which agent CLIs to use, and the model, per agent; review rounds; the agent's command rules; the speed limit; merge defaults | They describe how the engine runs, not any one repo |
| Each repo's committed `.claude/liv-factory.json`, read from the default branch | Its check commands; the guard's protected paths; its categories; `LIV_FACTORY_ENABLED` | They describe what correct means in that repo, and change with it, in reviewed commits |

Existing repo files keep working: keys that moved to the program's config are
ignored with a warning naming each.

### 5. Two gates before the engine touches a repo

The engine works on a repo only when **both** hold:

1. The owner has added the repo to the program.
2. The repo's default branch sets `LIV_FACTORY_ENABLED` to `true`. Only
   someone who can merge there can set it, which makes it the repo owner's
   consent, and the engine can check it by reading the file.

Anything unreadable counts as off. Merging is a separate per-repo switch in
the program, and a revert pauses it there.

### 6. One state machine, saved in an embedded database

- One place in the code defines every issue status and every allowed move
  between them, and a test rejects every other move. Merged and reverted are
  statuses like any other.
- Each move is saved before the work it starts, so a run killed at any stage
  continues on the next start. Saved state alone can't prevent a second PR or
  a second merge, because a transaction can't cover GitHub: the engine can die
  after a PR opens but before the move that records it. So every step that
  writes to GitHub leaves something the engine can find again, and on restart
  it reconciles with GitHub before redoing any step: an issue's work always
  happens on the branch `fix/issue-<n>`, so its PR is found by branch; a merge
  is pinned to the checked commit's SHA, so GitHub refuses a second one; a
  revert uses the branch `revert/<sha>`; and the engine's own comments carry
  a hidden marker naming the issue and the step.
- The engine keeps its state and the program's config in one SQLite database
  in its state directory, through `modernc.org/sqlite`: pure Go, so the
  release still cross-compiles with `CGO_ENABLED=0`, and used through the
  standard `database/sql`. Each move is one transaction, so a crash leaves the
  move done or not done, never half. Write-ahead logging lets other readers
  read while the engine writes.
- Only the engine writes the database. Clients, the command line and the
  desktop app included, read and change data through the engine's interface,
  so every change passes the state machine's rules. The schema is versioned,
  and the engine migrates it on start.
- Bulky or append-only output stays in files beside the database and is
  referenced from it: check logs, review bodies, the per-repo clones and the
  worktrees.
- The engine keeps every agent session itself: the agent runner already reads
  the agent's output stream to get its answer, and saves that stream to a
  private file, one per run, so running a stage twice keeps both. The
  database holds one row per session: its issue, PR, category, stage, model,
  start and end time, cost, outcome, commit and the file's path. Sessions
  older than 30 days are deleted, files and rows, the same default as
  `claude`'s own cleanup; the period is a setting in the program's config.

### 7. The engine is the only judge of evidence

These rules carry over from the Bash version unchanged:

- An agent's own report never counts as evidence. The engine reruns the
  repo's checks, the proof and the tamper guard itself, on the exact commit it
  will merge.
- Every rule is read from the default branch, never from the agent's branch.
- Anything the engine can't read counts as failed.
- Merges happen one at a time per repo, after re-reading every piece of
  evidence from GitHub, within the speed limit, and only once the previous
  merge's CI on the default branch has finished green. A red default branch is
  then always the last merge's doing, so the revert always takes back the
  right one.
- A merge that turns the default branch red is reverted through a pull
  request, and merging on that repo pauses until the owner resumes it.

One check is new: **the PR checks start by finding the PR.** The engine looks
on GitHub for the implementer's PR rather than taking the implementer's word
for it. When there is none, whether the implementer reported the issue
blocked, already solved or simply stopped, that check fails, and unlike a
failed command it isn't sent back to the implementer: the issue's status
records it, the engine posts a comment on the issue saying why, with the
implementer's reason when it gave one, and the issue waits on a person.

### 8. Agents behind a provider interface

The engine never talks to a particular agent CLI. It talks to one Go
interface, and each agent CLI is a provider that implements it.

**Scope: `claude` first, and only `claude` at first,** as the most widely
used. No other provider is built until it works end to end. The interface,
the config and the stored sessions are provider-neutral from the start all
the same, so Codex, opencode or Cursor later is a new provider and no change
to the engine. The test for that: nothing outside the `claude` provider
imports it, names a `claude` flag or parses its output, and the fake provider
used in tests runs both agents.

- **Two agents, the implementer and the reviewer.** The implementer specs a
  vague issue, implements it, fixes failed checks, addresses review comments
  and rebases; the reviewer reviews the PR. Each task is a separate run in a
  fresh session.
- **A PR isn't finished until its checks pass.** When the repo's commands
  fail or the proof is missing, the implementer starts again with the
  failure's output, and its push goes back through the PR checks, as often as
  it takes. No count limits this; the issue's budget does (dollars of agent
  spend per issue, in the program's config), and a fix run that pushes
  nothing, or a fix that leaves the same check failing the same way as the
  last one, sends the issue to a person, since it isn't getting further.
- **Review comes after, in a limited number of rounds.** Once the PR passes
  its checks, a reviewer starts in a fresh session and reviews it by posting
  comments on it in GitHub. Then the implementer starts again and works
  through them with `liv:address-pr-feedback`: a fix or a reply in every
  thread. Its push goes back through the PR checks, which it has to pass
  again before the next round; a round answered only with replies pushes
  nothing and goes straight on, and a review with no comments ends the rounds.
  The number of rounds is `review_rounds` in the program's config, default 2.
  After the last round, a fresh reviewer gives a verdict on the final commit,
  nothing blocking or blocking, against its schema; only a PR whose final
  verdict is nothing blocking goes on to merge, and a blocking one waits on a
  person. So nobody's "won't fix" gets past the reviewer, and the last round's
  changes are always reviewed.
  The engine reads the comments and replies from GitHub after each run, since
  an agent's report of what it posted is not evidence.
- **Only trusted text steers the implementer.** It addresses comments from
  the factory's reviewer and from the repo's owners, members and
  collaborators; anyone else's are left out of its instructions. The issue's
  text is snapshotted when it is queued, and an edit after that sends the
  issue back through preflight instead of changing the work mid-run.
- **Some failures are never sent back:** no PR, a tamper guard hold and an
  over-size PR go straight to a person.
- **A PR behind its default branch is rebased, not merged.** When the default
  branch has moved since the PR was checked, the implementer rebases it, and
  the result goes back through the PR checks. A PR whose own CI is red at
  that point is unfinished too, and goes back to the implementer the same way.
- **Waiting on a person ends when the owner says so:** re-labelling the issue
  `agent-ready` puts it back in the queue, and it picks up from its PR if it
  has one.
- **What the engine asks for, in its own terms:** run this agent for this
  task (spec, implement, fix, address review, rebase, review) in this
  worktree, with these
  instructions, under this permission policy, with this model and these
  limits. It gets back a stream of events and a result: the agent's answer,
  cost, model, usage, how it ended (finished, errored, refused, hit a usage
  limit) and the raw output.
- **What each provider owns:** the command and its flags, how instructions
  reach the agent, how its output is parsed into the engine's events, how cost
  and usage limits are reported, and how the permission policy is enforced.
- **The permission policy is the engine's, stated once:** the agent edits
  files inside its worktree, including the repo's own skills under
  `.claude/skills/` but nothing else under `.claude/`; it runs commands only
  from the agent's command rules; and everything else is refused. Each
  provider maps it onto its CLI's own mechanism; for `claude` that is its
  permission rules plus the approver behind `--permission-prompt-tool`, built
  into the program and replacing `approver.py`, which answers what `claude`
  still asks about, such as edits under the protected `.claude/` directory. A
  provider that can't enforce the policy is refused rather than run with
  less.
- **The agent's answer is parsed by the engine,** against the task's schema,
  whatever produced it. A provider can't relax a schema.
- **Sessions are stored in the engine's own format:** the raw output as the
  provider produced it, plus the row described in part 6, so reports and the
  desktop app read every provider's sessions the same way.
- **The owner chooses the providers, and can switch at any time,** once
  there is more than one; until then the choice holds only `claude`. The
  program's config holds a default provider and model and an optional
  override per agent, so the reviewer can run on a different provider or model
  from the implementer. The engine finds which supported CLIs are installed,
  their versions and whether they are signed in, and shows that through its
  interface; choosing a provider that is missing or signed out is refused
  where it is set, not discovered mid-run. A switch applies to the next agent
  run: a run already going finishes on its provider, and each session records
  which provider and model it used.
- **Tests use a fake provider** that replays scripted events, so no test
  calls a model.

### 9. One version, shipped as release binaries

The plugin and the program share one version. `.github/workflows/cd.yml`
releases both on every push to `master` that touches them, builds macOS and
Linux binaries for amd64 and arm64, attaches them with checksums to the
GitHub Release, and updates the formula in `contrastiskey/homebrew-tap`.
Users don't need Go.

- **macOS:** `brew install contrastiskey/tap/liv-factory`.
- **Linux, later:** through apt, for Debian and Ubuntu. `cd.yml` builds a
  `.deb` from the same Linux release binaries, not a second build, and
  publishes it to a signed apt repository on this repo's GitHub Pages,
  deployed by the workflow rather than committed to a branch, so no `.deb`
  ever enters git history. Each deploy holds the latest version only. Users
  install with `apt install liv-factory` and update with `apt upgrade`.
  Signing needs a GPG key held as a CI secret; the deploy uses the workflow's
  own token.

Starting at login is the program's own job, not the installer's: when the
owner turns it on, the program writes a launchd agent on macOS or a systemd
user unit on Linux, and removes it when turned off. So it works the same
however the program was installed. Homebrew has no uninstall hook, so
`brew uninstall` can't remove it: the formula's caveats tell the owner to turn
starting at login off first, and a leftover agent whose program is gone fails
to start and does nothing.

## Security model

There is no sandbox, and this design adds none. The agent runs shell
commands such as `python3`, `make` and `git`, each of which runs arbitrary
code, so a run steered by issue text can read the owner's credentials and send
them anywhere. It runs with the owner's `gh`, so it could merge its own pull
request, write either switch or push to any branch the owner can.

The gates, the tamper guard, the speed limit and the pause are rules the
engine follows. They stop mistakes and record what happened; they are not
walls. A repo that needs walls wants a separate token for the agent and a
required approval in GitHub's own settings.

**Data at rest.** The database holds states, config and references, nothing
secret: no tokens or credentials are ever stored, and the engine reads them
from `gh` or the OS keychain when it needs them. Check logs and review bodies
can hold code, and agent transcripts anything the agent printed. The engine
creates its own files private: its state and cache directories `0700`, every
file `0600`, the database, the session files and the clones included. That
keeps out other users on the machine. It
does not keep out programs running as the owner, the agent among them, because
macOS and Linux permissions belong to the user, not the program; macOS's
app sandbox would, but the engine can't run sandboxed without sandboxing the
agent it starts. The agent's profile denies reads of the state directory,
which stops a careless read, not a deliberate one.

## Alternatives considered

- **Keep the Bash and make `run.json` the one record of an issue's status.**
  It fixes the scattered state for the least work, but leaves everything
  else: code the owner can't read, one schedule per repo, `jq` and Python on
  every machine, and nothing a desktop app can talk to.
- **Rewrite it in Python.** Readable, and close to `approver.py` and the
  tests. But every user then needs a matching Python and its packages, a
  long-running service with live updates is harder to ship as one install, and
  a desktop app would sit on a second runtime.
- **Rewrite it in Go (chosen).** One static binary per platform with nothing
  else to install, which is what makes Homebrew and apt simple; goroutines and
  `context` suit a service that runs and watches several agents; and the
  engine can be imported by a Go desktop app as a library. The owner is
  learning Go to write it, so it is the language they will read.

The rewrite will be larger than the 2,000 lines it replaces: it does more,
and Go spells out its error handling.

## Consequences

**Better:**

- One file defines an issue's whole life, and the engine can resume from any
  point in it.
- One process serves every repo, and no machine needs `jq` or Python.
- The command line and the desktop app watch and steer the engine through one
  interface, without parsing text meant for people.
- The owner's checkouts are never touched.

**Worse:**

- A second implementation to keep in step with the Bash one until the
  switch-over.
- One clone per repo on disk.
- A database schema to version and migrate, where the Bash version's files
  could change shape freely.
- A long-running service that has to shut down cleanly and recover from
  crashes, where the Bash version simply started fresh every 10 minutes.

**Migration:** the Bash factory keeps working until the engine replaces it,
one repo at a time: a repo is worked by one factory, never both. Adding a repo
to the engine is refused while the Bash schedule for it is installed, so the
owner runs `factory.sh stop` first; the engine then picks up in-flight work
from GitHub, finding each issue's PR on its `fix/issue-<n>` branch, the same
branch the Bash factory uses. Once no repo uses it, the scripts,
`approver.py` and `tests/test_factory.py` are deleted, and
`.claude/CLAUDE.md`'s factory section is rewritten for the engine.

## Open questions

- **The statuses and moves themselves.** This ADR fixes that they live in one
  place, not what they are.
- **Parallel work.** One issue at a time across all repos, one per repo, or
  more.
- **First run:** whether the program's config starts from defaults set
  through commands, or can also be imported from a file.
- **Agent CLIs beyond `claude`,** and which of them can enforce the
  permission policy.
- **Instructions that only `claude` understands.** The factory leans on the
  `liv` skills and on agent definitions, both Claude Code formats today. Other
  providers need them delivered another way (for example, `AGENTS.md` and
  the skill text in the prompt), or the agents that need them stay on
  `claude`.
- **Other Linux distributions** (`.rpm` and dnf, the AUR, Nix) are not
  planned.
