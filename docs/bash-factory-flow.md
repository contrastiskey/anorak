# How the Bash liv-factory works

The life of one `agent-ready` issue and its PR, from the queue to a merge or a
revert, as the Bash scripts in `plugins/liv-factory/scripts/` do it today.
Written as raw material for the Go engine in
[ADR 0001](adr/0001-go-factory-engine.md): every status, every move and what
causes it. Read from the code and `tests/test_factory.py`
on 2026-12-28. Places where `.claude/CLAUDE.md` and the code disagree are
marked **[DOC≠CODE]**.

## The flow at a glance

Each box is a step and each labelled arrow is what causes the move. Only the
rounded boxes in the first diagram, the five `run.json` states, are recorded
per issue; every other box is a situation with no name in the code. Section 2
describes each step.

### Queue to checked

```mermaid
flowchart TD
  tick["Every 10 min: run"]
  queue["Queue"]
  preflight["Budget + preflight"]
  turned_away["Turned away"]
  has_pr["Own PR exists?"]
  spec["Spec agent"]
  implementer["Implementer agent"]
  verify["Verify PR"]
  repo_checks["Repo checks"]
  proof["Proof"]
  fix_round["Fix round"]
  guard["Tamper guard"]
  review["Review"]
  too_big["Too big?"]
  s_checked(["checked"])
  s_failed(["failed"])
  s_held(["held"])
  s_blocked(["blocked"])
  s_ncn(["no_change_needed"])
  tick -->|"switch on"| queue
  queue --> preflight
  preflight -->|"refused"| turned_away
  preflight -->|"ok"| has_pr
  has_pr -->|"yes: resume"| verify
  has_pr -->|"no, vague"| spec
  has_pr -->|"no, specified"| implementer
  spec -->|"ready + headings"| implementer
  spec -->|"questions or bad answer"| s_blocked
  implementer -->|"implemented / deviated"| verify
  implementer -->|"no_change_needed"| s_ncn
  implementer -->|"blocked or bad answer"| s_blocked
  verify -->|"ok"| repo_checks
  verify -->|"didn't verify"| s_blocked
  repo_checks -->|"pass"| proof
  repo_checks -->|"fail after repair"| s_failed
  proof -->|"proved"| guard
  proof -->|"no proof"| fix_round
  proof -->|"no proof, round used"| s_failed
  fix_round -->|"checks again"| verify
  guard -->|"clean"| review
  guard -->|"held (red)"| s_held
  review -->|"nothing blocking"| too_big
  review -->|"blocking"| fix_round
  review -->|"blocking, round used"| s_blocked
  review -->|"bad verdict or not posted"| s_failed
  too_big -->|"too big (green)"| s_held
  too_big -->|"fits"| s_checked
  classDef ok fill:#1f4d2e,stroke:#3fb950,color:#fff
  classDef bad fill:#5c1f1f,stroke:#f85149,color:#fff
  classDef warn fill:#4d3b12,stroke:#d29922,color:#fff
  classDef info fill:#1c3350,stroke:#58a6ff,color:#fff
  class s_checked ok
  class s_failed bad
  class s_held,s_blocked warn
  class s_ncn info
```

### Merge and watch

```mermaid
flowchart TD
  retry["Retry checked PRs"]
  s_checked(["checked"])
  ready["merge.sh ready"]
  merge_pr["merge-pr round"]
  to_checks["All checks again"]
  merge["merge.sh merge"]
  merged["merged"]
  watch["watch"]
  done["Green: done"]
  person["Cancelled or unclear"]
  pause["Pause merging"]
  revert["Revert PR opened"]
  landed["Revert landed"]
  retry -->|"PR still open"| ready
  s_checked --> ready
  ready -->|"ready, round done"| merge
  ready -->|"base moved or round not run"| merge_pr
  merge --> merged
  merged --> watch
  watch -->|"green"| done
  watch -->|"unknown"| person
  watch -->|"red"| pause
  pause --> revert
  revert -->|"revert's CI green"| landed
  merge_pr -->|"then"| to_checks
  to_checks -->|"passed again"| s_checked
  classDef ok fill:#1f4d2e,stroke:#3fb950,color:#fff
  classDef bad fill:#5c1f1f,stroke:#f85149,color:#fff
  classDef warn fill:#4d3b12,stroke:#d29922,color:#fff
  classDef info fill:#1c3350,stroke:#58a6ff,color:#fff
  class s_checked,merged,done ok
  class pause,revert bad
  class to_checks info
```

