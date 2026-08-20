#!/usr/bin/env python3
import sys, os, shutil, subprocess, urllib.request, json
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input

TEXT_MAP = {
    "permission_prompt":  "Claude Code needs permission",
    "idle_prompt":        "Claude Code is waiting for you",
    "agent_needs_input":  "A subagent needs input",
    "agent_completed":    "A subagent finished",
}


def notify_webhook(ntype: str, text: str) -> None:
    url = os.environ.get("CLAUDE_HOOKS_WEBHOOK_URL")
    if not url or ntype != "agent_completed":
        return
    try:
        req = urllib.request.Request(
            url, data=json.dumps({"text": text}).encode(),
            headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=5)
    except Exception:
        pass  # best-effort notification, never fail the hook on it


def main():
    data = read_input()
    ntype = data.get("notification_type", "unknown")
    text = TEXT_MAP.get(ntype, f"Claude Code: {ntype}")

    if shutil.which("notify-send"):
        subprocess.run(["notify-send", "-u", "normal", "Claude Code", text])
    elif sys.platform == "darwin":
        subprocess.run(["osascript", "-e",
                        f'display notification "{text}" with title "Claude Code"'])
    elif sys.platform == "win32":
        try:
            subprocess.run([
                "powershell", "-NoProfile", "-Command",
                f"[console]::beep(800,200)"
            ])
        except Exception:
            print("\a", end="")
    else:
        print("\a", end="")

    notify_webhook(ntype, text)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"notify.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
