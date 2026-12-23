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
  version: "2.8.0"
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
  `serializers.py`, `exceptions.py`, `urls.py`, `admin.py`, `tasks.py` and
  `migrations/` — any of which becomes a package once it grows (below).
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

### Splitting a module that has grown

**One file per kind, until it is genuinely too big.** `views.py` stays
`views.py`. Don't create a package for a module that doesn't need one, don't
split a 400-line file because it might grow, and don't scaffold an empty
`views/` directory in a new app: a package of five 150-line files is harder to
read and search than the 750-line file it came from, and every import and
`__init__.py` line is maintenance bought for nothing.

Two conditions, both required, before splitting:

1. **Past about 2,000 lines** — `models.py`, `views.py`, `serializers.py`,
   `filters.py`, `exceptions.py`, `signals.py`, `admin.py`, `tasks.py`.
2. **There is an obvious grouping** the domain already has. If the only way to
   divide the file is arbitrary, splitting it just scatters the problem; the
   length is then a symptom of the design (see **Schema and API design**).

Then it becomes a package, the same move as splitting an overgrown service
(**When one service grows too many purposes**):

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

- **Split the module that outgrew itself, not every module in the app.** The
  app above has one package and two plain files, and that is the normal state
  of a large app — not a transitional one.
- Keep the kind in the filename (`order_views.py`, not `orders.py`), so a file
  open on its own says what it is and a grep for `_views` finds the layer.
- **If a sibling splits later, group it the same way.** Once `serializers.py`
  does cross the line, it splits into auth / order / account to match, so a
  reader who knows where a view lives can guess the serializer's path. This is
  how to split a sibling, not a reason to split one now.
- `__init__.py` re-exports and holds nothing else, so `urls.py`, every import
  and every test stay as they were.
- **A `models/` package is first-class** — Django's own docs name
  `models/__init__.py` alongside `models.py`, `app_label` is only needed for a
  model defined outside an installed app, and moving a model between modules
  inside the app needs no migration. The one thing to remember is Python's,
  not Django's: `AppConfig.import_models()` imports `<app>.models` and nothing
  else, so `models/__init__.py` has to import the submodules or those model
  classes never execute. A model the registry never sees is one
  `makemigrations` writes a deletion for.
- Signals still need connecting from `AppConfig.ready()` after the split, and
  an unimported `signals/` submodule is a receiver that silently never fires.

## Lines of defense against bad input

Validation is layered, and **no layer assumes an earlier one ran.** The
service is called directly by a command, the database is written by a
migration, a shell session and the admin. Each layer checks what the layers
above it cannot know:

| Line | Layer | Checks | Can't know |
|---|---|---|---|
| 1 | Permission | Who is asking, and whether they may do this kind of thing at all | Anything about the payload |
| 2 | Serializer | Shape: fields present, types, ranges, enum membership, cross-field rules | Anything needing the database or the domain's current state |
| 3 | Service | The domain: state transitions, ownership of *this* object, invariants spanning other rows, idempotency | Whether a concurrent request is doing the same thing right now |
| 4 | Model and database | Invariants that must hold whatever wrote the row: `NOT NULL`, `UniqueConstraint`, `CheckConstraint`, foreign keys | The request, the user, the intent |

- **Reject as early as the information allows.** Permission first because it is
  the cheapest and needs no payload: an unauthorized request should cost no
  parsing and no query. A field that could have been caught by a serializer
  should not reach a service, and nothing unvalidated from `request.data`
  should either.
- **Each layer checks what the ones above it can't** — it doesn't repeat them.
  Re-validating a serializer's types inside the service is noise; checking
  whether the order is still cancellable is the service's job alone, because
  only it knows the state.
- **Where a check is duplicated on purpose, the lower layer is the authority.**
  A service checks uniqueness so the caller gets a clear error; the unique
  constraint is what makes it true. An upper-layer check is never atomic — two
  requests both pass it — so expect `IntegrityError`, catch it, and translate
  it into the domain exception the service would have raised
  (see **Errors**).
- **A task payload is input too.** A handler fed by a queue validates what it
  received exactly as a view does: the queue is not a trusted caller, and a
  retried message may be stale.
- The model layer is the only line that also covers migrations, admin edits,
  shell sessions and bugs in the three layers above it. That is why invariants
  belong in the database (see **Models**) and not only in a service method.

## Schema and API design

**Complexity in the schema does not stay in the schema.** A table whose rows
need a `type` column to say what the other columns mean forces a branch in
every service method that reads it, a conditional field in the serializer, a
variant payload in the API, and finally a client that rebuilds your model
badly in TypeScript to make sense of the response. One awkward modelling
decision is paid for once in the migration and then every day, in four
codebases, by people who never saw the table.

