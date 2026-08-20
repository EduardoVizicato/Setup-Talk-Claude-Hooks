#!/usr/bin/env python3
"""Two modes:
   --intercept : PreToolUse hook. Redirects `git diff` to the compressed wrapper.
   (no flag)   : CLI. Runs git diff and prints the compressed summary.

PostToolUse cannot rewrite tool output (no updatedToolOutput field), so
compression has to happen before the real command runs: this hook denies the
raw `git diff` call and tells Claude the exact replacement command to run
instead. Claude only ever sees the compressed version.
"""
import sys, os, re, subprocess
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, ok, PROJECT_DIR

WRAPPER = "py .claude/hooks/git_compress.py"

NOISE = [
    r"package-lock\.json$", r"yarn\.lock$", r"\.csproj\.user$",
    r"\.designer\.cs$", r"\.g\.cs$", r"\.generated\.cs$",
    r"/obj/", r"/bin/", r"\.min\.(js|css)$", r"\.svg$", r"\.snap$",
]


def is_noise(path: str) -> bool:
    return any(re.search(p, path, re.I) for p in NOISE)


def intercept():
    data = read_input()
    cmd = (data.get("tool_input") or {}).get("command", "")
    if not re.search(r"\bgit\s+diff\b", cmd):
        ok()
    if "git_compress.py" in cmd:      # our own wrapper — let it through
        ok()
    args = cmd.split("git diff", 1)[1].strip()
    deny(
        "Raw `git diff` floods the context with lockfiles, generated code and "
        "whitespace hunks — thousands of tokens you do not need.\n\n"
        f"Run this instead:\n  {WRAPPER} {args}\n\n"
        "It returns the same information, compressed: a per-file +/- summary, "
        "the names of changed functions, and full hunks only for files that "
        "actually matter."
    )


def compress(argv):
    raw = subprocess.run(["git", "diff", "--numstat"] + argv,
                         cwd=PROJECT_DIR, capture_output=True, text=True).stdout
    files, skipped, total_add, total_del = [], 0, 0, 0
    for line in raw.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        add, dele, path = parts
        add = 0 if add == "-" else int(add)
        dele = 0 if dele == "-" else int(dele)
        total_add += add
        total_del += dele
        if is_noise(path):
            skipped += 1
            continue
        files.append((path, add, dele))

    files.sort(key=lambda f: -(f[1] + f[2]))
    print(f"COMPRESSED DIFF - {len(files) + skipped} files changed "
          f"(+{total_add}/-{total_del}), {skipped} generated/lock files omitted\n")
    for path, add, dele in files:
        print(f"  {path}  (+{add}/-{dele})")

    print("\nChanged symbols:")
    hunks = subprocess.run(["git", "diff", "-U0"] + argv,
                           cwd=PROJECT_DIR, capture_output=True, text=True).stdout
    cur = None
    for line in hunks.splitlines():
        if line.startswith("+++ b/"):
            cur = line[6:]
        m = re.match(r"^@@ .*@@\s*(.+)$", line)
        if m and cur and not is_noise(cur):
            print(f"  {cur}: {m.group(1).strip()[:90]}")

    print("\nFor a full hunk on one file:  git diff -- <path>")


if __name__ == "__main__":
    if "--intercept" in sys.argv:
        try:
            intercept()
        except SystemExit:
            raise
        except Exception as e:
            print(f"git_compress.py internal error: {e}", file=sys.stderr)
            sys.exit(0)
    else:
        compress([a for a in sys.argv[1:] if a != "--intercept"])
