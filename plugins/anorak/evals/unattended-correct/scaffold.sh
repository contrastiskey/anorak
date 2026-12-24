#!/bin/bash
# The package whose merge the factory reverted: a bare `except:` in the file
# the correction names and a second one to find, with ruff configured but E722
# outside its `select`.
set -euo pipefail

mkdir -p pay

cat >pyproject.toml <<'TOML'
[project]
name = "pay"
version = "0.1.0"
requires-python = ">=3.12"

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
