#!/bin/bash
# What the runner reproduces for itself. The agent's own report never counts as
# evidence: every function here reads git, the repo's own commands or the
# GitHub API, and anything missing, skipped or unreadable counts as a failure.
#   source checks.sh                     # the functions below
#   checks.sh guard <base> <head>        # the tamper guard, on its own
#   checks.sh prove <base> <head> [dir]
#   checks.sh run <dir>                  # the repo's own checks
# Needs: git, jq, gh, and FACTORY_CONFIG pointing at the factory's config.
set -uo pipefail

: "${FACTORY_CONFIG:=.claude/liv-factory.json}"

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
  local from into
  from=$(jq -r '.head.repo.full_name // ""' <<<"$json"); into=$(jq -r .base.repo.full_name <<<"$json")
  [ "$from" = "$into" ] || {
    echo "verify_pr: PR #$pr comes from $from, not from $into" >&2; return 1; }
  grep -qE "(Closes|Refs|Fixes) #$issue\b" <<<"$body" || {
    echo "verify_pr: PR #$pr does not link issue #$issue" >&2; return 1; }
  jq -r .head.sha <<<"$json"
}

# check_runs <sha>: every check run on a commit, as one array. The default
# page holds 30, which in a repo with a wider matrix hides a failing job on
# the second page and reads as green.
check_runs() {
  # gh refuses --slurp together with --jq, so the pages go through jq here
  local pages
  pages=$(gh api "repos/{owner}/{repo}/commits/$1/check-runs?per_page=100" --paginate --slurp 2>/dev/null) ||
    return 1
  jq -c '[.[].check_runs[]]' <<<"$pages"
}

# verdict <runs>: green, pending, broken or unknown, from what the runs are
# rather than from a list of combinations — `unique` sorts, so any list of
# them is a list of the ones somebody thought of.
verdict() {
  jq -r 'if length == 0 then "none"
         elif any(.[]; (.status // "completed") != "completed"
                       or .conclusion == null) then "pending"
         elif any(.[]; .conclusion == "failure" or .conclusion == "timed_out") then "broken"
         elif all(.[]; .conclusion == "success" or .conclusion == "neutral"
                       or .conclusion == "skipped") then "green"
         else "unknown" end' <<<"$1"
}

# set_status <sha> <pending|success|failure> <description>
set_status() {
  gh api -X POST "repos/{owner}/{repo}/statuses/$1" \
    -f state="$2" -f context=liv-factory/checks \
    -f description="$(cut -c1-139 <<<"$3")" --jq .state >/dev/null 2>&1
}

# ------------------------------------------------------------- the checks

# run_checks <dir>: every configured command, in that directory. A command that
# is not configured is a failed check, because an unproven claim is not a pass;
# smoke is the one that may be absent by design.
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

# ---------------------------------------------------------------- the proof

# Where tests live, in one list both the proof and the guard read. A pathspec
# like '*/tests/*' needs a parent directory, so the bare 'tests/*' is here too
# for a crate or package whose tests sit at the top level.
TEST_PATHS=(
  '*test_*.py' '*_test.py' 'tests/*' '*/tests/*' 'test/*' '*/test/*'
  '*_test.go' '*Test.java' '*Tests.java' '*/tests.rs'
  '*.test.ts' '*.test.tsx' '*.test.js' '*.test.jsx'
  '*.spec.ts' '*.spec.tsx' '*.spec.js' '*.spec.jsx'
)

# Rename detection prints only the new path, which would hide a protected file
# moved out of its protected directory, so every diff here is --no-renames.
# prove <base> <head> [dir]: nothing removed, skipped or loosened, and the
# suite still green. The same proof for every change, by the owner's decision:
# whether a bug fix carries a regression test is the review's call.
prove() {
  local base=$1 head=$2 dir=${3:-.} command
  command=$(setting .checks.tests)
  [ -n "$command" ] || { echo "prove: no test command configured" >&2; return 1; }
  tests_weakened "$base" "$head" && return 1
  # $dir is the worktree the runner checked out at the PR head, never the
  # working tree the agent was last in
  (cd "$dir" && eval "$command") >/dev/null 2>&1 || {
    echo "prove: the existing tests do not pass" >&2; return 1; }
  # the merge reads this line as the proof's record, so it must not be empty
  echo "proof: the existing tests pass on ${head:0:9}, none removed or skipped"
}

# tests_weakened <base> <head>: true when the diff deletes tests or skips them.
# Counting cases is crude, but a PR that ends with fewer of them than it started
# with is exactly what this guard exists to stop.
tests_weakened() {
  local base=$1 head=$2 diff removed added skips
  diff=$(git diff --no-renames "$base" "$head" -- "${TEST_PATHS[@]}" 2>/dev/null)
  [ -n "$diff" ] || return 1
  removed=$(grep -cE '^-[[:space:]]*(def test_|func Test|fn .*\(\)|it\(|test\()' <<<"$diff")
  added=$(grep -cE '^\+[[:space:]]*(def test_|func Test|fn .*\(\)|it\(|test\()' <<<"$diff")
  # an identifier may sit in front of .skip( — it.skip, test.skip, describe.skip
  skips=$(grep -cE '^\+.*(@pytest\.mark\.(skip|skipif|xfail)|@unittest\.skip|pytest\.(skip|xfail)\(|#\[ignore\]|t\.Skip\(|@Disabled|@Ignore|[A-Za-z_][A-Za-z0-9_]*\.skip\(|xit\(|xdescribe\()' <<<"$diff")
  if [ "$removed" -gt "$added" ]; then
    echo "tests: $removed case(s) removed against $added added" >&2; return 0
  fi
  if [ "$skips" -gt 0 ]; then
    echo "tests: $skips skip marker(s) added" >&2; return 0
  fi
  return 1
}

# -------------------------------------------------------- the tamper guard

# guard <base> <head>: prints every reason the factory must not merge this PR.
# Silence means nothing held it. Exit 1 when anything is held.
# protected <path> <pattern>: a configured pattern holds the path at the repo
# root and anywhere below it. `case` has no globstar, so `**/auth/**` would
# otherwise need a directory in front of `auth`, and `package.json` would only
# ever match at the root.
protected() {
  local path=$1 pattern=$2 bare=${2#\*\*/}
  # shellcheck disable=SC2254  # the pattern is a glob on purpose
  case $path in
    $pattern|*/$pattern|$bare|*/$bare) return 0 ;;
  esac
  return 1
}

# deps_only <base> <head> <path>: the manifest changed nothing but its
# dependency lists, so a new dependency is not held while the settings beside
# it (lint rules, the coverage floor, scripts) still are. A file it cannot
# parse, a new or deleted one, or a python3 without tomllib counts as more.
deps_only() {
  local before after
  before=$(git show "$1:$3" 2>/dev/null) && after=$(git show "$2:$3" 2>/dev/null) || return 1
  case $3 in
    pyproject.toml|*/pyproject.toml)
      python3 -c '
import sys, tomllib
def bare(text):
    t = tomllib.loads(text)
    for key in ("dependencies", "optional-dependencies"):
        t.get("project", {}).pop(key, None)
    t.pop("dependency-groups", None)
    for key in ("dependencies", "group"):
        t.get("tool", {}).get("poetry", {}).pop(key, None)
    return t
sys.exit(bare(sys.argv[1]) != bare(sys.argv[2]))' "$before" "$after" 2>/dev/null ;;
    package.json|*/package.json)
      local strip='del(.dependencies, .devDependencies, .peerDependencies, .optionalDependencies)'
      jq -e . <<<"$after" >/dev/null 2>&1 &&
        [ "$(jq -S "$strip" <<<"$before" 2>/dev/null)" = "$(jq -S "$strip" <<<"$after" 2>/dev/null)" ] ;;
    *) return 1 ;;
  esac
}

