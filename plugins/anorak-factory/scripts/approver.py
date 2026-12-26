"""The agent's permission prompt, answered without a person.

run-agent.sh starts the agent in Claude Code's default permission mode with
this as its --permission-prompt-tool, an MCP server over stdio. Whatever an
interactive session would ask a person about comes here instead. The answer is
yes for two things and no for everything else, so the session behaves like
dontAsk plus two exceptions:

- an Edit or Write of the repo's own skills under .claude/skills/ in the
  agent's worktree;
- a Bash command Claude Code's own matcher turned down although every part of
  it is on the config's agent.bash list once leading `NAME=value` assignments
  and an `env` are stripped. Claude Code does not match
  `IS_LOCAL=true python manage.py test` against `python *`, and a repo whose
  tests need such variables could not run them at all.

dontAsk itself cannot carry these: Claude Code protects .claude/ and, in that
mode, denies a write there before an allow rule or a hook is read.

Usage: python3 approver.py <worktree> [<factory config>]
Standard library only, like the rest of the factory's tooling.
"""

import fnmatch
import json
import os
import re
import shlex
import sys

EDITS = {"Edit", "Write", "MultiEdit"}
SEPARATORS = {";", "&&", "||", "|"}
REDIRECTS = {">", ">>", "<", ">&", "&>", "<&", ">|"}
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
# variables that change which program runs, not how it runs
STEERING = re.compile(r"(PATH|LD_[A-Z_]*|DYLD_[A-Z_]*)=")


def matches(command: str, patterns: list[str]) -> bool:
    """Whether one simple command fits an agent.bash pattern, as Claude Code reads them."""
    return any(fnmatch.fnmatchcase(command, pattern)
               or (pattern.endswith(" *") and command == pattern[:-2])
               for pattern in patterns)


def command_allowed(command: str, patterns: list[str]) -> bool:
    """Whether every part of a shell command is on the list once env assignments are stripped.

    Anything this cannot judge safely is refused rather than guessed at:
    command substitution, subshells, heredocs, background jobs and quotes
    that do not close.
    """
    if not patterns or any(mark in command for mark in ("`", "$(", "<(", ">(", "<<", "\n")):
        return False
    try:
        lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:
        return False
    parts, current, skip_target = [], [], False
    for token in tokens:
        if skip_target:
            skip_target = False
        elif token in SEPARATORS:
            parts.append(current); current = []
        elif token in REDIRECTS:
            skip_target = True
        elif token in {"(", ")", "&"} or set(token) <= set("();&|<>"):
            return False
        else:
            current.append(token)
    parts.append(current)
    for words in parts:
        if words and words[0] == "env":
            words = words[1:]
            if words and words[0].startswith("-"):
                return False
        while words and ASSIGNMENT.match(words[0]):
            if STEERING.match(words[0]):
                return False
            words = words[1:]
        if not words or not matches(" ".join(words), patterns):
            return False
    return True


def decide(root: str, request: dict, patterns: list[str] | None = None) -> dict:
    """Returns Claude Code's allow or deny answer for one permission request."""
    given = request.get("input") or {}
    path = given.get("file_path") or ""
    tool = request.get("tool_name")
    # realpath resolves `..` and symlinks, so neither can reach out of skills/
    if (tool in EDITS and path
            and os.path.realpath(path).startswith(root + "/.claude/skills/")):
        return {"behavior": "allow", "updatedInput": given}
    if tool == "Bash" and command_allowed(given.get("command") or "", patterns or []):
        return {"behavior": "allow", "updatedInput": given}
    return {"behavior": "deny",
            "message": "not on the command list, and only edits to the repo's own "
                       "skills under .claude/skills/ are approved without a person"}


def answer(root: str, message: dict, patterns: list[str] | None = None) -> dict | None:
    """The JSON-RPC reply to one message, or None for a notification."""
    method = message.get("method")
    if method == "initialize":
        result = {"protocolVersion": message["params"].get("protocolVersion", "2025-06-18"),
                  "capabilities": {"tools": {}},
                  "serverInfo": {"name": "anorak-factory", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [{
            "name": "approve",
            "description": "Decides a permission request for the factory's agent.",
            "inputSchema": {"type": "object", "properties": {
                "tool_name": {"type": "string"},
                "input": {"type": "object"},
                "tool_use_id": {"type": "string"},
            }},
        }]}
    elif method == "tools/call":
        decision = decide(root, message["params"].get("arguments") or {}, patterns)
        result = {"content": [{"type": "text", "text": json.dumps(decision)}]}
    elif "id" in message:
        return {"jsonrpc": "2.0", "id": message["id"],
                "error": {"code": -32601, "message": f"no method {method}"}}
    else:
        return None
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def main() -> None:
    root = os.path.realpath(sys.argv[1])
    patterns: list[str] = []
    if len(sys.argv) > 2:
        try:
            with open(sys.argv[2]) as config:
                patterns = json.load(config).get("agent", {}).get("bash") or []
        except (OSError, ValueError):
            patterns = []   # an unreadable config approves no command
    for line in sys.stdin:
        reply = answer(root, json.loads(line), patterns)
        if reply is not None:
            print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
