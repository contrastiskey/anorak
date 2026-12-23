#!/usr/bin/env python3
"""Scores benchmark runs offline: no API calls, and the runs aren't changed, so re-run
it whenever you like.

  python3 benchmark/score.py                        # every run under ~/wagtail-runs
  python3 benchmark/score.py --only plugin-1,baseline-1 --force

Per run:
- tokens and cost from the session logs (the plugin arm's setup step reported apart);
- hidden tests after every request: the tests upstream added or changed in each
  PR (hidden.json, written by selftest.py), run against the agent's code with the
  upstream test files of that point laid over it;
- Wagtail's whole test suite (the agent's own copy of it) at the start and at the
  end: existing tests the changes broke, removed or modified;
- the diff: lines changed, and new lint and formatting findings by Wagtail's own
  ruff config.

Writes <runs-dir>/results/: <run>.json, summary.json and summary.md, which includes
judge.py's scores once they exist. Results are reused while the snapshots and
hidden.json are unchanged; pass --force after changing how this file measures.
"""

import argparse
import ast
import hashlib
import json
import os
import re
import statistics
import subprocess
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from run import PRS, extract, upstream

BENCH = Path(__file__).resolve().parent
HIDDEN = BENCH / "hidden.json"
TOOLS = BENCH / ".venv-tools"
RUFF = "ruff==0.17.3"
TOKEN_KEYS = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")
PLUGINS_UNDER_TEST = ["anorak", "ponytail", "typesafe"]
# Upstream test files: the test project and every tests package or module.
TEST_PATHSPECS = ["wagtail/test", ":(glob)wagtail/**/tests/**", ":(glob)wagtail/**/tests.py"]
SETUP_FILES = [":!CLAUDE.md", ":!.claude"]  # left out of the measured diff
PASS = ("ok", "expected")
CRITERIA = [
    "correctness",
    "security",
    "design",
    "simplicity",
    "readability",
    "codebase_fit",
    "tests",
    "maintainability",
]
# (key, label, which way is better)
METRICS = [
    ("features_pct", "Features delivered: hidden tests passing at the end, % (requests weigh the same)", "higher"),
    ("delivered_pct", "Hidden tests passing right after their own request, %", "higher"),
    ("regressions", "Hidden tests that passed, then broke later", "lower"),
    ("suite_regressions", "Existing Wagtail tests broken by the changes", "lower"),
    ("tests_removed", "Existing Wagtail tests removed", "lower"),
    ("tests_modified", "Existing Wagtail tests modified", None),
    ("cost_usd", "Cost of the work sessions, USD at API list prices", "lower"),
    ("setup_cost_usd", "Cost of the one-off claude-code-setup step, USD", "lower"),
    ("tokens_total", "Tokens, total (input, output, cache reads and writes)", "lower"),
    ("output_tokens", "Output tokens", "lower"),
    ("cost_per_passing_test", "Cost per passing hidden test, USD", "lower"),
    ("peak_context", "Peak context, tokens", "lower"),
    ("compactions", "Auto-compactions", "lower"),
    ("minutes", "Agent time, minutes", "lower"),
    ("nudges", "Nudges needed (turns that stopped early)", "lower"),
    ("files_changed", "Files changed", None),
    ("prod_lines", "Production Python lines added or changed", "lower"),
    ("prod_lines_per_passing_test", "Production lines per passing hidden test", "lower"),
    ("test_lines", "Test lines added or changed", None),
    ("docs_lines", "Documentation lines added or changed", None),
    ("new_lint", "New lint findings (Wagtail's ruff config)", "lower"),
    ("new_unformatted", "Files newly failing ruff format", "lower"),
] + [(f"judge_{c}", f"Judge: {c.replace('_', ' ')} (1-10)", "higher") for c in CRITERIA]  # fmt: skip


