#!/bin/bash
# The only place in the factory that calls a model. Swap this script for a
# Codex or opencode version and the queue, the checks, the merge and the
# report stay as they are.
#   run-agent.sh --definition <file.md> --prompt <file> --repo <dir>
#                [--stream <file.jsonl>] [--result <file.json>]
#                [--config <file>] [--settings <file>]
# ANORAK_FACTORY_AGENT_TOKEN is optional. Set, it is the only credential the
# agent gets. Unset, the agent uses the person's own gh and git, which is the
# normal shape for a factory running on their machine — see the comment on the
# environment below for what that does and does not change.
# The definition's frontmatter sets the model, the effort and the tools; its
# body becomes the session's appended system prompt, which is the only thing
# that may tell a skill the run is unattended.
# Prints the agent's last message to stdout.
# Exit: 0 finished, 2 bad usage, 3 the agent errored or refused, 4 usage limit.
set -uo pipefail

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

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
# runner_notes: what this script and factory.sh set up around the agent. They
# come from the plugin rather than the definition, so a repo set up with an
# older definition still gets them.
runner_notes() {
  cat <<'NOTES'

## How the runner set this session up

- You are in your own git worktree of the repo, on your issue's branch, made
  fresh for this run from the commit named in the prompt. The owner's checkout
  is elsewhere, and nothing you leave here reaches another issue.
- If the repo has a `.venv`, it is already active: its `bin` is first on PATH
  and VIRTUAL_ENV is set. Never run `source .venv/bin/activate` — this session
  refuses `source` — even where the repo's instructions say to; run the command
  that follows it on its own.
- Edit and Write work on the repo's own skills under `.claude/skills/`, such
  as the codebase overview: keep them up to date as the repo's instructions
  ask. The rest of `.claude/` — agent definitions, settings, the factory's
  config — is refused, and the factory holds any pull request that changes it.
- Commands run when every part of them is on the factory's command list, also
  with leading variables such as `IS_LOCAL=true python manage.py test`. A
  command with `$(...)`, backticks, a `( ... )` subshell or a heredoc is
  refused, so run its parts on their own. Edit files with the Edit tool, not
  `sed -i`.
- Write a pull request's description to a file and pass `--body-file` to
  `gh pr create`: a description with backticks on the command line is refused.
- If you cannot run the tests or another check here — a command refused, a
  service such as a database missing — that is not a reason to stop. Finish
  the change, push it and open the pull request: the factory reruns every
  check itself on the pushed commit, and CI runs too. Say in the pull request
  and in a comment on the issue (`gh issue comment <n> --body-file <file>`)
  what you could not run and why, and report `implemented` or `deviated` as
  usual, never `blocked` for this alone.
NOTES
}
system_prompt() {
  awk 'body { print } /^---$/ { if (++fences == 2) body = 1 }' "$definition"
  runner_notes
}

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

# Bash is granted per command rather than wholesale. This is not a security
# boundary and must not be described as one: `python3 -c` can open a socket,
# `git -c alias.x='!<command>' x` runs a shell, and `make` runs whatever the
# Makefile says — a steered run can send anything it reads to any host. What
# the list does is keep a careless run from reaching for curl or ssh, and make
# the agent's shell usage legible in the log.
bash_rules=()
if [ -n "$config" ] && [ -f "$config" ]; then
  while IFS= read -r pattern; do
    [ -n "$pattern" ] || continue
    bash_rules+=("Bash($pattern)")
  done < <(jq -r '.agent.bash // [] | .[]' "$config")
fi

# The agent's credentials. With no sandbox, a separate token is not a security
# boundary: a shell command can read `~/.config/gh` and use the person's login
# whatever is set here, and the work needs `python3`, `make` and `git`, each of
# which runs arbitrary code. What a separate token still buys is narrower —
# a confused run cannot reach another repo or a workflow file by mistake, and
# its commits and pull requests are legibly not the person's. Nothing here
# stops a deliberate one: what it may push or merge is GitHub's permissions.
#
# So: a token when there is one, the person's own gh and git when there is
# not. On a factory running on someone's own machine the second is the normal
# case, and refusing to start without a token only gets in the way.
# The repo's owner authors the work and the agent co-authors it, the same way
# a session's own commits read: the person is answerable for what lands, and
# the `Co-Authored-By:` trailer the agent definition asks for is what makes an
# unattended run legible in `git log`. The identity is read here because a
# token run suppresses the global config, where git would otherwise find it.
author_name=$(git -C "$repo" config user.name 2>/dev/null)
author_email=$(git -C "$repo" config user.email 2>/dev/null)
agent_env=(
  "GIT_TERMINAL_PROMPT=0"
)
# The repo's virtualenv, active the way `source .venv/bin/activate` would make
# it: the agent cannot run `source`, which no command rule allows.
[ -d "$repo/.venv/bin" ] && agent_env+=("VIRTUAL_ENV=$repo/.venv" "PATH=$repo/.venv/bin:$PATH")
# An inherited `commit.gpgsign = true` either fails (no key for the committer)
# or waits for a passphrase nobody will type, and a repo-level setting survives
# even when the global config is suppressed. Entry 0 is always this; a token
# run appends its credential helper after it.
git_config=("commit.gpgsign" "false")
if [ -n "$author_name" ] && [ -n "$author_email" ]; then
  agent_env+=(
    "GIT_AUTHOR_NAME=$author_name"
    "GIT_AUTHOR_EMAIL=$author_email"
    "GIT_COMMITTER_NAME=$author_name"
    "GIT_COMMITTER_EMAIL=$author_email"
  )
