# Code walkthrough

What every file in this repo does, and why. The Python hooks get the most
detail since they're the actual subject of the talk.

---

## 1. The demo app (`src/TaskApi`, `tests/TaskApi.Tests`)

Deliberately boring, so the hooks are the interesting part.

### `src/TaskApi/Program.cs`
A .NET 8 minimal API, no controllers/DI ceremony — one file.

- `tasks` — an in-memory `ConcurrentDictionary<Guid, TaskItem>`. No database;
  state resets every run. Thread-safe so concurrent requests don't corrupt it.
- `GET /tasks` — returns all tasks.
- `POST /tasks` — validates `Title` is non-empty (`400` if not), creates a
  `TaskItem` with a new `Guid`, stores it, returns `201 Created`.
- `GET /tasks/{id:guid}` — `200` with the task, or `404`.
- `POST /tasks/{id:guid}/complete` — looks the task up, `404` if missing,
  otherwise replaces it with `task with { IsDone = true }` (a non-destructive
  copy — `TaskItem` is a record) and returns `200`. Calling it twice is safe:
  the second call just re-sets `IsDone = true`, so it's idempotent by
  construction rather than by an explicit "already done" check.
- `public partial class Program { }` at the bottom — makes `Program`
  referenceable from the test project's `WebApplicationFactory<Program>`,
  which needs a type to boot the app in-process for integration tests.

### `src/TaskApi/Models/TaskItem.cs`
One line: `TaskItem` is a C# `record` (`Id`, `Title`, `IsDone`, `CreatedAt`).
Records give free value equality and the `with` non-destructive-copy syntax
used by the `/complete` endpoint above.

### `tests/TaskApi.Tests/TaskEndpointsTests.cs`
xUnit integration tests using `WebApplicationFactory<Program>`, which spins
the whole app up in-process (no real network port) and hands out an
`HttpClient` pointed at it. Each `[Fact]` hits real endpoints and asserts on
real HTTP responses — closer to end-to-end than unit tests, still fast.
Covers: `GET /tasks` returns `200`; completing a task sets `IsDone=true`;
completing twice still returns `200` (idempotency); completing an unknown id
returns `404`.

---

## 2. The agent workflow (`.claude/agents`, `.claude/commands`)

Three subagents, each with a narrow tool allowlist and a single
responsibility, chained by one slash command.

### `.claude/commands/story.md`
The `/story <issue-number>` command. Just an instruction script: run
story-planner and wait for confirmation, then story-implementer, then
story-reviewer, then report branch/commit/PR/coverage. All the actual
behavior lives in the three agent definitions below — this file is only the
orchestration order.

### `.claude/agents/story-planner.md`
Tools: `Bash, Read, Glob, Grep, Write` — no `Edit`, so it can create the plan
file but can't touch existing source. Reads the GitHub issue and the current
code, then writes `.claude/work/<N>-plan.md` with a fixed set of sections
(Acceptance Criteria, Files to change, Implementation steps, Tests required,
Branch name, Out of scope). Told explicitly to read real endpoints rather
than assume, and to flag stories that are too big to be one PR.

### `.claude/agents/story-implementer.md`
Tools: `Read, Write, Edit, Glob, Grep, Bash`. Implements the plan file
exactly, builds/tests after each step, and is explicitly told never to run
`git add/commit/push` or `gh pr create` — that boundary is also mechanically
enforced (see `git_policy.py --role implementer` below), so if the agent
tries anyway, a hook — not just the prompt — stops it.

Note: this file has an **agent-scoped hook block** in its own frontmatter
(`hooks: PreToolUse: ...`), layered on top of the project-wide hooks in
`.claude/settings.json`. It runs `git_policy.py --role implementer` only
while this specific agent is active.

### `.claude/agents/story-reviewer.md`
Tools: `Read, Glob, Grep, Bash` — no `Write`/`Edit`, so it truly can only
inspect, run commands, and use git/gh; it cannot rewrite the implementer's
code to make review pass. It's the only agent allowed to commit, push, and
open a PR. Its own hook block runs `git_policy.py --role reviewer`. Process:
inspect the full diff, run build + coverage, map every acceptance criterion
in the plan to a specific test, run a fixed code-review checklist, and only
then (zero blockers) commit → push → `gh pr create`. If it finds a blocker,
the correct outcome is an unpushed branch and a written finding — not a
forced merge.

---

## 3. The hooks (`.claude/hooks/*.py`) — the actual subject of the talk

