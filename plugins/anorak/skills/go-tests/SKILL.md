---
name: go-tests
description: >
  Go testing conventions from the Uber Go Style Guide, plus the Go wiki's
  Test Comments and the testing package for what it doesn't cover. Covers
  where tests live, running them, naming, testify's require and assert,
  table tests (tests, tt, give and want), when to split a table, parallel
  subtests, gomock mocks, injected dependencies, goroutine leak checks,
  helpers, examples, benchmarks, fuzz tests, and what to avoid.
  TRIGGER when: writing, editing, or reviewing Go test code (_test.go files).
  DO NOT TRIGGER when: working in a non-Go language, or only on production
  code.
metadata:
  version: "2.0.1"
---

# Go Test Conventions

Sources. Earlier ones win a disagreement:

1. The [Uber Go Style Guide](https://github.com/uber-go/guide/blob/master/style.md):
   its [Test Tables](https://github.com/uber-go/guide/blob/master/style.md#test-tables)
   pattern and the test rules and examples in its other sections.
2. For what Uber doesn't cover: [Go Test Comments](https://go.dev/wiki/TestComments)
   and the [`testing`](https://pkg.go.dev/testing) package.

General Go style (naming, errors, interfaces) lives in `anorak:go-code-style`,
including its "Be consistent" rule: in a package whose tests already do
something differently (plain `if` checks instead of testify, hand-written
fakes instead of gomock), match them rather than mix two styles.
Project-specific test commands, fixtures and mocks live in the repo's
CLAUDE.md or `codebase-overview` skill.

## Where tests live

| Kind | File | Package |
|------|------|---------|
| Unit | `foo_test.go` next to `foo.go` | `package foo`: can reach unexported names |
| Black box | `foo_test.go` next to `foo.go` | `package foo_test`: only the public API; also breaks import cycles |
| Example | `example_test.go` | `package foo_test`, so examples show the `foo.` qualifier users write |
| Fixtures | `testdata/` | ignored by the go tool |

- Generated mocks go in their own package next to the code that owns the
  interface: `foomock` (`xmock.NewMockX` in Uber's examples).
- Tests that need real infrastructure skip under `-short`
  (`if testing.Short() { t.Skip("needs postgres") }`), or use the build tag
  the repo already has.

## Running

| Command | What it runs |
|---------|-------------|
| `go test ./...` | Every package in the module |
| `go test ./internal/orders` | One package |
| `go test -run 'TestParse$' ./parser` | Tests matching the regexp |
| `go test -run 'TestParse/90s' ./parser` | One subtest |
| `go test -race ./...` | With the race detector; always for concurrent code |
| `go test -count=1 ./...` | Without the test result cache |
| `go test -short ./...` | Skips long tests |
| `go test -bench=. -benchmem -run='^$' ./...` | Benchmarks only |
| `go test -fuzz=FuzzParse -fuzztime=30s ./parser` | One fuzz target |

`go test` runs a subset of `go vet` first; a vet finding fails the run.

## Naming

- `func TestXxx(t *testing.T)` names what it tests: `TestParse`,
  `TestClient_Do` for a method. An underscore may group a function's tests
  by what they check: `TestMyFunction_WhatIsBeingTested`,
  `TestDoComplexThing_CallsX`.
- Subtest names show in the output and are passed to `-run`, so keep them
  short. Spaces become `_` and slashes split the `-run` pattern.

## Assertions

Use [testify](https://github.com/stretchr/testify), as Uber's examples do.
Add it to `go.mod` if it's missing, unless the package's tests already use
plain `if` checks.

- `require` stops the test (it calls `t.FailNow`). Use it for anything the
  rest of the test depends on: setup, an error that leaves no result to
  check. `assert` records the failure and goes on. Use it for the checks
  themselves, so one run shows every mismatch.
- Expected value first, then actual: `assert.Equal(t, tt.want, got)`.
  Reversed arguments make the failure message lie.
- Errors: `require.NoError(t, err)` before using the result;
  `assert.ErrorIs` / `assert.ErrorAs` for the exported error variables and
  types a function returns, which Uber says to test as part of its
  contract; `assert.EqualError(t, err, "Y failed")` to check a message.
- Compare whole values: one `assert.Equal` on the expected struct, slice or
  map, not one per field. testify prints a diff. Several return values each
  get their own check.
- Inside a subtest the subtest name identifies the case. Add a message
  argument only when the call alone wouldn't:
  `assert.Equal(t, want, got, "Parse(%q)", in)`.
- `t.Fatal` or `require`, never `panic`, so the test is marked failed.

## Table tests

Use a table with subtests when the same logic runs against several inputs
and outputs. Name the slice `tests` and each case `tt`, and prefix inputs
with `give` and outputs with `want`:

```go
func TestSplitHostPort(t *testing.T) {
	tests := []struct {
		give     string
		wantHost string
		wantPort string
	}{
		{
			give:     "192.0.2.0:8000",
			wantHost: "192.0.2.0",
			wantPort: "8000",
		},
		{
			give:     ":8000",
			wantHost: "",
			wantPort: "8000",
		},
	}

	for _, tt := range tests {
		t.Run(tt.give, func(t *testing.T) {
			host, port, err := net.SplitHostPort(tt.give)
			require.NoError(t, err)
			assert.Equal(t, tt.wantHost, host)
			assert.Equal(t, tt.wantPort, port)
		})
	}
}
```

- Name subtests after `tt.give` when it's a short string; otherwise give
  the cases a short `desc` field.
- Name the fields in case literals. A table with three or fewer fields may
  omit them: `{"90s", 90 * time.Second}`.
- Leave out zero-value fields, except where the name adds meaning
  (`{give: "0", want: 0}`).

### Keep tables simple

A table only works when every case runs the same logic. Never put complex
or conditional logic inside the subtest loop; split the table into several
tables or separate `Test...` functions when it needs:

- several branching pathways: `shouldError`, `expectCall`, `shouldCallX`;
- `if` statements that set mock expectations per case;
- functions in the table: `setupMocks func(*FooMock)`;
- fields that some cases don't use, or logic that some cases skip.

Aim for the narrowest unit of behavior and shallow test depth: few
assertions that need an earlier one to hold, and none that are conditional.
One exception: a short, straightforward test body may branch once, success
versus failure, on a field like `shouldErr`. Cases that differ only in input
and output stay together in one table, so they're easy to compare.

### Parallel subtests

- Call `t.Parallel()` at the start of a subtest only when cases share no
  mutable state, and not with `t.Setenv` or `t.Chdir`.
- Before Go 1.22 (the `go` line in `go.mod`), copy the loop variable
  (`tt := tt`) before a parallel `t.Run`, or every subtest sees the last
  case. From 1.22 on, each iteration has its own variable; don't copy.

## Mocks and dependencies

- Never call a real external service from a unit test.
- Mock interface dependencies with gomock from
  [go.uber.org/mock](https://github.com/uber-go/mock), the maintained
  fork; `github.com/golang/mock` is archived. Generate mocks with `mockgen`
  the way the repo already does (a build rule, a Makefile target); in a repo
  with no setup, from a `//go:generate` line:
  `//go:generate mockgen -source=store.go -destination=storemock/store.go -package=storemock`.
- Each test sets up its own mocks and expectations, unconditionally. A case
  that needs different calls is a different test:

  ```go
  func TestDoComplexThing_CallsX(t *testing.T) {
  	ctrl := gomock.NewController(t)
  	xMock := xmock.NewMockX(ctrl)
  	xMock.EXPECT().Call().Return("XResponse", nil)
  	yMock := ymock.NewMockY(ctrl)

  	got, err := DoComplexThing("inputX", xMock, yMock)

  	require.NoError(t, err)
  	assert.Equal(t, "want", got)
  }
  ```

  `gomock.NewController(t)` checks missing calls when the test ends; no
  `defer ctrl.Finish()`.
- Don't swap package-level variables in tests (`_timeNow = ...` with a
  deferred restore). Production code takes the dependency as a field or
  parameter, and the test sets it:

  ```go
  s := newSigner()
  s.now = func() time.Time { return someFixedTime }
  assert.Equal(t, want, s.Sign(give))
  ```
- Test an HTTP client against `httptest.NewServer`, not a mock of its
  transport.
- Time: inject a clock or `now func() time.Time`, or run the test inside
  `testing/synctest` (Go 1.25) so sleeps and timers use fake time. Random
  input: inject a seeded source.

## Goroutines

- Packages that start goroutines check for leaks with
  [go.uber.org/goleak](https://pkg.go.dev/go.uber.org/goleak): once per
  package with `func TestMain(m *testing.M) { goleak.VerifyTestMain(m) }`,
  or per test with `defer goleak.VerifyNone(t)`.
- Never call `require`, `t.Fatal` or `t.FailNow` from a goroutine the test
  started: they must run on the test's goroutine. Use `assert` or `t.Error`
  there and return.
- Wait for goroutines with a channel or `sync.WaitGroup`, never
  `time.Sleep`.

## Helpers and setup

- A helper sets up or cleans up. It takes `t` (after `ctx`, if any), calls
  `t.Helper()` first so failures point at the caller, and uses `require` to
  stop the test when setup fails:

  ```go
  func readFixture(t *testing.T, name string) []byte {
  	t.Helper()
  	data, err := os.ReadFile(filepath.Join("testdata", name))
  	require.NoError(t, err, "read fixture %s", name)
  	return data
  }
  ```
- Use the `testing` built-ins: `t.Cleanup`, `t.TempDir()`, `t.Setenv`,
  `t.Context()` and `t.Chdir` (Go 1.24).
- Set up only what each test needs, in that test. No shared setup in
  `init`. `TestMain` only when the whole package needs it (goleak, an
  expensive resource that must be torn down).

## Other test types

- **Examples** (`func ExampleParse()`, `func ExampleClient_Do()`) with an
  `// Output:` comment are documentation that runs; use them for library
  APIs.
- **Benchmarks**: `for b.Loop() { Parse(input) }` (Go 1.24); before that,
  `b.ResetTimer()` after setup and `for range b.N`.
- **Fuzz tests** (`func FuzzParse(f *testing.F)`, seeded with `f.Add`) for
  parsers and round-trips like `Decode(Encode(x)) == x`. A failing input is
  saved under `testdata/fuzz/`; commit it so it runs as a regular case.

## What to avoid

- `panic` in tests; `require` or `t.Fatal` from a goroutine the test
  started.
- `assert.Equal(t, got, want)`: expected comes first.
- Table tests with `shouldCallX` flags, per-case mock setup, or functions
  in the table.
- Swapping package-level variables instead of injecting the dependency.
- Goroutine-starting packages without a goleak check.
- `time.Sleep` to wait for something; tests that pass only with the right
  timing.
- Shared state between tests, and tests that depend on running order.
- Testing the standard library or third-party packages instead of your own
  code.
