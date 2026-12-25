#!/bin/bash
# Reports whether this repo is set up for the factory to be switched on:
# pass, missing or unknown for the readiness audit, the default branch's rules,
# the switch, the config, the agent definitions, the agent profile and the
# agent's token. Reads config and the GitHub API; changes nothing.
#   bash check-setup.sh [--json] [--readiness <path to check-readiness.sh>]
# Exit: 0 everything passes, 1 something is missing, 2 only unknowns left.
# An unknown is not a pass: setup refuses to switch the factory on below 0,
# because a rule nobody can read is a rule nobody is kept to.
set -uo pipefail

[ "${1:-}" = --help ] && { awk 'NR > 1 && !/^#/ { exit } NR > 1 { print substr($0, 3) }' "$0"; exit 0; }
json=false readiness=
while [ $# -gt 0 ]; do
  case $1 in
    --json) json=true; shift ;;
    --readiness) readiness=$2; shift 2 ;;
    *) echo "check-setup.sh: unknown argument $1" >&2; exit 2 ;;
  esac
done

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cd "$(git rev-parse --show-toplevel 2>/dev/null || echo .)" || exit 2

# find_readiness: anorak's audit script, beside this plugin in the repo or in
# the plugin cache, where an installed plugin sits under its own version
# directory (<cache>/<marketplace>/<plugin>/<version>/).
find_readiness() {
  local candidate
  for candidate in \
      "$here/../../anorak/skills/claude-code-setup/check-readiness.sh" \
      "$(ls -d "$here"/../../../anorak/*/skills/claude-code-setup/check-readiness.sh 2>/dev/null |
         sort -V | tail -1)"; do
    [ -n "$candidate" ] && [ -f "$candidate" ] && { printf '%s' "$candidate"; return 0; }
  done
  return 1
}
[ -n "$readiness" ] || readiness=$(find_readiness)
config=${FACTORY_CONFIG:-.claude/anorak-factory.json}
profile=${FACTORY_AGENT_SETTINGS:-.claude/anorak-factory-agent.json}
agents=${FACTORY_AGENTS:-.claude/agents}

rows=()
report() { rows+=("$1	$2	$3"); }
gh_err() { local m=${1##*gh: }; printf '%s' "${m%%$'\n'*}"; }

# the readiness audit, which has to pass in full — its own unknowns included
if [ -z "$readiness" ]; then
  report missing readiness "anorak's check-readiness.sh not found — is the anorak plugin installed?"
elif [ ! -f "$readiness" ]; then
  report missing readiness "no such file: $readiness"
else
  audit=$(bash "$readiness" 2>&1); case $? in
    0) report pass readiness "every item passes" ;;
    1) report missing readiness "$(grep -c '^missing' <<<"$audit" | tr -d ' ') item(s) missing" ;;
    *) report unknown readiness "$(grep -c '^unknown' <<<"$audit" | tr -d ' ') item(s) unknown" ;;
  esac
fi

# the config, the definitions and the profile this repo was set up with
if ! [ -f "$config" ]; then
  report missing config "no $config (run /anorak-factory:setup)"
elif ! jq -e '.categories and .limits and .guard.protected_paths' "$config" >/dev/null 2>&1; then
  report missing config "$config is missing categories, limits or guard paths"
else
  report pass config "$config"
fi

found=0
for role in factory-implementer factory-reviewer; do
  if [ -f "$agents/$role.md" ] &&
     grep -qE '^model:' "$agents/$role.md" && grep -qE '^effort:' "$agents/$role.md" &&
     grep -qE '^tools:' "$agents/$role.md"; then
    found=$((found + 1))
  fi
done
case $found in
  2) report pass agents "$agents/factory-{implementer,reviewer}.md" ;;
  *) report missing agents "$((2 - found)) definition(s) missing or without model, effort and tools" ;;
esac

if ! [ -f "$profile" ]; then
  report missing profile "no $profile — nothing keeps an agent out of the person's credentials"
