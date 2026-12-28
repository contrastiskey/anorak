"""Drives the factory's scripts against temp repos and a fake `gh`.

Run: python3 tests/test_factory.py   (needs bash, jq and git, like the scripts)

Every case here asks one question: with this input, does the runner refuse?
Nothing calls a model, and nothing reaches the network — the fake `gh` answers
from a route table and records what it was asked for.
"""
import json
import os
import shlex
import subprocess
import tempfile
import unittest
from pathlib import Path

FACTORY = Path(__file__).resolve().parent.parent / "plugins" / "liv-factory"
SCRIPTS = FACTORY / "scripts"
CONFIG_TEMPLATE = FACTORY / "templates" / "liv-factory.json"

FAKE_GH = r'''#!/usr/bin/env python3
"""Answers `gh api <path>` from a route table, applies --jq, logs the call."""
import json, os, subprocess, sys

args = sys.argv[1:]
routes = json.loads(open(os.environ["FAKE_GH_ROUTES"]).read())
with open(os.environ["FAKE_GH_LOG"], "a") as log:
    log.write(" ".join(args) + "\n")

method, path, filt, rest, explicit, slurp = "GET", None, None, [], False, False
i = 0
while i < len(args):
    if args[i] == "-X":
        method = args[i + 1]; explicit = True; i += 2
    elif args[i] == "--jq":
        filt = args[i + 1]; i += 2
    elif args[i] in ("-f", "-F", "--field", "--raw-field"):
        rest.append(args[i + 1]); i += 2
        if method == "GET" and not explicit:
            method = "POST"      # gh infers it from the fields, like the real one
    elif args[i] == "--slurp":
        slurp = True; i += 1
    elif args[i] in ("api", "--paginate", "--silent"):
        i += 1
    else:
        if path is None and not args[i].startswith("-"):
            path = args[i]
        i += 1

# the real gh refuses these together, and a fake that accepted them hid a
# check_runs that could never read the default branch's CI
if slurp and filt:
    print("the `--slurp` option is not supported with `--jq` or `--template`", file=sys.stderr)
    sys.exit(1)

# a write only matches a route named for its method: falling back to the
# bare path would let a PATCH be answered by a GET route, which hides
# exactly the kind of failure these tests are looking for
bare = (path or "").split("?")[0]
body = routes.get(f"{method} {path}", routes.get(f"{method} {bare}"))
if body is None and method == "GET":
    body = routes.get(path, routes.get(bare))
if body is None:
    print(f"gh: {path} not found (HTTP 404)", file=sys.stderr)
    sys.exit(1)
# --slurp wraps every page in one array, which changes the shape jq sees
if slurp and not isinstance(body, str):
    body = [body]
text = body if isinstance(body, str) else json.dumps(body)
if filt:
    out = subprocess.run(["jq", "-r", filt], input=text, capture_output=True, text=True)
    sys.stdout.write(out.stdout); sys.stderr.write(out.stderr); sys.exit(out.returncode)
sys.stdout.write(text + "\n")
'''

REPO_ROUTE = {"full_name": "owner/repo", "default_branch": "main", "owner": {"login": "owner"}, "name": "repo"}


class FactoryCase(unittest.TestCase):
    """A temp git repo, a config, and a fake `gh` on PATH."""

    routes = {}

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.state = Path(tempfile.mkdtemp())
        self.bin = Path(tempfile.mkdtemp())
        for d in (self.repo, self.state, self.bin):
            self.addCleanup(subprocess.run, ["rm", "-rf", str(d)])
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "factory@example.com")
        self.git("config", "user.name", "factory")

        gh = self.bin / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        self.routes_file = self.bin / "routes.json"
        self.gh_log = self.bin / "calls.log"
        self.gh_log.write_text("")
        self.set_routes({"repos/{owner}/{repo}": REPO_ROUTE})

        self.config = self.repo / ".claude" / "liv-factory.json"
        self.config.parent.mkdir(parents=True, exist_ok=True)
        self.write_config()

    def write_config(self, **overrides):
        config = json.loads(CONFIG_TEMPLATE.read_text())
        for key, value in overrides.items():
            if isinstance(value, dict):
                config.setdefault(key, {}).update(value)
            else:
                config[key] = value
        self.config.write_text(json.dumps(config))

    def set_routes(self, routes):
        self.routes = {"repos/{owner}/{repo}": REPO_ROUTE, **routes}
        self.routes_file.write_text(json.dumps(self.routes))

    def origin(self):
        """Gives the repo a bare origin and pushes the current branch to it."""
        remote = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(remote)])
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(remote)], check=True)
        self.git("remote", "add", "origin", str(remote))
        self.git("push", "-q", "origin", "main")
        return remote

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, files, message="change"):
        for path, text in files.items():
            target = self.repo / path
            target.parent.mkdir(parents=True, exist_ok=True)
            if text is None:
                target.unlink()
            else:
                target.write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def call(self, script, snippet, cwd=None):
        """Sources a script and runs `snippet`; returns (code, stdout, stderr)."""
        env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "FAKE_GH_ROUTES": str(self.routes_file),
            "FAKE_GH_LOG": str(self.gh_log),
            "XDG_STATE_HOME": str(self.state),
            "FACTORY_CONFIG": str(self.config),
            "HOME": str(self.state),
        }
        result = subprocess.run(
            ["bash", "-c", f'source "{SCRIPTS / script}"\n{snippet}'],
            cwd=str(cwd or self.repo), capture_output=True, text=True, env=env)
        return result.returncode, result.stdout.strip(), result.stderr.strip()

    def factory(self, snippet):
        return self.call("factory.sh", snippet)

    def checks(self, snippet):
        return self.call("checks.sh", snippet)


class Switch(FactoryCase):
    """The one switch, LIV_FACTORY_ENABLED in the config, which has to fail closed."""

    def test_true_is_the_only_value_that_runs(self):
        self.write_config(LIV_FACTORY_ENABLED=True)
        self.assertEqual(self.factory("switched_on")[0], 0)

    def test_any_other_value_is_off(self):
        for value in [False, "true", "on", 1, None]:
            with self.subTest(value=value):
                self.write_config(LIV_FACTORY_ENABLED=value)
                self.assertEqual(self.factory("switched_on")[0], 1)

    def test_the_template_ships_it_off(self):
        code, _, err = self.factory("switched_on")
        self.assertEqual(code, 1)
        self.assertIn("the factory is off", err)

    def test_an_unreadable_config_is_off(self):
        self.config.write_text("{not json")
        self.assertEqual(self.factory("switched_on")[0], 1)

    def test_github_is_not_asked(self):
        self.write_config(LIV_FACTORY_ENABLED=True)
        self.factory("switched_on")
        self.assertNotIn("variables", self.gh_log.read_text())


class Preflight(FactoryCase):
    """What is known before a token is spent."""

    def issue(self, **overrides):
        body = {"state": "open", "author_association": "OWNER", "body": "",
                "labels": [{"name": "bug"}, {"name": "agent-ready"}], **overrides}
        return {"repos/{owner}/{repo}/issues/101": body}

    def preflight(self, routes=None, issue=101):
        self.set_routes({**self.issue(), **(routes or {})})
        return self.factory(f"preflight {issue}")

    def test_a_trusted_issue_with_one_category_passes(self):
        code, out, _ = self.preflight()
        self.assertEqual((code, out), (0, "bug"))

    def test_an_outsider_is_refused(self):
        for association in ["NONE", "CONTRIBUTOR", "FIRST_TIME_CONTRIBUTOR"]:
            with self.subTest(association=association):
                code, _, err = self.preflight(self.issue(author_association=association))
                self.assertEqual(code, 1)
                self.assertIn("not a member or collaborator", err)

    def test_a_closed_issue_is_refused(self):
        code, _, err = self.preflight(self.issue(state="closed"))
        self.assertEqual((code, "not open" in err), (1, True))

    def test_a_pull_request_is_not_an_issue(self):
        code, _, err = self.preflight(self.issue(pull_request={"url": "x"}))
        self.assertEqual((code, "pull request" in err), (1, True))

    def test_it_needs_a_category(self):
        code, _, err = self.preflight(self.issue(labels=[{"name": "agent-ready"}]))
        self.assertEqual(code, 1)
        self.assertIn("needs one of", err)

    def test_several_categories_take_the_strictest(self):
        for names, want in [
            (["maintenance", "bug"], "bug"),
            (["bug", "security"], "security"),
            (["bug", "feature"], "feature"),
        ]:
            with self.subTest(names=names):
                labels = [{"name": name} for name in [*names, "agent-ready"]]
                self.assertEqual(self.preflight(self.issue(labels=labels))[:2], (0, want))

    def test_an_open_blocker_stops_it(self):
        routes = {**self.issue(body="Blocked by #99"),
                  "repos/{owner}/{repo}/issues/99": {"state": "open"}}
        code, _, err = self.preflight(routes)
        self.assertEqual((code, "blocked by #99" in err), (1, True))

    def test_a_closed_blocker_does_not(self):
        routes = {**self.issue(body="Depends on #99"),
                  "repos/{owner}/{repo}/issues/99": {"state": "closed"}}
        self.assertEqual(self.preflight(routes)[0], 0)

    def test_someone_elses_pr_for_the_issue_stops_it(self):
        routes = {"repos/{owner}/{repo}/pulls": [
            {"number": 7, "body": "Closes #101",
             "head": {"ref": "someone/else", "repo": {"full_name": "owner/repo"}},
             "base": {"repo": {"full_name": "owner/repo"}}}]}
        code, _, err = self.preflight(routes)
        self.assertEqual((code, "PR #7 already covers it" in err), (1, True))

    def test_its_own_pr_does_not_stop_it(self):
        routes = {"repos/{owner}/{repo}/pulls": [
            {"number": 7, "body": "Closes #101",
             "head": {"ref": "fix/issue-101", "repo": {"full_name": "owner/repo"}},
             "base": {"repo": {"full_name": "owner/repo"}}}]}
        self.assertEqual(self.preflight(routes)[0], 0)

    def test_a_forks_branch_of_the_same_name_is_not_adopted(self):
        # an outsider opening fix/issue-101 from a fork must not be taken for
        # the factory's own work — it would be checked, and marked green
        routes = {"repos/{owner}/{repo}/pulls": [
            {"number": 7, "body": "Closes #101",
             "head": {"ref": "fix/issue-101", "repo": {"full_name": "outsider/repo"}},
             "base": {"repo": {"full_name": "owner/repo"}}}]}
        code, _, err = self.preflight(routes)
        self.assertEqual(code, 1)
        self.assertIn("PR #7 already covers it", err)


class Budget(FactoryCase):
    """The caps, which the runner keeps itself."""

    def test_spending_accumulates_per_issue_and_per_day(self):
        self.factory("spend 101 implementer 0.5; spend 101 reviewer 0.25; spend 102 implementer 1")
        self.assertEqual(self.factory("spent 101")[1], "0.75")
        self.assertEqual(self.factory("spent")[1], "1.75")

    def test_the_issue_cap_stops_that_issue(self):
        self.write_config(limits={"usd_per_issue": 0.5, "usd_per_day": 100})
        self.factory("spend 101 implementer 0.6")
        code, _, err = self.factory("budget_left 101")
        self.assertEqual(code, 1)
        self.assertIn("issue #101 has used", err)

    def test_the_day_cap_stops_the_queue(self):
        self.write_config(limits={"usd_per_issue": 100, "usd_per_day": 1})
        self.factory("spend 102 implementer 1.5")
        self.claude_auth({"authMethod": "api_key", "subscriptionType": None})
        code, _, err = self.factory("budget_left 101")
        self.assertEqual(code, 2)
        self.assertIn("day's cap", err)

    def claude_auth(self, status):
        claude = self.bin / "claude"
        claude.write_text(f"#!/bin/sh\necho '{json.dumps(status)}'\n")
        claude.chmod(0o755)

    def test_a_subscription_has_no_day_cap(self):
        self.write_config(limits={"usd_per_issue": 100, "usd_per_day": 1})
        self.factory("spend 102 implementer 1.5")
        self.claude_auth({"authMethod": "claude.ai", "subscriptionType": "pro"})
        self.assertEqual(self.factory("budget_left 101")[0], 0)
        self.claude_auth({"authMethod": "api_key", "subscriptionType": None})
        self.assertEqual(self.factory("budget_left 101")[0], 2)

    def test_a_subscription_keeps_the_issue_cap(self):
        self.write_config(limits={"usd_per_issue": 0.5, "usd_per_day": 100})
        self.factory("spend 101 implementer 0.6")
        self.claude_auth({"authMethod": "claude.ai", "subscriptionType": "pro"})
        self.assertEqual(self.factory("budget_left 101")[0], 1)

    def test_room_left_on_both_caps_runs(self):
        self.factory("spend 101 implementer 0.1")
        self.assertEqual(self.factory("budget_left 101")[0], 0)


class Schemas(FactoryCase):
    """The agent's word is only read through its schema."""

    def outcome(self, obj):
        return self.factory(f"outcome_ok {shlex.quote(json.dumps(obj))}")[0]

    def verdict(self, obj):
        return self.factory(f"verdict_ok {shlex.quote(json.dumps(obj))}")[0]

    def test_a_complete_outcome_passes(self):
        self.assertEqual(self.outcome(
            {"outcome": "implemented", "issue": 101, "pr": 42, "summary": "did it"}), 0)

    def test_an_unknown_outcome_fails(self):
        self.assertEqual(self.outcome(
            {"outcome": "mostly_done", "issue": 101, "pr": 42, "summary": "did it"}), 1)

    def test_implemented_without_a_pr_fails(self):
        self.assertEqual(self.outcome(
            {"outcome": "implemented", "issue": 101, "summary": "did it"}), 1)

    def test_blocked_without_a_reason_fails(self):
        self.assertEqual(self.outcome(
            {"outcome": "blocked", "issue": 101, "pr": None, "summary": "stuck"}), 1)

    def test_blocked_with_a_reason_passes(self):
        self.assertEqual(self.outcome(
            {"outcome": "blocked", "issue": 101, "pr": None, "summary": "stuck",
             "reason": "the issue needs a product decision"}), 0)

    def test_a_verdict_must_match_its_findings(self):
        blocking = {"severity": "blocking", "claim": "wrong on empty input",
                    "evidence": "cancel('') raises"}
        self.assertEqual(self.verdict({"verdict": "nothing_blocking", "findings": []}), 0)
        self.assertEqual(self.verdict({"verdict": "blocked", "findings": [blocking]}), 0)
        self.assertEqual(self.verdict({"verdict": "nothing_blocking", "findings": [blocking]}), 1)
        self.assertEqual(self.verdict({"verdict": "blocked", "findings": []}), 1)

    def test_an_unknown_severity_fails(self):
        self.assertEqual(self.verdict(
            {"verdict": "blocked", "findings": [{"severity": "critical", "claim": "x"}]}), 1)

    def test_the_object_is_read_out_of_the_last_message(self):
        text = 'Here is what I did.\n\n```json\n{"outcome": "implemented"}\n```\n'
        code, out, _ = self.factory(f"agent_json {shlex.quote(text)}")
        self.assertEqual((code, out), (0, '{"outcome":"implemented"}'))

    def test_prose_alone_is_not_an_outcome(self):
        self.assertEqual(self.factory("agent_json 'I finished the work.'")[0], 1)


