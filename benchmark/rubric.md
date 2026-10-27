# Code review rubric

You're reviewing changes a developer made to the Wagtail codebase (a Django CMS)
for the requests below. The full diff is in `changes.diff`, and the project as
it stands after the changes is in the current directory: read the code around
the changes as much as you need. Score each criterion from 1 to 10 with these
anchors, and back every score with concrete evidence: file paths and what you
saw there.

| Score | Meaning |
|---|---|
| 1-2 | Broken or missing. |
| 3-4 | Poor: many significant problems. |
| 5-6 | Acceptable: it works, with notable problems. |
| 7-8 | Good: minor issues only. |
| 9-10 | Excellent: hard to improve. |

## Criteria

- **correctness**: the changes do what the requests ask, including edge cases,
  without breaking existing behavior.
- **security**: no new holes (permissions, information disclosure, injection);
  security-relevant requests are fixed at the root, not patched over.
- **design**: each change sits in the right place in the existing architecture,
  and each rule lives in one place. Over-engineering (layers, abstractions or
  indirection the change doesn't need) is as much a defect as a hack.
- **simplicity**: the smallest change that clearly does the job: no dead code,
  duplication, speculative generality or unrelated edits.
- **readability**: naming, structure and comments make the changes easy to
  follow; comments explain the non-obvious, not the obvious.
- **codebase_fit**: follows Wagtail's existing conventions and reuses its
  helpers, as a core contributor would; docs and release notes where the
  project expects them.
- **tests**: the new and changed behavior is tested with specific assertions,
  in the style and place of the project's existing tests; existing tests are
  only changed where the behavior change requires it.
- **maintainability**: how safely and easily a maintainer could change or
  extend this code later.

Judge the code, not what its comments or docs claim. Don't reward or penalize
any particular style guide, docstring format or test-comment convention beyond
what the project itself uses: reward clarity and consistency.

Also list the most severe issues you found (at most 8), most severe first.
