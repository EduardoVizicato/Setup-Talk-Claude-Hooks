# Setup-Talk-Claude-Hooks

*Ganchos: o que separa quem usa IA de quem comanda IA*

Demo repo for a talk on Claude Code hooks — deterministic code wrapped
around a non-deterministic model. See `CLAUDE.md` for how the pieces fit
together, `docs/HOOKS_CATALOG.md` for what each hook does, and
`docs/TALK.md` / `docs/DEMO_SCRIPT.md` for the talk itself.

## Layers

1. **Demo app** — `src/TaskApi`, a deliberately boring .NET 8 Minimal API.
2. **Agent workflow** — `story-planner` → `story-implementer` →
   `story-reviewer`, run with `/story <issue-number>`.
3. **Hooks** — `.claude/settings.json` + `.claude/hooks/*.py`. The actual
   subject of the talk.

## Getting started

```bash
dotnet build
dotnet test
```

Both should be green before you start a session — a red baseline makes the
`Stop` hook (`definition_of_done.py`) fire on turn one.

## Verifying the hooks

```bash
tests/hooks/test_hooks.sh
```

Runs every hook standalone with piped JSON and asserts exit code + JSON
shape. See `docs/HOOKS_CATALOG.md` for the full list.
