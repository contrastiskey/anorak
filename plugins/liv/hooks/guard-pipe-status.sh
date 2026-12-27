#!/bin/bash
# PreToolUse hook for Bash: refuses a command that pipes into tail and then
# acts on the exit status with && or ||. A pipeline's status is its last
# command's, so `ruff format --check . | tail -1 && git commit` commits when the
# check fails. Passes once the command sets pipefail. head is left alone: under
# pipefail its early exit fails the command before it with SIGPIPE.
cmd=$(jq -r '.tool_input.command // ""')
[[ $cmd != *pipefail* && $cmd =~ (^|[^|])\|[[:space:]]*tail([[:space:]][^|\;\&]*)?(\&\&|\|\|) ]] || { echo '{}'; exit 0; }
jq -n '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny",
  permissionDecisionReason: "This pipes into tail and then branches on the exit status, which is tail'"'"'s, so a failing command before it counts as passing. Start the command with `set -o pipefail; ` or drop the tail."}}'
