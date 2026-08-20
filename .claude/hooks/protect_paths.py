#!/usr/bin/env python3
import sys, os, fnmatch, re
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, ok

BLOCKED = [
    ".env", ".env.*", "*.pfx", "*.key", "*.pem", "*id_rsa*",
    "**/appsettings.Production.json", "**/appsettings.Staging.json",
    ".git/*", "**/.git/*",
    ".claude/settings.json",
]


def main():
    data = read_input()
    path = (data.get("tool_input") or {}).get("file_path", "")
    if not path:
        ok()

    norm = path.replace("\\", "/")
    name = os.path.basename(norm)
    for pat in BLOCKED:
        if fnmatch.fnmatch(norm, pat) or fnmatch.fnmatch(name, pat) or pat.strip("*/") in norm:
            deny(f"'{path}' is a protected path. Hooks and secrets are edited by a human, "
                 f"not by the agent. If this file genuinely needs to change, tell the human "
                 f"what change you want and why.")

    # Existing migration files may not be modified; new ones are fine.
    if re.search(r"/Migrations/", norm) and os.path.exists(path):
        deny(f"'{path}' is an existing EF Core migration. Modifying a shipped migration "
             f"rewrites history other developers already applied. Add a new migration "
             f"instead of editing this one.")

    ok()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"protect_paths.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
