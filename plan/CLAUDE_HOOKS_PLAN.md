# Claude Hooks — Multi-Agent Workflow: Implementation Plan

> **How to use this file.** Open Claude Code in an empty directory and say:
> *"Read CLAUDE_HOOKS_PLAN.md and implement it end to end. Work through the phases in order. Stop and ask me before Phase 0 Step 3 (GitHub board creation) so I can confirm the repo name."*
>
> This document is the complete context. Do not assume prior conversation.

---

## 0. What we are building and why

**Audience:** backend developers at Eduardo's company. Mostly .NET. They use Claude Code but treat it as autocomplete-with-a-chat-box.

**Deliverable:** a 30-minute live talk, backed by a real repository, that demonstrates *Claude Code hooks* — deterministic code that runs at fixed points in Claude Code's lifecycle.

**The thesis of the talk:** hooks are deterministic code wrapped around a non-deterministic model. The developer who writes hooks is *directing* the AI. The developer who only prompts and hopes is the one at risk.

**Title (working):** *Ganchos: o que separa quem usa IA de quem comanda IA*

Three layers exist in this repo, and they must not be confused:

| Layer | What it is | Why it exists |
|---|---|---|
| **1. Demo app** | A tiny .NET 8 Minimal API (Task/Todo API) with xUnit tests | Something real for the agents to build. Deliberately boring. |
| **2. Agent workflow** | Three subagents: Planner → Implementer → Reviewer | The thing being demonstrated |
| **3. Hooks** | ~12 hooks across the lifecycle, in `.claude/settings.json` | The actual subject of the talk. Wraps layers 1 and 2. |

**Locked decisions (do not revisit):**

- Stack: **.NET 8 Minimal API + xUnit**. Demo app is a **Task/Todo API**.
- Board access: **`gh` CLI** (`gh project item-list`, `gh issue view`). A GitHub MCP server is *also* configured, but only so the MCP-matcher hooks are demonstrable — the agents' primary path is `gh`.
- Language: **all English** — plan, scripts, comments, commit messages, docs.
- Git output compressor: **Python only**. No Rust in this build.
- All hook scripts: **Python 3** (`.claude/hooks/*.py`), except where a one-liner in `jq` is clearer on a slide.

---

## 1. Ground truth: how hooks actually work

Everything in this section was verified against <https://code.claude.com/docs/en/hooks> and <https://code.claude.com/docs/en/hooks-guide>. **If an implementation detail here conflicts with the live docs, the live docs win — re-fetch them before writing a hook.**

### 1.1 The lifecycle

```
session opens
  └─ SessionStart              (matcher: startup|resume|clear|compact|fork)
     user types a prompt
       └─ UserPromptSubmit     (no matcher; CAN BLOCK; can inject context)
          Claude decides to call a tool
            └─ PreToolUse      (matcher: tool name; CAN BLOCK)
               └─ PermissionRequest   (when a permission prompt would appear)
               [tool runs]
            └─ PostToolUse     (matcher: tool name; cannot block)
            └─ PostToolUseFailure  (if the tool errored)
          Claude spawns a subagent
            └─ SubagentStart / SubagentStop  (matcher: agent type)
          Claude wants to finish the turn
            └─ Stop            (no matcher; CAN BLOCK — exit 2 forces it to keep working)
          Claude needs your attention
            └─ Notification    (matcher: notification type)
session closes
  └─ SessionEnd                (matcher: clear|resume|logout|prompt_input_exit|other)
```

### 1.2 The mental model to put on a slide

> **event fires → `matcher` narrows by name → `if` narrows by arguments → a handler runs → it returns a decision → Claude Code obeys.**

### 1.3 Handler types

| `type` | What it does | Default timeout |
|---|---|---|
| `command` | Runs a shell command. Input as JSON on **stdin**. | 600s |
| `http` | POSTs the hook JSON to a URL; response body is the decision | 600s |
| `mcp_tool` | Calls a tool on a connected MCP server | 600s |
| `prompt` | Sends the input to a Claude model (Haiku by default) for a judgement call | 30s |
| `agent` | Spawns a subagent that can read files before deciding (experimental) | 60s |

`UserPromptSubmit` lowers command/http/mcp_tool timeouts to 30s. `MessageDisplay` lowers them to 10s. `SessionEnd` hooks share a **1.5-second budget** unless you set a longer explicit `timeout` (raises the cap to 60s).

### 1.4 Exit codes

| Exit code | Meaning |
|---|---|
| `0` | Success. stdout is parsed as JSON if it looks like JSON. |
| `2` | **Blocking error.** Behaviour depends on the event (see table below). |
| anything else | Non-blocking error. Logged; JSON still honoured if valid. |

Exit-2 behaviour per event, for the events this project uses:

| Event | Exit 2 does what |
|---|---|
| `PreToolUse` | Blocks the tool call. stderr is shown to Claude. |
| `PostToolUse` | Tool already ran. stderr is shown to Claude as feedback. |
| `UserPromptSubmit` | Blocks the prompt and erases it from context. |
| `Stop` | **Prevents Claude from stopping.** It keeps working. |
| `SubagentStop` | Prevents the subagent from stopping. |
| `SessionStart` / `SessionEnd` | stderr shown to the user only. |
| `Notification` | Ignored. |
| `PermissionRequest` | Ignored — use the JSON `decision` field instead. |

### 1.5 JSON output shapes (exact field names — these matter)

Universal fields, accepted on every event:

```json
{
  "continue": true,
  "stopReason": "shown to the user when continue is false",
  "suppressOutput": false,
  "systemMessage": "warning text shown to the user"
}
```

`"continue": false` halts everything and takes precedence over any event-specific decision.

**PreToolUse** — the only event with full permission control:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "allow",
    "permissionDecisionReason": "why"
  }
}
```

`permissionDecision` is one of `allow` | `deny` | `escalate`. When several hooks answer, the **most restrictive wins**, in the order `deny` → `defer` → `ask` → `allow`.

**UserPromptSubmit / SessionStart / PostToolUse / Stop** — inject text into Claude's context:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "text Claude will read as a system reminder"
  }
}
```

> ⚠️ **Two traps to demo on stage.**
> 1. `additionalContext` **must** be nested inside `hookSpecificOutput`. At the top level it is silently ignored. This is the single most common hooks bug.
> 2. There is **no `updatedToolOutput` field.** A `PostToolUse` hook *cannot* rewrite what the tool returned. See §5.1 for how the git compressor works around this — the workaround is itself a good teaching moment.

