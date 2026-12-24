# Rust rules a linter enforces

The rules below are each enforced by a rustc or clippy lint, so they are not
in [SKILL.md](SKILL.md). Read this file when the crate runs no clippy (no
`cargo clippy` in CI or in the repo's commands), and for the lints marked
*config* when `Cargo.toml` has no `[lints.clippy]` / `[workspace.lints]`
table. `/anorak:claude-code-setup` offers that table
(`templates/lint/cargo-lints.toml` in that skill).

Lints without *config* are on by default, so
`cargo clippy --all-targets -- -D warnings` already enforces them.

## Casing (`non_snake_case`, `non_camel_case_types`, `non_upper_case_globals`)

These three are rustc's own, on in every build, clippy or not.

| Item | Convention | Example |
|------|-----------|---------|
| Module | `snake_case` | `file_reader` |
| Type / trait / enum variant | `UpperCamelCase` | `FileReader`, `Ordering::Less` |
| Function / method / local | `snake_case` | `flush_buffer` |
| `const` / `static` | `SCREAMING_SNAKE_CASE` | `MAX_RETRY_COUNT` |

## Types and signatures (`clippy::ptr_arg`)

Prefer the more general borrowed type:

| Use | Not |
|-----|-----|
| `&[T]` | `&Vec<T>` |
| `&str` | `&String` |
| `&Path` | `&PathBuf` |

## Error types (`clippy::result_unit_err`, `deprecated`)

- Never use `()` as an error type. (`result_unit_err`, for public functions)
- Don't implement the deprecated `Error::description`. (`deprecated`)

## Conversions (`clippy::wrong_self_convention`)

`as_` and `to_` take `&self`; `into_` takes `self`.

## Documentation (*config*: `missing_docs`, `clippy::missing_errors_doc`, `clippy::missing_panics_doc`, `clippy::undocumented_unsafe_blocks`; `clippy::missing_safety_doc`)

- Every public item is documented, the crate included. (*config*
  `missing_docs`)
- `# Errors` — every condition that returns `Err`. (*config*
  `missing_errors_doc`)
- `# Panics` — every condition that panics. (*config* `missing_panics_doc`)
- `# Safety` — every invariant the caller of an `unsafe fn` must uphold.
  (`missing_safety_doc`)
- Every `unsafe` block gets a `// SAFETY:` comment explaining why it's sound.
  (*config* `undocumented_unsafe_blocks`)

## Interoperability (*config*: `missing_debug_implementations`)

Every public type implements `Debug` (C-DEBUG).

## Imports (*config*: `clippy::wildcard_imports`)

No glob imports. The lint allows the two the skill allows: a prelude
(`use some_crate::prelude::*`) and `use super::*` inside `#[cfg(test)] mod
tests`.

## Patterns (*config*: `clippy::ref_patterns`)

No `ref` in patterns — match ergonomics handle it.

## What to avoid (*config*: `clippy::unwrap_used`, `clippy::print_stdout`, `clippy::print_stderr`, `clippy::allow_attributes_without_reason`)

- `unwrap()` — use `?`, or `expect("why this can't fail")` for a true
  invariant. (*config* `unwrap_used`; allow it in `tests/**` and
  `#[cfg(test)]` code)
- `println!` / `eprintln!` for diagnostics — use the project's logger
  (`tracing` or `log`). (*config* `print_stdout`, `print_stderr`)
- `#[allow(...)]` without a reason. (*config*
  `allow_attributes_without_reason`, which wants
  `#[allow(dead_code, reason = "...")]`)
