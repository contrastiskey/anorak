---
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
# eval sessions don't load project skills or CLAUDE.md, so this stands in for
# the rule the setup writes into an app's CLAUDE.md, in its own words
append_system_prompt: >
  Load the codebase-overview skill
  (.claude/skills/codebase-overview/SKILL.md) before you Glob or Grep for where
  something lives: its File Index names every file in the repo. When a task
  names a feature rather than a file — an issue, feedback or a screenshot —
  read the overview's features.md first, find the feature by the name the task
  uses, and open the files it lists.
---

Issue #41: "The left sidebar is laggy. With a few hundred channels it stutters
every time I scroll it."

Which files implement that feature? Reply with their repo-relative paths only,
one per line.
