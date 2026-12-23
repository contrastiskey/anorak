---
name: django-patterns
description: >
  Django and DRF conventions from Django's own documentation: project layout,
  models and constraints, querysets and N+1, transactions, views (plain Django
  and DRF), permissions and serializers, background tasks, settings and
  secrets, migrations, async and tests.
  TRIGGER when: writing, editing, or reviewing Django code — models, views,
  forms, serializers, permissions, managers, migrations, settings, tasks or
  Django tests — or designing a Django app's structure.
  DO NOT TRIGGER when: the project does not use Django, or only reading Django
  code without changing or reviewing it.
metadata:
  version: "2.0.0"
---

# Django Patterns

Sources. Earlier ones win a disagreement:

1. [Django's documentation](https://docs.djangoproject.com/en/stable/) for the
   version the repo runs — its topic guides are the standard, not just a
   reference.
2. [Django REST Framework](https://www.django-rest-framework.org/), when the
   project uses DRF.
3. [HackSoft Django Styleguide](https://github.com/HackSoftware/Django-Styleguide)
   for the service-layer argument, where a repo has chosen that shape.

Python style itself is `anorak:python-code-style`; test structure is
`anorak:python-tests`. This project's own apps, services, permission classes,
data stores, task backend and deployment live in its CLAUDE.md and
`codebase-overview` skill — follow those over the defaults here.

**Check the version first** (`django-admin --version`, or the pin in
`pyproject.toml` / requirements). Features below that need a specific release
say so; the rest work on any supported version.

## Project layout

- One app per domain, each owning its `models.py`, `views.py`, `urls.py`,
  `admin.py`, `forms.py`, `tasks.py` and `migrations/`.
- **Thin views, thin templates.** A view resolves input, calls into the
  domain, and renders. No business rules, no external API calls, no queries
  that belong behind a manager.
- Where the domain logic lives is the repo's choice, and the repo already made
  it: model methods and custom managers for data-shaped logic, a `services.py`
  (or `services/` package) for workflows that span models or call outside the
  database. Match what's there instead of introducing a second convention.
- One module per external API client, so there is one place to mock in tests
  and one place to change when the vendor does.

## Models

- `__str__` on every model, explicit `related_name` on every relation,
  explicit `on_delete` on every `ForeignKey`.
- Choices as `models.TextChoices` / `IntegerChoices`, never bare string
  literals compared in code.
- Avoid `null=True` on text fields: the empty string is the blank value.
  `blank=True` is about form validation, `null=True` about the column.
- Put invariants in the database, not only in Python:

```python
class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        FILLED = "filled", "Filled"

    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="orders")
    reference = models.CharField(max_length=64)
    quantity = models.PositiveIntegerField()
    status = models.CharField(max_length=16, choices=Status, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["account", "reference"], name="unique_order_reference"),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="order_quantity_positive"
            ),
        ]
        indexes = [models.Index(fields=["status", "created_at"])]
```

- `CheckConstraint` takes `condition=`; the old `check=` keyword is gone.
- A default the database applies itself is `db_default=`; a column the
  database computes is `GeneratedField`. A multi-column key is
  `pk = models.CompositePrimaryKey("a", "b")`.

## Queries

The ORM's default is one query per instance for anything not already loaded,
so N+1 is the default and has to be designed away.

- `select_related()` for forward `ForeignKey` / `OneToOneField`,
  `prefetch_related()` for many-to-many and reverse relations.
- **Django 6.1**: `QuerySet.fetch_mode(models.FETCH_PEERS)` batches a missed
  field for every instance from the same queryset — two queries instead of
  1+N, without naming the relations up front. `models.FETCH_RAISE` raises
  `FieldFetchBlocked` instead of querying, which is how you prove a code path
  has no lazy fetches.
- `only()` / `defer()` to skip columns, `values()` / `values_list()` when you
  need rows rather than model instances.
- `exists()` to ask whether any row matches, `contains(obj)` for one object,
  `count()` for a number. Don't call any of them when you are about to
  evaluate the queryset anyway — iterate the result you already have.
- `iterator()` for result sets too large to hold in memory;
  `update()` / `delete()` on a queryset to change rows without loading them.
- Reach for `obj.related_id` instead of `obj.related.id`: the first needs no
  query.
- Don't order a queryset whose order you don't use; `Meta.ordering` applies to
  every query, so it costs on every query.
- Reusable query logic belongs on a `QuerySet`, exposed with `as_manager()`
  (or `Manager.from_queryset()` when the manager has extra methods), not
  copied into views.
- `explain()` when a query is slow, before guessing.

## Transactions

- `transaction.atomic()` around a group of writes that must land together, as
  a context manager. `atomic(durable=True)` fails loudly if it ends up nested
  inside another atomic block, for an outermost guarantee.
- **Side effects go in `transaction.on_commit()`** — emails, task enqueues,
  cache purges, webhooks. Firing them inside the transaction means they run
  for work that may still roll back, and a task can start before its rows are
  visible to another process.

```python
with transaction.atomic():
    order = Order.objects.create(...)
    transaction.on_commit(lambda: confirm_order.enqueue(order.pk))
```

- Check-then-act on a row needs `select_for_update()` inside `atomic()`, and
  the block kept short — it holds a lock. An atomic counter (`F()`
  expressions, `update_or_create`) is cheaper when it fits.
- Django's `TestCase` wraps each test in a transaction, so `on_commit`
  callbacks don't run unless the test uses `captureOnCommitCallbacks()` or
  `TransactionTestCase`.

## Views

### Plain Django

- A function-based view is fine, and often clearer than a generic CBV with one
  method overridden. Reach for a CBV when it saves real work.
- `get_object_or_404()` instead of a `try` / `except Model.DoesNotExist` that
  does the same thing.
- Access control is declared, not hand-rolled: `LoginRequiredMixin`,
  `PermissionRequiredMixin`, or the matching decorators.
- Forms validate input. A view that reads `request.POST` directly is skipping
  validation.

### DRF

- **DRF's default permission is `AllowAny`.** Set
  `DEFAULT_PERMISSION_CLASSES` in `REST_FRAMEWORK` so an endpoint cannot
  become public by omission, and declare `permission_classes` on the views
  that need different rules.
- Pick the least machinery that fits: `APIView` for one endpoint,
  `generics.*` for standard CRUD on a model, `ViewSet` plus a router when a
  resource has the full set and the routes should be generated.
- `serializer.is_valid(raise_exception=True)` — DRF turns the error into a 400
  with the field errors, so no manual error response is needed.
- `ModelSerializer` for models; a plain `Serializer` for input that isn't a
  model, such as query parameters.
- Validation lives in the serializer: `validate_<field>()` for one field,
  `validate()` for rules that span fields.

```python
class OrderViewSet(viewsets.ModelViewSet):
    queryset = Order.objects.select_related("account")
    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]
```

- Set the view's `queryset` (or `get_queryset()`) with its `select_related` /
  `prefetch_related` already applied: the serializer walking relations is
  where DRF N+1s appear.

## Background work

- **Django 6.0** ships a Tasks framework: `@task` on a module-level function,
  `.enqueue()` to queue it, configured through the `TASKS` setting.

```python
from django.tasks import task


@task
def confirm_order(order_pk):
    ...


confirm_order.enqueue(order_pk=order.pk)
```

  Arguments and return values are serialized to JSON, so pass a primary key,
  never a model instance. Django queues tasks but does not run them: a worker
  process or external service does, and the built-in backends
  (`ImmediateBackend`, `DummyBackend`) are for development and tests only.
- On an older Django, or a project that already has Celery, RQ or dramatiq,
  use what's there. A repo with a queue doesn't need a second one.
- **Don't branch on an environment flag in domain code.** `if settings.IS_LOCAL:`
  means the code path you test is not the one that runs. Configure the backend
  per environment and keep one code path.
- Enqueue from `on_commit`, so a task never starts for a transaction that
  rolls back.

## Settings and secrets

- Secrets come from the environment, never from a committed file. `SECRET_KEY`,
  database credentials and API keys are read at startup; the repo's CLAUDE.md
  says where they're stored and how to add one.
- `DEBUG = False` and a real `ALLOWED_HOSTS` outside development.
- Run `python manage.py check --deploy` before shipping a settings change; it
  catches the standard omissions.
- Per-environment settings are either separate modules selected by
  `DJANGO_SETTINGS_MODULE` or one module reading the environment. Follow the
  repo; don't add a second mechanism.

## Migrations

- Run `makemigrations` with the model change and commit both together. A model
  change without its migration is a broken deploy.
- Read the generated file before committing it, and give data migrations a
  descriptive name.
- `RunPython(forwards, reverse)` — without `reverse_code` the migration can't
  be unapplied. `RunPython.noop` is the honest reverse when there's nothing to
  undo.
- Keep schema changes and data backfills in separate migrations.
  `atomic = False` on a migration that must not run in one transaction (a long
  backfill, a concurrent index).
- A deploy where old and new code run at once needs backwards-compatible
  steps: add a nullable column, backfill, then enforce — not one migration
  that renames or drops what the running code still reads.
- `sqlmigrate <app> <number>` shows the SQL a migration will run.

## Async

- Async views are an option, not an upgrade: they help a view that waits on
  I/O, and cost complexity everywhere else.
- The ORM's async API is the `a`-prefixed methods — `aget()`, `acreate()`,
  `aget_or_create()`, `abulk_create()`, `acount()`, `aexists()`, `afirst()`,
  `aiterator()`.
- Never call sync ORM or other blocking code from an async view: wrap it in
  `sync_to_async()`, or keep the view sync.

## Tests

General structure and assertions: `anorak:python-tests`.

- `TestCase` for anything touching the database (it rolls back per test),
  `TransactionTestCase` when the test needs real commits or `on_commit`
  behaviour, `SimpleTestCase` when it touches no database at all.
- If the repo uses `pytest-django`, write pytest functions with its fixtures
  (`db`, `client`, `settings`) rather than `TestCase` classes.
- `assertNumQueries()` pins the query count of a path that must not N+1;
  `FETCH_RAISE` (6.1) proves it directly.
- Test a serializer apart from the view that uses it: its validation rules are
  where the edge cases live, and a view test proves one path through them.
- Mock every external client — payment providers, data vendors, mail, storage.
  Rate limits, cost and flakiness are not worth a test run.
- Run tests with the repo's own command (`manage.py test`, `pytest`, or a
  `make` target); its CLAUDE.md names it.