## 1. Who does what

- **`factory.sh`** runs everything. It holds the lock, reads the config,
  picks issues, checks the budget, runs each agent stage, records each
  issue's state and writes the report. The checking (`check_and_review`) and
  the hand-off to merging (`merge_checked`) live here too.
- **`checks.sh`** is a helper library:
  - it verifies the PR;
  - runs the repo's checks;
  - runs the proof and the tamper guard;
  - checks the size;
  - reads GitHub CI;
  - sets the commit status;
  - reads the config.
- **`merge.sh`** is the only code that writes to the default branch. Its
  commands are `ready`, `merge`, `watch` (which opens and lands reverts),
  `pause`, `resume` and `limit`.
- **`run-agent.sh`** is the only place a model is called. It returns the
  agent's last message. Its exit code is 0 for finished, 2 for bad usage, 3
  for errored or refused, and 4 for a usage limit.
- **`approver.py`** answers the agent's permission prompts. It holds no
  state.
- **`check-setup.sh`** is the gate. Each row is `pass`, `missing` or
  `unknown`, and `start` requires a full pass.

**The schedule.** `factory.sh start` checks the gate, checks that the switch
is on, turns merging on (unless a revert paused it on this machine), and
installs a job that runs `factory.sh run` every 10 minutes: launchd on macOS,
cron elsewhere. `stop` removes the job.

**One run, in order:**

1. **Lock.** A lock directory holds the run's process id. If another run
   holds it, this run only runs `watch` and exits. If that process is dead,
   the lock is taken over.
2. **Rules from the default branch.** It fetches the default branch and
   copies the config, the agent definitions and the agent profile from there
   into `trusted/`. Any failure ends the run.
3. **`watch`**, the revert check, runs before either switch is read.
4. **The switch.** If `LIV_FACTORY_ENABLED` isn't exactly `true`, the run
   stops here.
5. **Retry** PRs that earlier runs checked but didn't merge.
6. **The queue.** At most `limits.issues_per_run` issues (default 3).

**The two switches:**

| Switch | Lives in | Written by |
|---|---|---|
| `LIV_FACTORY_ENABLED` | `.claude/liv-factory.json` | A person, through a merged commit |
| `LIV_FACTORY_MERGING_ENABLED` | A GitHub repo variable, plus a local `merging-paused` file that overrides it | `pause` after a revert, `resume` from `start`, and setup |

**[DOC≠CODE]** `start`, `status` and `report` read the config from the
owner's working tree, not from the default branch. Only `run` uses the copy
from the default branch.

## 2. The life of one issue

### Entering the queue

The queue is the open issues labelled `agent-ready`, oldest first. With
`run --issue N` the queue is skipped and the label isn't needed.

**Preflight** turns an issue away if:

- it can't be read, or isn't open;
- it's a PR;
- its author isn't an owner, member or collaborator;
- it has no category label that the config knows (with several, the
  strictest wins: feature, security, bug, performance, maintenance);
- its body says it's blocked by, or depends on, an open issue;
- someone else's open PR already covers it. The factory's own PR is on
  branch `fix/issue-<n>`, and that one passes.

A turned-away issue keeps its label, and **nothing is recorded**: it only
shows in the log, and preflight looks at it again next run. The same goes
for an issue skipped because the budget ran out. The per-issue budget counts
only today, so it resets every day.

### Already has a PR?

If the factory's own PR exists, the issue skips straight to the checks.
That's how an interrupted run picks up where it left off. **[DOC≠CODE]**
`--dry-run` doesn't protect this path, so a dry run does real checks and runs
real agents here.

### Speccing a vague issue

If the issue body lacks `## Problem` or `## Acceptance criteria`, a spec
agent runs first. Its answer is `ready`, `needs_decision` or `blocked`.