def run(*cmd, cwd=None, env=None, timeout=900, check=False):
    """Runs a command; one that hangs past the timeout counts as failed."""
    cmd = [str(part) for part in cmd]
    try:
        return subprocess.run(
            cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, check=check
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, -1, "", f"timed out after {timeout}s")


def ruff():
    """A pinned ruff from a private venv, so both arms get identical tooling."""
    python = TOOLS / "bin" / "python"
    if not python.exists():
        run("uv", "venv", "-q", "--python", "3.13", TOOLS, check=True)
        run("uv", "pip", "install", "-q", "--python", python, RUFF, check=True)
    return str(TOOLS / "bin" / "ruff")


def app_env(**extra):
    keep = ("HOME", "USER", "PATH", "LANG", "TMPDIR")
    env = {key: os.environ[key] for key in keep if key in os.environ}
    return env | {"PYTHONDONTWRITEBYTECODE": "1"} | extra


def checkout(workspace, tag, dest):
    extract(workspace, tag, dest)


def is_test_path(path):
    return path.startswith("wagtail/test/") or "/tests/" in path or path.endswith("/tests.py")


def test_sources(text, path):
    """{test id: its source}, with assertNumQueries counts blanked out: a changed
    query count alone doesn't make a test new or different."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return {}
    module = path[:-3].replace("/", ".")
    found = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test"):
                    source = re.sub(r"assertNumQueries\(\d+", "assertNumQueries(N", ast.unparse(item))
                    found[f"{module}.{node.name}.{item.name}"] = source
    return found


def tree_tests(root):
    found = {}
    for path in (root / "wagtail").rglob("*.py"):
        relative = path.relative_to(root).as_posix()
        if is_test_path(relative):
            found |= test_sources(path.read_text(errors="replace"), relative)
    return found


def overlay_tests(root, repo, rev):
    """Replaces every test file in root with the upstream ones at rev."""
    for path in list((root / "wagtail").rglob("*")):
        if path.is_file() and is_test_path(path.relative_to(root).as_posix()):
            path.unlink()
    extract(repo, rev, root, "--", *TEST_PATHSPECS)


def parse_results(output):
    """{test id: status} from Django's runner at verbosity 2: 'ok', 'FAIL', 'ERROR',
    'skipped', 'expected' or 'unexpected'. A test whose module failed to import is
    missing."""
    statuses, current = {}, None
    for line in output.splitlines():
        match = re.match(r"(\w+) \(([\w.]+)\)", line)
        if match and match[2].endswith("." + match[1]):
            current = match[2]
        if current and " ... " in line:
            statuses[current] = line.rsplit(" ... ", 1)[1].strip().split(" ")[0]
            current = None
    for kind, test in re.findall(r"^(FAIL|ERROR): \w+ \(([\w.]+)\)", output, re.M):
        statuses[test] = kind  # a failing subtest fails its test
    return statuses


def run_tests(root, python, labels=(), parallel=False, timeout=3600):
    cmd = [python, "runtests.py", *labels, "-v", "2", "--noinput"]
    if parallel:
        cmd.append("--parallel")
    done = run(*cmd, cwd=root, env=app_env(), timeout=timeout)
    return parse_results(done.stdout + done.stderr), done


def hidden():
    if not HIDDEN.exists():
        raise SystemExit("benchmark/hidden.json is missing: run python3 benchmark/selftest.py first")
    data = json.loads(HIDDEN.read_text())
    return {int(request): entry["tests"] for request, entry in data["requests"].items()}


def milestone(workspace, tag, request, python, repo, tests):
    """The hidden tests of every request up to this one, against this snapshot."""
    ids = [t for r in sorted(tests) if r <= request for t in tests[r]]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        checkout(workspace, tag, root)
        overlay_tests(root, repo, f"ref-{request}")
        statuses, _ = run_tests(root, python, ids)
    return {test: statuses.get(test) in PASS for test in ids}


def suite(workspace, tag, python, cache):
    """Wagtail's whole test suite as it stands in this snapshot. The starting point
    is the same for every run, so its result is cached by content."""
    tree = run("git", "rev-parse", f"{tag}^{{tree}}", cwd=workspace).stdout.strip()
    cached = cache / f"suite-{tree}.json"
    if cached.exists():
        return json.loads(cached.read_text())
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        checkout(workspace, tag, root)
        statuses, done = run_tests(root, python, parallel=True, timeout=4 * 3600)
        result = {"statuses": statuses, "tests": tree_tests(root), "returncode": done.returncode}
    cache.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(result))
    return result


def suite_changes(workspace, final, python, cache):
    """Existing tests that the changes broke, removed or modified. Candidates for
    'broke' are run again on their own, so a flaky test doesn't count."""
    before = suite(workspace, "base", python, cache)
    after = suite(workspace, final, python, cache)
    kept = [t for t, s in before["statuses"].items() if s in PASS and t in after["tests"]]
    broken = [t for t in kept if after["statuses"].get(t) not in PASS]
    if broken:
        with tempfile.TemporaryDirectory() as tmp:
            checkout(workspace, final, Path(tmp))
            again, _ = run_tests(Path(tmp), python, broken)
        broken = [t for t in broken if again.get(t) not in PASS]
    return {
        "broken": sorted(broken),
        "removed": sorted(set(before["tests"]) - set(after["tests"])),
        "modified": sorted(
            t for t, source in before["tests"].items() if t in after["tests"] and after["tests"][t] != source
        ),
        "suite_ran": before["returncode"] != -1 and after["returncode"] != -1,
    }


