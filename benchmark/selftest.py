#!/usr/bin/env python3
"""Builds and checks the measuring stick: no API calls, a few minutes.

1. For each request, the tests its upstream PR added or changed are candidates.
   A candidate becomes a hidden test only if it passes with the PR's code and fails
   without it (the code from before the PR, with the PR's test files laid over it).
   The result is written to hidden.json, which score.py reads.
2. A perfect agent, upstream's own code after every request, is scored the way
   score.py scores a run: every hidden test must pass at every snapshot.

  python3 benchmark/selftest.py
  python3 benchmark/selftest.py --suite    # also time Wagtail's whole suite on the starting point
"""

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

from run import GIT, PRS, UPSTREAM_SHA, extract, make_venv, sh, upstream
from score import HIDDEN, PASS, is_test_path, milestone, overlay_tests, run, run_tests, test_sources


def candidates(repo, k):
    """Tests added or changed between ref-(k-1) and ref-k."""
    before, after = f"ref-{k - 1}", f"ref-{k}"
    names = run("git", "diff", "--name-only", "--no-renames", before, after, cwd=repo).stdout.split()
    found = []
    for name in names:
        if name.endswith(".py") and is_test_path(name):
            old = test_sources(run("git", "show", f"{before}:{name}", cwd=repo).stdout, name)
            new = test_sources(run("git", "show", f"{after}:{name}", cwd=repo).stdout, name)
            found += [test for test, source in new.items() if old.get(test) != source]
    return sorted(found)


def outcomes(repo, code_rev, tests_rev, python, tests):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        extract(repo, code_rev, root)
        overlay_tests(root, repo, tests_rev)
        statuses, _ = run_tests(root, python, tests)
    return {test: statuses.get(test) in PASS for test in tests}


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--runs-dir", type=Path, default=Path.home() / "wagtail-bench")
    parser.add_argument("--suite", action="store_true", help="also run the whole suite once")
    args = parser.parse_args()
    runs_dir = args.runs_dir.expanduser().resolve()
    print("Preparing the upstream clone (first time only: a few minutes)", flush=True)
    repo = upstream(runs_dir)
    # One virtualenv for every check; the PRs don't change dependencies.
    home = runs_dir / "selftest" / "wagtail"
    if not (home / ".venv").exists():
        home.mkdir(parents=True, exist_ok=True)
        extract(repo, "ref-0", home)
        make_venv(home)
    python = str(home / ".venv" / "bin" / "python")

    requests, problems = {}, []
    for k, pr in enumerate(PRS, 1):
        tests = candidates(repo, k)
        with_pr = outcomes(repo, f"ref-{k}", f"ref-{k}", python, tests)
        without = outcomes(repo, f"ref-{k - 1}", f"ref-{k}", python, tests)
        kept = [t for t in tests if with_pr[t] and not without[t]]
        requests[str(k)] = {
            "pr": pr,
            "tests": kept,
            "fail_with_pr": [t for t in tests if not with_pr[t]],
            "pass_without_pr": [t for t in tests if with_pr[t] and without[t]],
        }
        print(f"request {k} (#{pr}): {len(kept)} hidden tests of {len(tests)} candidates", flush=True)
        for test in requests[str(k)]["fail_with_pr"]:
            print(f"  dropped, fails even with the PR: {test}")
        if not kept:
            problems.append(f"request {k} has no hidden tests")
    HIDDEN.write_text(json.dumps({"upstream": UPSTREAM_SHA, "requests": requests}, indent=1) + "\n")
    print(f"wrote {HIDDEN}")

    # A perfect agent: snapshot mK is upstream's code after request K.
    tests = {int(k): entry["tests"] for k, entry in requests.items()}
    with tempfile.TemporaryDirectory() as tmp:
        workspace = Path(tmp)
        sh("git", "init", "-q", cwd=workspace)
        for k in range(len(PRS) + 1):
            for path in workspace.iterdir():
                if path.name != ".git":
                    sh("rm", "-rf", str(path))
            extract(repo, f"ref-{k}", workspace)
            sh(*GIT, "add", "-A", cwd=workspace)
            sh(*GIT, "commit", "-q", "--allow-empty", "-m", f"ref-{k}", cwd=workspace)
            sh(*GIT, "tag", f"m{k:02d}", cwd=workspace)
            if k:
                result = milestone(workspace, f"m{k:02d}", k, python, repo, tests)
                failed = [t for t, ok in result.items() if not ok]
                print(f"perfect agent after request {k}: {len(result) - len(failed)}/{len(result)} hidden tests pass")
                problems += [f"perfect agent fails {t} after request {k}" for t in failed]

    if args.suite:
        with tempfile.TemporaryDirectory() as tmp:
            extract(repo, "ref-0", Path(tmp))
            started = time.time()
            statuses, done = run_tests(Path(tmp), python, parallel=True, timeout=4 * 3600)
            failing = sorted(t for t, s in statuses.items() if s not in PASS + ("skipped",))
            print(f"whole suite on the starting point: {len(statuses)} tests, {len(failing)} failing, "
                  f"{(time.time() - started) / 60:.0f} min")  # fmt: skip
            for test in failing[:20]:
                print("  failing:", test)
            if not statuses:
                problems.append("the whole suite didn't run:\n" + (done.stdout + done.stderr)[-3000:])

    for problem in problems:
        print("PROBLEM:", problem)
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
