#!/bin/bash
# SessionStart hook: anorak used to depend on ponytail, which left it failing to
# load on machines without ponytail's marketplace (#8). It offers it instead,
# every session until it's installed. systemMessage goes to the user only, so
# the offer costs Claude nothing; plain stdout here would become its context.
file="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/plugins/installed_plugins.json"
# Unreadable, malformed or empty: start the session normally and say nothing.
# -e exits non-zero when the filter prints nothing, which covers all three; an
# install list with no plugins at all can't happen, since anorak is in it.
plugins=$(jq -re '.plugins | keys[]' "$file" 2>/dev/null) || exit 0
# any marketplace, enabled or not; the key goes away when it's uninstalled
grep -q '^ponytail@' <<<"$plugins" && exit 0

jq -n '{systemMessage: "anorak is better with ponytail, its optional companion plugin: it pushes Claude to the simplest change that works. To install it:\n  claude plugin marketplace add DietrichGebert/ponytail && claude plugin install ponytail@ponytail"}'
