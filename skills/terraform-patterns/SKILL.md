---
name: terraform-patterns
description: >
  Terraform conventions from HashiCorp's official recommended practices, the
  Terraform style guide and the module development docs. Covers formatting,
  file layout, naming, block and argument order, variables, outputs, locals,
  providers, count and for_each, version pinning, modules (structure,
  composition, providers, refactoring with moved blocks), repo and
  environment structure, workspaces, state, secrets, testing, and HCP
  Terraform / Terraform Enterprise workspaces, teams and policy.
  TRIGGER when: writing, editing, or reviewing Terraform code (.tf, .tfvars,
  .tftest.hcl files), or designing Terraform modules, environments,
  workspaces, state or CI for Terraform.
  DO NOT TRIGGER when: the project has no Terraform, the HCL is another
  tool's (Packer, Nomad, Vault), or only reading Terraform without changing
  or reviewing it.
metadata:
  version: "1.0.0"
---

# Terraform Patterns

Sources. Earlier ones win a disagreement:

1. HashiCorp's [Learn Terraform recommended practices](https://developer.hashicorp.com/terraform/cloud-docs/recommended-practices)
   (Parts 1 to 3.4): workspaces, environments, teams, VCS workflow, secrets.
2. The [Terraform style guide](https://developer.hashicorp.com/terraform/language/style),
   which the recommended practices name for code style.
3. [Module development](https://developer.hashicorp.com/terraform/language/modules/develop):
   structure, providers, composition, publishing, refactoring.

Project-specific commands (backend, CI, workspaces) live in the repo's
CLAUDE.md.

## Be consistent

- New configurations get every rule here.
- In an existing configuration, match how it settles a matter of taste
  (file split, workspace name order, pinning style), or convert it in its
  own change. Never mix two styles in one configuration.
- Consistency never excuses breaking an objective rule: secrets out of code
  and VCS, state out of VCS, versions pinned.

## Tooling

- Run `terraform fmt` (`-recursive` for subdirectories) and
  `terraform validate` before every commit. Both are safe to run often: in
  a pre-commit hook, on editor save, and in CI.
- `validate` checks types and references, not provider-specific values or
  state. Use a linter such as TFLint for the rest; Terraform has none
  built in.
- Check `required_version` before using a feature this skill names:

  | Feature | Terraform |
  |---------|-----------|
  | Variable `validation` | 0.13 |
  | `moved` blocks | 1.1 |
  | `precondition` / `postcondition` | 1.2 |
  | `check` and `import` blocks | 1.5 |
  | `terraform test` | 1.6 (mocks 1.7) |
  | `removed` blocks | 1.7 |
  | `ephemeral` variables and outputs | 1.10 |
  | Write-only arguments | 1.11 |

  `type` on an `output` is in the current docs but needs a recent release.
  When `validate` rejects it, leave it out.

## Formatting

`terraform fmt` settles most of this; write it that way to begin with.

- Two spaces per nesting level. Align the `=` of consecutive single-line
  arguments.
- Inside a block: meta-arguments first, then arguments, then nested blocks,
  then the `lifecycle` block, each group set off by one blank line. Blank
  lines also separate logical groups of arguments.
- One blank line between top-level blocks and between nested blocks, except
  related blocks of the same type (several `provisioner` blocks). Don't
  interleave block types unless they form a family (`root_block_device`,
  `ebs_block_device`).
- Comments use `#`, never `//` or `/* */`. Write code that needs no
  comment; add one only where the logic is complex.

## Files

| File | Holds |
|------|-------|
| `terraform.tf` | One `terraform` block: `required_version` and `required_providers` |
| `providers.tf` | Every `provider` block |
| `backend.tf` | The backend, in its own `terraform` block |
| `main.tf` | Resources and data sources |
| `variables.tf` | Every `variable`, alphabetical |
| `outputs.tf` | Every `output`, alphabetical |
| `locals.tf` | Locals used from more than one file |

- When `main.tf` grows, split it by concern (`network.tf`, `storage.tf`,
  `compute.tf`) so a maintainer can tell where any resource lives.
- `override.tf` and `*_override.tf` load last. Use them rarely, and comment
  the original definition they override.

## Naming and order

- Resource, data source, variable, output and local names are descriptive
  nouns in `snake_case`. Don't repeat the resource type, and quote both
  labels:

  ```hcl
  resource "aws_instance" "web_api" {} # not: resource aws_instance webAPI-aws-instance
  ```
- Order blocks so the code reads top-down: a data source sits before the
  resource that uses it, and a dependent resource after what it references.
  Terraform ignores the order, so it exists for the reader.
- Arguments inside a resource, in order: `count` or `for_each`; plain
  arguments; nested blocks; `lifecycle`; `depends_on`.

  ```hcl
  resource "aws_instance" "web" {
    count = 2

    ami           = data.aws_ami.web.id
    instance_type = "t3.micro"

    network_interface {
      # ...
    }

    lifecycle {
      create_before_destroy = true
    }
  }
  ```

## Variables, outputs and locals

- Add a variable only for a value that changes between deployments. Too many
  variables, and too many locals, make code hard to follow.
- Every variable has a `type` and a `description`, in that order, then
  `default` (give an optional variable a reasonable one), `sensitive`, and
  `validation` blocks.
- Add `validation` only for uniquely restrictive requirements, with an
  `error_message` that states the rule:

  ```hcl
  variable "web_instance_count" {
    type        = number
    description = "Number of web instances. The application needs at least two."
    default     = 2

    validation {
      condition     = var.web_instance_count > 1
      error_message = "The application needs at least two web instances."
    }
  }
  ```
- Every output has a `description` (a `type` first where supported), then
  `value`, then `sensitive`. In a reusable module, descriptions are one or
  two sentences on purpose.
- Mark passwords, keys and tokens `sensitive = true`. That only hides them
  from plan and apply output; they're still plaintext in state.
- A local used from several files goes in `locals.tf`; one used in a single
  file goes at the top of that file.

## Providers

- Put every `provider` block in `providers.tf`. Always include a default
  configuration (no `alias`) and put it first. In an aliased block, `alias`
  is the first argument:

  ```hcl
  provider "aws" {
    region = "us-east-1"
  }

  provider "aws" {
    alias  = "west"
    region = "us-west-2"
  }
  ```
- Select an alias per resource with `provider = aws.west`, and per module
  with `providers = { aws = aws.west }`.

## count and for_each

- Use them sparingly. Use `count` for near-identical resources, and
  `for_each` (over a map or a `toset(...)`) when instances need values you
  can't derive from an index.
- Conditional creation: `count = var.enable_metrics ? 1 : 0`.
- Comment a meta-argument whose effect isn't obvious.
- Adding `count` or `for_each` to an existing resource or module changes
  its address. Write the `moved` block (see Refactoring).

## Versions

- Pin Terraform, providers and modules.
- Root configurations: set a minimum `required_version` that covers every
  feature used, pin providers in `required_providers`, and commit
  `.terraform.lock.hcl`.

  ```hcl
  terraform {
    required_version = ">= 1.7"

    required_providers {
      aws = {
        source  = "hashicorp/aws"
        version = "5.34.0"
      }
    }
  }
  ```
- Shared modules constrain providers with a minimum only
  (`version = ">= 5.0"`), so callers can resolve one version across modules.
- Pin registry modules to a major and minor version (`version = "~> 1.2.0"`)
  or an exact one. Use a looser constraint (`"~> 1.2"`) only when you're sure
  the module breaks only on major releases. `version` is ignored for local
  paths; pin a git source with `?ref=<tag>`.

## Modules

- Write a module only when it raises the level of abstraction: a concept in
  your architecture (a Consul cluster, a network) built from several
  resources. Never a thin wrapper around one resource; if you can't name it
  differently from its main resource type, use the resource directly. Use
  modules in moderation.
- Group resources that are provisioned together (a VPC with its subnets,
  gateways and security groups).
- Layout of a reusable module (Terraform files in the repo root):

  ```
  .
  ├── README.md       # what it does; inputs and outputs are generated
  ├── LICENSE         # even when not open source
  ├── main.tf         # entry point; every nested module call lives here
  ├── variables.tf
  ├── outputs.tf
  ├── modules/
  │   └── nested_a/   # has a README.md = public, none = internal
  └── examples/
      └── example_a/  # sources use the address a caller would, not ../
  ```

  Keep `main.tf`, `variables.tf` and `outputs.tf` even when empty. Link to
  files in the repo with commit-specific absolute URLs.
- A module meant to be called by other modules has no `provider` blocks. It
  declares `required_providers` (minimum versions), plus
  `configuration_aliases = [aws.src, aws.dst]` for any aliases it needs.
  Default provider configurations are inherited; aliased ones never are, so
  pass them with `providers = {}`. A module with its own `provider` blocks
  can't use `count`, `for_each` or `depends_on`, and one `count` or
  `for_each` call can't give its instances different providers.
- Keep the tree flat: one level of child modules, composed in the root
  module by passing outputs as inputs:

  ```hcl
  module "network" {
    source          = "./modules/aws-network"
    base_cidr_block = "10.0.0.0/8"
  }

  module "consul_cluster" {
    source     = "./modules/aws-consul-cluster"
    vpc_id     = module.network.vpc_id
    subnet_ids = module.network.subnet_ids
  }
  ```
- Dependency inversion: a module receives what it depends on (IDs, or an
  `object({...})` variable) instead of creating or looking it up. Never
  write a module that detects whether something exists and creates it if
  not; the caller passes either a managed resource or a data source.
- State a module's assumptions with `precondition` and `postcondition`
  blocks, such as an output that requires the volume it reads to be
  encrypted.
- Data-only modules (only data sources) only when they raise the level of
  abstraction. Keep their outputs close to the matching managing module's
  outputs so the two can be swapped.
- Publish reusable modules to the public or a private registry: it versions
  them and generates docs. Name the repo `terraform-<PROVIDER>-<NAME>`
  (`terraform-aws-ec2-instance`). Without a registry, keep local child
  modules in `./modules/<module_name>`, and use the standard structure for
  any other source.

## Refactoring

- Renaming or moving a resource or module call destroys and recreates it
  unless a `moved` block records the move:

  ```hcl
  moved {
    from = aws_instance.a
    to   = aws_instance.b
  }
  ```

  Adding `count` or `for_each` is a move too: `aws_instance.a` to
  `aws_instance.a["small"]`, or `module.a` to `module.a[0]`.
- Keep every historical `moved` block: removing one breaks callers that
  haven't applied it. Chain a later rename (`a` to `b`, then `b` to `c`).
  Drop them only in a private module once every user has applied.
- A module may only move its own objects and its child modules' objects.
  `moved` can't turn a resource into a data source.
- To stop managing an object without destroying it, use a `removed` block,
  not a manual `terraform state rm`. Before 1.1, use `terraform state mv`.

## Repos, environments and workspaces

- All Terraform code lives in VCS (GitHub, GitLab or Bitbucket, with code
  review and an API). Write down who may merge and when.
- Keep infrastructure configuration separate from module code, and each
  module in its own repo so it versions independently. A monorepo is valid;
  its CI must plan only changed directories, and it loses per-repo access
  control.
- Split infrastructure into small configurations, each one component owned
  by one team (networking, billing app), so a failure or bad change reaches
  fewer resources. Never manage a whole environment in one configuration or
  workspace, and split as state grows.
- Use GitHub flow: branch from `main`, open a PR, review the plan, merge,
  delete the branch.
- One canonical branch: `main` is the source of truth for every
  environment. Never one branch per environment. Environments run the same
  code and differ only in variable values.
- With HCP Terraform or Terraform Enterprise: one workspace per component
  per environment (configurations × environments = workspaces), each
  connected to the same repo and branch. Skip environments a component
  doesn't need. Name workspaces with component and environment,
  `networking-dev`, `billing-app-prod`. Apply a component's environments in
  order (dev, stage, prod) so each change is verified before production.
- Without them: shared modules plus a directory per environment, each with
  its own `backend.tf`, variables and state:

  ```
  modules/{compute,database,network}/
  dev/      backend.tf  main.tf  variables.tf
  staging/  backend.tf  main.tf  variables.tf
  prod/     backend.tf  main.tf  variables.tf
  ```

## State

- Use a remote backend. Without one, the CLI writes the whole state, secrets
  included, in plaintext to local disk.
- Configurations share data through outputs. Read them with `tfe_outputs`
  (HCP Terraform / Enterprise) or a provider data source looked up by ID or
  tags. `terraform_remote_state` hands the reader the whole state, secrets
  included; use it only when neither fits.
- Commit to VCS:
  - all Terraform code
  - `.terraform.lock.hcl`
  - `.gitignore`
  - a `README.md` describing the code, its inputs and its outputs
- Never commit:
  - `terraform.tfstate` and `terraform.tfstate.*` backups
  - `.terraform.tfstate.lock.info`
  - the `.terraform/` directory
  - plan files saved with `-out`
  - `.tfvars` files that hold sensitive values

## Secrets

- Never hardcode credentials or secrets in `.tf` files or committed
  `.tfvars`.
- Provider credentials: dynamic provider credentials on HCP Terraform /
  Enterprise; provider environment variables with the CLI; otherwise a
  secrets manager or short-lived tokens. In custom CI, inject them from the
  CI tool's secret store as environment variables.
- Read application secrets from Vault (the Vault provider) or another
  secrets manager. The value still lands in state unless it reaches Terraform
  through an `ephemeral` variable (1.10) or a write-only argument (1.11);
  prefer those where the version and provider allow.

## Testing and validation

- Write `terraform test` tests (`.tftest.hcl`) for modules and run them
  like application tests: as a PR check and a CI step.
- Tests check your code's logic. Variable validation, preconditions,
  postconditions and `check` blocks check the deployed infrastructure. Use
  both.

## Workflow and boundaries

- All changes go through the agreed Terraform workflow. Restrict cloud
  console and API access so almost nobody can change infrastructure by hand;
  code review and workspace permissions are the record of who can change
  what.
- Terraform manages infrastructure. Images (Packer), configuration
  management and schedulers handle what runs on it; use provisioners only to
  hand off to configuration management.
- Prefer immutable infrastructure, with a sharp boundary between ephemeral
  layers and the layers that store state.
- Revoke a departing person's access at once, as a change in code.

## HCP Terraform and Terraform Enterprise

- Teams match divisions of responsibility, not the org chart. Grant
  workspace permissions to teams, never to users, and only to teams with a
  role in that component. Prefer SAML SSO team sync where available.
- Typical permissions per component:

  | Team | dev / stage | prod |
  |------|-------------|------|
  | Component engineers | apply runs, read/write variables | queue plans, read variables |
  | Component owners | admin | apply runs, read/write variables |
  | Central IT | admin | admin |

- Organization architects set organization-wide variables and policies and
  define the outputs each workspace exposes.
- Enforce business and compliance rules with policy as code (Sentinel), kept
  in a VCS repo separate from Terraform code. Examples: required tags,
  instance size limits, no `local-exec` provisioners or external data
  sources.
- PRs get speculative plans. Trigger runs from other CI/CD through the API.
  Keep the audit logs, and monitor both the infrastructure and the
  user-facing performance of the applications.

## What to avoid

- Committed state, `.terraform/`, saved plans or secret `.tfvars`;
  hardcoded credentials; `terraform_remote_state` where `tfe_outputs` or a
  data source would do.
- Unpinned providers, modules or Terraform; a shared module pinning exact
  provider versions; a missing `.terraform.lock.hcl`.
- One configuration or workspace for a whole environment; a branch per
  environment; separate code per environment.
- `provider` blocks in reusable modules; thin wrapper modules; deeply nested
  module trees; modules that detect-and-create their dependencies.
- Renames or new `count` / `for_each` without a `moved` block; deleting old
  `moved` blocks.
- Variables without `type` and `description`; outputs without
  `description`; variables for values that never change; resource names
  that repeat the type; `//` comments.
- Manual changes in the cloud console.