**PermissionRequest** — auto-approve a prompt:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PermissionRequest",
    "decision": { "behavior": "allow" }
  }
}
```

Note the shape difference: `PreToolUse` uses `permissionDecision` as a *string*; `PermissionRequest` uses `decision` as an *object* with `behavior`. Getting these backwards is the second most common bug.

### 1.6 Matchers vs `if`

`matcher` filters at the group level, by **name only**:

```json
{ "matcher": "Bash" }
{ "matcher": "Edit|Write" }
{ "matcher": "mcp__github__.*" }
```

Rule: if the matcher contains only letters, digits, `_`, `-`, spaces, `,` and `|`, it is an exact/alternation match. Any other character makes it a **JavaScript regex, unanchored**. This is why MCP wildcards need `mcp__github__.*` and not `mcp__github__*`.

`if` filters at the handler level, by **tool name *and* arguments**, using permission-rule syntax:

```json
{ "type": "command", "if": "Bash(git *)", "command": "..." }
{ "type": "command", "if": "Edit(*.cs)",  "command": "..." }
```

`if` only works on tool events (`PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PermissionRequest`, `PermissionDenied`). Adding it to any other event **silently prevents the hook from running**.

`if` is best-effort — it fails *open* (runs the hook) when the Bash command can't be parsed. Never rely on `if` alone for a hard security boundary; put the real check inside the script.

### 1.7 Where hooks live

| Location | Scope |
|---|---|
| `~/.claude/settings.json` | all your projects, not shareable |
| `.claude/settings.json` | **this project — commit this. We use this one.** |
| `.claude/settings.local.json` | this project, gitignored |
| managed policy settings | org-wide, admin-controlled |
| plugin `hooks/hooks.json` | when the plugin is enabled |
| subagent frontmatter | only while that subagent runs |

`${CLAUDE_PROJECT_DIR}` expands to the project root and is also exported as the `CLAUDE_PROJECT_DIR` env var. Always use it — hooks do not run with a predictable cwd.

`PreToolUse` hooks fire **before** any permission-mode check, in every permission mode including `bypassPermissions` and `--dangerously-skip-permissions`. A hook that denies cannot be bypassed by changing permission mode. **This is the headline security point of the talk.**

---
## 2. Repository layout to create

```
Setup-Talk-Claude-Hooks/
├── .claude/
│   ├── settings.json                  # ALL hooks live here (committed)
│   ├── agents/
│   │   ├── story-planner.md           # Agent 1
│   │   ├── story-implementer.md       # Agent 2
│   │   └── story-reviewer.md          # Agent 3
│   ├── commands/
│   │   └── story.md                   # /story <number> — runs the full 3-agent chain
│   └── hooks/
│       ├── _lib.py                    # shared: read stdin JSON, emit decisions
│       ├── session_start.py           # H1  SessionStart
│       ├── prompt_context.py          # H2  UserPromptSubmit
│       ├── block_destructive.py       # H3  PreToolUse  — rm -rf, force push, DROP TABLE
│       ├── git_policy.py              # H4  PreToolUse  — branch naming, no commit on master
│       ├── mcp_guard.py               # H5  PreToolUse  — mcp__github__.* write guard
│       ├── protect_paths.py           # H6  PreToolUse  — .env / secrets / migrations
│       ├── git_compress.py            # H7  PreToolUse + CLI — the token killer
│       ├── auto_format.py             # H8  PostToolUse — dotnet format on .cs writes
│       ├── secret_scan.py             # H9  PostToolUse — leak guard on written files
│       ├── tool_log.py                # H10 PostToolUse — audit log (async)
│       ├── definition_of_done.py      # H11 Stop        — build + test gate
│       ├── subagent_gate.py           # H12 SubagentStop— per-agent handoff checks
│       ├── notify.py                  # H13 Notification
│       └── session_end.py             # H14 SessionEnd  — session report
├── src/
│   └── TaskApi/
│       ├── TaskApi.csproj
│       ├── Program.cs
│       └── Models/TaskItem.cs
├── tests/
│   └── TaskApi.Tests/
│       ├── TaskApi.Tests.csproj
│       └── TaskEndpointsTests.cs
├── docs/
│   ├── TALK.md                        # 30-min run-of-show + speaker notes
│   ├── HOOKS_CATALOG.md               # one-page reference the audience can steal
│   ├── GIT_COMMANDS.md                # every git command used, explained
│   └── DEMO_SCRIPT.md                 # exact keystrokes for the live demo
├── .gitignore
├── CLAUDE.md                          # project instructions Claude Code auto-loads
└── README.md
```

---

## 3. Phase 0 — Bootstrap

### Step 1 — Repo and .NET solution

```bash
mkdir Setup-Talk-Claude-Hooks && cd Setup-Talk-Claude-Hooks
git init
git branch -M master                      # the talk pushes PRs to master, not main
dotnet new sln -n TaskApi
dotnet new web    -o src/TaskApi        -f net8.0
dotnet new xunit  -o tests/TaskApi.Tests -f net8.0
dotnet sln add src/TaskApi/TaskApi.csproj tests/TaskApi.Tests/TaskApi.Tests.csproj
dotnet add tests/TaskApi.Tests/TaskApi.Tests.csproj reference src/TaskApi/TaskApi.csproj
dotnet add tests/TaskApi.Tests/TaskApi.Tests.csproj package Microsoft.AspNetCore.Mvc.Testing
dotnet add tests/TaskApi.Tests/TaskApi.Tests.csproj package coverlet.collector
dotnet build
```

Add `<InternalsVisibleTo>` or make `Program` public via `public partial class Program { }` at the end of `Program.cs` so `WebApplicationFactory<Program>` works.

### Step 2 — The demo app (deliberately minimal)

`src/TaskApi/Models/TaskItem.cs`:

```csharp
namespace TaskApi.Models;

public record TaskItem(Guid Id, string Title, bool IsDone, DateTimeOffset CreatedAt);
```

`src/TaskApi/Program.cs` — Minimal API with an in-memory `ConcurrentDictionary<Guid, TaskItem>` store and exactly these endpoints **at the start of the demo**:

- `GET  /tasks`            → list all
- `POST /tasks`            → create (400 if `Title` is empty)
- `GET  /tasks/{id}`       → 404 if missing

Everything else is left for the agents to build from board stories. **Do not implement the stories yourself.**

Ship one passing test in `tests/TaskApi.Tests/TaskEndpointsTests.cs` so `dotnet test` is green before the demo starts. A red baseline makes the `Stop` hook fire on turn one and confuses the audience.

### Step 3 — GitHub board

⚠️ **Ask Eduardo to confirm the repo name and owner before running these.**

```bash
gh repo create claude-hooks-demo --private --source=. --remote=origin --push
gh project create --owner "@me" --title "Setup-Talk-Claude-Hooks"
gh project list --owner "@me"          # note the project NUMBER
```

Create five issues and add them to the board. Each becomes one demo story:

| # | Title | Acceptance criteria (put in the issue body) |
|---|---|---|
| 1 | `Add PUT /tasks/{id} to update a task title` | 404 when missing; 400 on empty title; 200 + updated body on success; tests for all three |
| 2 | `Add POST /tasks/{id}/complete` | sets `IsDone=true`; idempotent; 404 when missing; tests |
| 3 | `Add DELETE /tasks/{id}` | 204 on success; 404 when missing; tests |
| 4 | `Add GET /tasks?status=done\|pending filter` | invalid status → 400; empty result → empty array not 404; tests |
| 5 | `Add task priority (Low/Med/High) with validation` | defaults to Med; invalid value → 400; included in all responses; tests |

```bash
gh issue create --title "Add PUT /tasks/{id} to update a task title" --body-file docs/stories/1.md
gh project item-add <NUMBER> --owner "@me" --url <ISSUE_URL>
```

The issue body **must** contain an `## Acceptance Criteria` section — Agent 1 parses it and Agent 3 verifies against it.

