#!/bin/bash
# Builds the same project as codebase-overview-navigation/scaffold.sh (eval
# scaffolds must sit inside their case, so this is a copy; keep the two equal).
set -euo pipefail

mkdir -p .claude/skills/codebase-overview ledger/analytics ledger/sources tests

cat >.claude/skills/codebase-overview/SKILL.md <<'EOF'
---
name: codebase-overview
description: >
  Maps ledger: which file holds what, plus architecture and data flows.
  Covers broker statement import, performance analytics and the metrics API.
  Use when the file to open isn't already known: planning a feature, tracing
  a bug, onboarding to a module, or finding where something lives. Read it
  instead of a first Glob or Grep.
---

# Ledger: Codebase Overview

Ledger imports a portfolio's broker statements and serves its performance
metrics over a small HTTP API.

## Using this overview

- Find the file in the File Index and open it directly, without a search to
  confirm. Search only for what the index doesn't name, such as call sites.
- If an entry disagrees with the code, the code is right: fix the entry.

## File Index

### `ledger/`

- `ledger/api.py` — HTTP routes; `create_app`
- `ledger/service.py` — imports statements, answers metric queries; `LedgerService`
- `ledger/storage.py` — SQLite tables for entries and daily values; `Store`

### `ledger/analytics/`

- `ledger/analytics/returns.py` — daily, cumulative and annualized returns
- `ledger/analytics/risk.py` — risk-adjusted ratios: Sharpe, Sortino, Calmar
- `ledger/analytics/drawdown.py` — drawdown series and maximum drawdown

### `ledger/sources/`

- `ledger/sources/kraken.py` — parses Kraken ledger CSV exports
- `ledger/sources/ibkr.py` — parses IBKR Flex statements

### Tests and project files

- `tests/` — one test module per `ledger/analytics/` module
- `pyproject.toml` — package metadata and dependencies
- `README.md` — what the project does

## Architecture

```
sources/ → LedgerService → storage → analytics/ → api
```

## Flows and Concepts

### Statement import

1. `ledger/sources/kraken.py` or `ledger/sources/ibkr.py`: parses the broker's
   export into rows
2. `ledger/service.py`: `LedgerService` normalizes them
3. `ledger/storage.py`: `Store` writes entries and the daily value series

### Metric request

1. `ledger/api.py`: `/metrics` calls `LedgerService.metrics`
2. `ledger/storage.py`: `Store.daily_values` reads the series
3. `ledger/analytics/`: `returns.daily` feeds `risk.ratios` and
   `drawdown.maximum`

### The daily value series is the only input

Every metric is computed from `Store.daily_values`, so a source that doesn't
write it contributes nothing to the API.
EOF

cat >README.md <<'EOF'
# Ledger

Portfolio ledger and performance metrics.
EOF

cat >pyproject.toml <<'EOF'
[project]
name = "ledger"
version = "0.1.0"
requires-python = ">=3.12"
EOF

cat >ledger/api.py <<'EOF'
from ledger.service import LedgerService


def create_app(service: LedgerService):
    return {"/metrics": service.metrics}
EOF

cat >ledger/service.py <<'EOF'
from ledger.analytics import drawdown, returns, risk


class LedgerService:
    def __init__(self, store):
        self.store = store

    def metrics(self):
        values = self.store.daily_values()
        daily = returns.daily(values)
        return {"ratios": risk.ratios(daily), "max_drawdown": drawdown.maximum(values)}
EOF

cat >ledger/storage.py <<'EOF'
import sqlite3


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)

    def daily_values(self):
        return [row[0] for row in self.db.execute("SELECT value FROM daily ORDER BY day")]
EOF

cat >ledger/analytics/returns.py <<'EOF'
def daily(values):
    return [b / a - 1 for a, b in zip(values, values[1:])]


def annualized(daily_returns, periods=252):
    total = 1.0
    for r in daily_returns:
        total *= 1 + r
    return total ** (periods / max(len(daily_returns), 1)) - 1
EOF

cat >ledger/analytics/risk.py <<'EOF'
import statistics

from ledger.analytics.returns import annualized


def ratios(daily_returns, periods=252):
    mean = statistics.fmean(daily_returns) * periods
    stdev = statistics.pstdev(daily_returns) * periods**0.5
    downside = statistics.pstdev([min(r, 0) for r in daily_returns]) * periods**0.5
    return {
        "sharpe": mean / stdev if stdev else 0.0,
        "sortino": mean / downside if downside else 0.0,
        "cagr": annualized(daily_returns, periods),
    }
EOF

cat >ledger/analytics/drawdown.py <<'EOF'
def maximum(values):
    peak, worst = values[0], 0.0
    for v in values:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1)
    return worst
EOF

cat >ledger/sources/kraken.py <<'EOF'
import csv


def parse(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))
EOF

cat >ledger/sources/ibkr.py <<'EOF'
import xml.etree.ElementTree as ET


def parse(path):
    return [el.attrib for el in ET.parse(path).iter("OpenPosition")]
EOF

for m in returns risk drawdown; do
  printf 'from ledger.analytics import %s\n\n\ndef test_imports():\n    assert %s\n' "$m" "$m" >"tests/test_$m.py"
done
