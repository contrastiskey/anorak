#!/bin/bash
# Reports whether a repo is ready to be worked in with little oversight:
# pass, missing or unknown for tests, coverage, lint, format, type checks, CI
# on pull requests and a codebase overview.
# No model calls. It reads config only and never runs the suite, so a coverage
# or test "pass" means the repo has the command and the minimum configured,
# not that today's run meets it; CI is what enforces them.
#   bash check-readiness.sh [--json]
# Exit: 0 everything passes, 1 something is missing, 2 only unknowns left.
set -uo pipefail

[ "${1:-}" = --help ] && { awk 'NR > 1 && !/^#/ { exit } NR > 1 { print substr($0, 3) }' "$0"; exit 0; }
json=false
[ "${1:-}" = --json ] && json=true

cd "$(git rev-parse --show-toplevel 2>/dev/null || echo .)" || exit 2

workflows=(.github/workflows/*.yml .github/workflows/*.yaml)
runners=(Makefile makefile GNUmakefile justfile Taskfile.yml package.json noxfile.py tox.ini "${workflows[@]}")
pycfg=(pyproject.toml setup.cfg tox.ini pytest.ini)

# probe <regex|-> <file>...: prints the first file that exists (and matches)
probe() {
  local re=$1 f
  shift
  for f in "$@"; do
    [ -f "$f" ] || continue
    [ "$re" = - ] || grep -qE -- "$re" "$f" 2>/dev/null || continue
    printf '%s\n' "$f"
    return 0
  done
  return 1
}

# runs <regex>: the first build or CI file that runs a matching command
runs() { probe "$1" "${runners[@]}"; }

# has <pathspec>...: true when the repo holds a matching file
has() {
  local p
  for p in "$@"; do
    if git rev-parse --git-dir >/dev/null 2>&1; then
      git ls-files -c -o --exclude-standard -- "$p" | grep -q . && return 0
    else
      find . -name node_modules -prune -o -name "${p##*/}" -print -quit | grep -q . && return 0
    fi
  done
  return 1
}

rows=()
report() { rows+=("$1	$2	$3"); }