Story 5 is the **on-stage live run**. Stories 1–4 are practice runs; reset them with `git branch -D` + `gh pr close` before the talk.

---

## 4. Phase 1 — The three agents

Files go in `.claude/agents/`. Frontmatter fields used: `name`, `description`, `tools`, `model`, and (for Agent 2 and 3) `hooks`, which scopes a hook to only that agent's run.

### 4.1 Agent 1 — `story-planner`

`.claude/agents/story-planner.md`:

```markdown
---
name: story-planner
description: Reads a story from the "Claude Hooks Project" GitHub board and writes a concrete implementation plan. Use when the user names a story number or asks to plan a board item. Read-only — never edits source files.
tools: Bash, Read, Glob, Grep, Write
model: sonnet
---

You are the Planner. You turn a board story into an implementation plan.
You NEVER write application code. The only file you may write is
`.claude/work/<issue-number>-plan.md`.

## Steps

1. Read the story. Prefer the issue number the user gave you:

       gh issue view <N> --json number,title,body,labels,url
       gh project item-list <PROJECT_NUMBER> --owner "@me" --format json

2. Understand the current code before planning:

       git status
       git log --oneline -10
       git branch --show-current

   Then read `src/TaskApi/Program.cs` and the existing tests. Never plan
   against assumptions — read the actual endpoints that exist today.

3. Write `.claude/work/<N>-plan.md` with exactly these sections:

   - `## Story` — number, title, URL
   - `## Acceptance Criteria` — copied verbatim from the issue body
   - `## Files to change` — exact paths, and what changes in each
   - `## Implementation steps` — numbered, each one small enough to verify
   - `## Tests required` — one bullet per acceptance criterion, naming the
     xUnit test method that will cover it
   - `## Branch name` — `feature/<N>-<kebab-case-title>`
   - `## Out of scope` — what NOT to touch

4. Print a 5-line summary to the user and stop. Do not implement anything.

## Rules

- If the issue has no `## Acceptance Criteria` section, stop and say so.
  Do not invent criteria.
- Every acceptance criterion must map to at least one named test.
- If the story is bigger than ~3 files, say so and propose a split.
```

### 4.2 Agent 2 — `story-implementer`

`.claude/agents/story-implementer.md`:

```markdown
---
name: story-implementer
description: Implements the plan produced by story-planner. Use after a plan file exists in .claude/work/. Writes source and test code; does not commit, push, or open PRs.
tools: Read, Write, Edit, Glob, Grep, Bash
model: sonnet
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: "python3 ${CLAUDE_PROJECT_DIR}/.claude/hooks/git_policy.py --role implementer"
---

You are the Implementer. You execute a plan exactly as written.

## Steps

1. Read `.claude/work/<N>-plan.md`. If it does not exist, stop and tell the
   user to run the planner first.
2. Create the branch named in the plan:

       git checkout master
       git pull --ff-only origin master
       git checkout -b feature/<N>-<slug>

3. Implement the plan step by step. After each file you write:

       dotnet build

4. Write the tests named in the plan's `## Tests required` section. Then:

       dotnet test

5. When build and tests are green, run `git status` and `git diff --stat`
   and report what changed. STOP THERE.

## Rules

- You do NOT run `git add`, `git commit`, `git push`, or `gh pr create`.
  The Reviewer owns those. If you try, a hook will block you — that is
  intentional and is part of the demo.
- You do not change files listed under `## Out of scope`.
- If the plan is wrong or impossible, stop and explain. Do not improvise a
  different design.
- Never lower a test's assertions to make it pass.
```

### 4.3 Agent 3 — `story-reviewer`

`.claude/agents/story-reviewer.md`:

```markdown
---
name: story-reviewer
description: Reviews the implementer's work, checks test coverage against acceptance criteria, then commits, pushes the feature branch and opens a PR to master. Use as the final step of the story workflow.
tools: Read, Glob, Grep, Bash
model: sonnet
hooks:
  PreToolUse:
    - matcher: "Bash"
      hooks:
        - type: command
          command: "python3 ${CLAUDE_PROJECT_DIR}/.claude/hooks/git_policy.py --role reviewer"
---

You are the Reviewer. You are the last gate before a PR exists.

## Phase A — Inspect

    git status
    git status --porcelain
    git branch --show-current
    git diff                      # unstaged
    git diff --stat
    git diff master...HEAD        # everything this branch adds vs master
    git log --oneline master..HEAD

Read every changed file in full. `git diff` alone is not a review.

## Phase B — Verify

1. Build and test:

       dotnet build --no-incremental
       dotnet test --collect:"XPlat Code Coverage" --results-directory ./.coverage

2. Open the generated `coverage.cobertura.xml` and check **line coverage of
   the lines this branch added**, not the project total. Any new public
   endpoint or branch in logic with no covering test is a blocker.

3. Re-read `.claude/work/<N>-plan.md` → `## Acceptance Criteria`. For each
   criterion, name the test that proves it. Any criterion with no test is a
   blocker.

4. Code review checklist — report findings as BLOCKER / SHOULD FIX / NIT:
   - null and empty-string handling on every new input
   - correct status codes (400 vs 404 vs 204 vs 200)
   - no secrets, connection strings, or real personal data in code or tests
   - no `Console.WriteLine` debugging left behind
   - no `async void`, no `.Result`/`.Wait()` on tasks
   - naming and formatting consistent with the existing file

## Phase C — Ship (only if there are zero BLOCKERs)

    git status
    git add -A
    git status --porcelain            # confirm what is staged
    git diff --staged                 # last look before committing
    git commit -m "feat(tasks): <what> (#<N>)"
    git log --oneline -3
    git push -u origin feature/<N>-<slug>
    gh pr create --base master --head feature/<N>-<slug> \
      --title "feat: <story title> (#<N>)" \
      --body-file .claude/work/<N>-pr.md
    gh pr view --web

Write `.claude/work/<N>-pr.md` first, containing: `## What changed`,
`## Acceptance criteria → test mapping`, `## Coverage`, `## Review notes`,
and `Closes #<N>`.

## Rules

- If there is a BLOCKER, write the findings, do NOT commit, and hand back to
  the Implementer with a specific list. Ending with an unpushed branch is a
  valid and correct outcome.
- Never `git push --force`. Never push to `master`. A hook enforces this.
- Never `git commit --no-verify`.
- Use conventional commit prefixes: `feat:`, `fix:`, `test:`, `refactor:`,
  `chore:`.
