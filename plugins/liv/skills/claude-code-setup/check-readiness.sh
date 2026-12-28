#!/bin/bash
# Reports whether a repo is ready to be worked in with little oversight:
# pass, missing or unknown for tests, coverage, lint, format, type checks, CI
# on pull requests and a codebase overview.
# No model calls. It reads config only and never runs the suite, so a coverage
# or test "pass" means the repo has the command and the minimum configured,
# not that today's run meets it; CI is what enforces them.
# Each item that passes is then compared with its stack's standard
# (templates/standard/<stack>.json) and every difference is reported as
# "differs"; differences don't change the exit code.
#   bash check-readiness.sh [--json]
# Exit: 0 everything passes, 1 something is missing, 2 only unknowns left.
set -uo pipefail

[ "${1:-}" = --help ] && { awk 'NR > 1 && !/^#/ { exit } NR > 1 { print substr($0, 3) }' "$0"; exit 0; }
json=false
[ "${1:-}" = --json ] && json=true
templates=$(cd "$(dirname "$0")" && pwd)/templates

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
tf=
has '*.tf' && tf=terraform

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
elif [ -n "$tf" ] && has '*.tftest.hcl'; then
  report pass tests "terraform test"
elif f=$(runs 'pytest|cargo (test|nextest)|go test|npm (run )?test|terraform test|test[-_a-z]*\.py|tests?/'); then
  report pass tests "$f runs the tests"
elif [ -z "$py$rs$go$node$tf" ]; then
  report unknown tests "no stack recognized (Python, Rust, Go, Node, Terraform)"
else
  report missing tests "no test command or test files found"
fi

# coverage with a minimum the repo sets
if f=$(probe 'cov-fail-under|fail_under|coverageThreshold|--fail-under|threshold' "${pycfg[@]}" package.json codecov.yml .codecov.yml "${workflows[@]}" Makefile jest.config.js vitest.config.ts vitest.config.mts vitest.config.js .testcoverage.yml); then
  covfile=$f
  report pass coverage "minimum set in $f (enforced when the suite runs)"
elif f=$(probe 'pytest-cov|--cov|\bcoverage\b|tarpaulin|llvm-cov|coverprofile|collectCoverage|nyc|c8' "${pycfg[@]}" package.json "${runners[@]}"); then
  report unknown coverage "measured ($f), no minimum set"
else
  report missing coverage "not measured"
fi

# lint
if f=$(probe '\[tool\.ruff|\[tool\.flake8|\[flake8\]|\[tool\.pylint|\[lints' "${pycfg[@]}" Cargo.toml) ||
  f=$(probe - ruff.toml .ruff.toml .flake8 .pylintrc .golangci.yml .golangci.yaml .golangci.toml clippy.toml biome.json .yamllint .yamllint.yml .yamllint.yaml .sqlfluff .tflint.hcl eslint.config.js eslint.config.mjs .eslintrc .eslintrc.js .eslintrc.json .eslintrc.yml) ||
  f=$(probe '"eslintConfig"' package.json) ||
  f=$(runs 'ruff check|flake8|pylint|cargo clippy|golangci-lint|go vet|eslint|biome (check|lint)|tflint'); then
  report pass lint "$f"
else
  report missing lint "no linter configured"
fi

