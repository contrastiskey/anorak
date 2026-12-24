# TypeScript rules a linter enforces

The rules below are each enforced by an ESLint rule in the config
`/anorak:claude-code-setup` offers (`templates/lint/eslint.config.mjs` in that
skill: `eslint:recommended` plus typescript-eslint's `strict-type-checked`
and `stylistic-type-checked`, and the rules those leave off), so they are not
in [SKILL.md](SKILL.md). Read this file when the project has no ESLint config
(`eslint.config.*`, `.eslintrc.*`) or lints with something else.

Rules without a plugin prefix are core ESLint rules; the rest are
`@typescript-eslint/*` and need type-aware linting.

## Variables (`no-var`, `prefer-const`, `one-var`, `no-use-before-define`)

- `const` by default, `let` only when reassigned, never `var`.
- One variable per declaration: no `let a = 1, b = 2;`.
- Never use a variable before its declaration.

## Objects and arrays (`no-object-constructor`, `guard-for-in`, `no-for-in-array`, `no-dynamic-delete`, `no-misused-spread`, `prefer-includes`, `prefer-string-starts-ends-with`)

- No `Object()` constructor. Use literals.
- Iterate with `for (const [key, value] of Object.entries(obj))`, or
  `Object.keys` / `Object.values`. `for...in` only on dict-style objects,
  filtered with `hasOwnProperty`, and never on arrays (it yields the indices,
  as strings).
- No `delete obj[key]` with a computed key. Use a `Map` for keys that come
  and go.
- Spread only iterables into arrays and only plain objects into objects.
  Never spread `null`, `undefined`, primitives, arrays into objects, or class
  instances (only own enumerable properties copy).
- `xs.includes(x)` over `xs.indexOf(x) !== -1`, and `s.startsWith()` /
  `s.endsWith()` over index math or a regex.

## Functions (`func-style`, `no-confusing-void-expression`)

- No function expressions (`function () {}` as a value). Use arrows, except
  for generators and code that must rebind `this`.
- A concise arrow body only when its value is used:

  ```ts
  promise.then(v => console.log(v));  // bad: leaks console.log's return value
  promise.then(v => {
    console.log(v);
  });
  ```

## Async code (`no-floating-promises`, `no-misused-promises`, `await-thenable`, `require-await`, `return-await`)

- Every promise is awaited, returned, or given a rejection handler. A
  deliberate fire-and-forget handles its own failure and says so with `void`:
  `void save().catch(reportError);`.
- A promise is always truthy, so never use one as a condition, in `&&` /
  `||`, or in `expect(...).toBeTruthy()`. Await it first:
  `if (await isReady())`.
- Don't pass an async function where the caller ignores the promise it
  returns. `xs.forEach(async x => {...})` doesn't wait, and a rejection in an
  async event listener goes unhandled. Use `for (const x of xs) await f(x);`
  in sequence, or `await Promise.all(xs.map(f));` concurrently.
- `await` only promises. Mark a function `async` only if it awaits.
- Inside `try`, write `return await promise;`, so `catch` and `finally` see
  the rejection.

## Strings and numbers (`no-base-to-string`, `restrict-template-expressions`, `no-new-wrappers`, `use-isnan`, `no-extra-boolean-cast`, `prefer-nullish-coalescing`, `prefer-optional-chain`)

- Never turn an object without a meaningful `toString()` into a string (in a
  template, with `+` or `String()`); it prints `[object Object]`.
- Never `new String()`, `new Boolean()` or `new Number()`.
- `Number.isNaN(x)`, never `x === NaN`, which is always false.
- No `!!` in `if` / `while` / `for` conditions; they already coerce.
- `??` for defaults, not `||`, when `0`, `''` or `false` are valid values:
  `const pageSize = options.pageSize ?? 20;`. `a?.b` over `a && a.b`.

## Control flow (`curly`, `no-cond-assign`, `default-case`, `no-fallthrough`, `switch-exhaustiveness-check`, `eqeqeq`, `no-unnecessary-condition`)

- Braces around every `if` / `else` / `for` / `while` / `do` body, with the
  first statement on its own line. Only exception: an `if` that fits on one
  line (`if (x) x.doFoo();`).
- No assignment inside a condition. If it's truly clearer, double the
  parentheses: `while ((x = next()))`.
- Every `switch` has a `default` group, last, even if empty. A non-empty
  `case` ends in `break`, `return` or `throw`, never falls through. A switch
  over a union handles every member.
- `===` / `!==` only. Exception: `x == null` matches both `null` and
  `undefined`.
- No condition the types make pointless: `if (user)` on a non-nullable
  `User`, or `?.` on a value that can't be nullish.

## Errors (`only-throw-error`, `no-empty`)

- Throw only `Error` or a subclass, always with `new` and a message:
  `throw new Error('...')`. Reject promises the same way:
  `Promise.reject(new Error('...'))`. A thrown string has no stack trace.
- An empty `catch` has a comment saying why doing nothing is right.

## Assertions (`consistent-type-assertions`, `no-non-null-asserted-optional-chain`, `no-unnecessary-type-assertion`)

- `as` syntax, never `<Foo>x`. Never `!` after `?.` or `??`, and never an
  assertion that doesn't change the type.
- Type an object literal with an annotation, not an assertion:
  `const foo: Foo = {...}` reports misspelled or removed fields,
  `{...} as Foo` doesn't. For a returned literal, annotate the return type.

## Never (`no-debugger`, `no-extend-native`, `no-deprecated`)

- `debugger` in committed code.
- Modify builtin objects or their prototypes.
- Call APIs marked `@deprecated` in new code.

## Type system (`no-explicit-any`, `no-unsafe-*`, `no-empty-object-type`, `no-wrapper-object-types`, `no-unsafe-function-type`, `no-unnecessary-type-parameters`, `ban-ts-comment`, `consistent-type-definitions`, `array-type`, `consistent-type-imports`)

- No `any`, and nothing typed by it flows on (`no-unsafe-assignment`,
  `no-unsafe-return`, `no-unsafe-call`, `no-unsafe-member-access`).
- No `{}` type: `unknown` for opaque values, `Record<string, T>` for
  dictionaries, `object` for any non-primitive.
- Never `String`, `Number`, `Boolean`, `Object` or `Function` as types. Use
  `string`, `number`, `boolean`, `object`, or a function signature
  (`(id: string) => void`).
- A type parameter relates at least two things: two parameters, or a
  parameter and the return type. One that appears once is the concrete type
  or `unknown`.
- No `@ts-ignore`, `@ts-expect-error` or `@ts-nocheck`; fix the type error.
- `interface` for object shapes, not `type Foo = {...}`. `type` is for
  unions, tuples, functions and other non-object types.
- `T[]` / `readonly T[]` when `T` is simple (letters, digits, dots:
  `string[]`, `ns.Item[]`, `string[][]`). Otherwise `Array<T>` /
  `ReadonlyArray<T>`: `Array<string|number>`, `Array<{n: number}>`,
  `ReadonlyArray<string[]>`.
- `import type {Foo}` or `import {type Foo, Bar}` for symbols used only as
  types.