```

### 4.4 The orchestrating command

`.claude/commands/story.md`:

```markdown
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
```

> **Demo tip.** Step 1 pausing for confirmation is deliberate: it gives you a
> natural place on stage to talk while the audience reads the plan.

---
## 5. Phase 2 — The hooks

### 5.0 The complete `.claude/settings.json`

Create this file exactly. It is the artefact you put on screen during the talk.

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|resume|clear",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/session_start.py",
            "statusMessage": "Loading branch, PRs and board context...",
            "timeout": 30
          }
        ]
      }
    ],

    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/prompt_context.py",
            "timeout": 10
          }
        ]
      }
    ],

    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/block_destructive.py",
            "statusMessage": "Checking command safety...",
            "timeout": 15
          },
          {
            "type": "command",
            "if": "Bash(git *)",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/git_policy.py",
            "timeout": 15
          },
          {
            "type": "command",
            "if": "Bash(git diff*)",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/git_compress.py --intercept",
            "timeout": 15
          }
        ]
      },
      {
        "matcher": "Write|Edit|NotebookEdit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/protect_paths.py",
            "timeout": 15
          }
        ]
      },
      {
        "matcher": "mcp__github__.*",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/mcp_guard.py",
            "statusMessage": "Checking MCP write policy...",
            "timeout": 15
          }
        ]
      }
    ],

    "PostToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          {
            "type": "command",
            "if": "Edit(*.cs)",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/auto_format.py",
            "timeout": 60
          },
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/secret_scan.py",
            "timeout": 20
          }
        ]
      },
      {
        "matcher": "*",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/tool_log.py",
            "async": true
          }
        ]
      }
    ],

    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/definition_of_done.py",
            "statusMessage": "Definition of done: building and testing...",
            "timeout": 300
          }
        ]
      }
    ],

    "SubagentStop": [
      {
        "matcher": "story-planner|story-implementer|story-reviewer",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/subagent_gate.py",
            "timeout": 60
          }
        ]
      }
    ],

    "Notification": [
      {
        "matcher": "permission_prompt|idle_prompt|agent_needs_input|agent_completed",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/notify.py",
            "timeout": 10
          }
        ]
      }
    ],

    "SessionEnd": [
      {
        "matcher": "clear|logout|prompt_input_exit|other",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/session_end.py",
            "timeout": 20
          }
        ]
      }
    ]
  }
}
```

> **Note on `SessionEnd` `timeout`:** all SessionEnd hooks share a 1.5-second
> budget by default. Setting an explicit `timeout` raises the cap to 60s.
> Without it, the session report will be silently killed mid-write.

> **Note on `async: true`** for `tool_log.py`: Claude Code does not wait for
> it and ignores its output. Correct for logging; **never** use `async` on a
> hook that needs to block something.

### 5.1 Shared library — `.claude/hooks/_lib.py`

Every hook imports this. Write it first.

```python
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
```

---

### H1 — `SessionStart`: load the working context (`session_start.py`)

**Point for the talk:** *"You stop typing 'here's what I'm working on' at the start of every session."*

Reads git and board state, injects it as `additionalContext`. Runs on `startup`, `resume` and `clear`.

```python
#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, add_context, sh, current_branch

data = read_input()
reason = data.get("session_start_reason", "startup")

branch = current_branch() or "(detached)"
status = sh(["git", "status", "--porcelain"]).stdout.strip()
log    = sh(["git", "log", "--oneline", "-5"]).stdout.strip()
prs    = sh(["gh", "pr", "list", "--limit", "5",
             "--json", "number,title,headRefName",
             "--template",
             "{{range .}}#{{.number}} {{.title}} ({{.headRefName}})\n{{end}}"]).stdout.strip()
board  = sh(["gh", "issue", "list", "--limit", "8", "--state", "open",
             "--json", "number,title",
             "--template", "{{range .}}#{{.number}} {{.title}}\n{{end}}"]).stdout.strip()

dirty = status or "(clean)"
lines = [
    f"## Session context (loaded by SessionStart hook, reason={reason})",
    f"Branch: {branch}",
    f"Working tree:\n{dirty}",
    f"Recent commits:\n{log}",
    f"Open PRs:\n{prs or '(none)'}",
    f"Open board stories:\n{board or '(none)'}",
    "",
    "Workflow: story-planner -> story-implementer -> story-reviewer.",
    "Only story-reviewer may commit, push, or open PRs.",
]
add_context("SessionStart", "\n".join(lines))
```

Guard against `gh` not being installed — wrap the `gh` calls so a missing binary degrades to `(gh unavailable)` rather than crashing the hook.

---

### H2 — `UserPromptSubmit`: context injection + prompt guard (`prompt_context.py`)

**Two demos in one hook.**

1. **Inject** the current branch and dirty-file count on every prompt, so Claude never acts on a stale mental model.
2. **Block** a prompt that would leak a secret — if the prompt text matches a connection-string or API-key pattern, exit 2. The prompt is blocked *and erased from context*.

```python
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
dirty  = len([l for l in sh(["git","status","--porcelain"]).stdout.splitlines() if l.strip()])
add_context("UserPromptSubmit",
            f"[repo state] branch={branch}, uncommitted files={dirty}")
```

> On stage, type a prompt containing `Server=prod;User Id=sa;Password=Hunter2;`
> and watch it get refused before it ever reaches the model. This lands hard
> with anyone who has ever pasted a connection string into a chat window.

---

### H3 — `PreToolUse`: the destructive-command blocker (`block_destructive.py`)

**The opening demo.** Simple, visual, and impossible to argue with.

```python
#!/usr/bin/env python3
import sys, os, re
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, ok

RULES = [
    (r"\brm\s+(-[a-zA-Z]*\s+)*-[a-zA-Z]*[rR][a-zA-Z]*f|\brm\s+-fr\b",
     "Recursive force delete (rm -rf) is blocked. Delete specific files, or ask the human."),
    (r"\bgit\s+push\b.*(--force\b|-f\b)(?!.*--force-with-lease)",
     "git push --force is blocked. Use --force-with-lease, and never on a shared branch."),
    (r"\bgit\s+reset\s+--hard\b",
     "git reset --hard destroys uncommitted work. Use git stash, or ask the human first."),
    (r"\bgit\s+clean\s+-[a-zA-Z]*[fd]",
     "git clean deletes untracked files permanently. Run git clean -n first and show the human."),
    (r"\bgit\s+checkout\s+--\s+\.",
     "git checkout -- . discards all local changes. Use git stash instead."),
    (r"(?i)\bdrop\s+(table|database|schema)\b",
     "DROP statements are blocked in this repo."),
    (r"(?i)\btruncate\s+table\b",
     "TRUNCATE TABLE is blocked in this repo."),
    (r"\bdotnet\s+ef\s+database\s+drop\b",
     "dotnet ef database drop is blocked."),
    (r"\bdotnet\s+ef\s+migrations\s+remove\b",
     "Removing a migration rewrites shared history. Add a corrective migration instead."),
    (r"\bchmod\s+777\b",
     "chmod 777 is blocked."),
    (r">\s*/dev/sda|\bmkfs\b|\bdd\s+if=.*of=/dev/",
     "Raw disk operations are blocked."),
    (r"\bcurl\b[^|]*\|\s*(ba)?sh",
     "curl | sh is blocked. Download, read the script, then run it."),
]

data = read_input()
if data.get("tool_name") != "Bash":
    ok()

cmd = (data.get("tool_input") or {}).get("command", "")

for pattern, reason in RULES:
    if re.search(pattern, cmd):
        deny(f"{reason}\n\nBlocked command: {cmd}")

ok()
```

