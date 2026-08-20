#!/usr/bin/env python3
import sys, os, re
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, ok

RULES = [
    (r"\brm\s+(-[a-zA-Z]*\s+)*-[a-zA-Z]*[rR][a-zA-Z]*f|\brm\s+-fr\b",
     "Recursive force delete (rm -rf) is blocked. Delete specific files, or ask the human."),
    (r"\bgit\s+push\b.*(--force\b|-f\b)(?!.*--force-with-lease)",
     "git push --force is blocked. Use --force-with-lease, and never on a shared branch."),
    (r"\bgit\s+reset\s+--hard\b",
     "git reset --hard destroys uncommitted work. Use git stash, or ask the human first."),
    (r"\bgit\s+clean\s+-[a-zA-Z]*[fd]",
     "git clean deletes untracked files permanently. Run git clean -n first and show the human."),
    (r"\bgit\s+checkout\s+--\s+\.",
     "git checkout -- . discards all local changes. Use git stash instead."),
    (r"(?i)\bdrop\s+(table|database|schema)\b",
     "DROP statements are blocked in this repo."),
    (r"(?i)\btruncate\s+table\b",
     "TRUNCATE TABLE is blocked in this repo."),
    (r"\bdotnet\s+ef\s+database\s+drop\b",
     "dotnet ef database drop is blocked."),
    (r"\bdotnet\s+ef\s+migrations\s+remove\b",
     "Removing a migration rewrites shared history. Add a corrective migration instead."),
    (r"\bchmod\s+777\b",
     "chmod 777 is blocked."),
    (r">\s*/dev/sda|\bmkfs\b|\bdd\s+if=.*of=/dev/",
     "Raw disk operations are blocked."),
    (r"\bcurl\b[^|]*\|\s*(ba)?sh",
     "curl | sh is blocked. Download, read the script, then run it."),
]


def main():
    data = read_input()
    if data.get("tool_name") != "Bash":
        ok()

    cmd = (data.get("tool_input") or {}).get("command", "")

    for pattern, reason in RULES:
        if re.search(pattern, cmd):
            deny(f"{reason}\n\nBlocked command: {cmd}")

    ok()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"block_destructive.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
