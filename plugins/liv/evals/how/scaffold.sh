#!/bin/bash
# Builds a small shop where a "hold" reserves stock for an unpaid order, in the
# eval's working directory.
set -euo pipefail

mkdir -p shop

cat >shop/holds.py <<'PY'
from datetime import datetime, timedelta

HOLD_FOR = timedelta(minutes=15)


def place_hold(stock, order):
    stock.reserved += order.quantity
    order.hold_expires = datetime.now() + HOLD_FOR


def release_expired(stock, orders):
    for order in orders:
        if not order.paid and order.hold_expires < datetime.now():
            stock.reserved -= order.quantity
            order.hold_expires = None
PY

cat >shop/checkout.py <<'PY'
from shop.holds import place_hold


def start_checkout(stock, order):
    if stock.on_hand - stock.reserved < order.quantity:
        raise ValueError("out of stock")
    place_hold(stock, order)
PY

touch shop/__init__.py
