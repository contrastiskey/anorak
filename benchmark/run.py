#!/usr/bin/env python3
"""Runs the anorak plugin benchmark on the Wagtail codebase.

Each run takes Wagtail with 7 recently merged PRs removed (upstream/*.patch) and asks
headless Claude Code to make those changes again, one request at a time
(requests/NN-*.md), each in a fresh session, as a developer clears context between
tasks (--long-session keeps one session for all of them). The "plugin" arm first runs /anorak:claude-code-setup on the
repo, in a session of its own, and works with the anorak plugin; the "baseline" arm
gets neither. After each request the project is snapshotted as git tag mNN, which
score.py tests and measures offline.

  python3 benchmark/run.py --runs 3                     # runs 1-3 of both arms, pairs side by side
  python3 benchmark/run.py --runs 2-2 --arm plugin      # only run 2 of one arm
  python3 benchmark/run.py --runs 1 --requests 1    # smoke test: setup and request 1

Re-run the same command to resume runs that stopped (usage limit, crash, Ctrl-C).
Needs claude, git, uv and tar on PATH, and network access to GitHub and PyPI.
"""

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

BENCH = Path(__file__).resolve().parent
REPO = BENCH.parent
REQUESTS = BENCH / "requests"
PATCHES = BENCH / "upstream"
UPSTREAM_URL = "https://github.com/wagtail/wagtail.git"
UPSTREAM_SHA = "57f63027644fff99a1a2b4fb8116a80e851a84a6"  # main on 2026-10-23
# The PRs the requests ask for again, in request order (and upstream merge order).
PRS = [14626, 14684, 14710, 14731, 14460, 14740, 14676]
PYTHON = "3.13"
# Setup and work both run on Opus, the model used for real development.
MODEL = "opus"
PLUGIN_CACHE = Path.home() / ".claude" / "plugins" / "cache"
# anorak only recommends ponytail, but the plugin arm is the whole recommended setup.
COMPANIONS = ("ponytail/ponytail",)
SETUP_PROMPT = "/anorak:claude-code-setup"
# Left out of the plugin arm after setup: both arms get the same permissions and
# sandbox from the runner. The runner also skips the status line: it is display only.
SETUP_DROPPED = (".claude/settings.json", ".claude/settings.local.json")
# The setup skill proposes, then asks; this is the same answer in every run.
APPROVE = (
    "Yes, write the files. For every open question, take your recommended or default "
    "choice. Skip the status line in ~/.claude. Branching: only commit or branch when I ask."
)
NUDGE = (
    "Continue and finish the current request completely. Nobody can answer "
    "questions in this session, so decide for yourself."
)
LIMIT = re.compile(r"usage limit|rate limit|hit your .*limit|limit reached", re.I)
GIT = ["git", "-c", "user.name=bench", "-c", "user.email=bench@localhost"]
GIT += ["-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]

STOP = threading.Event()
RUNNING = set()  # claude calls in flight, killed on Ctrl-C


def settings(runs_dir):
    """Identical for both arms; only the plugin differs. Bash writes stay in the
    project, and no tool reads credentials, this repo (requests, patches, hidden test
    list) or the upstream clone, which holds the answers."""
    hidden = [str(REPO), str(runs_dir / "upstream")]
    return {
        "permissions": {
            "deny": [f"{tool}(/{path}/**)" for path in hidden for tool in ("Read", "Edit")]
        },
        "sandbox": {
            "enabled": True,
            "autoAllowBashIfSandboxed": True,
            "allowUnsandboxedCommands": False,
            "filesystem": {
                "denyRead": [
                    "~/.ssh",
                    "~/.aws",
                    "~/.gnupg",
                    "~/.netrc",
                    "~/.pypirc",
                    "~/.docker/config.json",
                    "~/.config/gh",
                    "~/.kube",
                    *hidden,
                ]
            },
            "network": {
                "allowLocalBinding": True,
                "allowedDomains": ["pypi.org", "files.pythonhosted.org"],
            },
        },
    }


def flags(runs_dir):
    return [
        "--output-format", "stream-json", "--verbose", "--include-hook-events",
        # no user settings (so none of your own plugins) and no MCP servers
        "--setting-sources", "project,local", "--strict-mcp-config",
        "--permission-mode", "bypassPermissions", "--permission-prompts", "none",
        # unattended: nobody can answer a question or approve a plan; and no web,
        # where the upstream answers are a search away
        "--disallowed-tools", "AskUserQuestion,EnterPlanMode,ExitPlanMode,WebFetch,WebSearch",
        "--settings", json.dumps(settings(runs_dir)),
    ]  # fmt: skip


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def say(run, message):
    print(f"[{datetime.now():%H:%M:%S}] {run}: {message}", flush=True)


def sh(*cmd, cwd=None):
    done = subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True)
    return done.stdout.strip()


