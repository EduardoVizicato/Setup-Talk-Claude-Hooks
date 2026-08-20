# Setup-Talk-Claude-Hooks

Demo repo for a talk on Claude Code hooks. Three layers:

1. **Demo app** — `src/TaskApi`, a deliberately boring .NET 8 Minimal API
   (Task/Todo API) with xUnit tests in `tests/TaskApi.Tests`.
2. **Agent workflow** — `story-planner` → `story-implementer` → `story-reviewer`,
   orchestrated by `/story <issue-number>`.
3. **Hooks** — the actual subject of the talk. All 14 live in
   `.claude/settings.json` and `.claude/hooks/*.py`.

## The 3-agent workflow

- `story-planner` reads a GitHub issue and writes `.claude/work/<N>-plan.md`.
  It never writes application code.
- `story-implementer` executes that plan: writes source + tests, runs
  `dotnet build`/`dotnet test`. It never runs `git add/commit/push` or
  `gh pr create` — a hook blocks it if it tries.
- `story-reviewer` inspects the diff, checks acceptance-criteria → test
  coverage, and is the only agent that commits, pushes, and opens the PR.

Run the whole chain with `/story <issue-number>`.

## Git conventions (enforced by hooks, not just written here)

- Never commit directly on `master`. Branch as
  `feature/<issue-number>-<kebab-case-summary>`.
- Conventional commits: `feat:`, `fix:`, `test:`, `refactor:`, `chore:`, `docs:`.
- Never `git push --force` to a shared branch, never `--no-verify`.
- PRs target `master` via `gh pr create --base master`.

## Before claiming a task is done

Run `dotnet build && dotnet test`. The `Stop` hook (`definition_of_done.py`)
enforces this anyway and will not let the turn end while either is red — but
don't rely on the hook to catch what you could have checked yourself.

## Hooks

See `.claude/settings.json` for the full wiring and `docs/HOOKS_CATALOG.md`
for what each of the 14 hooks does. Do not edit `.claude/settings.json` or
files under `.claude/hooks/` — those are protected paths (`protect_paths.py`
denies writes to `.claude/settings.json` itself).

This environment uses the `py` launcher, not `python3` — every hook command
in `settings.json` invokes `py`.
