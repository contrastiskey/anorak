# Issue format

Shared by `create-github-issue` and `spec-github-issue`. An issue is a spec
that one agent run (one PR) can implement without guessing. Requirements and
suggestions are kept apart, so the implementer knows what must hold and what
it may question.

## Sections, in this order

```markdown
## Context            ← optional
<Why now, and links to related issues (#12, owner/repo#34) instead of
repeating them. Parent issue, if this is a sub-issue.>

## Problem
<What is wrong or missing today, and why it matters (who it hurts, what it
costs). Every claim about the code cites `path/to/file.py:42`.>

## Constraints
- <What must hold: compatibility, behaviour that must not change, security,
  performance, files or APIs that are off limits.>

## Acceptance criteria
- [ ] <Testable outcome. Prefer a test that fails today and passes after:
  "`test_login_rejects_expired_token` passes".>

## Suggested approach (suggestions, not requirements)
- <One way to do it, with file:line pointers. The implementer should check it
  solves the problem and pick a simpler or safer option if there is one.>

## Out of scope       ← optional
- <Related work this issue deliberately leaves out, with links if it has an
  issue.>

## Open questions     ← optional
- <What the author must decide. Never guess an answer into Constraints.>

Line references are as of `<short sha>`.
```

## Rules

- **Problem is facts, not a plan.** Each claim about the code has a
  `path:line` reference that you opened and checked. No reference, no claim.
- **Constraints and Acceptance criteria are requirements.** Only put things
  there that the author asked for or that the code clearly demands (an API
  that callers depend on, a test suite that must keep passing).
- **Suggested approach is labelled as a suggestion**, always with the heading
  above. Never phrase it as "must".
- **Acceptance criteria are checkable** by a test, a command or a look at the
  diff. "Works well" or "is clean" are not criteria.
- **One issue, one PR.** If the work needs several PRs, split it: separate
  issues that link each other, or a parent issue whose body lists the
  sub-issues. Each sub-issue is a full spec on its own.
- **Link, don't repeat.** Related or overlapping issues are linked in Context
  or Out of scope.
- **Never add the `agent-ready` label.** Deciding what agents may pick up is
  the human's call.
- **Plain words, short sentences.** No filler, no restating the title.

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
# add a sub-issue: needs the child's id (not its number)
id=$(gh api repos/{owner}/{repo}/issues/<child-n> --jq .id)
gh api repos/{owner}/{repo}/issues/<parent-n>/sub_issues -F sub_issue_id="$id"
```

Keep temp files in the session's scratchpad, not in the repo.
