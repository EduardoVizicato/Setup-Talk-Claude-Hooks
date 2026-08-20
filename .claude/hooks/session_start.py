#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, add_context, sh, current_branch


def gh_or_unavailable(cmd, label):
    try:
        r = sh(cmd)
        return r.stdout.strip() if r.returncode == 0 else f"({label} unavailable)"
    except FileNotFoundError:
        return f"({label} unavailable)"


def main():
    data = read_input()
    reason = data.get("session_start_reason", "startup")

    branch = current_branch() or "(detached)"
    status = sh(["git", "status", "--porcelain"]).stdout.strip()
    log    = sh(["git", "log", "--oneline", "-5"]).stdout.strip()
    prs    = gh_or_unavailable(
        ["gh", "pr", "list", "--limit", "5",
         "--json", "number,title,headRefName",
         "--template",
         "{{range .}}#{{.number}} {{.title}} ({{.headRefName}})\n{{end}}"],
        "gh pr list")
    board  = gh_or_unavailable(
        ["gh", "issue", "list", "--limit", "8", "--state", "open",
         "--json", "number,title",
         "--template", "{{range .}}#{{.number}} {{.title}}\n{{end}}"],
        "gh issue list")

    dirty = status or "(clean)"
    lines = [
        f"## Session context (loaded by SessionStart hook, reason={reason})",
        f"Branch: {branch}",
        f"Working tree:\n{dirty}",
        f"Recent commits:\n{log}",
        f"Open PRs:\n{prs or '(none)'}",
        f"Open board stories:\n{board or '(none)'}",
        "",
        "Workflow: story-planner -> story-implementer -> story-reviewer.",
        "Only story-reviewer may commit, push, or open PRs.",
    ]
    add_context("SessionStart", "\n".join(lines))


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"session_start.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
