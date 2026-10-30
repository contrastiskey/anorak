# Benchmark: does eetc stretch your usage without cutting quality?

The plugin's main claim is that the same budget (a subscription's usage limits)
gets more work done, and the code stays good. This benchmark tests that on a
large existing codebase, [Wagtail](https://github.com/wagtail/wagtail), a Django
CMS with about 280,000 lines of Python. Opus makes the same 7 real changes, one
task per session as a developer would (clearing context between tasks), with and
without the plugin. Everything else is held equal. The result is checked by Wagtail's own tests, static
analysis and a blind review.

It is built so that it can show the plugin losing. If the plugin doesn't win,
the numbers will say so.

## The task

Seven PRs merged into Wagtail in September and October 2026, after Opus 5.5's
training cutoff, were removed again (`upstream/*.patch`). Each run asks the agent
to make those changes itself, from issue-style requests (`requests/`):

| # | Upstream PR | Kind | Area |
|---|---|---|---|
| 1 | [#14626](https://github.com/wagtail/wagtail/pull/14626) | bug | redirects |
| 2 | [#14684](https://github.com/wagtail/wagtail/pull/14684) | bug | API v3 writes |
| 3 | [#14710](https://github.com/wagtail/wagtail/pull/14710) | feature | page serving, Vary headers, system check |
| 4 | [#14731](https://github.com/wagtail/wagtail/pull/14731) | feature | front-end cache purging across 4 apps |
| 5 | [#14460](https://github.com/wagtail/wagtail/pull/14460) | bug (race) | workflow admin views and templates |
| 6 | [#14740](https://github.com/wagtail/wagtail/pull/14740) | feature | multilingual sitemaps |
| 7 | [#14676](https://github.com/wagtail/wagtail/pull/14676) | security | API v3 filters |

Upstream's own version of these changes touches 46 files: 293 production lines,
1,061 test lines and 171 documentation lines.

A request states the behavior wanted and, like a good issue, the public names and
messages that callers (and the hidden tests) rely on. It doesn't say how to
build it.

## What a run is

1. **The repo:** Wagtail at a pinned upstream commit, with the 7 PRs and their
   release notes removed. It is copied into a fresh git repo with no upstream
   history, so `git log` can't reveal the answers.
2. **The virtualenv:** `uv sync --locked --extra testing --python 3.13`, the same
   as Wagtail's CI. Both arms get the same one.
3. **Setup, plugin arm only:** a session of its own runs `/eetc:claude-code-setup`,
   which explores the repo and proposes a `CLAUDE.md` and a `codebase-overview`
   skill made for Wagtail. When it asks its questions, the runner always gives
   the same answer: write the files, with the recommended choice for each
   question. Its `settings.json` and status line are removed afterwards (see
   below). The result is snapshot `m00`, and its cost is reported separately,
   because it's a one-off per repo. The baseline arm gets no setup.
4. **The work:** each request gets a fresh session, with `requests/preamble.md`
   in front, in the project as the earlier requests left it. After each request
   the project is snapshotted as git tag `m01` … `m07`. With `--long-session`,
   requests 2 to 7 go into request 1's session instead (`--resume`).
5. **Nobody answers questions.** A call that fails, or that stalls (ends on a
   question without changing any file), gets a generic "continue" nudge, at most
   2 per request, the same in both arms. A finished turn that ends by offering
   extras isn't nudged: the next request just follows.

Each arm works in its own copy of the repo, so the two can run side by side.

## The two arms

| | plugin | baseline |
|---|---|---|
| Plugins | eetc from this repo's working tree, plus ponytail and typesafe from your plugin cache, frozen per run | none |
| Project files | `CLAUDE.md` and `codebase-overview`, written for Wagtail by `/eetc:claude-code-setup` in that run | none (Wagtail's own `AGENTS.md`, in both arms) |
| Everything else | identical: Claude Code version, model (Opus, for setup and work), effort, prompts, repo, venv, sandbox, permission mode, tools (questions, plan mode and web tools off), no MCP servers, no user settings, no auto memory | |

Isolation is checked, not assumed. `score.py` reads every session's startup
record: a baseline session must load none of eetc, ponytail or typesafe, and a
plugin session must load all three. A run that breaks this is flagged at the top
of the summary. Your own user-scope plugins never load, because the runner
passes `--setting-sources project,local` and strips `CLAUDE_*` variables
inherited from a parent session.

The setup's `settings.json` and status line are left out on purpose. Both arms
get the same permissions and sandbox from the runner. The status line only feeds
the 444k-token handoff hook, and that hook needs a person to answer it, so it
can't fire in a headless run. With a fresh session per task it rarely would
anyway; `--long-session` measures the context growth that decides when it
would come.

The setup's `CLAUDE.md` asks for plan mode and a confirmed plan before complex
work. Neither is available unattended. If that makes the plugin arm stop and
ask, the nudge answers, and the nudge count shows it.

## What's measured

| Area | Metric | How |
|---|---|---|
| Features | Hidden tests passing at the end, each request weighted equally; and right after each request | `hidden.json`: the tests each upstream PR added or changed, kept only if they pass with the PR and fail without it. They run against the agent's code with upstream's test files of that point laid over it |
| Across tasks | Hidden tests that passed, then broke in a later task; peak context per session; auto-compactions; nudges | snapshots and session logs |
| Existing code | Wagtail tests that passed at the start and fail at the end (re-run once to rule out flakiness), plus existing tests removed or modified | Wagtail's whole suite, the agent's copy, at `base` and at the end |
| Cost | Tokens by type, USD at API list prices, cost per passing hidden test, cumulative cost after each request; setup cost apart | `claude -p` stream-json logs |
| Code | Files changed; production, test and docs lines; production lines per passing test; new lint findings and newly unformatted files under Wagtail's own ruff config | the diff from `m00` |
| Quality | Blind 1-10 scores on correctness, security, design, simplicity, readability, codebase fit, tests and maintainability, with cited evidence | `judge.py` with `rubric.md`, reviewing `changes.diff` in the context of the full repo |

`results/summary.md`, in the runs folder, turns these into a 1-10 scorecard.
Features is the pass rate ÷ 10. Stability is 10 × (1 − regressed ÷ ever
passed). Existing tests is 10 minus one per broken Wagtail test. Token efficiency
is 10 × the best arm's cost per passing test ÷ this arm's. The judge rows are the
review means. Raw numbers sit underneath, so every score can be traced back.

## Hypotheses, fixed before running

1. **Cost:** the plugin arm's work sessions cost less, in total and per passing
   hidden test. The setup cost is reported next to it, not hidden.
2. **Quality:** its feature, existing-test and judge scores are no worse.
3. **Simplicity:** it writes fewer production lines per passing test, and adds no
   more lint findings.
4. **Across tasks:** its sessions peak at a smaller context, and later tasks
   break earlier ones no more often.

A hypothesis holds only if the gap between the arm means is bigger than the
spread between runs of the same arm. With fewer than 3 runs per arm, the summary
says the result is anecdotal.

## Run it

Needs `claude`, `git`, `uv` and `tar`, network access to GitHub and PyPI, and the
eetc plugin installed once (its ponytail and typesafe copies come from your
plugin cache).

```bash
# 1. Build and check the measuring stick, free (a few minutes): clones Wagtail,
#    picks the hidden tests (writes benchmark/hidden.json) and checks that upstream's
#    own code passes them all. --suite also times Wagtail's whole suite once.
python3 benchmark/selftest.py --suite

# 2. Smoke test, a few dollars: the setup step and request 1, both arms
python3 benchmark/run.py --runs 1 --requests 1 --runs-dir ~/wagtail-smoke
python3 benchmark/score.py --runs-dir ~/wagtail-smoke

# 3. Pilot: one full run per arm, a fresh session per task; its cost sizes the full run
python3 benchmark/run.py --runs 1

# 4. Full: runs 2-5 (resumable: re-run the same command after a usage limit or Ctrl-C)
python3 benchmark/run.py --runs 2-5

# 5. Score (offline, free: a few minutes per run) and review (paid)
python3 benchmark/score.py
python3 benchmark/judge.py && python3 benchmark/score.py
```

Commit `hidden.json` after the self-test: it's part of the measuring stick.

Runs live in `~/wagtail-runs/<arm>-<n>/` (state, logs, frozen plugins, the
requests as sent). Their repos live in `~/wagtail-runs/workspaces/<random>/wagtail`,
so the path the agent sees doesn't hint at its arm. The upstream clone, which
holds the answers, is `~/wagtail-runs/upstream`. The agent can't read it or this
repo: both are blocked for its file tools and its sandboxed shell. Results go to
`~/wagtail-runs/results/`. A review only counts for the exact snapshot it read.

Variations: `--long-session` keeps one session for all 7 requests (score those
runs in a runs folder of their own: the summary flags mixed modes). `--effort`
pins the effort level.

## Cost and time

Each run is a real session on your account. Wagtail is large, so a run reads a
lot of code: a full run on Opus is hours of agent time. Run the pilot first and
read its cost: the full benchmark costs about (runs per arm × 2) × that. On a
subscription the runner waits out usage limits and resumes by itself
(`--limit-wait-minutes`). Paired runs share your rate limit.

Everything runs on Opus, the model used for real development: the setup step,
the work sessions and the review. The plugin's own hook still moves
`/simplify`'s review agents to Sonnet, as it does in real use.

## What it can't show

- One codebase in one stack. Wagtail is Django, close to the plugin's home turf
  (it ships a Django skill). Generalizing needs other repos.
- Hidden tests accept upstream's design. A different valid design can fail some
  of them. The requests name the public interface the tests use to keep this
  rare, and it affects both arms the same way.
- Contamination: the PRs postdate Opus 5.5's training cutoff, and the web tools
  are off. Shell network access isn't fully enforced in headless mode, though,
  and Wagtail 8.1 on PyPI contains the answers. A run that copied them would
  show up in its logs and its diff.
- The handoff and status-line features need a person, so they're out of scope.
  `--long-session` measures the context growth they react to.
- The judge is Claude reviewing Claude's code. It's blind and the same for both
  arms, but it isn't a human review. Spot-check the cited evidence.
- The plugin arm is the whole package (setup, hooks, skills, ponytail,
  typesafe). To find out which part does the work, ablate one part at a time.

## Files

| Path | What it is |
|---|---|
| `upstream/` | Patches that remove the 7 PRs from Wagtail (derived from Wagtail, BSD-3-Clause) |
| `requests/` | The preamble and the 7 requests, sent verbatim |
| `hidden.json` | The hidden tests per request, written by `selftest.py` |
| `run.py`, `score.py`, `judge.py`, `selftest.py` | Run, measure, review, self-check |
| `rubric.md` | The review rubric |
