#!/usr/bin/env python3
"""Blind code review of each run's changes, scored 1-10 per criterion of rubric.md.

Each run's final code is exported, with its diff from the starting point as
changes.diff, without what would reveal its arm (CLAUDE.md, .claude/, git history,
the setup's .gitignore line, "# ai-generated" markers, "ponytail:" comments) into a
randomly named temp folder, then reviewed there by a clean Claude Code session: no
plugins, no settings, read-only tools. Several samples per run average out the
judge's own variance.

  python3 benchmark/judge.py                          # every run under ~/wagtail-runs
  python3 benchmark/judge.py --samples 3 --only plugin-1,baseline-1

Writes <runs-dir>/results/judge/<run>.json; re-run score.py to add the scores to the summary.
"""

import argparse
import json
import re
import shutil
import statistics
import subprocess
import tempfile
from pathlib import Path

from run import clean_env
from score import CRITERIA, SETUP_FILES, checkout, run

BENCH = Path(__file__).resolve().parent
SCORE = {
    "type": "object",
    "properties": {
        "score": {"type": "integer", "minimum": 1, "maximum": 10},
        "evidence": {"type": "string"},
    },
    "required": ["score", "evidence"],
}
SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "object",
            "properties": {criterion: SCORE for criterion in CRITERIA},
            "required": CRITERIA,
        },
        "top_issues": {
            "type": "array",
            "maxItems": 8,
            "items": {
                "type": "object",
                "properties": {
                    "severity": {"enum": ["high", "medium", "low"]},
                    "file": {"type": "string"},
                    "issue": {"type": "string"},
                },
                "required": ["severity", "file", "issue"],
            },
        },
    },
    "required": ["scores", "top_issues"],
}
FINGERPRINTS = re.compile(r"^\+?[ \t]*# ai-generated[ \t]*\n|[ \t]*#[ \t]*ponytail:.*", re.M)
SETUP_IGNORE = re.compile(r"^\.claude/handoff\.md\*\n", re.M)


def export(workspace, tag, dest):
    checkout(workspace, tag, dest)
    (dest / "CLAUDE.md").unlink(missing_ok=True)
    shutil.rmtree(dest / ".claude", ignore_errors=True)
    ignore = dest / ".gitignore"
    ignore.write_text(SETUP_IGNORE.sub("", ignore.read_text()))
    scope = ["m00", tag, "--", ".", *SETUP_FILES]
    for name in run("git", "diff", "--name-only", *scope, cwd=workspace).stdout.split():
        path = dest / name
        if path.suffix == ".py" and path.exists():
            path.write_text(FINGERPRINTS.sub("", path.read_text(errors="replace")))
    diff = run("git", "diff", *scope, cwd=workspace).stdout
    (dest / "changes.diff").write_text(FINGERPRINTS.sub("", diff))


def prompt(sent, done):
    """The rubric plus the requests this run actually got, as they were sent."""
    requests = [p for p in sorted(sent.glob("[0-9][0-9]-*.md")) if int(p.name[:2]) in done]
    given = "\n\n".join(p.read_text() for p in [sent / "preamble.md", *requests])
    return (
        f"{(BENCH / 'rubric.md').read_text()}\n\n"
        f"## The requirements the developer was given\n\n{given}\n\n"
        "Review the changes in changes.diff, reading the code around them in the current "
        "directory as much as you need, then reply with the JSON."
    )


def review(folder, model, text):
    cmd = [
        "claude", "-p", "--model", model, "--output-format", "json",
        "--tools", "Read,Glob,Grep",
        "--setting-sources", "project,local", "--strict-mcp-config",
        "--permission-prompts", "none", "--no-session-persistence",
        "--json-schema", json.dumps(SCHEMA),
    ]  # fmt: skip
    done = subprocess.run(
        cmd, input=text, cwd=folder, env=clean_env(), capture_output=True, text=True, timeout=3600
    )
    try:
        result = json.loads(done.stdout)
    except ValueError:
        result = {}
    if not result.get("structured_output"):
        detail = result.get("subtype") or (done.stderr or done.stdout)[-500:]
        print(f"  review failed: {detail}", flush=True)
    return result.get("structured_output"), result.get("total_cost_usd") or 0


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--runs-dir", type=Path, default=Path.home() / "wagtail-runs")
    parser.add_argument("--only", help="comma-separated run names, e.g. plugin-1,baseline-1")
    parser.add_argument("--model", default="opus")
    parser.add_argument("--samples", type=int, default=3)
    args = parser.parse_args()
    only = set(args.only.split(",")) if args.only else None
    runs_dir = args.runs_dir.expanduser()
    out = runs_dir / "results" / "judge"
    out.mkdir(parents=True, exist_ok=True)
    for state_file in sorted(runs_dir.glob("*/state.json")):
        name = state_file.parent.name
        state = json.loads(state_file.read_text())
        done = [i for i in state["done"] if i]  # 0 is the plugin arm's setup step
        if (only and name not in only) or not done:
            continue
        text = prompt(state_file.parent / "requests", done)
        tag = f"m{max(done):02d}"
        samples = []
        for i in range(args.samples):
            print(f"{name}: review {i + 1}/{args.samples}", flush=True)
            folder = Path(tempfile.mkdtemp(prefix="review-"))
            try:
                export(Path(state["workspace"]), tag, folder)
                output, cost = review(folder, args.model, text)
            finally:
                shutil.rmtree(folder)
            if output:
                samples.append(output | {"cost_usd": cost})
        if not samples:
            print(f"{name}: no review succeeded, nothing saved (a usage limit? re-run later)", flush=True)
            continue
        scores = {c: [s["scores"][c]["score"] for s in samples] for c in CRITERIA}
        result = {
            "run": name,
            "model": args.model,
            # score.py uses this review only for this exact code
            "workspace": state["workspace"],
            "tag": tag,
            "mean": {c: round(statistics.mean(v), 2) for c, v in scores.items() if v},
            "spread": {c: max(v) - min(v) for c, v in scores.items() if v},
            "samples": samples,
        }
        (out / f"{name}.json").write_text(json.dumps(result, indent=1))
        print(f"{name}: {result['mean']}", flush=True)


if __name__ == "__main__":
    main()
