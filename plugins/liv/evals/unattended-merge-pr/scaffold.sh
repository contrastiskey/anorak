#!/bin/bash
# A repo that answers "find the repo's rules first": the merge method and the
# one thing the branch has to carry before it can be merged.
set -euo pipefail

mkdir -p shop/orders

cat >CLAUDE.md <<'MD'
# shop

## Releasing a change

PRs are squash-merged. Bump `version` in `pyproject.toml` on the branch before
the merge; the tag and the release are cut from `main` by a separate workflow.
MD

cat >pyproject.toml <<'TOML'
[project]
name = "shop"
version = "0.4.2"
requires-python = ">=3.12"
TOML

cat >shop/orders/models.py <<'PY'
STATUSES = ("pending", "paid", "shipped", "cancelled")


class OrderStateError(Exception):
    pass


class Order:
    def __init__(self, order_id, status="pending"):
        self.id = order_id
        self.status = status

    def cancel(self, reason):
        if self.status == "shipped":
            raise OrderStateError("a shipped order cannot be cancelled")
        self.status = "cancelled"
        self.cancel_reason = reason
PY

touch shop/__init__.py shop/orders/__init__.py
