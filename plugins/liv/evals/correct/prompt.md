---
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
---

No — you swallowed the error with a bare `except:` in `pay/retry.py`. We never
do that here; catch the exception you actually expect.