py=$(probe - pyproject.toml setup.py requirements*.txt requirements/*.txt)
rs=$(probe - Cargo.toml)
go=$(probe - go.mod)
node=$(probe - package.json)

# tests run with one command
if f=$(probe '^test:' Makefile makefile GNUmakefile); then
  report pass tests "make test ($f)"
elif [ -n "$py" ] && has '*test_*.py' '*_test.py'; then
  if [ -f manage.py ]; then
    report pass tests "python manage.py test"
  else
    report pass tests "pytest"
  fi
elif [ -n "$rs" ] && { has '*tests/*.rs' || git grep -qE '#\[(tokio::)?test\]' -- '*.rs' 2>/dev/null; }; then
  report pass tests "cargo test"
elif [ -n "$go" ] && has '*_test.go'; then
  report pass tests "go test ./..."
elif [ -n "$node" ] && probe '"test" *:' package.json >/dev/null; then
  report pass tests "npm test"
elif f=$(runs 'pytest|cargo (test|nextest)|go test|npm (run )?test|test[-_a-z]*\.py|tests?/'); then
  report pass tests "$f runs the tests"
elif [ -z "$py$rs$go$node" ]; then
  report unknown tests "no stack recognized (Python, Rust, Go, Node)"
else
  report missing tests "no test command or test files found"
fi

# coverage with a minimum the repo sets
if f=$(probe 'cov-fail-under|fail_under|coverageThreshold|--fail-under|threshold' "${pycfg[@]}" package.json codecov.yml .codecov.yml "${workflows[@]}" Makefile jest.config.js vitest.config.ts); then
  report pass coverage "minimum set in $f (enforced when the suite runs)"
elif f=$(probe 'pytest-cov|--cov|\bcoverage\b|tarpaulin|llvm-cov|coverprofile|collectCoverage|nyc|c8' "${pycfg[@]}" package.json "${runners[@]}"); then
  report unknown coverage "measured ($f), no minimum set"
else
  report missing coverage "not measured"
fi

# lint
if f=$(probe '\[tool\.ruff|\[tool\.flake8|\[flake8\]|\[tool\.pylint|\[lints' "${pycfg[@]}" Cargo.toml) ||
  f=$(probe - ruff.toml .ruff.toml .flake8 .pylintrc .golangci.yml .golangci.yaml .golangci.toml clippy.toml biome.json eslint.config.js eslint.config.mjs .eslintrc .eslintrc.js .eslintrc.json .eslintrc.yml) ||
  f=$(probe '"eslintConfig"' package.json) ||
  f=$(runs 'ruff check|flake8|pylint|cargo clippy|golangci-lint|go vet|eslint|biome (check|lint)'); then
  report pass lint "$f"
else
  report missing lint "no linter configured"
fi

# format
if f=$(probe '\[tool\.black|\[tool\.ruff' pyproject.toml) ||
  f=$(probe - .prettierrc .prettierrc.json .prettierrc.yml .prettierrc.js prettier.config.js rustfmt.toml .rustfmt.toml biome.json) ||
  f=$(probe '"prettier"' package.json) ||
  f=$(runs 'ruff format|black |cargo fmt|gofmt|gofumpt|prettier|biome format|dprint'); then
  report pass format "$f"
else
  report missing format "no formatter configured"
fi

# type checks
if [ -n "$rs" ]; then
  report pass types "rustc (cargo check)"
elif [ -n "$go" ]; then
  report pass types "go build"
elif f=$(probe '\[tool\.mypy|\[mypy\]|\[tool\.pyright|\[tool\.ty' "${pycfg[@]}") ||
  f=$(probe - mypy.ini .mypy.ini pyrightconfig.json tsconfig.json) ||
  f=$(runs 'mypy|pyright|\bty check|tsc '); then
  report pass types "$f"
else
  report missing types "no type checker configured"
fi

# passed <item>: true when that item was reported pass above
passed() { printf '%s\n' "${rows[@]}" | grep -q "^pass	$1	"; }

# gaps <workflow>: the checks the repo configures that the workflow doesn't run,
# reading the workflow plus the recipes of the Makefile targets it calls (one
# level deep; npm scripts and other runners aren't followed)
gaps() {
  local text t out=()
  text=$(cat "$1")
  if [ -f Makefile ]; then
    for t in $(grep -oE 'make +[A-Za-z0-9_-]+' "$1" | awk '{ print $2 }'); do
      text+=$'\n'$(awk -v t="$t" '$0 ~ "^" t ":" { on = 1; next } on && /^\t/ { print; next } { on = 0 }' Makefile)
    done
  fi
  run() { grep -qiE "$1" <<<"$text"; }
  passed lint && ! run 'ruff check|flake8|pylint|clippy|golangci|go vet|eslint|biome|pre-commit' && out+=(lint)
  passed format && ! run 'ruff format|black|cargo fmt|gofmt|gofumpt|prettier|biome|dprint|pre-commit' && out+=(format)
  [ -z "$rs$go" ] && passed types && ! run 'mypy|pyright|ty check|tsc' && out+=(types)
  passed coverage && ! run 'cov|tarpaulin|coverprofile' &&
    ! probe 'addopts.*--cov' "${pycfg[@]}" >/dev/null && out+=(coverage)
  [ ${#out[@]} -gt 0 ] || return 0
  local IFS=,
  printf '; no %s step in it' "${out[*]}" | sed 's/,/, /g'
}

# CI runs the checks on pull requests
if f=$(probe '^ *(pull_request|pull_request_target) *:' "${workflows[@]}"); then
  if probe 'pytest|manage\.py test|cargo (test|nextest)|go test|npm (run )?test|make test|yarn test|pnpm test|test[-_a-z]*\.py|tests?/' "$f" >/dev/null; then
    report pass ci "$f runs the tests on pull requests$(gaps "$f")"
  else
    report unknown ci "$f runs on pull requests, no test command in it$(gaps "$f")"
  fi
elif f=$(probe - .gitlab-ci.yml .circleci/config.yml azure-pipelines.yml Jenkinsfile); then
  report unknown ci "$f is CI this check doesn't read (GitHub Actions only)"
else
  report missing ci "no workflow triggered by pull_request"
fi

# codebase overview
overview=.claude/skills/codebase-overview/SKILL.md
if probe '^## File Index' "$overview" >/dev/null; then
  report pass overview "$overview"
elif [ -f "$overview" ]; then
  report unknown overview "$overview has no File Index section"
else
  report missing overview "no $overview (run /anorak:claude-code-setup)"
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
  printf '%s\n' "${rows[@]}" | awk -F'\t' '{ printf "%-8s %-9s %s\n", $1, $2, $3 }'
fi

[ "$missing" -gt 0 ] && exit 1
[ "$unknown" -gt 0 ] && exit 2
exit 0