def clean_env():
    """Your environment minus what would change Claude Code's behaviour: CLAUDE_* from
    a parent session (its effort level, for one) and an activated virtualenv."""
    keep = ("HOME", "USER", "LOGNAME", "SHELL", "TERM", "TMPDIR", "LANG", "LC_ALL", "PATH")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    venv = os.environ.get("VIRTUAL_ENV")
    if venv:
        paths = env["PATH"].split(os.pathsep)
        env["PATH"] = os.pathsep.join(p for p in paths if not p.startswith(venv))
    return env | {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "DISABLE_AUTOUPDATER": "1"}


def snapshot(workspace, message, tag):
    sh(*GIT, "add", "-A", cwd=workspace)
    sh(*GIT, "commit", "-q", "--allow-empty", "--no-verify", "-m", message, cwd=workspace)
    sh(*GIT, "tag", "-f", tag, cwd=workspace)


def extract(repo, rev, dest, *paths):
    """Writes the files of a revision (all, or just `paths`) into dest."""
    archive = subprocess.run(["git", "archive", rev, *paths], cwd=repo, capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(dest)], input=archive.stdout, check=True)


def upstream(runs_dir):
    """A clone of Wagtail with the PRs removed one at a time, newest first. Tag ref-K
    is the code after the first K requests' PRs: ref-7 is upstream, ref-0 the
    starting point (also without those PRs' release notes)."""
    repo = runs_dir / "upstream"
    if (repo / ".git").exists() and subprocess.run(
        ["git", "rev-parse", "-q", "--verify", "ref-0"], cwd=repo, capture_output=True
    ).returncode == 0:
        return repo
    shutil.rmtree(repo, ignore_errors=True)
    runs_dir.mkdir(parents=True, exist_ok=True)
    sh("git", "clone", "-q", "--filter=blob:none", "--no-checkout", UPSTREAM_URL, str(repo))
    sh(*GIT, "checkout", "-q", "-B", "bench", UPSTREAM_SHA, cwd=repo)
    sh(*GIT, "tag", "-f", f"ref-{len(PRS)}", cwd=repo)
    for i, patch in enumerate(sorted(PATCHES.glob("*.patch")), 1):
        sh(*GIT, "am", "-q", str(patch), cwd=repo)
        if i < len(PRS):
            sh(*GIT, "tag", "-f", f"ref-{len(PRS) - i}", cwd=repo)
    sh(*GIT, "tag", "-f", "ref-0", cwd=repo)
    return repo


def make_venv(workspace):
    """Wagtail's own dev setup, as its CI does it."""
    sh("uv", "sync", "-q", "--locked", "--extra", "testing", "--python", PYTHON, cwd=workspace)


def latest_version(path):
    versions = [p for p in path.glob("*") if p.is_dir()]
    if not versions:
        raise SystemExit(f"{path} is missing: install the anorak plugin once (it pulls in its dependencies)")
    return max(versions, key=lambda p: [int(n) for n in re.findall(r"\d+", p.name)])


def setup(run_dir, state, repo):
    """A fresh copy of the starting point with its own git repo (no upstream history)
    and virtualenv; for the plugin arm, a frozen copy of the plugins under test."""
    workspace = Path(state["workspace"])
    workspace.mkdir(parents=True)
    extract(repo, "ref-0", workspace)
    make_venv(workspace)
    sh("git", "init", "-q", cwd=workspace)
    snapshot(workspace, "Wagtail", "base")
    if state["arm"] == "plugin":
        plugins = run_dir / "plugins"
        for part in (".claude-plugin", "hooks", "skills"):
            shutil.copytree(REPO / "plugins" / "anorak" / part, plugins / "anorak" / part)
        for dep in COMPANIONS:
            shutil.copytree(
                latest_version(PLUGIN_CACHE / dep),
                plugins / dep.split("/")[1],
                ignore=shutil.ignore_patterns(".in_use", ".git"),
            )
        state["plugins"] = {
            p.name: json.loads((p / ".claude-plugin" / "plugin.json").read_text())["version"]
            for p in sorted(plugins.iterdir())
        }
        state["anorak_commit"] = sh("git", "describe", "--always", "--dirty", cwd=REPO)
    else:
        sh(*GIT, "tag", "-f", "m00", cwd=workspace)  # no setup step


