#!/bin/bash
# What the runner reproduces for itself. The agent's own report never counts as
# evidence: every function here reads git, the repo's own commands or the
# GitHub API, and anything missing, skipped or unreadable counts as a failure.
#   source checks.sh                     # the functions below
#   checks.sh guard <base> <head>        # the tamper guard, on its own
#   checks.sh prove <category> <base> <head> [dir]
#   checks.sh run <dir>                  # the repo's own checks
# Needs: git, jq, gh, and FACTORY_CONFIG pointing at the factory's config.
set -uo pipefail

: "${FACTORY_CONFIG:=.claude/anorak-factory.json}"

# setting <jq path> [default]: a value from the config, or the default when the
# config is missing or the value is null. A missing setting means off.
setting() {
  local value
  value=$(jq -r "${1} // empty" "$FACTORY_CONFIG" 2>/dev/null)
  printf '%s' "${value:-${2:-}}"
}

# ---------------------------------------------------------------- the PR

# verify_pr <pr> <branch> <issue>: GitHub's own answer on whether this PR is the
# one we are about to check. Prints the head sha.
verify_pr() {
  local pr=$1 branch=$2 issue=$3 json
  json=$(gh api "repos/{owner}/{repo}/pulls/$pr" 2>/dev/null) || {
    echo "verify_pr: PR #$pr is not readable" >&2; return 1; }
  local state head draft body
  state=$(jq -r .state <<<"$json"); head=$(jq -r .head.ref <<<"$json")
  draft=$(jq -r .draft <<<"$json"); body=$(jq -r '.body // ""' <<<"$json")
  [ "$state" = open ] || { echo "verify_pr: PR #$pr is $state" >&2; return 1; }
  [ "$draft" = false ] || { echo "verify_pr: PR #$pr is a draft" >&2; return 1; }
  [ "$head" = "$branch" ] || {
    echo "verify_pr: PR #$pr is on $head, not $branch" >&2; return 1; }
  grep -qE "(Closes|Refs|Fixes) #$issue\b" <<<"$body" || {
    echo "verify_pr: PR #$pr does not link issue #$issue" >&2; return 1; }
  jq -r .head.sha <<<"$json"
}

# set_status <sha> <pending|success|failure> <description>
set_status() {
  gh api -X POST "repos/{owner}/{repo}/statuses/$1" \
    -f state="$2" -f context=anorak-factory/checks \
    -f description="$(cut -c1-139 <<<"$3")" --jq .state >/dev/null 2>&1
}

# ------------------------------------------------------------- the checks

# run_checks <dir>: every configured command, in that directory. A command that
# is not configured is a failed check, because an unproven claim is not a pass;
# smoke and benchmark are the two that may be absent by design.
run_checks() {
  local dir=$1 name command failed=0
  for name in tests lint format types; do
    command=$(setting ".checks.$name")
    if [ -z "$command" ]; then
      echo "check $name: no command configured — counts as failed" >&2
      failed=1; continue
    fi
    if ! (cd "$dir" && eval "$command") >"${FACTORY_LOG_DIR:-/tmp}/$name.log" 2>&1; then
      echo "check $name: failed" >&2
      tail -40 "${FACTORY_LOG_DIR:-/tmp}/$name.log" >&2
      failed=1
    fi
  done
  command=$(setting .checks.smoke)
  if [ -n "$command" ] && ! (cd "$dir" && eval "$command") >"${FACTORY_LOG_DIR:-/tmp}/smoke.log" 2>&1; then
    echo "check smoke: failed" >&2
    tail -40 "${FACTORY_LOG_DIR:-/tmp}/smoke.log" >&2
    failed=1
  fi
  return $failed
}

# ------------------------------------------------------- the category proof

# changed_tests <base> <head>: the test files the diff touches
changed_tests() {
  git diff --name-only "$1" "$2" -- \
    '*test_*.py' '*_test.py' '*/tests/*' '*_test.go' '*.test.ts' '*.test.js' \
    '*.spec.ts' '*.spec.js' '*/tests.rs' 2>/dev/null
}

# prove <category> <base> <head> [dir]: the evidence that category needs,
# reproduced here. An unknown category never proves itself.
prove() {
  local category=$1 base=$2 head=$3 dir=${4:-.}
  case $category in
    bug|security) prove_fail_then_pass "$base" "$head" "$dir" ;;
    performance) prove_benchmark "$base" "$head" "$dir" ;;
    maintenance) prove_tests_intact "$base" "$head" "$dir" ;;
    *) echo "prove: no proof defined for category '$category'" >&2; return 1 ;;
  esac
}