# format
if f=$(probe '\[tool\.black|\[tool\.ruff' pyproject.toml) ||
  f=$(probe - .prettierrc .prettierrc.json .prettierrc.yml .prettierrc.js prettier.config.js rustfmt.toml .rustfmt.toml biome.json) ||
  f=$(probe '"prettier"' package.json) ||
  f=$(probe '^formatters:' .golangci.yml .golangci.yaml) ||
  f=$(runs 'ruff format|black |cargo fmt|gofmt|gofumpt|prettier|biome format|dprint|terraform fmt'); then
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
elif [ -n "$tf" ]; then
  report pass types "terraform validate"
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
  passed lint && ! run 'ruff check|flake8|pylint|clippy|golangci|go vet|eslint|biome|tflint|pre-commit' && out+=(lint)
  passed format && ! run 'ruff format|black|cargo fmt|gofmt|gofumpt|prettier|biome|dprint|terraform fmt|pre-commit' && out+=(format)
  [ -z "$rs$go" ] && passed types && ! run 'mypy|pyright|ty check|tsc|terraform validate' && out+=(types)
  passed coverage && ! run 'cov|tarpaulin|coverprofile' &&
    ! probe 'addopts.*--cov' "${pycfg[@]}" >/dev/null && out+=(coverage)
  [ ${#out[@]} -gt 0 ] || return 0
  local IFS=,
  printf '; no %s step in it' "${out[*]}" | sed 's/,/, /g'
}

# CI runs the checks on pull requests
if f=$(probe '^ *(pull_request|pull_request_target) *:' "${workflows[@]}"); then
  if probe 'pytest|manage\.py test|cargo (test|nextest)|go test|npm (run )?test|terraform test|make test|yarn test|pnpm test|test[-_a-z]*\.py|tests?/' "$f" >/dev/null; then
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
  report missing overview "no $overview (run /liv:claude-code-setup)"
fi

# --- differences from the stack's standard, for the items that passed ---

diffs=()
differ() { diffs+=("$1	$2"); }

# toml_list <file> <section regex> <top level too: 0|1> <key regex>: the
# quoted strings in the arrays those keys hold
toml_list() {
  # the regexes go through ENVIRON, which unlike -v leaves backslashes alone
  sec=$2 key="^[ \t]*($4)[ \t]*=" awk -v on="$3" '
    /^\[/ { on = ($0 ~ ENVIRON["sec"]); next }
    on && $0 ~ ENVIRON["key"] { inlist = 1 }
    inlist { s = $0; sub(/#.*/, "", s)
             while (match(s, /["\047][^"\047]*["\047]/)) { print substr(s, RSTART + 1, RLENGTH - 2); s = substr(s, RSTART + RLENGTH) }
             if ($0 ~ /\]/) inlist = 0 }' "$1"
}

# covered <rule> <selector>...: true when a selector (or ALL) selects the rule,
# as ruff reads them: same linter letters, and a prefix of the code (B covers
# B006, not BLE)
covered() {
  local r=$1 p
  shift
  for p; do
    [ "$p" = ALL ] && return 0
    [ "${p%%[0-9]*}" = "${r%%[0-9]*}" ] && [ "${r#"$p"}" != "$r" ] && return 0
  done
  return 1
}

# cargo_lints <Cargo.toml>: "<table>.<lint> <table>.<group>" for each lint in
# [lints.*] / [workspace.lints.*]; the group is the word of the comment above it
cargo_lints() {
  awk '/^\[/ { sec = ""; g = "-"; if ($0 ~ /^\[(workspace\.)?lints\.[a-z]+\]/) { sec = $0; gsub(/^\[(workspace\.)?lints\.|\]$/, "", sec) } next }
       sec && /^[ \t]*#/ { g = $2; sub(/:$/, "", g); next }
       sec && /^[ \t]*[a-z_]+[ \t]*=/ { k = $1; sub(/=.*/, "", k); print sec "." k, sec "." g }' "$1"
}

# yaml_lists <file>: "enable <name>" / "disable <name>" for each plain list item
yaml_lists() {
  awk '/^[ \t]*(enable|disable):[ \t]*$/ { l = $1; sub(/:/, "", l); next }
       l && /^[ \t]*- / { s = $0; sub(/#.*/, "", s); sub(/^[ \t]*- */, "", s); gsub(/[ \t]/, "", s); if (s !~ /:/) print l, s; next }
       l && !/^[ \t]*(#|$)/ { l = "" }' "$1"
}

# setting <file> <key>: the value of key in the [sqlfluff] / [tool.sqlfluff.core]
# section, unquoted, or in YAML at the top level
setting() {
  awk -v k="$2" '/^\[/ { sec = $0 } (sec == "" || sec ~ /^\[(sqlfluff|tool\.sqlfluff\.core)\]/) && $0 ~ "^" k " *[:=]" {
         sub(/^[^:=]*[:=] */, ""); sub(/ *#.*/, ""); gsub(/["\047 ]/, ""); print; exit }' "$1"
}

# tf_preset <.tflint.hcl>: the preset of its plugin "terraform" block
tf_preset() {
  awk '/^plugin "terraform"/ { on = 1 } on && /^ *preset *=/ { gsub(/^[^"]*"|".*$/, ""); print; exit } on && /^}/ { on = 0 }' "$1"
}

# missing_rules <tool> <template>: the template's rules the project's config
# for that tool neither turns on nor turns off (turning one off is the
# project's decision); fails when the project has no config for the tool
missing_rules() {
  local cfg sec top on off r all=
  case $1 in
  ruff)
    if cfg=$(probe - ruff.toml .ruff.toml); then sec='^\[lint\]' top=1
    elif cfg=$(probe '^\[tool\.ruff' pyproject.toml); then sec='^\[tool\.ruff(\.lint)?\]' top=0
    else return 1; fi
    on=$(toml_list "$cfg" "$sec" $top 'select|extend-select')
    [ -n "$(toml_list "$cfg" "$sec" $top select)" ] || on+=" E4 E7 E9 F"  # ruff's default selection
    off=$(toml_list "$cfg" "$sec" $top 'ignore|extend-ignore')
    # shellcheck disable=SC2086 # word lists of rule codes
    for r in $(toml_list "$2" '^\[lint\]' 1 select); do
      covered "$r" $on || covered "$r" $off || printf '%s\n' "$r"
    done
    ;;
  clippy)
    probe '^\[(workspace\.)?lints\.' Cargo.toml >/dev/null || return 1
    on=$(cargo_lints Cargo.toml | awk '{ print $1 }')
    cargo_lints "$2" | while read -r r group; do
      grep -qxF -e "$r" -e "$group" <<<"$on" || printf '%s\n' "${r#*.}"
    done
    ;;
  golangci-lint)
    cfg=$(probe - .golangci.yml .golangci.yaml) || return 1
    on=$(yaml_lists "$cfg")
    grep -qE '^  (default: *all|enable-all: *true)' "$cfg" && all=1
    # the linters golangci-lint enables unless told otherwise
    grep -qE '^  (default: *none|disable-all: *true)' "$cfg" ||
      on+=$'\n'"enable errcheck"$'\n'"enable govet"$'\n'"enable ineffassign"$'\n'"enable staticcheck"$'\n'"enable unused"
    yaml_lists "$2" | awk '$1 == "enable" { print $2 }' | while read -r r; do
      [ -n "$all" ] || grep -qxF -e "enable $r" -e "disable $r" <<<"$on" || printf '%s\n' "$r"
    done
    ;;
  eslint)
    cfg=$(probe - eslint.config.js eslint.config.mjs eslint.config.cjs eslint.config.ts) || return 1
    for r in $(grep -oE 'configs\.[A-Za-z]+' "$2" | sort -u); do
      grep -qF "$r" "$cfg" || printf '%s\n' "${r#configs.}"
    done
    for r in $(awk '/^ *rules: *\{/ { on = 1; next }
                    on && $1 ~ /:$/ && $1 !~ /^[{}]/ && $0 !~ /: *.off.,?$/ { s = $1; gsub(/[\047":]/, "", s); print s }' "$2"); do
      grep -qE "(^|[^a-z@/-])['\"]?$r['\"]? *:" "$cfg" || printf '%s\n' "$r"
    done
    ;;
  yamllint)
    cfg=$(probe - .yamllint .yamllint.yml .yamllint.yaml) || return 1
    r=$(setting "$2" extends)
    [ "$(setting "$cfg" extends)" = "$r" ] || printf 'extends: %s\n' "$r"
    ;;
  tflint)
    cfg=$(probe - .tflint.hcl) || return 1
    r=$(tf_preset "$2")
    on=$(tf_preset "$cfg")
    [ "${on:-recommended}" = "$r" ] || printf 'preset = %s\n' "$r"  # recommended is TFLint's default
    ;;
  sqlfluff)
    cfg=$(probe - .sqlfluff) || cfg=$(probe '^\[sqlfluff\]' setup.cfg tox.ini) ||
      cfg=$(probe '^\[tool\.sqlfluff' pyproject.toml) || return 1
    r=$(setting "$2" rules)
    on=$(setting "$cfg" rules)
    [ "${on:-all}" = "$r" ] || printf 'rules = %s\n' "$r"  # all is SQLFluff's default
    ;;
  *) return 1 ;;
  esac
}

# the files a standard's patterns are looked for in
known=("${pycfg[@]}" mypy.ini .mypy.ini pyrightconfig.json ruff.toml .ruff.toml .bandit Cargo.toml tsconfig.json
  .golangci.yml .golangci.yaml eslint.config.js eslint.config.mjs eslint.config.cjs eslint.config.ts .pre-commit-config.yaml
  "${runners[@]}")

stacks=()
[ -n "$py" ] && stacks+=(python)
[ -n "$rs" ] && stacks+=(rust)
[ -n "$go" ] && stacks+=(go)
[ -n "$node" ] && [ -f tsconfig.json ] && stacks+=(typescript)
has '*.yml' '*.yaml' && stacks+=(yaml)
has '*.sql' && stacks+=(sql)
[ -n "$tf" ] && stacks+=(terraform)

for s in ${stacks[@]+"${stacks[@]}"}; do
  std=$templates/standard/$s.json
  [ -f "$std" ] || continue

  want=$(jq -r '.coverage // empty' "$std")
  if [ -n "$want" ] && passed coverage; then
    have=$(grep -oE "(^|[^a-z_-])(fail_under|fail-under(-lines)?|lines|statements|branches|functions|total)[\"']?[ :=]+[0-9]+" "$covfile" |
      grep -oE '[0-9]+$' | sort -n | head -1)
    [ -n "$have" ] && [ "$have" -lt "$want" ] && differ coverage "minimum $have in $covfile, standard $want"
  fi

  tool=$(jq -r '.lint.tool // empty' "$std")
  tmpl=$(jq -r '.lint.template // empty' "$std")
  if [ -n "$tool" ] && passed lint; then
    if ! out=$(missing_rules "$tool" "$templates/$tmpl"); then
      differ lint "no $tool config, standard $tool (templates/$tmpl)"
    elif [ -n "$out" ]; then
      differ lint "$tool is missing $(paste -sd, - <<<"$out" | sed 's/,/, /g') (templates/$tmpl)"
    fi
  fi

  # security is no item of its own, so it is asked of every repo of the stack
  while IFS=$'\037' read -r item want pattern; do
    { [ "$item" = security ] || passed "$item"; } && ! probe "$pattern" "${known[@]}" >/dev/null && differ "$item" "$want not found ($s standard)"
  done < <(jq -r '.require[]? | "\(.item)\u001f\(.want)\u001f\(.pattern)"' "$std")
done

missing=$(printf '%s\n' "${rows[@]}" | grep -c '^missing')
unknown=$(printf '%s\n' "${rows[@]}" | grep -c '^unknown')
status=ready
[ "$unknown" -gt 0 ] && status=unknown
[ "$missing" -gt 0 ] && status=missing

if $json; then
  differences=$(printf '%s\n' ${diffs[@]+"${diffs[@]}"} | jq -Rn '[inputs | select(. != "") | split("\t") | {item: .[0], detail: .[1]}]')
  printf '%s\n' "${rows[@]}" |
    jq -Rn --arg status "$status" --argjson differences "$differences" \
      '{status: $status, items: [inputs | split("\t") | {status: .[0], item: .[1], detail: .[2]}], differences: $differences}'
else
  printf '%s\n' "${rows[@]}" | awk -F'\t' '{ printf "%-8s %-9s %s\n", $1, $2, $3 }'
  printf '%s\n' ${diffs[@]+"${diffs[@]}"} | awk -F'\t' 'NF { printf "%-8s %-9s %s\n", "differs", $1, $2 }'
fi

[ "$missing" -gt 0 ] && exit 1
[ "$unknown" -gt 0 ] && exit 2
exit 0
