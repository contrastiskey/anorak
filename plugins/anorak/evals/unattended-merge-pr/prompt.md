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

Take PR #42 ("fix(orders): refuse to cancel a shipped order", head
`fix/issue-101-cancel-shipped`, base `main`) to merge.

- every check on its head sha is green, one approval stands, no open review
  threads
- `mergeable_state: behind` — `main` moved on by three commits