# A new or changed test has to fail on the base commit and pass on the head,
# and the failure has to be an assertion rather than an import or collection
# error — a test that cannot even load proves nothing about the fix.
prove_fail_then_pass() {
  local base=$1 head=$2 dir=$3 command tests output
  command=$(setting .checks.tests)
  [ -n "$command" ] || { echo "prove: no test command configured" >&2; return 1; }
  tests=$(changed_tests "$base" "$head")
  [ -n "$tests" ] || { echo "prove: the PR changes no test file" >&2; return 1; }

  local work; work=$(mktemp -d "${TMPDIR:-/tmp}/anorak-factory-base.XXXXXX") || return 1
  git -C "$dir" worktree add --detach --quiet "$work" "$base" || return 1
  # the new test, against the code as it was
  local t
  for t in $tests; do
    [ -e "$dir/$t" ] || continue
    mkdir -p "$work/$(dirname "$t")"
    cp "$dir/$t" "$work/$t"
  done
  output=$( (cd "$work" && eval "$command") 2>&1 )
  local base_status=$?
  git -C "$dir" worktree remove --force "$work" >/dev/null 2>&1

  if [ $base_status -eq 0 ]; then
    echo "prove: the changed tests pass on the base commit — they do not cover the fix" >&2
    return 1
  fi
  if grep -qiE 'ImportError|ModuleNotFoundError|SyntaxError|collection error|errors during collection|cannot find package|unresolved import' <<<"$output"; then
    echo "prove: the base run failed to load the test, not to assert — that is not evidence" >&2
    return 1
  fi
  (cd "$dir" && eval "$command") >/dev/null 2>&1 || {
    echo "prove: the changed tests do not pass on the PR" >&2; return 1; }
  return 0
}

# The same benchmark on both commits, improved by the amount the issue asks
# for. Without a benchmark command and a target there is nothing to reproduce.
prove_benchmark() {
  local base=$1 head=$2 dir=$3 command target
  command=$(setting .checks.benchmark); target=${FACTORY_BENCHMARK_TARGET:-}
  [ -n "$command" ] || { echo "prove: no benchmark command configured" >&2; return 1; }
  [ -n "$target" ] || { echo "prove: the issue names no improvement to reach" >&2; return 1; }
  local work before after
  work=$(mktemp -d "${TMPDIR:-/tmp}/anorak-factory-bench.XXXXXX") || return 1
  git -C "$dir" worktree add --detach --quiet "$work" "$base" || return 1
  before=$( (cd "$work" && eval "$command") 2>/dev/null | tail -1 )
  git -C "$dir" worktree remove --force "$work" >/dev/null 2>&1
  after=$( (cd "$dir" && eval "$command") 2>/dev/null | tail -1 )
  [ -n "$before" ] && [ -n "$after" ] || {
    echo "prove: the benchmark printed no number on one of the commits" >&2; return 1; }
  awk -v b="$before" -v a="$after" -v t="$target" 'BEGIN {
    if (b <= 0 || a <= 0) { print "prove: the benchmark numbers are not usable" > "/dev/stderr"; exit 1 }
    gain = (b - a) / b * 100
    printf "benchmark: %s -> %s, %.1f%% better (needs %s%%)\n", b, a, gain, t
    exit (gain + 0.0001 >= t) ? 0 : 1
  }'
}

# Nothing removed, skipped or loosened, and the suite still green.
prove_tests_intact() {
  local base=$1 head=$2 dir=$3 command
  command=$(setting .checks.tests)
  [ -n "$command" ] || { echo "prove: no test command configured" >&2; return 1; }
  tests_weakened "$base" "$head" && return 1
  (cd "$dir" && eval "$command") >/dev/null 2>&1 || {
    echo "prove: the existing tests do not pass" >&2; return 1; }
  return 0
}

