# Terraform rules a linter enforces

The rules below are each enforced by `terraform fmt` or by a TFLint rule from
the terraform ruleset's `all` preset, so they are not in
[SKILL.md](SKILL.md). Read this file when the configuration has no
`.tflint.hcl`, or when its config uses a smaller preset.
`/anorak:claude-code-setup` offers the config
(`templates/lint/tflint.hcl` in that skill).

## Formatting (`terraform fmt`)

Two spaces per nesting level. Align the `=` of consecutive single-line
arguments.

## Comments (`terraform_comment_syntax`)

Comments use `#`, never `//` or `/* */`.

## Naming (`terraform_naming_convention`)

Resource, data source, variable, output and local names are `snake_case`.

## Variables and outputs (`terraform_typed_variables`, `terraform_documented_variables`, `terraform_documented_outputs`)

- Every variable has a `type` and a `description`.
- Every output has a `description`.

## Versions (`terraform_required_version`, `terraform_required_providers`, `terraform_module_pinned_source`, `terraform_module_version`)

- A root configuration sets `required_version`.
- Providers carry a version constraint in `required_providers`.
- A module call pins its source: a `version` for a registry module, a
  `?ref=<tag>` for a git source.

## Module layout (`terraform_standard_module_structure`)

A module has `main.tf`, `variables.tf` and `outputs.tf`, and every
`variable` and `output` is declared in the last two.