| Spec result | What happens |
|---|---|
| `ready`, and the re-read issue has both headings | The implementer runs in the same run |
| `ready`, but the headings are still missing | State `blocked`, no comment |
| `needs_decision` or `blocked` | One comment on the issue, mentioning the author, with the questions. State `blocked`, with the questions saved in `run.json` |
| Answer has the wrong shape | State `blocked`, no comment |
| Usage limit | The queue stops and the issue keeps its label |
| Worktree failed, or the issue can't be read | Nothing recorded, the label stays |

### The implementer

The implementer works in a fresh worktree from the default branch, on branch
`fix/issue-<n>`. Its answer is `implemented`, `deviated`,
`no_change_needed` or `blocked`.

| Implementer result | What happens |
|---|---|
| `implemented` or `deviated` | Its PR goes on to the checks |
| `no_change_needed` or `blocked` | A comment on the issue. The outcome string is copied as the state |
| Wrong shape, or the agent errored | State `blocked`, no comment |
| Usage limit | The queue stops |

### The checks, step by step

1. **Verify the PR.** It must be open, not a draft, on the right branch, and
   link the issue. If not: state `blocked`, and no commit status is set.
2. **Commit status `pending`.** A worktree is made at exactly the PR's head
   commit. If the head moved meanwhile, the run gives up on the issue and the
   `pending` status is left behind.
3. **The repo's checks:** tests, lint, format and types (and smoke, if
   configured). If they fail, there is one repair round, then they run again.
   If they still fail: status `failure`, state `failed`.
4. **The proof:**
   - a bug or security fix: the changed test fails on the base commit (with
     an assertion, not an import error) and passes on the PR;
   - maintenance or a feature: no tests removed or skipped, and the suite
     passes;
   - performance: a benchmark.

   If the proof fails, the PR gets one round back (below). If it already had
   its round: status `failure`, state `failed`.
5. **The tamper guard.** It holds an empty diff, a change to a protected
   path, or removed or skipped tests. The repo's own `.claude/skills/` is
   always allowed, and a manifest change that touches only dependencies is
   let through. Result: status `failure`, state `held`. The guard never sends
   a PR back, because these are a person's call.
6. **The review.** If the diff's fingerprint (`patch_id`) matches the saved
   review, that review is reused. Otherwise the reviewer runs and its review
   is posted on the PR. `review.json` is saved **only after** the post
   works.
   - A review with the wrong shape, or one that can't be posted: status
     `failure`, state `failed`.
7. **A blocking review** gets one round back. If it already had its round:
   status **`success`** (the checks passed, and the findings wait on a
   person), state `blocked`.
8. **Too big.** More than `limits.changed_files` (default 20) or
   `limits.changed_lines` (default 2000): `checked.json` is deleted, status
   `success`, state `held`. A person merges it.
9. **Otherwise:** status `success`, state `checked`, and `checked.json` is
   written.

### The one round back (`send_back`)

Each PR gets one round for a failed proof or a blocking review, shared
between the two. The PR number is written to `fix-round` **before** the
round runs, then the checks run again from the top.

**[DOC≠CODE]** Nothing detects "the round pushed nothing". The whole set of
checks simply runs again. The repair round in step 3 has no marker at all, so
re-running the checks allows another repair.

### Back in the queue

| Result of the issue's work | Then |
|---|---|
| Checked | Try to merge, then remove the label |
| Left unmerged, with an outcome recorded | Remove the label |
| Usage limit | Stop the queue. The label stays |
| Couldn't run | Nothing recorded. The label stays |

### The merge-pr round and merge readiness

If `merge.sh ready` passes and the merge-pr round has already run for this
PR, it merges. Otherwise a `liv:merge-pr` round runs (a rebase plus the
review feedback), but only when nothing blocks the merge or the only thing
blocking it is "the default branch moved". The PR number goes into
`merge-pr-round` **after** that round. Then all the checks run again. If the
round pushed, CI is still running on the new head, so the merge waits for a
later run.

**What `ready` requires:**

