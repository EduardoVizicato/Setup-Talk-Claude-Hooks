#!/usr/bin/env python3
import sys, os, json, datetime
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, sh, current_branch, PROJECT_DIR

LOG_DIR = os.path.join(PROJECT_DIR, ".claude", "logs")
TOOLS_LOG = os.path.join(LOG_DIR, "tools.jsonl")


def load_tool_entries(session_id):
    if not os.path.exists(TOOLS_LOG):
        return []
    entries = []
    with open(TOOLS_LOG, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not session_id or e.get("session_id") == session_id:
                entries.append(e)
    return entries


def main():
    data = read_input()
    session_id = data.get("session_id", "unknown")
    reason = data.get("reason", "other")

    entries = load_tool_entries(session_id)
    tool_counts = {}
    blocked = 0
    for e in entries:
        name = e.get("tool_name", "?")
        tool_counts[name] = tool_counts.get(name, 0) + 1
        if e.get("success") is False:
            blocked += 1

    branch = current_branch() or "(detached)"
    commits = sh(["git", "log", "--oneline", "-10"]).stdout.strip()
    prs = sh(["gh", "pr", "list", "--author", "@me", "--limit", "5",
              "--json", "number,title,url",
              "--template", "{{range .}}#{{.number}} {{.title}} {{.url}}\n{{end}}"]).stdout.strip()

    os.makedirs(LOG_DIR, exist_ok=True)
    report_path = os.path.join(LOG_DIR, f"session-{session_id}.md")
    tool_lines = [f"- {name}: {count}"
                  for name, count in sorted(tool_counts.items(), key=lambda kv: -kv[1])] or ["(none logged)"]
    lines = [
        f"# Session report — {session_id}",
        f"Ended: {datetime.datetime.now().isoformat(timespec='seconds')} (reason={reason})",
        f"Branch: {branch}",
        "",
        "## Tool calls",
        *tool_lines,
        f"\nNon-success tool results: {blocked}",
        "",
        "## Recent commits",
        commits or "(none)",
        "",
        "## Open PRs authored this session",
        prs or "(none)",
    ]
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    total_calls = sum(tool_counts.values())
    print(f"Session report written to {report_path}", file=sys.stderr)
    print(f"{total_calls} tool calls, {blocked} non-success, branch={branch}", file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"session_end.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
