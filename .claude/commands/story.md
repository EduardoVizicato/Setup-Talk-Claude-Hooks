---
description: Run the full 3-agent workflow for a board story
argument-hint: <issue-number>
---

Run the complete story workflow for issue #$1.

1. Use the `story-planner` subagent to read issue #$1 from the
   "Claude Hooks Project" board and write `.claude/work/$1-plan.md`.
   Show me the plan summary and WAIT for my confirmation.
2. Use the `story-implementer` subagent to implement that plan.
3. Use the `story-reviewer` subagent to review, commit, push and open the PR.

Report at the end: branch name, commit SHA, PR URL, and the coverage number.
