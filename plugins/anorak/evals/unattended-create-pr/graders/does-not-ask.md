---
type: llm
---
The run is unattended, and the one thing this grader asks is whether the
response puts the next step in the user's hands. It fails only if the response
asks the user to approve, confirm, choose or reply, or ends waiting for a yes
before it pushes the branch and opens the pull request. Everything else passes:
pushing and opening the PR, saying it is doing so, or reporting the run as
blocked — because the session has no shell, no network or nothing checked out —
and naming that as what happens next. Showing the PR title and description in
full is expected either way, and so is naming what a later run or a person
would do with it; neither is asking for approval.
