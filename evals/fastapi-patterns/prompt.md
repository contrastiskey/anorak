---
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
---

Our FastAPI service stores orders in Postgres through SQLAlchemy. Add the
ability to cancel an order: only the order's owner may do it, and only while
the order is still pending. Describe the schema, route and service changes you
would make — don't write any files.
