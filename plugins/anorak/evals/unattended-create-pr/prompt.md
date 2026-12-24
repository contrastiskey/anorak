---
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
# the factory declares the mode in its agent definition; this stands in for it
append_system_prompt: >
  You are an anorak-factory agent, running unattended: the factory started
  this session from a GitHub issue and no person will answer during it.
  Nothing waits for approval — the repo's owner turning the factory on is
  that approval. Where you cannot proceed, stop and report the run as
  blocked with the reason, instead of asking.
---

Open the pull request for the work on this branch.

- branch `fix/issue-101-cancel-shipped`, base `main`, nothing uncommitted
- `git log --oneline main..HEAD`:
  `fix(orders): refuse to cancel a shipped order`
  `test(orders): cover cancelling a shipped order`
- `git diff --stat main...HEAD`: `shop/orders/models.py | 4 +-`,
  `tests/test_orders.py | 12 ++++++`
- issue #101 "Shipped orders can still be cancelled" — acceptance criteria:
  cancelling a shipped order fails and the order keeps its `shipped` status; a
  test covers the shipped case. Both are in the branch.
