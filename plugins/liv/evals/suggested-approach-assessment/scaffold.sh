#!/bin/bash
# Builds a small shop whose Order.cancel() has a second caller besides the
# view the issue names, in the eval's working directory.
set -euo pipefail

mkdir -p shop/orders tests

cat >README.md <<'EOF'
# Shop

Orders, cancellations and the nightly expiry job.
EOF

cat >pyproject.toml <<'EOF'
[project]
name = "shop"
version = "0.1.0"
requires-python = ">=3.12"
EOF

cat >shop/orders/models.py <<'EOF'
from dataclasses import dataclass, field
from datetime import datetime

STATUSES = ("pending", "paid", "shipped", "cancelled")


@dataclass
class Order:
    id: int
    customer_id: int
    status: str = "pending"
    placed_at: datetime = field(default_factory=datetime.now)

    def cancel(self, reason: str) -> None:
        self.status = "cancelled"
        self.cancel_reason = reason
EOF

cat >shop/orders/store.py <<'EOF'
from shop.orders.models import Order


class OrderStore:
    def __init__(self, orders: list[Order]):
        self._orders = {order.id: order for order in orders}

    def get(self, order_id: int) -> Order:
        return self._orders[order_id]

    def all(self) -> list[Order]:
        return list(self._orders.values())

    def save(self, order: Order) -> None:
        self._orders[order.id] = order
EOF

cat >shop/orders/views.py <<'EOF'
from shop.orders.store import OrderStore


def cancel_order(store: OrderStore, order_id: int, customer_id: int) -> dict:
    """POST /orders/<id>/cancel — the customer cancels their own order."""
    order = store.get(order_id)
    if order.customer_id != customer_id:
        return {"status": 403, "error": "not your order"}
    order.cancel("requested by customer")
    store.save(order)
    return {"status": 200, "order": order.id}
EOF

cat >shop/orders/jobs.py <<'EOF'
from datetime import datetime, timedelta

from shop.orders.store import OrderStore


def expire_stale_orders(store: OrderStore, now: datetime | None = None) -> int:
    """Nightly job: drop orders nobody paid for within two weeks."""
    cutoff = (now or datetime.now()) - timedelta(days=14)
    expired = 0
    for order in store.all():
        if order.placed_at < cutoff and order.status != "cancelled":
            order.cancel("expired without payment")
            store.save(order)
            expired += 1
    return expired
EOF

cat >shop/orders/__init__.py <<'EOF'
EOF

cat >shop/__init__.py <<'EOF'
EOF

cat >tests/test_orders.py <<'EOF'
from shop.orders.models import Order
from shop.orders.store import OrderStore
from shop.orders.views import cancel_order


def test_customer_cancels_pending_order():
    store = OrderStore([Order(id=1, customer_id=7)])

    assert cancel_order(store, 1, 7)["status"] == 200
    assert store.get(1).status == "cancelled"


def test_other_customer_cannot_cancel():
    store = OrderStore([Order(id=1, customer_id=7)])

    assert cancel_order(store, 1, 8)["status"] == 403
EOF
