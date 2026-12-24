# Python rules a linter enforces

The rules below are each enforced by a stock `ruff` rule, so they are not in
[SKILL.md](SKILL.md). Read this file when the repo configures no linter, or
for the rule groups its config leaves out. `/anorak:claude-code-setup` offers
a config that selects all of them (`templates/lint/ruff.toml` in that skill).

Each heading names the ruff codes. `flake8` and `pylint` have equivalents for
most of them under different names.

## Imports (I001, E401, F403, TID252)

- At the top of the file, after the module docstring. Groups in this order,
  separated by a blank line, each sorted alphabetically by module path:
  `__future__`, standard library, third party, then the project's own
  packages. (I001)
- Absolute imports with the full package path
  (`from myproject.billing import invoices`), not relative ones. (TID252)
- One module per `import` line: `import os` and `import sys`, never
  `import os, sys`. `from x import a, b` is fine. (E401)
- No wildcard imports (`from x import *`). (F403)

## Naming (N818, N999)

- Exceptions that signal errors end in `Error`. (N818)
- Module files are `.py`, with no dashes in the name. (N999)

## Comparisons (E711, E712, E714, E721)

- `x is None` / `x is not None`, never `== None`. (E711)
- Never compare booleans to `True` / `False`, with `==` or `is`. (E712)
- `x is not y`, not `not x is y`. (E714)
- `isinstance(x, int)`, not `type(x) == int`. (E721)

## Functions (B006, B008, E731, RET503)

- No mutable or import-time-evaluated defaults:

  ```python
  def add_tags(item: Item, tags: Sequence[str] = ()) -> None: ...

  def schedule(job: Job, at: datetime.datetime | None = None) -> None:
      if at is None:
          at = datetime.datetime.now(tz=datetime.timezone.utc)
  ```

  Not `tags: list[str] = []` or `at=datetime.datetime.now()`. (B006, B008)
- Returns are consistent: if any `return` gives a value, every exit does,
  with an explicit `return None`. (RET503)
- `def`, never `name = lambda ...`. (E731)

## Exceptions (S101, E722, B904, B012, TRY300)

- Never `assert` to validate input or control flow; `python -O` strips
  asserts. Asserts are for tests and for internal invariants the code
  doesn't depend on. (S101, with tests excluded)
- Never a bare `except:`. (E722)
- Put the success path in `else:`: (TRY300)

  ```python
  try:
      value = cache[key]
  except KeyError:
      return load(key)
  else:
      return render(value)
  ```

- Translate an exception with `raise NewError(...) from err` so the cause
  stays in the traceback. (B904)
- No `return`, `break` or `continue` inside `finally`; they discard an
  in-flight exception. (B012)

## Resources (S113)

- Every network call sets a timeout (`requests` has none by default). (S113)

## Logging (T201, G004, TRY400)

- Use logging, not `print`, for diagnostics. (T201)
- Pass a constant pattern with `%` placeholders and the values as arguments,
  never an f-string, so disabled levels cost nothing and the pattern stays
  searchable: (G004)

  ```python
  logger.info('Loaded %d rows from %s', count, path)
  ```

- Inside `except`, `logger.exception(...)` records the traceback, not
  `logger.error(...)`. (TRY400)

## Type annotations (UP007, UP045, UP006, UP035, RUF013)

- `X | None`, not `Optional[X]` or `Union[X, None]`. (UP007, UP045)
- Never an implicit optional: `name: str = None` is
  `name: str | None = None`. (RUF013)
- Built-in generics (`list[int]`, `dict[str, int]`, `tuple[int, ...]`,
  `type[User]`), never `typing.List` / `typing.Dict`. (UP006, UP035)
- Abstract types come from `collections.abc` (`Sequence`, `Mapping`,
  `Iterable`, `Callable`), never from `typing`. (UP035)

## Docstrings (D)

Selected as `D` with `convention = "google"`.

- Always `"""`. (D300)
- The summary line sits on the opening line (D212), fits in one line (D200),
  and ends with a period (D415). More detail follows after one blank line.
  (D205)
- Required on every module, every public class, function and method.
  (D100-D107)
- Summary mood: imperative (`"""Return the active users."""`, PEP 257).
  (D401, selected on top of the convention, which excludes it)
- `Args:` has one entry per parameter. (D417)
- No blank line after a function docstring (D202). One blank line after a
  class docstring, before the first method. (D204, selected on top of the
  convention)

## Comments (TD003)

- `TODO` links to an issue:
  `# TODO(github.com/org/repo/issues/123): Drop once clients send v2.`
  (TD003, TD004, TD005; TD002 is off on purpose — the link replaces the
  author.)
