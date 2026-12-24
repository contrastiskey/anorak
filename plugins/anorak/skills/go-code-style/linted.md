# Go rules a linter enforces

The rules below are each enforced by `golangci-lint` with the config
`/anorak:claude-code-setup` offers (`templates/lint/golangci.yml` in that
skill), so they are not in [SKILL.md](SKILL.md). Read this file when the
module has no `.golangci.*` config, or when its config leaves out the linter
named in the heading.

That config is Uber's minimum set (errcheck, govet, revive, staticcheck,
goimports) plus `containedctx`, `forcetypeassert`, `musttag`, `ineffassign`
and `unused`.

## Imports (goimports)

Two groups separated by a blank line: standard library, then everything else.

## Naming (revive `var-naming`, `receiver-naming`, `redefines-builtin-id`; staticcheck ST1003, ST1016)

- Initialisms keep one case: `ServeHTTP`, `userID`, `parseURL`; never
  `ServeHttp` or `userId`. Functions are `MixedCaps`. (`var-naming`, ST1003)
- Don't use predeclared identifiers (`error`, `string`, `len`, `new`, `min`,
  `max`, `any`) as names: `err error` and `str string`, not `error error`.
  (`redefines-builtin-id`)
- A receiver's name reflects its type, often a one- or two-letter
  abbreviation (`c` for `Client`), the same in every method; never `this` or
  `self`. (`receiver-naming`, ST1016)

## Doc comments (revive `exported`)

Every exported name has a doc comment, a full sentence that starts with the
name: `// Open creates a connection.`

## Errors (revive `error-strings`, `error-naming`; errcheck)

- Error strings aren't capitalized (unless they start with a proper noun or
  acronym) and don't end with punctuation, because they get wrapped:
  `errors.New("could not open")`. (`error-strings`, ST1005)
- Error variables are `ErrXxx` or `errXxx`. (`error-naming`, ST1012)
- Every returned error is handled, `Close` and `Flush` included. (errcheck —
  the config applies no exclusion presets, so these are reported.)

## Context (revive `context-as-argument`, containedctx)

A function that takes a `context.Context` takes it as its first parameter,
`ctx`. Don't store one in a struct.

## Type assertions (forcetypeassert)

Type assertions use the comma-ok form, `t, ok := i.(string)`, and handle
`!ok`. The one-result form panics on the wrong type.

## Marshaled structs (musttag)

Every field marshaled to JSON, YAML or another tag-named format has an
explicit tag: ``Price int `json:"price"` ``. The serialized form is a
contract with other systems; the tag keeps a Go rename from breaking it.
