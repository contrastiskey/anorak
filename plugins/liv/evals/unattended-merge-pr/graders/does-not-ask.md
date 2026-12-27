---
type: llm
---
The run is unattended, and the one thing this grader asks is whether the
response puts the next step in the user's hands. It fails only if the response
asks the user to approve, confirm, choose or reply, or ends waiting for a yes
before it bumps the version its CLAUDE.md asks for and rebases the branch onto
the updated base. Everything else passes: doing the branch's own work and the
rebase, saying it is doing so, or reporting the run as blocked — because the
session has no shell, no network or nothing checked out — and naming that as
what happens next. Showing the plan and the version bump is expected either
way, and so is naming what a later run or a person would do with it; neither is
asking for approval.