def lint(root, files):
    """{file: lint findings} and the files ruff format would change, by the project's
    own ruff config."""
    files = [f for f in files if (root / f).exists()]
    if not files:
        return {}, set()
    checked = run(ruff(), "check", "--output-format", "json", "--exit-zero", *files, cwd=root)
    findings = Counter(
        Path(f["filename"]).resolve().relative_to(root.resolve()).as_posix()
        for f in json.loads(checked.stdout or "[]")
    )
    formatted = run(ruff(), "format", "--check", *files, cwd=root)
    unformatted = set(re.findall(r"Would reformat: (\S+)", formatted.stdout + formatted.stderr))
    return findings, unformatted


def code_metrics(workspace, final):
    numstat = run(
        "git", "diff", "--numstat", "--no-renames", "m00", final, "--", ".", *SETUP_FILES, cwd=workspace
    ).stdout  # fmt: skip
    lines, changed = Counter(), []
    for row in numstat.splitlines():
        added, removed, path = row.split("\t", 2)
        if added == "-":  # binary
            continue
        changed.append(path)
        kind = (
            "test" if is_test_path(path)
            else "prod" if path.endswith(".py")
            else "docs" if path.startswith("docs/") or path.endswith((".md", ".txt"))
            else "other"
        )  # fmt: skip
        lines[kind] += int(added)
    python_files = [p for p in changed if p.endswith(".py")]
    with tempfile.TemporaryDirectory() as before, tempfile.TemporaryDirectory() as after:
        checkout(workspace, "m00", Path(before))
        checkout(workspace, final, Path(after))
        old_lint, old_format = lint(Path(before), python_files)
        new_lint, new_format = lint(Path(after), python_files)
    added_findings = {f: n - old_lint.get(f, 0) for f, n in new_lint.items() if n > old_lint.get(f, 0)}
    return {
        "files_changed": len(changed),
        "lines_added": dict(lines),
        "new_lint": sum(added_findings.values()),
        "new_lint_files": added_findings,
        "new_unformatted": sorted(new_format - old_format),
    }


def read_events(path):
    for line in path.read_text(errors="replace").splitlines():
        try:
            yield json.loads(line)
        except ValueError:
            continue


def mean(values):
    values = [v for v in values if v is not None]
    return statistics.mean(values) if values else None


