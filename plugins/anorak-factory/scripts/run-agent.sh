#!/bin/bash
# The only place in the factory that calls a model. Swap this script for a
# Codex or opencode version and the queue, the checks, the merge and the
# report stay as they are.
#   run-agent.sh --definition <file.md> --prompt <file> --repo <dir>
#                [--stream <file.jsonl>] [--result <file.json>]
#                [--config <file>] [--settings <file>]
# ANORAK_FACTORY_AGENT_TOKEN is required: it is the only credential the agent
# gets, and without it the agent would reach GitHub as the person instead.
# The definition's frontmatter sets the model, the effort and the tools; its
# body becomes the session's appended system prompt, which is the only thing
# that may tell a skill the run is unattended.
# Prints the agent's last message to stdout.
# Exit: 0 finished, 2 bad usage, 3 the agent errored or refused, 4 usage limit.
set -uo pipefail

[ "${1:-}" = --help ] && { awk 'NR > 1 && !/^#/ { exit } NR > 1 { print substr($0, 3) }' "$0"; exit 0; }

definition= prompt= repo= stream= result= config= settings=
while [ $# -gt 0 ]; do
  case $1 in
    --definition) definition=$2; shift 2 ;;
    --prompt) prompt=$2; shift 2 ;;
    --repo) repo=$2; shift 2 ;;
    --stream) stream=$2; shift 2 ;;
    --result) result=$2; shift 2 ;;
    --config) config=$2; shift 2 ;;
    --settings) settings=$2; shift 2 ;;
    *) echo "run-agent.sh: unknown argument $1" >&2; exit 2 ;;
  esac
done
for required in definition prompt repo; do
  [ -n "${!required}" ] || { echo "run-agent.sh: --$required is required" >&2; exit 2; }
  [ "$required" = repo ] || [ -f "${!required}" ] || { echo "run-agent.sh: no such file: ${!required}" >&2; exit 2; }
done
[ -d "$repo" ] || { echo "run-agent.sh: no such directory: $repo" >&2; exit 2; }
stream=${stream:-$(mktemp "${TMPDIR:-/tmp}/anorak-factory-stream.XXXXXX")} || exit 2

# frontmatter <key>: the scalar value of a key in the definition's frontmatter
frontmatter() {
  awk -v key="$1" '
    NR == 1 && $0 == "---" { inside = 1; next }
    inside && $0 == "---" { exit }
    inside && index($0, key ":") == 1 { sub("^" key ":[ \t]*", ""); print; exit }
  ' "$definition"
}
# the body, which is everything after the frontmatter
system_prompt() { awk 'body { print } /^---$/ { if (++fences == 2) body = 1 }' "$definition"; }

model=$(frontmatter model)
effort=$(frontmatter effort)
tools=$(frontmatter tools | tr -d ' ' | tr ',' '\n' | grep . )
[ -n "$model" ] && [ -n "$effort" ] && [ -n "$tools" ] || {
  echo "run-agent.sh: $definition needs model, effort and tools in its frontmatter" >&2
  exit 2
}

# Read is granted repo-wide, so the credentials the agent has no business in
# are denied by path. A rule path that starts with // is absolute. This binds
# the Read tool only: a shell command reads what the process can read, and
# there is no sandbox here to stop one.
denied=()
if [ -n "$config" ] && [ -f "$config" ]; then
  while IFS= read -r path; do
    [ -n "$path" ] || continue
    denied+=("Read(/${path/#\~/$HOME})")
  done < <(jq -r '.agent.denied_reads // [] | .[]' "$config")
fi

# Bash is granted per command rather than wholesale. It is not a credential
# fence — `python3 -c`, `make` and `git --upload-pack=` all run arbitrary code,
# and the work needs every one of them — but it keeps the obvious ways of
# sending something out (curl, wget, nc, ssh, scp, base64 to a socket) off the
# table, so what a bad run can read it cannot easily post.
bash_rules=()
if [ -n "$config" ] && [ -f "$config" ]; then
  while IFS= read -r pattern; do
    [ -n "$pattern" ] || continue
    bash_rules+=("Bash($pattern)")
  done < <(jq -r '.agent.bash // [] | .[]' "$config")
fi

# The agent's own credential, and nothing else. A permission deny rule only
# stops the Read tool, so `cat ~/.config/gh/hosts.yml` would walk straight
# past it — the sandbox profile's denyRead is the fence that holds a shell
# command, and these three variables are what keeps git and gh off the
# person's login even for the pushes that have to leave the sandbox.
[ -n "${ANORAK_FACTORY_AGENT_TOKEN:-}" ] || {
  echo "run-agent.sh: ANORAK_FACTORY_AGENT_TOKEN is not set — refusing to run an agent with the person's own credentials" >&2
  exit 2
}
# The agent's credentials only work over HTTPS, and an ssh remote would push
# with the person's key instead, as the person.
origin_url=$(git -C "$repo" remote get-url origin 2>/dev/null)
case ${origin_url:-none} in
  https://*) ;;
  *) echo "run-agent.sh: origin is '${origin_url:-unset}'; the agent can only push over https" >&2
     exit 2 ;;
esac

