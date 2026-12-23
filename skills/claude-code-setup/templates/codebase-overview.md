---
name: codebase-overview
description: >
  Maps <repo-name>: which file holds what, plus architecture and data flows.
  Covers <3-6 main modules or domain terms, e.g. ingestion, retrieval,
  billing>. Use when the file to open isn't already known: planning a feature,
  tracing a bug, onboarding to a module, or finding where something lives.
  Read it instead of a first Glob or Grep.
---

<!-- SETUP: fill this in by the rules in Step 5 of the claude-code-setup skill,
     then delete every SETUP comment. -->

# <Project Name>: Codebase Overview

<One paragraph: what the system does end to end, its main inputs and outputs,
and where it runs.>

## Using this overview

- Find the file in the File Index and open it directly, without a search to
  confirm. Search only for what the index doesn't name, such as call sites.
- Read a module's `index-<module>.md` only to locate a file.
- For how something works across files — a flow, or a concept like
  authentication or error handling — read `flows.md` straight away, in the same
  step as the first source files you open. Don't search first and come back for
  it, and don't re-read it or an index afterwards.
- If an entry disagrees with the code, the code is right: fix the entry.

## File Index

<!-- SETUP: the split form (over about 60 files) keeps the next paragraph and
     one link per module; otherwise drop both and list every entry here. -->

Read only the index for the module you need. If you don't know the module, grep
`index-*.md` in this skill's directory for a keyword.

- [<module>/](index-<module>.md) — <what the module does, and what it doesn't>

### `<directory>/`

- `<full/repo/relative/path.py>` — <what it is for>; `<MainSymbol>`

## Architecture

```
<ASCII diagram of the main flow: entry point → layers → stores / external services>
```

## Flows and Concepts

<!-- SETUP: one line, no sections here: the flows and concepts live in
     flows.md, which Claude reads only when it needs them. -->

[flows.md](flows.md) — <the flows and cross-file concepts it covers, e.g.
ingestion, retrieval, authentication, deployment>. Read it for how something
works across files, not just where it lives.
