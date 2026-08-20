#!/usr/bin/env python3
"""PreToolUse guard for MCP tool calls, matched by mcp__<server>__.* .
Reads: allowed and logged. Writes: allowed only against this repo and off
master/main. Merges, deletes and admin operations: always denied."""
import sys, os, re, json, datetime
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, allow, ok, PROJECT_DIR

REPO_NAME = "Setup-Talk-Claude-Hooks"


def main():
    data = read_input()
    tool = data.get("tool_name", "")
    tin = data.get("tool_input") or {}

    if not tool.startswith("mcp__"):
        ok()

    # mcp__<server>__<tool>
    parts = tool.split("__")
    server = parts[1] if len(parts) > 2 else "?"
    action = "__".join(parts[2:]) if len(parts) > 2 else "?"

    logdir = os.path.join(PROJECT_DIR, ".claude", "logs")
    os.makedirs(logdir, exist_ok=True)
    with open(os.path.join(logdir, "mcp.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "ts": datetime.datetime.now().isoformat(timespec="seconds"),
            "server": server, "tool": action,
            "input": {k: str(v)[:120] for k, v in tin.items()},
        }) + "\n")

    NEVER = r"(merge_pull_request|delete_|_admin_|create_repository|transfer_)"
    if re.search(NEVER, action):
        deny(f"MCP tool '{tool}' is blocked by policy. Merging, deleting and admin "
             f"operations are done by a human in the GitHub UI, not by an agent.")

    WRITE = r"^(create_|update_|add_|push_|edit_|close_|reopen_)"
    if re.search(WRITE, action):
        repo = str(tin.get("repo") or tin.get("repository") or "")
        owner = str(tin.get("owner") or "")
        branch = str(tin.get("branch") or tin.get("head") or "")
        if repo and repo != REPO_NAME:
            deny(f"MCP write '{action}' targets repo '{owner}/{repo}', which is outside "
                 f"this project. Only {REPO_NAME} is writable from this session.")
        if branch in ("master", "main"):
            deny(f"MCP write '{action}' targets '{branch}'. Target a feature branch and "
                 f"open a PR.")
        allow(f"MCP write '{action}' on {owner}/{repo} allowed by policy.")

    allow(f"MCP read '{action}' on server '{server}' — logged.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"mcp_guard.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
