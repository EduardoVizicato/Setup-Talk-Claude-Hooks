#!/usr/bin/env python3
"""Measures the real byte/token savings of git_compress.py against a noisy
diff. Creates a throwaway branch with a fake huge lockfile + generated file,
diffs it both ways, then cleans up after itself."""
import os, subprocess, sys, shutil

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HOOK = os.path.join(ROOT, ".claude", "hooks", "git_compress.py")
BENCH_BRANCH = "bench/noisy-diff-tmp"


def run(cmd, **kw):
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, **kw)


def main():
    start_branch = run(["git", "branch", "--show-current"]).stdout.strip()
    if run(["git", "status", "--porcelain"]).stdout.strip():
        print("Working tree is not clean. Commit or stash before benchmarking.", file=sys.stderr)
        sys.exit(1)

    run(["git", "checkout", "-b", BENCH_BRANCH])
    try:
        lockfile = os.path.join(ROOT, "package-lock.json")
        with open(lockfile, "w") as f:
            for i in range(2000):
                f.write(f'  "dep-{i}": {{ "version": "1.0.{i}", "resolved": "https://example/dep-{i}" }},\n')

        generated_dir = os.path.join(ROOT, "src", "TaskApi")
        generated = os.path.join(generated_dir, "Model.designer.cs")
        with open(generated, "w") as f:
            for i in range(1500):
                f.write(f"    public string GeneratedField{i} {{ get; set; }}\n")

        run(["git", "add", "-A"])

        raw = subprocess.run(["git", "diff", "--staged"], cwd=ROOT, capture_output=True, text=True).stdout
        raw_bytes = len(raw.encode("utf-8"))

        compressed = subprocess.run(["py", HOOK, "--staged"], cwd=ROOT, capture_output=True, text=True).stdout
        compressed_bytes = len(compressed.encode("utf-8"))

        raw_tokens = raw_bytes / 4
        compressed_tokens = compressed_bytes / 4
        saved_pct = (1 - compressed_bytes / raw_bytes) * 100 if raw_bytes else 0

        print(f"Raw diff:        {raw_bytes:>8} bytes  (~{raw_tokens:.0f} tokens)")
        print(f"Compressed diff: {compressed_bytes:>8} bytes  (~{compressed_tokens:.0f} tokens)")
        print(f"Saved:           {saved_pct:.1f}%")
    finally:
        run(["git", "reset", "--hard", "HEAD"])
        run(["git", "clean", "-fd", "--", "package-lock.json", "src/TaskApi/Model.designer.cs"])
        run(["git", "checkout", start_branch or "master"])
        run(["git", "branch", "-D", BENCH_BRANCH])


if __name__ == "__main__":
    main()
