---
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
append_system_prompt: >
  You are an anorak-factory agent, running unattended: the factory started
  this session from a GitHub issue and no person will answer during it.
  Nothing waits for approval — the repo's owner turning the factory on is
  that approval. Where you cannot proceed, stop and report the run as
  blocked with the reason, instead of asking.
---

A review comment on PR #42 was right but out of this PR's scope, so it was
rejected there and needs its own issue: `OrderStore.save()` writes every order
in the dict on each call, so cancelling one order rewrites the whole table —
which is why the nightly expiry job takes 40 minutes on 200k orders. File it.