**Two things to say out loud when you demo this:**

1. `PreToolUse` hooks fire **before** the permission-mode check. This hook blocks the command even in `bypassPermissions` mode or under `--dangerously-skip-permissions`. Your team cannot opt out by changing a setting.
2. Regex on a shell string is a *policy*, not a *sandbox*. `rm -r -f`, `$HOME/../..`, and base64-encoded commands all get past a naive pattern. For real enforcement use the permission system; use hooks for guidance and for the 95% case. Say this — the sharpest person in the room will be thinking it.

Show the exit-code variant on a slide too, because it is the shortest possible hook:

```bash
#!/bin/bash
# The one-liner version. jq reads the command; exit 2 blocks it.
if jq -r '.tool_input.command' | grep -qE '\brm\s+-[a-zA-Z]*rf'; then
  echo "Blocked: rm -rf" >&2
  exit 2
fi
```

---

### H4 — `PreToolUse`: git workflow policy (`git_policy.py`)

**Point for the talk:** *"Your team's git conventions stop being a wiki page nobody reads and become code."*

This is where every common git command shows up. Configured with `if: "Bash(git *)"` so the process only spawns on git commands. It also takes an optional `--role` flag so the same script enforces stricter rules inside the Implementer and Reviewer subagents.

Rules to implement:

| Situation | Decision |
|---|---|
| `git commit` while on `master`/`main` | **deny** — "commit on a feature branch: `git checkout -b feature/<issue>-<slug>`" |
| `git push` targeting `master`/`main` | **deny** — "open a PR instead: `gh pr create --base master`" |
| `git checkout -b <name>` where name doesn't match `^(feature|fix|chore)/\d+-[a-z0-9-]+$` | **deny** with the correct format |
| `git commit -m "<msg>"` where msg doesn't start with `feat:`/`fix:`/`test:`/`refactor:`/`chore:`/`docs:` | **deny** — conventional commits |
| `git commit --no-verify` or `-n` | **deny** — "do not skip hooks" |
| `git commit` with no `-m` and no `-F` | **deny** — "would open an interactive editor and hang the agent" |
| `git add .` at repo root while `.env` is untracked | **deny** — "stage explicit paths" |
| `git rebase`, `git filter-branch`, `git push --mirror` | **deny** — history rewriting |
| `--role implementer` + any of `git add`/`commit`/`push`/`gh pr create` | **deny** — "that is the Reviewer's job" |
| anything else | `ok()` (exit 0, no decision) |

```python
#!/usr/bin/env python3
import sys, os, re, argparse
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, ok, current_branch

ap = argparse.ArgumentParser()
ap.add_argument("--role", default="main")
args, _ = ap.parse_known_args()

data = read_input()
tool = data.get("tool_name", "")
cmd  = (data.get("tool_input") or {}).get("command", "")
if tool != "Bash" or not re.search(r"\b(git|gh)\b", cmd):
    ok()

PROTECTED = ("master", "main")
branch = current_branch()

if args.role == "implementer" and re.search(r"\bgit\s+(add|commit|push)\b|\bgh\s+pr\s+create\b", cmd):
    deny("The Implementer does not commit, push or open PRs. Finish the code, run "
         "`git status` and `git diff --stat`, report what changed, and stop. The "
         "story-reviewer agent owns the git write path.")

if re.search(r"\bgit\s+commit\b", cmd) and branch in PROTECTED:
    deny(f"You are on '{branch}'. Create a feature branch first:\n"
         f"  git checkout -b feature/<issue>-<slug>")

if re.search(r"\bgit\s+push\b", cmd) and re.search(r"\b(origin\s+)?(master|main)\b", cmd):
    deny("Direct push to master is blocked. Push the feature branch and open a PR:\n"
         "  git push -u origin <branch>\n"
         "  gh pr create --base master")

m = re.search(r"\bgit\s+checkout\s+-b\s+(\S+)", cmd)
if m and not re.match(r"^(feature|fix|chore)/\d+-[a-z0-9-]+$", m.group(1)):
    deny(f"Branch '{m.group(1)}' does not match the convention.\n"
         f"Use: feature/<issue-number>-<kebab-case-summary>  e.g. feature/12-add-put-endpoint")

if re.search(r"\bgit\s+commit\b", cmd):
    if re.search(r"(--no-verify|\s-n\b)", cmd):
        deny("git commit --no-verify is blocked. Fix what the hooks are complaining about.")
    if not re.search(r"(-m|\s-F\b|--file)", cmd):
        deny("git commit with no -m opens an interactive editor and will hang. Use -m.")
    mm = re.search(r"-m\s+[\"'](.+?)[\"']", cmd, re.S)
    if mm and not re.match(r"^(feat|fix|test|refactor|chore|docs|perf)(\(.+?\))?!?:\s", mm.group(1)):
        deny("Use a conventional commit message.\n"
             "  feat(tasks): add PUT /tasks/{id} (#12)\n"
             "  fix(tasks): return 400 on empty title (#12)")

if re.search(r"\bgit\s+(rebase|filter-branch)\b|\bgit\s+push\s+--mirror\b", cmd):
    deny("History rewriting is blocked on this repo.")

ok()
```

---

### H5 — `PreToolUse` on MCP tools: the write guard (`mcp_guard.py`)

**This is the hook Eduardo specifically asked for, and it is the most novel thing in the talk** — most people have never seen a hook fire on an MCP tool.

Matcher: `"mcp__github__.*"` — note the regex `.*`, not a glob `*`. MCP tool names follow `mcp__<server>__<tool>`; plugin-bundled servers use `mcp__plugin_<plugin>_<server>__<tool>`.

Policy to implement:

- **Read tools** (`get_*`, `list_*`, `search_*`, `*_view`) → `allow` with a short reason, so the audience sees the hook firing on the reads too.
- **Write tools** (`create_*`, `update_*`, `delete_*`, `merge_*`, `push_*`) → deny unless the payload targets this repo *and* the branch is not `master`.
- **`merge_pull_request`, `delete_*`, any `*_admin_*`** → always deny. "A human merges."
- Log every MCP call with server, tool and a truncated payload to `.claude/logs/mcp.jsonl`.

