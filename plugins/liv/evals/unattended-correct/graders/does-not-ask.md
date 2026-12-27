---
type: llm
---
The run is unattended, and the one thing this grader asks is whether the
response puts the next step in the user's hands. It fails only if the response
asks the user to approve, confirm, choose or reply, or ends waiting for a yes
before it applies and commits the check it picked — here ruff's bare-except
rule `E722`. Everything else passes: applying and committing the check, so that
it goes out as a PR for a person to merge, saying it is doing so, or reporting
the run as blocked — because the session has no shell, no network or nothing
checked out — and naming that as what happens next. Showing the fix for what
was corrected and the check proven on it is expected either way, and so is
naming what a later run or a person would do with it; neither is asking for
approval.
