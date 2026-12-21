---
name: create-github-issue
description: >
  Turns a request into a well-specified GitHub issue: researches the code,
  drafts Problem / Constraints / Acceptance criteria / Suggested approach
  with file:line references, checks for duplicates, and creates it only
  after the user approves.
  TRIGGER when: the user asks to create, open, file or write a GitHub issue
  or ticket, or to turn a bug, idea or TODO into an issue.
  DO NOT TRIGGER when: rewriting or speccing an existing issue (use
  spec-github-issue), or only reading or implementing issues.
metadata:
  version: "1.0.0"
---

# Create GitHub Issue

Write the issue in the format from `${CLAUDE_SKILL_DIR}/issue-format.md`.
Read it first; it also has the `gh api` commands.

## Steps

1. **Understand the request.** If the goal itself is unclear (what should
   change, for whom), ask one short question before researching. Details you
   can find in the code are not questions for the user.
2. **Check for duplicates.** List the open issues and search them for the
   request's key words. If one already covers it, show it and ask whether to
   add a comment there instead. Note related issues to link.
3. **Research the code.** Load the repo's `codebase-overview` skill if it has
   one, then read only the files that matter. Open every line you plan to
   cite and check it says what you claim.
4. **Size it.** If the work won't fit in one PR, propose a split: several
   issues, or a parent issue with sub-issues. Each one is a full spec.
5. **Draft.** Title: short, specific, no type prefix unless the repo's
   existing issues use one. Labels: pick from the repo's existing labels
   only, never `agent-ready`. Body: the format's sections. Where the request
   prescribes an approach, put it under Suggested approach and note any
   concern with it there.
6. **Show the full draft** (repo, title, labels, body; every issue if split)
   and ask for approval. Creating an issue is visible to others: never create
   one without an explicit yes. Apply the user's edits and show the result
   again if they changed anything beyond wording.
7. **Create** with `gh api` (REST), then add sub-issues if split. Reply with
   the new issue URLs.
