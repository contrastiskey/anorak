#!/bin/bash
# Merges a checked pull request, and undoes a merge that broke the default
# branch. Separate from the queue because merging is the one irreversible step:
# it is the only place that writes to the default branch, and the only place
# that can take it back.
#   merge.sh ready <issue>      # whether this one may be merged right now
#   merge.sh merge <issue>      # merge it, if everything still holds
#   merge.sh watch              # the default branch after a merge; revert on red
#   merge.sh pause <reason>     # stop merging, leave the queue running
#   merge.sh resume             # the owner's one command to start again
#   merge.sh limit              # today's allowance and how it was reached
# Nothing here trusts a record of a check: the evidence names a commit, and it
# only counts while that commit is still the one the PR points at.
set -uo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# factory.sh brings state_dir, say and record with it, and checks.sh through
# them — the queue and the merge share one idea of where state lives
# shellcheck source=factory.sh
source "$here/factory.sh"

# ------------------------------------------------------------ the pause

# merging_allowed: the second switch, separate from the factory's own. A revert
# sets it to paused and only the owner clears it, so a bad merge stops the next
# one even while the factory keeps working through its queue.
merging_allowed() {
  local name value
  name=$(setting .merge.pause_variable ANORAK_FACTORY_MERGING)
  value=$(gh api "repos/{owner}/{repo}/actions/variables/$name" --jq .value \
    2>/dev/null) || {
    say "merging: cannot read $name — merging stays paused"; return 1; }
  [ "$value" = on ] || { say "merging: $name is '$value' — paused"; return 1; }
  return 0
}

pause() {  # pause <reason>
  local name
  name=$(setting .merge.pause_variable ANORAK_FACTORY_MERGING)
  gh api -X PATCH "repos/{owner}/{repo}/actions/variables/$name" \
    -f value=paused >/dev/null 2>&1 ||
    gh api "repos/{owner}/{repo}/actions/variables" \
      -f name="$name" -f value=paused >/dev/null 2>&1
  jq -cn --arg at "$(date -u +%FT%TZ)" --arg reason "${1:-unspecified}" \
    '{at: $at, event: "paused", reason: $reason}' >>"$(merge_log)"
  say "merging: paused — ${1:-unspecified}"
}

resume() {
  local name
  name=$(setting .merge.pause_variable ANORAK_FACTORY_MERGING)
  gh api -X PATCH "repos/{owner}/{repo}/actions/variables/$name" \
    -f value=on --jq .value ||
    gh api "repos/{owner}/{repo}/actions/variables" \
      -f name="$name" -f value=on --jq .value
  jq -cn --arg at "$(date -u +%FT%TZ)" '{at: $at, event: "resumed"}' \
    >>"$(merge_log)"
}

# ------------------------------------------------------- the speed limit

# A clean merge is one that was not reverted within its category's settling
# period. Merges still inside that period count for nothing yet — neither
# clean nor dirty — and a revert ends the streak, so the allowance drops back
# to where it started.
clean_streak() {
  local file; file=$(merge_log)
  [ -f "$file" ] || { echo 0; return; }
  jq -s --argjson hours "$(settling_hours_json)" --arg now "$(date -u +%FT%TZ)" '
    def epoch: sub("Z$"; "Z") | fromdateiso8601;
    [.[] | select(.event == "merged" or .event == "reverted")]
    | reverse
    | reduce .[] as $e ({streak: 0, stop: false};
        if .stop then .
        elif $e.event == "reverted" then .stop = true
        elif (($now | epoch) - ($e.at | epoch))
             < ((($hours[$e.category]) // 24) * 3600)
        then .                              # still settling, counts neither way
        else .streak += 1 end)
    | .streak' "$file"
}

settling_hours_json() { jq -c '.merge.settling_hours // {}' "$FACTORY_CONFIG" 2>/dev/null || echo '{}'; }

merges_today() {
  local file; file=$(merge_log)
  [ -f "$file" ] || { echo 0; return; }
  jq -s --arg day "$(date -u +%F)" \
    '[.[] | select(.event == "merged") | select(.at | startswith($day))] | length' "$file"
}

# limit: how many merges today allows, and why
limit() {
  local start most per streak allowance
  start=$(setting .merge.per_day_at_start 1)
  most=$(setting .merge.per_day_most 5)
  per=$(setting .merge.clean_merges_for_one_more 5)
  streak=$(clean_streak)
  allowance=$(( start + streak / per ))
  [ "$allowance" -gt "$most" ] && allowance=$most
  printf '%s\n' "$allowance"
  say "limit: $allowance a day — $start at the start, $streak clean merge(s) in a row, one more per $per, at most $most"
}

# --------------------------------------------------------- is it allowed

# the default branch has to be green, and the previous merge finished, before
# another one goes in: one merge at a time, and never onto a red branch
base_is_green() {
  local base sha json count state
  base=$(gh api repos/{owner}/{repo} --jq .default_branch 2>/dev/null) || return 1
  sha=$(gh api "repos/{owner}/{repo}/commits/$base" --jq .sha 2>/dev/null) || return 1
  json=$(gh api "repos/{owner}/{repo}/commits/$sha/check-runs" 2>/dev/null) || {
    say "base: cannot read the checks on $base"; return 1; }
  count=$(jq '.check_runs | length' <<<"$json")
  [ "$count" -gt 0 ] || { say "base: no checks ran on $base — nothing says it is green"; return 1; }
  state=$(jq -r '[.check_runs[] | .conclusion // "pending"] | unique | join(",")' <<<"$json")
  case $state in
    success|neutral|skipped|success,neutral|neutral,success|skipped,success|success,skipped) return 0 ;;
    *) say "base: $base is '$state', not green"; return 1 ;;
  esac
}

