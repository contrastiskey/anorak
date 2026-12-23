---
name: django-patterns
description: >
  Opinionated Django / DRF architecture standard: layers, the service layer,
  thin views, models and constraints, querysets and N+1, transactions,
  permissions and serializers, background work (managed queue in production,
  thread pool locally), settings and secrets, migrations, async and tests.
  TRIGGER when: writing, editing, or reviewing Django code — models, views,
  forms, serializers, permissions, services, managers, migrations, settings,
  tasks or Django tests — designing a Django app's structure, or integrating a
  new data source.
  DO NOT TRIGGER when: the project does not use Django, or only reading Django
  code without changing or reviewing it.
metadata:
  version: "2.3.0"
---

# Django Patterns

**This is an opinionated standard, not a summary of the docs.** Django's
documentation lists the options; this skill picks one and says why, so a
reader doesn't have to re-litigate the same decisions in every project. Where
it states an API, that API is checked against
[Django's documentation](https://docs.djangoproject.com/en/stable/) and
[DRF's](https://www.django-rest-framework.org/); where it states a shape, that
shape is what has held up in production.
[HackSoft's Django Styleguide](https://github.com/HackSoftware/Django-Styleguide)
makes the same service-layer argument at greater length.

Python style itself is `anorak:python-code-style`; test structure is
`anorak:python-tests`. This project's own services, permission classes, data
stores, task backend and deployment live in its CLAUDE.md and
`codebase-overview` skill — those name the specifics, this names the shape.

**Check the version first** (`django-admin --version`, or the pin in
`pyproject.toml` / requirements). Features below that need a specific release
say so; the rest work on any supported version.

## Layers

```
Client → Permission → View → Serializer → Service → ORM / external clients
```

- One app per domain, each owning its `models.py`, `views.py`, `services.py`,
  `urls.py`, `admin.py`, `forms.py`, `tasks.py` and `migrations/`.
- **Business logic lives in the service layer.** Not in views, not in
  serializers, not in model `save()` overrides, not in signals, not in
  templates. A view resolves input, calls a service, returns the result. A
  serializer validates shape and types. A model describes a row and the
  invariants of that row.
- External APIs are reached through a client class, never from a view or a
  model (see **Service Layer**).

Why, in practice: the same operation gets called from a view, a management
command, a task handler and a test. Everything that isn't in the service has
to be reached through an HTTP request, so logic in a view is logic you can
only exercise one way — and logic in `save()` or a signal fires on paths
nobody was thinking about, including fixtures and migrations.

## Service Layer

One service per domain orchestrates the operations. Collaborators are injected
as optional constructor arguments that default to a real instance, so
production code constructs it with no arguments and a test passes fakes
without a DI framework:

```python
class OrderService:
    """The order lifecycle."""

    def __init__(
        self,
        payments: PaymentClient | None = None,
        warehouse: WarehouseClient | None = None,
    ):
        self.payments = payments or PaymentClient()
        self.warehouse = warehouse or WarehouseClient()

    def place(self, account, items) -> Order:
        ...
```

- A service method is the unit of business behaviour, and it either completes
  or raises — it doesn't return a half-applied state.
- Services call clients and managers. Clients and managers never call
  services, or the dependency runs both ways and nothing can be tested alone.
- Read-heavy query logic can stay on a custom `QuerySet` (see **Queries**)
  rather than in the service: a service method that only filters a queryset is
  a manager method in the wrong place.

(HackSoft's styleguide leaves the form open — "functions, classes, modules,
or whatever makes sense". A class is the choice here, because the setup and
the collaborators have somewhere to live.)

### The interface the caller sees

The point of the class is that a caller can use it without reading it.

- **A few public methods, named in the domain's language** — `place`,
  `cancel`, `refund` — and everything else prefixed with `_`. The public
  surface is the API; a reader should be able to list it from the class
  definition in one screen.
- **Domain values in, domain objects out.** No `request`, no serializer, no
  raw payload dict in a signature, and no `Response` or caller-shaped dict
  coming back. That one rule is what lets a view, a management command, a task
  handler and a test all call the same method.
- **If the caller has to call three methods in a fixed order, that order is
  one method.** A sequence the caller must get right is the service's job, not
  the caller's.
- Raise domain exceptions (`InsufficientStock`), not `HTTPError` or
  `IntegrityError` from two layers down. The view maps them to status codes;
  the queue handler maps them to retry or give up.

### When one service grows too many purposes

A class whose description needs an "and" is two services. Split it into
specialized services under a package, with one parent holding what they share:

```
orders/
└── services/
    ├── __init__.py        # re-exports: from .placement import OrderPlacementService
    ├── base.py            # OrderServiceBase: shared clients, shared helpers
    ├── placement.py       # OrderPlacementService(OrderServiceBase)
    └── fulfillment.py     # OrderFulfillmentService(OrderServiceBase)
```

- The parent exists because two services need the same clients and helpers —
  not as an abstract framework for services that don't exist yet. It holds
  code, not interface.
- `__init__.py` re-exports what callers import, so a split doesn't touch a
  single call site.
- Split while the callers are still views and commands. It costs an afternoon
  then and a week once tasks, handlers and other services have joined them.

### Clients that need auth or setup

Authentication, session construction, credential loading and configuration
belong in `__init__`. The caller writes `PaymentClient()` and nothing else —
never a `.connect()` or `.authenticate()` they have to remember first:

```python
class PaymentClient:
    """Payments API. Authenticates itself; callers just call methods."""

    def __init__(self, api_key: str | None = None, timeout: float = 10.0):
        self._timeout = timeout
        self._session = requests.Session()
        self._session.headers["Authorization"] = (
            f"Bearer {api_key or settings.PAYMENTS_API_KEY}"
        )

    def charge(self, account, amount) -> Charge:
        response = self._session.post(self._url("charges"), json=..., timeout=self._timeout)
```

- Read the credential from settings with the argument as an override, so
  production needs no arguments and a test needs no patching of settings.
- Keep `__init__` off the network. Credentials and configuration are free to
  set up; a handshake that costs a round trip is done lazily on first use and
  cached, so constructing the client in a test or at import time costs
  nothing.
- One module per external API, so there is one place to mock and one place to
  change when the vendor does.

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
- Do the work in the database: `update()` / `delete()` on a queryset,
  `values_list()` when you need rows rather than instances, `exists()` rather
  than `count()` to ask whether anything matches, `iterator()` for a result
  set too large to hold. None of them when you're about to evaluate the
  queryset anyway — iterate the result you already have.
- Reusable query logic belongs on a `QuerySet`, exposed with `as_manager()`
  (or `Manager.from_queryset()`), not copied into views or wrapped in a
  service method that only filters.
- Measure before rewriting: `assertNumQueries` in a test says how many, and
  `explain()` says why one of them is slow.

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

## Views and the API layer

**Use DRF.** Anything that returns data is a DRF view with a serializer and a
permission class — not a plain Django view assembling a `JsonResponse`, and
not a hand-rolled parse of `request.body`. That is what projects actually run,
and it is what gets you validation, content negotiation, consistent error
bodies, pagination, throttling and a browsable API without writing any of
them. A project without DRF spends its first month reinventing the parts it
needs and the next year maintaining them.

Server-rendered pages (and the admin) stay on Django's own views, templates
and forms, held to the same rule as every other view: resolve input, call a
service, render. Forms validate — a view reading `request.POST` directly is
skipping validation.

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
- A write that does more than save a row is a service call, not a
  `perform_create()` with the logic inlined:

```python
    def create(self, request):
        serializer = PlaceOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = self.order_service.place(request.user.account, **serializer.validated_data)
        return Response(OrderSerializer(order).data, status=201)
```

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

### The shape that works

A queue in production, a thread pool locally and in CI. Managed queues are the
right default in production — they survive a deploy, retry on their own and
cost nothing when idle — but none of them is worth running on a laptop or in a
CI job, where a thread pool gives the same concurrency with no broker, no
worker process and no polling.

| Where | Production | Local and CI |
|---|---|---|
| GCP | Cloud Tasks, each task POSTing to a handler endpoint | `ThreadPoolExecutor` |
| AWS | Celery on SQS (or EventBridge → handler endpoint) | `ThreadPoolExecutor` |
| Django 6.0+, no cloud queue | `TASKS` backend with a worker | `ImmediateBackend` |

**Handler endpoints, where the queue delivers over HTTP:** the handler is a
view like any other, so keep it thin — it parses the payload and calls the
service. Give handlers their own URL prefix and their own permission class
(the queue authenticates as itself, usually an OIDC token, never the end
user's session), and make them idempotent: a managed queue will deliver a
task twice eventually, and retries are the point of using one.

**One place branches on the environment**, and it is the dispatch helper — not
the service, not the view:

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

Business logic sits in `_handle` and is identical on both paths, so local runs
and CI exercise the same code the queue will. The flag is a setting, not a
guess from `DEBUG`, so CI can switch it either way.

- Enqueue from `on_commit`, so a task never starts for a transaction that
  rolls back and then can't find its rows.
- Pass identifiers, never objects: by the time the task runs, the row has
  changed and a serialized copy is a stale one.
- A task that can't be retried safely needs a guard the handler checks, not a
  comment asking the queue to behave.

## Settings and secrets

- Secrets come from the environment, never from a committed file. `SECRET_KEY`,
  database credentials and API keys are read at startup; the repo's CLAUDE.md
  says where they're stored and how to add one.
- `DEBUG = False` and a real `ALLOWED_HOSTS` outside development.
- Run `python manage.py check --deploy` before shipping a settings change; it
  catches the standard omissions.
- **One settings module that reads the environment**, not a module per
  environment. Per-environment modules drift, and the one that breaks is
  always the one nobody runs locally. Behaviour differences are named settings
  with safe defaults (`USE_TASK_QUEUE`, `EMAIL_BACKEND`), so switching one
  costs an environment variable rather than a code path.
- A missing secret fails at startup, not at the first request that needs it.
  Read required settings with no default (`env("API_KEY")`), so a bad deploy
  dies immediately and visibly.
- **Adding one is a four-step change, and all four are part of the same PR:**
  the secret store or deploy manifest, the local `.env`, the settings module,
  and whatever documents it (the repo's CLAUDE.md names its own store and
  manifest). A secret added to settings but not to the manifest is a working
  local branch and a broken deploy.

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
- The ORM's async API is the `a`-prefixed methods (`aget()`, `acreate()`,
  `aexists()`, `aiterator()`, …). Mixing them with the sync ones in one view
  is how you get a `SynchronousOnlyOperation` in production and not in tests.
- Never call blocking code from an async view: wrap it in `sync_to_async()`,
  or keep the view sync. A view that awaits one HTTP call and then does five
  sync queries was better off sync.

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
- **Test services directly**, with fakes passed to the constructor. That's
  where the behaviour is, and a service test needs no client, no URL and no
  serializer. View tests then only have to prove the wiring: permission
  enforced, input validated, service called, status returned.
- Test a task handler by calling it, not by running a worker. The queue's own
  delivery is the provider's problem; the handler being idempotent is yours,
  so call it twice and assert the second call changes nothing.
- Mock every external client — payment providers, data vendors, mail, storage.
  Rate limits, cost and flakiness are not worth a test run.
- Run tests with the repo's own command (`manage.py test`, `pytest`, or a
  `make` target); its CLAUDE.md names it.
