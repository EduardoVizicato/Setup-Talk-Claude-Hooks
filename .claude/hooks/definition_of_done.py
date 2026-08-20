#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, sh, block_stderr, ok, PROJECT_DIR

FLAG = os.path.join(PROJECT_DIR, ".claude", ".dod-attempts")


def main():
    read_input()

    # --- Loop guard: never let this hook block more than twice in a row.
    attempts = 0
    if os.path.exists(FLAG):
        attempts = int(open(FLAG).read().strip() or 0)
    if attempts >= 2:
        os.remove(FLAG)
        print("Definition-of-done gate: 2 failed attempts, letting the turn end so a "
              "human can look. Build/tests are still RED.", file=sys.stderr)
        ok()

    # Only gate when there is actually source to check.
    dirty = sh(["git", "status", "--porcelain"]).stdout
    if not dirty.strip():
        if os.path.exists(FLAG):
            os.remove(FLAG)
        ok()

    build = sh(["dotnet", "build", "--nologo", "-v", "q"], timeout=240)
    if build.returncode != 0:
        open(FLAG, "w").write(str(attempts + 1))
        block_stderr("DEFINITION OF DONE — BUILD FAILED. You are not finished.\n\n"
                     + (build.stdout or "")[-3000:])

    test = sh(["dotnet", "test", "--nologo", "-v", "q"], timeout=600)
    if test.returncode != 0:
        open(FLAG, "w").write(str(attempts + 1))
        block_stderr("DEFINITION OF DONE — TESTS FAILED. You are not finished. "
                     "Fix the failing tests. Do NOT weaken assertions to make them pass.\n\n"
                     + (test.stdout or "")[-3000:])

    if os.path.exists(FLAG):
        os.remove(FLAG)
    ok()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"definition_of_done.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
