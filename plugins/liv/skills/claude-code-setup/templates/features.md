# <Project Name>: Feature Map

Each user-facing feature, under the name users and issues give it, with how to
reach it in the running app and the files that implement it. Find the feature a
task names, then open its files directly. If an entry disagrees with the code,
the code is right: fix the entry.

## Feature Map

<!-- SETUP: fill this in by the rules in Step 5 of the claude-code-setup skill,
     then delete every SETUP comment. One ### per feature a user would name: a
     page, a panel, a tab, a dialog, a flow. Drop a Keys or Drive line the code
     has nothing for. File lines are bullets starting with a backticked path,
     so check-index.sh can check them; no other bullet starts that way. -->

### <Feature, as the UI labels it>

<What the user sees it do, in one line.> Also called: <other names issues, docs
and the code use, e.g. "PR tab", `PullList`>.

- Reach: <the clicks from the app's start screen, and the route or deep link>
- Keys: <`shortcut` — what it does>
- Drive: <stable handles to drive it by: `data-testid`, ARIA role and name>
- Sub-features: <each part a report could name on its own>
- `<full/repo/relative/path>` — <its part: page, component, hook, store, API route, model>; <sub-feature>
