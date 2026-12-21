# CLAUDE.md

<Project name>: <one or two sentences — what the project is, what it does,
and who or what uses it.>

<Optional: link to external docs, e.g. API documentation.>

## MANDATORY WORKFLOW RULES

YOU MUST follow these rules without exception:

**1. Plan before acting on complex tasks**
For any non-trivial task involving multiple steps, multiple files, or
architectural decisions: YOU MUST enter Plan Mode first. Load the
`codebase-overview` skill to understand the architecture before exploring
files. Form a plan and confirm the approach before writing any code. Do NOT
jump straight to implementation.

<!-- LANGUAGE RULES: keep the block for the repo's language, delete the rest.
     Python → python-code-style + python-tests. Java → java-code-style +
     java-docs + java-tests. Rust → rust-code-style + rust-tests.
     Go → go-code-style + go-tests. TypeScript / JavaScript →
     typescript-code-style. Several languages (e.g. a Python API with a TS
     frontend) → keep each one's blocks, numbered in sequence. No eetc skill
     for the language (e.g. C#) → drop these rules. -->

**2. YOU MUST load and apply the python-code-style skill before writing any Python code**
Skill: `eetc:python-code-style`

**3. YOU MUST load and apply the python-tests skill before writing, editing, or generating tests**
Skill: `eetc:python-tests`

**2. YOU MUST load and apply the java-code-style skill before writing or modifying any Java class or method**
Skill: `eetc:java-code-style`

**3. YOU MUST load and apply the java-docs skill before adding or updating Javadoc on any public/protected member, record, sealed type, enum, or package**
Skill: `eetc:java-docs`

**4. YOU MUST load and apply the java-tests skill before writing or modifying any test class**
Skill: `eetc:java-tests`

**2. YOU MUST load and apply the rust-code-style skill before writing or modifying any Rust code**
Skill: `eetc:rust-code-style`

**3. YOU MUST load and apply the rust-tests skill before writing or modifying any Rust test**
Skill: `eetc:rust-tests`

**2. YOU MUST load and apply the go-code-style skill before writing or modifying any Go code**
Skill: `eetc:go-code-style`

**3. YOU MUST load and apply the go-tests skill before writing or modifying any Go test**
Skill: `eetc:go-tests`

**2. YOU MUST load and apply the typescript-code-style skill before writing or modifying any TypeScript or JavaScript code**
Skill: `eetc:typescript-code-style`

<!-- FRAMEWORK RULE: only for FastAPI or Django projects. -->

**N. YOU MUST load and apply the fastapi-patterns skill before designing or
modifying routers, schemas, dependencies, or services**
Skill: `eetc:fastapi-patterns`

**N. YOU MUST load and apply the django-patterns skill before designing or
modifying models, serializers, views, or services**
Skill: `eetc:django-patterns`

<!-- ALWAYS: the last three rules, renumbered to follow the ones above. -->

**N. YOU MUST run /simplify once per task when it changes 100+ lines of production code**
Count only production code: source files, templates and front-end code, new
files included, but not tests, docs, migrations, lockfiles or generated files
(check with `git diff --numstat` plus untracked files). Once the implementation
works and reaches 100 lines, invoke the `/simplify` skill to review the
changed code for reuse, quality, and efficiency, fix any issues found, then
re-run the affected tests. Run it once per task, and skip it for smaller
changes.

**N. YOU MUST keep the codebase-overview skill accurate**
Its File Index lists every file: when you add, remove, or rename one, update
its entry. `bash .claude/skills/codebase-overview/check-index.sh` reports what
is missing or stale (the eetc plugin also runs it when you finish a turn).
When a change reshapes a layer, module, data flow, external dependency,
environment variable, or test setup, update the overview's other sections too.
The overview says only what exists and where; procedures, commands and rules
go in this file.

**N. YOU MUST load and apply the git-conventions skill before creating commits or PRs**
Skill: `eetc:git-conventions`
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

<Optional: rules for writing tests in this repo, beyond `eetc:<language>-tests`.>

- Mock: <every external client tests must never call>

## Procedures

<Optional: the repo's multi-step tasks, one `###` each, e.g. "Add a new data
source", "Add an environment variable", "Deploy migrations".>

### <Add a new Thing>

1. <step>
2. <step>

## Review Checklist

<Optional: what to check when reviewing changes, beyond the eetc skills:
architecture rules, invariants, and pitfalls specific to this codebase.>

- <rule>