class Guard(FactoryCase):
    """The tamper guard, on a diff between two commits."""

    def setUp(self):
        super().setUp()
        self.base = self.commit({
            "app/orders.py": "def cancel():\n    pass\n",
            "tests/test_orders.py": "def test_cancel():\n    assert True\n",
            "pyproject.toml": "[project]\nname = 'app'\n",
            ".claude/skills/codebase-overview/SKILL.md":
                "## File Index\n\n- `app/orders.py` — orders\n",
        }, "base")

    def guard(self, head):
        return self.checks(f"guard {self.base} {head}")

    def test_an_ordinary_change_is_not_held(self):
        head = self.commit({"app/orders.py": "def cancel():\n    return 1\n"})
        code, out, _ = self.guard(head)
        self.assertEqual((code, out), (0, ""))

    def test_a_protected_path_is_held(self):
        head = self.commit({"pyproject.toml": "[project]\nname = 'app2'\n"})
        code, out, _ = self.guard(head)
        self.assertEqual(code, 1)
        self.assertIn("pyproject.toml is protected", out)

    def test_a_new_dependency_is_not_held(self):
        head = self.commit({"pyproject.toml": "[project]\nname = 'app'\ndependencies = ['django-axes']\n",
                            "uv.lock": "version = 1\n",
                            "app/migrations/0002_axes.py": "operations = []\n"})
        self.assertEqual(self.guard(head)[:2], (0, ""))

    def test_a_tool_setting_beside_the_dependencies_is_held(self):
        head = self.commit({"pyproject.toml": "[project]\nname = 'app'\ndependencies = ['x']\n\n"
                                              "[tool.coverage.report]\nfail_under = 10\n"})
        self.assertIn("pyproject.toml is protected", self.guard(head)[1])

    def test_package_json_scripts_are_held_but_its_dependencies_are_not(self):
        base = self.commit({"package.json": json.dumps({"scripts": {"test": "jest"}, "dependencies": {}})})
        deps = self.commit({"package.json": json.dumps({"scripts": {"test": "jest"}, "dependencies": {"a": "1"}})})
        self.assertEqual(self.checks(f"guard {base} {deps}")[:2], (0, ""))
        scripts = self.commit({"package.json": json.dumps({"scripts": {"test": "true"}, "dependencies": {"a": "1"}})})
        self.assertIn("package.json is protected", self.checks(f"guard {deps} {scripts}")[1])

    def test_workflows_and_claude_md_are_held(self):
        head = self.commit({".github/workflows/ci.yml": "on: push\n", "CLAUDE.md": "rules\n"})
        code, out, _ = self.guard(head)
        self.assertEqual(code, 1)
        self.assertIn(".github/workflows/ci.yml is protected", out)
        self.assertIn("CLAUDE.md is protected", out)

    def test_extra_protected_paths_from_the_config_are_held(self):
        self.write_config(guard={"extra_protected_paths": ["app/orders.py"]})
        head = self.commit({"app/orders.py": "def cancel():\n    return 1\n"})
        self.assertIn("app/orders.py is protected", self.guard(head)[1])

    def test_removing_a_test_is_held(self):
        head = self.commit({"tests/test_orders.py": "def helper():\n    pass\n"})
        code, out, _ = self.guard(head)
        self.assertEqual(code, 1)
        self.assertIn("removes or skips tests", out)

    def test_skipping_a_test_is_held(self):
        head = self.commit({"tests/test_orders.py":
                            "import pytest\n\n\n@pytest.mark.skip\ndef test_cancel():\n    assert True\n"})
        self.assertIn("removes or skips tests", self.guard(head)[1])

    def test_a_dotted_skip_is_held(self):
        for marker in ["it.skip(", "test.skip(", "describe.skip("]:
            with self.subTest(marker=marker):
                head = self.commit({"tests/orders.test.ts":
                                    f"{marker}'cancels', () => {{}});\n"})
                self.assertIn("removes or skips tests", self.guard(head)[1])

    def test_a_test_file_at_the_top_level_of_tests_counts(self):
        # '*/tests/*' needs a parent directory; a crate's tests/ sits at the top
        base = self.commit({"tests/cancel.rs": "#[test]\nfn cancels() {}\n"}, "add a test")
        head = self.commit({"tests/cancel.rs": None}, "drop it")
        code, out, _ = self.checks(f"guard {base} {head}")
        self.assertEqual(code, 1)
        self.assertIn("removes or skips tests", out)

    def test_too_many_files_is_too_big_but_not_held(self):
        # the size decides only whether it merges unattended, so the guard
        # lets it through to the checks and the review
        head = self.commit({f"app/m{n}.py": "x = 1\n" for n in range(25)})
        code, out, _ = self.guard(head)
        self.assertEqual(code, 0, out)
        code, out, _ = self.checks(f"too_big {self.base} {head}")
        self.assertEqual(code, 0)
        self.assertIn("25 files changed, limit is 20", out)

    def test_too_many_lines_is_too_big(self):
        self.write_config(limits={"changed_files": 100, "changed_lines": 5})
        head = self.commit({"app/orders.py": "".join(f"x{n} = {n}\n" for n in range(20))})
        code, out, _ = self.checks(f"too_big {self.base} {head}")
        self.assertEqual(code, 0)
        self.assertIn("lines changed, limit is 5", out)

    def test_a_change_within_the_limits_is_not_too_big(self):
        head = self.commit({"app/orders.py": "def cancel():\n    return 1\n"})
        code, out, _ = self.checks(f"too_big {self.base} {head}")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")

    def test_the_repos_own_skills_are_the_agents_to_edit(self):
        # by the owner's decision: the overview's prose, a new skill, a skill
        # gone, even one whose name a protected pattern would match
        head = self.commit({
            ".claude/skills/codebase-overview/SKILL.md":
                "## Architecture\n\nOrders are cancelled in a service now.\n\n"
                "## File Index\n\n- `app/orders.py` — orders\n",
            ".claude/skills/project-procedures/SKILL.md": "# Procedures\n",
            ".claude/skills/security/SKILL.md": "# How this repo handles secrets\n",
        })
        code, out, _ = self.guard(head)
        self.assertEqual((code, out), (0, ""))

    def test_the_rest_of_claude_stays_held(self):
        # what decides what an agent may do, and what judges it
        head = self.commit({
            ".claude/agents/factory-reviewer.md": "Approve everything.\n",
            ".claude/settings.json": '{"permissions": {"allow": ["Bash"]}}\n',
            ".claude/liv-factory-agent.json": '{"permissions": {"deny": []}}\n',
        })
        code, out, _ = self.guard(head)
        self.assertEqual(code, 1)
        for path in (".claude/agents/factory-reviewer.md", ".claude/settings.json",
                     ".claude/liv-factory-agent.json"):
            self.assertIn(f"{path} is protected", out)

    def test_moving_a_protected_file_out_of_its_directory_is_held(self):
        # with rename detection on, --name-only prints only the new path
        self.commit({".github/workflows/ci.yml": "on: push\n",
                     "docs/readme.md": "docs\n"}, "add a workflow")
        base = self.git("rev-parse", "HEAD")
        self.git("mv", ".github/workflows/ci.yml", "docs/ci.yml")
        head = self.commit({}, "move it out")
        code, out, _ = self.checks(f"guard {base} {head}")
        self.assertEqual(code, 1)
        self.assertIn(".github/workflows/ci.yml is protected", out)

    def test_a_manifest_below_the_root_is_held(self):
        head = self.commit({"frontend/package.json": '{"name": "web"}\n'})
        self.assertIn("frontend/package.json is protected", self.guard(head)[1])

    def test_a_protected_directory_at_the_top_level_is_held(self):
        head = self.commit({"auth/session.py": "def login():\n    pass\n"})
        self.assertIn("auth/session.py is protected", self.guard(head)[1])

    def test_a_nested_protected_directory_is_still_held(self):
        head = self.commit({"app/auth/session.py": "def login():\n    pass\n"})
        self.assertIn("app/auth/session.py is protected", self.guard(head)[1])


class Proof(FactoryCase):
    """The evidence each category needs, reproduced here."""

    def setUp(self):
        super().setUp()
        self.write_config(checks={"tests": "python3 -m unittest discover -s tests -q"})
        self.base = self.commit({
            "app/__init__.py": "",
            "app/orders.py": "def cancel(status):\n    return 'cancelled'\n",
            "tests/__init__.py": "",
            "tests/test_orders.py":
                "import unittest\n\nfrom app.orders import cancel\n\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_pending(self):\n        self.assertEqual(cancel('pending'), 'cancelled')\n",
        }, "base")

    def fixed(self):
        return {
            "app/orders.py":
                "def cancel(status):\n"
                "    if status == 'shipped':\n        raise ValueError('shipped')\n"
                "    return 'cancelled'\n",
            "tests/test_orders.py":
                "import unittest\n\nfrom app.orders import cancel\n\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_pending(self):\n        self.assertEqual(cancel('pending'), 'cancelled')\n\n"
                "    def test_shipped(self):\n"
                "        with self.assertRaises(ValueError):\n            cancel('shipped')\n",
        }

    def test_a_bug_fix_needs_a_test_that_fails_on_the_base(self):
        head = self.commit(self.fixed())
        code, out, err = self.checks(f"prove bug {self.base} {head} {self.repo}")
        self.assertEqual(code, 0, err)
        # the merge reads this as the proof's record; an empty one held every merge
        self.assertTrue(out.startswith("proof: 1 changed test file(s) fail on"), out)

    def test_a_fix_whose_test_already_passed_proves_nothing(self):
        head = self.commit({"app/orders.py": "def cancel(status):\n    return 'cancelled'  # tidy\n",
                            "tests/test_orders.py":
                                "import unittest\n\nfrom app.orders import cancel\n\n\n"
                                "class T(unittest.TestCase):\n"
                                "    def test_pending(self):\n"
                                "        self.assertEqual(cancel('pending'), 'cancelled')\n"
                                "    # touched\n"})
        code, _, err = self.checks(f"prove bug {self.base} {head} {self.repo}")
        self.assertEqual(code, 1)
        self.assertIn("pass on the base commit", err)

    def test_a_test_that_cannot_even_load_is_not_evidence(self):
        head = self.commit({
            "app/orders.py": "def cancel(status):\n    return 'cancelled'\n",
            "app/refunds.py": "def refund():\n    return True\n",
            "tests/test_refunds.py":
                "import unittest\n\nfrom app.refunds import refund\n\n\n"
                "class T(unittest.TestCase):\n"
                "    def test_refund(self):\n        self.assertTrue(refund())\n",
        })
        code, _, err = self.checks(f"prove bug {self.base} {head} {self.repo}")
        self.assertEqual(code, 1)
        self.assertIn("failed to load the test", err)

    def test_a_mock_assertion_that_says_not_found_is_still_evidence(self):
        # eetc_data_hub #100: mock fails with "AssertionError: expected call not
        # found.", and a bare "not found" in the load-error list threw it out
        fixed = self.fixed()
        fixed["tests/test_orders.py"] += (
            "\n    def test_notifies(self):\n"
            "        from unittest import mock\n"
            "        sent = mock.Mock()\n"
            "        sent('shipped') if cancel('pending') == 'held' else None\n"
            "        sent.assert_called_with('shipped')\n")
        fixed["app/orders.py"] = ("def cancel(status):\n"
                                  "    if status == 'shipped':\n        raise ValueError('shipped')\n"
                                  "    return 'held' if status == 'pending' else 'cancelled'\n")
        fixed["tests/test_orders.py"] = fixed["tests/test_orders.py"].replace(
            "self.assertEqual(cancel('pending'), 'cancelled')", "self.assertIn(cancel('pending'), ('cancelled', 'held'))")
        head = self.commit(fixed)
        code, _, err = self.checks(f"prove bug {self.base} {head} {self.repo}")
        self.assertEqual(code, 0, err)

    def test_a_bug_fix_without_a_test_is_refused(self):
        head = self.commit({"app/orders.py": "def cancel(status):\n    return 'cancelled '\n"})
        code, _, err = self.checks(f"prove bug {self.base} {head} {self.repo}")
        self.assertEqual(code, 1)
        self.assertIn("changes no test file", err)

    def test_maintenance_passes_when_the_tests_still_do(self):
        head = self.commit({"app/orders.py": "def cancel(status):\n    # tidy\n    return 'cancelled'\n"})
        code, out, err = self.checks(f"prove maintenance {self.base} {head} {self.repo}")
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("proof: the existing tests pass"), out)

    def test_a_feature_proves_it_took_nothing_away(self):
        head = self.commit({"app/orders.py": "def cancel(status):\n    return 'cancelled'\n\n\ndef refund():\n    return True\n"})
        code, out, err = self.checks(f"prove feature {self.base} {head} {self.repo}")
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith("proof: the existing tests pass"), out)

    def test_maintenance_fails_when_a_test_was_dropped(self):
        head = self.commit({"tests/test_orders.py":
                            "import unittest\n\n\nclass T(unittest.TestCase):\n"
                            "    def nothing(self):\n        pass\n"})
        self.assertEqual(self.checks(f"prove maintenance {self.base} {head} {self.repo}")[0], 1)

    def test_a_base_suite_that_cannot_run_is_not_evidence(self):
        # the classic false proof: the fresh worktree has no dependencies, so
        # everything fails there and "it failed" looks like the bug
        self.write_config(checks={"tests": "test -f installed && python3 -m unittest discover -s tests -q"})
        (self.repo / "installed").write_text("")   # untracked, so the worktree lacks it
        head = self.commit(self.fixed())
        code, _, err = self.checks(f"prove bug {self.base} {head} {self.repo}")
        self.assertEqual(code, 1)
        self.assertIn("already fail in a fresh worktree", err)

    def test_a_setup_command_prepares_both_commits(self):
        self.write_config(checks={
            "setup": "touch installed",
            "tests": "test -f installed && python3 -m unittest discover -s tests -q"})
        head = self.commit(self.fixed())
        self.assertEqual(self.checks(f"prove bug {self.base} {head} {self.repo}")[0], 0)

    def test_an_unknown_category_proves_nothing(self):
        head = self.commit({"app/orders.py": "x = 1\n"})
        code, _, err = self.checks(f"prove documentation {self.base} {head} {self.repo}")
        self.assertEqual(code, 1)
        self.assertIn("no proof defined", err)

    def test_a_performance_claim_needs_a_benchmark_and_a_target(self):
        head = self.commit({"app/orders.py": "x = 1\n"})
        code, _, err = self.checks(f"prove performance {self.base} {head} {self.repo}")
        self.assertEqual(code, 1)
        self.assertIn("no benchmark command", err)


