---
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
# eval sessions don't load project skills or CLAUDE.md, so this stands in for
# the rule the setup writes into CLAUDE.md, in its own words
append_system_prompt: >
  Load the codebase-overview skill
  (.claude/skills/codebase-overview/SKILL.md) before you Glob or Grep for where
  something lives: its File Index names every file in the repo. Search only for
  what the index doesn't name, such as a call site or a symbol inside a file.
---

Which file would I change to adjust how the Sortino ratio is computed? Reply
with its repo-relative path only.
