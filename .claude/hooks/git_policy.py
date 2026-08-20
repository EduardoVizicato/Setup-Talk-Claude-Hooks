#!/usr/bin/env python3
import sys, os, re, argparse
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, ok, current_branch, sh

PROTECTED = ("master", "main")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", default="main")
    args, _ = ap.parse_known_args()

    data = read_input()
    tool = data.get("tool_name", "")
    cmd  = (data.get("tool_input") or {}).get("command", "")
    if tool != "Bash" or not re.search(r"\b(git|gh)\b", cmd):
        ok()

    branch = current_branch()

    if args.role == "implementer" and re.search(r"\bgit\s+(add|commit|push)\b|\bgh\s+pr\s+create\b", cmd):
        deny("The Implementer does not commit, push or open PRs. Finish the code, run "
             "`git status` and `git diff --stat`, report what changed, and stop. The "
             "story-reviewer agent owns the git write path.")

    if re.search(r"\bgit\s+commit\b", cmd) and branch in PROTECTED:
        deny(f"You are on '{branch}'. Create a feature branch first:\n"
             f"  git checkout -b feature/<issue>-<slug>")

    if re.search(r"\bgit\s+push\b", cmd) and re.search(r"\b(origin\s+)?(master|main)\b", cmd):
        deny("Direct push to master is blocked. Push the feature branch and open a PR:\n"
             "  git push -u origin <branch>\n"
             "  gh pr create --base master")

    m = re.search(r"\bgit\s+(checkout\s+-b|switch\s+-c)\s+(\S+)", cmd)
    if m and not re.match(r"^(feature|fix|chore)/\d+-[a-z0-9-]+$", m.group(2)):
        deny(f"Branch '{m.group(2)}' does not match the convention.\n"
             f"Use: feature/<issue-number>-<kebab-case-summary>  e.g. feature/12-add-put-endpoint")

    if re.search(r"\bgit\s+commit\b", cmd):
        if re.search(r"(--no-verify|\s-n\b)", cmd):
            deny("git commit --no-verify is blocked. Fix what the hooks are complaining about.")
        if not re.search(r"(-m|\s-F\b|--file)", cmd):
            deny("git commit with no -m opens an interactive editor and will hang. Use -m.")
        mm = re.search(r"-m\s+[\"'](.+?)[\"']", cmd, re.S)
        if mm and not re.match(r"^(feat|fix|test|refactor|chore|docs|perf)(\(.+?\))?!?:\s", mm.group(1)):
            deny("Use a conventional commit message.\n"
                 "  feat(tasks): add PUT /tasks/{id} (#12)\n"
                 "  fix(tasks): return 400 on empty title (#12)")

    if re.search(r"\bgit\s+add\s+(\.(\s|$)|-A\b)", cmd):
        status = sh(["git", "status", "--porcelain"]).stdout
        env_untracked = any(
            line.startswith("??") and (".env" in line)
            for line in status.splitlines()
        )
        if env_untracked:
            deny("An untracked .env file is present. `git add .`/`-A` would stage it. "
                 "Stage explicit paths instead.")

    if re.search(r"\bgit\s+(rebase|filter-branch)\b|\bgit\s+push\s+--mirror\b", cmd):
        deny("History rewriting is blocked on this repo.")

    ok()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"git_policy.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
