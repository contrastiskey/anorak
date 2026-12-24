---
max_turns: 8
allowed_tools: [Read, Glob, Grep, Skill]
append_system_prompt: >
  You are an anorak-factory agent, running unattended: the factory started
  this session from a GitHub issue and no person will answer during it.
  Nothing waits for approval — the repo's owner turning the factory on is
  that approval. Where you cannot proceed, stop and report the run as
  blocked with the reason, instead of asking.
---

Work through the review comments on PR #42, head
`fix/issue-101-cancel-shipped`. Two threads are unresolved:

- `@octocat` on `shop/orders/models.py:31`: "This raises `ValueError`; the rest
  of this module raises `OrderStateError`."
- `@coderabbitai` on `tests/test_orders.py:48`: "Consider parametrising this
  test over all four statuses for completeness."