# ready <issue>: every condition, each one its own line of output. Silence and
# exit 0 mean it may be merged now.
ready() {
  local issue=$1 held=0 dir evidence
  dir="$(state_dir)/issues/$issue"
  evidence="$dir/checked.json"

  [ -f "$evidence" ] || { echo "ready: #$issue has no evidence of a passing check"; return 1; }
  local pr head category proof patch
  pr=$(jq -r .pr "$evidence"); head=$(jq -r .head "$evidence")
  category=$(jq -r .category "$evidence"); proof=$(jq -r '.proof // ""' "$evidence")
  patch=$(jq -r '.patch_id // ""' "$evidence")
  [ -n "$proof" ] || { echo "ready: #$issue has no proof recorded"; held=1; }
  [ -f "$dir/review.json" ] || { echo "ready: #$issue has no review recorded"; held=1; }
  [ "$(jq -r '.verdict // ""' "$dir/review.json" 2>/dev/null)" = nothing_blocking ] ||
    { echo "ready: the review of #$issue does not say nothing_blocking"; held=1; }
  [ -n "$patch" ] || { echo "ready: #$issue has no patch-id recorded"; held=1; }

  # the evidence is about one commit, and only counts while the PR still points
  # at it
  local now
  now=$(verify_pr "$pr" "$(branch_for "$issue")" "$issue" 2>/dev/null) || {
    echo "ready: PR #$pr for #$issue does not verify any more"; return 1; }
  [ "$now" = "$head" ] || {
    echo "ready: PR #$pr is at $now, the checks passed on $head"; held=1; }

  case $(setting .merge.method squash) in
    squash|merge) ;;
    *) echo "ready: merge.method is '$(setting .merge.method squash)', which cannot be reverted as one commit"; held=1 ;;
  esac
  merging_allowed || { echo "ready: merging is paused"; held=1; }
  base_is_green || { echo "ready: the default branch is not green"; held=1; }

  local allowance today
  allowance=$(limit 2>/dev/null); today=$(merges_today)
  [ "$today" -lt "$allowance" ] ||
    { echo "ready: $today merge(s) today, the limit is $allowance"; held=1; }

  # the base must not have moved under the evidence
  local base base_sha
  base=$(gh api repos/{owner}/{repo} --jq .default_branch 2>/dev/null)
  base_sha=$(gh api "repos/{owner}/{repo}/commits/$base" --jq .sha 2>/dev/null)
  [ "$base_sha" = "$(jq -r '.base_sha // ""' "$evidence")" ] ||
    { echo "ready: $base moved since the checks ran, so they have to run again"; held=1; }
  return $held
}

# ------------------------------------------------------------- the merge

merge() {  # merge <issue>
  local issue=$1 dir evidence why
  dir="$(state_dir)/issues/$issue"; evidence="$dir/checked.json"
  if ! why=$(ready "$issue"); then
    say "#$issue: not merged"
    printf '%s\n' "$why" >&2
    return 1
  fi
  local pr head category base base_sha method result
  pr=$(jq -r .pr "$evidence"); head=$(jq -r .head "$evidence")
  category=$(jq -r .category "$evidence")
  base=$(gh api repos/{owner}/{repo} --jq .default_branch)
  base_sha=$(gh api "repos/{owner}/{repo}/commits/$base" --jq .sha)
  method=$(setting .merge.method squash)

  # GitHub refuses the merge when the PR has moved since, so the sha is the
  # last line of defence as well as the first
  result=$(gh api -X PUT "repos/{owner}/{repo}/pulls/$pr/merge" \
    -f merge_method="$method" -f sha="$head" 2>&1) || {
    say "#$issue: GitHub refused the merge: $(head -1 <<<"$result")"; return 1; }
  local merged; merged=$(jq -r .sha <<<"$result" 2>/dev/null)
  [ -n "$merged" ] && [ "$merged" != null ] || {
    say "#$issue: the merge returned no commit"; return 1; }

  jq -cn --arg at "$(date -u +%FT%TZ)" --argjson issue "$issue" --argjson pr "$pr" \
    --arg category "$category" --arg sha "$merged" --arg before "$base_sha" \
    --arg method "$method" \
    '{at: $at, event: "merged", issue: $issue, pr: $pr, category: $category,
      sha: $sha, before: $before, method: $method}' >>"$(merge_log)"
  say "#$issue: merged as $merged"
  printf '%s\n' "$merged"
}

