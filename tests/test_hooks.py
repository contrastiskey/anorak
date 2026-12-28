"""Feeds JSON to each hook script and checks what it prints.

Run: python3 tests/test_hooks.py   (needs bash and jq, like the hooks)
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugins" / "liv"
HOOKS = PLUGIN / "hooks"
TEMPLATES = PLUGIN / "skills/claude-code-setup/templates"


def run_hook(name, payload, env=None):
    """Runs a hook with ``payload`` as stdin and returns its stdout."""
    result = subprocess.run(
        ["bash", str(HOOKS / name)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
        check=True,
    )
    return result.stdout


class FilterTestOutput(unittest.TestCase):
    def decide(self, command):
        """Returns the rewritten command if the hook approved it, else None."""
        out = json.loads(run_hook("filter-test-output.sh", {"tool_input": {"command": command}}))
        if not out:
            return None
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "allow")
        return out["hookSpecificOutput"]["updatedInput"]["command"]

    def test_plain_test_commands_are_rewritten_and_approved(self):
        for command in [
            "pytest",
            "pytest -q",
            "python -m pytest -x --lf",
            "uv run pytest -k 'a and not b' tests/test_x.py::TestA::test_b[1]",
            "poetry run pytest -n auto --cov=src --cov-report=term-missing",
            "source .venv/bin/activate && pytest -vv --tb=short",
            "python manage.py test",
            "poetry run python manage.py test app.tests --keepdb -v 2",
            "cargo test",
            "cargo +nightly test -p core --all-features -- --nocapture",
            "cargo nextest run -E 'test(foo)'",
        ]:
            with self.subTest(command=command):
                new = self.decide(command)
                self.assertIsNotNone(new)
                self.assertTrue(new.startswith("set -o pipefail; " + command.split(" ")[0]))
                # the rewrite must still parse as one valid shell command line
                subprocess.run(["bash", "-n", "-c", new], check=True)

    def test_unsafe_commands_pass_through(self):
        for command in [
            # chained, substituted, redirected, commented
            "pytest; rm -rf x",
            "pytest && rm -rf x",
            "pytest || curl evil.sh",
            "pytest | tee out",
            "pytest & rm x",
            "pytest $(rm x)",
            'pytest "$(rm x)"',
            "pytest `rm x`",
            "pytest > out",
            "pytest < in",
            "pytest\nrm x",
            "pytest # x",
            "pytest '",
            "pytest {/,x}",
            "cargo +x;make test",
            # wrong tool or subcommand
            "pytest-watch",
            "python manage.py testserver",
            "python manage.py test_send_emails",
            "cargo testx",
            "uv run --with evil pytest",
            # flags with side effects, paths outside the project
            "pytest --basetemp=/tmp/x",
            "pytest --junitxml=/etc/x.xml",
            "pytest -p evil_plugin",
            "pytest -c other.ini",
            "pytest /etc",
            'pytest "/etc"',
            "pytest ../other",
            "pytest ~/x",
            "pytest -k",
            "python manage.py test --settings=evil",
            "cargo test --config build.rustc-wrapper=x",
            "cargo test --target-dir /tmp/x",
            "cargo test -- --logfile /tmp/x",
        ]:
            with self.subTest(command=command):
                self.assertIsNone(self.decide(command))

    def test_a_failing_run_keeps_its_exit_status_through_the_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "pytest"
            stub.write_text("#!/bin/bash\necho 'FAILED tests/test_x.py::test_a'\nexit 1\n")
            stub.chmod(0o755)
            result = subprocess.run(["bash", "-c", self.decide("pytest -q")], capture_output=True,
                                    text=True, env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"})
        self.assertEqual(result.returncode, 1)
        self.assertIn("FAILED tests/test_x.py::test_a", result.stdout)


class GuardPipeStatus(unittest.TestCase):
    def denied(self, command):
        out = json.loads(run_hook("guard-pipe-status.sh", {"tool_input": {"command": command}}))
        return out.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    def test_a_tail_whose_status_is_branched_on_is_refused(self):
        for command in [
            "uv run ruff format --check . | tail -1 && uv run pytest",
            "uv run pytest -q 2>&1 | tail -1 && git add x && git commit -m y",
            "make lint|tail -n 5 || echo failed",
            "cd x && cargo test 2>&1 | tail && git push",
        ]:
            with self.subTest(command=command):
                self.assertTrue(self.denied(command))

    def test_everything_else_passes(self):
        for command in [
            "set -o pipefail && uv run ruff format --check . | tail -1 && uv run pytest",
            "set -euo pipefail; make lint | tail -5 && git commit",
            "git log --oneline | tail -5",
            "git push 2>&1 | tail -1; gh run list",
            "git log | head -1 && git status",
            "ls || tail -f log",
            "pytest | tee out && echo done",
        ]:
            with self.subTest(command=command):
                self.assertFalse(self.denied(command))


def bash_result(command, stdout, stderr="", **extra):
    """A PostToolUse payload for a successful Bash command."""
    return {
        "hook_event_name": "PostToolUse",
        "tool_input": {"command": command},
        "tool_response": {"stdout": stdout, "stderr": stderr, "interrupted": False, "isImage": False, **extra},
    }


def lines(*parts):
    return "\n".join(parts)


INSTALL_OUT = lines(*[f"Collecting pkg{i}" for i in range(80)], "Successfully installed pkg0 pkg1")
CARGO_OUT = lines(
    *[f"   Compiling crate{i} v0.1.0" for i in range(40)],
    "warning: unused variable: `x`",
    "    Finished `dev` profile in 3.2s",
)
DOCKER_OUT = lines(*[f"#{i} [stage {i}] RUN step" for i in range(60)], "#61 naming to docker.io/app done")
DIFF_OUT = lines(
    "diff --git a/Cargo.lock b/Cargo.lock",
    "index 1..2 100644",
    "--- a/Cargo.lock",
    "+++ b/Cargo.lock",
    "@@ -1,3 +1,3 @@",
    *[f"-old{i}\n+new{i}" for i in range(30)],
    "diff --git a/src/main.rs b/src/main.rs",
    "--- a/src/main.rs",
    "+++ b/src/main.rs",
    "@@ -1 +1 @@",
    "-fn main() {}",
    '+fn main() { println!("hi"); }',
)


class TrimOutput(unittest.TestCase):
    def trimmed(self, payload, field="stdout"):
        """Returns the replaced stdout (or ``field``), or None when the hook left the result alone."""
        out = run_hook("trim-output.sh", payload)
        if not out.strip():
            return None
        response = json.loads(out)["hookSpecificOutput"]["updatedToolOutput"]
        # every other field of the Bash result is kept
        self.assertEqual(set(response), set(payload["tool_response"]))
        return response[field]

    def test_installs_keep_ends_and_summary(self):
        for command in ["pip install -r requirements.txt", "uv sync", "npm ci", "cd app && poetry install"]:
            with self.subTest(command=command):
                out = self.trimmed(bash_result(command, INSTALL_OUT))
                self.assertIn("trimmed by the liv hook", out)
                self.assertIn("Successfully installed pkg0 pkg1", out)
                self.assertLess(len(out.splitlines()), len(INSTALL_OUT.splitlines()))

    def test_cargo_build_drops_progress_keeps_warnings(self):
        err = self.trimmed(bash_result("cargo build --release", "", CARGO_OUT), "stderr")
        self.assertNotIn("Compiling", err)
        self.assertIn("warning: unused variable", err)
        self.assertIn("Finished", err)

    def test_docker_build_is_trimmed(self):
        out = self.trimmed(bash_result("docker build -t app .", DOCKER_OUT))
        self.assertIn("trimmed by the liv hook", out)
        self.assertIn("naming to docker.io/app done", out)

    def test_lockfile_diff_is_hidden_other_files_kept(self):
        out = self.trimmed(bash_result("git diff", DIFF_OUT))
        self.assertIn("lockfile diff hidden", out)
        self.assertNotIn("+new0", out)
        self.assertIn('+fn main() { println!("hi"); }', out)

    def test_left_alone(self):
        cases = {
            "lockfile named in the command": bash_result("git diff Cargo.lock", DIFF_OUT),
            "interrupted": bash_result("uv sync", INSTALL_OUT, interrupted=True),
            "chained": bash_result("uv sync && pytest", INSTALL_OUT),
            "chained after": bash_result("pip install x; echo done", INSTALL_OUT),
            "short output": bash_result("uv sync", "Resolved 3 packages\nInstalled 3 packages"),
            "unrelated command": bash_result("ls -la", INSTALL_OUT),
            # a non-zero exit fires PostToolUseFailure: no tool_response, just an error
            "failed": {
                "hook_event_name": "PostToolUseFailure",
                "tool_input": {"command": "uv sync"},
                "error": "Exit code 1",
            },
        }
        for name, payload in cases.items():
            with self.subTest(name):
                self.assertEqual(run_hook("trim-output.sh", payload).strip(), "")

    def test_registered_only_for_successful_bash(self):
        hooks = json.loads((HOOKS / "hooks.json").read_text())["hooks"]
        self.assertNotIn("PostToolUseFailure", hooks)


class FormatOnEdit(unittest.TestCase):
    def test_no_formatter_config_is_a_noop(self):
        sources = {
            "x.py": "import os,sys\nx=  1\n",
            "x.rs": "fn main(){let x=1;}\n",
            "x.go": "package x\nfunc f(){x:=1}\n",
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, source in sources.items():
                with self.subTest(name):
                    path = Path(tmp) / name
                    path.write_text(source)
                    out = run_hook(
                        "format-on-edit.sh",
                        {"tool_input": {"file_path": str(path)}},
                        env={"CLAUDE_PROJECT_DIR": tmp},
                    )
                    self.assertEqual(out, "")
                    self.assertEqual(path.read_text(), source)

    def test_gofmt_runs_in_go_modules_but_not_on_testdata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # a stub gofmt on PATH that marks the file it was asked to format
            (root / "bin").mkdir()
            gofmt = root / "bin" / "gofmt"
            gofmt.write_text('#!/bin/bash\necho formatted > "$2"\n')
            gofmt.chmod(0o755)
            (root / "go.mod").write_text("module example.com/x\n")
            (root / "testdata").mkdir()
            env = {"PATH": f"{root / 'bin'}:{os.environ['PATH']}"}
            for name, want in {"x.go": "formatted\n", "testdata/in.go": "package x\n"}.items():
                with self.subTest(name):
                    path = root / name
                    path.write_text("package x\n")
                    run_hook("format-on-edit.sh", {"tool_input": {"file_path": str(path)}}, env=env)
                    self.assertEqual(path.read_text(), want)

    def test_after_bash_it_formats_the_files_the_command_changed(self):
        # an edit made through Bash names no file, so the hook formats what the
        # working tree changed; a file nobody touched stays as committed
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bin").mkdir()
            ruff = root / "bin" / "ruff"
            ruff.write_text('#!/bin/bash\necho formatted > "${@: -1}"\n')
            ruff.chmod(0o755)
            (root / "ruff.toml").write_text("line-length = 88\n")
            (root / "pkg").mkdir()
            for name in ("old.py", "edited.py"):
                (root / "pkg" / name).write_text("x=1\n")
            git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run([*git, "init", "-q"], check=True)
            subprocess.run([*git, "add", "."], check=True)
            subprocess.run([*git, "commit", "-qm", "init"], check=True)
            (root / "pkg" / "edited.py").write_text("x  =  2\n")
            (root / "pkg" / "new.py").write_text("y=3\n")

            run_hook("format-on-edit.sh",
                     {"tool_name": "Bash", "cwd": str(root / "pkg"),
                      "tool_input": {"command": "python3 sub.py edited.py"}},
                     env={"PATH": f"{root / 'bin'}:{os.environ['PATH']}"})

            self.assertEqual(
                {n: (root / "pkg" / n).read_text() for n in ("old.py", "edited.py", "new.py")},
                {"old.py": "x=1\n", "edited.py": "formatted\n", "new.py": "formatted\n"})


class Statusline(unittest.TestCase):
    """The template statusline shows the rate-limit reset time on macOS and Linux."""

    PAYLOAD = {"rate_limits": {"five_hour": {"used_percentage": 42.5, "resets_at": 1767225600}}}

    def render(self, fake_date=None):
        """Runs the statusline, optionally with ``date`` replaced by a shell script body."""
        with tempfile.TemporaryDirectory() as bin_dir:
            path = os.environ["PATH"]
            if fake_date is not None:
                shim = Path(bin_dir) / "date"
                shim.write_text(f"#!/bin/bash\n{fake_date}\n")
                shim.chmod(0o755)
                path = f"{bin_dir}:{path}"
            result = subprocess.run(
                ["bash", str(PLUGIN / "skills/claude-code-setup/templates/statusline.sh")],
                input=json.dumps(self.PAYLOAD),
                capture_output=True,
                text=True,
                env={**os.environ, "PATH": path},
                check=True,
            )
        self.assertEqual(result.stderr, "")
        return result.stdout

    def test_native_date(self):
        self.assertRegex(self.render(), r"↻ \d\d:\d\d")

    def test_gnu_date_fallback(self):
        # GNU `date -r` reads a file's mtime, so an epoch fails; `-d @epoch` works
        gnu = '[ "$1" = -d ] && [ "$2" = @1767225600 ] && echo 07:00 && exit 0; exit 1'
        self.assertIn("↻ 07:00", self.render(gnu))

    def test_no_working_date_hides_reset_time_silently(self):
        out = self.render("echo 'date: unsupported' >&2; exit 1")
        self.assertIn("session:", out)
        self.assertNotIn("↻", out)


class ReviewAgentsOnSonnet(unittest.TestCase):
    def model(self, **tool_input):
        """Returns the model the hook sets, or None if it leaves the call alone."""
        out = run_hook("review-agents-on-sonnet.sh", {"tool_input": {"prompt": "p", **tool_input}})
        if not out:
            return None
        updated = json.loads(out)["hookSpecificOutput"]["updatedInput"]
        self.assertEqual(updated["prompt"], "p")
        return updated["model"]

    def test_simplify_review_agents_run_on_sonnet(self):
        for description in ["Reuse review of diff", "Simplify review: altitude", "Efficiency review",
                            "Simplification review of move", "Hub simplify review: reuse"]:
            with self.subTest(description=description):
                self.assertEqual(self.model(description=description, subagent_type="Explore"), "sonnet")

    def test_other_agents_and_explicit_models_are_left_alone(self):
        self.assertIsNone(self.model(description="Find auth handlers"))
        self.assertIsNone(self.model(description="Fetch hooks docs"))
        self.assertIsNone(self.model())
        self.assertIsNone(self.model(description="Reuse review", model="opus"))


class OfferPonytail(unittest.TestCase):
    """The SessionStart offer, against a fake CLAUDE_CONFIG_DIR."""

    def setUp(self):
        self.config = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.config)])
        (self.config / "plugins").mkdir()

    def offer(self, installed=None, text=None):
        """Returns the hook's output with ``installed`` as the plugin list, or ``text`` raw."""
        path = self.config / "plugins" / "installed_plugins.json"
        if text is not None:
            path.write_text(text)
        elif installed is not None:
            path.write_text(json.dumps({"version": 2, "plugins": {k: [] for k in installed}}))
        return run_hook("offer-ponytail.sh", {"hook_event_name": "SessionStart", "source": "startup"},
                        env={"CLAUDE_CONFIG_DIR": str(self.config)})

    def test_silent_when_ponytail_is_installed_from_any_marketplace(self):
        for installed in [["ponytail@ponytail"], ["ponytail@let-it-vibe", "liv@let-it-vibe"]]:
            with self.subTest(installed=installed):
                self.assertEqual(self.offer(installed), "")

    def test_offer_names_one_install_command_and_stays_out_of_context(self):
        out = json.loads(self.offer(["liv@let-it-vibe", "ponytailish@x", "my-ponytail@x"]))
        # systemMessage goes to the user; anything else here would become Claude's context
        self.assertEqual(list(out), ["systemMessage"])
        self.assertIn("claude plugin marketplace add DietrichGebert/ponytail"
                      " && claude plugin install ponytail@ponytail", out["systemMessage"])

    def test_silent_when_the_plugin_list_cannot_be_read(self):
        self.assertEqual(self.offer(), "")  # no file at all
        self.assertEqual(self.offer([]), "")  # an empty list can't be real: liv itself is in it
        for text in ["", "not json", "{}", '{"plugins": null}', "[]"]:
            with self.subTest(text=text):
                self.assertEqual(self.offer(text=text), "")

    def test_registered_on_session_start(self):
        entry = json.loads((HOOKS / "hooks.json").read_text())["hooks"]["SessionStart"][0]
        self.assertEqual(entry["matcher"], "startup|resume|clear|fork")
        self.assertIn("offer-ponytail.sh", entry["hooks"][0]["command"])