- `checked.json` with a proof, and `review.json` saying `nothing_blocking`
  with a `patch_id`;
- the PR still verifies, and its head is the commit that was checked;
- `merge.method` is `squash` or `merge`;
- merging is switched on;
- the PR's own CI is green on that head;
- there's room under the speed limit;
- the default branch hasn't moved since the checks.

That last check compares against the merge-base, so **any PR that's behind
the default branch fails it at once**, and that's what triggers the rebase
round.

### The merge

`merge.sh merge` re-checks `ready`, then asks GitHub to merge at exactly the
checked head commit. On success it adds a `merged` event to `merges.jsonl`.
If GitHub refuses, nothing is recorded.

### The speed limit

The allowance per rolling hour is
`per_hour_at_start + streak ÷ clean_merges_for_one_more`, capped at
`per_hour_most` (defaults 1, 5 and 5). The streak counts merges since the
last revert that have outlived their category's settling period (24 hours
when the category isn't listed). A merge still inside that period counts
neither way.

### Watch, revert and pause

`watch` only ever looks at the **last** merge:

- **Its CI is green:** done.
- **Still running:** wait.
- **Cancelled or unclear:** don't revert. A person decides.
- **Red:** revert:
  1. Pause merging first: the local marker, the repo variable set to
     `false`, and a `paused` event.
  2. Run `git revert` and open a revert PR.
  3. Add a `reverted` event.
  4. Merge the revert PR once its own CI is green, then add
     `revert_landed`.

A revert doesn't touch the issue, `run.json` or `checked.json`. Only the
owner's `resume` (through `start`) turns merging back on.

### The retry of checked but unmerged PRs

For each saved `checked.json`: if the PR is still open on GitHub, try to
merge it again. Otherwise it's finished, merged by the factory or by hand,
or closed, so the file is deleted. The retry isn't counted against the
budget.

## 3. Where state lives today

The state directory is `~/.local/state/liv-factory/<owner>-<repo>/`:

| File | What it holds | Does any decision read it? |
|---|---|---|
| `run.lock/pid` | The running process's id | Yes, the lock |
| `trusted/` | Config, agent definitions and profile copied from the default branch | Yes, everything during a run |
| `usage.jsonl` | Spend per day, per issue and per stage | Yes, the budget |
| `merges.jsonl` | Events: `merged`, `reverted`, `revert_landed`, `paused`, `resumed` | Only `merged` and `reverted`. The other three are never read |
| `merging-paused` | The reason for the pause | Yes |
| `factory.log` | The scheduler's output, timestamped | No, people read it |
| `issues/<n>/run.json` | `state`, `category`, `detail`, `pr`, `usd` (today only), `questions` | **No**, only the report |
| `issues/<n>/checked.json` | `pr`, `head`, `base_sha`, `merge_base`, `proof`, `patch_id`, `category` | Yes, the retry, `ready` and `merge` |
| `issues/<n>/review.json` | The verdict plus `patch_id` | Yes, reusing the review and `ready` |
| `issues/<n>/fix-round` | A PR number | Yes, `send_back` |
| `issues/<n>/merge-pr-round` | A PR number | Yes, `merge_checked` |
| `outcome.json`, `spec.json`, `original-body.md`, prompts, logs, comment bodies | Records | No |

**On GitHub:**

- **Labels.** The factory only removes `agent-ready`. It never adds a label.
- **Comments.** On the issue: the spec's comment, and the implementer's
  `no_change_needed` or `blocked` comment. On the PR: every review.
- **Commit status** `liv-factory/checks`:
  - `pending`: the checks are running.
  - `failure`: the checks, proof, guard or review failed.
  - `success`: checked, or too big, or a blocking review.
- **The repo variable** `LIV_FACTORY_MERGING_ENABLED`.

**Elsewhere:** the agents' worktrees under `~/.cache/liv-factory/`, the refs
`refs/liv-factory/pr-<n>`, the branches `fix/issue-<n>` and `revert/<sha>`,
and the launchd or cron job.

## 4. Every status string

**`run.json` `state`:**

