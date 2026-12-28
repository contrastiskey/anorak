#!/bin/bash
# Checks the codebase-overview File Index against the repo: every listed path
# exists, and every file not matched by index-ignore (gitignore syntax) is
# listed, by itself or under a listed directory (an entry ending in /). Paths
# under a "## Feature Map" heading must exist too, but don't count as listed.
# Entries are bullets `- \`path\` ...` under a "## File Index" (or "## Feature
# Map") heading in any .md file next to this script. Run from anywhere in the repo:
#   bash .claude/skills/codebase-overview/check-index.sh
set -euo pipefail

dir=$(cd "$(dirname "$0")" && pwd)
cd "$(git -C "$dir" rev-parse --show-toplevel)"
[ -f "$dir/index-ignore" ] || { echo "missing $dir/index-ignore" >&2; exit 2; }

ls_files() { git -c core.quotePath=false ls-files -c -o "$@"; }

{
  awk '/^## / { tag = /^## File Index/ ? "L" : /^## Feature Map/ ? "F" : "" }
       tag && /^- `[^`]+`/ { sub(/^- `/, ""); sub(/`.*/, ""); print tag " " $0 }' "$dir"/*.md
  # untracked files too, so a new file is caught before it's committed
  ls_files --exclude-standard | sed 's/^/A /'
  ls_files -i --exclude-from="$dir/index-ignore" | sed 's/^/I /'
} | awk '
  function exists(p,   f) {
    if (p in all) return 1
    if (p ~ /\/$/) for (f in all) if (index(f, p) == 1) return 1
    return 0
  }
  { tag = substr($0, 1, 1); path = substr($0, 3) }
  tag == "L" { listed[path]; next }
  tag == "F" { feature[path]; next }
  tag == "A" { all[path]; next }
  { ignored[path] }
  END {
    bad = 0
    for (p in listed) if (!exists(p)) { print "listed but not in repo: " p | "sort"; bad = 1 }
    for (p in feature) if (!exists(p)) { print "feature map path not in repo: " p | "sort"; bad = 1 }
    n = 0
    for (f in all) {
      if (f in ignored) continue
      n++
      covered = f in listed
      d = f
      while (!covered && (i = match(d, /[^\/]+\/?$/)) > 1) { d = substr(d, 1, i - 1); covered = d in listed }
      if (!covered) { print "missing from index: " f | "sort"; bad = 1 }
    }
    close("sort")
    if (!bad) print "index OK (" n " files)"
    exit bad
  }'
