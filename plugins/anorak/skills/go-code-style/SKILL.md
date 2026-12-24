---
name: go-code-style
description: >
  Go coding conventions from the Uber Go Style Guide, plus the Go wiki's
  Code Review Comments it builds on. Covers linting, interfaces, mutexes and
  atomics, slices and maps at API boundaries, channels, enums, time, errors,
  panics and exiting, globals and init, embedding, goroutine lifetimes,
  struct tags, naming, imports, file layout, declarations, struct and map
  literals, functional options and hot-path performance.
  TRIGGER when: writing, editing, formatting, or reviewing Go code (.go
  files), or asked to "fix style" / "check code quality" in a Go project.
  DO NOT TRIGGER when: working in a non-Go language, or only reading code
  without making changes.
metadata:
  version: "2.0.1"
---

# Go Code Style

Sources. Earlier ones win a disagreement:

1. The [Uber Go Style Guide](https://github.com/uber-go/guide/blob/master/style.md).
   Its rules apply as written. A few code samples here use newer standard
   library calls (`slices.Clone`, `wg.Go`) without changing what the rule
   asks.
2. What Uber builds on, for anything it doesn't cover:
   [Go Code Review Comments](https://go.dev/wiki/CodeReviewComments),
   [Effective Go](https://go.dev/doc/effective_go) and
   [Go Common Mistakes](https://go.dev/wiki/CommonMistakes).

Test rules live in `anorak:go-tests`. Project-specific commands live in the
repo's CLAUDE.md.

## Be consistent

- New packages, and packages that already follow the guide, get every rule
  here.
- Above all, be consistent. Some rules are objective (handle errors, don't
  leak goroutines), others are situational or taste (`_` prefixes, `&T{}`
  over `new(T)`, declaration grouping). When an existing package
  consistently settles a matter of taste differently, match it in new code
  there, or convert the whole package in its own change. Never mix two
  styles in one package: Uber applies the guide a package or more at a
  time.
- Consistency never excuses breaking an objective rule.

## Tooling

- Format with `goimports` (gofmt plus import grouping), as Uber's editors
  do on save. Don't hand-format against it.
- Code passes `go vet` and the repo's linters. Uber's minimum set is
  `errcheck`, `goimports`, `revive` (golint's successor), `govet` and
  `staticcheck`, run through `golangci-lint`
  ([example config](https://github.com/uber-go/guide/blob/master/.golangci.yml)).
  That config sets `exclude-use-default: false`, turning off golangci-lint's
  default exclusions, so unchecked `Close` / `Flush` errors and exported
  names without doc comments are reported too. Lint the same way across the
  codebase. Never loosen the config to get a change through; a suppression
  sits on the narrowest line, names the check and says why:
  `//nolint:errcheck // best-effort cleanup`.
- Soft line limit of 99 characters: wrap before it when you can, but a
  longer line is allowed.
- Check the `go` line in `go.mod` before using a feature this skill names:

  | Feature | Go |
  |---------|----|
  | `slices`, `maps`, `min`, `max`, `clear` | 1.21 |
  | A new loop variable per iteration | 1.22 |
  | `sync.WaitGroup.Go` | 1.25 |

## Interfaces

- Pass interfaces by value. You almost never need a pointer to an
  interface (`*io.Reader`); the value inside can still be a pointer, and
  must be when the methods modify it.
- Verify interface compliance at compile time where breaking it would break
  users: exported types whose API contract includes the interface, types
  (exported or not) in a family that implement the same interface, and any
  other type whose callers rely on it. Declare the check right after the
  type; the right-hand side is the zero value of the asserted type:

  ```go
  var _ http.Handler = (*Handler)(nil) // pointer type: nil
  var _ http.Handler = LogHandler{}    // struct type: empty literal
  ```
- Method sets: value-receiver methods work on values and pointers;
  pointer-receiver methods only on pointers and addressable values. Map
  elements aren't addressable, so with a `map[int]S` you can't call a
  pointer-receiver `Write` on `m[1]`; store `*S`. Likewise only `*S`, not
  `S`, satisfies an interface through pointer-receiver methods.

## Mutexes and atomics

- The zero `sync.Mutex` and `sync.RWMutex` are ready to use:
  `var mu sync.Mutex`, never `new(sync.Mutex)`.
- On a struct used by pointer, the mutex is a non-pointer named field, never
  embedded, even in an unexported type. Embedding makes `Lock` and `Unlock`
  part of the type's API.

  ```go
  type SMap struct {
  	mu sync.Mutex

  	data map[string]string
  }
  ```
- Use [go.uber.org/atomic](https://pkg.go.dev/go.uber.org/atomic). Its
  types (`atomic.Bool`, `atomic.Int64`, `atomic.Duration`, `atomic.String`)
  hide the raw value, so no read or write can skip the atomic operation. Not
  a raw `int32` updated with `atomic.SwapInt32` and read directly elsewhere:

  ```go
  type foo struct {
  	running atomic.Bool
  }

  func (f *foo) start() {
  	if f.running.Swap(true) {
  		return // already running
  	}
  	// start the foo
  }
  ```

## Slices and maps at boundaries

Slices and maps point to shared data, so copy them where ownership changes.

- Copy a slice or map you receive before storing it, so the caller's later
  writes don't change your state: `d.trips = slices.Clone(trips)`.
- Copy internal state before returning it, especially state a mutex guards:
  the caller reads the result after the lock is released.

  ```go
  func (s *Stats) Snapshot() map[string]int {
  	s.mu.Lock()
  	defer s.mu.Unlock()

  	return maps.Clone(s.counters)
  }
  ```

## Defer, channels and enums

- Release files, locks and other resources with `defer` right after
  acquiring them. Its cost is negligible; skip it only in a function proven
  to run in nanoseconds.
- A channel is unbuffered or has a buffer of one. Any other size needs a
  reason: how the size was chosen, what stops it filling under load and
  blocking writers, and what happens when it does.
- Enums are a custom type with an `iota + 1` const block, so the zero value
  isn't a valid member and an unset field stands out. Start at `iota` only
  when the zero value is the right default:

  ```go
  type Operation int

  const (
  	Add Operation = iota + 1
  	Subtract
  	Multiply
  )
  ```

## Time

- Do time math with the `time` package. A day isn't always 24 hours, nor a
  year 365 days.
- `time.Time` for instants, compared and shifted with its methods
  (`Before`, `Equal`, `Add`). `time.Duration` for periods:
  `poll(10*time.Second)`, never `poll(10)`.
- `t.AddDate(0, 0, 1)` for the same clock time on the next calendar day;
  `t.Add(24 * time.Hour)` for exactly 24 hours later.
- Keep `time.Time` and `time.Duration` at system boundaries: `flag.Duration`,
  RFC 3339 `time.Time` in `encoding/json`, RFC 3339 times and
  `time.ParseDuration` durations in YAML, `DATETIME` and `TIMESTAMP` columns
  through `database/sql` (when the driver supports it). Where a format
  can't carry a duration, use `int` or `float64` with the unit in the name:
  ``IntervalMillis int `json:"intervalMillis"` ``. Where it can't carry a
  time, use a `string` in RFC 3339 (`time.RFC3339`) unless the systems
  agreed on another format.

## Errors

### Declaring

Pick by whether callers must match the error and whether its message is
fixed:

| Callers match it? | Message | Declare |
|-------------------|---------|---------|
| No | static | `errors.New` |
| No | dynamic | `fmt.Errorf` |
| Yes | static | a top-level `var` with `errors.New` |
| Yes | dynamic | a custom error type |

- Exported error variables and types are part of the package's API. Export
  them only when callers need `errors.Is` or `errors.As`.
- Error variables are `ErrXxx` or `errXxx`; error types are `XxxError` or
  `xxxError`. The `err` prefix replaces the `_` prefix for unexported
  globals.

  ```go
  var ErrCouldNotOpen = errors.New("could not open")

  type NotFoundError struct {
  	File string
  }

  func (e *NotFoundError) Error() string {
  	return fmt.Sprintf("file %q not found", e.File)
  }

  // A caller:
  var notFound *NotFoundError
  if errors.As(err, &notFound) {
  	// handle it
  }
  ```

### Wrapping

- Return the error unchanged when you have nothing to add. Otherwise add
  context: `call service foo: connection refused`, not `connection refused`.
- `%w` when callers should reach the cause, the usual default. Callers come
  to rely on it, so when the cause is a known `var` or type, document and
  test it as part of the contract. `%v` hides the cause; switching to `%w`
  later is safe, the reverse breaks callers.
- Keep the context short: `"new store: %w"`, not
  `"failed to create new store: %w"`. Each "failed to" piles up as the
  error travels up (`failed to x: failed to y: ...`). Once the error leaves
  the process, mark it as one (an `err` log field, a "Failed" prefix).

### Handling

- Handle each error once. Match it with `errors.Is` / `errors.As` and handle
  each case; log it and degrade gracefully when the work is optional
  (emitting metrics); return a well-defined domain error; or return it,
  wrapped or unchanged. Never log it and return it too: every caller above
  would log it again.

  ```go
  tz, err := getUserTimeZone(id)
  if err != nil {
  	if !errors.Is(err, ErrUserNotFound) {
  		return fmt.Errorf("get user %q: %w", id, err)
  	}
  	tz = time.UTC // the user doesn't exist
  }
  ```
- Type assertions use the comma-ok form, `t, ok := i.(string)`, and handle
  `!ok`. The one-result form panics on the wrong type.

## Panics and exiting

- Production code doesn't panic; panics cascade into wider failures. Return
  an error and let the caller decide. Panic/recover is not error handling.
- Panic only for the truly irrecoverable (a nil dereference) and for a
  failure at program start:
  `var _statusTemplate = template.Must(template.New("name").Parse(_statusHTML))`.
- In tests, `t.Fatal` or `t.FailNow`, not `panic`, so the test is marked
  failed.
- `os.Exit`, `log.Fatal*` and any library call that exits (zap's
  `logger.Fatal`) only in `main`; every other function returns an error.
  Exiting elsewhere hides control flow, kills the test binary that calls it,
  and skips deferred calls.
- Exit at most once. `main` calls a `run` function that holds the logic and
  returns an error, and exits in one place:

  ```go
  func main() {
  	if err := run(os.Args[1:]); err != nil {
  		fmt.Fprintln(os.Stderr, err)
  		os.Exit(1)
  	}
  }
  ```

  `run`'s name and signature are free: it can take raw or parsed args,
  return an exit code (`os.Exit(run(args))`), or carry the code in a custom
  error type.

## Global state and init

- Don't mutate package-level variables, function values included
  (`var _timeNow = time.Now` swapped in tests). Inject the dependency
  instead: a struct field `now func() time.Time` that the constructor sets
  to `time.Now` and a test overrides.
- Avoid `init()`. Prefer an initializer: `var _defaultFoo = defaultFoo()`.
  When `init` is unavoidable, it is deterministic, doesn't depend on other
  `init` functions or their order, doesn't read the environment, working
  directory, arguments or machine state, and does no I/O. Anything else is a
  function `main` calls. Libraries never do "init magic".
- Fair uses of `init`: a value too complex for one assignment, pluggable
  registration (`database/sql` drivers, encoding registries), deterministic
  precomputation.

## Embedding

- Avoid embedding types, structs or interfaces, in exported structs. An
  embedded type is rarely necessary; it only saves writing delegate
  methods. Its methods and field become your API, and adding methods to an
  embedded interface, removing methods from an embedded struct, or removing
  or replacing the embedded type (even with one that satisfies the same
  interface) all break callers. Hand-write the delegate methods around an
  unexported field (`list *AbstractList`).
- Embed only for a tangible benefit, with no adverse effect on users.
  Litmus test: would you add every exported method and field of the inner
  type to the outer type by hand? If only some or none, use a named field.
  If all, embedding is fine, in an exported struct too (`Book` embedding
  `bytes.Buffer` below).
- Embedding must not:
  - be purely cosmetic or for convenience;
  - make the outer type harder to construct or use;
  - break its useful zero value (with an embedded `io.ReadWriter`,
    `b.Read(...)` on a zero `Book` panics; with an embedded `bytes.Buffer`
    it works);
  - expose unrelated methods or fields, unexported types, or implementation
    details, or let users observe or control the type's internals;
  - change its copy semantics, its API or type semantics;
  - embed a non-canonical form of the inner type;
  - change the inner methods' behavior through wrapping in a way that would
    surprise users.
- Never embed a mutex, even in an unexported type.
- Embedded fields go first, then a blank line, then the regular fields.

## Goroutines

- No fire-and-forget goroutines. Each one stops at a predictable time or can
  be told to stop (a `stop` channel, a cancelled context), and either way
  something can block until it has exited:

  ```go
  var (
  	stop = make(chan struct{}) // tells the goroutine to stop
  	done = make(chan struct{}) // tells us that it exited
  )
  go func() {
  	defer close(done)

  	ticker := time.NewTicker(delay)
  	defer ticker.Stop()
  	for {
  		select {
  		case <-ticker.C:
  			flush()
  		case <-stop:
  			return
  		}
  	}
  }()

  // Elsewhere:
  close(stop) // signal the goroutine to stop
  <-done      // and wait for it to exit
  ```
- Wait for several goroutines with a `sync.WaitGroup` (`wg.Go(f)`; before Go
  1.25, `wg.Add(1)` and `defer wg.Done()`), for one with a `done` channel it
  closes.
- A package that needs a background goroutine exposes an object that owns
  it: the constructor starts it, and a `Close`, `Stop` or `Shutdown` method
  signals it to stop and waits for it to exit. `init` never starts one.
- Check packages that start goroutines for leaks with
  `go.uber.org/goleak` in their tests.

## Marshaled structs

- Every field marshaled to JSON, YAML or another tag-named format has an
  explicit tag: ``Price int `json:"price"` ``. The serialized form is a
  contract with other systems; the tag keeps a Go rename from breaking it.

## Naming

- Don't use predeclared identifiers (`error`, `string`, `len`, `new`, `min`,
  `max`, `any`) as names, struct fields included: `err error` and
  `str string`, not `error error` and `string string`.
- Package names are lowercase with no capitals or underscores, short,
  singular (`net/url`, not `net/urls`), not `common`, `util`, `shared` or
  `lib`, and need no rename at most call sites.
- Functions are `MixedCaps`. Test functions may use underscores to group
  cases: `TestMyFunction_WhatIsBeingTested`.
- Unexported top-level `var`s and `const`s start with `_` (`_defaultPort`),
  so a use reads as global and deleting a local of the same name can't
  silently switch to the global. Unexported error variables use `err`
  instead (`errNotFound`).
- `Printf`-style functions take a name `go vet` already checks, or end in
  `f` (`Wrapf`, not `Wrap`) so `go vet -printfuncs=wrapf` can check them.

## Imports

- Two groups separated by a blank line: standard library, then everything
  else (goimports' default).
- Alias an import when its package name doesn't match the last element of
  its path (`client "example.com/client-go"`,
  `trace "example.com/trace/v2"`), or when two imports collide. Never
  otherwise.

## File layout

- Types, `const` and `var` first, then functions in rough call order,
  grouped by receiver, exported ones first.
- `NewXxx` / `newXxx` goes right after its type, before the type's methods.
  Plain helper functions go at the end of the file.

## Declarations

- Group related declarations in one block: `import (...)`, `const (...)`,
  `var (...)`, `type (...)`, inside functions too. Don't put unrelated ones
  together: `const EnvVar = "MY_ENV"` stays out of the `Operation` enum
  block. Adjacent variable declarations inside a function share one
  `var (...)` block even when unrelated.
- Top level: `var _s = F()`. Write the type only when it differs from the
  expression's (`var _e error = F()` where `F` returns `myError`).
- Locals: `:=` for an explicit value (`s := "foo"`), `var` when the zero
  value is the point (`var filtered []int`).
- Reduce scope: `if err := os.WriteFile(name, data, 0644); err != nil`,
  unless the result is needed after the `if` or the shorter scope would add
  nesting. A constant is declared inside its function unless several
  functions or files use it or it's part of the package's external
  contract.
- Raw string literals instead of escaping: `` `unknown error:"test"` ``.
- A format string declared outside the `Printf` call is a `const`, so
  `go vet` can check it.

## Slices, structs and maps

- `nil` is a valid empty slice: return `nil`, not `[]int{}`; check emptiness
  with `len(s) == 0`, never `s == nil`; `var nums []int` is ready to
  `append` to without `make`. A nil slice still differs from an empty one in
  places like JSON (`null` vs `[]`).
- Name the fields in struct literals (`go vet` enforces it for other
  packages' types). Test tables with three or fewer fields may omit them.
- Omit zero-value fields unless the name adds meaning (`want: 0` in a test
  case).
- No fields at all: `var user User`, not `user := User{}`.
- `&T{Name: "bar"}`, not `new(T)` and then field assignments.
- `make(map[K]V)` for an empty map or one filled by code, with a size hint
  when the size is known (`make(map[string]os.DirEntry, len(files))`); a map
  literal for a fixed set of entries. `make` keeps initialization visually
  distinct from a nil-map declaration (`var m map[K]V`, which panics on
  write).

## Function parameters

- Avoid naked parameters. When a literal's meaning isn't obvious, add a
  C-style comment: `printInfo("foo", true /* isLocal */, true /* done */)`.
  Better, replace the `bool` with a custom type (`type Region int`) that can
  later grow past two states.
- Functional options for optional arguments to constructors and public APIs
  you expect to grow, especially ones with three or more parameters already.
  Implement `Option` as an interface with an unexported `apply` method, not
  as closures, so options can be compared in tests and can implement
  `fmt.Stringer`:

  ```go
  type options struct {
  	cache bool
  	// ...
  }

  type Option interface {
  	apply(*options)
  }

  type cacheOption bool

  func (c cacheOption) apply(opts *options) {
  	opts.cache = bool(c)
  }

  func WithCache(c bool) Option {
  	return cacheOption(c)
  }

  // Open creates a connection.
  func Open(addr string, opts ...Option) (*Connection, error) {
  	options := options{cache: _defaultCache}
  	for _, o := range opts {
  		o.apply(&options)
  	}
  	// ...
  }
  ```

  Callers pass only what they need: `db.Open(addr)`,
  `db.Open(addr, db.WithCache(false))`.

## Control flow

- Reduce nesting: handle errors and special cases first, then `return` or
  `continue`, so the normal path stays unindented.
- No `else` that only sets a variable the `if` also sets: `a := 10`, then
  `if b { a = 100 }`.

## Performance

Only on hot paths:

- `strconv` over `fmt` to convert primitives to and from strings:
  `strconv.Itoa(n)`, not `fmt.Sprint(n)`.
- Convert a fixed string to `[]byte` once, outside the loop.
- Give `make` a capacity when the size is known: `make([]T, 0, n)` before
  appending (a slice gets exactly that capacity), `make(map[K]V, n)` (a
  map's is only a hint).

## Baseline from Code Review Comments and Effective Go

Uber builds on [Go Code Review Comments](https://go.dev/wiki/CodeReviewComments)
and [Effective Go](https://go.dev/doc/effective_go) without repeating them;
its linters (golint, now revive) enforce most of these:

- Initialisms keep one case: `ServeHTTP`, `userID`, `parseURL`; never
  `ServeHttp` or `userId`.
- A receiver's name reflects its type, often a one- or two-letter
  abbreviation (`c` for `Client`), the same in every method; never `this`
  or `self`.
- Getters have no `Get` prefix: `Owner()` and `SetOwner()` (Effective Go).
- Error strings aren't capitalized (unless they start with a proper noun or
  acronym) and don't end with punctuation, because they get wrapped:
  `errors.New("could not open")`.
- A function that takes a `context.Context` takes it as its first
  parameter, `ctx`. Don't store one in a struct.
- Every exported name has a doc comment, a full sentence that starts with
  the name: `// Open creates a connection.`

## What to avoid

- `panic` in production paths; `os.Exit`, `log.Fatal` or zap's `Fatal`
  outside `main`, or more than once in it.
- Logging an error and returning it; "failed to" in error context;
  one-result type assertions.
- Fire-and-forget goroutines; goroutines started from `init`.
- Embedded mutexes, `new(sync.Mutex)`; embedding in exported structs just
  to skip delegate methods; raw integers with `sync/atomic` functions
  instead of `go.uber.org/atomic`.
- Mutable globals; `init` that does I/O or reads the environment.
- Storing or returning a slice or map shared with the caller without
  copying it.
- Channel buffers bigger than one without a reason; enums whose zero value
  is a valid member by accident.
- `int` seconds or milliseconds instead of `time.Duration`; marshaled fields
  without tags.
- Predeclared identifiers as names; unexported top-level `var`s and
  `const`s without `_`.
- Returning `[]int{}`, checking `s == nil`, `User{}` for a zero value,
  `new(T)` for structs.
