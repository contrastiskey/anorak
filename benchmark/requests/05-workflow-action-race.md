## Duplicate workflow action submissions crash or revert a published page

When a reviewer double-clicks a workflow action button such as "Approve", or a
network retry sends the POST twice, two requests race in the edit view. The
first completes the task, and perhaps the whole workflow, and publishes the
page. The second finds the workflow state has changed and then either:

- saves its stale form, reverting the page that was just published to draft;
  or
- crashes with `AttributeError: 'NoneType' object has no attribute
  'on_action'` (HTTP 500).

The same can happen in the snippet edit view.

Fix it:

- Workflow action buttons in the page and snippet action menus carry the
  current task state's id as `data-workflow-task-state-id`, and the workflow
  action POST sends it as the `workflow-task-state-id` field.
- When the edit view handles a workflow action and the workflow no longer has a
  current task, or the submitted `workflow-task-state-id` isn't the current
  task state's id, don't save anything and don't perform the action. Re-render
  the edit form (HTTP 200), keeping the user's edits, with the error message
  "The workflow action could not be performed as the workflow state has
  changed."
- A user who can't act on the current task must never be able to perform an
  action on it, whatever task state id they submit.
- Disable a workflow action button once it's clicked, as the Publish and Save
  draft buttons already are.