def set_up(workspace):
    """The files /anorak:claude-code-setup is meant to write."""
    overview = workspace / ".claude" / "skills" / "codebase-overview" / "SKILL.md"
    return (workspace / "CLAUDE.md").exists() and overview.exists()


def invoke(cmd, prompt, workspace, log_file, timeout):
    """One `claude -p` call. Returns its session id and final result event (either is
    None if the call died first)."""
    with open(log_file, "w") as out, open(log_file.with_suffix(".err"), "w") as err:
        proc = subprocess.Popen(
            cmd, cwd=workspace, env=clean_env(), stdin=subprocess.PIPE,
            stdout=out, stderr=err, text=True, start_new_session=True,
        )  # fmt: skip
        RUNNING.add(proc)
        try:
            proc.stdin.write(prompt)
            proc.stdin.close()
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            pass
        finally:
            RUNNING.discard(proc)
            # also ends anything the session left running, like a dev server
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            proc.wait()
    session = result = None
    for line in log_file.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init":
            session = event.get("session_id")
        elif event.get("type") == "result":
            result = event
    return session, result


def needs_nudge(result, workspace):
    """The call failed, or it stalled: ended on a question (say, asking to approve a
    plan) without changing any file. A finished turn that ends by offering extras
    isn't nudged, since a real user would just send the next request."""
    if result is None or result.get("subtype") != "success":
        return True
    asked = str(result.get("result", "")).rstrip().endswith("?")
    return asked and not sh("git", "status", "--porcelain", cwd=workspace)


def hit_limit(result):
    if not (result and result.get("is_error")):
        return False
    return result.get("api_error_status") == 429 or bool(LIMIT.search(str(result.get("result"))))


def finish_setup(workspace, state):
    for name in SETUP_DROPPED:
        (workspace / name).unlink(missing_ok=True)
    snapshot(workspace, "Claude Code setup", "m00")
    state["setup_files"] = sh("git", "diff", "--name-only", "base", "m00", cwd=workspace).split()
    state["session_id"] = None  # the work starts in a session of its own


