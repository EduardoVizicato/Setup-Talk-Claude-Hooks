#!/usr/bin/env python3
import sys, os, re
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, add_context, block_stderr, sh, current_branch

SECRETS = [
    (r"(?i)(password|pwd)\s*=\s*[^\s;]{4,}", "password in a connection string"),
    (r"(?i)server\s*=\s*.+;.*(user id|uid)\s*=", "SQL Server connection string"),
    (r"sk-[A-Za-z0-9]{20,}", "API key"),
    (r"(?i)aws_secret_access_key", "AWS secret"),
    (r"gh[pousr]_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", "CPF (real personal data)"),
]


def main():
    data = read_input()
    prompt = data.get("prompt", "")

    for pattern, label in SECRETS:
        if re.search(pattern, prompt):
            block_stderr(
                f"BLOCKED by UserPromptSubmit hook: your prompt appears to contain a {label}.\n"
                "It was not sent to the model and has been erased from the context.\n"
                "Put the value in .env / user-secrets and reference it by name instead."
            )

    branch = current_branch() or "(detached)"
    dirty  = len([l for l in sh(["git", "status", "--porcelain"]).stdout.splitlines() if l.strip()])
    add_context("UserPromptSubmit",
                f"[repo state] branch={branch}, uncommitted files={dirty}")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"prompt_context.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