# Everything git needs, in the environment and nowhere else: writing the
# helper into .git/config would outlive the run and break the person's own
# sessions, where GH_TOKEN is unset and this helper would answer with an empty
# password instead of letting git prompt. Entry 0 clears any helper the repo
# or the machine already configured, including a keychain.
agent_env=(
  "GH_TOKEN=$ANORAK_FACTORY_AGENT_TOKEN"
  "GITHUB_TOKEN=$ANORAK_FACTORY_AGENT_TOKEN"
  "GH_CONFIG_DIR=$(mktemp -d "${TMPDIR:-/tmp}/anorak-factory-gh.XXXXXX")"
  "GIT_CONFIG_GLOBAL=/dev/null"
  "GIT_CONFIG_SYSTEM=/dev/null"
  "GIT_TERMINAL_PROMPT=0"
  "GIT_CONFIG_COUNT=2"
  "GIT_CONFIG_KEY_0=credential.helper"
  "GIT_CONFIG_VALUE_0="
  "GIT_CONFIG_KEY_1=credential.helper"
  'GIT_CONFIG_VALUE_1=!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f'
  # with no global config there is no identity either, and `git commit` would
  # fail with "unable to auto-detect email address"
  "GIT_AUTHOR_NAME=${ANORAK_FACTORY_AGENT_NAME:-anorak-factory}"
  "GIT_AUTHOR_EMAIL=${ANORAK_FACTORY_AGENT_EMAIL:-anorak-factory@users.noreply.github.com}"
  "GIT_COMMITTER_NAME=${ANORAK_FACTORY_AGENT_NAME:-anorak-factory}"
  "GIT_COMMITTER_EMAIL=${ANORAK_FACTORY_AGENT_EMAIL:-anorak-factory@users.noreply.github.com}"
)

# --tools fixes the built-in tools, --permission-mode dontAsk denies every call
# no rule allows (so no WebFetch, no subagents, nothing to prompt a person
# who is not there), and --strict-mcp-config with an empty config starts no MCP
# server, whatever the machine has configured.
tool_list=()
allow_list=()
while IFS= read -r tool; do
  [ -n "$tool" ] || continue
  tool_list+=("$tool")
  # Bash is allowed by pattern when the config names any, so that the allow
  # list is the command list and nothing else gets a shell
  if [ "$tool" = Bash ] && [ ${#bash_rules[@]} -gt 0 ]; then
    allow_list+=("${bash_rules[@]}")
  else
    allow_list+=("$tool")
  fi
done <<<"$tools"
(
  cd "$repo" || exit 2
  env "${agent_env[@]}" claude -p "$(cat "$prompt")" \
    --append-system-prompt "$(system_prompt)" \
    --model "$model" --effort "$effort" \
    --output-format stream-json --verbose \
    --tools "${tool_list[@]}" \
    --allowedTools "${allow_list[@]}" \
    ${denied[0]+--disallowedTools} ${denied[0]+"${denied[@]}"} \
    --permission-mode dontAsk \
    --strict-mcp-config --mcp-config '{"mcpServers":{}}' \
    ${settings:+--settings} ${settings:+"$settings"}
) >"$stream" 2>"$stream.err"
status=$?

# One result event ends a finished run. Its absence means the run did not
# finish, which counts as a failure like any other missing evidence.
event=$(jq -c 'select(.type == "result")' "$stream" 2>/dev/null | tail -1)
text=$(jq -r '.result // ""' <<<"${event:-{\}}" 2>/dev/null)
cost=$(jq -r '.total_cost_usd // 0' <<<"${event:-{\}}" 2>/dev/null)
turns=$(jq -r '.num_turns // 0' <<<"${event:-{\}}" 2>/dev/null)
subtype=$(jq -r '.subtype // "none"' <<<"${event:-{\}}" 2>/dev/null)
is_error=$(jq -r 'if has("is_error") then .is_error else true end' <<<"${event:-{\}}" 2>/dev/null)

# shortcut: a usage limit is recognised from the text the CLI prints, because
# there is no machine-readable signal for it; widen the pattern if a future
# version words it differently.
# It is read from the error stream and from a failed run's own result, never
# from the transcript: that holds the issue text and every tool result, so a
# repo with the words "rate limit" in it would stop the queue on every pass.
limit=false
said_limit='usage limit|rate limit|quota exceeded|limit reached'
if grep -qiE "$said_limit" "$stream.err" 2>/dev/null; then
  limit=true
elif [ "$is_error" = true ] && grep -qiE "$said_limit" <<<"$text"; then
  limit=true
fi

if [ -n "$result" ]; then
  jq -n --arg text "$text" --argjson cost "${cost:-0}" --argjson turns "${turns:-0}" \
    --arg subtype "$subtype" --argjson limit "$limit" --argjson status "$status" \
    '{text: $text, cost_usd: $cost, turns: $turns, subtype: $subtype,
      usage_limit: $limit, exit_status: $status}' >"$result"
fi

printf '%s\n' "$text"
[ "$limit" = true ] && exit 4
[ -n "$event" ] && [ "$is_error" = false ] && [ "$subtype" = success ] || exit 3
exit 0
