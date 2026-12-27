#!/bin/bash
# PostToolUse hook for Edit|Write and Bash: formats the edited file with the
# formatter the project is already configured for. After a Bash command, which
# can edit files without saying which, it formats every changed or new file in
# the repo instead. No matching config or no formatter installed → no-op, so it
# never reformats a repo that doesn't use it.
input=$(cat)

# first dir at or above the edited file holding one of FILES that matches PATTERN
config_dir() {
  local pat=$1 d n
  shift
  d=$(dirname "$f")
  while :; do
    for n in "$@"; do
      [[ -f "$d/$n" ]] && grep -qiE "$pat" "$d/$n" && { echo "$d"; return 0; }
    done
    [[ "$d" == / || "$d" == . ]] && return 1
    d=$(dirname "$d")
  done
}

# project venv first, then PATH
find_tool() {
  local t
  for t in "$root/.venv/bin/$1" "${CLAUDE_PROJECT_DIR:-.}/.venv/bin/$1" "$(command -v "$1")"; do
    [[ -n "$t" && -x "$t" ]] && { echo "$t"; return 0; }
  done
  return 1
}

# format_file <path>: one file, with the formatter its project is set up for
format_file() {
  local f=$1 root bin d ed
  [[ -f "$f" ]] || return 0
  case "$f" in
    *.py | *.pyi)
      # --force-exclude keeps configured excludes (migrations, generated code) untouched
      root=$(config_dir . ruff.toml .ruff.toml) || root=$(config_dir '^\[tool\.ruff' pyproject.toml) || return 0
      bin=$(find_tool ruff) && "$bin" format -q --force-exclude "$f"
      ;;
    *.rs)
      root=$(config_dir . Cargo.toml) && bin=$(command -v rustfmt) || return 0
      # standalone rustfmt defaults to edition 2015; a workspace member inherits
      # it from a Cargo.toml further up
      d=$root
      while [[ -z "$ed" && "$d" != / ]]; do
        [[ -f "$d/Cargo.toml" ]] && ed=$(sed -nE 's/^edition *= *"([0-9]+)".*/\1/p' "$d/Cargo.toml" | head -1)
        d=$(dirname "$d")
      done
      # ponytail: rustfmt also formats out-of-line child modules (`mod foo;`), a no-op on rustfmt-clean crates
      "$bin" -q --edition "${ed:-2021}" "$f"
      ;;
    */testdata/*.go | */vendor/*.go) ;; # the go tool skips these; fixtures may be unformatted on purpose
    *.go)
      config_dir . go.mod && bin=$(command -v gofmt) || return 0
      "$bin" -w "$f"
      ;;
  esac
}

f=$(jq -r '.tool_input.file_path // ""' <<<"$input")
if [[ -n "$f" ]]; then
  format_file "$f"
elif top=$(git -C "$(jq -r '.cwd // "."' <<<"$input")" rev-parse --show-toplevel 2>/dev/null); then
  # shortcut: one formatter call per changed file, fine for the handful a
  # session touches; batch the ruff calls if a big dirty tree makes it slow
  while IFS= read -r p; do
    format_file "$top/$p"
  done < <(git -C "$top" ls-files -m -o --exclude-standard)
fi >/dev/null 2>&1
exit 0