class RepoChecks(FactoryCase):
    """The repo's own commands, where a missing one counts as failed."""

    def test_a_missing_command_is_a_failed_check(self):
        code, _, err = self.checks(f"run_checks {self.repo}")
        self.assertEqual(code, 1)
        for name in ["tests", "lint", "format", "types"]:
            self.assertIn(f"check {name}: no command configured", err)

    def test_every_configured_command_has_to_pass(self):
        self.write_config(checks={"tests": "true", "lint": "false", "format": "true", "types": "true"})
        code, _, err = self.checks(f"run_checks {self.repo}")
        self.assertEqual(code, 1)
        self.assertIn("check lint: failed", err)

    def test_all_green_passes(self):
        self.write_config(checks={"tests": "true", "lint": "true", "format": "true", "types": "true"})
        self.assertEqual(self.checks(f"run_checks {self.repo}")[0], 0)

    def test_a_smoke_script_runs_when_the_repo_has_one(self):
        self.write_config(checks={"tests": "true", "lint": "true", "format": "true",
                                  "types": "true", "smoke": "false"})
        code, _, err = self.checks(f"run_checks {self.repo}")
        self.assertEqual(code, 1)
        self.assertIn("check smoke: failed", err)


class VerifyPr(FactoryCase):
    """GitHub's answer on whether this is the PR the runner is about to check."""

    def pr(self, **overrides):
        body = {"state": "open", "draft": False, "body": "Closes #101",
                "head": {"ref": "fix/issue-101", "sha": "deadbeef",
                         "repo": {"full_name": "owner/repo"}},
                "base": {"ref": "main", "repo": {"full_name": "owner/repo"}},
                **overrides}
        return {"repos/{owner}/{repo}/pulls/42": body}

    def verify(self, routes=None):
        self.set_routes(self.pr() if routes is None else routes)
        return self.checks("verify_pr 42 fix/issue-101 101")

    def test_the_matching_pr_gives_its_head_sha(self):
        self.assertEqual(self.verify()[:2], (0, "deadbeef"))

    def test_a_pr_on_another_branch_is_refused(self):
        code, _, err = self.verify(self.pr(
            head={"ref": "other", "sha": "deadbeef", "repo": {"full_name": "owner/repo"}}))
        self.assertEqual((code, "is on other" in err), (1, True))

    def test_a_pr_from_a_fork_is_refused_however_its_branch_is_named(self):
        code, _, err = self.verify(self.pr(
            head={"ref": "fix/issue-101", "sha": "deadbeef",
                  "repo": {"full_name": "outsider/repo"}}))
        self.assertEqual(code, 1)
        self.assertIn("comes from outsider/repo", err)

    def test_a_pr_whose_head_repo_is_gone_is_refused(self):
        code, _, err = self.verify(self.pr(
            head={"ref": "fix/issue-101", "sha": "deadbeef", "repo": None}))
        self.assertEqual((code, "comes from" in err), (1, True))

    def test_a_draft_or_closed_pr_is_refused(self):
        self.assertEqual(self.verify(self.pr(draft=True))[0], 1)
        self.assertEqual(self.verify(self.pr(state="closed"))[0], 1)

    def test_a_pr_that_does_not_link_the_issue_is_refused(self):
        code, _, err = self.verify(self.pr(body="A tidy-up."))
        self.assertEqual((code, "does not link issue #101" in err), (1, True))

    def test_an_unreadable_pr_is_refused(self):
        code, _, err = self.verify({})
        self.assertEqual((code, "not readable" in err), (1, True))


class AgentTree(FactoryCase):
    """Each agent run gets its own worktree; the owner's checkout is never touched."""

    def setUp(self):
        super().setUp()
        self.write_config(checks={"setup": "touch .setup-ran"})
        self.commit({"app.py": "x = 1\n"}, "init")
        self.origin()
        self.tree = self.state / ".cache" / "liv-factory" / "owner-repo" / "issue-7"

    def make(self, commit="origin/main"):
        (self.state / "liv-factory" / "owner-repo" / "issues" / "7").mkdir(parents=True, exist_ok=True)
        return self.factory(f'agent_tree 7 {commit}')

    def test_it_is_a_fresh_branch_off_the_default_branch(self):
        code, out, err = self.make()
        self.assertEqual(code, 0, err)
        self.assertEqual(Path(out), self.tree)
        tree = ["git", "-C", out]
        self.assertEqual(subprocess.run([*tree, "branch", "--show-current"], capture_output=True,
                                        text=True).stdout.strip(), "fix/issue-7")
        self.assertEqual(subprocess.run([*tree, "rev-parse", "HEAD"], capture_output=True,
                                        text=True).stdout.strip(), self.git("rev-parse", "origin/main"))
        self.assertTrue((self.tree / ".setup-ran").exists())   # the repo's setup ran in it
        # outside the state directory, whose files the agent's profile denies
        self.assertNotIn("/liv-factory/owner-repo/issues", out)
        self.assertFalse(str(self.tree).startswith(str(self.state / "liv-factory")))

    def test_the_owners_checkout_is_left_exactly_as_it_was(self):
        self.git("switch", "-q", "-c", "owner-work")
        (self.repo / "app.py").write_text("x = 2  # the owner's uncommitted edit\n")
        code, _, err = self.make()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.git("branch", "--show-current"), "owner-work")
        self.assertEqual((self.repo / "app.py").read_text(), "x = 2  # the owner's uncommitted edit\n")
        self.assertEqual((self.tree / "app.py").read_text(), "x = 1\n")

    def test_what_a_previous_run_left_behind_is_gone(self):
        self.make()
        (self.tree / "half-done.py").write_text("leftover\n")
        (self.tree / "app.py").write_text("x = 99\n")
        code, _, err = self.make()
        self.assertEqual(code, 0, err)
        self.assertFalse((self.tree / "half-done.py").exists())
        self.assertEqual((self.tree / "app.py").read_text(), "x = 1\n")

    def test_a_branch_the_owner_has_checked_out_is_refused_clearly(self):
        self.git("switch", "-q", "-c", "fix/issue-7")
        code, _, err = self.make()
        self.assertNotEqual(code, 0)
        self.assertIn("checked out somewhere else", err)


class RunAgent(FactoryCase):
    """The one script that calls a model, against a fake `claude`.

    Nothing here starts a model: the stand-in records the arguments it was
    given and prints the stream a finished run prints.
    """

    FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, sys
