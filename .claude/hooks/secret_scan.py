#!/usr/bin/env python3
"""PostToolUse leak guard. The write already happened by the time this runs —
this is a DETECTOR, not a preventer. To prevent the write, the same patterns
would need to run in PreToolUse against tool_input.content instead."""
import sys, os, re
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, block_stderr, ok

PATTERNS = [
    (r"(?i)(password|pwd)\s*=\s*[^\s;]{4,}", "password in a connection string"),
    (r"(?i)server\s*=\s*.+;.*(user id|uid)\s*=", "SQL Server connection string"),
    (r"sk-[A-Za-z0-9]{20,}", "API key"),
    (r"(?i)aws_secret_access_key", "AWS secret"),
    (r"gh[pousr]_[A-Za-z0-9]{20,}", "GitHub token"),
    (r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", "CPF (real personal data)"),
    (r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b", "CNPJ (real personal data)"),
    (r"\b\(?\d{2}\)?\s?9?\d{4}-\d{4}\b", "phone number (real personal data)"),
]


def main():
    data = read_input()
    path = (data.get("tool_input") or {}).get("file_path", "")
    if not path or not os.path.exists(path):
        ok()

    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except OSError:
        ok()

    for i, line in enumerate(lines, start=1):
        for pattern, label in PATTERNS:
            if re.search(pattern, line):
                block_stderr(
                    f"LEAK GUARD: {path}:{i} looks like a real {label}.\n"
                    "Replace it with an obviously-fake value (CPF 000.000.000-00, or a "
                    "Bogus/AutoFixture generator) before continuing. Do not commit this."
                )

    ok()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"secret_scan.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
