# Hooks catalog

Every hook in this repo, at a glance. Screenshot this page.

Platform note: the plan this repo was built from used `python3` in every
hook command. This Windows environment has no `python3` on `PATH`, only the
`py` launcher (Python 3.14). `.claude/settings.json` and every command below
use `py` instead — same scripts, same behavior, just a different
interpreter name.

| # | Event | Matcher | `if` | Script | What it does | Can block? |
|---|---|---|---|---|---|---|
| H1 | `SessionStart` | `startup\|resume\|clear` | — | `session_start.py` | Injects branch, dirty files, recent commits, open PRs and open board issues as context. | No — informational only |
| H2 | `UserPromptSubmit` | (none) | — | `prompt_context.py` | Injects `branch`/`uncommitted files`; blocks and erases prompts that look like they contain a connection string, API key, GitHub token, or CPF. | Yes — exit 2 blocks the prompt |
| H3 | `PreToolUse` | `Bash` | — | `block_destructive.py` | Blocks `rm -rf`, `git push --force`, `git reset --hard`, `git clean -f/-d`, `DROP`/`TRUNCATE`, `dotnet ef database drop`, `chmod 777`, raw disk ops, `curl \| sh`. Fires even under `--dangerously-skip-permissions`. | Yes — `permissionDecision: deny` |
| H4 | `PreToolUse` | `Bash` | `Bash(git *)` | `git_policy.py` | Enforces branch naming, no commits on master, no direct push to master, conventional commit messages, no `--no-verify`, no `git add .`/`-A` over an untracked `.env`, no history rewriting. `--role implementer` additionally blocks all git-write commands for that agent. | Yes |
| H5 | `PreToolUse` | `mcp__github__.*` | — | `mcp_guard.py` | Allows + logs MCP reads. Allows MCP writes only against this repo, off `master`/`main`. Always denies merge/delete/admin/create_repository/transfer. Logs every call to `.claude/logs/mcp.jsonl`. | Yes |
| H6 | `PreToolUse` | `Write\|Edit\|NotebookEdit` | — | `protect_paths.py` | Denies writes to `.env*`, `*.pfx/*.key/*.pem`, `appsettings.{Production,Staging}.json`, `.git/*`, existing `Migrations/*` files, and `.claude/settings.json` itself. | Yes |
| H7 | `PreToolUse` | `Bash` | `Bash(git diff*)` | `git_compress.py --intercept` | Redirects raw `git diff` to a compressed wrapper (per-file +/- summary, changed symbol names, generated/lock files omitted). Measured **99.9%** byte reduction on a synthetic noisy diff (`scripts/benchmark_compress.py`). | Yes — the "deny" carries the redirect |
| H8 | `PostToolUse` | `Write\|Edit` | `Edit(*.cs)` | `auto_format.py` | Runs `dotnet format --include <file>` after every `.cs` write/edit. | Yes — exit 2 surfaces format failures |
| H9 | `PostToolUse` | `Write\|Edit` | — | `secret_scan.py` | Scans the file just written for connection strings, tokens, CPF/CNPJ, phone numbers. **Detector, not preventer** — the write already happened; compare to H2. | Yes — exit 2 as feedback |
| H10 | `PostToolUse` | `*` | — | `tool_log.py` (`async: true`) | Appends one JSON line per tool call to `.claude/logs/tools.jsonl`: timestamp, session/agent, tool name, truncated input, success. Feeds `scripts/report.py`. | No — async, output ignored |
| H11 | `Stop` | (none) | — | `definition_of_done.py` | Runs `dotnet build` + `dotnet test` before Claude may end its turn. Red build/tests → exit 2, Claude keeps working. Two-attempt loop guard prevents an infinite `Stop` loop. | Yes — the most consequential block in the repo |
| H12 | `SubagentStop` | `story-planner\|story-implementer\|story-reviewer` | — | `subagent_gate.py` | Per-agent handoff contract: planner's plan file has required sections; implementer touched a `*Tests.cs` file and is off master; reviewer either wrote a PR body or recorded a BLOCKER. | Yes |
| H13 | `Notification` | `permission_prompt\|idle_prompt\|agent_needs_input\|agent_completed` | — | `notify.py` | OS notification (or terminal bell) so you aren't babysitting a terminal. Optional webhook POST on `agent_completed` via `CLAUDE_HOOKS_WEBHOOK_URL` env var. | No |
| H14 | `SessionEnd` | `clear\|logout\|prompt_input_exit\|other` | — | `session_end.py` | Writes `.claude/logs/session-<id>.md`: tool-call counts, non-success count, branch, recent commits, PRs opened. Needs an explicit `timeout` (we set 20s) — the default budget is 1.5s. | No |

## Two shape traps (see `_lib.py`)

1. `additionalContext` must be nested inside `hookSpecificOutput`. At the
   top level it is silently ignored.
2. `PreToolUse` uses `permissionDecision` as a **string**
   (`"allow"|"deny"|"escalate"`). `PermissionRequest` uses `decision` as an
   **object** (`{"behavior": "allow"}`). Mixing these up is the second most
   common hooks bug.

## The headline security point

`PreToolUse` hooks fire **before** the permission-mode check, in every mode
including `bypassPermissions` and `--dangerously-skip-permissions`. H3
cannot be bypassed by a permission-mode flag.
