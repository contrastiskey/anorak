# eetc-claude-code

Shared Claude Code config for EETC projects, packaged as the `eetc` plugin.
This repo is also its own marketplace (`eetc-claude-code`).

## Summary

**The ultimate bootstrap, bang-for-your-buck Claude Code setup.** One install
and one command give any project a safe, consistent setup that cuts token usage
without cutting code quality. Claude writes simple code to the same high
standards in every repo, reads only what matters, and spends your budget on the
work instead of on noise.

- **Fewer tokens, same quality.** Test runs are cut to failures and the
  summary; installs, builds and lockfile diffs to the lines that matter.
  Skills load only when a task needs them and review agents run on Sonnet.
  Errors still reach Claude in full, and the style skills, formatter and
  conventions keep the code to standard.
- **Simple code, no over-engineering.** The bundled `ponytail` plugin pushes
  Claude to the simplest solution that works: reuse what's there, standard
  library before new dependencies, no speculative abstractions. Less code to
  review and maintain, and fewer tokens spent writing it.
- **A map of the codebase.** Setup writes a `codebase-overview` skill: a
  complete file index (one line per file, saying what it's for) plus the
  architecture, data flows and external services, so Claude opens the right
  file instead of exploring. A script checks that the index matches the repo,
  and a hook asks Claude to fix it when it drifts. How-to content (commands,
  procedures, review rules) goes in `CLAUDE.md`.
- **Same standards everywhere.** Industry-standard style for Python, Rust, Go
  and TypeScript (PEP 8, Google style guides, Rust API
  Guidelines, Effective Go), plus FastAPI, Django and git conventions. Change
  them here once and every project gets the update.
- **One-command, safe setup.** `/eetc:claude-code-setup` writes a sandboxed
  `.claude/settings.json`, `CLAUDE.md` and the overview once you approve them,
  committed for the team or kept local and git-ignored, and offers to install
  a status line in `~/.claude`. Secrets
  stay out of reach, and safe commands skip the prompt.
- **Auto-formatting.** Every file Claude edits goes through the project's own
  formatter (`ruff`, `rustfmt`, `gofmt`).
- **Tested.** Hook tests and skill-trigger evals check that each hook touches
  only what it should and each skill loads only for its language.

## Contents

| Component | Name | Applies to |
|-----------|------|------------|
| skill | `eetc:git-conventions` | every repo |
| skill | `eetc:create-github-issue` | any GitHub repo: turns a request into a short, problem-oriented issue (Problem, Done when, Notes) that leaves exploring and fixing to whoever picks it up, with the repo's labels plus `agent-ready` when an AI agent can take it; creates it only after you approve |
| skill | `eetc:spec-github-issue` | any GitHub repo: rewrites a vague existing issue into the same format, keeping every requirement and turning a prescribed solution into the problem behind it; edits it only after you approve |
| skill | `eetc:python-code-style`, `eetc:python-tests` | Python |
| skill | `eetc:fastapi-patterns` | FastAPI projects |
| skill | `eetc:django-patterns` | Django / DRF projects |
| skill | `eetc:rust-code-style`, `eetc:rust-tests` | Rust |
| skill | `eetc:go-code-style`, `eetc:go-tests` | Go |
| skill | `eetc:typescript-code-style` | TypeScript / JavaScript |
| skill | `eetc:terraform-patterns` | Terraform: HashiCorp's recommended practices, style guide and module docs |
| skill | `eetc:security-audit`, or `/eetc:security-audit <request>` | any repo: security questions, a diff/branch review, a threat model, or a full audit. Vendored unchanged from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) @ `b76cf16` (MIT) |
| skill | `/eetc:claude-code-setup` (user-invoked) | any repo: creates or re-standardizes `.claude/settings.json`, `CLAUDE.md` and the `codebase-overview` skill from the templates in `skills/claude-code-setup/templates/` |
| skill | `/eetc:socratic-tutor` (user-invoked) | Structured Socratic tutoring when the user explicitly asks to be taught, quizzed, or drilled to mastery on a topic: diagnostic placement, a skill map with levels 0-5, spaced review, and a final assessment. Trigger phrases: 'teach me', 'tutor me', 'quiz me', 'drill me', 'help me master'. Not for one-off 'explain X' or 'what is X' questions. |
| hook | `hooks/filter-test-output.sh` | trims `pytest`, `python manage.py test` and `cargo test` / `cargo nextest run` output to failures and the summary |
| hook | `hooks/format-on-edit.sh` | formats each file Claude edits with the project's configured formatter: `ruff format` (`[tool.ruff]` / `ruff.toml`), `rustfmt` (Cargo projects), `gofmt` (Go modules, except `testdata/` and `vendor/`) |
| hook | `hooks/trim-output.sh` | shrinks what Claude sees from *successful* noisy commands: installs (`pip`, `uv`, `poetry`, `npm`, `pnpm`, `yarn`) and `docker build` keep their first/last lines plus warnings and summaries; `cargo build/check/clippy/doc` drop crate progress lines; git diffs/logs replace each lockfile's diff with one line |
| hook | `hooks/review-agents-on-sonnet.sh` | runs `/simplify`'s review agents (reuse, simplification, efficiency, altitude) on Sonnet instead of the session's model; other agents, and calls that already pick a model, are untouched |
| hook | `hooks/check-overview-index.sh` | `Stop`: in a project set up by `/eetc:claude-code-setup`, runs `.claude/skills/codebase-overview/check-index.sh`; when files are missing from the File Index or listed but gone, Claude fixes the index (once per session for the same report) |

