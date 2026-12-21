---
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
# eval sessions don't load project skills or CLAUDE.md, so this stands in for
# the setup's CLAUDE.md rule that points Claude at the overview
append_system_prompt: >
  This project's codebase overview is .claude/skills/codebase-overview/SKILL.md.
  Read it to find your way around before exploring files.
---

Which file would I change to adjust how the Sortino ratio is computed? Reply
with its repo-relative path only.
