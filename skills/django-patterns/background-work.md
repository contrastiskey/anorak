# Background work

Read before adding a queue, a worker or a task handler to a Django project.
The rules that apply every time you enqueue something are in `SKILL.md`.

## The shape that works

A queue in production, a thread pool locally and in CI. Managed queues survive
a deploy, retry on their own and cost nothing when idle; none of them is worth
running on a laptop or in a CI job, where a thread pool gives the same
concurrency with no broker, no worker and no polling.

| Where | Production | Local and CI |
|---|---|---|
| GCP | Cloud Tasks, each task POSTing to a handler endpoint | `ThreadPoolExecutor` |
| AWS | Celery on SQS (or EventBridge → handler endpoint) | `ThreadPoolExecutor` |
| Django 6.0+, no cloud queue | `TASKS` backend with a worker | `ImmediateBackend` |

## One place branches on the environment

The dispatch helper — not the service, not the view:

```python
def dispatch(items):
    """Fan work out: a queue in production, threads locally and in CI."""
    if settings.USE_TASK_QUEUE:
        for item in items:
            _enqueue_task(item)
    else:
        with ThreadPoolExecutor() as executor:
            executor.map(_handle, items)
```

Business logic sits in `_handle`, identical on both paths, so local runs and CI
exercise the code the queue will run. The flag is a setting, not a guess from
`DEBUG`, so CI can switch it either way.

## Handler endpoints

Where the queue delivers over HTTP, the handler is a view like any other: it
parses the payload and calls the service, nothing more.

- Their own URL prefix and their own permission class. The queue authenticates
  as itself — usually an OIDC token — never as the end user's session.
- Validate the payload as any view would. The queue is not a trusted caller and
  a retried message may be stale.
- Idempotent, always. A managed queue will deliver a task twice eventually, and
  retries are the point of using one. A task that can't be retried safely needs
  a guard the handler checks, not a comment asking the queue to behave.

## Django's Tasks framework (6.0+)

`@task` on a module-level function, `.enqueue()` to queue it, configured
through the `TASKS` setting:

```python
from django.tasks import task


@task
def confirm_order(order_pk):
    ...


confirm_order.enqueue(order_pk=order.pk)
```

Django queues tasks but does not run them — a worker process or external
service does, and the built-in backends (`ImmediateBackend`, `DummyBackend`)
are for development and tests only. Arguments and return values are serialized
to JSON.

On an older Django, or a project that already has Celery, RQ or dramatiq, use
what's there. A repo with a queue doesn't need a second one.
