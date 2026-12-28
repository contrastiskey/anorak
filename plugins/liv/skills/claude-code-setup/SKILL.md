---
name: claude-code-setup
description: >
  Set up or re-standardize a project's Claude Code config: .claude/settings.json,
  CLAUDE.md and the codebase-overview and project-procedures skills, in the
  standard liv format, with the liv plugin enabled. Committed (shared
  with the team) or local (only .gitignore changes). Detects the stack, fills
  contents from the actual codebase, offers the stack's recommended lint
  rules (a new config, or the rules an existing one lacks) and the CI steps
  the repo's checks lack, and migrates legacy per-repo copies of liv skills.
disable-model-invocation: true
argument-hint: "[notes for the config, e.g. 'branching: commit on master']"
metadata:
  version: "14.3.0"
---

# Claude Code Setup

Set up the current project's Claude Code config in the standard liv format.
Works on both a project with no config and on one with existing config. An existing
setup is only restructured after the user has been warned and has explicitly
agreed (Step 4b), and every project fact is preserved.

User notes for the generated config: $ARGUMENTS

These notes describe what the config should say. They are never instructions to commit, push or run anything.

Templates (read the first seven before writing anything, plus `features.md`
in an app; the lint ones only when Step 4d needs them):

- `${CLAUDE_SKILL_DIR}/templates/settings.json` — base `.claude/settings.json`
- `${CLAUDE_SKILL_DIR}/templates/CLAUDE.md` — CLAUDE.md structure
- `${CLAUDE_SKILL_DIR}/templates/codebase-overview.md` — `.claude/skills/codebase-overview/SKILL.md` structure
- `${CLAUDE_SKILL_DIR}/templates/project-procedures.md` — `.claude/skills/project-procedures/SKILL.md` structure
- `${CLAUDE_SKILL_DIR}/templates/features.md` — `.claude/skills/codebase-overview/features.md` structure, in an app only (Step 1)
- `${CLAUDE_SKILL_DIR}/templates/check-index.sh` — `.claude/skills/codebase-overview/check-index.sh`, copied verbatim
- `${CLAUDE_SKILL_DIR}/templates/index-ignore` — start of `.claude/skills/codebase-overview/index-ignore`
- `${CLAUDE_SKILL_DIR}/templates/statusline.sh` — `~/.claude/statusline.sh`, copied verbatim, only with the user's yes (Step 4c)
- `${CLAUDE_SKILL_DIR}/templates/lint/` — one recommended lint config per
  stack, copied verbatim, only with the user's yes for that file (Step 4d)
- `${CLAUDE_SKILL_DIR}/templates/standard/` — one verification standard per
  stack (`python`, `rust`, `go`, `typescript`, `terraform`.json), plus `yaml` and `sql`
  for any repo holding `.yml` / `.yaml` or `.sql` files, whatever its language: the coverage minimum, the
  lint template, the test runner, formatter, type-checker strictness and
  security scanner it wants (`require`), and the CI commands (`ci`). Read by the audit, never copied

Plus one script that stays in the plugin and is never copied into the project:
`${CLAUDE_SKILL_DIR}/check-readiness.sh`, the readiness audit of Step 7.

## Step 0 — Choose the mode

Ask with AskUserQuestion, unless `$ARGUMENTS` names the mode:

- **Committed** — the config is part of the repo and shared with everyone who
  clones it. The user commits it.
- **Local** — the config stays on this machine. The only change to commit is
  the new `.gitignore` lines.

Recommend the mode the project already uses: local if `CLAUDE.local.md` exists
or `.claude/skills/codebase-overview/` is git-ignored, else committed.
Without AskUserQuestion (e.g. a headless run), use committed.

| Committed | Local |
|-----------|-------|
| `CLAUDE.md` | `CLAUDE.local.md` |
| `.claude/settings.json` | `.claude/settings.local.json` |
| `.claude/skills/codebase-overview/` | same path, git-ignored |
| `.claude/skills/project-procedures/` | same path, git-ignored |