def run_one(arm, number, args, repo):
    name = f"{arm}-{number}"
    run_dir = args.runs_dir / name
    state_file = run_dir / "state.json"
    if state_file.exists():
        state = json.loads(state_file.read_text())
    else:
        shutil.rmtree(run_dir, ignore_errors=True)  # a setup that failed part way
        run_dir.mkdir(parents=True)
        state = {
            "arm": arm,
            "run": number,
            "model": MODEL,
            "effort": args.effort,
            "fresh_sessions": args.fresh_sessions,
            # the agent sees this path, so it mustn't hint at the arm
            "workspace": str(args.runs_dir / "workspaces" / os.urandom(4).hex() / "wagtail"),
            "upstream": UPSTREAM_SHA,
            "claude_version": sh("claude", "--version"),
            "started": now(),
            "session_id": None,
            "pending": None,
            "done": [],
            "requests": {},
        }
        say(name, "setting up the repo and its virtualenv")
        setup(run_dir, state, repo)
        state_file.write_text(json.dumps(state, indent=2))
    for key in ("effort", "fresh_sessions"):
        if state[key] != getattr(args, key):
            say(name, f"keeping {key}={state[key]!r} from when this run started")

    def save():
        state_file.write_text(json.dumps(state, indent=2))

    workspace = Path(state["workspace"])
    logs = run_dir / "logs"
    logs.mkdir(exist_ok=True)
    plugin_flags = []
    if arm == "plugin":
        for plugin in sorted((run_dir / "plugins").iterdir()):
            plugin_flags += ["--plugin-dir", str(plugin)]
    sent = run_dir / "requests"  # kept as sent, for the review
    if not sent.exists():
        shutil.copytree(REQUESTS, sent)
    preamble = (sent / "preamble.md").read_text()
    specs = {int(p.name[:2]): p for p in sent.glob("[0-9][0-9]-*.md")}
    # request 0 is the plugin arm's setup step
    todo = ([0] if arm == "plugin" else []) + [i for i in args.requests if i in specs]

    for i in todo:
        if i in state["done"]:
            continue
        missing = [j for j in range(1, i) if j not in state["done"]]
        if missing:
            raise SystemExit(f"{name}: request {i} needs requests {missing} first")
        record = state["requests"].setdefault(
            str(i), {"started": now(), "calls": 0, "nudges": 0, "limit_waits": 0}
        )
        if state["pending"] == i and state["session_id"]:  # cut off: pick up where it stopped
            prompt, resume = (APPROVE if i == 0 else NUDGE), state["session_id"]
        elif i == 0:
            prompt, resume = SETUP_PROMPT, None
        elif state["session_id"] and not state["fresh_sessions"]:
            prompt, resume = specs[i].read_text(), state["session_id"]
        else:
            prompt, resume = f"{preamble}\n{specs[i].read_text()}", None
            state["session_id"] = None  # so a cut-off start doesn't resume the previous one
        state["pending"] = i
        save()
        say(name, "claude-code-setup" if i == 0 else f"request {i}")
        while True:
            cmd = ["claude", "-p", "--model", state["model"], *flags(args.runs_dir), *plugin_flags]
            if state["effort"]:
                cmd += ["--effort", state["effort"]]
            if resume:
                cmd += ["--resume", resume]
            record["calls"] += 1
            log_file = logs / f"m{i:02d}-{record['calls']}.jsonl"
            session, result = invoke(cmd, prompt, workspace, log_file, args.timeout_minutes * 60)
            state["session_id"] = resume = session or resume
            save()
            if STOP.is_set():
                say(name, "stopped")
                return
            if hit_limit(result) and record["limit_waits"] < 36:
                record["limit_waits"] += 1
                say(name, f"usage limit, retrying in {args.limit_wait_minutes} min")
                time.sleep(args.limit_wait_minutes * 60)
            elif i == 0 and not set_up(workspace) and record["nudges"] < 3:
                record["nudges"] += 1  # it asks to approve its proposal: approve it
                say(name, "approving the setup proposal")
            elif i > 0 and needs_nudge(result, workspace) and record["nudges"] < args.max_nudges:
                record["nudges"] += 1
                say(name, "nudging")
            else:
                break
            if resume:  # without a session the request itself must be sent again
                prompt = APPROVE if i == 0 else NUDGE
        if i == 0:
            if not set_up(workspace):
                raise SystemExit(f"{name}: claude-code-setup didn't write CLAUDE.md and codebase-overview; see {logs}")
            finish_setup(workspace, state)
        else:
            snapshot(workspace, f"bench: after request {i}", f"m{i:02d}")
        record["ended"] = now()
        state["done"].append(i)
        state["pending"] = None
        save()
        cost = (result or {}).get("total_cost_usd", 0)
        say(name, f"{'setup' if i == 0 else f'request {i}'} done, session cost ${cost:.2f}")
    say(name, f"finished requests {state['done']}")


def numbers(text):
    """'N' means 1..N, 'A-B' means A..B."""
    first, _, last = text.partition("-")
    return range(int(first), int(last) + 1) if last else range(1, int(first) + 1)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--runs", type=numbers, default=numbers("1"), help="N (1..N) or A-B")
    parser.add_argument("--arm", choices=["plugin", "baseline"], help="default: both, side by side")
    parser.add_argument("--requests", type=numbers, help="N (1..N) or A-B; default: all")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument(
        "--long-session",
        action="store_true",
        help="one session for all requests instead of a fresh one per request",
    )
    parser.add_argument("--max-nudges", type=int, default=2)
    parser.add_argument("--timeout-minutes", type=int, default=120, help="per claude call")
    parser.add_argument("--limit-wait-minutes", type=int, default=20)
    parser.add_argument("--runs-dir", type=Path, default=Path.home() / "wagtail-runs")
    args = parser.parse_args()
    args.runs_dir = args.runs_dir.expanduser().resolve()
    args.requests = args.requests or numbers(str(len(PRS)))
    args.fresh_sessions = not args.long_session
    print("Preparing the upstream clone (first time only: a few minutes)", flush=True)
    repo = upstream(args.runs_dir)
    arms = [args.arm] if args.arm else ["plugin", "baseline"]
    pool = concurrent.futures.ThreadPoolExecutor(len(arms))
    try:
        for number in args.runs:
            for future in [pool.submit(run_one, arm, number, args, repo) for arm in arms]:
                future.result()
    except KeyboardInterrupt:
        STOP.set()
        for proc in list(RUNNING):
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        pool.shutdown()
        raise SystemExit("Stopped. Re-run the same command to resume.") from None
    pool.shutdown()


if __name__ == "__main__":
    main()
