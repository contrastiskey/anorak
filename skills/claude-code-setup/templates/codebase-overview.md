---
name: codebase-overview
description: >
  Complete file index of <repo-name> (every source file with what it holds and
  its key classes), plus architecture, data flows and external dependencies.
  Use before searching or reading files, to go straight to the file that
  matters: when planning a feature, fixing a bug, onboarding to a module, or
  finding where something lives.
---

# <Project Name> — Codebase Overview

<One paragraph: what the system does end to end, its main inputs and outputs,
and where it runs.>

The File Index below lists every file in the repo except those matching
`index-ignore` (lockfiles, migrations, generated and vendored code, binary
assets), and `check-index.sh` verifies that. Trust it: open the listed file
directly, without a search to confirm. Search only for what the index doesn't
name, such as a symbol's call sites. This overview says what exists and where;
how to do things is in CLAUDE.md.

## Architecture

```
<ASCII diagram of the main flow: entry point → layers → stores / external services>
```

### Layers

| Layer | Location | Responsibility |
|-------|----------|----------------|
| <name> | `<path>` | <what lives here, and what doesn't> |

## Data Flow

<One numbered list per main flow (e.g. Ingestion, Retrieval, a scheduled job):
what happens, in which file or class, in order.>

1. <step>
2. <step>

## External Dependencies

| Client / Service | Source | Purpose |
|------------------|--------|---------|
| `<ClassName>` | `<module or package>` | <what it talks to> |

## <Project-specific sections>

<Optional, in this position: domain concepts that need more than a table row —
e.g. Authentication, Errors, Billing, Database Strategy, Frontend. One `##`
section each, describing what exists. Omit when there are none.>

## Environment & Configuration

| Variable | Purpose |
|----------|---------|
| `<NAME>` | <purpose — never a value> |

## Deployment

| Component | Detail |
|-----------|--------|
| <Platform / Image / Build / Job> | <detail> |

## Testing

- Layout: <where tests live and how they're organised>
- Fixtures / fakes: <names, where they are and what they give you>

## File Index

<!-- Every file `check-index.sh` expects, grouped by directory or module, one
     line each: full repo-relative path in backticks, then an em dash, what the
     file holds and its key classes or functions with what each does. An entry
     ending in / covers every file under it; use it only for uniform files
     (tests mirroring the source, fixture data). Above about 300 entries, keep
     here one link per top-level module, e.g.
     - [data_hub/](index-data_hub.md) — Django app: models, services, views
     and move each module's entries to index-<module>.md next to this file,
     under its own "## File Index: <module>/" heading. -->

### <group, e.g. `app/services/`>

- `<path/to/file.py>` — <what it holds>; `<KeyClass>` <does what>
- `<tests/app/>` — <tests mirroring app/>