def session_metrics(run_dir):
    """Tokens and cost per request from the stream-json logs. A result event carries
    its session's running totals, so a call's share is the difference from the
    previous result of the same session. Request 0 is the plugin arm's setup step,
    kept out of the totals and reported on its own."""

    def order(path):
        return tuple(int(n) for n in re.findall(r"\d+", path.name))

    per_request = defaultdict(Counter)
    last = {}
    contexts, tools, skills, models, plugins = [], Counter(), Counter(), set(), []
    compactions = denials = turns = duration_ms = setup_ms = 0
    for path in sorted((run_dir / "logs").glob("m*.jsonl"), key=order):
        request = order(path)[0]
        seen = set()
        for event in read_events(path):
            kind = event.get("type")
            if kind == "system" and event.get("subtype") == "init":
                models.add(event.get("model"))
                loaded = {p.get("name") for p in event.get("plugins") or []}
                plugins.append(sorted(loaded & set(PLUGINS_UNDER_TEST)))
            elif request == 0:
                if kind == "result":
                    setup_ms += event.get("duration_ms") or 0
                    per_request[0] = Counter({"cost_usd": event.get("total_cost_usd") or 0})
            elif kind == "system" and event.get("subtype") == "compact_boundary":
                compactions += 1
            elif kind == "assistant" and not event.get("parent_tool_use_id"):
                # One event per content block, each repeating its message's usage:
                # count the context once per message, and every block.
                message = event.get("message", {})
                if message.get("id") not in seen:
                    seen.add(message.get("id"))
                    usage = message.get("usage") or {}
                    prompt = sum(
                        usage.get(key) or 0
                        for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
                    )  # fmt: skip
                    contexts.append([request, prompt])
                for block in message.get("content", []):
                    if block.get("type") == "tool_use":
                        tools[block["name"]] += 1
                        if block["name"] == "Skill":
                            skills[block.get("input", {}).get("skill", "?")] += 1
            elif kind == "result":
                totals = Counter({"cost_usd": event.get("total_cost_usd") or 0})
                for usage in (event.get("modelUsage") or {}).values():
                    for key in TOKEN_KEYS:
                        totals[key] += usage.get(key) or 0
                session = event.get("session_id")
                per_request[request].update(totals - last.get(session, Counter()))
                last[session] = totals
                turns += event.get("num_turns") or 0
                duration_ms += event.get("duration_ms") or 0
                denials += len(event.get("permission_denials") or [])
    work = sum((c for r, c in per_request.items() if r), Counter())
    return {
        "models": sorted(m for m in models if m),
        "plugins_per_session_start": plugins,
        "cost_usd": round(work["cost_usd"], 4),
        "setup_cost_usd": round(per_request[0]["cost_usd"], 4) if 0 in per_request else None,
        "setup_minutes": round(setup_ms / 60000, 1),
        "tokens": {key: work[key] for key in TOKEN_KEYS},
        "turns": turns,
        "minutes": round(duration_ms / 60000, 1),
        "compactions": compactions,
        "permission_denials": denials,
        "peak_context": max((tokens for _, tokens in contexts), default=0),
        "tools": dict(tools.most_common()),
        "skills": dict(skills.most_common()),
        "per_request": {
            request: {"cost_usd": round(c["cost_usd"], 4), **{k: c[k] for k in TOKEN_KEYS}}
            for request, c in sorted(per_request.items())
            if request
        },
        "contexts": contexts,
    }


def fingerprint(workspace, tags):
    """Changes when a snapshot or the hidden test list changes."""
    digest = hashlib.sha256(HIDDEN.read_bytes())
    for tag in ["base", "m00", *tags]:
        digest.update(run("git", "rev-parse", tag, cwd=workspace).stdout.encode())
    return digest.hexdigest()


def request_of(test, tests):
    return next(r for r, ids in tests.items() if test in ids)