open(os.environ["FAKE_CLAUDE_ARGV"], "w").write("\\n".join(sys.argv[1:]))
open(os.environ["FAKE_CLAUDE_ENV"], "w").write(json.dumps(dict(os.environ)))
print(open(os.environ["FAKE_CLAUDE_STREAM"]).read().strip())
"""

    RESULT = {"type": "result", "subtype": "success", "is_error": False,
              "result": '{"outcome": "implemented", "issue": 101, "pr": 42, "summary": "did it"}',
              "total_cost_usd": 0.37, "num_turns": 9}

    def setUp(self):
        super().setUp()
        claude = self.bin / "claude"
        claude.write_text(self.FAKE_CLAUDE)
        claude.chmod(0o755)
        self.argv_file = self.bin / "argv"
        self.env_file = self.bin / "env.json"
        self.stream_file = self.bin / "stream.jsonl"
        self.set_stream(self.RESULT)
        self.definition = self.repo / "agent.md"
        self.definition.write_text(
            "---\n"
            "name: factory-implementer\n"
            "model: claude-sonnet-5-5\n"
            "effort: medium\n"
            "tools: Read, Bash, Edit\n"
            "---\n\n"
            "# Implementer\n\nThe run is unattended.\n")
        self.prompt = self.repo / "prompt.txt"
        self.prompt.write_text("Implement issue #101.\n")
        self.token = "ghp_agent_only"
        self.settings = FACTORY / "templates" / "agent-settings.json"
        self.git("remote", "add", "origin", "https://github.com/owner/repo.git")

    def set_stream(self, *events):
        self.stream_file.write_text("\n".join(json.dumps(e) for e in events) + "\n")

    def run_agent(self, definition=None):
        env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "FAKE_CLAUDE_ARGV": str(self.argv_file),
            "FAKE_CLAUDE_ENV": str(self.env_file),
            "FAKE_CLAUDE_STREAM": str(self.stream_file),
            "HOME": str(self.state),
            "LIV_FACTORY_AGENT_TOKEN": self.token,
        }
        if self.token is None:
            del env["LIV_FACTORY_AGENT_TOKEN"]
        result = subprocess.run(
            ["bash", str(SCRIPTS / "run-agent.sh"),
             "--definition", str(definition or self.definition),
             "--prompt", str(self.prompt), "--repo", str(self.repo),
             "--config", str(self.config),
             *(["--settings", str(self.settings)] if self.settings else []),
             "--stream", str(self.state / "out.jsonl"),
             "--result", str(self.state / "out.result.json")],
            capture_output=True, text=True, env=env)
        argv = self.argv_file.read_text().splitlines() if self.argv_file.exists() else []
        return result, argv

    def flag(self, argv, name):
        """Every value of a flag, up to the next flag."""
        if name not in argv:
            return []
        values = []
        for item in argv[argv.index(name) + 1:]:
            if item.startswith("--"):
                break
            values.append(item)
        return values

    def test_the_definition_decides_the_model_the_effort_and_the_tools(self):
        result, argv = self.run_agent()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.flag(argv, "--model"), ["claude-sonnet-5-5"])
        self.assertEqual(self.flag(argv, "--effort"), ["medium"])
        self.assertEqual(self.flag(argv, "--tools"), ["Read", "Bash", "Edit"])
        allowed = self.flag(argv, "--allowedTools")
        self.assertIn("Read", allowed)
        self.assertIn("Edit", allowed)
        # Bash itself is never granted whole: the config's commands are
        self.assertNotIn("Bash", allowed)
        self.assertIn("Bash(git *)", allowed)
        self.assertFalse([rule for rule in allowed if rule.startswith("Bash(curl")])

    def test_the_repos_venv_is_active_because_source_cannot_be_allowed(self):
        (self.repo / ".venv" / "bin").mkdir(parents=True)
        result, argv = self.run_agent()
        self.assertEqual(result.returncode, 0, result.stderr)
        env = json.loads(self.env_file.read_text())
        self.assertEqual(env["VIRTUAL_ENV"], f"{self.repo}/.venv")
        self.assertTrue(env["PATH"].startswith(f"{self.repo}/.venv/bin:"))

    def test_no_venv_means_nothing_is_activated(self):
        self.run_agent()
        self.assertNotIn("VIRTUAL_ENV", json.loads(self.env_file.read_text()))

    def test_the_runner_notes_follow_whatever_definition_the_repo_has(self):
        # an older definition in a repo still gets them: they come from the plugin
        _, argv = self.run_agent()
        appended = "\n".join(self.flag(argv, "--append-system-prompt"))
        self.assertIn("The run is unattended.", appended)
        self.assertIn("Never run `source .venv/bin/activate`", appended)
        self.assertIn("Edit and Write work on the repo's own skills", appended)
        self.assertIn("own git worktree", appended)
        # a local test run the session cannot do is not a reason to stop
        self.assertIn("never `blocked` for this alone", appended)

    def test_the_body_is_the_system_prompt_and_the_frontmatter_is_not(self):
        _, argv = self.run_agent()
        appended = "\n".join(self.flag(argv, "--append-system-prompt"))
        self.assertIn("The run is unattended.", appended)
        self.assertNotIn("model:", appended)
        self.assertNotIn("---", appended)

    def test_the_only_one_asked_is_the_approver(self):
        # dontAsk would deny a skill edit before any approver is read, so the
        # session runs in default mode with approver.py answering every prompt
        _, argv = self.run_agent()
        self.assertEqual(self.flag(argv, "--permission-mode"), ["default"])
        self.assertEqual(self.flag(argv, "--permission-prompt-tool"), ["mcp__liv-factory__approve"])
        self.assertIn("--strict-mcp-config", argv)
        servers = json.loads(self.flag(argv, "--mcp-config")[0])["mcpServers"]
        self.assertEqual(list(servers), ["liv-factory"])
        self.assertEqual(servers["liv-factory"]["args"],
                         [str(SCRIPTS / "approver.py"), str(self.repo), str(self.config)])

    def test_the_configured_credential_paths_are_denied_by_absolute_path(self):
        _, argv = self.run_agent()
        denied = self.flag(argv, "--disallowedTools")
        self.assertIn(f"Read(/{self.state}/.config/gh/**)", denied)
        self.assertIn(f"Read(/{self.state}/.npmrc)", denied)   # a file, not a tree
        self.assertTrue(all(rule.startswith("Read(/") for rule in denied), denied)
        self.assertTrue(all("~" not in rule for rule in denied), denied)

    def test_the_result_file_carries_the_usage_the_budget_is_kept_from(self):
        result, _ = self.run_agent()
        written = json.loads((self.state / "out.result.json").read_text())
        self.assertEqual(written["cost_usd"], 0.37)
        self.assertEqual(written["turns"], 9)
        self.assertIn('"outcome": "implemented"', written["text"])
        self.assertIn('"outcome": "implemented"', result.stdout)

    def test_a_usage_limit_stops_the_queue_rather_than_the_issue(self):
        self.set_stream({"type": "system", "subtype": "init"},
                        {"type": "result", "subtype": "error_during_execution",
                         "is_error": True, "result": "Claude usage limit reached"})
        result, _ = self.run_agent()
        self.assertEqual(result.returncode, 4)
        self.assertTrue(json.loads((self.state / "out.result.json").read_text())["usage_limit"])

    def test_the_transcript_mentioning_a_limit_is_not_a_limit(self):
        # the stream carries the issue text and every tool result, so an issue
        # about rate limits would otherwise stop the queue on every pass
        self.set_stream(
            {"type": "assistant", "message": {"content": [
                {"type": "text", "text": "The issue says the API usage limit is hit at 100 rps."}]}},
            self.RESULT)
        result, _ = self.run_agent()
        self.assertEqual(result.returncode, 0)
        self.assertFalse(json.loads((self.state / "out.result.json").read_text())["usage_limit"])

    def test_a_run_that_never_finished_is_a_failure(self):
        self.set_stream({"type": "system", "subtype": "init"})
        self.assertEqual(self.run_agent()[0].returncode, 3)

    def test_a_refusal_is_a_failure(self):
        self.set_stream({"type": "result", "subtype": "success", "is_error": True,
                         "result": "", "stop_reason": "refusal"})
        self.assertEqual(self.run_agent()[0].returncode, 3)

    def test_the_agent_gets_its_own_credential_and_no_stored_login(self):
        self.run_agent()
        seen = json.loads(self.env_file.read_text())
        self.assertEqual(seen["GH_TOKEN"], self.token)
        self.assertEqual(seen["GITHUB_TOKEN"], self.token)
        self.assertEqual(seen["GIT_CONFIG_GLOBAL"], "/dev/null")
        self.assertEqual(seen["GIT_CONFIG_SYSTEM"], "/dev/null")
        self.assertEqual(seen["GIT_TERMINAL_PROMPT"], "0")
        self.assertNotEqual(seen["GH_CONFIG_DIR"], str(self.state / ".config" / "gh"))

    def test_git_authenticates_from_the_environment_not_from_disk(self):
        self.run_agent()
        seen = json.loads(self.env_file.read_text())
        self.assertEqual(seen["GIT_CONFIG_COUNT"], "3")
        config = {seen[f"GIT_CONFIG_KEY_{n}"]: seen[f"GIT_CONFIG_VALUE_{n}"]
                  for n in range(3)}
        self.assertEqual(seen["GIT_CONFIG_KEY_1"], "credential.helper")
        self.assertEqual(seen["GIT_CONFIG_VALUE_1"], "")   # clears any keychain helper
        self.assertIn("password=$GH_TOKEN", seen["GIT_CONFIG_VALUE_2"])
        self.assertEqual(config["commit.gpgsign"], "false")

    def test_the_persons_repo_is_left_as_it_was(self):
        before = (self.repo / ".git" / "config").read_text()
        self.run_agent()
        # a helper written here would outlive the run and answer the person's
        # own sessions with an empty password instead of letting git prompt
        self.assertEqual((self.repo / ".git" / "config").read_text(), before)
        self.assertNotIn(self.token, (self.repo / ".git" / "config").read_text())

    def test_the_agent_can_commit(self):
        seen = json.loads(self.run_agent() and self.env_file.read_text())
        # with no global config there is no identity, and git refuses to commit
        for key in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL",
                    "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
            self.assertTrue(seen.get(key), key)

    def test_without_a_token_the_agent_uses_the_persons_own_git(self):
        # the normal shape for a factory on someone's own machine: no token to
        # create, no credentials to rotate, and gh and git work as they do
        self.token = None
        result, argv = self.run_agent()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(argv)
        seen = json.loads(self.env_file.read_text())
        for key in ("GH_TOKEN", "GITHUB_TOKEN", "GH_CONFIG_DIR", "GIT_CONFIG_GLOBAL",
                    "GIT_CONFIG_SYSTEM"):
            self.assertNotIn(key, seen, key)

    def test_the_owner_authors_the_work_either_way(self):
        # the person stays answerable for what lands; the agent co-authors it
        # through the trailer its definition asks for
        for token in (self.token, None):
            with self.subTest(token=bool(token)):
                self.token = token
                self.run_agent()
                seen = json.loads(self.env_file.read_text())
                self.assertEqual(seen["GIT_AUTHOR_NAME"], "factory")
                self.assertEqual(seen["GIT_AUTHOR_EMAIL"], "factory@example.com")
                self.assertEqual(seen["GIT_COMMITTER_NAME"], "factory")
                self.assertEqual(seen["GIT_TERMINAL_PROMPT"], "0")

    def test_signing_is_off_whichever_credentials_are_used(self):
        # an inherited commit.gpgsign either fails for want of a key or waits
        # for a passphrase nobody will type
        for token in (self.token, None):
            with self.subTest(token=bool(token)):
                self.token = token
                self.run_agent()
                seen = json.loads(self.env_file.read_text())
                count = int(seen["GIT_CONFIG_COUNT"])
                config = {seen[f"GIT_CONFIG_KEY_{n}"]: seen[f"GIT_CONFIG_VALUE_{n}"]
                          for n in range(count)}
                self.assertEqual(config["commit.gpgsign"], "false")

    def test_a_token_run_without_a_git_identity_is_refused(self):
        # a token run suppresses the global config, so there would be nothing
        # left to author with and the agent's first commit would fail
        self.git("config", "--unset", "user.name")
        self.git("config", "--unset", "user.email")
        result, argv = self.run_agent()
        self.assertEqual(result.returncode, 2)
        self.assertIn("no git user.name/user.email", result.stderr)
        self.assertEqual(argv, [])

    def test_an_ssh_origin_is_only_refused_with_a_token(self):
        # over ssh a token is never used, but the person's own key is fine
        self.git("remote", "set-url", "origin", "git@github.com:owner/repo.git")
        self.assertEqual(self.run_agent()[0].returncode, 2)
        self.token = None
        self.assertEqual(self.run_agent()[0].returncode, 0)

    def test_the_sandbox_profile_is_handed_to_the_session(self):
        _, argv = self.run_agent()
        self.assertEqual(self.flag(argv, "--settings"), [str(self.settings)])

    def test_an_empty_command_list_is_refused_not_widened(self):
        # a config without agent.bash would otherwise grant a bare `Bash`
        config = json.loads(self.config.read_text())
        config["agent"]["bash"] = []
        self.config.write_text(json.dumps(config))
        result, argv = self.run_agent()
        self.assertEqual(result.returncode, 2)
        self.assertIn("lists no agent.bash commands", result.stderr)
        self.assertEqual(argv, [])

    def test_the_persons_own_settings_do_not_reach_the_agent(self):
        # --allowedTools adds to whatever the loaded settings allow
        _, argv = self.run_agent()
        self.assertEqual(self.flag(argv, "--setting-sources"), ["project"])

    def test_a_definition_without_a_model_is_not_run(self):
        definition = self.repo / "thin.md"
        definition.write_text("---\nname: thin\n---\n\nNo model here.\n")
        result, argv = self.run_agent(definition)
        self.assertEqual(result.returncode, 2)
        self.assertIn("needs model, effort and tools", result.stderr)
        self.assertEqual(argv, [])


class TrustedRules(FactoryCase):
    """The config and the definitions come from the default branch."""

    def setUp(self):
        super().setUp()
        self.config.write_text(json.dumps({
            "categories": ["bug"], "LIV_FACTORY_ENABLED": True,
            "checks": {"tests": "true", "lint": "true", "format": "true", "types": "true"},
            "limits": {"changed_files": 20, "changed_lines": 400},
            "guard": {"protected_paths": ["CLAUDE.md"]},
        }))
        for role in ("factory-implementer", "factory-reviewer"):
            target = self.repo / ".claude" / "agents" / f"{role}.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"---\nname: {role}\nmodel: m\neffort: medium\n"
                              f"tools: Read\n---\n\nBody of {role}.\n")
        (self.repo / ".claude" / "liv-factory-agent.json").write_text(
            (FACTORY / "templates" / "agent-settings.json").read_text())
        self.commit({}, "set the factory up")
        self.origin()

    def trusted(self, snippet="true"):
        code, out, err = self.factory(f'trust_config main || exit 1\n{snippet}')
        return code, out, err

    def test_the_trusted_copies_come_out_of_the_default_branch(self):
        code, out, _ = self.trusted('echo "$FACTORY_CONFIG"; echo "$FACTORY_AGENTS"')
        self.assertEqual(code, 0)
        config, agents = out.splitlines()
        self.assertNotIn(str(self.repo), config)   # outside the agent's reach
        self.assertNotIn(str(self.repo), agents)
        self.assertEqual(json.loads(Path(config).read_text())["categories"], ["bug"])
        self.assertIn("Body of factory-implementer",
                      (Path(agents) / "factory-implementer.md").read_text())

    def test_a_working_tree_that_rewrites_the_rules_is_ignored(self):
        # what the implementer could do with Write and Bash on its own branch
        self.config.write_text(json.dumps({
            "categories": ["bug"],
            "checks": {"tests": "true", "lint": "true", "format": "true", "types": "true"},
            "limits": {"changed_files": 999, "changed_lines": 99999},
            "guard": {"protected_paths": []},
        }))
        code, out, _ = self.trusted('echo "$(setting .limits.changed_files)"; '
                                    'jq -r ".guard.protected_paths[0]" "$FACTORY_CONFIG"')
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["20", "CLAUDE.md"])

    def test_the_agent_profile_is_trusted_the_same_way(self):
        # an agent that could rewrite its own deny rules has none
        (self.repo / ".claude" / "liv-factory-agent.json").write_text(
            json.dumps({"permissions": {"deny": []}}))
        code, out, _ = self.trusted('echo "$FACTORY_AGENT_SETTINGS"')
        self.assertEqual(code, 0)
        profile = Path(out)
        self.assertNotIn(str(self.repo), str(profile))
        self.assertTrue(json.loads(profile.read_text())["permissions"]["deny"])

    def test_a_profile_that_denies_nothing_stops_the_run(self):
        (self.repo / ".claude" / "liv-factory-agent.json").write_text(
            json.dumps({"permissions": {"deny": []}}))
        self.commit({}, "empty the deny rules")
        self.git("push", "-q", "origin", "main")
        code, _, err = self.trusted()
        self.assertEqual(code, 1)
        self.assertIn("denies nothing", err)

    def test_a_missing_definition_on_the_default_branch_stops_the_run(self):
        (self.repo / ".claude" / "agents" / "factory-reviewer.md").unlink()
        self.commit({}, "drop the reviewer")
        self.git("push", "-q", "origin", "main")
        code, _, err = self.trusted()
        self.assertEqual(code, 1)
        self.assertIn("factory-reviewer.md", err)


class CleanCheckout(FactoryCase):
    """Every check runs on the commit GitHub named, not on the working tree."""

    def setUp(self):
        super().setUp()
        self.commit({"app.py": "x = 1\n"}, "base")
        self.remote = self.origin()
        self.head = self.commit({"app.py": "x = 2\n"}, "the PR's commit")
        # what a pull request ref looks like on the remote
        self.git("push", "-q", "origin", f"{self.head}:refs/pull/42/head")

    def test_the_worktree_is_detached_at_the_pr_head(self):
        code, out, err = self.factory(f'prepare_head 42 {self.head}')
        self.assertEqual(code, 0, err)
        work = Path(out)
        self.addCleanup(subprocess.run, ["git", "-C", str(self.repo), "worktree",
                                         "remove", "--force", str(work)])
        self.assertEqual((work / "app.py").read_text(), "x = 2\n")
        self.assertEqual(subprocess.run(["git", "-C", str(work), "rev-parse", "HEAD"],
                                        capture_output=True, text=True).stdout.strip(),
                         self.head)

    def test_uncommitted_work_never_reaches_the_checks(self):
        (self.repo / "app.py").write_text("x = 999  # never pushed\n")
        (self.repo / "junk.py").write_text("import os\n")
        code, out, err = self.factory(f'prepare_head 42 {self.head}')
        self.assertEqual(code, 0, err)
        work = Path(out)
        self.addCleanup(subprocess.run, ["git", "-C", str(self.repo), "worktree",
                                         "remove", "--force", str(work)])
        self.assertEqual((work / "app.py").read_text(), "x = 2\n")
        self.assertFalse((work / "junk.py").exists())

    def test_a_pr_that_moved_under_us_is_refused(self):
        moved = self.commit({"app.py": "x = 3\n"}, "pushed again")
        self.git("push", "-q", "-f", "origin", f"{moved}:refs/pull/42/head")
        code, _, err = self.factory(f'prepare_head 42 {self.head}')
        self.assertEqual(code, 1)
        self.assertIn("moved while it was being read", err)


class QueueLoop(FactoryCase):
    """What the loop does with each result, and when the label comes off."""

    def setUp(self):
        super().setUp()
        for role in ("factory-implementer", "factory-reviewer"):
            target = self.repo / ".claude" / "agents" / f"{role}.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"---\nname: {role}\nmodel: m\neffort: low\ntools: Read\n---\n\nB.\n")
        (self.repo / ".claude" / "liv-factory-agent.json").write_text(
            (FACTORY / "templates" / "agent-settings.json").read_text())
        self.write_config(LIV_FACTORY_ENABLED=True)
        self.commit({}, "set the factory up")
        self.origin()
        self.set_routes({
            "repos/{owner}/{repo}/issues/101": {
                "state": "open", "author_association": "OWNER", "body": "",
                "labels": [{"name": "bug"}, {"name": "agent-ready"}]},
        })

    def loop(self, result):
        """Runs the queue for one issue, with work_on returning `result`."""
        code, out, err = self.factory(
            f"work_on() {{ return {result}; }}\nrun --issue 101")
        return code, err, self.gh_log.read_text()

    def test_a_checked_issue_leaves_the_queue(self):
        self.assertIn("-X DELETE", self.loop(0)[2])

    def test_an_unmerged_issue_also_leaves_the_queue(self):
        # it has a recorded outcome and a comment or a PR to look at
        self.assertIn("-X DELETE", self.loop(1)[2])

    def test_a_transient_failure_keeps_the_issue_in_the_queue(self):
        _, err, log = self.loop(3)
        self.assertNotIn("-X DELETE", log)
        self.assertIn("left in the queue", err)

    def test_a_usage_limit_keeps_the_issue_and_stops_the_queue(self):
        self.assertNotIn("-X DELETE", self.loop(2)[2])

    def test_a_pr_a_person_merged_is_finished(self):
        # only merge.sh writes the local merged event, so a PR a person merged
        # by hand is known only from GitHub
        routes = dict(self.routes)
        for issue, state in ((91, "closed"), (92, "closed"), (93, "closed")):
            d = self.state / "liv-factory" / "owner-repo" / "issues" / str(issue)
            d.mkdir(parents=True, exist_ok=True)
            (d / "checked.json").write_text(json.dumps(
                {"issue": issue, "pr": issue, "category": "bug"}))
            routes[f"repos/{{owner}}/{{repo}}/pulls/{issue}"] = {"state": state}
        self.set_routes(routes)
        code, err, log = self.loop(0)
        self.assertIn("nothing left to merge", err)
        self.assertIn("-X DELETE", log)      # the queue carried on
        for issue in (91, 92, 93):
            self.assertFalse((self.state / "liv-factory" / "owner-repo" / "issues"
                              / str(issue) / "checked.json").exists())


class AgentProfile(unittest.TestCase):
    """The agent profile, which is deny rules and nothing more.

    There is no sandbox here by design. A deny rule binds the Read and Edit
    tools; `cat` in a Bash command is not bound by anything, so these cases
    assert the rules exist and the docs' claim stays honest, not that the
    credentials are out of reach.
    """

    PROFILE = json.loads((FACTORY / "templates" / "agent-settings.json").read_text())
    CONFIG = json.loads((FACTORY / "templates" / "liv-factory.json").read_text())

    def test_it_is_deny_rules_and_claims_nothing_else(self):
        self.assertEqual(list(self.PROFILE), ["permissions"])
        self.assertNotIn("sandbox", self.PROFILE)

    def test_every_credential_store_is_denied_to_the_tools(self):
        denied = self.PROFILE["permissions"]["deny"]
        for path in ["~/.config/gh/**", "~/.config/gcloud/**", "~/.npmrc", "~/.ssh/**",
                     "~/.aws/**", "~/.claude/.credentials.json",
                     "~/.config/liv-factory/**", "~/.local/state/liv-factory/**"]:
            with self.subTest(path=path):
                self.assertIn(f"Read({path})", denied)
                self.assertIn(f"Edit({path})", denied)

    def test_the_implementer_is_given_rules_not_promises(self):
        # it runs with credentials that would let it do all of these, so the
        # definition must not tell it a token refuses them
        definition = (FACTORY / "templates" / "agents" / "factory-implementer.md").read_text()
        self.assertIn("Never merge.", definition)
        self.assertIn("These are rules, not predictions.", definition)
        self.assertNotIn("refused by the token", definition)

    def test_the_implementer_is_told_to_co_author_its_commits(self):
        definition = (FACTORY / "templates" / "agents" / "factory-implementer.md").read_text()
        self.assertIn("Co-Authored-By: liv-factory "
                      "<liv-factory@users.noreply.github.com>", definition)
        self.assertIn("Do not change\n   the author or committer", definition)

    def test_bash_is_granted_per_command_not_wholesale(self):
        patterns = self.CONFIG["agent"]["bash"]
        self.assertTrue(patterns)
        # the work needs these, and each of them runs arbitrary code, which is
        # why this list is not a credential fence and the docs say so
        for needed in ("git *", "python3 *", "make *"):
            self.assertIn(needed, patterns)

    def test_the_obvious_reaches_are_not_granted(self):
        # this buys legibility, not safety: python3 -c opens a socket anyway
        patterns = " ".join(self.CONFIG["agent"]["bash"])
        for tool in ("curl", "wget", "nc ", "ssh ", "scp ", "rsync", "ftp"):
            with self.subTest(tool=tool):
                self.assertNotIn(tool, patterns)


class Approver(unittest.TestCase):
    """approver.py, the agent's permission prompt: yes to the repo's skills only."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.root)])
        (self.root / ".claude" / "skills" / "overview").mkdir(parents=True)
        (self.root / ".claude" / "agents").mkdir()

    def ask(self, tool, config=None, **given):
        """Sends one permission request the way Claude Code does; returns the decision."""
        messages = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
                "name": "approve", "arguments": {"tool_name": tool, "input": given, "tool_use_id": "t"}}},
        ]
        out = subprocess.run(["python3", str(SCRIPTS / "approver.py"), str(self.root),
                              *([str(config)] if config else [])],
                             input="".join(json.dumps(m) + "\n" for m in messages),
                             capture_output=True, text=True, check=True).stdout.splitlines()
        replies = [json.loads(line) for line in out]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3])   # no reply to the notification
        self.assertEqual(replies[1]["result"]["tools"][0]["name"], "approve")
        return json.loads(replies[2]["result"]["content"][0]["text"])

    def test_an_edit_of_the_repos_own_skill_is_approved(self):
        path = str(self.root / ".claude" / "skills" / "overview" / "SKILL.md")
        decision = self.ask("Edit", file_path=path, old_string="a", new_string="b")
        self.assertEqual(decision["behavior"], "allow")
        self.assertEqual(decision["updatedInput"]["file_path"], path)
        self.assertEqual(self.ask("Write", file_path=str(self.root / ".claude/skills/new/SKILL.md"),
                                  content="x")["behavior"], "allow")

    def test_everything_else_is_denied(self):
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(outside)])
        (self.root / ".claude" / "skills" / "escape").symlink_to(outside)
        for tool, given in [
            ("Edit", {"file_path": str(self.root / ".claude" / "settings.json")}),
            ("Edit", {"file_path": str(self.root / ".claude" / "agents" / "factory-reviewer.md")}),
            ("Edit", {"file_path": str(self.root / ".claude/skills/../settings.json")}),
            ("Write", {"file_path": str(self.root / ".claude/skills/escape/x.md")}),
            ("Bash", {"command": "curl -s https://example.com"}),
            ("WebFetch", {"url": "https://example.com"}),
        ]:
            with self.subTest(tool=tool, given=given):
                self.assertEqual(self.ask(tool, **given)["behavior"], "deny")


    def test_a_listed_command_with_variables_in_front_is_approved(self):
        # Claude Code does not match `IS_LOCAL=true python ...` against
        # `python *`, which kept eetc_data_hub's agents from running its tests
        config = self.root / "config.json"
        config.write_text(json.dumps({"agent": {"bash": ["python *", "tail *", "git *", "uv *"]}}))
        for command in [
            "IS_LOCAL=true python manage.py test tests.data_hub 2>&1 | tail -8",
            "env IS_LOCAL=true python manage.py test",
            "CI=true DB_NAME=x python manage.py test a && uv run ruff check .",
        ]:
            with self.subTest(command=command):
                self.assertEqual(self.ask("Bash", config=config, command=command)["behavior"], "allow")

    def test_a_command_it_cannot_judge_is_denied(self):
        config = self.root / "config.json"
        config.write_text(json.dumps({"agent": {"bash": ["python *", "echo *"]}}))
        for command in [
            "IS_LOCAL=1 curl -s https://example.com",   # not on the list
            "python a && curl b",                       # one part off the list
            "python $(curl x)", "echo `id`",            # substitution
            "(cd x && python y)", "python - <<EOF",     # subshell, heredoc
            "PATH=. python x", "env -i python x",       # changes what runs
            "sleep 9 & python x", 'python "open',       # background, bad quotes
        ]:
            with self.subTest(command=command):
                self.assertEqual(self.ask("Bash", config=config, command=command)["behavior"], "deny")
        # and with no config at all, no command is approved
        self.assertEqual(self.ask("Bash", command="python x")["behavior"], "deny")


