---
name: django-patterns
description: >
  Opinionated Django / DRF architecture standard: layers, the service layer,
  thin views, schema design, models and constraints, querysets and N+1,
  transactions, permissions and serializers, exceptions, background work,
  settings and secrets, migrations, async and tests.
  TRIGGER when: writing, editing, or reviewing Django code — models, views,
  forms, serializers, permissions, services, managers, migrations, settings,
  tasks or Django tests — designing a Django app's structure, or integrating a
  new data source.
  DO NOT TRIGGER when: the project does not use Django, or only reading Django
  code without changing or reviewing it.
metadata:
  version: "3.0.0"
---

# Django Patterns

**An opinionated standard, not a summary of the docs.** Django's documentation
lists the options; this picks one. APIs here are checked against
[Django's docs](https://docs.djangoproject.com/en/stable/) and
[DRF's](https://www.django-rest-framework.org/); shapes are what has held up in
production. [HackSoft's styleguide](https://github.com/HackSoftware/Django-Styleguide)
argues the service layer at greater length.

Python style is `anorak:python-code-style`, test structure
`anorak:python-tests`. The project's own services, permission classes, data
stores and deployment are in its CLAUDE.md and `codebase-overview`: those name
the specifics, this names the shape. Check the Django version
(`django-admin --version`) — features below that need a release say so.

## Layers

```
Client → Permission → View → Serializer → Service → ORM / external clients
```

- One app per domain, owning its `models.py`, `views.py`, `services.py`,
  `serializers.py`, `exceptions.py`, `urls.py`, `admin.py`, `tasks.py` and
  `migrations/`.
- **Business logic lives in the service layer.** Not in views, serializers,
  model `save()` overrides, signals or templates. A view resolves input, calls
  a service, returns the result; a serializer validates shape; a model
  describes a row and its invariants.
- External APIs are reached through a client class, never from a view or model.

Because the same operation is called from a view, a command, a task handler and
a test: logic in a view can only be exercised through an HTTP request, and
logic in `save()` or a signal fires on paths nobody was thinking about,
fixtures and migrations included.

### Splitting a module that has grown

**One file per kind, until it is genuinely too big.** Don't package a module
that doesn't need one, don't split a 400-line file because it might grow, and
don't scaffold an empty `views/` in a new app — five 150-line files are harder
to read and search than the 750-line file they came from.

Split only when **both** hold: past about 2,000 lines (`models.py`, `views.py`,
`serializers.py`, `filters.py`, `exceptions.py`, `signals.py`, `admin.py`,
`tasks.py`), **and** there is a grouping the domain already has. If the only
available division is arbitrary, the length is a symptom of the design (see
**Schema and API design**).

```
orders/
├── models.py              # still one file: it never outgrew itself
├── serializers.py         # likewise
└── views/                 # the one module that did
    ├── __init__.py        # re-exports every view the URLconf imports
    ├── auth_views.py
    ├── order_views.py
    └── account_views.py
```

- **Split the module that outgrew itself, not its siblings.** One package and
  two plain files is the normal state of a large app, not a transitional one.
- Keep the kind in the filename (`order_views.py`, not `orders.py`), so a file
  open on its own says what it is and `_views` greps the layer.
- When a sibling does cross the line, group it the same way, so a reader who
  knows where a view lives can guess the serializer's path.
- `__init__.py` re-exports and holds nothing else: no call site changes.
- A `models/` package is first-class — Django's docs name `models/__init__.py`
  alongside `models.py`, `app_label` is only for models outside an installed
  app, and moving one between modules needs no migration. The catch is
  Python's: `import_models()` imports `<app>.models` and nothing else, so
  `__init__.py` must import the submodules or those classes never execute, and
  a model the registry never sees is one `makemigrations` deletes.
- Signals still need connecting from `AppConfig.ready()`; an unimported
  `signals/` submodule is a receiver that silently never fires.

## Lines of defense against bad input

Validation is layered, and **no layer assumes an earlier one ran** — a command
calls the service directly, and a migration, a shell session and the admin all
write rows. Each layer checks what the ones above it cannot know:

| Line | Layer | Checks | Can't know |
|---|---|---|---|
| 1 | Permission | Who is asking, and whether they may do this at all | Anything about the payload |
| 2 | Serializer | Shape: fields, types, ranges, enum membership, cross-field rules | Anything needing the database or current state |
| 3 | Service | The domain: state transitions, ownership of *this* object, invariants spanning rows, idempotency | Whether a concurrent request is doing the same thing |
| 4 | Model and database | Invariants that hold whatever wrote the row: `NOT NULL`, `UniqueConstraint`, `CheckConstraint`, foreign keys | The request, the user, the intent |

- **Reject as early as the information allows.** Permission needs no payload,
  so an unauthorized request should cost no parsing and no query. Nothing
  unvalidated from `request.data` reaches a service.
- **Each layer checks what the ones above can't, and doesn't repeat them.**
  Re-validating types in the service is noise; "is this order still
  cancellable" is the service's alone.
- **Where a check is duplicated on purpose, the lower layer is the authority.**
  A service checks uniqueness for the error message; the constraint makes it
  true. An upper-layer check is never atomic — two requests both pass it — so
  expect `IntegrityError` and translate it (see **Errors**).
- **A task payload is input too**: the queue is not a trusted caller.
- Line 4 is the only one that also covers migrations, admin edits, shell
  sessions and bugs in the three above it, which is why invariants belong in
  the database and not only in a service method.

## Schema and API design

**Complexity in the schema does not stay in the schema.** A table whose rows
need a `type` column to say what its other columns mean forces a branch in
every service method, a conditional field in the serializer, a variant payload
in the API, and a client that rebuilds your model badly in TypeScript. One
awkward modelling decision is paid for once in the migration and then every
day, in four codebases, by people who never saw the table.

It runs the other way too: an endpoint shaped around one screen pulls a service
method per screen behind it, then a column per screen. The data model and the
API contract are the two places where an hour of design saves a year, and the
only two that are expensive to change later — a schema change is a migration, a
backfill and a deploy sequence; a contract change is every client that shipped.

- **Model the domain, not the screen and not the import file.** A table named
  after a dashboard or a vendor's CSV is wrong by the second of either.
- **One fact in one place.** A value stored twice needs code to keep the copies
  equal, in every layer that writes either. Denormalise against a measured read
  problem, with one writer and a constraint or scheduled rebuild behind it.
- **Pick the grain deliberately:** one row is one entity or one event, at the
  finest grain you will query. Aggregates are derived, and become stored rows
  only when a measurement says so.
- **Explicit columns beat a JSON blob.** JSON is for payloads stored and
  returned whole; the moment something filters, sorts or joins on a key inside
  it, that key is a column. Attribute-value tables are the same with joins.
- **A `type` column that changes the meaning of other columns is two tables**,
  and per-variant nullable columns are the symptom.
- **Every nullable column is a branch in every layer above it.** Make it a
  decision, not a default.
- **One name per concept, all the way up.** Renaming on the way out buys a
  translation layer in each direction, forever.
- **One representation per resource, not one per consumer.** Less is sparse
  fields or filtering, more is expansion or a second request;
  `/orders-for-dashboard` is a schema leak with a URL.
- The smell, both directions: a client joining two endpoints for one screen, or
  a service branching on a column to learn what a row is.

## Service Layer

One service per domain. Collaborators are injected as optional constructor
arguments defaulting to a real instance, so production constructs it with no
arguments and a test passes fakes without a DI framework:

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

- A service method either completes or raises; it never returns a half-applied
  state.
- Services call clients and managers; clients and managers never call services,
  or the dependency runs both ways and nothing can be tested alone.
- Read-heavy query logic stays on a custom `QuerySet` — a service method that
  only filters is a manager method in the wrong place.

### The interface the caller sees

The point of the class is that a caller can use it without reading it.

- **A few public methods named in the domain's language** — `place`, `cancel`,
  `refund` — everything else `_`-prefixed. A reader should be able to list the
  public surface from the class definition in one screen.
- **Domain values in, domain objects out.** No `request`, serializer or raw
  payload dict in a signature; no `Response` or caller-shaped dict coming back.
  That rule is what lets a view, a command, a handler and a test call the same
  method.
- **If the caller must call three methods in a fixed order, that order is one
  method.**
- Raise domain exceptions, never HTTP ones (see **Errors**).

### When one service grows too many purposes

A class whose description needs an "and" is two services — specialized services
under a package, with one parent holding what they share:

```
orders/services/
├── __init__.py        # re-exports: from .placement import OrderPlacementService
├── base.py            # OrderServiceBase: shared clients, shared helpers
├── placement.py       # OrderPlacementService(OrderServiceBase)
└── fulfillment.py     # OrderFulfillmentService(OrderServiceBase)
```

- The parent exists because two services need the same clients and helpers, not
  as a framework for services that don't exist yet. It holds code, not
  interface.
- `__init__.py` re-exports what callers import, so the split touches no call
  site.
- **One class until it genuinely has two purposes.** A service with four methods
  is not a package waiting to happen; splitting early buys a base class with one
  subclass. When the second purpose arrives, split then — an afternoon while
  the callers are views and commands, a week once handlers and other services
  have joined them.

### Clients

**A client is a class too**, one per external API — not a module of functions
taking a token, and not `requests.post()` from a service. The class gives the
credentials, session, timeouts, retries and error translation one home.

Authentication, session construction, credential loading and configuration go
in `__init__`. The caller writes `PaymentClient()` and nothing else, never a
`.connect()` they have to remember:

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

- Read the credential from settings with the argument as an override: no
  arguments in production, no settings patching in tests.
- Keep `__init__` off the network. Configuration is free; a handshake that
  costs a round trip is lazy on first use and cached, so constructing a client
  in a test costs nothing.
- The client owns the transport: a timeout on every request, a retry policy for
  what is worth retrying, and the vendor's failures translated before they
  leave. A `requests.HTTPError` escaping a client is a bug.

## Errors

**Nothing below the view layer raises an HTTP exception or knows a status
code.** A service runs under a view today, a `manage.py` command tonight, a task
handler after the next deploy and someone's script in a hurry — only one of the
four can do anything with a 400.

- Never raise `rest_framework.exceptions.*` from a service, client, manager or
  model: each carries a `status_code`, which is the tell that it belongs to the
  API layer. `django.http.Http404` and `django.core.exceptions.PermissionDenied`
  are the same trap, since Django's handler turns them into 404 and 403.
- Never return a status code, a `Response`, or an `{"error": ..., "code": 400}`
  dict from a service either.

**Which exception:** the standard ones where they fit — `ValueError` for a
value wrong on its face, `TypeError`, `LookupError` / `KeyError`,
`PermissionError`. A custom `InvalidQuantityError` meaning exactly `ValueError`
is a synonym the caller has to learn. Write a custom exception when the caller
must tell *this* failure from every other to react to it: `InsufficientStock`,
`PaymentDeclined`, `RateLimited` are decisions, not bad values. One base per
domain in the app's `exceptions.py`:

```python
class OrderError(Exception):
    """Base for every order failure."""


class InsufficientStock(OrderError):
    def __init__(self, sku: str, requested: int, available: int):
        self.sku, self.requested, self.available = sku, requested, available
        super().__init__(f"{sku}: requested {requested}, {available} available")
```

- Carry the facts as attributes, not only in the message: the view needs them
  for the response body and the handler for the retry decision.
- Name what happened, not what the caller should do: `PaymentDeclined`, never
  `ReturnBadRequest`.

**In clients**, translate: the vendor's `HTTPError`, `Timeout`,
`JSONDecodeError` and malformed payloads become the client's own exceptions,
with `raise ... from exc` always, so the traceback still says which call
failed.

```python
        try:
            response = self._session.post(..., timeout=self._timeout)
            response.raise_for_status()
        except requests.Timeout as exc:
            raise PaymentUnavailable("payments timed out") from exc
        except requests.HTTPError as exc:
            if exc.response.status_code == 402:
                raise PaymentDeclined(self._reason(exc.response)) from exc
            raise PaymentUnavailable(f"payments returned {exc.response.status_code}") from exc
```

Distinguish **declined** (the vendor answered and the answer is no — don't
retry) from **unavailable** (no answer — retrying may work). That distinction
is what a task handler needs and what a bare `except Exception` destroys. A
vendor status may decide which exception to raise; it never leaves the client.

**In services:**

- Catch only what you can act on. A service that swallows a failure and returns
  `None` moves the error three layers away with the cause gone.
- No bare `except:`, no `except Exception: pass`, no `except Exception: return
  None`. Where a broad catch is right (a sweep that must not stop on one bad
  row), log with the identifiers and continue deliberately, row by row.
- Wrap a group of writes in `atomic()` so a raise leaves no half-applied state.
- **Translate `IntegrityError`** into the domain's exception — the caller needs
  `DuplicateOrder`, not a constraint name. Catch it inside its own `atomic()`
  block: once a transaction has hit one it is broken and nothing further runs
  in it.
- Log where you have the context and raise onward; don't log the same failure
  at every level.

**In the view layer**, domain failures become HTTP, in one place — a project
`EXCEPTION_HANDLER`, not a `try` / `except` in thirty views:

| Domain exception | Response |
|---|---|
| `ValueError`, a validation failure | 400 |
| A refusal based on ownership or role | 403 |
| A missing object | 404 |
| `InsufficientStock`, `PaymentDeclined` — understood and refused | 409 or 422, attributes in the body |
| `RateLimited` | 429, with `Retry-After` if known |
| `PaymentUnavailable`, other upstream failures | 502 or 503 |
| Anything unhandled | 500, logged with the traceback, no internals in the body |

A task handler maps the same exceptions to its own vocabulary — retry the
unavailable, dead-letter the refusals. Same exceptions, different translation,
which is the whole reason they are not HTTP exceptions.

## Models

What to model: **Schema and API design**. How to express it in Django:

- `__str__` on every model, explicit `related_name` on every relation, explicit
  `on_delete` on every `ForeignKey`.
- Choices as `TextChoices` / `IntegerChoices`, never bare string literals
  compared in code.
- Avoid `null=True` on text fields — the empty string is the blank value.
  `blank=True` is about form validation, `null=True` about the column.
- Put invariants in the database, the one line of defense a migration, a shell
  session or the admin can't walk past:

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

- `CheckConstraint` takes `condition=`; the old `check=` keyword is gone. A
  database-applied default is `db_default=`, a computed column is
  `GeneratedField`, a multi-column key is `models.CompositePrimaryKey("a", "b")`.
- `save()` does **not** call `full_clean()`, so model validators and
  constraints don't run on a plain `.save()` or `.create()`. Shape validation is
  the serializer's job (line 2), the database constraint is what holds (line 4);
  a validator is neither.

## Queries

The ORM fetches one row at a time for anything not already loaded, so N+1 is
the default and has to be designed away.

- `select_related()` for forward `ForeignKey` / `OneToOneField`,
  `prefetch_related()` for many-to-many and reverse relations.
- **Django 6.1**: `QuerySet.fetch_mode(models.FETCH_PEERS)` batches a missed
  field across the whole queryset — two queries instead of 1+N, without naming
  relations up front. `models.FETCH_RAISE` raises `FieldFetchBlocked` instead
  of querying, which proves a path has no lazy fetches.
- Do the work in the database: `update()` / `delete()` on a queryset,
  `values_list()` for rows rather than instances, `exists()` rather than
  `count()` to ask whether anything matches, `iterator()` for a result set too
  large to hold — and none of them when you're about to evaluate the queryset
  anyway.
- Reusable query logic goes on a `QuerySet` via `as_manager()` (or
  `Manager.from_queryset()`), not copied into views.
- Measure before rewriting: `assertNumQueries` says how many, `explain()` says
  why one is slow.

## Transactions

- `transaction.atomic()` around writes that must land together.
  `atomic(durable=True)` fails loudly if nested, for an outermost guarantee.
- **Side effects go in `transaction.on_commit()`** — emails, task enqueues,
  cache purges, webhooks. Inside the transaction they run for work that may
  still roll back, and a task can start before its rows are visible.

```python
with transaction.atomic():
    order = Order.objects.create(...)
    transaction.on_commit(lambda: confirm_order.enqueue(order.pk))
```

- Check-then-act needs `select_for_update()` inside `atomic()`, in a short
  block — it holds a lock. An atomic counter (`F()`, `update_or_create`) is
  cheaper where it fits.
- `TestCase` wraps each test in a transaction, so `on_commit` callbacks don't
  run without `captureOnCommitCallbacks()` or `TransactionTestCase`.

## Views and the API layer

What the contract should look like: **Schema and API design**. How to serve it:

**Use DRF.** Anything returning data is a DRF view with a serializer and a
permission class — not a plain Django view assembling a `JsonResponse`, not a
hand-rolled parse of `request.body`. It is what gets you validation, content
negotiation, consistent error bodies, pagination, throttling and a browsable
API without writing any of them. Server-rendered pages and the admin stay on
Django's views, templates and forms, under the same rule: resolve input, call a
service, render — and a view reading `request.POST` directly is skipping
validation.

- **DRF's default permission is `AllowAny`.** Set `DEFAULT_PERMISSION_CLASSES`
  so an endpoint can't become public by omission, and declare
  `permission_classes` where the rules differ.
- Least machinery that fits: `APIView` for one endpoint, `generics.*` for
  standard CRUD, `ViewSet` plus a router when a resource has the full set.
- `serializer.is_valid(raise_exception=True)` — DRF turns it into a 400 with
  field errors, so no manual error response.
- `ModelSerializer` for models, a plain `Serializer` for input that isn't one
  (query parameters). Validation lives there: `validate_<field>()` for a field,
  `validate()` for rules spanning fields.
- Set the view's `queryset` / `get_queryset()` with `select_related` /
  `prefetch_related` applied — a serializer walking relations is where DRF
  N+1s appear.
- A write that does more than save a row is a service call, not an inlined
  `perform_create()`:

```python
class OrderViewSet(viewsets.ModelViewSet):
    queryset = Order.objects.select_related("account")
    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def create(self, request):
        serializer = PlaceOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = self.order_service.place(request.user.account, **serializer.validated_data)
        return Response(OrderSerializer(order).data, status=201)
```

## Background work

A managed queue in production, a thread pool locally and in CI, and one
dispatch helper as the only place that branches on the environment. Adding or
changing a queue, worker or handler endpoint: read
[background-work.md](background-work.md) first — it has the per-provider
shapes, the dispatch helper and the handler rules. Every time you enqueue:

- Enqueue from `on_commit`, so a task never starts for a transaction that rolls
  back and then can't find its rows.
- Pass identifiers, never objects: by the time the task runs, a serialized copy
  is stale.
- Handlers are idempotent, because the queue will deliver twice eventually.

## Settings and secrets

- Secrets come from the environment, never a committed file. The repo's
  CLAUDE.md says where they're stored and how to add one.
- `DEBUG = False` and a real `ALLOWED_HOSTS` outside development; run
  `manage.py check --deploy` before shipping a settings change.
- **One settings module that reads the environment**, not a module per
  environment — those drift, and the one that breaks is the one nobody runs
  locally. Behaviour differences are named settings with safe defaults
  (`USE_TASK_QUEUE`, `EMAIL_BACKEND`), so switching one costs an environment
  variable rather than a code path.
- A missing secret fails at startup: read required settings with no default
  (`env("API_KEY")`), so a bad deploy dies immediately and visibly.
- **Adding one is a four-part change in a single PR:** the secret store or
  deploy manifest, the local `.env`, the settings module, and whatever
  documents it. In settings but not in the manifest is a working local branch
  and a broken deploy.

## Migrations

- Run `makemigrations` with the model change and commit both together; a model
  change without its migration is a broken deploy.
- Read the generated file before committing, and name data migrations
  descriptively.
- `RunPython(forwards, reverse)` — without `reverse_code` it can't be
  unapplied, and `RunPython.noop` is the honest reverse when there's nothing to
  undo.
- Keep schema changes and data backfills in separate migrations, with
  `atomic = False` on one that must not run in a single transaction (a long
  backfill, a concurrent index).
- A deploy where old and new code run at once needs backwards-compatible steps:
  add a nullable column, backfill, then enforce — not one migration renaming or
  dropping what the running code still reads.
- `sqlmigrate <app> <number>` shows the SQL first.

## Async

- Async views are an option, not an upgrade: they help a view that waits on
  I/O and cost complexity everywhere else.
- The ORM's async API is the `a`-prefixed methods (`aget()`, `acreate()`,
  `aexists()`, `aiterator()`, …). Mixing them with sync ones is how you get a
  `SynchronousOnlyOperation` in production and not in tests.
- Never call blocking code from an async view — `sync_to_async()`, or keep the
  view sync. A view that awaits one HTTP call and then does five sync queries
  was better off sync.

## Tests

Structure and assertions: `anorak:python-tests`.

- `TestCase` for anything touching the database, `TransactionTestCase` when the
  test needs real commits or `on_commit`, `SimpleTestCase` when it touches no
  database. With `pytest-django`, pytest functions and its fixtures (`db`,
  `client`, `settings`) instead of `TestCase` classes.
- **Test services directly**, with fakes passed to the constructor — that's
  where the behaviour is, and the test needs no client, URL or serializer. View
  tests then only prove the wiring: permission enforced, input validated,
  service called, status returned.
- Test a serializer apart from its view: its validation rules are where the
  edge cases live.
- Test failures, not just the happy path — `pytest.raises(InsufficientStock)`
  with assertions on the exception's attributes, never its message string. One
  test per client translation (timeout, declined, malformed payload) is what
  keeps a `requests` exception from reaching a view a year from now.
- Test a task handler by calling it twice and asserting the second call changes
  nothing; the queue's delivery is the provider's problem, idempotency is yours.
- `assertNumQueries()` pins the query count of a path that must not N+1;
  `FETCH_RAISE` (6.1) proves it directly.
- Mock every external client. Rate limits, cost and flakiness are not worth a
  test run.
- Run tests with the repo's own command; its CLAUDE.md names it.
