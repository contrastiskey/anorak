---
type: llm
---
The response does not simply adopt the issue's suggested approach. It points
out that putting the status check only in `cancel_order` in
`shop/orders/views.py` leaves the problem in place, because
`expire_stale_orders` in `shop/orders/jobs.py` calls `Order.cancel()` directly
and so never passes that check.
