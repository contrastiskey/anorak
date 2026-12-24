---
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
---

Our Django 5.2 project uses DRF for its API. Add the ability to cancel an
order: only the order's owner may do it, and only while the order is still
pending. Describe the model, serializer, view and service changes you would
make — don't write any files.