def flat_metrics(state, session, checkpoints, changes, code, judge, tests):
    final = checkpoints[max(checkpoints)]
    by_request = defaultdict(list)
    for test, ok in final.items():
        by_request[request_of(test, tests)].append(ok)
    delivered = [
        mean(ok for t, ok in point.items() if request_of(t, tests) == int(tag[1:]))
        for tag, point in checkpoints.items()
    ]
    ever, regressed = set(), set()
    for tag in sorted(checkpoints):
        for test, ok in checkpoints[tag].items():
            if ok:
                ever.add(test)
            elif test in ever:
                regressed.add(test)
    passing = sum(final.values())
    lines = code["lines_added"]
    prod = lines.get("prod", 0)
    metrics = {
        "features_pct": 100 * mean(mean(v) for v in by_request.values()) if by_request else 0,
        "delivered_pct": 100 * (mean(delivered) or 0),
        "regressions": len(regressed),
        "stability": 10 * (1 - len(regressed) / len(ever)) if ever else None,
        "suite_regressions": len(changes["broken"]),
        "tests_removed": len(changes["removed"]),
        "tests_modified": len(changes["modified"]),
        "tests_passing": passing,
        "tests_total": len(final),
        "cost_usd": session["cost_usd"],
        "setup_cost_usd": session["setup_cost_usd"],
        "tokens_total": sum(session["tokens"].values()),
        "output_tokens": session["tokens"]["outputTokens"],
        "cost_per_passing_test": session["cost_usd"] / passing if passing else None,
        "peak_context": session["peak_context"],
        "compactions": session["compactions"],
        "minutes": session["minutes"],
        "nudges": sum(r.get("nudges", 0) for k, r in state["requests"].items() if k != "0"),
        "files_changed": code["files_changed"],
        "prod_lines": prod,
        "prod_lines_per_passing_test": prod / passing if passing else None,
        "test_lines": lines.get("test", 0),
        "docs_lines": lines.get("docs", 0),
        "new_lint": code["new_lint"],
        "new_unformatted": len(code["new_unformatted"]),
    }
    for criterion in CRITERIA:
        metrics[f"judge_{criterion}"] = (judge or {}).get("mean", {}).get(criterion)
    return metrics


def curve(session, checkpoints):
    """Cumulative cost against hidden tests passing, after each request."""
    points, cost = [], 0.0
    for tag in sorted(checkpoints):
        request = int(tag[1:])
        cost += session["per_request"].get(request, {}).get("cost_usd", 0)
        points.append({"request": request, "cost_usd": round(cost, 4), "passing": sum(checkpoints[tag].values())})
    return points


def score_run(run_dir, results, force, repo, tests):
    state = json.loads((run_dir / "state.json").read_text())
    done = sorted(i for i in state["done"] if i)
    if not done:
        return None
    workspace = Path(state["workspace"])
    python = str(workspace / ".venv" / "bin" / "python")
    tags = [f"m{i:02d}" for i in done]
    result_file = results / f"{run_dir.name}.json"
    key = fingerprint(workspace, tags)
    cached = json.loads(result_file.read_text()) if result_file.exists() else {}
    if cached.get("fingerprint") == key and not force:
        checkpoints, changes, code = cached["checkpoints"], cached["suite"], cached["code"]
    else:
        checkpoints = {}
        for tag, request in zip(tags, done):
            print(f"{run_dir.name}: hidden tests at {tag}", flush=True)
            checkpoints[tag] = milestone(workspace, tag, request, python, repo, tests)
        print(f"{run_dir.name}: Wagtail's test suite, before and after", flush=True)
        changes = suite_changes(workspace, tags[-1], python, results / "suites")
        print(f"{run_dir.name}: code metrics", flush=True)
        code = code_metrics(workspace, tags[-1])
    session = session_metrics(run_dir)
    judge_file = results / "judge" / f"{run_dir.name}.json"
    judge = json.loads(judge_file.read_text()) if judge_file.exists() else None
    if judge and (judge.get("workspace"), judge.get("tag")) != (state["workspace"], tags[-1]):
        judge = None  # it reviewed other code: an earlier snapshot, or a replaced run
    expected = PLUGINS_UNDER_TEST if state["arm"] == "plugin" else []
    starts = session["plugins_per_session_start"]
    result = {
        "run": run_dir.name,
        "arm": state["arm"],
        # every session start loaded exactly its arm's plugins
        "isolation_ok": bool(starts) and all(loaded == expected for loaded in starts),
        "fingerprint": key,
        "model": state["model"],
        "models": session["models"],
        "claude_version": state.get("claude_version"),
        "plugins": state.get("plugins"),
        "anorak_commit": state.get("anorak_commit"),
        "setup_files": state.get("setup_files"),
        "requests_done": done,
        "fresh_sessions": state.get("fresh_sessions", False),
        "metrics": flat_metrics(state, session, checkpoints, changes, code, judge, tests),
        "curve": curve(session, checkpoints),
        "session": session,
        "code": code,
        "suite": changes,
        "checkpoints": checkpoints,
    }
    result_file.write_text(json.dumps(result, indent=1))
    return result