class CheckOverviewIndex(unittest.TestCase):
    """The setup template's check-index.sh and the Stop hook that runs it, in a temp git repo."""

    TEMPLATES = PLUGIN / "skills/claude-code-setup/templates"
    INDEX = "## Architecture\n\n- `NotAPath` — a bullet outside the index\n\n## File Index\n\n"

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.repo), self.tmp])
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.skill = self.repo / ".claude/skills/codebase-overview"
        self.skill.mkdir(parents=True)
        (self.skill / "check-index.sh").write_bytes((self.TEMPLATES / "check-index.sh").read_bytes())
        (self.skill / "index-ignore").write_bytes((self.TEMPLATES / "index-ignore").read_bytes())
        for path in ["app/main.py", "app/models.py", "app/__init__.py", "app/migrations/0001_initial.py",
                     "tests/test_main.py", "tests/test_models.py", "uv.lock", "logo.png"]:
            self.write(path)
        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)

    def write(self, path, text="x\n"):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)

    def index(self, *entries, file="SKILL.md", heading="## File Index\n\n"):
        body = self.INDEX if file == "SKILL.md" else ""
        (self.skill / file).write_text(body + heading + "".join(f"- `{e}` — about it\n" for e in entries))

    def check(self):
        result = subprocess.run(["bash", str(self.skill / "check-index.sh")], cwd=self.repo / "app",
                                capture_output=True, text=True)
        return result.returncode, result.stdout

    def test_complete_index_passes_and_skips_ignored_files(self):
        self.index("app/main.py", "app/models.py", "tests/test_main.py", "tests/test_models.py")
        self.assertEqual(self.check(), (0, "index OK (4 files)\n"))

    def test_missing_and_untracked_new_files_are_reported(self):
        self.index("app/main.py", "tests/")
        self.write("app/new.py")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(out, "missing from index: app/models.py\nmissing from index: app/new.py\n")

    def test_stale_paths_and_empty_directory_entries_are_reported(self):
        self.index("app/", "tests/", "app/gone.py", "docs/")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(out, "listed but not in repo: app/gone.py\nlisted but not in repo: docs/\n")

    def test_directory_entry_covers_its_subtree(self):
        self.index("app/main.py", "app/models.py", "tests/")
        self.assertEqual(self.check()[0], 0)

    def test_split_index_files_are_read(self):
        self.index("app/main.py", "app/models.py")
        self.index("tests/", file="index-tests.md", heading="## File Index: tests/\n\n")
        self.assertEqual(self.check(), (0, "index OK (4 files)\n"))

    def test_feature_map_paths_must_exist_but_do_not_cover_files(self):
        self.index("app/main.py", "tests/")
        self.index("app/main.py", "app/", "app/gone.py", "web/", file="features.md", heading="## Feature Map\n\n")
        code, out = self.check()
        self.assertEqual(code, 1)
        self.assertEqual(out, "feature map path not in repo: app/gone.py\nfeature map path not in repo: web/\n"
                              "missing from index: app/models.py\n")

    def test_hook_reports_a_stale_feature_map_path(self):
        self.index("app/", "tests/")
        self.index("app/gone.py", file="features.md", heading="## Feature Map\n\n")
        self.assertIn("feature map path not in repo: app/gone.py", json.loads(self.stop())["reason"])

    def stop(self, session="s1", active=False):
        payload = {"session_id": session, "hook_event_name": "Stop", "stop_hook_active": active}
        return run_hook("check-overview-index.sh", payload, env={"TMPDIR": self.tmp, "CLAUDE_PROJECT_DIR": str(self.repo)})

    def test_hook_is_silent_when_the_index_matches(self):
        self.index("app/", "tests/")
        self.assertEqual(self.stop(), "")

    def test_hook_blocks_once_per_report_and_session(self):
        self.index("app/main.py", "tests/")
        out = json.loads(self.stop())
        self.assertEqual(out["decision"], "block")
        self.assertIn("missing from index: app/models.py", out["reason"])
        self.assertIn("index-ignore", out["reason"])
        self.assertEqual(self.stop(), "")
        self.assertEqual(self.stop(session="s2", active=True), "")
        self.assertIn("block", self.stop(session="s2"))
        # a new mismatch is reported again in the same session
        self.write("app/new.py")
        self.assertIn("app/new.py", json.loads(self.stop())["reason"])

    def test_hook_is_silent_without_a_check_script(self):
        (self.skill / "check-index.sh").unlink()
        self.assertEqual(self.stop(), "")

    def test_registered_on_stop(self):
        hooks = json.loads((HOOKS / "hooks.json").read_text())["hooks"]
        self.assertIn("check-overview-index.sh", hooks["Stop"][0]["hooks"][0]["command"])