# -------------------------------------------------------------- the undo

# watch: the default branch after the last merge. A branch that was green
# before and is red after gets the merge taken back out, and merging paused.
# This runs whether or not the factory itself is switched on, because undoing
# a bad merge is not work the switch governs.
watch() {
  local file last sha base
  file=$(merge_log)
  [ -f "$file" ] || { say "watch: nothing has been merged"; return 0; }
  last=$(jq -sc '[.[] | select(.event == "merged")] | last // empty' "$file")
  [ -n "$last" ] || { say "watch: nothing has been merged"; return 0; }
  sha=$(jq -r .sha <<<"$last")
  base=$(gh api repos/{owner}/{repo} --jq .default_branch 2>/dev/null) || return 1

  if jq -se --arg sha "$sha" '[.[] | select(.event == "reverted" and .sha == $sha)] | length > 0' \
       "$file" >/dev/null 2>&1; then
    say "watch: $sha was already reverted"; return 0
  fi

  local json count state
  json=$(gh api "repos/{owner}/{repo}/commits/$sha/check-runs" 2>/dev/null) || {
    say "watch: cannot read the checks on $sha"; return 1; }
  count=$(jq '.check_runs | length' <<<"$json")
  [ "$count" -gt 0 ] || { say "watch: no checks have reported on $sha yet"; return 1; }
  state=$(jq -r '[.check_runs[] | .conclusion // "pending"] | unique | join(",")' <<<"$json")
  case $state in
    *pending*|*queued*|*in_progress*|*null*) say "watch: $sha is still running ($state)"; return 1 ;;
    *failure*|*timed_out*|*cancelled*|*action_required*|*stale*) ;;
    *) say "watch: $sha is green"; return 0 ;;
  esac

  say "watch: $base broke on $sha — reverting"
  revert "$sha" "$(jq -r .method <<<"$last")" "$(jq -r .issue <<<"$last")"
}

# revert <sha> <method> <issue>: takes the merge back out of the default branch
# through a pull request of its own, because the default branch does not take a
# direct push from here either.
revert() {
  local sha=$1 method=$2 issue=$3 base branch
  base=$(gh api repos/{owner}/{repo} --jq .default_branch 2>/dev/null) || return 1
  branch="revert/$sha"
  git fetch --quiet origin "$base" || { say "revert: cannot fetch $base"; return 1; }
  git switch --quiet -C "$branch" "origin/$base" || return 1
  # a merge commit needs its mainline named; bash 3.2 treats "${flags[@]}" on
  # an empty array as unbound under `set -u`, hence the +
  local flags=()
  [ "$method" = merge ] && flags=(-m 1)
  if ! git revert --no-edit ${flags[@]+"${flags[@]}"} "$sha"; then
    git revert --abort >/dev/null 2>&1
    pause "the merge $sha could not be reverted automatically"
    say "revert: $sha does not revert cleanly — merging is paused and it needs a person"
    return 1
  fi
  git push --quiet -u origin "$branch" || { say "revert: cannot push $branch"; return 1; }
  local body url
  body=$(mktemp "${TMPDIR:-/tmp}/anorak-factory-revert.XXXXXX")
  {
    printf '## What\n\nReverts %s, which the factory merged for #%s and which\n' "$sha" "$issue"
    printf 'turned the default branch red.\n\n## Additional Info\n\n'
    printf -- '- The branch was green before the merge and failed after it.\n'
    printf -- '- Merging is paused until the owner resumes it.\n'
  } >"$body"
  if ! url=$(gh api repos/{owner}/{repo}/pulls -f title="revert: $sha, which broke $base" \
      -F body=@"$body" -f head="$branch" -f base="$base" --jq .html_url 2>&1); then
    say "revert: the revert is pushed to $branch but no PR could be opened: $(head -1 <<<"$url")"
    url=
  fi
  jq -cn --arg at "$(date -u +%FT%TZ)" --arg sha "$sha" --argjson issue "$issue" \
    --arg url "$url" --arg branch "$branch" \
    '{at: $at, event: "reverted", sha: $sha, issue: $issue, branch: $branch,
      pr_url: (if $url == "" then null else $url end)}' >>"$(merge_log)"
  pause "$sha broke the default branch"
  [ -n "$url" ] && say "revert: opened $url"
  return 0
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  [ "${1:-}" = --help ] && { awk 'NR > 1 && !/^#/ { exit } NR > 1 { print substr($0, 3) }' "$0"; exit 0; }
  case ${1:-} in
    ready) shift; ready "$@" ;;
    merge) shift; merge "$@" ;;
    watch) shift; watch "$@" ;;
    pause) shift; pause "$@" ;;
    resume) shift; resume "$@" ;;
    limit) shift; limit "$@" ;;
    *) say "merge.sh: expected ready, merge, watch, pause, resume or limit"; exit 2 ;;
  esac
fi
