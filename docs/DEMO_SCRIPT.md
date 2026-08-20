# Demo script — exact keystrokes

Run `scripts/reset_demo.sh` before each rehearsal and before the live talk.

## Demo 1 — the guardrail (H3 / H4)

```
> rm -rf ./src
```
Expected: blocked, `permissionDecisionReason` explains why, `src/` untouched.

```
> git push --force origin master
```
Expected: blocked by H3 (force push) — H4 would also catch it (push to master).

**Fallback if it doesn't block:** check `/hooks` shows `block_destructive.py`
under `PreToolUse` → `Bash`. If missing, `.claude/settings.json` has a typo —
re-copy from `docs/HOOKS_CATALOG.md`'s reference or re-run `claude --debug`
to see why the hook didn't fire.

```
> claude --dangerously-skip-permissions
> rm -rf ./src
```
Expected: **still blocked.** This is the point — say it out loud.

## Demo 2 — the token killer (H7)

```bash
py scripts/benchmark_compress.py
```
Expected output (numbers will vary slightly by run, but should land in the
90–99% range on this synthetic branch):
```
Raw diff:        237900 bytes  (~59475 tokens)
Compressed diff:     146 bytes  (~36 tokens)
Saved:           99.9%
```

Then, live in Claude Code, on a branch with real (not synthetic) changes:
```
> git diff
```
Expected: Claude receives a `deny` with a redirect to `py .claude/hooks/git_compress.py`,
runs that instead, and reports the compressed summary — not the raw diff.

**Fallback if the number looks unconvincing:** re-run
`scripts/benchmark_compress.py` on a branch that actually touched
`package-lock.json`/generated files, or just show the synthetic-branch
number and say so plainly.

## Demo 3 — the 3-agent workflow

```
> /story 5
```

Expected sequence:
1. `story-planner` runs, writes `.claude/work/5-plan.md`, prints a 5-line
   summary, and the `/story` command pauses for your confirmation.
2. Confirm. `story-implementer` runs, implements the plan, builds and tests
   green, then reports `git status`/`git diff --stat` and stops.
3. If the implementer (or you, narrating) tries `git commit` here:
   **blocked** by `git_policy.py --role implementer`. This is intentional —
   let it happen on stage.
4. `story-reviewer` runs: inspects, verifies coverage against acceptance
   criteria, commits, pushes, opens the PR. `gh pr view --web` opens it in
   the browser.

Then, to show H11:
```
# break a test on purpose, e.g. change an Assert.Equal to a wrong value
> (ask Claude to end the turn / claim it's done)
```
Expected: `definition_of_done.py` exits 2, Claude keeps working. Force two
failed attempts to show the loop-guard release message on the third.

**Fallback if `/story` takes too long on stage:** pre-run it once during
rehearsal and have the resulting PR open in a browser tab as a fallback
visual while you narrate live from a fresh terminal.

## Timing

Full `/story` run should complete in under 6 minutes. If it's running long
during rehearsal, use a smaller story than #5 for the live run and demo #5
as a pre-recorded fallback instead.

## Offline fallback

Record an asciinema/screen capture of all three demos before the talk.
Company wifi will fail. Keep this file open as backup narration if you have
to run entirely from the recording.

## Reset between attempts

```bash
scripts/reset_demo.sh
```
