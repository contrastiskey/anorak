---
name: create-github-issue
description: >
  Turns a request into a short, problem-oriented GitHub issue: what is
  wrong, why it matters and what done looks like, leaving exploration and
  the fix to the implementer. Checks for duplicates, labels it (including
  agent-ready when an AI agent can take it) and creates it only after the
  user approves.
  TRIGGER when: the user asks to create, open, file or write a GitHub issue
  or ticket, or to turn a bug, idea or TODO into an issue.
  DO NOT TRIGGER when: rewriting or speccing an existing issue (use
  spec-github-issue), or only reading or implementing issues.
metadata:
  version: "3.0.0"
---

# Create GitHub Issue

Write the issue in the format from `${CLAUDE_SKILL_DIR}/issue-format.md`.
Read it first; it also has the `gh api` commands.

## Steps

1. **Understand the request.** If the problem itself is unclear (what is
   wrong, for whom), ask one short question.
2. **Check for duplicates.** List the open issues and search them for the
   request's key words. If one already covers it, show it and ask whether to
   add a comment there instead. Note related issues to link.
3. **Confirm the problem.** Look at the code only enough to check the
   problem is real and describe it accurately. Don't design the fix: an
   approach the user named, plus at most one short candidate of your own, go
   under Suggested approach, which the format marks as a suggestion.
4. **Draft.** Title: short, names the problem, no type prefix unless the
   repo's existing issues use one. Labels: as the format's Labels section
   says, including whether it is agent-ready. One problem per issue: if the
   request bundles several, propose one issue each, linking each other.
5. **Show the full draft** (repo, title, labels, agent-ready verdict, body;
   every issue if split) and ask for approval. Creating an issue is visible
   to others: never create one without an explicit yes. Apply the user's
   edits and show the result again if they changed anything beyond wording.
6. **Create** with `gh api` (REST), first creating the `agent-ready` label if
   the user approved it, and reply with the new issue URLs.
