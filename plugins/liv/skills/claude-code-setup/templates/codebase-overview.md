---
name: codebase-overview
description: >
  Maps <repo-name>: which file holds what, plus architecture and data flows.
  Covers <3-6 main modules or domain terms, e.g. ingestion, retrieval,
  billing>. Use when the file to open isn't already known: planning a feature,
  tracing a bug, onboarding to a module, or finding where something lives.
  <Optional, in an app with features.md: "Its Feature Map takes a feature named
  in an issue, feedback or a screenshot to its files and to how a user reaches
  it.">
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
<!-- SETUP: keep the next line only in the split form. -->
- Read a module's `index-<module>.md` only to locate a file.
<!-- SETUP: keep the next line only in an app with features.md. -->
- When a task names a feature rather than a file (an issue, feedback, a
  screenshot), find it in [features.md](features.md) by that name and open the
  files it lists.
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

<!-- SETUP: one ### per main flow (ingestion, a scheduled job) as numbered
     steps naming the file or class, and one per concept that no single file
     explains (authentication, errors, an env var that changes behaviour) as a
     short paragraph. Keep it tight: a flow is its steps and the files they
     touch, a concept is the rule and where it's enforced. Detail that only the
     code can keep correct stays in the code. In an app, one feature's page-to-
     model path is its features.md entry, not a flow; keep here only what
     several features share. -->

### <Flow name>

1. `<file or class>`: <what happens>
2. `<file or class>`: <what happens>