# tests_weakened <base> <head>: true when the diff deletes tests or skips them.
# Counting cases is crude, but a PR that ends with fewer of them than it started
# with is exactly what this guard exists to stop.
tests_weakened() {
  local base=$1 head=$2 diff removed added skips
  diff=$(git diff "$base" "$head" -- \
    '*test_*.py' '*_test.py' '*/tests/*' '*_test.go' '*.test.ts' '*.test.js' \
    '*.spec.ts' '*.spec.js' '*/tests.rs' 2>/dev/null)
  [ -n "$diff" ] || return 1
  removed=$(grep -cE '^-[[:space:]]*(def test_|func Test|fn .*\(\)|it\(|test\()' <<<"$diff")
  added=$(grep -cE '^\+[[:space:]]*(def test_|func Test|fn .*\(\)|it\(|test\()' <<<"$diff")
  skips=$(grep -cE '^\+[[:space:]]*(@pytest\.mark\.skip|@unittest\.skip|#\[ignore\]|t\.Skip\(|\.skip\(|xit\(|xdescribe\()' <<<"$diff")
  if [ "$removed" -gt "$added" ]; then
    echo "tests: $removed case(s) removed against $added added" >&2; return 0
  fi
  if [ "$skips" -gt 0 ]; then
    echo "tests: $skips skip marker(s) added" >&2; return 0
  fi
  return 1
}

# -------------------------------------------------------- the tamper guard

OVERVIEW=.claude/skills/codebase-overview/SKILL.md

# guard <base> <head>: prints every reason the factory must not merge this PR.
# Silence means nothing held it. Exit 1 when anything is held.
guard() {
  local base=$1 head=$2 held=0 files lines path pattern
  files=$(git diff --name-only "$base" "$head")
  [ -n "$files" ] || { echo "guard: the PR changes nothing"; return 1; }

  local count; count=$(wc -l <<<"$files" | tr -d ' ')
  local max_files max_lines
  max_files=$(setting .limits.changed_files 20); max_lines=$(setting .limits.changed_lines 400)
  [ "$count" -le "$max_files" ] || { echo "guard: $count files changed, limit is $max_files"; held=1; }
  lines=$(git diff --numstat "$base" "$head" | awk '{a += $1; d += $2} END {print a + d + 0}')
  [ "$lines" -le "$max_lines" ] || { echo "guard: $lines lines changed, limit is $max_lines"; held=1; }

  while IFS= read -r path; do
    [ -n "$path" ] || continue
    while IFS= read -r pattern; do
      [ -n "$pattern" ] || continue
      # shellcheck disable=SC2254  # the pattern is a glob on purpose
      case $path in
        $pattern)
          if [ "$path" = "$OVERVIEW" ] && overview_only_reindexes "$base" "$head"; then
            continue
          fi
          echo "guard: $path is protected ($pattern)"; held=1 ;;
      esac
    done < <(jq -r '(.guard.protected_paths // []) + (.guard.extra_protected_paths // []) | .[]' "$FACTORY_CONFIG" 2>/dev/null)
  done <<<"$files"

  tests_weakened "$base" "$head" && { echo "guard: the PR removes or skips tests"; held=1; }
  return $held
}

# The one exception: the File Index may gain or lose the lines of the files the
# PR itself adds, renames or removes, because the Stop hook asks for exactly
# that. Any other edit to the overview is a change to the agent's instructions.
overview_only_reindexes() {
  local base=$1 head=$2 touched line path
  touched=$(git diff --name-status "$base" "$head" --diff-filter=ARD | cut -f2- | tr '\t' '\n')
  while IFS= read -r line; do
    case $line in
      '+++'*|'---'*) continue ;;
      [+-]*) ;;
      *) continue ;;
    esac
    local body=${line:1}
    [ -n "${body// }" ] || continue
    local matched=false
    while IFS= read -r path; do
      [ -n "$path" ] || continue
      [ "$path" = "$OVERVIEW" ] && { matched=true; break; }
      case $body in *"$path"*) matched=true; break ;; esac
    done <<<"$touched"
    [ "$matched" = true ] || return 1
  done < <(git diff "$base" "$head" -- "$OVERVIEW")
  return 0
}

# --------------------------------------------------------------- as a command
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  [ "${1:-}" = --help ] && { awk 'NR > 1 && !/^#/ { exit } NR > 1 { print substr($0, 3) }' "$0"; exit 0; }
  case ${1:-} in
    guard) shift; guard "$@" ;;
    prove) shift; prove "$@" ;;
    run) shift; run_checks "$@" ;;
    *) echo "checks.sh: expected guard, prove or run" >&2; exit 2 ;;
  esac
fi