From here on, `CLAUDE.md` and `.claude/settings.json` mean the chosen mode's
file. In local mode, the committed `CLAUDE.md` and `.claude/settings.json`
(the team's, if any) are read for context but never changed; Claude Code
loads the local files on top of them. Local mode never changes a file git
tracks, except `.gitignore`: if anything under
`.claude/skills/codebase-overview/` or `.claude/skills/project-procedures/` is
tracked, say that local mode can't own it, suggest committed mode, and leave it
as it is.

**The overview says WHAT, CLAUDE.md says HOW.** The overview is a complete
file index plus the architecture and the flows and concepts that span files,
and in an app a feature map: each user-facing feature, how a user reaches it
and the files that implement it.
Every instruction (commands, rules, checklists) goes in CLAUDE.md, except a
multi-step procedure ("to add X, do Y"), which goes in the
`project-procedures` skill so it loads only when that task comes up instead of
in every session.

## Hard rules

- **Never read secrets.** Do not open `.env*`, anything
  under `secrets/`, `*.pem`, `*.key`, service-account or credentials JSON, or
  any file whose name suggests secrets. Listing their *names* is fine;
  document them in Key Files as "secrets — DO NOT READ".
- Environment variables are documented by name and purpose, never value.
- Touch only the mode's files (Step 0), `.claude/`, the `.gitignore` lines in
  Step 5, the one lint config the user approves in Step 4d (a new file, or the
  missing rules added to an existing one) and, when the user
  asks for a backup, `.claude-setup-backup/` in the project. Outside the
  project, touch only `~/.claude/statusline.sh` and the `statusLine` key of
  `~/.claude/settings.json`, and only after the user's yes in Step 4c. In committed mode, never touch
  `.claude/settings.local.json` or `CLAUDE.local.md` (personal); in local
  mode, they are merged like any existing file.
- **Never alter an existing setup without explicit consent.** Any change to
  an existing `CLAUDE.md` or to anything already under `.claude/` (edit,
  restructure, merge or delete) needs the user's yes from Step 4b. No answer,
  an unclear answer, or a session where you can't ask means no change.
- **Step 7 is the only exception to the paths above**: a lint, format,
  type-check, coverage or CI config file is created or changed only after the
  user says yes to that one file, and only the file they approved. The Step 4
  answers don't cover it.
- Don't commit. The user reviews and commits (with `liv:git-conventions`).
- Writes under `.claude/` ask for the user's approval. If one is denied,
  stop and report; don't route around it with Bash.
- Structure is fixed by the templates; content comes from the codebase. Never
  leave `<placeholder>` text or template comments in the written files — fill
  a section from what you found, or drop an optional section.

## Step 1 — Detect the stack

Check the repo root (and one level down for monorepos):

| Signal | Stack |
|--------|-------|
| `pyproject.toml`, `requirements*.txt`, `setup.py` | Python — package manager from `uv.lock` (uv), `poetry.lock` (poetry), `requirements*.in` (pip-tools), else pip |
| `manage.py`, `django` in deps | Django |
| `fastapi` in deps | FastAPI |
| `Cargo.toml` | Rust |
| `go.mod` | Go — version from its `go` line |
| `package.json` | Node / frontend (can coexist with the above) |
| A UI framework in `package.json` (`react`, `vue`, `svelte`, `@angular/core`, `next`, `nuxt`, `solid-js`, `electron`, `react-native`, `expo`), server-rendered page templates, or an iOS / Android project | **App** — gets a Feature Map (Step 5). An API, library, CLI or pipeline with none of these is not an app |

Also note: test runner and layout, formatter / linter (black / ruff /
golangci-lint), the `Makefile` targets, a `.venv/`, deploy
manifests (Dockerfile, `cloudbuild.yaml`, `*.yaml` jobs), and secrets files
present (names only).

## Step 2 — Inventory existing config

The project has an **existing setup** if `CLAUDE.md` exists, or `.claude/`
holds anything other than the other mode's settings file. If so, also run
`git status --porcelain -- CLAUDE.md .claude` and `git ls-files -- CLAUDE.md .claude`
(or note that the project isn't a git repo): uncommitted or untracked config
can't be restored with git after it's changed.

Read `CLAUDE.md`, `.claude/settings.json`, `.claude/skills/*`,
`.claude/agents/*`, `.claude/commands/*`, `.claude/hooks/*` and any
`.claude/*.sh`. Classify each item:

- **Superseded or dropped by the liv plugin** — per-repo copies of `code-style`,
  `tests`, `git-conventions`, `fastapi-patterns`, `django-patterns`,
  `simplify`, a `code-reviewer` agent, a test-output filter hook
  (`filter-test-output.sh` + its `PreToolUse` entry). Propose deleting them
(in local mode, only untracked ones; list tracked ones as left for the team);
  anything project-specific inside moves: what exists (class names, fixtures,
  fakes, framework specifics) into `codebase-overview`, how to do things
  (clients to mock, run commands, rules) into CLAUDE.md.
- **Migrate** — an existing `codebase-overview` with HOW content: "Adding a
  New <Thing>" or other procedures, run commands, a review checklist, "To add
  a new variable" steps, "Rule:" lines or other instructions inside WHAT
  sections, and no complete File Index. Each piece of HOW content moves to the
  matching CLAUDE.md section (Project-Specific Commands, Testing, Review
  Checklist), or, when it is a multi-step procedure, to the
  `project-procedures` skill; the File Index is added. A CLAUDE.md with a
  `## Procedures` section (an earlier liv setup) has it moved to that skill
  too.
- **Keep** — other project skills (e.g. `implement-research-paper`),
  `model`, `effortLevel`, other plugins/marketplaces and existing
  permissions. List broad existing allow rules (`Bash(git *)`,
  `Bash(cargo *)`, `Bash(go *)`, `Bash(uv *)`, `Bash(find *)`,
  `Bash(sed *)`, `Bash(awk *)`...) in the proposal as "consider narrowing"
  to the rules below; only change them if the user agrees.
- **Status line** — a project `statusLine` overrides the one in
  `~/.claude/settings.json`. One that runs `.claude/statusline.sh` (an earlier
  liv setup) is removed along with that script, so the home status line
  shows; in local mode, only when the script is untracked. Any other project
  `statusLine` is kept.
- **Stale** — references to files, classes or skills that no longer exist.
  Verify with grep before calling something stale; fix or drop it.

## Step 3 — Explore the codebase

Read-only. Gather what the templates need: entry points, layers and their
directories, main data flows, external clients, env var *names* (from settings
modules, `Settings` classes, deploy manifests — not from `.env` files),
deployment, the common "add a new X" path, test layout / fixtures / fakes /
what gets mocked, and the everyday commands (Makefile, README). Prefer what
the code says over what the README says; note disagreements.

For the File Index, list the files the check expects: write `index-ignore`
from the template plus this repo's generated, vendored or binary paths, then
`git ls-files -c -o --exclude-standard` minus
`git ls-files -c -o -i --exclude-from=<that file>`. Read enough of each file
for a one-line description of what it is for and its main symbol; never open a
secrets file (describe it by name). For a large repo, use one Explore
subagent per top-level directory.

In an app, also find the user-facing features for the Feature Map: from the
routes, the navigation (sidebar, tabs, menus), the page components, the
keyboard shortcut registrations, and the test ids and ARIA labels in the
components and end-to-end tests. Follow each feature from its page through its
components, hooks or stores and API client to the API route, service and model
behind it.

## Step 4 — Propose, then wait

### 4a. Proposal

Show the user:

1. Detected stack.
2. Files to create / change / delete, one line each.
3. The permissions to add (below) and the numbered CLAUDE.md rules.
4. Anything ambiguous: branching policy (commit on `master` vs branch + PR —
   honour `$ARGUMENTS`), extra project rules to keep, stale items.

With no existing setup, confirm the proposal with AskUserQuestion and continue
to Step 5 only on a yes.

### 4b. Existing setup: warn and get consent

When Step 2 found an existing setup, start with a clearly marked warning, e.g.
**⚠️ This project already has a Claude Code setup. Matching it to the liv
standard will change the files below.** Then, for every existing file:

| File | What happens | What is kept |
|------|--------------|--------------|
| `CLAUDE.md` | restructured into the standard sections; receives the overview's HOW content, and its own `## Procedures` section moves out | every rule, key file and command (rules the template lacks become extra numbered rules; architecture moves to `codebase-overview`, procedures to `project-procedures`) |
| `.claude/settings.json` | merged, minus any `sandbox` block | every existing key, permission, hook, plugin and marketplace; only a `sandbox` block, superseded hook entries and an liv `statusLine` are removed |
| `.claude/statusline.sh` | **deleted** (the home status line replaces it) | nothing |
| `.claude/skills/codebase-overview/SKILL.md` | reordered into the standard sections; HOW sections moved to CLAUDE.md or `project-procedures`; File Index added; `check-index.sh` and `index-ignore` added next to it | all content (WHAT here, HOW in the other two), plus leftovers from deleted skills |
| `.claude/skills/codebase-overview/features.md` | in an app, written, or reordered into the template's shape | every feature, name and path, minus paths that no longer exist |
| `.claude/skills/project-procedures/SKILL.md` | written from the procedures found in the overview and in CLAUDE.md | every step, as it was written, minus what no longer matches the code |
| `.gitignore` | the Step 5 lines appended (each skipped if already there) | everything else |
| superseded skills / agent / hook script | **deleted** | their project-specific content, moved into `codebase-overview` (WHAT), CLAUDE.md (HOW) or `project-procedures` (a procedure) |

For a **migrate** overview, list each HOW section or line that moves and the
CLAUDE.md section, or the procedure in `project-procedures`, it lands in. List
deletions separately and by path — they are the destructive part. Add a
second warning when git can't restore the originals: files with uncommitted
changes or untracked, or a project that isn't a git repo. Suggest committing
or stashing first, and offer to copy the originals to
`.claude-setup-backup/` before writing.

Then ask with AskUserQuestion:

- **Apply all changes** — everything listed.
- **Choose per file** — then ask once per existing file (apply / leave as is);
  ask about each deletion individually.
- **Only add what's missing** — create files that don't exist yet; leave every
  existing file exactly as it is.
- **Cancel** — change nothing.

Only an explicit choice counts. If AskUserQuestion isn't available (e.g. a
headless run), print the proposal and warnings, make no changes to existing
files, and stop.

### 4c. Status line in the home directory

The status line is installed once per machine, not per project. Skip this
step when `~/.claude/statusline.sh` matches the template (`cmp`) and the
`statusLine` in `~/.claude/settings.json` runs it. Otherwise, show the diff
of an existing `~/.claude/statusline.sh` against the template and any existing
`statusLine` it would replace, say that it applies to every project on this
machine, and ask with AskUserQuestion, with no recommended option:

- **Install** — write `~/.claude/statusline.sh` and set `statusLine` in
  `~/.claude/settings.json`.
- **Skip** — leave `~/.claude/` as it is.

Ask even when the user already agreed to everything in 4a or 4b; only an
explicit Install for this question counts. Without AskUserQuestion, skip.

### 4d. Lint config for the stack

The plugin's style skills leave the rules a linter enforces to the linter
(each skill's `linted.md`), so a repo with a lint config gets the same
standard for fewer tokens — but only for the rules that config turns on.

**The stack already has a config for the template's tool** (`[tool.ruff]`,
`ruff.toml`; `[lints.clippy]` in `Cargo.toml`; `.golangci.*`;
`eslint.config.*`; `.tflint.hcl`; `.yamllint*`; `.sqlfluff`): list each rule the template turns on that
the config doesn't, by code with the template's comment (e.g. `S101 — no
assert outside tests`). A rule counts as on when the config selects it or a
prefix of it (`S` covers `S101`); with ruff installed, `ruff check
--show-settings` lists what is on. A rule the config explicitly ignores or
turns off is the project's decision: list it apart and don't offer it. When
nothing is missing, say so in one line. Otherwise ask, with AskUserQuestion and
no recommended option:

- **Add the missing rules** — add exactly those to the config's own selection,
  and change nothing else in it: ruff's `extend-select` (in `[tool.ruff.lint]`
  for `pyproject.toml`), entries in `[lints.clippy]`, golangci's
  `linters.enable`, the flat config's `rules` object, a `rule` block for
  TFLint, yamllint's `extends: default`, or SQLFluff's `rules = all`. Bring along the template's per-path exclusions for those rules only
  (ruff's `"tests/**" = ["S101"]`), merged into the config's existing entry for
  that path.
- **Skip** — change nothing.

Say what it costs, as below. A config for another tool (`.flake8`,
`.pylintrc`, a legacy `.eslintrc.*`, `biome.json`) isn't the template's to
extend: say in one line which tool the template uses and leave it.

**The stack has no lint config**: ask once per detected stack, with
AskUserQuestion and no recommended option:

| Stack | File it would create | Template |
|-------|----------------------|----------|
| Python | `ruff.toml` | `templates/lint/ruff.toml` |
| Rust | the `[lints.*]` tables, appended to `Cargo.toml` | `templates/lint/cargo-lints.toml` |
| Go | `.golangci.yml` | `templates/lint/golangci.yml` |
| TypeScript / JavaScript | `eslint.config.mjs` | `templates/lint/eslint.config.mjs` |
| Terraform | `.tflint.hcl` | `templates/lint/tflint.hcl` |
| YAML (any `.yml` / `.yaml` file) | `.yamllint.yml` | `templates/lint/yamllint.yml` |
| SQL (any `.sql` file) | `.sqlfluff`, with the dialect set to the database's | `templates/lint/sqlfluff.cfg` |

- **Add it** — write that one file.
- **Skip** — change nothing.

Say what it costs: the linter reports more than before, so existing code will
fail it until it's fixed or the rule is excluded per path; the tool has to be
installed and run for the config to mean anything; and in a Python repo a
ruff config also turns on the plugin's format-on-edit hook. Only an explicit
**Add it** or **Add the missing rules** counts, per file; without
AskUserQuestion, skip. Never remove, loosen or reorder what an existing lint
config already says, and never add the linter to the project's dependencies.
CI is Step 7's.

## Step 5 — Write

Write only what the user agreed to in Step 4. With **Only add what's missing**,
skip every file below that already exists. Make the backup first if the user
asked for one.

### `.claude/settings.json`

Start from the template. When the file exists, **merge**: keep every existing
key and permission, add missing template entries (including each `deny`
entry), and add the `let-it-vibe` marketplace and `liv@let-it-vibe`
plugin next to any existing ones. Remove only superseded hook entries.

The template allows only read-only commands plus `git add` / `git commit`.
Anything that writes or runs arbitrary code (`git push`/`reset`/`rebase`/
`clean`/`checkout`, `find -exec`, `sed -i`, `awk system()`, `sort -o`) prompts.
Add stack permissions the same way: build, test and lint subcommands only,
never a whole tool (`Bash(cargo *)` allows `cargo publish`, `Bash(uv *)`
allows `uv run <anything>`). Add each rule in
both forms, bare and with ` *` (e.g. `Bash(cargo test)` and `Bash(cargo test *)`):

| Stack | Add to `allow` |
|-------|----------------|
| Python | `pytest`, `python -m pytest`, plus the package manager: uv → `uv sync`, `uv lock`, `uv run pytest`; poetry → `poetry install`, `poetry lock`, `poetry run pytest`; pip-tools → `pip-compile` |
| Django | `python manage.py test`, `python manage.py makemigrations` |
| Rust | `cargo build`, `cargo check`, `cargo clippy`, `cargo test`, `cargo fmt`, `cargo doc`, `cargo nextest run` |
| Go | `go build`, `go vet`, `go test`, `go fmt`, `go mod tidy`, `go mod download`, plus `golangci-lint run` when the repo configures it. Never `go run`, `go generate` or `go install` |
| Makefile | `Bash(make <target>)` for each local-only target (format, test, coverage, install, run). **Never** deploy, publish, release or anything touching production |

| Secrets present | Add to `deny` |
|-----------------|---------------|
| `local_settings.py` | `Read(./local_settings.py)`, `Edit(./local_settings.py)` |
| other secrets files | `Read(./<path>)` and `Edit(./<path>)` |

**What a deny rule does and does not do.** It stops the Read and Edit tools and
an obvious `cat <file>`, and nothing else: `python -c
"print(open('.env').read())"`, a test that loads the file, or any script that
opens it all go straight through, because the rule binds the tool and not the
process. The template denies `.env*`, `secrets/` and the home credential stores
(`~/.ssh`, `~/.aws`, `~/.config/gh`, `~/.npmrc`, Claude's own credentials and
the rest) on that understanding: they keep Claude from reaching for them, they
do not keep a program from reading them.

**Never write a `sandbox` block, and delete one an existing
`.claude/settings.json` has** — including one carried over from an earlier
setup. That is a deliberate trade and worth naming. A
sandbox is the only thing that holds a command rather than a tool call — it is
what stops the script above, limits where a command may write, and limits which
hosts it may reach. Without one, the allow list and the prompts are the whole
fence: a command you approve can do anything your shell can do. The allow list
is therefore commands that cannot execute another program or write a file, plus
`git add` and `git commit` — the same bar as the paragraph above, and it rules
out more than it looks. `Bash(git *)` would approve `git fetch
--upload-pack='<any command>'`; `rg --pre` runs a command per file searched;
`uniq <in> <out>` overwrites its second argument; a `sed -n` script writes with
`w <file>`, and `sed -n -i` matches a `sed -n *` rule anyway. None of those
belongs on an allow list once nothing else is holding commands.

Putting the fence back is the user's own call, made in their own words, never
part of this setup and never suggested by it. What it costs: commands cannot
write outside the project and the temp directory, which breaks toolchains that
keep caches in the home directory (`go env GOMODCACHE GOCACHE`, `~/.cargo`,
`~/Library/Caches`), and git network commands and `docker` do not work inside
it at all. On Linux and WSL2 it needs `bubblewrap` and `socat`, and without
them commands run unsandboxed anyway.

Validate with `jq . .claude/settings.json`.

### `~/.claude/statusline.sh`

Only after Install in Step 4c. Copy `${CLAUDE_SKILL_DIR}/templates/statusline.sh`
to `~/.claude/statusline.sh` byte for byte (`cp`, not a rewrite). In
`~/.claude/settings.json` (created if missing), set only
`"statusLine": {"type": "command", "command": "bash ~/.claude/statusline.sh"}`
and keep every other key. Validate with `jq . ~/.claude/settings.json`.

### Lint config

Only after **Add it** or **Add the missing rules** in Step 4d, and only for
that stack. **Add it**: copy the template byte for byte (`cp`), except the
values its header comment says to adjust (`ruff.toml`'s `target-version` and
`line-length`). For Rust, append `templates/lint/cargo-lints.toml` to
`Cargo.toml` and change nothing else in that file. **Add the missing rules**:
edit only the lines Step 4d listed, and show the diff. In local mode this is
the one tracked file setup writes, so say so.

### `.gitignore`

Local mode only: append each of these lines it doesn't already have (create
the file if the project has none):

