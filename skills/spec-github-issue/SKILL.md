---
name: spec-github-issue
description: >
  Rewrites an existing, vague GitHub issue as a spec an agent can implement:
  keeps the author's intent and every requirement, challenges a prescribed
  approach, adds file:line references, proposes a split when it's too big,
  and edits the issue only after the user approves.
  TRIGGER when: the user asks to spec, flesh out, refine, rewrite, clarify
  or groom an existing GitHub issue or ticket (by number or URL), or to make
  it ready for an agent.
  DO NOT TRIGGER when: creating a new issue (use create-github-issue), or
  implementing, triaging or only reading an issue.
metadata:
  version: "1.0.0"
---

# Spec GitHub Issue

Rewrite the issue in the format from
`${CLAUDE_SKILL_DIR}/../create-github-issue/issue-format.md`. Read it first;
it also has the `gh api` commands.

## Steps

1. **Read the issue and all its comments** with `gh api` (REST). Save the
   original body to a scratchpad file, so it stays recoverable.
2. **List every requirement** in the original and its comments, including
   ones only implied. None may be dropped.
3. **Research the code.** Load the repo's `codebase-overview` skill if it has
   one, then read only the files that matter. Open every line you plan to
   cite and check it says what you claim. Check open issues for overlaps to
   link.
4. **Challenge, don't just expand.** If the original prescribes an approach,
   check whether it solves the problem, whether a simpler or safer option
   exists, and what could go wrong. Say so. A prescribed approach goes under
   Suggested approach, not Constraints, unless the author clearly meant it as
   a requirement.
5. **Resolve ambiguity.** Ask the user what only the author can decide. What
   they can't answer goes under Open questions. Never guess an answer into
   Constraints or Acceptance criteria.
6. **Size it.** If it won't fit in one PR, propose a split: this issue
   becomes the parent or the first part, with new issues for the rest.
7. **Draft the new body** in the format, keeping the author's wording where
   it is already clear. End it with the original:

   ```markdown
   <details><summary>Original description</summary>

   <original body, unchanged>

   </details>
   ```

8. **Show the proposal** and ask for approval:
   - the new body (and any new issues from a split),
   - a list of what moved or was reinterpreted (e.g. "the 'use Redis' line is
     now a suggestion"), so the user can confirm nothing was lost,
   - concerns about the prescribed approach, and alternatives.

   Editing an issue is visible to others: never edit, comment or create
   without an explicit yes.
9. **Apply** with `gh api -X PATCH` (REST). Create any split issues and link
   them. If Open questions remain and the user agrees, post them as a comment
   that mentions the issue's author. Reply with the URLs.