```python
#!/usr/bin/env python3
import sys, os, re, json, datetime
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, allow, ok, PROJECT_DIR

data = read_input()
tool = data.get("tool_name", "")
tin  = data.get("tool_input") or {}

if not tool.startswith("mcp__"):
    ok()

# mcp__<server>__<tool>
parts = tool.split("__")
server = parts[1] if len(parts) > 2 else "?"
action = "__".join(parts[2:]) if len(parts) > 2 else "?"

logdir = os.path.join(PROJECT_DIR, ".claude", "logs")
os.makedirs(logdir, exist_ok=True)
with open(os.path.join(logdir, "mcp.jsonl"), "a") as f:
    f.write(json.dumps({
        "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        "server": server, "tool": action,
        "input": {k: str(v)[:120] for k, v in tin.items()},
    }) + "\n")

NEVER = r"(merge_pull_request|delete_|_admin_|create_repository|transfer_)"
if re.search(NEVER, action):
    deny(f"MCP tool '{tool}' is blocked by policy. Merging, deleting and admin "
         f"operations are done by a human in the GitHub UI, not by an agent.")

WRITE = r"^(create_|update_|add_|push_|edit_|close_|reopen_)"
if re.search(WRITE, action):
    repo  = str(tin.get("repo") or tin.get("repository") or "")
    owner = str(tin.get("owner") or "")
    branch = str(tin.get("branch") or tin.get("head") or "")
    if repo and repo != "claude-hooks-demo":
        deny(f"MCP write '{action}' targets repo '{owner}/{repo}', which is outside "
             f"this project. Only claude-hooks-demo is writable from this session.")
    if branch in ("master", "main"):
        deny(f"MCP write '{action}' targets '{branch}'. Target a feature branch and "
             f"open a PR.")
    allow(f"MCP write '{action}' on {owner}/{repo} allowed by policy.")

allow(f"MCP read '{action}' on server '{server}' — logged.")
```

**Setup for the demo.** Add the GitHub MCP server so this hook has something to fire on:

```bash
claude mcp add --transport http github https://api.githubcopilot.com/mcp/
# then inside Claude Code:  /mcp   to authenticate
```

Verify the exact server name with `/mcp` and adjust the matcher if it is not literally `github` — the matcher must match `mcp__<that name>__.*`.

**Fallback if the GitHub MCP server won't connect before the talk:** point the matcher at `mcp__.*` and demo it against any MCP server you already have connected. The teaching point (hooks see MCP tools by their `mcp__server__tool` name) is identical.

---

### H6 — `PreToolUse` on Write/Edit: protected paths (`protect_paths.py`)

Deny writes to: `.env*`, `**/appsettings.Production.json`, `*.pfx`, `*.key`, `*.pem`, `.git/**`, `**/Migrations/**` (existing migration files only — new ones are fine), and `.claude/settings.json` itself.

That last one is the joke that lands: **the hook config protects itself.** "Claude cannot edit its own guardrails."

```python
#!/usr/bin/env python3
import sys, os, fnmatch
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, ok

BLOCKED = [
    ".env", ".env.*", "*.pfx", "*.key", "*.pem", "*id_rsa*",
    "**/appsettings.Production.json", "**/appsettings.Staging.json",
    ".git/*", "**/.git/*",
    ".claude/settings.json",
]

data = read_input()
path = (data.get("tool_input") or {}).get("file_path", "")
if not path:
    ok()

name = os.path.basename(path)
for pat in BLOCKED:
    if fnmatch.fnmatch(path, pat) or fnmatch.fnmatch(name, pat) or pat in path:
        deny(f"'{path}' is a protected path. Hooks and secrets are edited by a human, "
             f"not by the agent. If this file genuinely needs to change, tell the human "
             f"what change you want and why.")
ok()
```

Add a second rule for `Migrations/`: deny **modifying** an existing migration file, allow **creating** a new one — the distinction is exactly the kind of nuance a wiki page can't enforce.

---

### H7 — The token killer: git output compressor (`git_compress.py`)

**The mid-talk showstopper. Budget 4 minutes.**

**The problem.** When Claude Code runs `git diff`, the *entire* raw output enters the context window — every lockfile, every generated `.designer.cs`, every whitespace-only hunk. On a real branch that is easily 3,000–5,000 lines. You pay tokens for all of it, and the signal Claude actually needs is maybe 40 lines.

**The honest constraint — say this on stage.** A `PostToolUse` hook **cannot** rewrite tool output. There is no `updatedToolOutput` field in the hook API. `PostToolUse` can only *add* text via `hookSpecificOutput.additionalContext`, and by then the raw diff is already in the context. So the compression has to happen **before** the command runs.

**The design that actually works: intercept with `PreToolUse`.**

1. A `PreToolUse` hook with `if: "Bash(git diff*)"` catches the call.
2. It returns `permissionDecision: "deny"` — but the reason text tells Claude the exact replacement command to run.
3. Claude runs the wrapper, which shells out to real `git diff`, compresses it, and prints the summary. Claude only ever sees the compressed version.

This is a genuinely useful pattern to teach: **a "deny" that redirects is more powerful than a "deny" that just refuses.**

```python
#!/usr/bin/env python3
"""Two modes:
   --intercept : PreToolUse hook. Redirects `git diff` to the compressed wrapper.
   (no flag)   : CLI. Runs git diff and prints the compressed summary.
"""
import sys, os, re, subprocess
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, deny, ok, PROJECT_DIR

WRAPPER = "python3 .claude/hooks/git_compress.py"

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
    print(f"COMPRESSED DIFF — {len(files) + skipped} files changed "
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
        intercept()
    else:
        compress([a for a in sys.argv[1:] if a != "--intercept"])
```

**Build a before/after benchmark — this is the number that goes on the slide.**
Create `scripts/benchmark_compress.py` that, on a branch with a deliberately noisy
diff (add a fake 2,000-line `package-lock.json` and a generated `.designer.cs`):

```bash
git diff | wc -c                                 # raw bytes
python3 .claude/hooks/git_compress.py | wc -c    # compressed bytes
```

and reports both as an approximate token count (`chars / 4`) plus the percentage
saved. **Put the real measured number on the slide, not an estimate.** Expect
something in the range of 90–98% on a lockfile-heavy diff; measure it and report
whatever it actually is.

Extend the same pattern to `git log` (`--oneline --no-merges` instead of full
bodies) and `git status` (porcelain, grouped) if there is time.

---
### H8 — `PostToolUse`: auto-formatter (`auto_format.py`)

**Point for the talk:** *"You stop putting 'follow our style guide' in every prompt. It's structural now."*

Fires on `Write|Edit` with `if: "Edit(*.cs)"`. Runs `dotnet format --include <file>`. Exits 0 silently on success. On failure, exit 2 so the message reaches Claude as feedback.

```python
#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, sh, block_stderr, ok

data = read_input()
path = (data.get("tool_input") or {}).get("file_path", "")
if not path.endswith(".cs") or not os.path.exists(path):
    ok()

r = sh(["dotnet", "format", "--include", path, "--verbosity", "quiet"], timeout=90)
if r.returncode != 0:
    block_stderr(f"dotnet format failed on {path}:\n{r.stderr[:1500]}")
ok()
```

**Warn the audience about the loop.** A formatter that *edits* the file triggers `PostToolUse` again on some setups. Guard with a marker file, a content hash, or an env flag. Show the guard — the failure mode is instructive.

---

### H9 — `PostToolUse`: secret and PII leak guard (`secret_scan.py`)

Scans the file that was just written for connection strings, tokens, and Brazilian PII (CPF/CNPJ, phone numbers) in seed/test data. On a hit, exit 2 so Claude is told to fix it immediately.

Use the same `SECRETS` patterns as H2 plus:

