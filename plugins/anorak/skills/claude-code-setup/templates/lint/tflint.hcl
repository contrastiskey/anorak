# Recommended TFLint config for a configuration that uses
# anorak:terraform-patterns. Save as .tflint.hcl next to the root module,
# then: tflint --init && tflint --recursive
#
# The terraform ruleset's "all" preset is what the skill asks for: typed and
# documented variables, documented outputs, snake_case names, `#` comments,
# a pinned required_version, pinned providers and modules, and the standard
# main.tf / variables.tf / outputs.tf layout. The skill's linted.md lists the
# rules by name.
#
# Add the ruleset for the cloud in use (aws, azurerm, google) for
# provider-specific checks; `terraform validate` and `terraform fmt` stay the
# first line of defence.

plugin "terraform" {
  enabled = true
  preset  = "all"
}