```gitignore
CLAUDE.local.md
.claude/settings.local.json
.claude/skills/codebase-overview/
.claude/skills/project-procedures/
```

### `CLAUDE.md`

Follow the template's section order exactly: title line, project summary,
`## MANDATORY WORKFLOW RULES` (numbered, only the rules that apply to this
stack, renumbered consecutively), `## Key Files`, `## Project-Specific
Commands`. Existing project facts are preserved: rules the template doesn't
cover become extra numbered rules; architecture detail moves to
`codebase-overview` instead of staying in CLAUDE.md. Replace skill paths like
`.claude/skills/code-style/SKILL.md` with namespaced names (`liv:python-code-style`).
Python commands in the file are prefixed with `source .venv/bin/activate &&`
when the repo has a `.venv`. HOW content lands here, except the procedures:
run commands (including tests) in Project-Specific Commands, test-writing rules
such as what to mock in Testing, review rules and invariants in Review
Checklist. Drop the optional sections that stay empty.

### `.claude/skills/codebase-overview/SKILL.md`

Follow the template's section order and its `SETUP:` comments, then delete
those comments. Every section is required, and Flows and Concepts holds only
what spans several files; never write "N/A". Fill in only what you confirmed in
the code; never guess a purpose from a file name. Write the flows and concepts
in the fewest words that stay accurate — a flow is its steps and the files they
touch, a concept is the rule and where it's enforced — because SKILL.md loads
in full every time the skill is used, and a measured overview spent 72% of
itself on this prose. The Step 6 size check is the budget: over it, cut here
before splitting the index. In an app, a feature's own path from page to model
is its `features.md` entry, never a flow: Flows keep only what several features
share (authentication, the request and error path, realtime sync, a background
job), so a full-stack overview stays the size of a backend one. Keep it under
5,000 tokens: Claude Code keeps only a skill's first 5,000 tokens after
compacting, which is why the File Index comes
first. WHAT only: no steps, commands, rules or checklists. Don't repeat the File
Index elsewhere: config, deployment and test files are index entries, and
external services appear in the Architecture diagram. When the skill exists,
restructure it into this order, move its HOW content to CLAUDE.md and
`project-procedures` without dropping any of it, and merge in the WHAT
leftovers from superseded skills (Step 2).