All hooks are stdlib-only Python, invoked via `py` (not `python3` — that's
this environment's launcher). Every hook follows the same shape: read JSON
from stdin, decide, emit JSON or exit-code back, and swallow any unexpected
exception so a bug in a hook never crashes the whole session (`except
Exception: sys.exit(0)` at the bottom of every file — "fail open").

Wiring lives in `.claude/settings.json`, which maps each Claude Code
lifecycle event (`PreToolUse`, `PostToolUse`, `Stop`, `SessionStart`, etc.)
to a matcher (which tool/agent it applies to) and the hook command to run.

### `.claude/hooks/_lib.py` — shared helpers, not a hook itself
Every other hook imports from this. Key functions:
- `read_input()` — hooks always receive one JSON object on stdin; this
  parses it (or returns `{}` on garbage/empty input).
- `allow(reason)` / `deny(reason)` — for `PreToolUse` hooks: emit the
  structured JSON Claude Code expects to allow or block a tool call, with a
  human-readable reason Claude will see.
- `add_context(event, text)` — inject text into Claude's context. Must be
  nested under `hookSpecificOutput` — putting it at the top level is
  silently ignored (a real gotcha called out in the comment).
- `block_stderr(message)` — the "exit code 2" mechanism: printing to stderr
  and exiting 2 means different things per event — blocks the call on
  `PreToolUse`, forces Claude to keep working on `Stop`, or surfaces as
  feedback on `PostToolUse`.
- `ok()` — exit 0, no opinion, let the normal flow continue.
- `sh(cmd, ...)` — thin wrapper around `subprocess.run` scoped to the
  project directory.
- `current_branch()` — `git branch --show-current`, used everywhere branch
  identity matters.

### PreToolUse (runs *before* a tool call — can block it)

**`block_destructive.py`** — regex denylist against `Bash` commands only.
Blocks `rm -rf`, `git push --force` (unless `--force-with-lease`), `git
reset --hard`, `git clean -f/-d`, `git checkout -- .`, SQL `DROP`/`TRUNCATE`,
`dotnet ef database drop`/`migrations remove`, `chmod 777`, raw disk writes,
and `curl | sh`. Pure pattern matching — no state, no shelling out.

**`git_policy.py`** — the biggest policy hook, only for `Bash` commands
containing `git` or `gh`. Takes a `--role` argument (`main`, `implementer`,
or `reviewer`, set via the agent-level hook blocks described above):
- Role `implementer` may not `git add/commit/push` or `gh pr create` at all.
- Committing directly on `master`/`main` is blocked (branch must be a
  feature branch first).
- Pushing to `master`/`main` is blocked outright.
- `git checkout -b`/`switch -c` branch names are validated against
  `feature|fix|chore/<issue>-<slug>`.
- Commits require `-m` (no editor-hang risk) and must NOT use `--no-verify`,
  and the message must start with a conventional-commit prefix
  (`feat|fix|test|refactor|chore|docs|perf`).
- `git add .`/`-A` is blocked if an untracked `.env` file exists, to avoid
  accidentally staging secrets.
- `git rebase`, `filter-branch`, and `push --mirror` are always blocked
  (no history rewriting on this repo).

**`git_compress.py --intercept`** — solves a specific context-budget
problem. Claude Code can't rewrite a tool's output after the fact, so to
keep Claude from ever seeing a raw, noisy `git diff` (lockfiles, `.designer.cs`,
`obj/`/`bin/`, minified files, etc.), this hook intercepts any `Bash` command
matching `git diff` and **denies** it, telling Claude to run
`py .claude/hooks/git_compress.py <same args>` instead. Run without
`--intercept`, the script is a CLI: it shells `git diff --numstat`, filters
out noisy paths, sorts by lines changed, then does a second pass with
`git diff -U0` to extract just the changed function/hunk headers (`@@ ... @@`
lines) per file — giving Claude a compact summary instead of full hunks.

**`protect_paths.py`** — for `Write|Edit|NotebookEdit` calls. Denies writes
to `.env*`, key/cert files, `appsettings.Production/Staging.json`,
anything under `.git/`, and `.claude/settings.json` itself (so the hook
configuration can't rewrite itself). Also denies editing an *existing*
EF Core migration file (new migrations are fine — editing a shipped one
rewrites history other developers already applied).

**`mcp_guard.py`** — for any tool named `mcp__<server>__<action>`, matched
in settings.json to `mcp__github__.*`. Logs every MCP call to
`.claude/logs/mcp.jsonl`. Actions matching `merge_pull_request`, `delete_*`,
`*_admin_*`, `create_repository`, `transfer_*` are always denied — those are
judged human-only actions. Actions matching `create_/update_/add_/push_/edit_/
close_/reopen_` are treated as writes: denied if they target a different repo
than `REPO_NAME` (hardcoded to this repo's actual name, per a fix commit —
previously it held a placeholder), or if they target branch `master`/`main`;
otherwise allowed and logged. Read-only MCP calls are always allowed and logged.

### PostToolUse (runs *after* a tool call — can't undo it, but can react)

**`auto_format.py`** — for `Edit(*.cs)`, runs `dotnet format --include <path>`
on the file just edited. Has a debounce: writes a per-file marker under
`.claude/.format-markers/` and skips reformatting if the same file was
formatted less than 2 seconds ago, guarding against a retry loop even though
this hook itself never calls Write/Edit (so it can't recursively retrigger
PostToolUse on its own).

**`secret_scan.py`** — for `Write|Edit` (any file). A **detector, not a
preventer** — by PostToolUse time the write already happened — it re-reads
the file that was just written and regex-scans every line for connection-string
passwords, SQL Server connection strings, `sk-...` API keys, AWS secret keys,
GitHub tokens, and Brazilian CPF numbers (real personal data). If found, exits
2 with instructions to replace it with an obviously fake value before
continuing. (The docstring notes: to actually *prevent* the write, the same
patterns would need to run in `PreToolUse` against `tool_input.content`
instead.)

**`tool_log.py`** — matcher `"*"`, `async: true`. Fire-and-forget audit log:
appends one JSON line per tool call (session id, agent type, tool name,
truncated input, success flag) to `.claude/logs/tools.jsonl`. Because it's
async, Claude Code never waits on it and ignores its output — so it must
never be relied on to block anything (and it isn't; failures are silently
swallowed).

### UserPromptSubmit (runs before each prompt reaches the model)

**`prompt_context.py`** — two jobs. First, scans the literal prompt text for
the same secret patterns as `secret_scan.py` (passwords, connection strings,
API keys, tokens, CPFs) and if found, blocks the prompt entirely — exit 2
means the text never reaches the model at all. Second (if clean), injects a
one-line context string: current branch and count of uncommitted files. This
is the `[repo state] branch=..., uncommitted files=...` line you see prefixed
to every prompt in this session.

### Stop (runs when Claude wants to end its turn — can force it to keep going)

**`definition_of_done.py`** — the enforcement mechanism referenced in
`CLAUDE.md`. If the working tree is clean, does nothing (nothing to verify).
Otherwise runs `dotnet build` then `dotnet test`; if either fails, exits 2
with the failure output, which forces Claude to keep working instead of
ending the turn. Has a **loop guard**: tracks failed attempts in
`.claude/.dod-attempts`; after 2 consecutive failures it gives up and lets
the turn end anyway (rather than trapping Claude — and the user — in an
infinite retry loop when something is genuinely broken).

### SubagentStop (runs when a subagent finishes — can force it to keep going)

**`subagent_gate.py`** — matched to `story-planner|story-implementer|
story-reviewer`, this is a per-role "did you actually do your job" contract
enforced independent of the agent's own prompt:
- `story-planner` must have written a `<N>-plan.md` with `## Acceptance
  Criteria`, `## Tests required`, and `## Branch name` sections present.
- `story-implementer` must show working-tree changes, must not still be on
  `master`/`main`, and must have touched at least one `*Tests.cs` file
  (source-only changes are rejected — every story needs tests).
- `story-reviewer` must have either written `<N>-pr.md` (shipped) or have a
  written `BLOCKER` finding explaining why it didn't ship — silently
  stopping with neither is not allowed.

Any failed check exits 2, which keeps that subagent from stopping until it
satisfies its contract.

### SessionStart / SessionEnd / Notification

**`session_start.py`** — injects context at the start of every session
(`startup|resume|clear`): current branch, `git status`, last 5 commits, open
PRs (via `gh pr list`), and open board issues (via `gh issue list`), plus a
one-line reminder of the 3-agent workflow and who's allowed to commit. This
is the "Session context (loaded by SessionStart hook...)" block seen at the
top of a fresh session. Degrades gracefully (`gh_or_unavailable`) if `gh`
isn't installed or fails.

**`session_end.py`** — on session end, reads back every entry this session
logged to `.claude/logs/tools.jsonl` (filtered by `session_id`), tallies
tool-call counts and failures, and writes a human-readable Markdown report
to `.claude/logs/session-<id>.md` with branch, tool-call breakdown, recent
commits, and PRs opened this session.

**`notify.py`** — OS-level notification on four event types (permission
prompt, idle prompt, agent needs input, agent completed): `notify-send` on
Linux, `osascript` on macOS, a console beep on Windows (falls back to `\a`
bell char if PowerShell isn't available), plus an optional webhook POST
(only for `agent_completed`, only if `CLAUDE_HOOKS_WEBHOOK_URL` is set) —
best-effort, swallows any failure so a broken webhook never breaks the hook.

---

## 4. How it all fits together

`/story <N>` → **story-planner** (writes plan, gated by `subagent_gate.py`
requiring specific sections) → human confirms → **story-implementer**
(writes code+tests, blocked from git writes by `git_policy.py --role
implementer`, gated on completion by `subagent_gate.py` requiring tests
touched and a non-master branch) → **story-reviewer** (inspects, verifies
coverage against acceptance criteria, and is the only one allowed to commit/
push/PR, gated by `subagent_gate.py` requiring either a PR body or a
recorded blocker). Cutting across all three: `block_destructive.py` and
`git_policy.py` stop dangerous or off-policy git/bash commands regardless of
which agent issues them; `protect_paths.py` and `secret_scan.py`/
`prompt_context.py` guard against writing or leaking secrets; `auto_format.py`
keeps C# formatted without anyone asking; `definition_of_done.py` refuses to
let the *main* session end with a red build; and `tool_log.py` +
`session_end.py` leave an audit trail of what happened, for free.
