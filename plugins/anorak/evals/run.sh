#!/bin/bash
# Runs the skill trigger evals.
# Extra args go to `claude plugin eval`, e.g. --case rust-tests --runs 1
set -eo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)

# --ablation none: Skill graders only count toward the score without the
# no-plugin baseline arm. --trust-plugin and --scaffold: the plugin and its
# cases' scaffold scripts are this repo's own code.
claude plugin eval "$root" --ablation none --trust-plugin --scaffold \
  --output-dir "$root/evals/results/$(date +%Y%m%d-%H%M%S)" "$@"
