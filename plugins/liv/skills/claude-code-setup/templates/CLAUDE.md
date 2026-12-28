# CLAUDE.md

<Project name>: <one or two sentences — what the project is, what it does,
and who or what uses it.>

<Optional: link to external docs, e.g. API documentation.>

## MANDATORY WORKFLOW RULES

YOU MUST follow these rules without exception:

**1. Plan before acting, and find files through the overview**
For any non-trivial task involving multiple steps, multiple files, or
architectural decisions: YOU MUST enter Plan Mode first. Load the
`codebase-overview` skill to understand the architecture before exploring
files. Form a plan and confirm the approach before writing any code. Do NOT
jump straight to implementation.
Whatever the task's size, load `codebase-overview` before you Glob or Grep for
where something lives: its File Index names every file in the repo. Search only
for what the index doesn't name, such as a call site or a symbol inside a file.
<!-- APP ONLY: keep the next sentence when the overview has a features.md. -->
When a task names a feature rather than a file — an issue, feedback or a
screenshot ("the sidebar is laggy") — read the overview's `features.md` first,
find the feature by the name the task uses, and open the files it lists.

**2. Assess a suggested approach before you implement it**
When an issue, a ticket or a detailed prompt says *how* to solve something,
only its problem, constraints and acceptance criteria are binding; a suggested
approach, the files it names and the design it describes are suggestions.
Before writing code, check the approach: does it solve the whole problem, is
there a simpler or safer way, what could it break (other callers, existing
data, users). Say what you found and what you would do instead, and agree on
it first. Never follow a plan you believe is wrong to the letter.

<!-- LANGUAGE RULES: keep the block for the repo's language, delete the rest.
     Python → python-code-style + python-tests. Rust → rust-code-style +
     rust-tests.
     Go → go-code-style + go-tests. TypeScript / JavaScript →
     typescript-code-style. Several languages (e.g. a Python API with a TS
     frontend) → keep each one's blocks, numbered in sequence. No liv skill
     for the language (e.g. C#) → drop these rules. -->

**N. YOU MUST load and apply the python-code-style skill before writing any Python code**
Skill: `liv:python-code-style`

**N. YOU MUST load and apply the python-tests skill before writing, editing, or generating tests**
Skill: `liv:python-tests`

**N. YOU MUST load and apply the rust-code-style skill before writing or modifying any Rust code**
Skill: `liv:rust-code-style`

**N. YOU MUST load and apply the rust-tests skill before writing or modifying any Rust test**
Skill: `liv:rust-tests`

**N. YOU MUST load and apply the go-code-style skill before writing or modifying any Go code**
Skill: `liv:go-code-style`

**N. YOU MUST load and apply the go-tests skill before writing or modifying any Go test**
Skill: `liv:go-tests`

**N. YOU MUST load and apply the typescript-code-style skill before writing or modifying any TypeScript or JavaScript code**
Skill: `liv:typescript-code-style`

<!-- FRAMEWORK RULE: only for FastAPI or Django projects. -->

**N. YOU MUST load and apply the fastapi-patterns skill before designing or
modifying routers, schemas, dependencies, or services**
Skill: `liv:fastapi-patterns`

**N. YOU MUST load and apply the django-patterns skill before designing or
modifying models, serializers, views, or services**
Skill: `liv:django-patterns`

<!-- ALWAYS: the last five rules, renumbered to follow the ones above. -->

**N. YOU MUST load the how skill to answer a question about how this codebase works**
Skill: `liv:how`
"How does X work", "explain X", "what is X", "what does X do or mean", and
where something should live or which layer owns it. Not for general
programming questions, or for a change, fix or review you were asked to make.

**N. YOU MUST run /simplify once per task when it changes 100+ lines of production code**
Count only production code: source files, templates and front-end code, new
files included, but not tests, docs, migrations, lockfiles or generated files
(check with `git diff --numstat` plus untracked files). Once the implementation
works and reaches 100 lines, invoke the `/simplify` skill to review the
changed code for reuse, quality, and efficiency, fix any issues found, then
re-run the affected tests. Run it once per task, and skip it for smaller
changes.

**N. YOU MUST offer a deterministic check when the user corrects you**
Skill: `liv:correct`
After you fix what the user corrected, load the skill and offer the strongest
check that would have caught it — a type or API, a lint rule, a test or a hook
— proven to fail on the original mistake. Prose is for judgment calls only.

**N. YOU MUST keep the codebase-overview skill accurate**
Its File Index lists every file: when you add, remove, or rename one, update
its entry. `bash .claude/skills/codebase-overview/check-index.sh` reports what
is missing or stale (the liv plugin also runs it when you finish a turn).
<!-- APP ONLY: keep the next sentence when the overview has a features.md. -->
Its Feature Map (`features.md`) lists each feature's files and how a user
reaches it: update the feature's entry when you add, move or remove one of its
files, or change its navigation, shortcuts or test ids (the check reports only
paths that no longer exist).
When a change reshapes a layer, module, data flow, external dependency,
environment variable, or test setup, update the overview's other sections too.
The overview says only what exists and where; commands, testing rules and
review rules go in this file, and a multi-step procedure goes in the
`project-procedures` skill, which loads only when that task comes up.

**N. YOU MUST load the git-conventions skill before creating a commit, and the create-pr skill before opening a PR**
Skills: `liv:git-conventions` (commit messages, branch names),
`liv:create-pr` (PR title, description, opening it)
<Optional branching policy, e.g. "Small project — work and commit directly on
`master`. Only branch or open a PR when the user explicitly asks.">

<Optional: further project rules as extra numbered items, e.g. "load the
Stripe skills before touching billing code".>


## Key Files

| File | Purpose |
|------|---------|
| `<path>` | <what it is and why you'd open it> |
| `<secrets file, e.g. .env.local>` | <what it holds> (secrets — DO NOT READ) |

## Project-Specific Commands

```bash
<command>        # <what it does, e.g. run all tests, run one test file>
```

## Testing

<Optional: rules for writing tests in this repo, beyond `liv:<language>-tests`.>

- Mock: <every external client tests must never call>

## Review Checklist

<Optional: what to check when reviewing changes, beyond the liv skills:
architecture rules, invariants, and pitfalls specific to this codebase.>

- <rule>