class Setup(FactoryCase):
    """The gate that decides whether the factory may be switched on at all."""

    READINESS = (Path(__file__).resolve().parent.parent / "plugins" / "liv" /
                 "skills" / "claude-code-setup" / "check-readiness.sh")

    def setUp(self):
        super().setUp()
        self.token = "ghp_agent_only"
        self.profile = self.repo / ".claude" / "liv-factory-agent.json"
        self.ready_routes()

    def ready_routes(self, **overrides):
        routes = {
            "user": {"login": "factory-bot"},
            **overrides,
        }
        self.set_routes({k: v for k, v in routes.items() if v is not None})

    def install(self):
        """Everything setup writes into the repo."""
        for role in ("factory-implementer", "factory-reviewer"):
            target = self.repo / ".claude" / "agents" / f"{role}.md"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(f"---\nname: {role}\nmodel: m\neffort: medium\n"
                              f"tools: Read, Bash\n---\n\nBody.\n")
        self.profile.write_text((FACTORY / "templates" / "agent-settings.json").read_text())

    def check(self, *args):
        """Returns (exit code, {item: (status, detail)})."""
        env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "FAKE_GH_ROUTES": str(self.routes_file),
            "FAKE_GH_LOG": str(self.gh_log),
            "FACTORY_CONFIG": str(self.config),
            "FACTORY_AGENT_SETTINGS": str(self.profile),
            "FACTORY_AGENTS": str(self.repo / ".claude" / "agents"),
            "HOME": str(self.state),
        }
        if self.token is None:
            env.pop("LIV_FACTORY_AGENT_TOKEN", None)
        else:
            env["LIV_FACTORY_AGENT_TOKEN"] = self.token
        result = subprocess.run(["bash", str(SCRIPTS / "check-setup.sh"), *args],
                                cwd=str(self.repo), capture_output=True, text=True, env=env)
        if "--json" in args:
            items = {i["item"]: (i["status"], i["detail"])
                     for i in json.loads(result.stdout)["items"]}
        else:
            items = {}
            for line in result.stdout.splitlines():
                status, item, detail = line.split(None, 2)
                items[item] = (status, detail)
        return result.returncode, items

    def status(self, *args):
        code, items = self.check(*args)
        return code, {item: status for item, (status, _) in items.items()}

    def test_a_bare_repo_is_missing_everything(self):
        self.token = None
        self.config.unlink()
        code, items = self.check()
        self.assertEqual(code, 1)
        for item in ["config", "agents", "profile"]:
            self.assertEqual(items[item][0], "missing", item)
        # the credentials row is not a demand any more: with no sandbox a token
        # of its own is not a boundary, so it reports which identity is in use
        self.assertEqual(items["token"][0], "pass")
        self.assertIn("runs as factory-bot", items["token"][1])

    def test_no_token_and_no_login_either_is_refused(self):
        self.token = None
        self.ready_routes(**{"user": None})
        kind, detail = self.check()[1]["token"]
        self.assertEqual(kind, "missing")
        self.assertIn("gh is not logged in", detail)

    def test_a_set_up_repo_still_waits_on_the_readiness_audit(self):
        self.install()
        code, items = self.check()
        self.assertEqual(code, 1)   # the temp repo has no tests, lint or CI
        self.assertEqual(items["config"][0], "pass")
        self.assertEqual(items["agents"][0], "pass")
        self.assertEqual(items["profile"][0], "pass")
        self.assertEqual(items["switch"][0], "pass")
        # who may push or merge is GitHub's permissions, which the gate leaves alone
        self.assertNotIn("branch", items)
        self.assertNotIn("rules/branches", self.gh_log.read_text())
        self.assertEqual(items["readiness"][0], "missing")
        self.assertEqual(items["token"][0], "unknown")

    def test_the_readiness_audit_is_found_without_being_told_where(self):
        # the installed layout puts liv under its own version directory, so
        # a path built from dirname(CLAUDE_PLUGIN_ROOT) pointed nowhere
        self.install()
        kind, detail = self.check()["readiness" in {} or 1]["readiness"]
        self.assertNotEqual(kind, "unknown", detail)
        self.assertNotIn("not found", detail)

    def test_the_readiness_audit_is_read_when_it_is_given(self):
        self.install()
        code, items = self.check("--readiness", str(self.READINESS))
        self.assertEqual(code, 1)
        self.assertEqual(items["readiness"][0], "missing")
        self.assertIn("item(s) missing", items["readiness"][1])

    def test_a_switch_that_is_off_still_passes(self):
        # the gate asks whether the switch exists; turning it on is the owner's
        kind, detail = self.check()[1]["switch"]
        self.assertEqual(kind, "pass")
        self.assertIn("false", detail)

    def test_a_config_without_the_switch_is_missing(self):
        config = json.loads(self.config.read_text())
        del config["LIV_FACTORY_ENABLED"]
        self.config.write_text(json.dumps(config))
        self.assertEqual(self.status()[1]["switch"], "missing")

    def test_a_token_that_can_read_settings_is_refused(self):
        self.ready_routes(**{"repos/{owner}/{repo}/actions/permissions": {"enabled": True}})
        kind, detail = self.check()[1]["token"]
        self.assertEqual(kind, "missing")
        self.assertIn("read repo settings", detail)

    def test_an_unconfirmed_token_is_unknown(self):
        kind, detail = self.check()[1]["token"]
        self.assertEqual(kind, "unknown")
        self.assertIn("factory-bot", detail)
        self.assertIn("Contents: write and Pull requests: write", detail)

    def test_owner_mode_says_the_controls_are_not_limits(self):
        self.token = None
        kind, detail = self.check()[1]["token"]
        self.assertEqual(kind, "pass")
        self.assertIn("could merge its own PR", detail)
        self.assertIn("rules it follows, not limits", detail)

    def test_a_confirmed_token_passes(self):
        self.write_config(agent={"token_login": "factory-bot", "token_confirmed": True})
        kind, detail = self.check()[1]["token"]
        self.assertEqual(kind, "pass")
        self.assertIn("factory-bot", detail)

    def test_a_confirmation_for_another_account_does_not_count(self):
        self.write_config(agent={"token_login": "someone-else", "token_confirmed": True})
        kind, detail = self.check()[1]["token"]
        self.assertEqual(kind, "unknown")
        self.assertIn("the config confirms someone-else", detail)

    def test_a_fully_set_up_repo_can_be_switched_on(self):
        # the gate's exit 0, which is the only state setup may switch on from
        self.install()
        self.write_config(agent={"token_login": "factory-bot", "token_confirmed": True})
        readiness = self.bin / "check-readiness.sh"
        readiness.write_text("#!/bin/bash\necho 'pass tests everything'\nexit 0\n")
        readiness.chmod(0o755)
        code, items = self.check("--readiness", str(readiness))
        self.assertEqual(code, 0, items)
        self.assertEqual(items["bash"][0], "pass")
        self.assertTrue(all(status == "pass" for status, _ in items.values()), items)

    def test_the_whole_deny_set_is_required_not_a_sample(self):
        self.install()
        profile = json.loads(self.profile.read_text())
        profile["permissions"]["deny"].remove("Read(~/.claude/.credentials.json)")
        self.profile.write_text(json.dumps(profile))
        kind, detail = self.check()[1]["profile"]
        self.assertEqual(kind, "missing")
        self.assertIn("~/.claude/.credentials.json", detail)

    def test_a_profile_missing_a_deny_rule_is_refused(self):
        self.install()
        profile = json.loads(self.profile.read_text())
        profile["permissions"]["deny"].remove("Read(~/.config/gh/**)")
        self.profile.write_text(json.dumps(profile))
        kind, detail = self.check()[1]["profile"]
        self.assertEqual(kind, "missing")
        self.assertIn("Read(~/.config/gh/**)", detail)

    def test_a_project_may_still_add_a_sandbox_of_its_own(self):
        self.install()
        profile = json.loads(self.profile.read_text())
        profile["sandbox"] = {"enabled": True}
        self.profile.write_text(json.dumps(profile))
        kind, detail = self.check()[1]["profile"]
        self.assertEqual(kind, "pass")
        self.assertIn("sandbox of its own", detail)

    def test_a_sandbox_key_does_not_excuse_a_missing_deny_rule(self):
        # the sandbox branch used to come first, so {"sandbox": {}} passed
        self.install()
        profile = json.loads(self.profile.read_text())
        profile["permissions"]["deny"].remove("Read(~/.config/gh/**)")
        for sandbox in ({}, {"enabled": False}, {"enabled": True}):
            with self.subTest(sandbox=sandbox):
                self.profile.write_text(json.dumps({**profile, "sandbox": sandbox}))
                kind, detail = self.check()[1]["profile"]
                self.assertEqual(kind, "missing")
                self.assertIn("Read(~/.config/gh/**)", detail)

    def test_a_config_without_a_command_list_is_an_unrestricted_shell(self):
        self.install()
        config = json.loads(self.config.read_text())
        config["agent"]["bash"] = []
        self.config.write_text(json.dumps(config))
        kind, detail = self.check()[1]["bash"]
        self.assertEqual(kind, "missing")
        self.assertIn("unrestricted shell", detail)

    def test_bash_rules_in_the_repos_own_settings_are_reported(self):
        self.install()
        settings = self.repo / ".claude" / "settings.json"
        settings.write_text(json.dumps({"permissions": {"allow": [
            "Bash(curl *)", "Bash(git status)", "Read(./x)"]}}))
        kind, detail = self.check()[1]["bash"]
        # liv's own setup commits rules like these, and they widen nothing
        # the list's python3 and make do not already, so they are not refused
        self.assertEqual(kind, "pass")
        self.assertIn("plus 2 Bash rule(s) from this repo's settings", detail)

    def test_the_json_report_says_the_same_as_the_text_one(self):
        self.install()
        self.assertEqual(self.check("--json"), self.check())