File Index: every file from Step 3, grouped under `###` headings by directory
or module, one line each: `` - `full/repo/path` — what it is for; `MainSymbol` ``,
with one or two symbols at most, only where the path doesn't make them
obvious. An entry ending in `/` covers all files under it; use one only for
uniform files (tests mirroring the source, fixture data). Above about 60
entries, split: SKILL.md's File Index keeps one link line per top-level module
plus the entries for files outside any module, and each module's entries go in
`index-<module>.md` next to it, under a `## File Index: <module>/` heading
(`check-index.sh` reads only entries under a `## File Index` heading),
followed by a list of its groups when the file passes 100 lines.

Copy `${CLAUDE_SKILL_DIR}/templates/check-index.sh` to
`.claude/skills/codebase-overview/check-index.sh` byte for byte (`cp`), and
write `index-ignore` next to it (Step 3). Keep an existing `index-ignore`'s
patterns. In a project that isn't a git repo, skip both files and build the
index from the files you found.

### `.claude/skills/codebase-overview/features.md`

Only in an app (Step 1). Anything else gets no file, and its overview and
CLAUDE.md drop the lines the templates mark for an app. Follow the template and
its `SETUP:` comment, then delete it. The map takes a report that names a
feature, not a file ("the PR tab isn't working", a screenshot of the sidebar),
to that feature's code, so:

