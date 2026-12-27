# Issue format

Shared by `create-github-issue` and `spec-github-issue`. An issue says what
is wrong and what "fixed" looks like. Exploring the code and choosing the fix
are left to whoever picks it up.

```markdown
## Problem
<What is wrong or missing today, who it affects and why it matters. How to
see it: steps, an error, an example input.>

## Constraints        ← optional
- <What the fix must respect: what must keep working, a solution the author
  requires, a limit on scope.>

## Acceptance criteria
- [ ] <An outcome a user, a test or a command can check.>

## Suggested approach (suggestions, not requirements)        ← optional
- <An approach the requester named, and at most one of your own: a line or
  two each, not a plan.>

## Notes              ← optional
- <Related issues (#12), what is out of scope, open questions.>
```

## Rules

- **Problem, Constraints and Acceptance criteria say what must hold**, never
  how to get there: no plan, no files to change, no steps. An approach belongs
  under Suggested approach; a solution the author *requires* is a Constraint.
- **Suggested approach is a suggestion, and says so.** Keep the heading's
  "(suggestions, not requirements)" word for word, so the implementer knows it
  may pick something else. A line or two per idea, no file-by-file design: the
  implementer still explores and decides. Drop the section when there is
  nothing to suggest — it is never what makes an issue ready.
- **Acceptance criteria are outcomes, not tasks**, ideally as a test or a
  command: "Signup rejects a 7-character password with a 400", not "add a
  length check to `validate()`".
- **Only state what you know.** A `path:line` is fine where it shows where
  the problem appears; don't map the code for the implementer. Don't guess:
  ask the user or leave it out.
- **Short.** A few sentences of Problem, a few Acceptance criteria items. No
  filler, no restating the title.

## Labels

Pick from the repo's existing labels: the type (bug, enhancement,
documentation, ...) and any area or priority labels the repo uses. Don't
create new ones, except `agent-ready` below.

Add `agent-ready` (or the repo's own label for it) when an AI agent can take
the issue end to end, that is when all of these hold:

- Problem and Acceptance criteria are clear, and the criteria are checkable by
  a test or a command. A Suggested approach never stands in for them.
- It fits in one PR.
- No decision is left to a human: no open question, no product, design or
  security policy call.
- It needs nothing an agent can't reach: credentials, production data,
  manual or hardware testing, a third-party account.

If the repo has no such label, propose creating `agent-ready`. In the draft,
say whether the issue is agent-ready and, if not, which check fails.

## GitHub without GraphQL

Some environments block `gh`'s GraphQL API, which most `gh issue` and
`gh repo` subcommands use. Use REST through `gh api`; it fills in `{owner}`
and `{repo}` from the current repo's remote.

```bash
gh api repos/{owner}/{repo}/labels --paginate --jq '.[].name'
gh api 'repos/{owner}/{repo}/issues?state=open&per_page=100' --paginate \
  --jq '.[] | select(.pull_request | not) | "#\(.number) \(.title)"'
# search doesn't expand {owner}/{repo} and needs the current name (repos move)
full=$(gh api repos/{owner}/{repo} --jq .full_name)
gh api -X GET search/issues -f q="repo:$full is:issue is:open <words>" \
  --jq '.items[] | "#\(.number) \(.title)"'
gh api repos/{owner}/{repo}/issues/<n>
gh api repos/{owner}/{repo}/issues/<n>/comments --paginate
```

Write the body to a file and pass it with `-F body=@file`, so quoting and
newlines survive. The command prints the new issue's `html_url`.

```bash
gh api repos/{owner}/{repo}/issues -f title='<title>' -F body=@body.md \
  -f 'labels[]=enhancement' --jq .html_url                  # create
gh api -X PATCH repos/{owner}/{repo}/issues/<n> -F body=@body.md \
  --jq .html_url                                             # edit body
gh api repos/{owner}/{repo}/issues/<n>/comments -F body=@comment.md \
  --jq .html_url                                             # comment
gh api repos/{owner}/{repo}/issues/<n>/labels \
  -f 'labels[]=agent-ready' --jq '.[].name'                  # add labels
gh api repos/{owner}/{repo}/labels -f name=agent-ready -f color=0e8a16 \
  -f description='An AI agent can take this end to end'      # create label
```

Keep temp files in the session's scratchpad, not in the repo.
