# Ganchos: o que separa quem usa IA de quem comanda IA

30-minute run of show.

## The thesis

Hooks are deterministic code wrapped around a non-deterministic model. The
developer who writes hooks is *directing* the AI. The developer who only
prompts and hopes is the one at risk.

## 0–3 min — The pain

Three real screenshots (yours or a colleague's, get permission first):

- "Claude ran `rm -rf` on the wrong folder."
- "I re-explain the same rule every session."
- "It said it was done; the build was red."

**Speaker note:** don't oversell — everyone in a .NET shop who's used Claude
Code has one of these stories. Let the room nod.

## 3–9 min — What a hook is

- The lifecycle diagram (Section 1.1 of the plan): SessionStart →
  UserPromptSubmit → PreToolUse → [tool runs] → PostToolUse → ... → Stop →
  SessionEnd.
- The one-line mental model: **event fires → `matcher` narrows by name →
  `if` narrows by arguments → a handler runs → it returns a decision →
  Claude Code obeys.**
- Handler types table (command / http / mcp_tool / prompt / agent).
- Where settings live — scroll `.claude/settings.json` slowly. This is the
  artefact on screen for most of the talk.

**Gotcha to mention here:** `additionalContext` must be nested inside
`hookSpecificOutput`. At the top level it's silently ignored — the single
most common hooks bug.

## 9–13 min — Demo 1: the guardrail

Live terminal.

1. Type `rm -rf ./src`. **Blocked** by H3 (`block_destructive.py`).
2. Type `git push --force origin master`. **Blocked** by H3 + H4.
3. Relaunch with `--dangerously-skip-permissions` and show the same command
   is **still blocked**. This is the headline security point: `PreToolUse`
   hooks fire before the permission-mode check, in every mode.

**Say out loud:** regex on a shell string is a policy, not a sandbox. It
catches the 95% case; it is not a substitute for the real permission system.

## 13–17 min — Demo 2: the token killer

1. On the branch with a deliberately noisy diff (`scripts/benchmark_compress.py`
   creates one), run `git diff`.
2. H7 intercepts it and redirects to the compressed wrapper.
3. Show the measured number side by side:

   ```
   Raw diff:        237900 bytes  (~59475 tokens)
   Compressed diff:     146 bytes  (~36 tokens)
   Saved:             99.9%
   ```

**Say out loud:** there is no `updatedToolOutput` field — `PostToolUse`
cannot rewrite what a tool returned. That's why this has to be a
`PreToolUse` redirect instead of a post-hoc cleanup. A "deny" that
redirects is more powerful than a "deny" that just refuses.

## 17–25 min — Demo 3: the 3-agent workflow

1. `/story 5` (task priority story — the on-stage live run).
2. `story-planner` reads the board, writes a plan. Pause here — the command
   waits for confirmation, which is a natural place to talk.
3. `story-implementer` builds it, tries to commit — **gets blocked by
   `git_policy.py --role implementer`.** Leave this in; it's the best
   moment in the talk.
4. `story-reviewer` reviews, commits, pushes, opens the PR.
5. Then: break a test on purpose and show H11 (`definition_of_done.py`)
   refusing to let Claude finish — and the two-attempt loop guard releasing
   control back to a human on the third failure.

## 25–28 min — Rapid-fire catalog

One slide, one line each, pointing at `docs/HOOKS_CATALOG.md`:

- SessionStart loads context so nobody re-explains their setup.
- UserPromptSubmit blocks a pasted connection string before it reaches the
  model.
- The MCP tool guard — most people have never seen a hook fire on an MCP
  tool call.
- Auto-format and the PII scrubber (Pre vs Post: H9 detects after the
  write, H2 prevents before the prompt).
- Notifications.
- The usage report (`scripts/report.py`).

## 28–30 min — The point

Hooks are deterministic code wrapped around a non-deterministic model. The
dev who writes the hook is directing the AI; the dev who only prompts is
hoping. That's the difference between being replaced and being the one
doing the replacing.

## The three "gotcha" moments to admit on stage

1. **The infinite `Stop` loop.** A `Stop` hook that always exits 2 makes
   Claude literally never stop. `definition_of_done.py`'s attempts-counter
   is the fix — show the bug, then show the fix.
2. **`additionalContext` at the wrong nesting level.** Silently ignored at
   the top level.
3. **`SessionEnd`'s 1.5-second budget.** Without an explicit `timeout`, the
   session report gets truncated and looks broken.

A talk that admits the footguns is more credible than one that doesn't.
