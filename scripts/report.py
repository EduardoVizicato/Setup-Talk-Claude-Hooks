#!/usr/bin/env python3
"""Reads .claude/logs/tools.jsonl and prints the closing data slide:
calls per tool, calls per agent, how many were blocked, rough token cost."""
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LOG = os.path.join(ROOT, ".claude", "logs", "tools.jsonl")


def main():
    if not os.path.exists(LOG):
        print(f"No log at {LOG} yet — run a session first.")
        return

    by_tool = {}
    by_agent = {}
    blocked = 0
    total_chars = 0

    with open(LOG, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            tool = e.get("tool_name", "?")
            agent = e.get("agent_type") or "(main)"
            by_tool[tool] = by_tool.get(tool, 0) + 1
            by_agent[agent] = by_agent.get(agent, 0) + 1
            if e.get("success") is False:
                blocked += 1
            total_chars += len(str(e.get("tool_input", "")))

    print("## Calls per tool")
    for tool, count in sorted(by_tool.items(), key=lambda kv: -kv[1]):
        print(f"  {tool}: {count}")

    print("\n## Calls per agent")
    for agent, count in sorted(by_agent.items(), key=lambda kv: -kv[1]):
        print(f"  {agent}: {count}")

    print(f"\n## Blocked (non-success) tool calls: {blocked}")
    print(f"## Rough input token cost: ~{total_chars // 4} tokens "
          f"(input payloads only, {total_chars} chars)")


if __name__ == "__main__":
    main()
