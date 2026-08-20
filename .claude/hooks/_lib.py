"""Shared helpers for Claude Code hooks. Python 3.8+, stdlib only."""
import json
import os
import sys
import subprocess

PROJECT_DIR = os.environ.get("CLAUDE_PROJECT_DIR", os.getcwd())


def read_input() -> dict:
    """Hook input always arrives as a single JSON object on stdin."""
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        return {}


def emit(payload: dict) -> None:
    """Print JSON to stdout and exit 0."""
    print(json.dumps(payload))
    sys.exit(0)


def allow(reason: str = "") -> None:
    emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "allow",
        "permissionDecisionReason": reason,
    }})


def deny(reason: str) -> None:
    """Block a PreToolUse tool call with an explanation Claude will read."""
    emit({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }})


def add_context(event: str, text: str) -> None:
    """Inject text into Claude's context.
    NOTE: additionalContext MUST be nested inside hookSpecificOutput.
    At the top level it is silently ignored."""
    emit({"hookSpecificOutput": {
        "hookEventName": event,
        "additionalContext": text,
    }})


def block_stderr(message: str) -> None:
    """Exit 2: on PreToolUse blocks the call; on Stop forces Claude to keep
    working; on PostToolUse shows this text to Claude as feedback."""
    print(message, file=sys.stderr)
    sys.exit(2)


def ok() -> None:
    """No decision. The normal flow applies."""
    sys.exit(0)


def sh(cmd: list, cwd: str = None, timeout: int = 120):
    return subprocess.run(cmd, cwd=cwd or PROJECT_DIR, capture_output=True,
                          text=True, timeout=timeout)


def current_branch() -> str:
    r = sh(["git", "branch", "--show-current"])
    return r.stdout.strip()
