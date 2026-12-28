---
name: typescript-code-style
description: >
  TypeScript and JavaScript coding conventions that follow established
  industry standards: the Google TypeScript Style Guide, Google's tsetse and
  tsec conformance checks, typescript-eslint's strict rule sets, and the
  TypeScript team's recommended compiler options. Covers imports and exports,
  language features, classes, functions, async code, errors, DOM security,
  naming, the type system, and JSDoc.
  TRIGGER when: writing, editing, formatting, or reviewing TypeScript or
  JavaScript code (.ts, .tsx, .mts, .cts, .js, .jsx, .mjs, .cjs), or asked to
  "fix style" / "check code quality" in a TS/JS project.
  DO NOT TRIGGER when: working in another language, or only reading code
  without making changes.
metadata:
  version: "2.1.0"
---

# TypeScript Code Style

Sources. The first is the base and wins any disagreement:

1. [Google TypeScript Style Guide](https://google.github.io/styleguide/tsguide.html).
2. Google's TypeScript conformance checks, which the guide requires:
   [tsetse](https://github.com/bazelbuild/rules_typescript/tree/master/internal/tsetse/rules)
   (correctness) and [tsec](https://github.com/google/tsec) (XSS, Trusted
   Types).
3. [typescript-eslint](https://typescript-eslint.io/users/configs)
   `strict-type-checked` and `stylistic-type-checked`.
4. The TypeScript team's recommended compiler options
   ([`tsc --init`, TS 5.9](https://devblogs.microsoft.com/typescript/announcing-typescript-5-9/)).
5. pstack's
   [TypeScript best practices](https://github.com/cursor/plugins/blob/main/pstack/skills/typescript-best-practices/SKILL.md),
   for the type-modeling rules the others don't cover.

It applies to `.js` / `.jsx` too, except the rules marked *(TS)* and the Type
system section.

## Tooling

- Code type-checks with zero errors and passes the repo's linter. Never
  loosen `tsconfig.json` or the lint config, and never add a suppression, to
  get a change through.
- The rules an ESLint rule enforces are in [linted.md](linted.md), by rule
  name. Read it when the project has no `eslint.config.*` / `.eslintrc.*`, or
  lints with something else; `/liv:claude-code-setup` offers a config.
- Write code that passes `strict`, even where the repo hasn't enabled it: no
  implicit `any`, and `null` / `undefined` handled.
- The formatter owns quotes, semicolons, indentation, wrapping and trailing
  commas. Run the repo's formatter on the files you touch, and don't
  hand-format against it. With no formatter, write what
  [gts](https://github.com/google/gts) (Google's config) produces: 2-space
  indent, 80 columns, single quotes, `{a, b}` without inner spaces, trailing
  commas everywhere, `x => x` without parentheses.
- Setting up a project: start from the TypeScript team's recommended options
  (`strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`,
  `verbatimModuleSyntax`, `isolatedModules`, `noUncheckedSideEffectImports`,
  `moduleDetection: "force"`, `skipLibCheck`). Lint with gts, or with
  typescript-eslint `strict-type-checked` plus `stylistic-type-checked`.

### Compiler options that change the rules

| Option | Rule |
|--------|------|
| `erasableSyntaxOnly`, or `.ts` run with no compile step (Node's built-in type stripping, ts-blank-space) | No `enum`, parameter properties, `namespace` with runtime code, or `import x =` / `export =`. Use a string-literal union or an `as const` object instead of an enum, and assign fields in the constructor body |
| `verbatimModuleSyntax` | `import type` / `{type Foo}` is required for type-only imports |
| `isolatedModules` | `export type` is required to re-export a type |
| `noUncheckedIndexedAccess` | `xs[i]` and `record[key]` are `T \| undefined`. Check them; don't `!` them |
| `noUnusedParameters` | Drop unused trailing parameters. One that must stay for its position takes a `_` prefix, the only form the compiler exempts |
| `module: "nodenext"` | Relative imports name the output file: `./foo.js` |

### Consistency

From the guide's policy section:

- A question this skill doesn't settle: do what the file already does, then
  what the directory does.
- New files follow this skill even when older files don't.
- Bring a file into style when you change it substantially. Otherwise leave
  unrelated code alone, and keep style-only changes out of feature commits.
- Generated code is exempt, but generated names that hand-written code uses
  follow the naming rules.

## Source files

- File names are `snake_case.ts`. Where a directory already names the same
  kind of file another way (`PascalCase.tsx` components), match it. Names a
  framework requires (Next.js `page.tsx`, `layout.tsx`, `route.ts`) are
  exempt.
- UTF-8. The only whitespace character is the ASCII space; escape any other
  in strings. Use `\n`, `\t`, `\'`, `\\` over numeric escapes (`\x0a`);
  never octal escapes.
- Write printable non-ASCII characters as themselves (`'μs'`). Escape
  non-printable ones and say what they are:
  `'﻿' + content;  // byte order mark`.
- File order, one blank line between the parts present: license JSDoc,
  `@fileoverview` JSDoc, imports, code.

## Imports and exports

| Form | Example | Use for |
|------|---------|---------|
| Named | `import {Foo, bar} from './foo';` | Symbols used often, or with clear names |
| Namespace | `import * as tableview from './tableview';` | Many symbols from a large API, or generic names (`tableview.Model`) |
| Default | `import Button from 'button';` | Only when the external module requires it |
| Side effect | `import './polyfills';` | Only for a library's load-time side effects |

- Relative paths (`./foo`) within the same project. Keep `../../..` chains
  short.
- Rename an import (`import {from as observableFrom} from 'rxjs';`) only for
  a collision, a generated name or an unclear name. For collisions a
  namespace import is often better.
- *(TS)* Re-export types with `export type {Foo} from './foo';`.
- ES modules only. No `namespace Foo {}`, `/// <reference>` or
  `import x = require()` *(TS)*, and no `require()` outside `.cjs` files.
- Named exports only, no `export default`. A default export has no canonical
  name: `import Foo from './bar'` and `import Bar from './bar'` both compile,
  and a misspelled name silently gets the default instead of failing. The
  exception is a file whose default export a framework or tool loads
  (Next.js pages and layouts, `React.lazy` targets, Storybook stories,
  `vite.config.ts` and other tool configs).
- Export only what other modules use.
- No `export let`. Expose mutable state through a getter
  (`export function getFoo() { return foo; }`). For a conditional export,
  compute first, then `export const SomeApi = pickApi();`.
- No classes of statics used as namespaces. Export the functions and
  constants; the file is the namespace.

## Language features

### Arrays

- No `Array()` / `new Array()`. Use literals, or
  `Array.from<number>({length: 5}).fill(0)` for a sized array.
- No non-index properties on arrays. Use a `Map` or an object.
- A spread guarded by `&&` spreads `false` when the guard fails:

  ```ts
  const bar = [5, ...(shouldUseFoo && foo)];  // bad: throws when shouldUseFoo is false
  const bar = [5, ...(shouldUseFoo ? foo : [])];
  ```

- Skip unused elements with commas (`const [a, , c] = xs;`). No space after
  `...`.
- An optional destructured parameter defaults to `[]` or `{}`, with element
  defaults on the left: `function f([a = 4, b = 2] = [])`, not
  `function f([a, b] = [4, 2])`.
- To pass or return several values, an object (named, typed fields) beats an
  array.
- Use the result of non-mutating methods. `xs.map()`, `xs.filter()`,
  `xs.slice()`, `xs.concat()`, `s.trim()`, `s.toLowerCase()` and
  `s.replace()` on a line of their own do nothing. To loop for side effects,
  use `for...of`, not `map`.
- `xs.find(f)` over `xs.filter(f)[0]`.

### Objects

- Don't mix quoted (or computed) keys with unquoted keys in one object. A
  computed key counts as quoted unless it's a symbol (`[Symbol.iterator]`).
- A dict-style object (one typed with an index signature) is read with
  brackets, `counts['apples']`. Dotted access is for declared properties.
- Destructured parameters: one level of unquoted shorthand, defaults on the
  left, and `= {}` when the whole object is optional:

  ```ts
  function render({num, str = 'default'}: Options = {}) {}
  ```

  Not nested (`{x: {num}}`), and not `{num, str}: Options = {num: 42, str: 'x'}`.
- `new Set([name])`, never `new Set(name)` for a string: a string is
  iterable, so that's a set of its characters.

### Classes

Writing or reviewing a class: read [classes.md](classes.md) first. It covers
declarations, constructors, fields, visibility, accessors, statics,
prototypes and decorators.

### Functions

- Named functions are declarations: `function foo() {}`, not
  `const foo = () => {}`. Use an arrow when the variable needs a type
  annotation: `const search: SearchFn = (source, sub) => {...};`. Nested
  functions may be either; inside methods prefer arrows, which keep `this`.
- Pass an arrow that forwards arguments explicitly, not a bare named
  function, unless the function was written as that callback:
  `['11', '5', '10'].map(parseInt)` is `[11, NaN, 2]`.
- No arrow-function properties on classes. Call methods through an arrow:
  `setTimeout(() => { this.tick(); }, 5000)`, never
  `setTimeout(this.tick, 5000)`, which loses `this`. Exception: an event
  handler you must later remove is an arrow property, which gives a stable
  reference. Never `.bind(this)` inside `addEventListener`; the bound copy
  can't be removed.
- `this` only in constructors, methods, functions with an explicit `this:`
  parameter type, and arrows inside those. Never the global object or an event
  target. Arrows instead of `.bind(this)` or `const self = this`.
- Default parameter values are simple and side-effect free (`index = 0`,
  `paths: string[] = []`). More than a few optional parameters → one options
  object, destructured.
- Rest parameters, not `arguments`; spread, not `.apply()`. Never name
  anything `arguments`.
- No blank line at the start or end of a function body. `function* gen()` and
  `yield* iter`.

### Async code

- A `.catch(e => ...)` parameter is `unknown`, exactly like
  `catch (e: unknown)`.

### Strings and numbers

- Single quotes, unless the formatter config says otherwise. A string that
  contains `'` can be a template literal.
- No `\` line continuations inside strings; concatenate with `+`. Template
  literals over complex concatenation.
- Number prefixes are lowercase `0x`, `0o`, `0b`. No other leading zeros.
- Coerce with `String(x)`, `Boolean(x)`, `!!x` or a template literal, not
  `'' + x`.
- Parse numbers with `Number()` and check the result:

  ```ts
  const n = Number(input);
  if (!Number.isFinite(n)) throw new Error(`not a number: ${input}`);
  ```

  Not unary `+input`, and not `parseInt` / `parseFloat`, which accept
  `'12 dwarves'` as `12`. `parseInt(s, 16)` only for non-decimal radixes,
  after checking the digits. For integers, `Math.trunc(Number(s))` after the
  check. Note that `Number('')` and `Number(' ')` are `0`.
- Never coerce an enum to a boolean (the first member is `0`, falsy).
  Compare: `level !== SupportLevel.NONE`.

### Control flow

- Arrays: `for (const x of xs)`, or `for (const [i, x] of xs.entries())` when
  the index matters. `forEach` and indexed `for` are allowed.
- Over a union, a `switch`'s `default` proves every case is handled (see
  Unions below).
- Add grouping parentheses whenever precedence isn't obvious. None around
  the whole operand of `return`, `throw`, `typeof`, `delete`, `void`,
  `case`, `in`, `of` or `yield`.

### Errors

- Subclass `Error` when callers need more than a message. Throw rather than
  return error objects or fill in error containers.
- `catch (e: unknown)` and assume an `Error`: narrow with `instanceof Error`
  and rethrow anything else. Handle non-`Error` values only from an API known
  to throw them, with a comment naming it.
- Keep `try` blocks to the calls that throw and move the rest after. Wrapping
  a whole loop is fine.
- In tests, never `try { f(); fail(); } catch {}`, because the `catch`
  swallows `fail` too. Use the framework's throws assertion.

### Logging

- Shipped code logs through the project's logger, with structured fields and
  enough context (an id) to debug from. No leftover `console.log`. A CLI that
  writes its output to stdout is exempt.

### Type and non-null assertions *(TS)*

- `x as Foo` and `y!` only silence the compiler; nothing checks them at
  runtime. Prefer a real check (`if (x instanceof Foo)`, `if (y)`). When an
  assertion is safe for a reason that isn't obvious, give it in a comment.
- A double cast goes through `unknown`, not `any`: `x as unknown as Foo`.
- To check a value against a type and keep its own narrower type, use
  `satisfies`, not `as`. After
  `const ROUTES = {home: '/', cart: '/cart'} satisfies Record<string, string>;`,
  `ROUTES.crat` is still a compile error; with `: Record<string, string>` it
  isn't.

### Never

- Rely on automatic semicolon insertion. End statements with `;` unless the
  formatter config strips them.
- `const enum` *(TS)*. Use `enum`, or a union under `erasableSyntaxOnly`.
- `with`.
- Language features outside the current ECMAScript spec (proposals,
  transpiler-only extensions). Runtime-specific APIs (Node, Chrome) only in
  code that targets that runtime.
- Add a global unless a third-party API requires it.

## DOM and security

Never pass a string built from data to an API that parses it as HTML or
runs it as code (`innerHTML`, `outerHTML`, `insertAdjacentHTML`,
`document.write`, `eval`, `new Function`, `setTimeout('code')`, React
`dangerouslySetInnerHTML`, Vue `v-html`), and check the scheme of any URL
built from data. Before writing code that renders HTML, sets URLs or loads
scripts, read [dom-security.md](dom-security.md) for the full list of
sinks and the safe alternatives.

## Naming

| Style | For |
|-------|-----|
| `UpperCamelCase` | class, interface, type, enum, decorator, type parameter, TSX component function |
| `lowerCamelCase` | variable, parameter, function, method, property, namespace import (`import * as fooBar from './foo_bar';`) |
| `CONSTANT_CASE` | module-level constants, `static readonly` class constants, enum members |

- ASCII letters and digits only. `_` only inside `CONSTANT_CASE` and
  structured test names (`testX_whenY_doesZ`). `$` only where a library
  requires it (jQuery's `$`), or as an Observable suffix (`user$`) if the
  project already does that.
- `CONSTANT_CASE` only for values created once per program (module level,
  static fields, enum members) and never meant to change. A `const` inside a
  function is `lowerCamelCase`.
- No `_` prefix or suffix, not even on private members or unused parameters
  (see `noUnusedParameters` above). Skip unused destructured elements with
  commas.
- Don't repeat the type in the name: no `IUser` / `UserInterface`, no `opt_`
  prefix, no Hungarian (`kSecondsPerDay`). Name an interface after why it
  exists (`TodoItemStorage` for the stored form of `TodoItem`).
- Acronyms are words: `loadHttpUrl`, `customerId`, not `loadHTTPURL`,
  `customerID`, unless a platform name says otherwise (`XMLHttpRequest`).
- Descriptive names. No ambiguous abbreviations (`nErr`, `pcReader`), no
  dropped letters (`cstmrId`). Single letters only for variables whose scope
  is 10 lines or fewer and that aren't part of an exported API.
- A local alias keeps the source's name and casing:
  `const {BrewStateEnum} = SomeType;`.
- Type parameters: `T` or `UpperCamelCase`.

## Type system *(TS)*

### Inference and annotations

- Leave out annotations the initializer makes obvious: `const x = 15;`,
  `const ids = new Set<string>();` (type argument on the constructor, not
  `const ids: Set<string> = new Set();`).
- Annotate when inference would give `unknown` or `never` (an empty `[]`,
  `{}` or `new Map()` with no type argument), or when a complex expression's
  type isn't readable: `const value: string[] = await rpc.fetch().transform();`.
- Return type annotations are optional unless the repo requires them. Add
  one when the return type is complex.

### null and undefined

- Either is fine; match the API at hand (`Map.get` gives `undefined`, the
  DOM gives `null`).
- Type aliases never include `|null` or `|undefined`. Add it where the type
  is used, `getLatte(): Coffee|undefined`, and handle absence close to where
  it arises.
- Optional `?` over `|undefined` for fields and parameters (`milk?: Milk`,
  `pour(volume?: number)`). On classes, prefer initializing the field
  (`name = ''`).

### Object types

- Annotate a value that implements an interface where it's declared,
  `const dog: Animal = {...}`, so a mismatch is reported there and not at a
  distant call site.
- Interfaces, not classes, for structural types.
- A tuple (`[string, string]`) beats a `Pair` interface, but named fields
  (`{host: string, port: number}`) are usually clearer.

### Unions

- Model values whose fields depend on their state as a discriminated union,
  not as optional fields plus flags:

  ```ts
  type Load =
    | {status: 'loading'}
    | {status: 'ready'; report: Report}
    | {status: 'failed'; error: Error};
  ```

- Switch on the tag. The `default` that every `switch` needs assigns to
  `never`, so adding a variant breaks the build until it's handled:

  ```ts
  switch (load.status) {
    case 'loading':
      return renderSpinner();
    case 'ready':
      return renderReport(load.report);
    case 'failed':
      return renderError(load.error);
    default: {
      const unhandled: never = load;
      throw new Error(`unhandled status: ${JSON.stringify(unhandled)}`);
    }
  }
  ```

- When a fixed set of values is needed both at runtime and as a type, derive
  the type from one `as const` array so the two can't drift apart:
  `const SIZES = ['s', 'm', 'l'] as const; type Size = (typeof SIZES)[number];`.

### Narrowing

- Narrow with the strongest tool that works, in this order: a `switch` on a
  discriminant, `in`, `typeof` / `instanceof`, a user-defined type guard, and
  `as` last.
- A type guard (`function isUser(v: unknown): v is User`, named `isX` or
  `hasX`) checks everything its return type claims. A guard that lies is
  worse than `as`, because its name says the value is safe.

### Arrays and dictionaries

- Prefer `Map` and `Set` to index signatures. When you do use an index
  signature, name the key: `{[userName: string]: number}`. Use
  `Record<K, V>` when the keys are known in advance.

### Data from outside the program

- Everything from outside (`fetch` responses, `JSON.parse`, storage,
  `postMessage`, URL parameters, form input) is `unknown` until a type guard
  or schema validator narrows it. Validate once, at the boundary, and pass
  typed values inward.
- Where the repo has a runtime schema library (zod, valibot), validate with
  it and infer the type from the schema, `type User = z.infer<typeof User>;`,
  rather than hand-writing a guard property by property.
- Brand a primitive that must never mix with another (IDs, units) so the
  compiler tells them apart:

  ```ts
  declare const userIdBrand: unique symbol;
  type UserId = string & {readonly [userIdBrand]: true};
  ```

  A brand comes only from a guard or parser that checks the value, never
  from `as`.
- Never let `JSON.parse`'s `any` spread. For data the program wrote itself,
  assert the type on the spot (`JSON.parse(text) as Settings`); for anything
  else, validate.

### Keep types simple

- Use the simplest construct that works. Some repetition beats a clever
  mapped or conditional type: `interface User extends FoodPreferences` over
  `Pick<User, 'a'|'b'>`, which IDE rename and find-references can't follow.
- Make an illegal value impossible to build where the shape allows it:
  `[T, ...T[]]` for a non-empty list, `start` plus `duration` rather than a
  `start` and `end` that can disagree. Do it only where the looser type forces
  a `!`, a cast or a "can't happen" throw; otherwise keep `T[]`.
- Instead of `any`: a precise type, an interface, a generic, or `unknown`
  narrowed with a type guard. When `any` is legitimate (a partial test mock),
  suppress the lint warning on that line with a comment saying why.
- A type parameter that appears only in the return type
  (`function get<T>(): T`) is a hidden cast. When calling an existing
  return-only generic, pass the type argument explicitly.
- In tests, prefer a cast with a comment over `@ts-expect-error`. A lint
  suppression names the rule and says why:
  `// eslint-disable-next-line @typescript-eslint/no-explicit-any -- partial mock`.

## Comments and JSDoc

- `/** JSDoc */` for documentation a caller reads; `//` for implementation
  notes. Multi-line implementation comments are several `//` lines, not
  `/* */`.
- Document every exported symbol, plus any member whose purpose its name
  doesn't make obvious, without restating the name and type.
- An unclear literal argument gets a name comment before it:
  `render(node, /* shouldAnimate= */ true)`.
- Writing or reviewing JSDoc: read [jsdoc.md](jsdoc.md) for its form, tags
  and wording.