It runs the other way too. An endpoint shaped around one screen pulls a
service method per screen behind it, and eventually a column per screen. The
two ends of the stack — the data model and the API contract — are the two
places where an hour of design saves a year of work, and the only two that
are expensive to change later: a schema change is a migration, a backfill and
a deploy sequence, and a contract change is every client that ever shipped.

Design both from the domain, not from today's caller:

- **Model the domain, not the screen and not the import file.** A table named
  after a dashboard or a vendor's CSV layout is wrong by the second dashboard
  and the second vendor.
- **One fact in one place.** A value stored twice needs code to keep the
  copies equal, in every layer that writes either one. Denormalise when a read
  problem has been measured, with one writer and a constraint or a scheduled
  rebuild behind it.
- **Pick the grain deliberately:** one row is one entity or one event, at the
  finest grain you will need to query. Aggregates are derived — a query, an
  annotation or a view — and become stored rows only when a measurement says
  so.
- **Explicit columns beat a JSON blob.** JSON is for payloads you store and
  return whole; the moment something filters, sorts or joins on a key inside
  it, that key is a column. Attribute-value tables are the same mistake with
  joins.
- **A `type` column that changes the meaning of other columns is two tables.**
  Nullable columns that only apply to one variant are the symptom.
- **Every nullable column is a branch in every layer above it.** Make it a
  decision ("absent means never set, and the code handles that") rather than a
  default.
- **One name per concept, all the way up.** If the model says `account`, the
  serializer, the endpoint and the client say `account`. Renaming a concept
  on the way out buys a translation layer in each direction, forever.
- **One representation per resource, not one per consumer.** A client that
  needs less uses sparse fields or filtering; a client that needs more uses
  expansion or a second request. `/orders-for-dashboard` is a schema leak with
  a URL.
- The smell, in both directions: a client joining two endpoints to render one
  screen, or a service branching on a column to learn what a row means. Both
  say the design pushed its complexity outward instead of absorbing it.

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
- Raise domain exceptions, never HTTP ones (see **Errors**).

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
- **One class until it genuinely has two purposes.** A service with four
  methods is a service, not a package waiting to happen; splitting on a
  purpose it doesn't have yet gives you a base class with one subclass and a
  directory to open for every read. When the second purpose does arrive,
  split then — it costs an afternoon while the callers are views and commands,
  and a week once tasks, handlers and other services have joined them.

### Clients

**A client is a class too**, one per external API — not a module of functions
taking a token argument, and not `requests.post()` called from a service. The
class is what gives the credentials, the session, the timeouts, the retries
and the error translation one home.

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
- The client owns the transport: timeouts on every request, a retry policy for
  the calls worth retrying, and the vendor's failures translated before they
  leave (see **Errors**). A `requests.HTTPError` escaping a client is a bug.

## Errors

**Nothing below the view layer raises an HTTP exception or knows a status
code.** A service runs under a view today, a `manage.py` command tonight, a
task handler after the next deploy and a script someone writes in a hurry, and
only one of those four can do anything with a 400. So:

- Never raise `rest_framework.exceptions.*` (`ValidationError`,
  `PermissionDenied`, `NotFound`, `APIException`) from a service, a client, a
  manager or a model — every one of them carries a `status_code`, which is the
  tell that it belongs to the API layer. `django.http.Http404` and
  `django.core.exceptions.PermissionDenied` are the same trap: Django's
  handler turns them into 404 and 403, so raising them from a service means a
  management command fails with an HTTP concept.
- Never return a status code, a `Response`, or a `{"error": ..., "code": 400}`
  dict from a service either. Smuggling the status past the type system is the
  same mistake with more steps.

### Which exception to raise

- **Use the standard exceptions where they fit.** `ValueError` for a value
  that is wrong on its face, `TypeError` for the wrong type, `LookupError` /
  `KeyError` for a missing entry, `PermissionError` for access denied by the
  OS or a file. A custom `InvalidQuantityError` that means exactly `ValueError`
  is a synonym the caller has to learn.
- **Write a custom exception when the condition is domain-specific** — when
  the caller needs to tell this failure apart from every other failure to
  react to it. `InsufficientStock`, `PaymentDeclined`, `MarketClosed`,
  `RateLimited` are decisions, not bad values.
- One base exception per domain, in the app's `exceptions.py`, so a caller can
  catch the whole domain or one case:

```python
class OrderError(Exception):
    """Base for every order failure."""


class InsufficientStock(OrderError):
    def __init__(self, sku: str, requested: int, available: int):
        self.sku, self.requested, self.available = sku, requested, available
        super().__init__(f"{sku}: requested {requested}, {available} available")
```

