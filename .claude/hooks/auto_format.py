#!/usr/bin/env python3
"""PostToolUse formatter for .cs files.

Guard against re-trigger loops: `dotnet format` rewrites the file it just
formatted, which is itself a write. We do not re-invoke the tool ourselves
(the hook only shells out to `dotnet format`, it never calls Write/Edit), so
there is no risk of this hook re-triggering PostToolUse recursively — but we
still skip re-formatting a file we already touched in the last second, in
case a wrapping tool retries the same write.
"""
import sys, os, time
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, sh, block_stderr, ok, PROJECT_DIR

MARKER_DIR = os.path.join(PROJECT_DIR, ".claude", ".format-markers")


def main():
    data = read_input()
    path = (data.get("tool_input") or {}).get("file_path", "")
    if not path.endswith(".cs") or not os.path.exists(path):
        ok()

    os.makedirs(MARKER_DIR, exist_ok=True)
    marker = os.path.join(MARKER_DIR, os.path.basename(path) + ".ts")
    now = time.time()
    if os.path.exists(marker) and (now - os.path.getmtime(marker)) < 2:
        ok()  # formatted this file within the last 2s — avoid a re-format loop
    open(marker, "w").write(str(now))

    r = sh(["dotnet", "format", "--include", path, "--verbosity", "quiet"], timeout=90)
    if r.returncode != 0:
        block_stderr(f"dotnet format failed on {path}:\n{r.stderr[:1500]}")
    ok()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"auto_format.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