- One `###` per feature a user would name, titled with the UI's own label;
  `Also called` adds the names issues, docs and the code use for it.
- Reach is the clicks from the app's start screen plus the route; Keys and
  Drive only what the code registers or renders (`data-testid`, `aria-label`,
  role and accessible name, the end-to-end tests' selectors), never CSS
  classes or position. Drop a line the code has nothing for.
- File lines list every file on the feature's own path, from page to model,
  as `` - `full/repo/path` — its part; sub-feature `` so `check-index.sh`
  checks that they exist. Files most features share (the layout, the API
  client, the design system) stay in the File Index only. When a feature's
  code already lives in one directory, one entry ending in `/` covers it.
- Fill in only what you confirmed in the code, as for the overview. No prose
  past the one-line summary: the file is read whole whenever a task names a
  feature.

### `.claude/skills/project-procedures/SKILL.md`

Only when the repo has multi-step procedures: the "add a new X" path from
Step 3, and every procedure an existing overview or CLAUDE.md already
documents. One `##` per procedure, numbered steps, each step naming the file,
command or service it needs. Name every procedure in the skill's
`description`: that is what makes Claude load it. A procedure the repo doesn't
have isn't invented, and a repo with none gets no file at all. What belongs in
CLAUDE.md instead: a single command, a rule, a review check.

## Step 6 — Verify and report

- `jq . .claude/settings.json` succeeds.
- After Install, `cmp ${CLAUDE_SKILL_DIR}/templates/statusline.sh ~/.claude/statusline.sh`
  succeeds, `echo '{}' | bash ~/.claude/statusline.sh` prints two lines, and
  `jq . ~/.claude/settings.json` succeeds.
- In local mode, `git status --porcelain` shows no change from this run except
  `.gitignore`, and `git check-ignore` matches each local file.
- `cmp ${CLAUDE_SKILL_DIR}/templates/check-index.sh .claude/skills/codebase-overview/check-index.sh`
  succeeds, and `bash .claude/skills/codebase-overview/check-index.sh` prints
  `index OK`. Fix every entry it reports until it does (git repos only); it
  checks the Feature Map's paths too.
- `wc -c .claude/skills/codebase-overview/SKILL.md` is under 16,000 bytes
  (roughly 4,200 tokens, inside the 5,000 the skill keeps after compacting).
  Over that, cut Flows and Concepts back or split the File Index further.
- `grep -rn '<[A-Za-z]' CLAUDE.md .claude/skills/codebase-overview/*.md .claude/skills/project-procedures/SKILL.md`
  shows no leftover template placeholders (real generics like `List<String>`
  are fine), and the same two paths hold no `SETUP:` generator comment. Skip
  the procedures skill where this run didn't write one.
- The overview has no HOW left (no steps, commands, rules or checklists), and
  CLAUDE.md no multi-step procedure. After a migration, compare the old
  overview and CLAUDE.md (`git show HEAD:.claude/skills/codebase-overview/SKILL.md`,
  or the backup) with the new overview, CLAUDE.md and `project-procedures`:
  every fact is in one of them.
- Every `liv:*` skill named in CLAUDE.md exists in the plugin
  (`python-code-style`, `python-tests`, `rust-code-style`, `rust-tests`,
  `go-code-style`, `go-tests`,
  `typescript-code-style`, `fastapi-patterns`, `django-patterns`,
  `git-conventions`, `create-pr`, `correct`, `how`).
- A lint config written in Step 5 parses with its own tool, when that tool is
  already installed (`ruff check --statistics`, `golangci-lint config verify`,
  `npx eslint --print-config .`, `tflint --init && tflint`). Don't install it
  to run the check; say it wasn't run instead.
- No secrets file was read, and no value from one appears in any written file.

## Step 7 — Readiness audit

Run `bash ${CLAUDE_SKILL_DIR}/check-readiness.sh` from the project root. It
reports pass, missing or unknown for each of: tests run with one command,
coverage with the minimum the repo sets, lint, format, type checks, CI on pull
requests, and the codebase overview. It makes
no model calls and reads config only — it never runs the suite, so a passing
tests or coverage line means the repo has the command and the minimum
configured, not that today's run meets it. `--json` prints the same report for
a caller to parse; the exit code is 0 when everything passes, 1 when something
is missing, 2 when only unknowns are left.

Each item that passes is then compared with its stack's standard in
`templates/standard/`, and every difference is a `differs` line (`differences`
in `--json`): a coverage minimum below the standard's, the template's lint
rules the config neither turns on nor turns off, or a `require` entry not found
(e.g. mypy not in strict mode, black instead of `ruff format`, `go test`
without `-race`). The `security` entry — bandit or ruff's `S` rules, gosec,
eslint-plugin-security, trivy or checkov — has no item of its own, so it is
checked in every repo of that stack. Rust has none: the clippy lints the
standard already asks for (`unwrap_used`, `undocumented_unsafe_blocks`,
`-D warnings`) are its code checks, and a dependency audit (cargo audit,
cargo deny) is a different check, out of this audit's scope for every stack. A difference
never changes the exit code.

Show the report as it came out, then offer what's missing or incomplete **one
item at a time**, in the order the script prints them, and stop at the first
no:

- Say which file would be created or changed and what would go in it, then ask
  with AskUserQuestion (add it / skip it). Only an explicit yes for that file
  counts.
- Write just that file, then re-run the script so the user sees the item pass.
- `lint` and `format` were already asked in Step 4d: report what the script
  says about them, and don't ask again for a file skipped there.
- **CI steps.** A `ci` line ending `no <checks> step in it` names checks the
  repo configures that the workflow doesn't run, and `no test command in it`
  means the tests aren't run either. The script reads the workflow and the
  Makefile targets it calls, nothing deeper, so first confirm each one is
  really absent (an npm script or a `tox` env may run it). Offer the confirmed
  steps together, as one change to that workflow: one `run:` step per check,
  using the repo's own command (the Makefile target, else the command in
  CLAUDE.md's Project-Specific Commands), placed in the job that runs the
  tests after its install step. Change no other step, trigger or job.
- **Coverage measured with no minimum.** Offer to add one where the repo
  already configures coverage (`fail_under` in `[tool.coverage.report]`,
  `--cov-fail-under`, `coverageThreshold`). The number is the user's: ask
  with AskUserQuestion, offering 80%, 85%, 90% and 95% (anything else goes
  through Other). When a run is at hand, say today's figure, and that a
  minimum above it fails the suite until coverage catches up. Don't run the
  suite to get one. The same choices apply whenever this step sets a minimum,
  including in a new coverage config.
- What can't be fixed from here stays a question: CI the script doesn't read
  (not GitHub Actions) — say which checks it should run and leave it; an
  overview with no File Index is Step 5's, so report it rather than ask again.

Then offer the `differs` lines the same way, **one at a time**, each its own
yes or no, and stop at the first no:

- **Coverage below the standard**: raise that one number to the standard's,
  where the line says it is set, and say that the suite fails until coverage
  reaches it.
- **Lint rules missing**: the same list Step 4d offered. Report it, and don't
  ask again for a config the user skipped there.
- **A `require` entry not found**: say the change that meets it, using the
  standard's `ci` command where one applies — `strict = true` in
  `[tool.mypy]`, the missing `compilerOptions` in `tsconfig.json`, `-race` on
  the CI's `go test`, `-D warnings` on its `cargo clippy`, a `yamllint .`,
  `sqlfluff lint .` or `terraform validate` step in the job that runs the tests,
  `preset = "all"` in `.tflint.hcl`, the standard's
  formatter or test runner in place of the repo's. Switching a formatter or
  test runner touches every file or every test: say so, and write only the
  config and CI change, never a reformat or a rewrite of the tests.
- **No security scanner**: where the repo's linter already carries one, turn
  it on there — `"S"` in ruff's selection, `gosec` in golangci's
  `linters.enable`, eslint-plugin-security in the flat config (which needs the
  package installed: say so) — and otherwise add the standard's `ci` command as
  one step. Say that existing code may fail it until findings are fixed or
  suppressed with a reason.

Without AskUserQuestion, print the report and change nothing.

Finish with a short summary: the mode, files created / changed / deleted, existing
files left as they were at the user's choice, whether the home status line was
installed, which lint config was written or extended (and that the linter still has to be
installed and run), the backup location if one was made, and that a new
session is needed for the settings and skills to load (the user is prompted to
install the liv plugin on first trust of the repo), and the readiness items
still missing or incomplete.