The trim hook runs after the command (`PostToolUse`), so commands run
unchanged under the normal permission rules. Failed commands aren't trimmed,
so errors always reach Claude in full. It only trims a single command
(optionally after `cd <dir> &&`), never a chain like `uv sync && pytest`, and
it leaves a lockfile diff alone when the command names the lockfile.

The format hook never reformats a project that isn't already set up for that
formatter, and it skips silently when the formatter isn't installed (it checks
`.venv/bin` first, then `PATH`).

The test hook auto-approves the commands it rewrites, so it fails closed. It
only touches a *plain* test command, optionally prefixed with
`source .venv/bin/activate &&` / `uv run` / `poetry run`, whose every argument
is on its allowlist: known side-effect-free flags (e.g. `-q`, `-x`, `-k EXPR`,
`--lf`, `-p <crate>`) and test paths inside the project. Anything else
(chained, substituted, redirected, an unknown flag such as `--basetemp` or
`--config`, an absolute or `..` path) passes through unchanged
to the normal permission flow. Your deny and ask rules still apply to the
commands it approves.

The security-audit skill loads on its own for security questions, or run it
yourself, e.g. `/eetc:security-audit review this branch against main`. A full
audit starts many agents: upstream measures 1-2.5 hours and $17-51 for a
medium repo. The skill asks before it starts agents or fetches anything, and
its dependency check calls OSV, outside the setup's sandbox network allowlist,
so that call prompts too. Its scripts need Node.js 18+ and git.

Project-specific knowledge (architecture, fixtures, clients to mock, tooling
commands, permissions) stays in each project's CLAUDE.md,
`codebase-overview` skill and `.claude/settings.json`. Plugins can't ship
permissions or a status line.

## Set up a new project

Run `/eetc:claude-code-setup` in the project (optionally with notes, e.g.
`/eetc:claude-code-setup branching: commit on master`). It detects the stack,
explores the codebase, proposes the files and waits for your OK, then writes
them. It never reads secrets files and never commits.

It first asks for the mode. **Committed** writes `CLAUDE.md`,
`.claude/settings.json` and the overview for you to commit
and share. **Local** writes `CLAUDE.local.md`, `.claude/settings.local.json`
and the overview, and git-ignores them all: the only change
to commit is `.gitignore`. Local mode leaves a team's committed config as it
is; Claude Code loads your local files on top of it. To try it before the
plugin is enabled in that repo, start the session with
`claude --plugin-dir ~/IdeaProjects/eetc-claude-code`.

The generated `.claude/settings.json` turns on Claude Code's sandbox: every
Bash command runs with no read access to `.env*`, `secrets/` or `~/.ssh` /
`~/.aws`-style credentials, writes only inside the project, and network access
only to package registries and GitHub (other hosts prompt). Permission rules
still decide what runs without asking: read-only commands and `git add` /
`git commit`, plus the stack's build/test subcommands. `git push`, `reset`,
`rebase`, `clean`, `checkout`, `find`, `sed`, `awk` and anything else prompt.
On Linux the sandbox needs `bubblewrap` and `socat`.

It also offers to install a status line (model, branch, context bar, cost or
tokens, 5-hour usage with its reset time) as `~/.claude/statusline.sh`, set in
`~/.claude/settings.json` so every project on the machine shows it. It asks
first, works on macOS and Linux, and needs `jq`. Re-run
`/eetc:claude-code-setup` to pick up template changes; in projects set up
before, it removes the old per-project `.claude/statusline.sh`, which would
hide the home one.

## Install

Per project — commit this to the project's `.claude/settings.json` so everyone
who trusts the repo is prompted to install it:

```json
{
  "extraKnownMarketplaces": {
    "eetc-claude-code": {
      "source": { "source": "github", "repo": "east-empire-trading-company/eetc-claude-code" }
    },
    "ponytail": {
      "source": { "source": "github", "repo": "DietrichGebert/ponytail" }
    },
    "typesafe-ai": {
      "source": { "source": "github", "repo": "typesafe-ai/skills" }
    }
  },
  "enabledPlugins": { "eetc@eetc-claude-code": true }
}
```

Or manually, inside Claude Code:

```
/plugin marketplace add DietrichGebert/ponytail
/plugin marketplace add typesafe-ai/skills
/plugin marketplace add east-empire-trading-company/eetc-claude-code
/plugin install eetc@eetc-claude-code
```

`eetc` depends on `ponytail@ponytail` and `typesafe@typesafe-ai`; installing it
installs and enables both. Disabling either one disables `eetc`.

## Update

To get the latest release: `/plugin marketplace update eetc-claude-code`, then
restart (or run `claude plugin update eetc@eetc-claude-code`).