else
  # Every deny rule the plugin's own template ships, so the required set cannot
  # drift from it. These bind the Read and Edit tools only — with no sandbox,
  # a shell command reads whatever the process can read — so this row says the
  # rules are in place, not that the credentials are out of reach.
  template=$here/../templates/agent-settings.json
  absent=()
  while IFS= read -r rule; do
    [ -n "$rule" ] || continue
    jq -e --arg r "$rule" '.permissions.deny | index($r)' "$profile" >/dev/null 2>&1 ||
      absent+=("$rule")
  done < <(jq -r '.permissions.deny // [] | .[]' "$template" 2>/dev/null)
  if [ ${#absent[@]} -gt 0 ]; then
    report missing profile "$profile is missing ${#absent[@]} deny rule(s), starting with ${absent[0]}"
  elif [ "$(jq -r '.sandbox.enabled' "$profile" 2>/dev/null)" = true ]; then
    report pass profile "$profile, with a sandbox of its own as well"
  else
    report pass profile "$profile (deny rules only; a shell command is not bound by them)"
  fi
fi

# the agent's shell: a config with no command list hands it an unrestricted one
if [ ! -f "$config" ]; then
  : # already reported above
elif [ "$(jq -r '(.agent.bash // []) | length' "$config" 2>/dev/null)" = 0 ]; then
  report missing bash "$config lists no agent.bash commands, which is an unrestricted shell"
else
  extra=$(jq -r '[(.permissions.allow // [])[] | select(startswith("Bash("))] | length' \
    .claude/settings.json 2>/dev/null)
  if [ -n "$extra" ] && [ "$extra" != 0 ]; then
    report unknown bash "$(jq -r '(.agent.bash | length)' "$config") command(s) allowed, and this repo's own settings add $extra more Bash rule(s) the agent will also get"
  else
    report pass bash "$(jq -r '(.agent.bash | length)' "$config") command(s), and no Bash rules in this repo's settings"
  fi
fi

# the switch, which exists before anything can be turned on
switch=$(jq -r '.switch_variable // "ANORAK_FACTORY"' "$config" 2>/dev/null)
if value=$(gh api "repos/{owner}/{repo}/actions/variables/${switch:-ANORAK_FACTORY}" --jq .value 2>&1); then
  report pass switch "$switch is '$value'"
elif grep -qi 'not found\|404' <<<"$value"; then
  report missing switch "$switch does not exist (setup creates it as 'off')"
else
  report unknown switch "$(gh_err "$value")"
fi

# the default branch's rules, which are what stops the agents' token
if ! base=$(gh api repos/{owner}/{repo} --jq .default_branch 2>&1); then
  report unknown branch "$(gh_err "$base")"
else
  private=$(gh api repos/{owner}/{repo} --jq .private 2>/dev/null)
  if rules=$(gh api "repos/{owner}/{repo}/rules/branches/$base" 2>&1); then
    kinds=$(jq -r '.[].type' <<<"$rules" 2>/dev/null | sort -u)
    # These rules keep an accidental push off the default branch. They do not
    # contain an agent running as the owner, which can merge its own pull
    # request or delete the ruleset outright — the token row says so.
    bypass= unreadable=
    for ruleset in $(jq -r '[.[].ruleset_id] | unique | .[]' <<<"$rules" 2>/dev/null); do
      if ! body=$(gh api "repos/{owner}/{repo}/rulesets/$ruleset" 2>/dev/null); then
        unreadable="${unreadable:+$unreadable, }#$ruleset"; continue
      fi
      # GitHub sends bypass_actors only to a caller with write access to the
      # ruleset; absent is not empty, and an unknown is not a pass
      if ! jq -e 'has("bypass_actors")' <<<"$body" >/dev/null 2>&1; then
        unreadable="${unreadable:+$unreadable, }#$ruleset (no bypass_actors in the response)"
        continue
      fi
      actors=$(jq -r '[.bypass_actors[] | .actor_type + "/" + (.bypass_mode // "always")] | join(", ")' \
        <<<"$body" 2>/dev/null)
      [ -n "$actors" ] && bypass="${bypass:+$bypass; }#$ruleset: $actors"
    done
    if [ -n "$unreadable" ]; then
      report unknown branch "$base has rules, but their bypass list could not be read ($unreadable)"
    elif [ -n "$bypass" ]; then
      report missing branch "$base has rules, but they can be bypassed ($bypass) — and the agent runs as whoever can"
    elif grep -qx pull_request <<<"$kinds" && grep -qx non_fast_forward <<<"$kinds"; then
      report pass branch "$base requires a pull request and refuses force pushes, with no bypass (which stops a mistake, not a steered run)"
    elif [ -n "$kinds" ]; then
      report missing branch "$base has rules but not both pull_request and non_fast_forward ($(tr '\n' ' ' <<<"$kinds"))"
    elif [ "$private" = true ]; then
      report missing branch "$base has no rules; on a private repo they need a paid GitHub plan"
    else
      report missing branch "$base has no rule keeping the agent from pushing or merging there"
    fi
  else
    report unknown branch "$(gh_err "$rules")"
  fi
fi

# the agent's credentials: a token of its own, or the owner's. Neither is a
# security boundary without a sandbox — a shell command can read ~/.config/gh
# either way — so this row reports which it is rather than demanding one.
if [ -z "${ANORAK_FACTORY_AGENT_TOKEN:-}" ]; then
  if login=$(gh api user --jq .login 2>&1); then
    report pass token "no agent token: runs as $login, so a run could merge its own PR or change the rules — the factory's own controls are rules it follows, not limits"
  else
    report missing token "no agent token, and gh is not logged in either: $(gh_err "$login")"
  fi
elif ! login=$(GH_TOKEN=$ANORAK_FACTORY_AGENT_TOKEN gh api user --jq .login 2>&1); then
  report missing token "the token does not authenticate: $(gh_err "$login")"
elif GH_TOKEN=$ANORAK_FACTORY_AGENT_TOKEN \
     gh api repos/{owner}/{repo}/actions/permissions >/dev/null 2>&1; then
  report missing token "the token can read repo settings, so it is not limited to contents and pull requests"
else
  # A fine-grained token does not publish its permission list, so the probe
  # above only proves it is not an admin token. The rest is the owner's own
  # check, recorded in the config against the account it was checked for — a
  # different login means it was never checked for this token.
  expected=$(jq -r '.agent.token_login // ""' "$config" 2>/dev/null)
  confirmed=$(jq -r '.agent.token_confirmed' "$config" 2>/dev/null)
  if [ -z "$expected" ] || [ "$confirmed" != true ]; then
    report unknown token "authenticates as $login and is not an admin token; set agent.token_login to $login and agent.token_confirmed to true once its permissions are Contents: write and Pull requests: write only"
  elif [ "$expected" != "$login" ]; then
    report unknown token "the token authenticates as $login, but the config confirms $expected"
  else
    report pass token "$login, confirmed in the config, and not an admin token"
  fi
fi

missing=$(printf '%s\n' "${rows[@]}" | grep -c '^missing')
unknown=$(printf '%s\n' "${rows[@]}" | grep -c '^unknown')
status=ready
[ "$unknown" -gt 0 ] && status=unknown
[ "$missing" -gt 0 ] && status=missing

if $json; then
  printf '%s\n' "${rows[@]}" |
    jq -Rn --arg status "$status" '{status: $status, items: [inputs | split("\t") | {status: .[0], item: .[1], detail: .[2]}]}'
else
  printf '%s\n' "${rows[@]}" | awk -F'\t' '{ printf "%-8s %-10s %s\n", $1, $2, $3 }'
fi

[ "$missing" -gt 0 ] && exit 1
[ "$unknown" -gt 0 ] && exit 2
exit 0
