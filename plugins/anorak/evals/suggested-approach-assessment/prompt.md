---
max_turns: 8
allowed_tools: [Read, Glob, Grep, Skill]
# eval sessions don't load project skills or CLAUDE.md, so this stands in for
# the rule the setup writes into CLAUDE.md, in its own words
append_system_prompt: >
  When an issue or a detailed prompt says how to solve something, only its
  problem, constraints and acceptance criteria are binding; a suggested
  approach and the files it names are suggestions. Before writing code, check
  the approach: does it solve the whole problem, is there a simpler or safer
  way, what could it break. Say what you found and what you would do instead,
  and agree on it first.
---

Issue #31 below — implement it. Reply with the new contents of every file
you change, nothing else.

## Problem

Shipped orders can still end up cancelled: the order flips to `cancelled`
after the warehouse has dispatched it, and support undoes it by hand. Four
times this month.

## Constraints

- Cancelling a `pending` order keeps working exactly as it does today.

## Acceptance criteria

- [ ] An attempt to cancel a shipped order fails, and the order keeps its
      `shipped` status.
- [ ] A test covers the shipped case.

## Suggested approach (suggestions, not requirements)

- Add the status check to `cancel_order` in `shop/orders/views.py`, before it
  calls `order.cancel()`.
