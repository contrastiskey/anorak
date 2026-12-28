#!/bin/bash
# Stop hook: runs the project's codebase-overview index check (written by
# /liv:claude-code-setup) and, when the File Index no longer matches the repo
# or the Feature Map names a path that is gone, asks Claude to fix it. Blocks once per session for the same report, so
# drift the user chose to leave doesn't come back every turn, and it can't loop.
input=$(cat)
sid=$(jq -r '.session_id // ""' <<<"$input")
case $sid in '' | *[!A-Za-z0-9_-]*) exit 0 ;; esac
[[ $(jq -r '.stop_hook_active // false' <<<"$input") == true ]] && exit 0

check="${CLAUDE_PROJECT_DIR:-.}/.claude/skills/codebase-overview/check-index.sh"
[[ -f $check ]] || exit 0
report=$(bash "$check" 2>&1) && exit 0
report=$(head -n 50 <<<"$report")

dir=${TMPDIR:-/tmp}
flag="${dir%/}/claude-index-reported-$sid"
sum=$(cksum <<<"$report")
[[ $(cat "$flag" 2>/dev/null) == "$sum" ]] && exit 0
echo "$sum" >"$flag" || exit 0

jq -n --arg report "$report" --arg check "$check" '{decision: "block", reason: "The codebase-overview File Index or Feature Map no longer matches the repo (\($check)):\n\($report)\n\nUpdate .claude/skills/codebase-overview/ (SKILL.md, or its index-*.md files in a split index): add a one-line entry for each missing file in its group, fix or remove each entry that no longer exists, point each Feature Map path that no longer exists (features.md) at the file that now implements that feature or remove it, and add a pattern to index-ignore only for files that are generated, vendored, lockfiles or migrations. Then run the check again. If the user asked you not to touch the overview, leave it."}'