| State | Set when |
|---|---|
| `checked` | Everything passed |
| `failed` | Checks failed after the repair; no proof after the round back; the review had the wrong shape or couldn't be posted |
| `held` | The tamper guard (red status), **or** too big (green status) |
| `blocked` | Seven different causes. Waiting on a person: the spec's questions, the implementer said `blocked`, a blocking review after the round back. A machine failure: the spec had the wrong shape, the spec said `ready` without the headings, the implementer had the wrong shape or errored, the PR didn't verify |
| `no_change_needed` | Copied from the implementer |

**Agents' answers:**

- spec: `ready`, `needs_decision`, `blocked`;
- implementer: `implemented`, `deviated`, `no_change_needed`, `blocked`;
- reviewer: `nothing_blocking` or `blocked`, with each finding `blocking` or
  `note`.

**Other strings:**

- **CI results:** `none`, `pending`, `broken`, `green`, `unknown`.
- **`merges.jsonl` events:** `merged`, `reverted`, `revert_landed`,
  `paused`, `resumed`.
- **Commit statuses:** `pending`, `success`, `failure`.

**Never recorded per issue:** merged, reverted, turned away by preflight,
skipped over budget, couldn't run, hit a usage limit. These exist only in
the log, in `merges.jsonl`, or on GitHub.

## 5. What a single state machine will have to settle

1. **"Merged" is never a state.** `run.json` still says `checked` after a
   merge. The truth is spread over `merges.jsonl`, GitHub, and a
   `checked.json` that lingers until the next run.
2. **"Reverted" isn't recorded per issue.** The `reverted` event is written
   when the revert PR **opens**, not when it lands. A revert PR closed
   without merging counts as landed.
3. **A revert that fails repeats.** If the revert itself fails, a `paused`
   event is written but no `reverted` one, so every run tries again.
4. **`watch` only follows the last merge.** A second merge hides the first.
   **[DOC≠CODE]** The docs say "green before, red after". The code only
   checks that the merge commit is red. The `before` field is recorded but
   never read.
5. **`checked.json` can contradict `run.json`.** A later failure leaves
   `checked.json` in place, so the retry keeps trying to merge a PR that
   `run.json` says failed. This repeats every run until the PR closes.
6. **The pause lives in three places:** the repo variable, the local marker,
   and events nobody reads. **[DOC≠CODE]** `start` on another machine, or
   after the state directory was cleared, turns merging back on after a
   revert.
7. **`blocked` means two things.** "Waiting on a person" and "a machine
   failure". Only the `detail` text tells them apart.
8. **`held` means two things too.** The guard (red) and too big (green).
9. **Questions are saved unevenly.** The spec's questions go into
   `run.json`. The implementer's go only into the comment.
10. **The implementer's answer is half-recorded.** `no_change_needed` and
    `blocked` become states. `implemented` and `deviated` never do.
11. **The two round markers behave differently.** One is written before its
    round, the other after. Neither is ever cleaned up, so re-labelling an
    issue doesn't give its PR a new round.
12. **The repair round has no marker**, so it can repeat.
13. **A usage limit during a merge skips removing the label**, so the next
    run handles the issue twice.
14. **Retries ignore the budget.**
15. **The per-issue budget resets daily**, and `usd` in `run.json` is
    today's spend only.
16. **Skipped issues and runs that couldn't start leave no record.** A
    `pending` commit status can be left hanging.
17. **The PR number is stored in five places**, and the head commit in
    three.
18. **[DOC≠CODE] `watch` doesn't always run.** It runs only after the lock
    and the copy from the default branch succeed.
19. **The switch is read from two places:** the default branch in `run`,
    the working tree in `start`, `status` and `report`.
20. **A `performance` proof can never pass in a scheduled run.** It needs an
    environment variable (`FACTORY_BENCHMARK_TARGET`) that nothing sets.
21. **During a retry, check logs go to `/tmp`.**
22. **If `gh` fails, the state directory changes** to `.../unknown/`.
23. **The `--dry-run` hole** described under "Already has a PR?".

The three that matter most for the Go design: the stale `checked.json` loop
(5), `start` undoing a revert's pause (6), and the performance proof that
can never pass (20).