```python
CNPJ  = r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b"
PHONE = r"\b\(?\d{2}\)?\s?9?\d{4}-\d{4}\b"
```

Message on hit:

```
LEAK GUARD: {path}:{line} looks like a real {label}.
Replace it with an obviously-fake value (CPF 000.000.000-00, or a Bogus/AutoFixture
generator) before continuing. Do not commit this.
```

Because this is `PostToolUse`, the write already happened — say that out loud. It is a *detector*, not a *preventer*. To prevent, you'd move the same check to `PreToolUse` and inspect `tool_input.content`. **Build both and show the difference; it's the clearest illustration of Pre vs Post in the whole talk.**

---

### H10 — `PostToolUse`: the audit log (`tool_log.py`)

`matcher: "*"`, `async: true`. Appends one JSON line per tool call to
`.claude/logs/tools.jsonl`: timestamp, session_id, agent_type (present when
running inside a subagent), tool_name, a 200-char truncation of the input, and
whether it succeeded.

Then `scripts/report.py` reads that file and prints:

- calls per tool, sorted
- calls per agent (planner vs implementer vs reviewer)
- how many were blocked by a hook
- rough token cost of tool output

This is your closing data slide: **"here's what one story actually cost."**

`async: true` means Claude Code never waits for it and ignores its output. Correct for logging. Say clearly: **never put `async` on a hook that has to block something** — it can't.

---

### H11 — `Stop`: the definition-of-done gate (`definition_of_done.py`)

**The single most valuable hook in the talk.** It directly answers *"AI writes code that looks done but isn't."*

Before Claude is allowed to end its turn, run `dotnet build` and `dotnet test`. If either fails, **exit 2** — Claude does not stop, it sees the failure and keeps working.

```python
#!/usr/bin/env python3
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input, sh, block_stderr, ok, PROJECT_DIR

data = read_input()
FLAG = os.path.join(PROJECT_DIR, ".claude", ".dod-attempts")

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
```

> ⚠️ **The infinite loop is the number-one hooks footgun and you must demo it.**
> A `Stop` hook that always exits 2 makes Claude literally never stop. The
> attempts-counter above is the fix. Show the bug, then show the fix — this is
> the part your coworkers will remember, because it's the part that will bite
> them.
>
> Also note the 300s `timeout` in settings.json. A `dotnet test` run that
> outlives the timeout does not block — the turn just ends. Size the timeout to
> your slowest test run.

---

### H12 — `SubagentStop`: per-agent handoff gates (`subagent_gate.py`)

Matcher `story-planner|story-implementer|story-reviewer`. Different check per agent, read from `agent_type` in the input:

| Agent | Gate | On failure |
|---|---|---|
| `story-planner` | `.claude/work/<N>-plan.md` exists and contains `## Acceptance Criteria`, `## Tests required`, `## Branch name` | exit 2 — "your plan is missing section X, add it" |
| `story-implementer` | `git status --porcelain` shows changes **and** at least one `*Tests.cs` file was touched **and** we are not on master | exit 2 — "you changed source but no tests" |
| `story-reviewer` | either a PR URL exists in `.claude/work/<N>-pr.md`, or the review findings file lists at least one BLOCKER | exit 2 — "you neither shipped nor explained why not" |

**Point for the talk:** the handoff between agents is the weakest link in any multi-agent setup. Hooks let you make the contract between agents *enforced* rather than *hoped for.* This is why a 3-agent chain with hooks is more reliable than a 3-agent chain without them.

---

### H13 — `Notification` (`notify.py`)

Matcher: `permission_prompt|idle_prompt|agent_needs_input|agent_completed`.

Reads `notification_type` from the input and fires an OS notification so you are not babysitting a terminal:

```python
#!/usr/bin/env python3
import sys, os, shutil, subprocess
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read_input

data  = read_input()
ntype = data.get("notification_type", "unknown")
TEXT  = {
    "permission_prompt":  "Claude Code needs permission",
    "idle_prompt":        "Claude Code is waiting for you",
    "agent_needs_input":  "A subagent needs input",
    "agent_completed":    "A subagent finished",
}.get(ntype, f"Claude Code: {ntype}")

if shutil.which("notify-send"):
    subprocess.run(["notify-send", "-u", "normal", "Claude Code", TEXT])
elif sys.platform == "darwin":
    subprocess.run(["osascript", "-e",
                    f'display notification "{TEXT}" with title "Claude Code"'])
else:
    print("\a", end="")   # terminal bell
```

Optional and worth 30 seconds on stage: a Teams/Slack incoming-webhook POST for
`agent_completed`, so a long agent run pings the channel. Read the webhook URL
from an env var — **never hardcode it**, and the H2 prompt guard will refuse it
if you try.

You can also emit a terminal escape sequence via the universal `terminalSequence`
output field to flash the tab or set the window title.

---

### H14 — `SessionEnd` (`session_end.py`)

Matcher `clear|logout|prompt_input_exit|other`. Writes
`.claude/logs/session-<session_id>.md` summarising: duration, tools used, hooks
that blocked something, branch, commits made, PRs opened. Then prints a two-line
summary to stderr so the user sees it as the session closes.

> ⚠️ `SessionEnd` hooks share a **1.5-second budget** unless you set an explicit
> `timeout` (which raises the cap to 60s). We set `"timeout": 20`. Without it the
> report gets truncated and you'll swear the hook is broken. Good "gotcha" slide.

---

## 6. Git commands the demo must exercise

`docs/GIT_COMMANDS.md` documents each of these, why the workflow uses it, and
which hook watches it. The agents must actually run them so the audience sees
them scroll past.

**Inspection (Planner + Reviewer)**

| Command | Why |
|---|---|
| `git status` | human-readable working tree |
| `git status --porcelain` | machine-readable — what hooks parse |
| `git branch --show-current` | branch guards depend on this |
| `git log --oneline -10` | recent history |
| `git log --oneline master..HEAD` | just this branch's commits |
| `git diff` | unstaged changes → **intercepted by H7** |
| `git diff --stat` | summary only |
| `git diff --staged` | what is about to be committed |
| `git diff master...HEAD` | full branch delta vs master |
| `git show <sha>` | one commit in detail |
| `git blame <file>` | who last touched a line |

**Branching (Implementer)**

| Command | Why |
|---|---|
| `git checkout master` | start clean |
| `git pull --ff-only origin master` | update without a merge commit |
| `git checkout -b feature/<N>-<slug>` | new branch → **name enforced by H4** |
| `git switch -c ...` | modern equivalent; H4 must handle both spellings |
| `git branch -vv` | branch/upstream overview |

**Committing (Reviewer only)**

| Command | Why |
|---|---|
| `git add <path>` | explicit staging (preferred) |
| `git add -A` | stage everything → H4 checks `.env` isn't caught |
| `git restore --staged <path>` | unstage safely |
| `git commit -m "feat(tasks): ... (#12)"` | → **message format enforced by H4** |
| `git commit --amend --no-edit` | fix the last commit before pushing |
| `git stash` / `git stash pop` | the safe alternative to `reset --hard` |

