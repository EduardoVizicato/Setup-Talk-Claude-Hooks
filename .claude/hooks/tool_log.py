#!/usr/bin/env python3
"""PostToolUse audit log. matcher: "*", async: true — Claude Code never waits
for this and ignores its output. Never put `async` on a hook that has to
block something; it can't."""
import sys, os, json, datetime
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, PROJECT_DIR

LOG_DIR = os.path.join(PROJECT_DIR, ".claude", "logs")
LOG_FILE = os.path.join(LOG_DIR, "tools.jsonl")


def main():
    data = read_input()
    os.makedirs(LOG_DIR, exist_ok=True)

    entry = {
        "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        "session_id": data.get("session_id"),
        "agent_type": data.get("agent_type"),
        "tool_name": data.get("tool_name"),
        "tool_input": str(data.get("tool_input"))[:200],
        "success": data.get("tool_response", {}).get("success", True)
                   if isinstance(data.get("tool_response"), dict) else True,
    }
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass  # async, logging-only — never let a failure surface anywhere
    sys.exit(0)
