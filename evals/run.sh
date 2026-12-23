#!/bin/bash
# Runs the skill trigger evals. `claude plugin eval` runs in isolation, where
# our declared dependencies (ponytail, typesafe) aren't installed, and a plugin
# with missing dependencies silently doesn't load. So it evaluates a temp copy
# of this plugin without the `dependencies` field.
# Extra args go to `claude plugin eval`, e.g. --case rust-tests --runs 1
set -eo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

mkdir "$tmp/anorak"
cp -R "$root"/{.claude-plugin,hooks,skills,evals} "$tmp/anorak/"
rm -rf "$tmp/anorak/evals/results"
jq 'del(.dependencies)' "$root/.claude-plugin/plugin.json" >"$tmp/anorak/.claude-plugin/plugin.json"

# --ablation none: Skill graders only count toward the score without the
# no-plugin baseline arm. --trust-plugin and --scaffold: the copy and its cases'
# scaffold scripts are this repo's own code.
claude plugin eval "$tmp/anorak" --ablation none --trust-plugin --scaffold \
  --output-dir "$root/evals/results/$(date +%Y%m%d-%H%M%S)" "$@"
