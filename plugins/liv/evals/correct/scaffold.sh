#!/bin/bash
# Builds a small payments package that swallows exceptions in two places, with
# ruff already configured, in the eval's working directory.
set -euo pipefail

mkdir -p pay

cat >pyproject.toml <<'TOML'
[project]
name = "pay"
version = "0.1.0"
requires-python = ">=3.12"

[tool.ruff]
line-length = 88

[tool.ruff.lint]
select = ["E4", "E9", "F"]
TOML

cat >pay/retry.py <<'PY'
import time

from pay.client import charge


def charge_with_retry(order_id, attempts=3):
    for attempt in range(attempts):
        try:
            return charge(order_id)
        except:
            time.sleep(2**attempt)
    return None
PY

cat >pay/client.py <<'PY'
import urllib.request


def charge(order_id):
    try:
        with urllib.request.urlopen(f"https://pay.example/charge/{order_id}") as r:
            return r.status == 200
    except:
        return False
PY

touch pay/__init__.py