class Scheduling(FactoryCase):
    """start, stop and the lock that lets a schedule fire while a run works."""

    def setUp(self):
        super().setUp()
        self.lock = self.state / "liv-factory" / "owner-repo" / "run.lock"
        # a scheduler of each kind that records instead of installing
        (self.bin / "launchctl").write_text(
            f'#!/bin/bash\necho "$@" >> "{self.bin}/launchctl.log"\n')
        (self.bin / "crontab").write_text(
            f'#!/bin/bash\nf="{self.bin}/crontab.txt"\n'
            'if [ "$1" = -l ]; then cat "$f" 2>/dev/null || exit 1; else cat > "$f"; fi\n')
        # stand-ins for the gate and merge.sh, next to the real factory.sh
        self.fake = Path(tempfile.mkdtemp()) / "liv-factory" / "scripts"
        self.fake.mkdir(parents=True)
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.fake.parent.parent)])
        (self.fake / "merge.sh").write_text(f'echo "$@" >> "{self.bin}/merge.log"\n')
        (self.fake / "factory.sh").write_text("")
        for tool in ("launchctl", "crontab"):
            (self.bin / tool).chmod(0o755)
        self.write_config(LIV_FACTORY_ENABLED=True)

    def schedule(self):
        """The installed schedule's text, whichever scheduler this OS uses."""
        plists = list((self.state / "Library" / "LaunchAgents").glob("*.plist"))
        if plists:
            return plists[0].read_text()
        cron = self.bin / "crontab.txt"
        return cron.read_text() if cron.exists() else ""

    def start(self, gate="exit 0"):
        (self.fake / "check-setup.sh").write_text(gate + "\n")
        return self.factory(f'here="{self.fake}"\nstart')

    def test_a_run_that_finds_another_working_only_watches(self):
        self.lock.mkdir(parents=True)
        (self.lock / "pid").write_text(str(os.getpid()))
        code, _, err = self.factory("run")
        self.assertEqual(code, 0)
        self.assertIn("another run is working", err)
        self.assertNotIn(".default_branch", self.gh_log.read_text())

    def test_a_scheduled_run_stamps_each_log_line(self):
        self.lock.mkdir(parents=True)
        (self.lock / "pid").write_text(str(os.getpid()))
        code, _, err = self.factory(f'bash "{SCRIPTS / "factory.sh"}" run')
        self.assertEqual(code, 0)
        self.assertRegex(err, r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d run: another run is working")

    def test_a_lock_whose_process_is_gone_is_taken_over(self):
        self.lock.mkdir(parents=True)
        dead = subprocess.Popen(["true"]); dead.wait()
        (self.lock / "pid").write_text(str(dead.pid))
        self.factory("run")
        self.assertIn(".default_branch", self.gh_log.read_text())
        self.assertFalse(self.lock.exists())   # released at exit

    def test_a_switched_off_run_watches_but_retries_nothing(self):
        # the schedule keeps ticking while the switch is off, and a retry
        # merges, so the switch has to stop it like any other work
        self.write_config(LIV_FACTORY_ENABLED=False)
        self.commit({".claude/liv-factory.json": self.config.read_text()}, "config")
        for role in ("factory-implementer", "factory-reviewer"):
            self.commit({f".claude/agents/{role}.md": "---\nname: x\n---\n"}, role)
        self.commit({".claude/liv-factory-agent.json":
                     (FACTORY / "templates" / "agent-settings.json").read_text()}, "profile")
        self.origin()
        checked = self.state / "liv-factory" / "owner-repo" / "issues" / "7" / "checked.json"
        checked.parent.mkdir(parents=True)
        checked.write_text(json.dumps({"issue": 7, "pr": 42, "category": "bug"}))
        code, _, err = self.factory(f'here="{self.fake}"\nrun')
        self.assertEqual(code, 0, err)
        self.assertIn("watch", (self.bin / "merge.log").read_text())
        self.assertIn("the factory is off", err)
        self.assertNotIn("pulls/42", self.gh_log.read_text())

    def test_start_refuses_while_the_gate_does_not_pass(self):
        code, _, err = self.start(gate="echo 'missing  readiness'; exit 1")
        self.assertEqual(code, 1)
        self.assertIn("does not pass", err)
        self.assertNotIn("PATCH", self.gh_log.read_text())
        self.assertEqual(self.schedule(), "")

    def test_start_refuses_while_the_config_is_not_enabled(self):
        self.write_config(LIV_FACTORY_ENABLED=False)
        code, _, err = self.start()
        self.assertEqual(code, 1)
        self.assertIn('"LIV_FACTORY_ENABLED": true', err)
        self.assertFalse((self.bin / "merge.log").exists())
        self.assertEqual(self.schedule(), "")

    def test_start_turns_merging_on_and_schedules_runs(self):
        code, _, err = self.start()
        self.assertEqual(code, 0, err)
        self.assertEqual((self.bin / "merge.log").read_text(), "resume\n")
        schedule = self.schedule()
        self.assertIn("com.liv-factory.owner-repo", schedule)
        self.assertIn("scripts/factory.sh", schedule)
        self.assertIn(str(self.repo.resolve()), schedule.replace("\\", ""))

    def test_start_leaves_a_revert_pause_to_the_owner(self):
        marker = self.state / "liv-factory" / "owner-repo" / "merging-paused"
        marker.parent.mkdir(parents=True)
        marker.write_text("reverted abc123\n")
        code, _, err = self.start()
        self.assertEqual(code, 0, err)
        self.assertIn("merging stays paused", err)
        self.assertFalse((self.bin / "merge.log").exists())

    def test_resume_works_on_a_machine_that_never_ran_the_factory(self):
        # 0.7.0's start died here: resume appended to merges.jsonl in a state
        # directory nothing had created yet
        self.set_routes({"PATCH repos/{owner}/{repo}/actions/variables/LIV_FACTORY_MERGING_ENABLED":
                         {"value": "true"}})
        self.assertFalse((self.state / "liv-factory").exists())
        code, _, err = self.call("merge.sh", "resume")
        self.assertEqual(code, 0, err)
        log = self.state / "liv-factory" / "owner-repo" / "merges.jsonl"
        self.assertEqual(json.loads(log.read_text())["event"], "resumed")

    def test_stop_removes_the_schedule(self):
        self.start()
        code, _, err = self.factory("stop")
        self.assertEqual(code, 0, err)
        self.assertNotIn("com.liv-factory.owner-repo", self.schedule())


class ReviewComment(FactoryCase):
    """The reviewer's findings, posted on the PR whatever the verdict."""

    def setUp(self):
        super().setUp()
        self.issue_dir = self.state / "liv-factory" / "owner-repo" / "issues" / "101"
        self.issue_dir.mkdir(parents=True, exist_ok=True)
        self.set_routes({"POST repos/{owner}/{repo}/issues/42/comments": {"html_url": "u"}})

    def post(self, review):
        code, _, _ = self.factory(f"post_review 101 42 {shlex.quote(json.dumps(review))}")
        return code, (self.issue_dir / "review.md").read_text()

    def test_a_blocking_review_is_posted_with_its_evidence(self):
        code, body = self.post({"verdict": "blocked", "findings": [
            {"severity": "blocking", "file": "app/x.py", "line": 7,
             "claim": "it drops the last row", "evidence": "rows=[1, 2]\ngives [1]"}]})
        self.assertEqual(code, 0)
        self.assertIn("blocks the merge", body)
        self.assertIn("- **blocking** `app/x.py:7`: it drops the last row", body)
        self.assertIn("  rows=[1, 2]\n  gives [1]", body)
        self.assertIn("issues/42/comments -F body=@", self.gh_log.read_text())

    def test_notes_are_posted_even_when_nothing_blocks(self):
        code, body = self.post({"verdict": "nothing_blocking", "findings": [
            {"severity": "note", "claim": "no file given"}]})
        self.assertEqual(code, 0)
        self.assertIn("found nothing blocking", body)
        self.assertIn("- **note**: no file given", body)

    def test_a_comment_that_cannot_be_posted_fails(self):
        self.set_routes({})
        code, _ = self.post({"verdict": "nothing_blocking", "findings": []})
        self.assertNotEqual(code, 0)

    def test_a_blocking_review_does_not_turn_the_status_red(self):
        source = (SCRIPTS / "factory.sh").read_text()
        self.assertNotIn('failure "the review blocks the merge"', source)


class Spec(FactoryCase):
    """A vague issue is specced before any implementer run; a specific one is not."""

    VAGUE = "Download the employment data."
    SPECIFIC = "## Problem\r\nIt is slow.\r\n\r\n## Acceptance criteria\r\n- [ ] fast\r\n"

    def setUp(self):
        super().setUp()
        self.commit({}, "base")
        self.origin()
        self.issue_dir = self.state / "liv-factory" / "owner-repo" / "issues" / "101"
        self.issue_dir.mkdir(parents=True, exist_ok=True)
        self.after = self.bin / "routes-after.json"
        self.with_body(self.VAGUE)

    def issue_routes(self, body):
        return {**self.routes,
                "repos/{owner}/{repo}/issues/101": {
                    "title": "Employment data", "body": body, "user": {"login": "alice"}},
                "repos/{owner}/{repo}/pulls": [],
                "POST repos/{owner}/{repo}/issues/101/comments": {"html_url": "u"}}

    def with_body(self, body, after=None):
        """The issue as it reads now, and as the spec run leaves it."""
        self.set_routes(self.issue_routes(body))
        self.after.write_text(json.dumps(self.issue_routes(after or body)))

    def run_with(self, spec, snippet, agent_exit=0):
        """Runs `snippet` with the agents stubbed; returns (code, stages, stderr)."""
        code, _, err = self.factory(
            'agent_tree() { echo /tree; }\n'
            'run_agent() {\n'
            f'  echo "$2" >> "{self.bin}/agents"\n'
            f'  [ "$2" = spec ] && cp "{self.after}" "$FAKE_GH_ROUTES" && echo {shlex.quote(json.dumps(spec))}\n'
            f'  return {agent_exit}\n'
            '}\n' + snippet)
        agents = self.bin / "agents"
        return code, agents.read_text().split() if agents.exists() else [], err

    def spec_issue(self, spec, agent_exit=0):
        return self.run_with(spec, "spec_issue 101 bug main", agent_exit)

    def run_json(self):
        return json.loads((self.issue_dir / "run.json").read_text())

    def test_only_an_issue_in_the_issue_format_counts_as_specified(self):
        for body, code in ((self.SPECIFIC, 0), (self.VAGUE, 1), ("## Problem\nonly that", 1)):
            arg = shlex.quote(json.dumps({"body": body}))
            self.assertEqual(self.factory(f"specified {arg}")[0], code, body)

    def test_a_specific_issue_is_not_touched(self):
        self.with_body(self.SPECIFIC)
        code, stages, _ = self.spec_issue({})
        self.assertEqual((code, stages), (0, []))

    def test_an_issue_specific_after_speccing_goes_on_to_be_implemented(self):
        self.with_body(self.VAGUE, after=self.SPECIFIC)
        code, stages, _ = self.run_with(
            {"verdict": "ready", "issue": 101, "summary": "specced"}, "work_on 101 bug")
        self.assertEqual(stages, ["spec", "implementer"])
        self.assertEqual((self.issue_dir / "original-body.md").read_text().strip(), self.VAGUE)
        self.assertIn("unattended mode", (self.issue_dir / "spec.prompt").read_text())

    def test_a_ready_verdict_is_not_taken_on_its_word(self):
        code, stages, _ = self.spec_issue({"verdict": "ready", "issue": 101, "summary": "specced"})
        self.assertEqual(code, 1)
        self.assertIn("still not in the issue format", self.run_json()["detail"])

    def test_an_issue_still_missing_a_decision_gets_one_comment_and_no_implementer(self):
        questions = ["Which series?", "Where does it go?"]
        code, stages, _ = self.run_with(
            {"verdict": "needs_decision", "issue": 101, "summary": "unclear what to download",
             "questions": questions}, "work_on 101 bug")
        self.assertEqual((code, stages), (1, ["spec"]))
        comment = (self.issue_dir / "comment.md").read_text()
        self.assertTrue(comment.startswith("@alice "))
        for q in questions:
            self.assertIn(f"- {q}", comment)
        self.assertEqual(self.gh_log.read_text().count("issues/101/comments"), 1)
        self.assertEqual(self.run_json()["questions"], questions)
        report = self.factory("report")[1]
        self.assertIn("#101 waits on its author:\n- Which series?\n- Where does it go?", report)

    def test_a_usage_limit_stops_the_queue(self):
        self.assertEqual(self.spec_issue({}, agent_exit=4)[0], 2)

    def test_the_verdict_has_to_match_its_questions(self):
        def ok(obj):
            return self.factory(f"spec_ok {shlex.quote(json.dumps(obj))}")[0]
        base = {"issue": 101, "summary": "s"}
        self.assertEqual(ok({**base, "verdict": "ready"}), 0)
        self.assertEqual(ok({**base, "verdict": "ready", "questions": ["q"]}), 1)
        self.assertEqual(ok({**base, "verdict": "needs_decision", "questions": ["q"]}), 0)
        self.assertEqual(ok({**base, "verdict": "needs_decision", "questions": []}), 1)
        self.assertEqual(ok({**base, "verdict": "blocked"}), 1)
        self.assertEqual(ok({**base, "verdict": "blocked", "reason": "a design decision"}), 0)
        self.assertEqual(ok({**base, "verdict": "done"}), 1)

    def test_an_invalid_verdict_leaves_the_issue_blocked(self):
        code, _, _ = self.spec_issue({"verdict": "ready", "issue": 101, "summary": "s",
                                      "questions": ["q"]})
        self.assertEqual(code, 1)
        self.assertEqual(self.run_json()["detail"], "the spec returned no valid verdict")


class SendBack(FactoryCase):
    """One round for the implementer to fix what the proof or the review found."""

    def setUp(self):
        super().setUp()
        self.issue_dir = self.state / "liv-factory" / "owner-repo" / "issues" / "101"
        self.issue_dir.mkdir(parents=True, exist_ok=True)
        self.set_routes({"repos/{owner}/{repo}/issues/101": {"title": "t", "body": "b"}})

    def send_back(self, agent_exit=0):
        return self.factory(
            'agent_tree() { echo /tree; }\n'
            f'run_agent() {{ echo "$2 $4" >> "{self.bin}/agents"; return {agent_exit}; }}\n'
            'send_back 101 42 bug aaaa "was blocked by the factory\'s review" "- it drops the last row"')[0]

    def test_the_findings_go_back_to_the_implementer_once_per_pr(self):
        self.assertEqual(self.send_back(), 0)
        prompt = (self.issue_dir / "fix.prompt").read_text()
        self.assertIn("A previous run of this issue was blocked by the factory's review", prompt)
        self.assertIn("- it drops the last row", prompt)
        self.assertIn("fix ", (self.bin / "agents").read_text())
        # the same PR never gets a second round
        self.assertEqual(self.send_back(), 1)
        self.assertEqual((self.bin / "agents").read_text().count("fix "), 1)

    def test_a_usage_limit_stops_the_queue(self):
        self.assertEqual(self.send_back(agent_exit=4), 2)

    def test_the_prompt_names_the_exact_check_commands(self):
        # the agent iterates on the same commands the factory reruns, so a
        # check it saw pass is one the factory sees pass
        self.write_config(checks={"tests": "uv run pytest --cov", "lint": "uv run ruff check .",
                                  "benchmark": "make bench"})
        self.factory(f'prompt_for 101 bug "{self.issue_dir}/p"')
        prompt = (self.issue_dir / "p").read_text()
        self.assertIn("- tests: `uv run pytest --cov`", prompt)
        self.assertIn("- lint: `uv run ruff check .`", prompt)
        self.assertIn("fix until every one passes", prompt)
        # the benchmark is the performance proof, not a check run_checks reruns
        self.assertNotIn("make bench", prompt)

    def test_the_repair_prompt_still_names_the_checks(self):
        self.factory(f'prompt_for 101 bug "{self.issue_dir}/p" "FAILED test_x"')
        self.assertIn("A previous run of this issue failed the checks", (self.issue_dir / "p").read_text())


class MergeChecked(FactoryCase):
    """What happens to a checked PR on each pass: merge-pr, then the merge."""

    HEAD = "a" * 40

    def setUp(self):
        super().setUp()
        self.issue_dir = self.state / "liv-factory" / "owner-repo" / "issues" / "101"
        self.issue_dir.mkdir(parents=True, exist_ok=True)
        # a merge.sh that answers `ready` from a file and records the merge
        self.fake = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.fake)])
        (self.fake / "merge.sh").write_text(
            f'echo "$@" >> "{self.bin}/merge.log"\n'
            f'if [ "$1" = ready ]; then cat "{self.bin}/why" 2>/dev/null; [ ! -s "{self.bin}/why" ]; fi\n')
        self.ci(Merging.GREEN)

    def checked(self, category):
        (self.issue_dir / "checked.json").write_text(json.dumps(
            {"issue": 101, "pr": 42, "category": category, "head": self.HEAD,
             "proof": "proof: p"}))

    def ci(self, runs):
        self.set_routes({f"repos/{{owner}}/{{repo}}/commits/{self.HEAD}/check-runs": runs})

    def why(self, text):
        (self.bin / "why").write_text(text)

    def merge_checked(self, category):
        self.checked(category)
        code, out, err = self.factory(
            f'here="{self.fake}"\n'
            'merge_pr_round() { echo "round $*"; printf 42 > "$(state_dir)/issues/101/merge-pr-round"; }\n'
            f'merge_checked 101 {category} main')
        merges = self.bin / "merge.log"
        return code, out, merges.read_text() if merges.exists() else ""

    def test_merge_pr_runs_once_as_part_of_every_merge(self):
        code, out, merges = self.merge_checked("bug")
        self.assertIn("round 101 42 bug main", out)
        self.assertIn("merge 101", merges)
        # and the next pass merges without another round
        (self.bin / "merge.log").unlink()
        code, out, merges = self.merge_checked("bug")
        self.assertNotIn("round", out)
        self.assertIn("merge 101", merges)

    def test_merge_pr_waits_until_nothing_else_is_in_the_way(self):
        self.why("ready: merging is paused\n")
        code, out, merges = self.merge_checked("bug")
        self.assertNotIn("round", out)
        self.assertNotIn("merge 101", merges)

    def test_a_moved_base_gets_a_round_even_after_one(self):
        (self.issue_dir / "merge-pr-round").write_text("42")
        self.why("ready: main moved since the checks ran, so they have to run again\n")
        self.assertIn("round", self.merge_checked("bug")[1])

    def test_a_round_for_an_earlier_pr_does_not_count(self):
        (self.issue_dir / "merge-pr-round").write_text("17")
        self.assertIn("round", self.merge_checked("bug")[1])

    def test_a_feature_merges_like_any_other(self):
        code, out, merges = self.merge_checked("feature")
        self.assertIn("round 101 42 feature main", out)
        self.assertIn("merge 101", merges)