elif [ -n "${ANORAK_FACTORY_AGENT_TOKEN:-}" ]; then
  # with the global config suppressed and nothing to put in its place, the
  # agent's first `git commit` would fail with "unable to auto-detect email"
  echo "run-agent.sh: no git user.name/user.email to author the work with" >&2
  exit 2
fi

if [ -n "${ANORAK_FACTORY_AGENT_TOKEN:-}" ]; then
  # A token of its own: no stored login is consulted, and the helper lives in
  # the environment rather than in .git/config, where it would outlive the run
  # and answer the person's own sessions with an empty password. Entry 0
  # clears any helper the repo or the machine already configured.
  origin_url=$(git -C "$repo" remote get-url origin 2>/dev/null)
  case ${origin_url:-none} in
    https://*) ;;
    *) echo "run-agent.sh: origin is '${origin_url:-unset}'; a token can only push over https" >&2
       exit 2 ;;
  esac
  agent_env+=(
    "GH_TOKEN=$ANORAK_FACTORY_AGENT_TOKEN"
    "GITHUB_TOKEN=$ANORAK_FACTORY_AGENT_TOKEN"
    "GH_CONFIG_DIR=$(mktemp -d "${TMPDIR:-/tmp}/anorak-factory-gh.XXXXXX")"
    "GIT_CONFIG_GLOBAL=/dev/null"
    "GIT_CONFIG_SYSTEM=/dev/null"
  )
  git_config+=(
    "credential.helper" ""
    "credential.helper" '!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f'
  )
fi

# GIT_CONFIG_COUNT with one KEY/VALUE pair per entry, which is the only way to
# set git config for a process without writing it to a file somebody keeps
agent_env+=("GIT_CONFIG_COUNT=$(( ${#git_config[@]} / 2 ))")
index=0
while [ $index -lt ${#git_config[@]} ]; do
  agent_env+=("GIT_CONFIG_KEY_$(( index / 2 ))=${git_config[$index]}")
  agent_env+=("GIT_CONFIG_VALUE_$(( index / 2 ))=${git_config[$((index + 1))]}")
  index=$((index + 2))
done

# --tools fixes the built-in tools. What no rule allows goes to approver.py as
# the permission prompt, in place of the person who is not there: it approves
# edits of the repo's own skills under .claude/skills/ and denies everything
# else (so no WebFetch, no subagents). That is dontAsk plus one exception, and
# dontAsk cannot carry it: Claude Code protects .claude/ and, in that mode,
# denies a write there before any rule or hook is read. --strict-mcp-config
# with a config naming only the approver starts no other MCP server, whatever
# the machine has configured. --setting-sources project keeps
# the person's own ~/.claude/settings.json out of it: --allowedTools adds to
# whatever the loaded settings allow, so a `Bash(curl *)` rule of theirs would
# otherwise apply to the agent too. The repo's own settings still load, which
# is where the plugins this agent needs have to be enabled.
tool_list=()
allow_list=()
while IFS= read -r tool; do
  [ -n "$tool" ] || continue
  tool_list+=("$tool")
  # Bash is allowed by pattern when the config names any, so that the allow
  # list is the command list and nothing else gets a shell
  if [ "$tool" = Bash ]; then
    # no fallback to a bare `Bash` grant: a config without a command list
    # would otherwise hand the agent an unrestricted shell by omission
    [ ${#bash_rules[@]} -gt 0 ] || {
      echo "run-agent.sh: the definition grants Bash but the config lists no agent.bash commands" >&2
      exit 2
    }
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
    --permission-mode default \
    --permission-prompt-tool mcp__anorak-factory__approve \
    --setting-sources project \
    --strict-mcp-config --mcp-config "$(jq -cn --arg py "$here/approver.py" --arg repo "$repo" --arg config "$config" \
      '{mcpServers: {"anorak-factory": {command: "python3", args: [$py, $repo, $config]}}}')" \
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