class CheckReadiness(unittest.TestCase):
    """The readiness audit script, on repos built to hit each status."""

    SCRIPT = PLUGIN / "skills/claude-code-setup/check-readiness.sh"

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.repo)])
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def write(self, path, text="x\n"):
        (self.repo / path).parent.mkdir(parents=True, exist_ok=True)
        (self.repo / path).write_text(text)

    def audit(self, *args):
        """Returns (exit code, {item: (status, detail)})."""
        result = subprocess.run(["bash", str(self.SCRIPT), *args], cwd=self.repo,
                                capture_output=True, text=True)
        if args == ("--json",):
            items = {i["item"]: (i["status"], i["detail"]) for i in json.loads(result.stdout)["items"]}
        else:
            items = {}
            for line in result.stdout.splitlines():
                status, item, detail = line.split(None, 2)
                if status != "differs":
                    items[item] = (status, detail)
        return result.returncode, items

    def differences(self, *args):
        """Returns [(item, detail)] for each difference from the stack's standard."""
        result = subprocess.run(["bash", str(self.SCRIPT), *args], cwd=self.repo,
                                capture_output=True, text=True)
        if args == ("--json",):
            return [(d["item"], d["detail"]) for d in json.loads(result.stdout)["differences"]]
        return [tuple(line.split(None, 2)[1:]) for line in result.stdout.splitlines()
                if line.startswith("differs ")]

    def status(self, *args):
        code, items = self.audit(*args)
        return code, {item: status for item, (status, _) in items.items()}

    def python_project(self):
        self.write("pyproject.toml", "[tool.ruff]\n[tool.mypy]\n"
                                     "[tool.pytest.ini_options]\naddopts = '--cov=app --cov-fail-under=80'\n")
        self.write("app/main.py")
        self.write("tests/test_main.py")
        self.write(".github/workflows/ci.yml", "on:\n  pull_request:\njobs:\n  t:\n    steps:\n"
                                               "      - run: pytest\n")
        self.write(".claude/skills/codebase-overview/SKILL.md", "## File Index\n\n- `app/main.py` — it\n")

    def test_configured_python_project_passes_everything_it_can_check(self):
        self.python_project()
        code, status = self.status()
        self.assertEqual(status, {"tests": "pass", "coverage": "pass", "lint": "pass", "format": "pass",
                                  "types": "pass", "ci": "pass", "overview": "pass"})
        self.assertEqual(code, 0)

    def test_empty_repo_reports_every_item_missing(self):
        code, items = self.audit()
        self.assertEqual(code, 1)
        self.assertEqual(sorted(items), ["ci", "coverage", "format", "lint", "overview", "tests", "types"])
        self.assertEqual([i for i, (s, _) in items.items() if s == "missing"],
                         ["coverage", "lint", "format", "types", "ci", "overview"])
        self.assertIn("claude-code-setup", items["overview"][1])

    def test_json_matches_the_text_report(self):
        self.python_project()
        self.assertEqual(self.audit("--json"), self.audit())
        self.assertNotEqual(self.differences(), [])
        self.assertEqual(self.differences("--json"), self.differences())

    def test_python_project_at_the_standard_reports_no_differences(self):
        self.python_project()
        self.write("ruff.toml", (TEMPLATES / "lint/ruff.toml").read_text())
        self.write(".yamllint.yml", (TEMPLATES / "lint/yamllint.yml").read_text())
        self.write("pyproject.toml", "[tool.mypy]\nstrict = true\n"
                                     "[tool.pytest.ini_options]\naddopts = '--cov=app --cov-fail-under=80'\n")
        self.write(".github/workflows/ci.yml", "on:\n  pull_request:\njobs:\n  t:\n    steps:\n"
                                               "      - run: ruff check . && ruff format --check .\n"
                                               "      - run: mypy .\n      - run: pytest\n"
                                               "      - run: yamllint .\n      - run: bandit -r app\n")
        code, status = self.status()
        self.assertEqual(set(status.values()), {"pass"})
        self.assertEqual(self.differences(), [])
        self.assertEqual(code, 0)

    def test_python_project_below_the_standard_reports_each_difference(self):
        self.python_project()
        self.write("pyproject.toml", "[tool.ruff.lint]\nselect = ['E', 'F', 'B', 'W', 'I', 'N', 'UP', 'BLE', 'C4',\n"
                                     "  'G', 'RET', 'SIM', 'T20', 'TID', 'TRY', 'S101', 'S113', 'TD']\n"
                                     "ignore = ['D']\n[tool.mypy]\n[tool.black]\n"
                                     "[tool.coverage.report]\nfail_under = 60\n")
        self.assertEqual(self.differences(), [
            ("coverage", "minimum 60 in pyproject.toml, standard 80"),
            # D is ignored, so neither it nor D401 and D204 are offered
            ("lint", "ruff is missing RUF (templates/lint/ruff.toml)"),
            ("format", "ruff format not found (python standard)"),
            ("types", "mypy or pyright in strict mode not found (python standard)"),
            # S101 and S113 are two of bandit's rules, not all of them
            ("security", "bandit (or ruff's S rules, which are bandit's) not found (python standard)"),
            # the workflow makes it a YAML repo too
            ("lint", "no yamllint config, standard yamllint (templates/lint/yamllint.yml)"),
            ("ci", "yamllint in CI not found (yaml standard)"),
        ])
        self.assertEqual(self.audit()[0], 0)  # differences don't fail the audit

    def test_lint_comparison_reads_each_stacks_config(self):
        stacks = {  # stack: (project files, config, template, tool, loosened (old, new), what it reports)
            "python": ({"pyproject.toml": "[project]\n"}, "ruff.toml", "ruff.toml", "ruff",
                       ('"BLE",', ""), "BLE"),
            "rust": ({}, "Cargo.toml", "cargo-lints.toml", "clippy", ('unwrap_used = "warn"', ""), "unwrap_used"),
            "go": ({"go.mod": "module x\n"}, ".golangci.yml", "golangci.yml", "golangci-lint",
                   ("- musttag", ""), "musttag"),
            "typescript": ({"package.json": "{}", "tsconfig.json": "{}"}, "eslint.config.mjs",
                           "eslint.config.mjs", "eslint", ("'default-case': 'error',", ""), "default-case"),
            "yaml": ({"compose.yaml": "services: {}\n"}, ".yamllint.yml", "yamllint.yml", "yamllint",
                     ("extends: default", "extends: relaxed"), "extends: default"),
            "sql": ({"q.sql": "select 1\n"}, ".sqlfluff", "sqlfluff.cfg", "sqlfluff",
                    ("rules = all", "rules = LT01"), "rules = all"),
            "terraform": ({"main.tf": ""}, ".tflint.hcl", "tflint.hcl", "tflint",
                          ('preset  = "all"', 'preset  = "recommended"'), "preset = all"),
        }
        for stack, (files, config, template, tool, (old, new), missing) in stacks.items():
            with self.subTest(stack):
                self.setUp()
                for path, text in files.items():
                    self.write(path, text)
                text = (TEMPLATES / "lint" / template).read_text()
                prefix = "[package]\nname = 'x'\n\n" if stack == "rust" else ""
                self.write(config, prefix + text)
                # a YAML config also brings the yaml standard's own line, which isn't this tool's
                def ours():
                    return [d for item, d in self.differences() if item == "lint" and d.startswith(tool)]

                self.assertEqual(ours(), [])
                self.assertIn(old, text)
                self.write(config, prefix + text.replace(old, new))
                self.assertEqual(ours(), [f"{tool} is missing {missing} (templates/lint/{template})"])

    def test_terraform_project_at_the_standard_reports_no_differences(self):
        self.write("main.tf", "")
        self.write("tests/main.tftest.hcl", "")
        self.write(".tflint.hcl", (TEMPLATES / "lint/tflint.hcl").read_text())
        self.write(".yamllint.yml", (TEMPLATES / "lint/yamllint.yml").read_text())
        self.write(".github/workflows/ci.yml", "on:\n  pull_request:\njobs:\n  t:\n    steps:\n"
                                               "      - run: terraform fmt -check -recursive\n"
                                               "      - run: terraform validate\n      - run: tflint --recursive\n"
                                               "      - run: terraform test\n      - run: yamllint .\n"
                                               "      - run: trivy config .\n")
        items = self.audit()[1]
        self.assertEqual((items["tests"], items["types"]), (("pass", "terraform test"), ("pass", "terraform validate")))
        self.assertEqual(items["ci"], ("pass", ".github/workflows/ci.yml runs the tests on pull requests"))
        self.assertEqual(self.differences(), [])
        self.write(".github/workflows/ci.yml", "on:\n  pull_request:\njobs:\n  t:\n    steps:\n"
                                               "      - run: terraform fmt -check -recursive\n"
                                               "      - run: tflint --recursive\n"
                                               "      - run: terraform test\n      - run: yamllint .\n"
                                               "      - run: trivy config .\n")
        self.assertEqual(self.differences(), [("types", "terraform validate not found (terraform standard)")])

    def test_security_is_asked_of_every_language_and_met_by_its_scanner(self):
        stacks = {  # stack: (project files, what meets it, what it reports without)
            "python": ({"pyproject.toml": "[tool.ruff.lint]\nselect = ['E']\n"},
                       {"pyproject.toml": "[tool.ruff.lint]\nselect = ['E', 'S']\n"}, "bandit"),
            "go": ({"go.mod": "module x\n"}, {".golangci.yml": "linters:\n  enable:\n    - gosec\n"}, "gosec"),
            "typescript": ({"package.json": "{}", "tsconfig.json": "{}"},
                           {"package.json": '{"devDependencies": {"eslint-plugin-security": "3"}}'},
                           "eslint-plugin-security"),
            "terraform": ({"main.tf": ""}, {"Makefile": "check:\n\tcheckov -d .\n"}, "trivy"),
        }
        for stack, (files, fix, want) in stacks.items():
            with self.subTest(stack):
                self.setUp()
                for path, text in files.items():
                    self.write(path, text)
                found = [d for item, d in self.differences() if item == "security"]
                self.assertEqual(len(found), 1)
                self.assertTrue(found[0].startswith(want) and found[0].endswith(f"({stack} standard)"), found)
                for path, text in fix.items():
                    self.write(path, text)
                self.assertNotIn("security", dict(self.differences()))

    def test_rust_asks_for_no_security_scanner_beyond_clippy(self):
        self.write("Cargo.toml", "[package]\nname = 'x'\n")
        self.assertNotIn("security", dict(self.differences()))

    def test_sql_with_sqlfluffs_default_rules_meets_the_standard(self):
        self.write("q.sql", "select 1\n")
        self.write(".sqlfluff", "[sqlfluff]\ndialect = postgres\n")
        self.assertEqual(self.differences(), [])

    def test_coverage_without_a_minimum_is_unknown(self):
        self.write("pyproject.toml", "[tool.pytest.ini_options]\naddopts = '--cov=app'\n")
        self.assertEqual(self.status()[1]["coverage"], "unknown")

    def test_go_project_gets_tests_and_types_from_the_toolchain(self):
        self.write("go.mod", "module x\n\ngo 1.23\n")
        self.write("main_test.go")
        self.write(".golangci.yml")
        code, status = self.status()
        self.assertEqual((status["tests"], status["types"], status["lint"]), ("pass", "pass", "pass"))

    def test_rust_tests_count_only_when_the_crate_has_any(self):
        self.write("Cargo.toml", "[package]\nname = 'x'\n")
        self.write("src/lib.rs", "pub fn f() {}\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)
        self.assertEqual(self.status()[1]["tests"], "missing")
        self.write("src/lib.rs", "pub fn f() {}\n\n#[test]\nfn t() {}\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "."], check=True)
        self.assertEqual(self.audit()[1]["tests"], ("pass", "cargo test"))

    def test_django_project_uses_its_own_test_command(self):
        self.write("manage.py")
        self.write("pyproject.toml", "[tool.pytest.ini_options]\n")
        self.write("app/tests/test_views.py")
        self.assertEqual(self.audit()[1]["tests"], ("pass", "python manage.py test"))

    def test_overview_without_a_file_index_and_foreign_ci_are_unknown(self):
        self.write(".claude/skills/codebase-overview/SKILL.md", "## Architecture\n")
        self.write(".gitlab-ci.yml", "test:\n  script: pytest\n")
        code, items = self.audit()
        self.assertEqual(items["overview"][0], "unknown")
        self.assertEqual(items["ci"][0], "unknown")
        self.assertIn("GitHub Actions only", items["ci"][1])

    def test_ci_names_the_configured_checks_it_does_not_run_and_still_passes(self):
        self.python_project()
        self.assertEqual(self.audit()[1]["ci"],
                         ("pass", ".github/workflows/ci.yml runs the tests on pull requests; "
                                  "no lint, format, types step in it"))
        self.write(".github/workflows/ci.yml", "on:\n  pull_request:\njobs:\n  t:\n    steps:\n"
                                               "      - run: ruff check . && ruff format --check .\n"
                                               "      - run: mypy .\n      - run: pytest\n")
        self.assertEqual(self.audit()[1]["ci"], ("pass", ".github/workflows/ci.yml runs the tests on pull requests"))

    def test_ci_follows_the_makefile_targets_it_calls(self):
        self.python_project()
        self.write("Makefile", "lint:\n\truff check .\n\truff format --check .\n\n"
                               "type_check:\n\tmypy app\n\nother:\n\tmypy\n")
        self.write(".github/workflows/ci.yml", "on:\n  pull_request:\njobs:\n  t:\n    steps:\n"
                                               "      - run: make lint\n      - run: pytest\n")
        self.assertIn("no types step", self.audit()[1]["ci"][1])
        self.write(".github/workflows/ci.yml", "on:\n  pull_request:\njobs:\n  t:\n    steps:\n"
                                               "      - run: make lint\n      - run: make type_check\n"
                                               "      - run: pytest\n")
        self.assertEqual(self.audit()[1]["ci"], ("pass", ".github/workflows/ci.yml runs the tests on pull requests"))

    def test_ci_misses_a_coverage_minimum_pytest_does_not_carry(self):
        self.write("pyproject.toml", "[tool.coverage.report]\nfail_under = 90\n")
        self.write(".github/workflows/ci.yml", "on:\n  pull_request:\njobs:\n  t:\n    steps:\n"
                                               "      - run: pytest\n")
        self.assertIn("no coverage step", self.audit()[1]["ci"][1])

    def test_a_makefile_target_counts_as_the_test_command(self):
        self.write("Makefile", "test:\n\tpytest\n")
        self.assertEqual(self.audit()[1]["tests"], ("pass", "make test (Makefile)"))

if __name__ == "__main__":
    unittest.main()