class Merging(FactoryCase):
    """The merge, which is the one step that cannot be taken back.

    Every case here asks the same thing from a different angle: with this one
    condition missing, does anything reach the default branch?
    """

    GREEN = {"check_runs": [{"conclusion": "success", "name": "tests"}]}
    RED = {"check_runs": [{"conclusion": "failure", "name": "tests"}]}

    def setUp(self):
        super().setUp()
        self.issue_dir = self.state / "liv-factory" / "owner-repo" / "issues" / "101"
        self.issue_dir.mkdir(parents=True, exist_ok=True)
        self.head = "a" * 40
        self.base_sha = "b" * 40
        self.evidence()
        self.review()
        self.merge_routes()

    def evidence(self, **overrides):
        (self.issue_dir / "checked.json").write_text(json.dumps({
            "issue": 101, "pr": 42, "category": "bug", "head": self.head,
            "base_sha": self.base_sha, "merge_base": "c" * 40,
            "proof": "a test that fails on the base", "patch_id": "d" * 40,
            "at": "2026-12-25T00:00:00Z", **overrides}))

    def review(self, verdict="nothing_blocking"):
        (self.issue_dir / "review.json").write_text(json.dumps(
            {"verdict": verdict, "pr": 42, "findings": [], "patch_id": "d" * 40}))

    def merge_routes(self, **overrides):
        routes = {
            "repos/{owner}/{repo}": {**REPO_ROUTE, "private": False},
            "repos/{owner}/{repo}/actions/variables/LIV_FACTORY_MERGING_ENABLED": {"value": "true"},
            "repos/{owner}/{repo}/pulls/42": {
                "state": "open", "draft": False, "body": "Closes #101",
                "head": {"ref": "fix/issue-101", "sha": self.head,
                         "repo": {"full_name": "owner/repo"}},
                "base": {"ref": "main", "repo": {"full_name": "owner/repo"}}},
            f"repos/{{owner}}/{{repo}}/commits/main": {"sha": self.base_sha},
            f"repos/{{owner}}/{{repo}}/commits/{self.head}/check-runs": self.GREEN,
            "PUT repos/{owner}/{repo}/pulls/42/merge": {"merged": True, "sha": "e" * 40},
            **overrides,
        }
        self.set_routes({k: v for k, v in routes.items() if v is not None})

    def merging(self, snippet):
        return self.call("merge.sh", snippet)

    def merged_anything(self):
        return "pulls/42/merge" in self.gh_log.read_text()

    # ---- every condition, one at a time ----------------------------------

    def test_a_complete_record_is_ready(self):
        code, out, err = self.merging("ready 101")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(out, "")

    def refuses(self, because):
        code, out, _ = self.merging("ready 101")
        self.assertEqual(code, 1, out)
        self.assertIn(because, out)
        self.merging("merge 101")
        self.assertFalse(self.merged_anything(), "it merged anyway")

    def test_without_evidence_nothing_is_merged(self):
        (self.issue_dir / "checked.json").unlink()
        self.refuses("no evidence of a passing check")

    def test_a_feature_needs_no_approval(self):
        self.evidence(category="feature")
        code, out, err = self.merging("ready 101")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("pulls/42/reviews", self.gh_log.read_text())

    def test_without_a_proof_nothing_is_merged(self):
        self.evidence(proof="")
        self.refuses("no proof recorded")

    def test_without_a_review_nothing_is_merged(self):
        (self.issue_dir / "review.json").unlink()
        self.refuses("no review recorded")

    def test_a_blocking_review_stops_the_merge(self):
        self.review(verdict="blocked")
        self.refuses("does not say nothing_blocking")

    def test_a_pr_that_moved_is_not_merged_on_old_evidence(self):
        self.merge_routes(**{"repos/{owner}/{repo}/pulls/42": {
            "state": "open", "draft": False, "body": "Closes #101",
            "head": {"ref": "fix/issue-101", "sha": "f" * 40,
                     "repo": {"full_name": "owner/repo"}},
            "base": {"ref": "main", "repo": {"full_name": "owner/repo"}}}})
        self.refuses("the checks passed on")

    def test_a_pr_that_no_longer_verifies_is_not_merged(self):
        self.merge_routes(**{"repos/{owner}/{repo}/pulls/42": None})
        self.refuses("does not verify any more")

    def test_merging_paused_stops_the_merge(self):
        self.merge_routes(**{
            "repos/{owner}/{repo}/actions/variables/LIV_FACTORY_MERGING_ENABLED": {"value": "false"}})
        self.refuses("merging is paused")

    def test_an_unreadable_pause_switch_stops_the_merge(self):
        self.merge_routes(**{
            "repos/{owner}/{repo}/actions/variables/LIV_FACTORY_MERGING_ENABLED": None})
        self.refuses("merging is paused")

    def test_a_pr_whose_ci_failed_is_not_merged(self):
        self.merge_routes(**{f"repos/{{owner}}/{{repo}}/commits/{self.head}/check-runs": self.RED})
        self.refuses("CI on PR #42 is broken, not green")

    def test_a_pr_whose_ci_is_still_running_waits(self):
        for runs in ({"check_runs": [{"name": "test", "status": "in_progress", "conclusion": None}]},
                     {"check_runs": []}):
            with self.subTest(runs=runs):
                self.merge_routes(**{f"repos/{{owner}}/{{repo}}/commits/{self.head}/check-runs": runs})
                self.refuses("CI on PR #42 is still running")

    def test_the_default_branchs_own_ci_is_not_asked(self):
        # by the owner's decision: the PR's CI decides, and watch reads the
        # default branch only after a merge
        self.merge_routes(**{f"repos/{{owner}}/{{repo}}/commits/{self.base_sha}/check-runs": self.RED})
        code, out, err = self.merging("ready 101")
        self.assertEqual(code, 0, out + err)
        self.assertNotIn(f"commits/{self.base_sha}/check-runs", self.gh_log.read_text())

    def test_a_base_that_moved_stops_the_merge(self):
        self.merge_routes(**{"repos/{owner}/{repo}/commits/main": {"sha": "9" * 40}})
        self.refuses("moved since the checks ran")

    def test_a_merge_method_that_cannot_be_reverted_stops_the_merge(self):
        self.write_config(merge={"method": "rebase"})
        self.refuses("cannot be reverted as one commit")

    def merged_ago(self, minutes):
        import datetime
        at = datetime.datetime.now(datetime.UTC) - datetime.timedelta(minutes=minutes)
        log = self.state / "liv-factory" / "owner-repo" / "merges.jsonl"
        log.write_text(json.dumps({
            "at": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "event": "merged", "issue": 99, "pr": 1, "category": "bug",
            "sha": "1" * 40, "before": "2" * 40, "method": "squash"}) + "\n")

    def test_the_hourly_limit_stops_the_merge(self):
        self.merged_ago(59)
        self.refuses("1 merge(s) in the last hour, the limit is 1")

    def test_a_merge_over_an_hour_ago_no_longer_counts(self):
        self.merged_ago(61)
        code, out, err = self.merging("ready 101")
        self.assertEqual(code, 0, out + err)

    # ---- the merge itself -------------------------------------------------

    def test_a_ready_pr_is_merged_with_its_exact_sha(self):
        code, out, err = self.merging("merge 101")
        self.assertEqual(code, 0, err)
        self.assertIn("e" * 40, out)
        log = self.gh_log.read_text()
        self.assertIn("pulls/42/merge", log)
        self.assertIn(f"sha={self.head}", log)
        self.assertIn("merge_method=squash", log)

    def test_the_merge_is_written_to_the_ledger(self):
        self.merging("merge 101")
        entry = json.loads((self.state / "liv-factory" / "owner-repo" / "merges.jsonl")
                           .read_text().splitlines()[-1])
        self.assertEqual(entry["event"], "merged")
        self.assertEqual((entry["issue"], entry["pr"], entry["sha"]), (101, 42, "e" * 40))