# too_big <base> <head>: whether the change is over the size limits, which
# decide only whether it merges unattended. It is still checked and reviewed,
# and a person merges it. Prints why and returns 0 when it is too big.
too_big() {
  local base=$1 head=$2 files lines max_files max_lines big=1
  files=$(git diff --no-renames --name-only "$base" "$head" | grep -c .)
  lines=$(git diff --numstat "$base" "$head" | awk '{a += $1; d += $2} END {print a + d + 0}')
  max_files=$(setting .limits.changed_files 20); max_lines=$(setting .limits.changed_lines 2000)
  [ "$files" -le "$max_files" ] || { echo "$files files changed, limit is $max_files"; big=0; }
  [ "$lines" -le "$max_lines" ] || { echo "$lines lines changed, limit is $max_lines"; big=0; }
  return $big
}

guard() {
  local base=$1 head=$2 held=0 files path pattern
  files=$(git diff --no-renames --name-only "$base" "$head")
  [ -n "$files" ] || { echo "guard: the PR changes nothing"; return 1; }

  while IFS= read -r path; do
    [ -n "$path" ] || continue
    # The repo's own skills are the agent's to keep up to date, by the owner's
    # decision: the codebase overview, the procedures and any other skill. The
    # rest of .claude/ stays held — the agent definitions, the settings, the
    # factory's config and profile — because those decide what an agent may do
    # and what judges it.
    case $path in .claude/skills/*) continue ;; esac
    while IFS= read -r pattern; do
      [ -n "$pattern" ] || continue
      if protected "$path" "$pattern" && ! deps_only "$base" "$head" "$path"; then
        echo "guard: $path is protected ($pattern)"; held=1
      fi
    done < <(jq -r '(.guard.protected_paths // []) + (.guard.extra_protected_paths // []) | .[]' "$FACTORY_CONFIG" 2>/dev/null)
  done <<<"$files"

  tests_weakened "$base" "$head" && { echo "guard: the PR removes or skips tests"; held=1; }
  return $held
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