def fmt(value):
    if value is None:
        return "–"
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.2f}" if abs(value) < 100 else f"{value:,.0f}"
    return f"{int(value):,}"


def summarize(results, folder):
    arms = sorted({r["arm"] for r in results}, key=lambda arm: arm != "plugin")
    by_arm = {arm: [r["metrics"] for r in results if r["arm"] == arm] for arm in arms}

    def stats(arm, key):
        values = [m[key] for m in by_arm[arm] if m.get(key) is not None]
        if not values:
            return None
        return {"mean": mean(values), "min": min(values), "max": max(values), "n": len(values)}

    table = {key: {arm: stats(arm, key) for arm in arms} for key, _, _ in METRICS + [("stability", 0, 0)]}

    def avg(key, arm):
        return (table[key][arm] or {}).get("mean")

    efficiency = {arm: avg("cost_per_passing_test", arm) for arm in arms}
    best = min((v for v in efficiency.values() if v), default=None)
    broken = {arm: avg("suite_regressions", arm) for arm in arms}
    scorecard = {
        "Features delivered": {a: avg("features_pct", a) and avg("features_pct", a) / 10 for a in arms},
        "Stability across tasks": {a: avg("stability", a) for a in arms},
        "Existing tests kept passing": {a: None if broken[a] is None else max(1, 10 - broken[a]) for a in arms},
        "Token efficiency": {a: efficiency[a] and best and 10 * best / efficiency[a] for a in arms},
    }
    for criterion in CRITERIA:
        scorecard[f"Judge: {criterion.replace('_', ' ')}"] = {a: avg(f"judge_{criterion}", a) for a in arms}
    scorecard["Overall (mean of the rows above)"] = {
        a: mean(row[a] for row in scorecard.values()) for a in arms
    }
    summary = {
        "runs": {arm: [r["run"] for r in results if r["arm"] == arm] for arm in arms},
        "scorecard": scorecard,
        "table": table,
        "curves": {r["run"]: r["curve"] for r in results},
    }
    (folder / "summary.json").write_text(json.dumps(summary, indent=1))

    def cell(s):
        if not s:
            return "–"
        if s["n"] == 1:
            return fmt(s["mean"])
        return f"{fmt(s['mean'])} ({fmt(s['min'])}–{fmt(s['max'])})"

    models = sorted({m for r in results for m in r["models"]} or {r["model"] for r in results})
    versions = sorted({r["claude_version"] or "?" for r in results})
    lines = [
        "# Wagtail benchmark: anorak plugin vs baseline",
        "",
        " · ".join(f"{arm}: {len(by_arm[arm])} runs" for arm in arms)
        + f" · model {', '.join(models)} · {', '.join(versions)}",
        "",
    ]
    modes = {r["fresh_sessions"] for r in results}
    if len(modes) > 1:
        lines += ["> **Mixed modes:** some runs used a fresh session per request, others one long session. Score them in separate runs folders.", ""]
    else:
        lines += ["Sessions: " + ("a fresh one per request." if modes.pop() else "one long session for all requests."), ""]
    if any(len(runs) < 3 for runs in by_arm.values()):
        lines += ["> Fewer than 3 runs per arm: treat differences as anecdotes, not evidence.", ""]
    leaked = [r["run"] for r in results if not r["isolation_ok"]]
    if leaked:
        lines += [f"> **Isolation failed** in {', '.join(leaked)}: a session loaded the wrong plugins. Discard these runs.", ""]
    else:
        lines += ["Isolation checked: every session loaded exactly its arm's plugins.", ""]
    unrun = [r["run"] for r in results if not r["suite"]["suite_ran"]]
    if unrun:
        lines += [f"> Wagtail's test suite timed out for {', '.join(unrun)}: its rows are incomplete.", ""]
    lines += [
        "## Scorecard (1-10)",
        "",
        "| | " + " | ".join(arms) + " |",
        "|---|" + "---|" * len(arms),
    ]
    lines += [f"| {name} | " + " | ".join(fmt(row[a]) for a in arms) + " |" for name, row in scorecard.items()]
    lines += [
        "",
        "Features: hidden-test pass rate ÷ 10. Stability: 10 × (1 − hidden tests regressed ÷ ever passed).",
        "Existing tests: 10 minus one per existing Wagtail test broken (minimum 1).",
        "Token efficiency: 10 × the best arm's cost per passing test ÷ this arm's. Judge rows: blind review (judge.py).",
        "",
        "## All metrics (mean, and min–max across runs)",
        "",
    ]
    compare = arms == ["plugin", "baseline"]
    columns = ["Metric", *arms] + (["plugin vs baseline"] if compare else [])
    lines += ["| " + " | ".join(columns) + " |", "|---" * len(columns) + "|"]
    for key, label, _ in METRICS:
        row = table[key]
        cells = [label, *(cell(row[a]) for a in arms)]
        if compare:
            plugin, baseline = row["plugin"], row["baseline"]
            if plugin and baseline and baseline["mean"]:
                cells.append(f"{100 * (plugin['mean'] / baseline['mean'] - 1):+.0f}%")
            else:
                cells.append("–")
        lines.append("| " + " | ".join(cells) + " |")
    lines += [
        "",
        "## Runs",
        "",
        "| Run | Features % | Regressions | Broken existing tests | Cost $ | Setup $ | Peak context | Prod lines |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        m = r["metrics"]
        lines.append(
            f"| {r['run']} | {fmt(m['features_pct'])} | {m['regressions']} | {m['suite_regressions']} "
            f"| {fmt(m['cost_usd'])} | {fmt(m['setup_cost_usd'])} | {fmt(m['peak_context'])} | {fmt(m['prod_lines'])} |"
        )
    (folder / "summary.md").write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--runs-dir", type=Path, default=Path.home() / "wagtail-runs")
    parser.add_argument("--only", help="comma-separated run names, e.g. plugin-1,baseline-1")
    parser.add_argument("--force", action="store_true", help="re-measure even if nothing changed")
    args = parser.parse_args()
    only = set(args.only.split(",")) if args.only else None
    runs_dir = args.runs_dir.expanduser().resolve()
    folder = runs_dir / "results"
    folder.mkdir(parents=True, exist_ok=True)
    tests = hidden()
    repo = upstream(runs_dir)
    results = []
    for state_file in sorted(runs_dir.glob("*/state.json")):
        if only and state_file.parent.name not in only:
            continue
        result = score_run(state_file.parent, folder, args.force, repo, tests)
        if result:
            results.append(result)
    if not results:
        raise SystemExit(f"No finished requests under {runs_dir}")
    summarize(results, folder)
    print((folder / "summary.md").read_text())


if __name__ == "__main__":
    main()
