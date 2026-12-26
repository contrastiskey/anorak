"""The agent's permission prompt, answered without a person.

run-agent.sh starts the agent in Claude Code's default permission mode with
this as its --permission-prompt-tool, an MCP server over stdio. Whatever an
interactive session would ask a person about comes here instead. The answer is
yes for one thing, an Edit or Write of the repo's own skills under
.claude/skills/ in the agent's worktree, and no for everything else, so the
session behaves like dontAsk plus that one exception.

dontAsk itself cannot have the exception: Claude Code protects .claude/ and,
in that mode, denies a write there before an allow rule or a hook is read.

Usage: python3 approver.py <worktree>
Standard library only, like the rest of the factory's tooling.
"""

import json
import os
import sys

EDITS = {"Edit", "Write", "MultiEdit"}


def decide(root: str, request: dict) -> dict:
    """Returns Claude Code's allow or deny answer for one permission request."""
    given = request.get("input") or {}
    path = given.get("file_path") or ""
    # realpath resolves `..` and symlinks, so neither can reach out of skills/
    if (request.get("tool_name") in EDITS and path
            and os.path.realpath(path).startswith(root + "/.claude/skills/")):
        return {"behavior": "allow", "updatedInput": given}
    return {"behavior": "deny",
            "message": "not on the command list, and only edits to the repo's own "
                       "skills under .claude/skills/ are approved without a person"}


def answer(root: str, message: dict) -> dict | None:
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
        decision = decide(root, message["params"].get("arguments") or {})
        result = {"content": [{"type": "text", "text": json.dumps(decision)}]}
    elif "id" in message:
        return {"jsonrpc": "2.0", "id": message["id"],
                "error": {"code": -32601, "message": f"no method {method}"}}
    else:
        return None
    return {"jsonrpc": "2.0", "id": message["id"], "result": result}


def main() -> None:
    root = os.path.realpath(sys.argv[1])
    for line in sys.stdin:
        reply = answer(root, json.loads(line))
        if reply is not None:
            print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