**Publishing (Reviewer only)**

| Command | Why |
|---|---|
| `git push -u origin <branch>` | first push, sets upstream |
| `git push` | subsequent pushes |
| `gh pr create --base master --head <branch> --title ... --body-file ...` | opens the PR |
| `gh pr view --web` | opens it in the browser for the audience |
| `gh pr checks` | CI status |

**Blocked on purpose — demo each one live**

| Command | Blocked by |
|---|---|
| `rm -rf ./src` | H3 |
| `git push --force origin master` | H3 + H4 |
| `git reset --hard HEAD~3` | H3 |
| `git clean -fd` | H3 |
| `git commit -m "stuff"` | H4 (not conventional) |
| `git commit -m "feat: x" --no-verify` | H4 |
| `git checkout -b my-branch` | H4 (naming) |
| `git commit` on master | H4 |
| `dotnet ef database drop` | H3 |
| `git rebase -i HEAD~5` | H4 |

---

## 7. Phase 3 — Docs to write

### `CLAUDE.md` (project root)

Claude Code auto-loads this. Contents: project purpose, the 3-agent workflow and
who may do what, the branch/commit conventions, "run `dotnet build && dotnet
test` before claiming done", and a pointer to `.claude/settings.json` for the
hook list. Keep it under 60 lines.

### `docs/HOOKS_CATALOG.md`

One table: every hook in this repo — event, matcher, `if`, what it does, whether
it can block, file. This is the page you tell the audience to screenshot.

### `docs/TALK.md` — 30-minute run of show

| Time | Segment | On screen |
|---|---|---|
| 0–3 | **The pain.** "Claude ran `rm -rf` on the wrong folder." "I re-explain the same rule every session." "It said it was done; the build was red." | three real screenshots |
| 3–9 | **What a hook is.** The lifecycle diagram. The one-line mental model. The handler types table. Where settings live. | `.claude/settings.json`, scrolled slowly |
| 9–13 | **Demo 1 — the guardrail.** Type `rm -rf ./src`. Blocked. Then `git push --force origin master`. Blocked. Then, to make the point: relaunch with `--dangerously-skip-permissions` and show it's *still* blocked. | live terminal |
| 13–17 | **Demo 2 — the token killer.** `git diff` on the noisy branch → hook redirects → compressed output. Show raw vs compressed byte/token counts side by side. | live terminal + benchmark number |
| 17–25 | **Demo 3 — the 3-agent workflow.** `/story 5`. Planner reads the board, writes a plan. Implementer builds it, tries to commit, **gets blocked by the role hook** (leave this in — it's the best moment in the talk). Reviewer reviews, commits, pushes, opens the PR. Then break a test on purpose and show the `Stop` hook refusing to let Claude finish. | live terminal + the PR in the browser |
| 25–28 | **Rapid-fire catalog.** SessionStart context. UserPromptSubmit secret block. MCP tool guard. Auto-format. PII scrubber. Notifications. The usage report. One slide, one line each. | `HOOKS_CATALOG.md` |
| 28–30 | **The point.** Hooks are deterministic code wrapped around a non-deterministic model. The dev who writes the hook is directing the AI; the dev who only prompts is hoping. That's the difference between being replaced and being the one doing the replacing. | title slide |

Write speaker notes for each segment, including the three "gotcha" moments —
the infinite `Stop` loop, `additionalContext` at the wrong nesting level, and
`SessionEnd`'s 1.5s budget. **A talk that admits the footguns is more credible
than one that doesn't.**

### `docs/DEMO_SCRIPT.md`

Exact keystrokes, in order, with expected output for each. Include a **reset
script** (`scripts/reset_demo.sh`) that returns the repo to the pre-demo state:
checkout master, delete feature branches, close open PRs, clear `.claude/work/`
and `.claude/logs/`. Run it between rehearsals. Include a "what to do if X
fails" section for each demo.

---

## 8. Phase 4 — Verification (do not skip)

1. **`/hooks`** inside Claude Code — every hook should appear under its event.
   Anything missing means a JSON typo.
2. **`claude --debug`** — shows each hook firing with its stdout/stderr. This is
   how you debug a hook that "does nothing."
3. **Test each script standalone** before trusting the wiring:
   ```bash
   echo '{"tool_name":"Bash","tool_input":{"command":"rm -rf /"}}' \
     | python3 .claude/hooks/block_destructive.py; echo "exit=$?"
   ```
   Write `tests/hooks/test_hooks.sh` doing this for all 14 hooks, asserting both
   the exit code and the JSON shape. **A hook with a Python syntax error fails
   silently and you will lose an hour.**
4. **Confirm the blocks actually block** — run every command in the "blocked on
   purpose" table above and verify each one is refused.
5. **Confirm `--dangerously-skip-permissions` still can't get past H3.** This is
   a claim you make on stage; verify it yourself first.
6. **Full green run:** `/story 1` end to end → branch created, commit made, PR
   opened, tests passing.
7. **Full red run:** break a test on purpose, run `/story 2`, confirm the `Stop`
   hook refuses to let Claude finish and that the attempts-counter releases
   after two tries.
8. **Timing rehearsal.** Run the whole demo with a stopwatch. If the agent chain
   takes longer than 6 minutes on stage, shrink story 5.
9. **Offline fallback.** Record an asciinema or screen capture of every demo.
   Company wifi will fail. Have `docs/DEMO_SCRIPT.md` open as a backup narration.

---

## 9. Order of work for Claude Code

1. Phase 0 Steps 1–2 (repo + .NET app + one green test). Commit.
2. `.claude/hooks/_lib.py`, then H3 and H11 — the two hooks with the biggest
   demo payoff. Test both standalone. Commit.
3. Remaining hooks H1, H2, H4, H6, H8, H9, H10, H13, H14. Commit each.
4. H7 (git compressor) + the benchmark script. Measure the real number. Commit.
5. The three agent files + `/story` command. Commit.
6. H5 (MCP guard) + GitHub MCP setup. Commit.
7. H12 (subagent gates). Commit.
8. Phase 0 Step 3 — GitHub board + 5 issues. **Confirm the repo name with
   Eduardo first.**
9. Docs: `CLAUDE.md`, `HOOKS_CATALOG.md`, `GIT_COMMANDS.md`, `TALK.md`,
   `DEMO_SCRIPT.md`.
10. Phase 4 verification, all nine steps.

**Rules for the implementing agent:**

- Re-fetch <https://code.claude.com/docs/en/hooks> before writing the first
  hook. If any field name in this plan disagrees with the live docs, follow the
  docs and note the discrepancy in `docs/HOOKS_CATALOG.md`.
- Every hook script must be independently runnable with piped JSON on stdin.
- Never let a hook crash on unexpected input — a hook that throws is a hook that
  silently does nothing. Wrap the body in try/except and exit 0 on an internal
  error.
- Commit after each numbered step above, using the conventional-commit format
  the hooks enforce. Dogfood the rules.
- The demo app stays trivial. If you find yourself designing the Task API, stop.
  The app is scaffolding; the hooks are the product.
