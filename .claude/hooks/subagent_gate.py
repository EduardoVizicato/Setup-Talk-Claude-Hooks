#!/usr/bin/env python3
"""SubagentStop per-agent handoff gate. Different check per agent type,
read from `agent_type` in the input. Exit 2 keeps the subagent from
stopping until its handoff contract is satisfied."""
import sys, os, re, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, sh, block_stderr, ok, PROJECT_DIR

WORK_DIR = os.path.join(PROJECT_DIR, ".claude", "work")


def latest_plan():
    plans = sorted(glob.glob(os.path.join(WORK_DIR, "*-plan.md")), key=os.path.getmtime)
    return plans[-1] if plans else None


def gate_planner():
    plan = latest_plan()
    if not plan:
        block_stderr("SubagentStop gate (story-planner): no plan file was written to "
                     ".claude/work/<N>-plan.md. Write the plan before stopping.")
    text = open(plan, encoding="utf-8").read()
    required = ["## Acceptance Criteria", "## Tests required", "## Branch name"]
    missing = [s for s in required if s not in text]
    if missing:
        block_stderr(f"SubagentStop gate (story-planner): {plan} is missing section(s): "
                     f"{', '.join(missing)}. Add them before stopping.")


def gate_implementer():
    porcelain = sh(["git", "status", "--porcelain"]).stdout
    branch = sh(["git", "branch", "--show-current"]).stdout.strip()
    if not porcelain.strip():
        block_stderr("SubagentStop gate (story-implementer): no working-tree changes were "
                     "found. Did you implement the plan?")
    if branch in ("master", "main"):
        block_stderr("SubagentStop gate (story-implementer): you are still on "
                     f"'{branch}'. Create and switch to the feature branch named in the plan.")
    touched_tests = any(
        re.search(r"Tests?\.cs$", line[3:].strip())
        for line in porcelain.splitlines()
    )
    if not touched_tests:
        block_stderr("SubagentStop gate (story-implementer): you changed source but no "
                     "*Tests.cs file. Every story requires tests for its acceptance criteria.")


def gate_reviewer():
    plan = latest_plan()
    n = None
    if plan:
        m = re.search(r"(\d+)-plan\.md$", plan)
        n = m.group(1) if m else None

    pr_file = os.path.join(WORK_DIR, f"{n}-pr.md") if n else None
    if pr_file and os.path.exists(pr_file):
        return  # shipped, with a PR body written — contract satisfied

    findings_have_blocker = False
    if pr_file:
        for candidate in (pr_file, os.path.join(WORK_DIR, f"{n}-review.md")):
            if os.path.exists(candidate) and "BLOCKER" in open(candidate, encoding="utf-8").read():
                findings_have_blocker = True
                break

    if not findings_have_blocker:
        block_stderr("SubagentStop gate (story-reviewer): you neither wrote a PR body "
                     f"(.claude/work/{n or '<N>'}-pr.md) nor recorded a BLOCKER finding "
                     "explaining why you did not ship. Do one or the other before stopping.")


GATES = {
    "story-planner": gate_planner,
    "story-implementer": gate_implementer,
    "story-reviewer": gate_reviewer,
}


def main():
    data = read_input()
    agent_type = data.get("agent_type", "")
    gate = GATES.get(agent_type)
    if gate:
        gate()
    ok()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        print(f"subagent_gate.py internal error: {e}", file=sys.stderr)
        sys.exit(0)