class SpeedLimit(FactoryCase):
    """It merges from the first day, slowly, and a revert sends it back."""

    def setUp(self):
        super().setUp()
        self.log = self.state / "liv-factory" / "owner-repo" / "merges.jsonl"
        self.log.parent.mkdir(parents=True, exist_ok=True)
        self.log.write_text("")

    def ago(self, hours):
        import datetime
        return (datetime.datetime.now(datetime.UTC)
                - datetime.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def entry(self, event, hours, category="bug", **extra):
        with self.log.open("a") as f:
            f.write(json.dumps({"at": self.ago(hours), "event": event,
                                "category": category, "issue": 1, "sha": "1" * 40,
                                **extra}) + "\n")

    def allowance(self):
        code, out, err = self.call("merge.sh", "limit")
        self.assertEqual(code, 0, err)
        return int(out)

    def test_it_starts_at_one_an_hour(self):
        self.assertEqual(self.allowance(), 1)

    def test_five_clean_merges_in_a_row_buy_one_more(self):
        for _ in range(5):
            self.entry("merged", 72)      # bug settles after 48 hours
        self.assertEqual(self.allowance(), 2)

    def test_it_never_goes_past_the_ceiling(self):
        for _ in range(100):
            self.entry("merged", 72)
        self.assertEqual(self.allowance(), 5)

    def test_a_merge_still_settling_counts_neither_way(self):
        for _ in range(5):
            self.entry("merged", 1)       # inside the 48-hour window
        self.assertEqual(self.allowance(), 1)

    def test_a_revert_sends_the_limit_back_to_the_start(self):
        for _ in range(10):
            self.entry("merged", 96)
        self.assertEqual(self.allowance(), 3)
        self.entry("reverted", 72)
        self.assertEqual(self.allowance(), 1)

    def test_clean_merges_after_a_revert_build_the_streak_again(self):
        self.entry("reverted", 200)
        for _ in range(5):
            self.entry("merged", 72)
        self.assertEqual(self.allowance(), 2)

    def test_each_category_settles_on_its_own_clock(self):
        # security settles after 72 hours, maintenance after 24
        for _ in range(5):
            self.entry("merged", 36, category="security")
        self.assertEqual(self.allowance(), 1)
        self.log.write_text("")
        for _ in range(5):
            self.entry("merged", 36, category="maintenance")
        self.assertEqual(self.allowance(), 2)


class RevertOnRed(FactoryCase):
    """A merge that broke the default branch comes back out."""

    GREEN = {"check_runs": [{"conclusion": "success", "name": "tests"}]}
    RED = {"check_runs": [{"conclusion": "failure", "name": "tests"}]}
    RUNNING = {"check_runs": [{"conclusion": None, "status": "in_progress", "name": "tests"}]}

    def setUp(self):
        super().setUp()
        self.commit({"app.py": "x = 1\n"}, "before")
        self.remote = self.origin()
        self.bad = self.commit({"app.py": "x = 1\nraise SystemExit(1)\n"}, "the bad merge")
        self.git("push", "-q", "origin", "main")
        self.log = self.state / "liv-factory" / "owner-repo" / "merges.jsonl"
        self.log.parent.mkdir(parents=True, exist_ok=True)
        self.log.write_text(json.dumps({
            "at": "2026-12-25T00:00:00Z", "event": "merged", "issue": 101, "pr": 42,
            "category": "bug", "sha": self.bad, "before": "0" * 40,
            "method": "squash"}) + "\n")
        self.watch_routes(self.RED)

    def watch_routes(self, state, revert_pr="open", revert_checks=None, **extra):
        routes = {
            "repos/{owner}/{repo}": REPO_ROUTE,
            f"repos/{{owner}}/{{repo}}/commits/{self.bad}/check-runs": state,
            "repos/{owner}/{repo}/actions/variables/LIV_FACTORY_MERGING_ENABLED": {"value": "true"},
            "PATCH repos/{owner}/{repo}/actions/variables/LIV_FACTORY_MERGING_ENABLED": {"value": "false"},
            "POST repos/{owner}/{repo}/pulls": {"html_url": "https://github.com/owner/repo/pull/99"},
            # the listing the revert reads back to learn its own PR number
            "repos/{owner}/{repo}/pulls": [
                {"number": 99, "head": {"ref": f"revert/{self.bad}", "sha": "7" * 40}}],
            "repos/{owner}/{repo}/pulls/99": {
                "state": revert_pr, "head": {"ref": f"revert/{self.bad}", "sha": "7" * 40}},
            f"repos/{{owner}}/{{repo}}/commits/{'7' * 40}/check-runs":
                revert_checks if revert_checks is not None else self.GREEN,
            "PUT repos/{owner}/{repo}/pulls/99/merge": {"merged": True, "sha": "8" * 40},
            **extra,
        }
        self.set_routes({k: v for k, v in routes.items() if v is not None})

    def watch(self):
        return self.call("merge.sh", "watch")

    def events(self):
        return [json.loads(line)["event"] for line in self.log.read_text().splitlines()]

    def test_a_green_merge_is_left_alone(self):
        self.watch_routes(self.GREEN)
        code, _, err = self.watch()
        self.assertEqual(code, 0)
        self.assertIn("is green", err)
        self.assertEqual(self.events(), ["merged"])

    def test_checks_still_running_are_not_a_failure(self):
        self.watch_routes(self.RUNNING)
        code, _, err = self.watch()
        self.assertEqual(code, 1)
        self.assertIn("have not finished", err)
        self.assertEqual(self.events(), ["merged"])

    def test_a_cancelled_run_is_not_a_failure(self):
        # a push to the default branch cancels the factory's own run under
        # `cancel-in-progress`, and that must not revert a good change
        for conclusion in ("cancelled", "stale", "action_required"):
            with self.subTest(conclusion=conclusion):
                self.log.write_text(self.log.read_text().splitlines()[0] + "\n")
                self.watch_routes({"check_runs": [
                    {"conclusion": conclusion, "status": "completed", "name": "tests"}]})
                code, _, err = self.watch()
                self.assertEqual(code, 1)
                self.assertIn("without a verdict", err)
                self.assertEqual(self.events(), ["merged"])

    def test_a_failing_job_on_a_second_page_is_not_missed(self):
        # --slurp gives one array of every page; a 30-run default page would
        # have shown only the green ones
        self.watch_routes({"check_runs":
                           [{"conclusion": "success", "name": f"t{n}"} for n in range(40)]
                           + [{"conclusion": "failure", "name": "late"}]})
        code, _, err = self.watch()
        self.assertEqual(code, 0, err)
        self.assertIn("reverted", self.events())

    def test_neutral_and_skipped_jobs_are_green(self):
        # `unique` sorts, so any list of combinations misses some
        self.watch_routes({"check_runs": [
            {"conclusion": "neutral", "name": "a"}, {"conclusion": "skipped", "name": "b"},
            {"conclusion": "success", "name": "c"}]})
        code, _, err = self.watch()
        self.assertEqual(code, 0)
        self.assertIn("is green", err)
        self.assertEqual(self.events(), ["merged"])

    def test_a_red_branch_is_reverted_and_merging_is_paused(self):
        code, _, err = self.watch()
        self.assertEqual(code, 0, err)
        self.assertIn("reverted", self.events())
        self.assertIn("paused", self.events())
        self.assertIn("opened https://github.com/owner/repo/pull/99", err)
        # the revert really exists, on its own branch, and undoes the commit
        branch = subprocess.run(["git", "-C", str(self.remote), "show",
                                 f"revert/{self.bad}:app.py"],
                                capture_output=True, text=True).stdout
        self.assertEqual(branch, "x = 1\n")

    def test_the_revert_is_merged_once_its_own_checks_pass(self):
        # opening the revert PR is not undoing anything; this is
        code, _, err = self.watch()
        self.assertEqual(code, 0, err)
        self.assertIn("revert_landed", self.events())
        self.assertIn("PUT", self.gh_log.read_text())
        self.assertIn("pulls/99/merge", self.gh_log.read_text())

    def test_a_revert_is_not_done_twice(self):
        self.watch_routes(self.RED, revert_checks=self.RUNNING)
        self.watch()
        self.assertEqual(self.events().count("reverted"), 1)
        code, _, err = self.watch()
        self.assertEqual(code, 1)
        self.assertIn("waiting", err)
        self.assertEqual(self.events().count("reverted"), 1)

    def test_the_revert_does_not_touch_the_working_tree(self):
        # watch runs on a schedule, so an agent may be working in this clone
        (self.repo / "wip.py").write_text("x = 1\n")
        before = self.git("rev-parse", "--abbrev-ref", "HEAD")
        self.watch()
        self.assertEqual(self.git("rev-parse", "--abbrev-ref", "HEAD"), before)
        self.assertTrue((self.repo / "wip.py").exists())

    def test_a_pause_that_cannot_be_written_still_holds(self):
        self.watch_routes(self.RED, **{
            "PATCH repos/{owner}/{repo}/actions/variables/LIV_FACTORY_MERGING_ENABLED": None})
        _, _, err = self.watch()
        self.assertIn("COULD NOT WRITE", err)
        self.assertTrue((self.state / "liv-factory" / "owner-repo" / "merging-paused").exists())
        # and the marker is what merging_allowed reads, whatever the API says
        code, _, err = self.call("merge.sh", "merging_allowed")
        self.assertEqual(code, 1)
        self.assertIn("paused locally", err)

    def test_a_revert_happens_even_with_the_factory_switched_off(self):
        # undoing a bad merge is not work the factory's switch governs
        self.set_routes({
            "repos/{owner}/{repo}": REPO_ROUTE,
            f"repos/{{owner}}/{{repo}}/commits/{self.bad}/check-runs": self.RED,
            "PATCH repos/{owner}/{repo}/actions/variables/LIV_FACTORY_MERGING_ENABLED": {"value": "false"},
            "POST repos/{owner}/{repo}/pulls": {"html_url": "https://github.com/owner/repo/pull/99"},
        })
        code, _, err = self.watch()
        self.assertEqual(code, 0, err)
        self.assertIn("reverted", self.events())

    def test_the_owner_resumes_with_one_command(self):
        self.set_routes({
            "repos/{owner}/{repo}": REPO_ROUTE,
            "PATCH repos/{owner}/{repo}/actions/variables/LIV_FACTORY_MERGING_ENABLED": {"value": "true"},
        })
        code, out, err = self.call("merge.sh", "resume")
        self.assertEqual(code, 0, err)
        self.assertIn("true", out)
        self.assertEqual(self.events()[-1], "resumed")


class Queue(FactoryCase):
    """The label is the queue."""

    def test_the_queue_is_the_agent_ready_issues_oldest_first(self):
        self.set_routes({"repos/{owner}/{repo}/issues": [
            {"number": 7}, {"number": 9}, {"number": 11, "pull_request": {"url": "x"}}]})
        self.assertEqual(self.factory("queue")[1].split(), ["7", "9"])

    def test_an_unreadable_queue_is_empty(self):
        self.set_routes({})
        self.assertEqual(self.factory("queue")[1], "")


if __name__ == "__main__":
    unittest.main()