- Carry the facts as attributes, not only in the message string. The view
  needs them to build a response body and the handler needs them to decide on
  a retry; re-parsing a formatted string is how that goes wrong.
- Name what happened, not what the caller should do about it:
  `PaymentDeclined`, never `ReturnBadRequest`.

### In clients

A client translates. The vendor's `HTTPError`, `Timeout`,
`JSONDecodeError`, `KeyError` on an unexpected payload and 500-with-a-200-body
all become the client's own exceptions, with the original attached:

```python
    def charge(self, account, amount) -> Charge:
        try:
            response = self._session.post(..., timeout=self._timeout)
            response.raise_for_status()
        except requests.Timeout as exc:
            raise PaymentUnavailable("payments timed out") from exc
        except requests.HTTPError as exc:
            if exc.response.status_code == 402:
                raise PaymentDeclined(self._reason(exc.response)) from exc
            raise PaymentUnavailable(f"payments returned {exc.response.status_code}") from exc
        return Charge.from_payload(response.json())
```

- `raise ... from exc` always: the traceback is the only thing that says which
  call actually failed.
- Distinguish **declined** (the vendor answered, the answer is no — don't
  retry) from **unavailable** (the vendor didn't answer — retrying may work).
  That single distinction is what a task handler needs and what a bare
  `except Exception` destroys.
- A vendor status code may decide *which* exception to raise; it never leaves
  the client.

### In services

- Catch only what you can act on. Everything else propagates — a service that
  swallows a failure and returns `None` moves the error to a stack trace three
  layers away, with the cause gone.
- No bare `except:`, no `except Exception: pass`, and no
  `except Exception: return None`. If a broad catch is genuinely right
  (a background sweep that must not stop on one bad row), log with the
  identifiers and continue deliberately, one row at a time.
- Wrap a group of writes in `atomic()` so a raised exception leaves no
  half-applied state (see **Transactions**).
- **Translate `IntegrityError` into the domain's own exception.** A constraint
  firing is the fourth line of defense doing its job (see **Lines of defense
  against bad input**), and the caller needs `DuplicateOrder`, not a database
  error naming a constraint. Catch it inside its own `atomic()` block — once a
  transaction has hit an `IntegrityError` it is broken, and nothing further
  can run in it.
- Log where you have the context and raise onward; don't log the same failure
  at every level on the way up.

### In the view layer

The API layer is where domain failures become HTTP. DRF's
`exception_handler`, or an explicit `except` in the view, does the mapping:

| Domain exception | Response |
|---|---|
| `ValueError`, a validation failure | 400 |
| A domain refusal based on ownership or role | 403 |
| A missing object | 404 |
| `InsufficientStock`, `PaymentDeclined` — the request was understood and refused | 409 or 422, with the attributes in the body |
| `RateLimited` | 429, with `Retry-After` if the client knows it |
| `PaymentUnavailable` and other upstream failures | 502 or 503 |
| Anything unhandled | 500, logged with the traceback, no internals in the body |

- Do the mapping in one place — a custom `EXCEPTION_HANDLER` for the project,
  not a `try` / `except` repeated in thirty views.
- A task handler maps the same exceptions to its own vocabulary: retry for the
  unavailable ones, dead-letter or `needs-human` for the refusals. Same
  exceptions, different translation — which is the whole reason they are not
  HTTP exceptions.

## Models

What to model and how to shape it: **Schema and API design**. What follows
is how to express it in Django.

- `__str__` on every model, explicit `related_name` on every relation,
  explicit `on_delete` on every `ForeignKey`.
- Choices as `models.TextChoices` / `IntegerChoices`, never bare string
  literals compared in code.
- Avoid `null=True` on text fields: the empty string is the blank value.
  `blank=True` is about form validation, `null=True` about the column.
- Put invariants in the database, not only in Python — it is the one line of
  defense a migration, a shell session or the admin can't walk past:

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
- `save()` does **not** call `full_clean()`, so field validators and
  constraints declared on the model don't run on a plain `.save()` or
  `.create()`. Shape validation is the serializer's job (line 2); the database
  constraint is what actually holds (line 4). Don't treat a validator as
  either.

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

What the contract should look like: **Schema and API design**. What follows is
how to serve it.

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
- Test the failures, not just the happy path: `pytest.raises(InsufficientStock)`
  (or `assertRaises`) with assertions on the exception's attributes, never on
  its message string. One test per client translation — timeout, declined,
  malformed payload — is what keeps a `requests` exception from reaching a
  view a year from now.
- Mock every external client — payment providers, data vendors, mail, storage.
  Rate limits, cost and flakiness are not worth a test run.
- Run tests with the repo's own command (`manage.py test`, `pytest`, or a
  `make` target); its CLAUDE.md names it.
